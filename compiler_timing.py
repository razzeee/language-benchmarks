import argparse
import json
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time

import compiler_edits as edits
from compiler_corpus import generate, SHAPES, SIZES
from workloads import digest


def cpu_ns():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((usage.ru_utime + usage.ru_stime) * 1e9)


def read_profile(directory, row):
    path, = directory.glob("*.json")
    report = json.loads(path.read_bytes())
    if (report["schema_version"] != 1 or report["tool"] != "gilt"
            or report["passed"] is not (row["exit"] == 0)):
        raise ValueError("wrong compiler profile")
    data = report["measurements"]
    stages, counters = data["stages"], data["counters"]
    row["profile"] = dict(stages=stages, counters=counters)
    if not isinstance(stages, dict) or not stages or not isinstance(counters, dict):
        raise ValueError("incomplete compiler profile")
    for stage in stages.values():
        if stage["calls"] < 1 or stage["elapsed_ns"] < 0:
            raise ValueError("invalid stage timing")
    for key, value in row.get("proof_counters", {}).items():
        if counters["proof." + key] != value:
            raise ValueError(f"unmatched proof.{key}")


def replay(reference, inputs, scope, backend, turn, mode, rows, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        size, seed = reference["functions"], reference["seed"]
        edits.prepare(root, reference["workspace"], edits.baseline(size, seed))
        controls = (r for r in reference["rows"] if r["scope"] == scope)
        steps = edits.sequence(reference["shape"], size, seed)
        for step, control in zip(steps, controls, strict=True):
            edits.write(root, step, step.phase == "clean")
            row = dict(round=turn, scope=scope, backend=backend, phase=step.phase, timeout=False,
                       source_sha256=digest((root / edits.SOURCE).read_bytes()))
            rows.append(row)
            profiles = root / "profiles" / step.phase

            def run(command, **kwargs):
                if mode == "profile":
                    profiles.mkdir(parents=True)
                    kwargs["env"] = dict(kwargs["env"], GILT_PROFILE=str(profiles))
                if mode != "timed":
                    return subprocess.run(command, **kwargs)
                cpu = cpu_ns()
                start = time.perf_counter_ns()
                try:
                    return subprocess.run(command, **kwargs)
                finally:
                    row.update(wall_ns=time.perf_counter_ns() - start, cpu_ns=cpu_ns() - cpu)

            counters = {}
            try:
                actual = edits.observe(root, step, inputs, timeout, scope, backend, run, counters)
            except subprocess.TimeoutExpired:
                row["timeout"] = True
                raise
            row["exit"] = actual["exit"]
            if scope == "build":
                row["proof_counters"] = counters
                row["output_sha256"] = actual.get("output_sha256")
            if row["source_sha256"] != control["source_sha256"] or actual != control["clean"]:
                row["observed"] = actual
                raise ValueError("does not match clean parity control")
            if mode == "profile":
                read_profile(profiles, row)


def summarize(samples):
    groups = {}
    for row in samples:
        groups.setdefault((row["scope"], row["backend"], row["phase"]), []).append(row)
    for (scope, backend, phase), rows in groups.items():
        summary = dict(scope=scope, backend=backend, phase=phase, count=len(rows))
        for metric in ("cpu_ns", "wall_ns"):
            values = [row[metric] for row in rows]
            summary[metric] = dict(mean=statistics.mean(values), variance=statistics.variance(values))
        yield summary


def compare(shape, size, seed, rounds=2, warmups=1, backends=("c", "direct"), timeout=60):
    if (not backends or len(set(backends)) != len(backends) or rounds < 2
            or rounds % len(backends) or warmups < 1 or timeout <= 0):
        raise ValueError("use distinct backends, complete rotations, a warm-up and a positive timeout")
    reference = edits.check(shape, size, seed, timeout)
    result = dict(parity=reference, rounds=rounds, warmup_rounds=warmups, backends=backends,
                  native_cache_bytes=edits.CACHE_BYTES, proof_cache_bytes=edits.CACHE_BYTES,
                  timeout_seconds=timeout, failures=list(reference["failures"]), eligible=False,
                  warmups=[], samples=[], summary=[])
    if not reference["eligible"]:
        return result
    _, inputs, _, _ = generate(shape, size, seed)
    for turn in range(1 - warmups, rounds + 1):
        offset = (turn - 1) % len(backends)
        order = backends[offset:] + backends[:offset]
        routes = [("build", backend) for backend in order] + [("verify", None)]
        timed = []
        for mode in (("warmup",) if turn <= 0 else ("timed", "profile")):
            rows = []
            try:
                for scope, backend in routes:
                    replay(reference, inputs, scope, backend, turn, mode, rows, timeout)
                if mode == "warmup":
                    result["warmups"].extend(rows)
                elif mode == "timed":
                    timed = rows
                else:
                    for sample, profile in zip(timed, rows, strict=True):
                        for key, value in profile.items():
                            if key != "profile" and sample[key] != value:
                                raise ValueError(f"{sample['backend']} {sample['phase']}: unmatched {key}")
                        sample["profile"] = profile["profile"]
                    result["samples"].extend(timed)
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
                result["failures"].append(f"{mode} round {turn}: {error}")
                result["incomplete"] = dict(mode=mode, round=turn, rows=rows, timed=timed,
                                            timeout=isinstance(error, subprocess.TimeoutExpired))
                return result
    result.update(eligible=True, summary=list(summarize(result["samples"])))
    return result


def main():
    parser = argparse.ArgumentParser(description="Time verified gilt edits in complete backend rotations")
    parser.add_argument("--shape", choices=SHAPES, default="fan-out")
    parser.add_argument("--size", type=int, choices=SIZES, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--backends", nargs="+", choices=("c", "direct", "llvm"), default=("c", "direct"))
    parser.add_argument("--timeout", type=int, default=60, help="seconds per command")
    try:
        result = compare(**vars(parser.parse_args()))
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result))
    return int(not result["eligible"])


if __name__ == "__main__":
    raise SystemExit(main())
