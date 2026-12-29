import argparse
import itertools
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from native_edit import CACHE_BYTES, environment, measure
from workloads import digest


@dataclass(frozen=True)
class Workload:
    name: str
    clean: bytes
    edited: bytes
    baseline: bytes
    inputs: bytes
    original_answers: bytes
    edited_answers: bytes


def transfer(root):
    examples = root / "examples"
    source = (examples / "transfer.proof").read_bytes()
    baseline = (examples / "transfer.contracts.json").read_bytes()
    if (digest(source) != "3131b176295544b4eada36c5f3607bb9449417ef5c9ce39d3b495a71b39cc911"
            or digest(baseline) != "90e8da73735ddb1ff406782a8e50f52843c98a19e1709256a79dd27dff441a0f"):
        raise ValueError("transfer differs from the reviewed inputs")
    edited = source.replace(b"if can_transfer(", b"if !!can_transfer(", 1)
    maximum = 2**64 - 1
    bounds = [0, 1, 2**53 + 1, 2**63, maximum - 1, maximum]
    requests, answers = [], []
    for x, y, amount, auth in itertools.product(bounds, bounds, bounds, [0, 1]):
        allowed = auth and x >= amount and y + amount <= maximum
        delta = amount if allowed else 0
        for i, value in enumerate([int(allowed), x - delta, y + delta, 1]):
            requests.append(f"{i} {x} {y} {amount} {auth}\n")
            answers.append(f"{value}\n")
    output = "".join(answers).encode()
    return Workload("transfer", source, edited, baseline, "".join(requests).encode(), output, output)


def graph():
    names = [f"node{i}" for i in range(24)]
    source = "".join(
        f"fn {name}(x: u8) -> u8 ensures result <= 10; {{ {body} }}\n"
        for name, body in zip(names, ["1"] + ["node0(x)"] * (len(names) - 1), strict=True)
    ).encode()
    contract = {"parameters": [["x", "u8"]], "returns": "u8",
                "requires": [], "ensures": ["(result <= 10)"]}
    baseline = json.dumps({
        "schema_version": 1, "semantics": "proof-pure-unsigned-v2",
        "functions": dict.fromkeys(names, contract),
    }).encode()
    inputs = b"".join(f"{i} {x}\n".encode() for i in range(len(names)) for x in range(256))
    count = len(names) * 256
    return Workload("graph", source, source.replace(b"{ 1 }", b"{ 7 }"), baseline,
                    inputs, b"1\n" * count, b"7\n" * count)


def check_answers(inputs, expected, actual):
    if actual != expected:
        rows = itertools.zip_longest(inputs.splitlines(), expected.splitlines(True),
                                     actual.splitlines(True))
        for request, want, got in rows:
            if want != got:
                answer = want.decode().strip() if want else "end of output"
                raise ValueError(f"input {request!r}: expected {answer}, got {got!r}")


def size(root, exclude=None):
    total = 0
    for directory, dirs, names in os.walk(root):
        if Path(directory) == root and exclude in dirs:
            dirs.remove(exclude)
        for name in names:
            try:
                total += (Path(directory) / name).stat().st_size
            except FileNotFoundError:
                pass
    return total


