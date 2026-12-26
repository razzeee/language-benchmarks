import argparse
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from workloads import digest


REVIEWED = """fn choose(x: u8) -> u8 ensures result <= 10; { 1 }
fn identity(x: u8) -> u8 ensures result == x; { x }
"""
EDITED = REVIEWED.replace("{ 1 }", "{ 7 }")
INPUTS = b"".join(f"0 {x}\n1 {x}\n".encode() for x in range(256))


def check_output(output, value):
    lines = output.splitlines(keepends=True)
    if len(lines) != 512:
        raise ValueError(f"expected 512 answers, got {len(lines)}")
    for x in range(256):
        if lines[2 * x : 2 * x + 2] != [f"{value}\n".encode(), f"{x}\n".encode()]:
            raise ValueError(f"wrong output for input {x}")


def measure(command, env, log):
    with log.open("wb") as stream:
        actions = [(os.POSIX_SPAWN_DUP2, stream.fileno(), 1)]
        start = time.perf_counter_ns()
        pid = os.posix_spawnp(command[0], command, env, file_actions=actions)
        _, status, usage = os.wait4(pid, 0)
        elapsed = time.perf_counter_ns() - start
    if status:
        raise RuntimeError(f"{command} failed: {log.read_text()}")
    return {
        "elapsed_ns": elapsed,
        "cpu_seconds": usage.ru_utime + usage.ru_stime,
        "peak_rss_kib": usage.ru_maxrss,
    }


CACHE_BYTES = 64 * 1024 * 1024


def environment():
    env = dict(os.environ, GILT_NATIVE_CACHE_BYTES=str(CACHE_BYTES))
    for key in ("GILT_PROFILE", "GILT_PROOF_CACHE", "GILT_NATIVE_CACHE"):
        env.pop(key, None)
    return env


def sequence(root, baseline, turn, backend, profile=False):
    cache = root / "cache"
    cache.mkdir(parents=True)
    source = root / "policy.gilt"
    source.write_text(REVIEWED)
    for phase, value in [("clean", 1), ("no-op", 1), ("edit", 7)]:
        if phase == "edit":
            source.write_text(EDITED)
        out = root / phase
        profiles = root / f"{phase}-profiles"
        env = dict(environment(), GILT_NATIVE_CACHE=str(cache))
        metrics = {}
        if profile:
            profiles.mkdir()
            env["GILT_PROFILE"] = str(profiles)
        command = ["gilt", "build", str(source), "--baseline", str(baseline),
                   "--backend", backend, "--out", str(out)]
        log = root / f"{phase}.json"
        if turn and not profile:
            metrics = measure(command, env, log)
        else:
            log.write_bytes(subprocess.check_output(command, env=env))
        report = json.loads(log.read_bytes())
        artifact, = report["artifacts"]
        if artifact["backend"] != backend or report["source_proof"]["status"] != "passed":
            raise ValueError(report)
        binary = out / "program"
        output = subprocess.check_output([binary], input=INPUTS, timeout=10)
        check_output(output, value)
        if profile:
            profile, = profiles.glob("*.json")
            data = json.loads(profile.read_bytes())["measurements"]
            counters = data["counters"]
            metrics = {
                "solver_ns": data["stages"]["proof.solve"]["elapsed_ns"],
                "functions_reused": counters.get("native.functions_reused"),
            }
        if turn:
            yield {
                "round": turn, "backend": backend, "phase": phase,
                "source_sha256": digest(source.read_bytes()),
                "output_sha256": digest(output),
                "artifact_bytes": binary.stat().st_size,
                "cache_bytes": sum(p.stat().st_size for p in cache.rglob("*") if p.is_file()),
                **metrics,
            }


def compare(root, rounds):
    reviewed = root / "reviewed.gilt"
    reviewed.write_text(REVIEWED)
    baseline = root / "contracts.json"
    subprocess.check_output(["gilt", "baseline", reviewed, "--out", baseline], env=environment())
    samples = []
    for backend in ("direct", "c"):
        list(sequence(root / "warmup" / backend, baseline, 0, backend))
    for turn in range(1, rounds + 1):
        order = ["c", "direct"] if turn % 2 else ["direct", "c"]
        for backend in order:
            base = root / str(turn) / backend
            timed = list(sequence(base / "timed", baseline, turn, backend))
            profiled = sequence(base / "profiled", baseline, turn, backend, profile=True)
            for sample, paired in zip(timed, profiled, strict=True):
                for key in ("phase", "source_sha256", "output_sha256"):
                    if sample[key] != paired[key]:
                        raise ValueError(f"unmatched {key}")
                for key in ("solver_ns", "functions_reused"):
                    sample[key] = paired[key]
                samples.append(sample)
    return {
        "host": platform.platform(),
        "gilt_sha256": digest(Path(shutil.which("gilt")).read_bytes()),
        "gcc": subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
        "input_sha256": digest(INPUTS),
        "baseline_sha256": digest(baseline.read_bytes()),
        "rounds": rounds,
        "warmup_rounds": 1,
        "native_cache_bytes": CACHE_BYTES,
        "samples": samples,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare verified C and direct native builds")
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if args.rounds < 2 or args.output.exists():
        parser.error("use at least two rounds and a new receipt path")
    with tempfile.TemporaryDirectory() as tmp:
        receipt = compare(Path(tmp), args.rounds)
    with args.output.open("x") as stream:
        json.dump(receipt, stream, indent=2)
