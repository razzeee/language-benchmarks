import argparse
import json
import os
from pathlib import Path
import platform
import select
import shutil
import statistics
import subprocess
import tempfile
import time

import compiler_corpus as corpus
import compiler_edits as edits
from compiler_timing import cpu_ns
from installed_edit import check_answers, transfer
import native_edit
from workloads import digest


BACKENDS = ("c", "direct", "llvm")
UNSUPPORTED = {
    ("production", "transfer", "direct"):
        b"targets: native\ngilt: direct: unsupported signature in can_transfer\n",
    ("production", "graph", "llvm"):
        b"targets: native\ngilt: llvm: unsupported requires in `f0` at bytes 30..38\n",
    **{("installed", name, "llvm"): b"gilt: unsupported backend llvm for native\n"
       for name in ("scalar", "transfer", "graph")},
}


def workloads(root, shape, size, seed):
    functions = {
        name: dict(parameters=[["x", "u8"]], returns="u8", requires=[], ensures=[post])
        for name, post in (("choose", "(result <= 10)"), ("identity", "(result == x)"))}
    baseline = json.dumps(dict(schema_version=1, semantics="proof-pure-unsigned-v2",
                               functions=functions)).encode()
    answers = b"".join(f"1\n{x}\n".encode() for x in range(256))
    yield "scalar", native_edit.REVIEWED.encode(), baseline, native_edit.INPUTS, answers
    policy = transfer(root)
    yield "transfer", policy.clean, policy.baseline, policy.inputs, policy.original_answers
    source, inputs, answers, _ = corpus.generate(shape, size, seed)
    functions = {
        f"f{i}": dict(parameters=[["x", "u64"]], returns="u64", requires=["(x <= 255)"],
                      ensures=[f"(result == (x + {seed + i}))"]) for i in range(size)}
    baseline = json.dumps(dict(schema_version=1, semantics="proof-pure-unsigned-v2",
                               functions=functions)).encode()
    yield "graph", source, baseline, inputs, answers


def installed_hash(stage):
    components = ("gilt compiler scan pure elf lower scalar.h scalar.mjs scalar.smt2 "
                  "baseline native_io.c runtime.c project response").split()
    return digest("".join(f"{digest((stage.parent / name).read_bytes())}  {name}\n"
                          for name in components).encode())


def stream(program, env, inputs, answers, batches, timeout):
    with tempfile.TemporaryFile() as requests, tempfile.TemporaryFile() as errors:
        requests.write(inputs * (3 * batches))
        requests.seek(0)
        block = answers * batches
        deadline = time.monotonic() + timeout
        with subprocess.Popen([program], env=env, stdin=requests, stdout=subprocess.PIPE,
                              stderr=errors, bufsize=0) as proc:
            def read_block():
                output = bytearray()
                while len(output) < len(block):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
                        raise subprocess.TimeoutExpired(program, timeout)
                    chunk = proc.stdout.read(len(block) - len(output))
                    if not chunk:
                        break
                    output.extend(chunk)
                return bytes(output)

            try:
                first = read_block()
                start = time.perf_counter_ns()
                middle = read_block()
                elapsed = time.perf_counter_ns() - start
                last, _ = proc.communicate(timeout=deadline - time.monotonic())
                status = proc.returncode
            finally:
                if proc.poll() is None:
                    proc.kill()
        if status or errors.tell():
            raise ValueError(f"stream exited {status}, stderr bytes: {errors.tell()}")
        for output in (first, middle, last):
            check_answers(inputs * batches, block, output)
        return elapsed, digest(middle)


def measure(root, compiler, route, case, source, baseline, inputs, answers, turn, timeout):
    env = dict(edits.environment(root), TMPDIR=str(root))
    src, trusted, out = root / "policy.gilt", root / "contracts.json", root / "out"
    src.write_bytes(source)
    trusted.write_bytes(baseline)
    backend = route["backend"]
    command = [compiler, "build", src, "--baseline", trusted, "--target", "native",
               "--backend", backend, "--out", out]
    cpu = cpu_ns()
    start = time.perf_counter_ns()
    build = subprocess.run(command, env=env, capture_output=True, timeout=timeout)
    sample = dict(round=turn, build_ns=time.perf_counter_ns() - start, build_cpu_ns=cpu_ns() - cpu)
    if build.returncode:
        reason = UNSUPPORTED.get((route["compiler"], case["name"], backend))
        if (not turn and build.returncode == 2 and not build.stdout and build.stderr == reason
                and not out.exists()):
            route.update(status="unsupported", error=reason.decode(), exit=2)
            return
        raise ValueError(f"build exited {build.returncode}: {build.stderr!r} {build.stdout!r}")
    report = json.loads((out / "build.json").read_bytes())
    proof = report["source_proof"]
    if route["compiler"] == "production":
        if json.loads(build.stdout) != report:
            raise ValueError("published report differs from stdout")
        functions = proof["functions"]
        if (proof["source_sha256"] != case["source_sha256"]
                or proof["baseline_sha256"] != case["baseline_sha256"]
                or proof["proof_mode"] != "inline" or proof["diagnostics"]
                or sorted(f["name"] for f in functions) != sorted(json.loads(baseline)["functions"])
                or any(f["status"] != "verified" for f in functions)):
            raise ValueError("incomplete source proof")
    program = out / "program"
    artifact, = report["artifacts"]
    for key in ("compiler_sha256", "compiler"):
        if report[key] != route["identity"][key]:
            raise ValueError(f"wrong {key}")
    for key in ("source_sha256", "baseline_sha256"):
        if report[key] != case[key]:
            raise ValueError(f"wrong {key}")
    if src.read_bytes() != source or trusted.read_bytes() != baseline:
        raise ValueError("changed build inputs")
    if (proof["status"] != "passed" or artifact["backend"] != backend
            or artifact["target"] != "native" or artifact["path"] != "program"
            or program.is_symlink() or artifact["sha256"] != digest(program.read_bytes())):
        raise ValueError("invalid proof or artifact")
    start = time.perf_counter_ns()
    startup = subprocess.run([program], input=b"", env=env, capture_output=True, timeout=timeout)
    sample["startup_ns"] = time.perf_counter_ns() - start
    if startup.returncode or startup.stdout or startup.stderr:
        raise ValueError(f"invalid empty run: {startup}")
    steady, output = stream(program, env, inputs, answers, case["batches"], timeout)
    sample.update(compiler=route["compiler"], backend=artifact["backend"],
                  steady_ns=steady, output_sha256=output, artifact_sha256=artifact["sha256"],
                  artifact_bytes=program.stat().st_size, compiler_sha256=report["compiler_sha256"],
                  source_sha256=report["source_sha256"], baseline_sha256=report["baseline_sha256"],
                  input_sha256=case["input_sha256"])
    if turn:
        route["samples"].append(sample)
    else:
        route["warmup"] = sample