def profile(command, env, root, scratch, log, standalone):
    profiles = root / (scratch.name + "-profiles")
    profiles.mkdir()
    env["GILT_PROFILE"] = str(profiles)
    if standalone:
        wrapper = profiles / "solver"
        wrapper.write_text(f"#!{sys.executable}\n" + """
import os, subprocess, sys, time
start = time.perf_counter_ns()
status = subprocess.call([os.environ["SPLIT_SOLVER"], *sys.argv[1:]])
elapsed = time.perf_counter_ns() - start
with open(os.environ["GILT_PROFILE"] + "/solver_ns", "a") as log:
    print(elapsed, file=log)
sys.exit(status)
""")
        wrapper.chmod(0o700)
        env["SPLIT_SOLVER"] = env.get("GILT_Z3", "z3")
        env["GILT_Z3"] = str(wrapper)
    peak = 0
    errors = profiles / "stderr"
    with log.open("wb") as stdout, errors.open("wb") as stderr:
        with subprocess.Popen(command, env=env, stdout=stdout, stderr=stderr) as child:
            while child.poll() is None:
                peak = max(peak, size(scratch, "out"))
                time.sleep(0.001)
            if child.returncode:
                raise ValueError(errors.read_text() + log.read_text())
    metrics = {"temporary_peak_sampled_bytes": peak or None}
    if not peak:
        metrics["temporary_unavailable"] = "no temporary bytes observed"
    if standalone:
        times = profiles / "solver_ns"
        metrics["solver_ns"] = sum(map(int, times.read_text().split())) if times.exists() else None
    else:
        paths = list(profiles.glob("*.json"))
        if paths:
            path, = paths
            data = json.loads(path.read_bytes())["measurements"]
            metrics["solver_ns"] = data["stages"].get("proof.solve", {}).get("elapsed_ns")
            metrics["functions_reused"] = data["counters"].get("native.functions_reused")
    if metrics.get("solver_ns") is None:
        metrics.update(solver_ns=None, solver_unavailable="no solver profile")
    return metrics


class UnsupportedSignature(ValueError):
    pass


def sequence(root, compiler, backend, workload, context, check_tools=None):
    cache = root / "cache"
    cache.mkdir()
    baseline = root / "contracts.json"
    baseline.write_bytes(workload.baseline)
    source = root / "policy.gilt"
    source.write_bytes(workload.clean)
    rows = []
    for phase in ("clean", "no-op", "edit"):
        context["phase"] = phase
        if check_tools:
            check_tools()
        if phase == "edit":
            source.write_bytes(workload.edited)
        expected = workload.edited_answers if phase == "edit" else workload.original_answers
        context["source_sha256"] = digest(source.read_bytes())
        scratch = root / phase
        scratch.mkdir()
        out = scratch / "out"
        env = dict(environment(), TMPDIR=str(scratch), GILT_NATIVE_CACHE=str(cache))
        command = [str(compiler), "build", str(source), "--baseline", str(baseline),
                   "--backend", backend, "--out", str(out)]
        standalone = context["compiler"] == "standalone"
        if standalone:
            command.extend(["--target", "native"])
        log = root / f"{phase}.json"
        metrics = {}
        if context["pass"] == "timed":
            metrics = measure(command, env, log)
            metrics.update(artifact_bytes=(out / "program").stat().st_size,
                           cache_bytes=size(cache), retained_bytes=size(out) + size(cache))
        elif context["pass"] == "profile":
            metrics = profile(command, env, root, scratch, log, standalone)
        else:
            run = subprocess.run(command, env=env, capture_output=True, timeout=120)
            if run.returncode:
                if (context["compiler"] == "production" and backend == "direct"
                        and workload.name == "transfer" and phase == "clean"
                        and run.returncode == 2 and not run.stdout
                        and run.stderr == b"targets: native\ngilt: direct: unsupported signature in can_transfer\n"):
                    raise UnsupportedSignature(run.stderr.decode())
                raise ValueError((run.stderr + run.stdout).decode(errors="replace"))
            log.write_bytes(run.stdout)
        if check_tools:
            check_tools()
        report = json.loads((out / "build.json" if standalone else log).read_bytes())
        artifact, = report["artifacts"]
        program = out / "program"
        if (artifact["backend"] != backend or artifact["target"] != "native"
                or artifact["path"] != "program" or program.is_symlink()
                or artifact["sha256"] != digest(program.read_bytes())
                or report["source_proof"]["status"] != "passed"):
            raise ValueError(report)
        identity = report["compiler"]
        if (not isinstance(identity, str)
                or not re.fullmatch("gilt standalone" if standalone else r"gilt [0-9]\S*", identity)
                or not isinstance(report["compiler_sha256"], str)
                or not re.fullmatch("[0-9a-f]{64}", report["compiler_sha256"])
                or (not standalone and report["compiler_sha256"] != digest(compiler.read_bytes()))):
            raise ValueError("invalid compiler identity")
        if source.read_bytes() != (workload.edited if phase == "edit" else workload.clean):
            raise ValueError("source changed")
        if baseline.read_bytes() != workload.baseline:
            raise ValueError("baseline changed")
        output = subprocess.check_output([program], input=workload.inputs, timeout=10)
        check_answers(workload.inputs, expected, output)
        rows.append({**context, "output_sha256": digest(output),
                     "compiler_identity": identity, "compiler_sha256": report["compiler_sha256"], **metrics})
    return rows


