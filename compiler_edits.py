import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import chain
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time

from compiler_corpus import generate, SHAPES, SIZES
from workloads import digest


@dataclass
class Edit:
    phase: str
    modules: list[str]
    changed: list[int]
    affected: list[int]
    expected: bytes | None

    @property
    def source(self):
        return "\n".join(self.modules).encode()


def baseline(size, seed):
    functions = {
        f"f{i}": {"parameters": [["x", "u64"]], "returns": "u64", "requires": ["(x <= 255)"],
                  "ensures": [f"(result >= (x + {seed + i}))", f"(result <= (x + {seed + i + 2}))"]}
        for i in range(size)}
    return json.dumps({"schema_version": 1, "semantics": "proof-pure-unsigned-v2",
                       "functions": functions}).encode()


def sequence(shape, size, seed):
    source, _, answers, graph = generate(shape, size, seed)
    callers = [[] for _ in range(size)]
    for caller, callee in graph["edges"]:
        callers[callee].append(caller)
    bodies = [line.split("{ ")[1].removesuffix(" }") for line in source.decode().splitlines()]
    previous = [None] * size
    for phase in ("clean", "unchanged", "leaf", "fan-out", "contract", "unsafe", "signature", "restore"):
        modules = []
        leaf = phase in ("leaf", "fan-out", "contract")
        root = phase in ("fan-out", "contract")
        for i, body in enumerate(bodies):
            param = "x: u64"
            limit = 254 if i == 0 and phase == "contract" else 255
            if i == size - 1 and leaf:
                body = f"({body}) + 1"
            if i == 0 and root:
                body = f"x + {seed + 1}"
            if i == size - 1 and phase == "unsafe":
                callee = size - 2 if shape == "chain" else 0
                body = f"f{callee}((x + 1)) + {i - callee}"
            if i == 0 and phase == "signature":
                param = "x: bool" if shape == "independent" else "x: u64, y: u64"
            modules.append(
                f"fn f{i}({param}) -> u64\n    requires (x <= {limit});\n"
                f"    ensures (result >= (x + {seed + i}));\n"
                f"    ensures (result <= (x + {seed + i + 2}));\n"
                f"{{\n    ({body})\n}}\n")
        changed = [i for i in range(size) if previous[i] != modules[i]]
        affected = set(changed)
        for i in range(size):
            if i in affected:
                affected.update(callers[i])
        expected = answers
        if phase in ("contract", "unsafe", "signature"):
            expected = None
        elif leaf:
            values = list(map(int, answers.splitlines()))
            for n in range(len(values)):
                i = n // 3
                if i == size - 1:
                    values[n] += 1
                if root and (i == 0 or shape != "independent"):
                    values[n] += 1
            expected = b"".join(b"%d\n" % value for value in values)
        yield Edit(phase, modules, changed, sorted(affected), expected)
        previous = modules


SOURCE = "src/main.gilt"
SCOPES = ("workspace", "build", "verify")
CACHE_BYTES = 64 * 1024 * 1024


def environment(root):
    env = os.environ.copy()
    for prefix in ("GILT_", "PROOF_"):
        for key in ("PROFILE", "PROOF_CACHE", "NATIVE_CACHE", "PROOF_CACHE_BYTES", "NATIVE_CACHE_BYTES"):
            env.pop(prefix + key, None)
    for kind in ("PROOF", "NATIVE"):
        key = f"GILT_{kind}_CACHE"
        env[key + "_BYTES"] = str(CACHE_BYTES)
        path = root / kind
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        env[key] = str(path)
    return env


def prepare(root, manifest, trusted):
    (root / "src").mkdir(parents=True)
    (root / "modules.json").write_text(json.dumps(manifest))
    (root / "gilt.json").write_text(json.dumps({
        "edition": 1, "sources": ["src"],
        "verify": {"contracts": "contracts.json", "proof": "required"}}))
    (root / "baseline.json").write_bytes(trusted)
    (root / "contracts.json").write_text(json.dumps({SOURCE: json.loads(trusted)}))


def write(root, step, fresh):
    if fresh or step.changed:
        (root / SOURCE).write_bytes(step.source)
    for i in range(len(step.modules)) if fresh else step.changed:
        (root / f"{i}.gilt").write_text(step.modules[i])


