import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from bench import ROOT, version
from workloads import digest


INPUTS = (0, 1, 255, 256, 2**32, 2**53 + 1, 2**63, 1, 2**64 - 1)
DATA = "".join(f"{x}\n" for x in INPUTS).encode()
CALLS = [(kind, use) for kind in ("scalar", "option", "result")
         for use in ("immediate", "escaping")]


class Job(NamedTuple):
    route: str
    kind: str
    use: str
    row: dict


def expected(kind, use, x):
    if use == "immediate" or kind == "scalar":
        return str(255 if x == 1 else x)
    if kind == "option":
        return "0 0" if x == 1 else f"1 {x}"
    return "1 255" if x == 1 else f"0 {x}"


def validate(name, kind, use, output, repeats):
    for x, line in zip(INPUTS * repeats, output.decode().splitlines(), strict=True):
        answer = expected(kind, use, x)
        if line != answer:
            raise ValueError(f"{name}/{kind}/{use}: input {x}: {line!r} != {answer!r}")


def compare(commands, rounds, repeats):
    if rounds < 1 or not 1 <= repeats <= 10000:
        raise ValueError("use positive rounds and 1 to 10000 input blocks")
    data = DATA * repeats
    routes = {}
    jobs = []

    def run(job, mode):
        name, kind, use, row = job
        output = subprocess.check_output(
            [*commands[name], mode, kind, use], input=data, timeout=30)
        metric = None
        if mode != "check":
            header, output = output.split(b"\n", 1)
            if header != b"unavailable" or mode != "profile":
                metric = int(header)
                if metric < 0:
                    raise ValueError(f"{name}: negative {mode} reading")
        validate(name, kind, use, output, repeats)
        if mode == "check":
            row["output_sha256"] = digest(output)
        return metric

    for name in commands:
        rows = {}
        routes[name] = {"status": "matched", "startup_ns": [], "rows": rows}
        for kind, use in CALLS:
            row = {"calls": len(INPUTS) * repeats, "steady_ns": [], "input_sha256": digest(data)}
            job = Job(name, kind, use, row)
            run(job, "check")
            row["status"] = "matched"
            rows[f"{kind}/{use}"] = row
            jobs.append(job)

    order = []
    for turn in range(rounds):
        order.append(list(reversed(commands)) if turn % 2 else list(commands))
        for name in order[-1]:
            start = time.perf_counter_ns()
            subprocess.run([*commands[name], "startup"], check=True, timeout=30)
            routes[name]["startup_ns"].append(time.perf_counter_ns() - start)
        for job in reversed(jobs) if turn % 2 else jobs:
            job.row["steady_ns"].append(run(job, "time"))

    for job in jobs:
        name, row = job.route, job.row
        count = None if name == "native" else run(job, "profile")
        if count is None:
            reason = ("No native allocation counter" if name == "native"
                      else "V8 total_allocated_bytes unavailable")
            row["allocation"] = {"status": "unavailable", "reason": reason, "bytes": None}
        else:
            row["allocation"] = {"status": "measured", "bytes": count,
                                 "counter": "V8 total_allocated_bytes", "samples": 1}
    return {"task": "tagged-calls-v1", "tier": "exploratory", "rounds": rounds,
            "repeats": repeats, "input_sha256": digest(data), "routes": routes,
            "startup_order": order}


def benchmark(rounds, repeats):
    kernels = ROOT / "kernels"
    source = kernels / "tagged.gilt"
    client = kernels / "tagged.c"
    script = kernels / "tagged.mjs"
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "base"
        out = Path(tmp) / "out"
        for command in (
            ["gilt", "baseline", source, "--out", base],
            ["gilt", "build", source, "--baseline", base, "--target", "native",
             "--target", "web", "--target", "wasm", "--out", out],
            ["gcc", "-O2", "-I", out, client, "-o", out / "calls"],
        ):
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, timeout=60)
        report = compare({"native": [out / "calls"], "web": ["node", script, out, "web"],
                          "wasm": ["node", script, out, "wasm"]}, rounds, repeats)
        report["tools"] = {name: version(name) for name in ("gilt", "gcc", "node")}
        report["sources"] = {p.name: digest(p.read_bytes()) for p in (source, client, script)}
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--repeats", type=int, default=4096)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    result = benchmark(args.rounds, args.repeats)
    with args.output.open("x") as output:
        output.write(json.dumps(result, indent=2) + "\n")