def compare(compilers, workloads, rounds, backends=("c", "direct")):
    samples, failures = [], []
    for workload in workloads:
        routes = list(itertools.product(compilers, backends))
        for turn in range(rounds + 1):
            for name, backend in routes.copy():
                context = {"compiler": name, "backend": backend, "workload": workload.name,
                           "round": turn, "pass": "timed" if turn else "warmup"}
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        rows = sequence(Path(tmp), compilers[name], backend, workload, context)
                    if turn:
                        context["pass"] = "profile"
                        with tempfile.TemporaryDirectory() as tmp:
                            paired = sequence(Path(tmp), compilers[name], backend, workload, context)
                        for sample, profile_row in zip(rows, paired, strict=True):
                            context["phase"] = sample["phase"]
                            context["source_sha256"] = sample["source_sha256"]
                            for key in ("phase", "source_sha256", "output_sha256",
                                        "compiler_identity", "compiler_sha256"):
                                if sample[key] != profile_row[key]:
                                    raise ValueError(f"unmatched {key}")
                            sample.update({k: v for k, v in profile_row.items() if k not in sample})
                        samples.extend(rows)
                except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    status = "unsupported" if isinstance(exc, UnsupportedSignature) else "failed"
                    failures.append({**context, "status": status, "error": str(exc)})
                    routes.remove((name, backend))
            routes.reverse()
    return {
        "samples": samples, "failures": failures,
        "rounds": rounds, "warmup_rounds": 1, "native_cache_bytes": CACHE_BYTES,
        "workloads": {
            w.name: {"baseline_sha256": digest(w.baseline), "input_sha256": digest(w.inputs),
                     "clean_sha256": digest(w.clean), "edited_sha256": digest(w.edited),
                     "requests": len(w.inputs.splitlines())}
            for w in workloads
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare installed and production native edits")
    parser.add_argument("output", type=Path)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--production", required=True, type=Path)
    parser.add_argument("--gilt-root", required=True, type=Path)
    parser.add_argument("--rounds", default=3, type=int)
    args = parser.parse_args()
    if args.rounds < 2 or args.output.exists():
        parser.error("use at least two rounds and a new receipt path")
    compilers = {"standalone": args.stage.resolve(), "production": args.production.resolve()}
    solver = os.getenv("GILT_Z3", "z3")
    try:
        gcc = subprocess.check_output([os.getenv("CC", "gcc"), "-dumpfullversion"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        gcc = None
    identity = {
        "host": platform.platform(),
        "compiler_files_sha256": {k: digest(v.read_bytes()) for k, v in compilers.items()},
        "production_version": subprocess.check_output([args.production, "--version"], text=True).strip(),
        "gcc": gcc,
        "z3": subprocess.check_output([solver, "--version"], text=True).strip(),
        "z3_sha256": digest(Path(shutil.which(solver)).read_bytes()),
        "solver_metric": {"standalone": "Z3 process wall time", "production": "proof.solve"},
    }
    receipt = compare(compilers, [transfer(args.gilt_root), graph()], args.rounds)
    with args.output.open("x") as stream:
        json.dump({**identity, **receipt}, stream, indent=2)
    sys.exit(int(any(f["status"] == "failed" for f in receipt["failures"])))