@contextmanager
def workspace(root, timeout):
    with subprocess.Popen(["gilt", "workspace", "modules.json"], cwd=root,
                          env=environment(root / "workspace"),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            yield proc
            proc.stdin.close()
            proc.wait(timeout)
        finally:
            if proc.poll() is None:
                proc.kill()


def exchange(proc, request, deadline, length=None):
    output = bytearray()
    pending = memoryview(request)
    while pending or (len(output) < length if length else not output.endswith(b"\n")):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("compiler response timed out")
        reads, writes, _ = select.select([proc.stdout], [proc.stdin] if pending else [], [], remaining)
        if writes:
            pending = pending[os.write(proc.stdin.fileno(), pending[:select.PIPE_BUF]):]
        if reads:
            chunk = os.read(proc.stdout.fileno(), length - len(output) if length else 65536)
            if not chunk:
                raise ValueError("incomplete compiler response")
            output.extend(chunk)
    return output


def reply(proc, timeout, changed=None):
    request = b"" if changed is None else json.dumps(changed).encode() + b"\n"
    return json.loads(exchange(proc, request, time.monotonic() + timeout))


def observe(root, step, inputs, timeout, scope, backend="c", run_command=subprocess.run, counters=None):
    env = environment(root / scope)
    out = root / step.phase
    command = (["verify", "--json"] if scope == "verify" else
               ["build", SOURCE, "--baseline", "baseline.json", "--backend", backend, "--out", out])
    run = run_command(["gilt", *command], cwd=root, env=env, capture_output=True, timeout=timeout)
    if not run.stdout:
        raise ValueError(f"{scope} exited {run.returncode}: {run.stderr.decode(errors='replace')}")
    report = json.loads(run.stdout)
    result = {"exit": run.returncode, "stderr": run.stderr.decode()}
    if scope == "verify":
        return dict(result, report=report)
    proof = report.get("source_proof", report)
    if counters is not None:
        counters.update({key: proof[key] for key in ("cache_hits", "solver_queries")})
    result.update({k: v for k, v in proof.items() if k not in ("elapsed_ms", "cache_hits", "solver_queries")})
    result["published"] = os.path.lexists(out)
    if run.returncode == 0 and result["published"]:
        program = out / "program"
        artifact, = report["artifacts"]
        result["publication_valid"] = (
            json.loads((out / "build.json").read_bytes()) == report
            and artifact["path"] == "program" and artifact["backend"] == backend
            and artifact["sha256"] == digest(program.read_bytes()))
        execution = subprocess.run([program], input=inputs, env=env, capture_output=True, timeout=timeout)
        result.update(program_exit=execution.returncode, program_stderr=execution.stderr.decode(),
                      output_sha256=digest(execution.stdout))
    return result


def check(shape, size, seed, timeout=60):
    _, inputs, _, graph = generate(shape, size, seed)
    manifest = [{"file": f"{i}.gilt", "imports": []} for i in range(size)]
    for caller, callee in graph["edges"]:
        manifest[caller]["imports"].append(callee)
    if shape == "independent":
        manifest[-1]["imports"].append(0)
    rows = []
    result = {"shape": shape, "functions": size, "seed": seed, "workspace": manifest,
              "backend": "c", "edges": graph["edges"],
              "input_sha256": digest(inputs), "rows": rows}
    phase = "baseline"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            warm = root / "warm"
            trusted = baseline(size, seed)
            result["baseline_sha256"] = digest(trusted)
            prepare(warm, manifest, trusted)
            steps = sequence(shape, size, seed)
            first = next(steps)
            write(warm, first, True)
            with workspace(warm, timeout) as server:
                for index, step in enumerate(chain([first], steps)):
                    phase = step.phase
                    if index:
                        write(warm, step, False)
                    with tempfile.TemporaryDirectory(dir=root) as fresh:
                        clean = Path(fresh)
                        prepare(clean, manifest, trusted)
                        write(clean, step, True)
                        for scope in SCOPES:
                            row = {"index": index, "phase": phase, "scope": scope,
                                   "changed": step.changed, "affected": step.affected,
                                   "source_sha256": digest(step.source)}
                            rows.append(row)
                            if scope == "workspace":
                                row["notification"] = step.changed if index else None
                                row["affected"] = workspace_affected(step, shape)
                                with workspace(clean, timeout) as proc:
                                    row["clean"] = reply(proc, timeout)
                                row["clean_exit"] = proc.returncode
                                row["warm"] = reply(server, timeout, row["notification"])
                            else:
                                row["clean"] = observe(clean, step, inputs, timeout, scope)
                                row["warm"] = observe(warm, step, inputs, timeout, scope)
                            if scope == "build" and step.expected is not None:
                                row["expected_sha256"] = digest(step.expected)
            result["workspace_exit"] = server.returncode
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        result["error"] = f"{phase}: {error}"
        result["timeout"] = isinstance(error, (TimeoutError, subprocess.TimeoutExpired))
    result["failures"] = failures(result)
    result["eligible"] = not result["failures"]
    return result


def workspace_affected(step, shape):
    if step.phase in ("signature", "restore"):
        size = len(step.modules)
        return [0, size - 1] if shape == "independent" else list(range(size))
    return step.changed


def failures(result):
    errors = [result["error"]] if "error" in result else []
    size, seed = result["functions"], result["seed"]
    if result.get("workspace_exit") != 0:
        errors.append("workspace did not exit successfully")
    if result.get("baseline_sha256") != digest(baseline(size, seed)):
        errors.append("unexpected baseline")
    _, inputs, _, graph = generate(result["shape"], size, seed)
    if result["input_sha256"] != digest(inputs) or result["edges"] != graph["edges"]:
        errors.append("unexpected corpus")
    rows = iter(result["rows"])
    for index, step in enumerate(sequence(result["shape"], size, seed)):
        for scope in SCOPES:
            row = next(rows, None)
            if row is None:
                return errors + [f"incomplete replay at {step.phase}: {scope}"]
            affected = workspace_affected(step, result["shape"]) if scope == "workspace" else step.affected
            try:
                if (row["index"] != index or row["phase"] != step.phase or row["scope"] != scope
                        or row["source_sha256"] != digest(step.source)
                        or row["affected"] != affected or row["changed"] != step.changed
                        or (scope == "build" and step.expected is not None
                            and row["expected_sha256"] != digest(step.expected))
                        or not matches(row, result)):
                    errors.append(f"{step.phase}: {scope} mismatch")
            except (KeyError, TypeError, IndexError) as error:
                errors.append(f"{step.phase}: {scope} invalid result: {error}")
    if next(rows, None) is not None:
        errors.append("unexpected extra result")
    return errors


def matches(row, result):
    phase, scope = row["phase"], row["scope"]
    clean, warm = row["clean"], row["warm"]
    if scope == "workspace":
        size = result["functions"]
        broken = phase == "signature"
        invalid = row["affected"] if result["shape"] == "independent" else row["affected"][1:]
        return (row["clean_exit"] == int(broken) and clean["checked"] == size
                and row["notification"] == (row["changed"] if row["index"] else None)
                and warm["checked"] == len(row["affected"])
                and warm["proved"] is False and warm["typechecked"] == (not broken)
                and set(warm["errors"]) == (set(map(str, invalid)) if broken else set())
                and dict(warm, checked=clean["checked"]) == clean)
    code = {"contract": "contract-changed", "unsafe": "precondition", "signature": "type"}.get(phase)
    if clean != warm or warm["exit"] != int(bool(code)):
        return False
    size = result["functions"]
    functions = [] if phase in ("contract", "signature") else [
        [f"f{i}", "failed" if phase == "unsafe" and i == size - 1 else "verified"]
        for i in range(size)]
    status = "failed" if code else "passed"
    if scope == "verify":
        report = warm["report"]
        items = report["results"]
        diagnostics = [r["diagnostic"] for r in items if r["phase"] == "diagnostic"]
        actual = [[r["id"], r["status"]] for r in items if r["phase"] == "function"]
        functions = [[SOURCE + "::" + name, state] for name, state in functions]
        proof = "blocked" if phase == "signature" else status
        checks = [(r["phase"], r["id"], r["status"]) for r in items
                  if r["phase"] not in ("function", "diagnostic")]
        blocked = phase == "signature"
        if (report["command"] != "verify" or report["status"] != status or report["exit"] != warm["exit"]
                or checks != [("scope", "project", "selected"), ("fmt", SOURCE, "passed"),
                              ("types", SOURCE, "failed" if blocked else "passed"),
                              ("lint", SOURCE, "blocked" if blocked else "passed"),
                              ("test", SOURCE, "blocked" if blocked else "passed"),
                              ("proof", SOURCE, proof)]):
            return False
    else:
        diagnostics = warm["diagnostics"]
        actual = [[f["name"], f["status"]] for f in warm["functions"]]
        if (warm["status"] != status or warm["proof_mode"] != "inline"
                or warm["source_sha256"] != row["source_sha256"]
                or warm["baseline_sha256"] != result["baseline_sha256"]
                or warm["published"] != (not code)):
            return False
        if not code and (not warm["publication_valid"] or warm["program_exit"] or warm["program_stderr"]
                         or warm["output_sha256"] != row["expected_sha256"]):
            return False
    return (actual == functions and [d["code"] for d in diagnostics] == ([code] if code else [])
            and (phase != "unsafe" or str(diagnostics[0]["counterexample"]["x"]) == "255"))


def main():
    parser = argparse.ArgumentParser(description="Check gilt edit parity before timing")
    parser.add_argument("--size", type=int, choices=SIZES, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()
    failed = False
    for shape in SHAPES:
        result = check(shape, args.size, args.seed, args.timeout)
        print(json.dumps(result), flush=True)
        failed |= not result["eligible"]
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
