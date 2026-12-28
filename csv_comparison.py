import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from bench import ROOT, measure, paired_samples, runtime_pair
from workloads import digest

DATA = b'1,"x,y","say ""hi"""\n2,"a\nb",\n3,"c\r\nd",end\r\n'
ROWS = (("1", "x,y", 'say "hi"'), ("2", "a\nb", ""), ("3", "c\r\nd", "end"))
INVALID = {
    "unterminated": b'1,"a\nb,end\n',
    "after-quote": b'1,"a"x,end\n',
    "short": b'1,"a,b"\n',
    "long": b'1,a,b,\n',
}
EXPECTED = b"".join(
    b"".join(field.encode() + b"\0" for field in row) + b"\x1e" for row in ROWS
)


def decode(root, command, data):
    (root / "input.csv").write_bytes(data)
    return subprocess.check_output([*command, "input.csv"], cwd=root, timeout=30)


def compare(commands, rounds, copies, measure=measure):
    if rounds < 1 or copies < 1:
        raise ValueError("rounds and copies must be positive")
    data = DATA * copies
    expected = EXPECTED * copies
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, command in commands.items():
            if decode(root, command, data) != expected:
                raise ValueError(f"{name}: decoded fields differ from fixture")
            for case, bad in INVALID.items():
                output = decode(root, command, bad)
                if not output.endswith(b"\x1f") or b"\x1e" in output:
                    raise ValueError(f"{name}: {case} must reject without completing a row")

        (root / "input.csv").write_bytes(data)
        timed = {name: [*command, "input.csv"] for name, command in commands.items()}
        order, rows = paired_samples(root, timed, rounds, expected, measure)
        return {
            "task": "local-csv-v1", "tier": "exploratory", "rounds": rounds,
            "order": order, "rows": rows, "copies": copies,
            "input_rows": len(ROWS) * copies, "input_sha256": digest(data),
            "output_sha256": digest(expected),
            "rejected": {case: digest(bad) for case, bad in INVALID.items()},
        }


def benchmark(rounds, copies):
    source = ROOT / "kernels/csv.gilt"
    python = ROOT / "kernels/decode_csv.py"
    return runtime_pair(source, python, compare, rounds, copies)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--copies", type=int, default=10000)
    args = parser.parse_args()
    result = benchmark(args.rounds, args.copies)
    with args.output.open("x") as output:
        output.write(json.dumps(result, indent=2) + "\n")