def summarize(case, rounds):
    complete = []
    for route in case["routes"]:
        if (route["status"] != "complete"
                or [s["round"] for s in route["samples"]] != list(range(1, rounds + 1))):
            continue
        expected = dict(compiler=route["compiler"], backend=route["backend"],
                        source_sha256=case["source_sha256"], baseline_sha256=case["baseline_sha256"],
                        input_sha256=case["input_sha256"], output_sha256=case["expected_sha256"],
                        compiler_sha256=route["identity"]["compiler_sha256"])
        if all(expected.items() <= sample.items() for sample in [route["warmup"], *route["samples"]]):
            complete.append(route)
    if len(complete) < 2:
        return
    for route in complete:
        row = dict(compiler=route["compiler"], backend=route["backend"], count=rounds)
        for key in ("build_ns", "build_cpu_ns", "startup_ns", "steady_ns"):
            values = [sample[key] for sample in route["samples"]]
            row[key] = dict(mean=statistics.mean(values), variance=statistics.variance(values))
        yield row


def compare(root, stage, shape="fan-out", size=10, seed=7, rounds=2, timeout=60):
    if rounds < 2 or rounds % 2 or timeout < 1:
        raise ValueError("use complete forward/reverse pairs and a positive timeout")
    production = Path(shutil.which("gilt")).resolve()
    compilers = dict(production=production, installed=stage.resolve())
    identity = {
        "production": dict(compiler=subprocess.check_output([production, "--version"], text=True).strip(),
                           compiler_sha256=digest(production.read_bytes())),
        "installed": dict(compiler="gilt standalone", compiler_sha256=installed_hash(stage.resolve())),
    }
    result = dict(host=platform.platform(), rounds=rounds, warmup_rounds=1, timeout_seconds=timeout,
                  cache_bytes_per_kind=edits.CACHE_BYTES, shape=shape, size=size, seed=seed,
                  order="forward on odd rounds, reverse on even rounds and warmup",
                  build="verified native executable with fresh cache directories",
                  startup="empty stdin, process launch through exit",
                  steady="wall time reading the middle of three equal output blocks",
                  workloads=[], tools={})
    for tool in (os.getenv("GILT_Z3", "z3"), os.getenv("CC", "gcc"), "clang"):
        path = shutil.which(tool)
        result["tools"][tool] = (dict(sha256=digest(Path(path).read_bytes()),
                                      version=subprocess.check_output([path, "--version"],
                                                                      text=True).splitlines()[0])
                                 if path else None)
    for name, source, baseline, inputs, answers in workloads(root, shape, size, seed):
        batches = 65536 // len(answers) + 1
        routes = [dict(compiler=key, backend=backend, identity=identity[key], samples=[], status="pending")
                  for key in compilers for backend in BACKENDS]
        case = dict(name=name, source_sha256=digest(source), baseline_sha256=digest(baseline),
                    input_sha256=digest(inputs * batches), expected_sha256=digest(answers * batches),
                    requests=len(inputs.splitlines()) * batches, batches=batches, routes=routes)
        result["workloads"].append(case)
        for turn in range(rounds + 1):
            for route in routes if turn % 2 else reversed(routes):
                if route["status"] != "pending":
                    continue
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        measure(Path(tmp), compilers[route["compiler"]], route, case,
                                source, baseline, inputs, answers, turn, timeout)
                    if turn == rounds:
                        route["status"] = "complete"
                except (OSError, EOFError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                    route.update(status="failed", failed_round=turn, error=repr(exc))
        case["summary"] = list(summarize(case, rounds))
    return result


def main():
    parser = argparse.ArgumentParser(description="Compare checked native builds and executable costs")
    parser.add_argument("--root", type=Path, required=True, help="gilt checkout with transfer examples")
    parser.add_argument("--stage", type=Path, required=True, help="installed gilt driver")
    parser.add_argument("--shape", choices=corpus.SHAPES, default="fan-out")
    parser.add_argument("--size", type=int, choices=corpus.SIZES, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=60)
    result = compare(**vars(parser.parse_args()))
    print(json.dumps(result))
    return int(any(r["status"] == "failed" for case in result["workloads"] for r in case["routes"]))


if __name__ == "__main__":
    raise SystemExit(main())
