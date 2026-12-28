import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from bench import ROOT, measure, summarize, version
from workloads import digest

BLOCK = b"AA;1.1\nAB;-1.2\nBA;99.9\nAA;1.2\nBA;-99.9\nAB;-1.1\nBA;0.8\n"
READINGS = ((b"AA", 11), (b"AB", -12), (b"BA", 999), (b"AA", 12),
            (b"BA", -999), (b"AB", -11), (b"BA", 8))
LIMITS = {"max_rows": 1_000_000, "address_bytes": 64 * 1024**2, "cpu_seconds": 10,
          "wall_seconds": 120}


def receipt(rounds, rows):
    if rounds < 1 or not 1 <= rows <= 1_000_000_000:
        raise ValueError("use positive rounds and 1 to 1000000000 rows")
    report = {
        "task": "local-1brc-v1", "tier": "exploratory", "limits": LIMITS,
        "input_rows": rows, "size": "full" if rows == 1_000_000_000 else "reduced",
        "validation": "Generated valid ASCII rows only. Check sorted station, count, "
                      "min, max and mean in tenths, ties toward positive infinity.",
        "rows": {}, "order": [], "rounds": rounds,
    }
    if rows > LIMITS["max_rows"]:
        report.update(status="skipped", reason=f"row budget is {LIMITS['max_rows']}")
    return report


def benchmark(rounds, rows):
    report = receipt(rounds, rows)
    if report.get("status") == "skipped":
        return report
    source = ROOT / "kernels/stations.gilt"
    python = ROOT / "kernels/stations.py"
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out"
        subprocess.run(["gilt", "runtime", source, "--out", out], check=True, timeout=120)
        report = compare({"gilt": [str(out / "program")],
                          "python": [sys.executable, str(python)]}, rounds, rows)
        report["tools"] = {"gilt": version("gilt"), "python": sys.version}
        report["sources"] = {p.name: digest(p.read_bytes()) for p in (source, python)}
        return report


def oracle(copies, tail):
    stations = {}
    for index, (key, value) in enumerate(READINGS):
        weight = copies + (index < tail)
        if not weight:
            continue
        count, low, high, total = stations.get(key, (0, value, value, 0))
        stations[key] = count + weight, min(low, value), max(high, value), total + weight * value
    result = bytearray()
    for key, (count, low, high, total) in sorted(stations.items()):
        whole, remainder = divmod(total, count)
        mean = whole + (2 * remainder >= count)
        result.extend(b"%s %d %d %d %d\n" % (key, count, low, high, mean))
    return bytes(result)


def compare(commands, rounds, rows, measure=measure):
    report = receipt(rounds, rows)
    if report.get("status") == "skipped":
        return report
    commands = {
        name: ["prlimit", f"--as={LIMITS['address_bytes']}", f"--cpu={LIMITS['cpu_seconds']}",
               "--", *command, "stations.txt"]
        for name, command in commands.items()
    }
    copies, tail = divmod(rows, len(READINGS))
    data = BLOCK * copies + b"".join(BLOCK.splitlines(True)[:tail])
    expected = oracle(copies, tail)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "stations.txt").write_bytes(data)
        for name, command in commands.items():
            output = subprocess.check_output(command, cwd=root, timeout=LIMITS["wall_seconds"])
            if output != expected:
                raise ValueError(f"{name}: station aggregates differ: {output!r} != {expected!r}")
            report["rows"][name] = {"status": "matched", "samples": []}
        for i in range(rounds):
            order = list(reversed(commands)) if i % 2 else list(commands)
            report["order"].append(order)
            for name in order:
                sample = measure(root, commands[name], expected=expected)
                report["rows"][name]["samples"].append({"execute": sample})
        for row in report["rows"].values():
            row["summary"] = summarize(row["samples"])
        report.update(status="matched", input_sha256=digest(data), output_sha256=digest(expected))
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--rows", type=int, default=70000)
    args = parser.parse_args()
    result = benchmark(args.rounds, args.rows)
    with args.output.open("x") as output:
        output.write(json.dumps(result, indent=2) + "\n")
