import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from compiler_corpus import check_proof
from installed_edit import CACHE_BYTES, check_answers, graph, sequence, transfer
from workloads import digest


def solver_metrics(processes, queries):
    if sum(row["checks"] for row in processes) != queries:
        processes = []
    result = {}
    for key in ("query_bytes", "cpu_seconds", "elapsed_ns", "peak_rss_kib"):
        values = [row.get(key) for row in processes]
        aggregate = max if key == "peak_rss_kib" else sum
        result[key] = aggregate(values) if values and None not in values else None
    return result


def validate(workload, rows, compiler_hash):
    for phase, row in zip(("clean", "no-op", "edit"), rows, strict=True):
        source = workload.edited if phase == "edit" else workload.clean
        answers = workload.edited_answers if phase == "edit" else workload.original_answers
        expected = dict(phase=phase, source_sha256=digest(source),
                        output_sha256=digest(answers), compiler_sha256=compiler_hash)
        for key, value in expected.items():
            if row[key] != value:
                raise ValueError(f"{workload.name} {phase}: wrong {key}")


def solver_path():
    if "PROOF_PROFILE" in os.environ or ("PROOF_Z3" in os.environ and "GILT_Z3" not in os.environ):
        raise ValueError("unset PROOF_PROFILE and set GILT_Z3 explicitly for a custom solver")
    tool = os.environ.get("GILT_Z3", "z3")
    found = shutil.which(tool)
    if not found:
        raise FileNotFoundError(f"missing executable: {tool}")
    return Path(found).absolute()


@contextmanager
def solver_probe(root, solver):
    previous = os.environ.get("GILT_Z3")
    probe = root / "probe"
    probe.write_text(f"#!{sys.executable}\nsolver = {str(solver)!r}\n" + """
import json, os, resource, subprocess, sys, time
args = sys.argv[1:]
if args != ["-in", "-smt2"]:
    os.execvp(solver, [solver, *args])
query = sys.stdin.buffer.read()
start = time.perf_counter_ns()
status = subprocess.run([solver, *args], input=query).returncode
elapsed = time.perf_counter_ns() - start
usage = resource.getrusage(resource.RUSAGE_CHILDREN)
with open(os.environ["GILT_PROFILE"] + "/queries", "a") as log:
    print(json.dumps(dict(checks=query.count(b"(check-sat)"), query_bytes=len(query), elapsed_ns=elapsed,
                          cpu_seconds=usage.ru_utime + usage.ru_stime,
                          peak_rss_kib=usage.ru_maxrss or None)), file=log)
sys.exit(status)
""")
    probe.chmod(0o700)
    os.environ["GILT_Z3"] = str(probe)
    try:
        yield
    finally:
        if previous is None:
            del os.environ["GILT_Z3"]
        else:
            os.environ["GILT_Z3"] = previous


def check_phase(root, workload, row, mode):
    phase = row["phase"]
    source = workload.edited if phase == "edit" else workload.clean
    proof = json.loads((root / f"{phase}.json").read_bytes())["source_proof"]
    check_proof(proof, source, workload.baseline)
    if mode == "timed":
        program = root / phase / "out" / "program"
        start = time.perf_counter_ns()
        output = subprocess.check_output([program], input=workload.inputs, timeout=10)
        row["execution_ns"] = time.perf_counter_ns() - start
        answers = workload.edited_answers if phase == "edit" else workload.original_answers
        check_answers(workload.inputs, answers, output)
    elif mode == "profile":
        log = root / f"{phase}-profiles" / "queries"
        processes = list(map(json.loads, log.read_text().splitlines())) if log.exists() else []
        row["solver_queries"] = proof.get("solver_queries")
        row["solver"] = solver_metrics(processes, row["solver_queries"])


def collect(compiler, workloads, rounds):
    solver = solver_path()
    identity = digest(compiler.read_bytes())
    samples = []
    for turn in range(rounds + 1):
        for workload in workloads:
            for mode in (("timed", "profile") if turn else ("warmup",)):
                context = {"compiler": "production", "workload": workload.name,
                           "pass": mode, "round": turn, "backend": "c"}
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    with solver_probe(root, solver) if mode == "profile" else nullcontext():
                        rows = sequence(root, compiler, "c", workload, context)
                    validate(workload, rows, identity)
                    for row in rows:
                        check_phase(root, workload, row, mode)
                    if turn:
                        samples.extend(rows)
    return samples


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Record the integer cost controls")
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--gilt-root", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("use at least one round")
    solver = solver_path()
    controls = [graph(), transfer(args.gilt_root)]
    receipt = dict(host=platform.platform(), rounds=args.rounds, native_cache_bytes=CACHE_BYTES,
                   solver_sha256=digest(solver.read_bytes()),
                   z3=subprocess.check_output([solver, "-version"], text=True).strip(),
                   gcc=subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
                   controls={w.name: dict(input_sha256=digest(w.inputs), baseline_sha256=digest(w.baseline),
                                          original_sha256=digest(w.original_answers),
                                          edited_sha256=digest(w.edited_answers)) for w in controls})
    receipt["samples"] = collect(args.compiler.resolve(), controls, args.rounds)
    print(json.dumps(receipt, indent=2))
