import argparse
import json
import subprocess
import tempfile
from itertools import zip_longest
from pathlib import Path

from workloads import digest

DIALECTS = {"pure": ("0", "0"), "web": ("1", "0"), "runtime": ("0", "1")}
CASES = [
    dict(name="comment", dialect="pure", source="// λ\r\n_1!=12",
         expected=[[0, 6, 1], [7, 9, 0], [9, 11, 0], [11, 13, 0]]),
    dict(name="unicode", dialect="pure", source="x\n 🦀 y",
         expected=[[0, 1, 0], [3, 7, 4]]),
    dict(name="conditional", dialect="web", source="x===1n?2n:3n",
         expected=[[0, 1, 0], [1, 4, 0], [4, 6, 0], [6, 7, 0],
                   [7, 9, 0], [9, 10, 0], [10, 12, 0]]),
    dict(name="suffix", dialect="web", source="1n!==\r\n23;",
         expected=[[0, 2, 0], [2, 5, 0], [7, 9, 2]]),
    dict(name="quoted", dialect="runtime", source='a[0]="//";',
         expected=[[0, 1, 0], [1, 2, 0], [2, 3, 0], [3, 4, 0],
                   [4, 5, 0], [5, 9, 0], [9, 10, 0]]),
    dict(name="unterminated", dialect="runtime", source='x = "bad\nnext',
         expected=[[0, 1, 0], [2, 3, 0], [4, 8, 3]]),
]


class Unsupported(Exception):
    pass


def command(binary, dialects, path, error=None):
    def scan(source, dialect):
        if dialect not in dialects:
            raise Unsupported(f"{dialect} excluded by declared dialects")
        if error:
            raise OSError(error)
        path.write_bytes(source.encode())
        result = subprocess.run([binary, path, *DIALECTS[dialect]],
                                capture_output=True, timeout=5)
        if result.returncode:
            raise ValueError(f"exit {result.returncode}: {result.stderr.decode(errors='replace')}")
        values = list(map(int, result.stdout.splitlines()))
        if len(values) % 3:
            raise ValueError("incomplete scanner event")
        return [values[i:i + 3] for i in range(0, len(values), 3)]

    return scan


def difference(expected, actual):
    for index, (left, right) in enumerate(zip_longest(expected, actual)):
        if left != right:
            return dict(index=index, expected=left, actual=right)


def disagreement(left, right):
    if diff := difference(left, right):
        a, b = diff["expected"], diff["actual"]
        kinds = (a and a[2], b and b[2])
        if a is None or b is None:
            return kinds
        return kinds + (a[0] - b[0], a[1] - b[1])


def minimize(source, dialect, installed, rust, pair):
    def replay(text):
        return installed(text, dialect), rust(text, dialect)

    signature = disagreement(*pair)
    if replay(source) != pair:
        return None
    while True:
        for i in range(len(source)):
            text = source[:i] + source[i + 1:]
            trial = replay(text)
            if disagreement(*trial) == signature and replay(text) == trial:
                source, pair = text, trial
                break
        else:
            return dict(source=source, installed=pair[0], rust=pair[1])


def compare(case, installed, rust):
    source, dialect = case["source"], case["dialect"]
    row = dict(case, source_sha256=digest(source.encode()))
    for side, scan in (("installed", installed), ("rust", rust)):
        try:
            events = scan(source, dialect)
        except Unsupported as error:
            row[side] = dict(status="unsupported", reason=str(error))
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            row[side] = dict(status="failed", reason=str(error))
        else:
            diff = difference(case["expected"], events)
            row[side] = dict(events=events, difference=diff,
                             status="mismatch" if diff else "pass")
    statuses = {row[side]["status"] for side in ("installed", "rust")}
    row["status"] = next(s for s in ("failed", "mismatch", "unsupported", "pass")
                         if s in statuses)
    if statuses & {"unsupported", "failed"}:
        return row
    pair = row["installed"]["events"], row["rust"]["events"]
    if pair[0] != pair[1]:
        try:
            row["reduced"] = minimize(source, dialect, installed, rust, pair)
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            row["reduction_error"] = str(error)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    for side in ("installed", "rust"):
        parser.add_argument(f"--{side}", type=Path, required=True)
        parser.add_argument(f"--{side}-dialects", nargs="+", choices=DIALECTS,
                            default=list(DIALECTS))
    args = parser.parse_args()
    tools = {}
    with tempfile.TemporaryDirectory() as directory:
        runners = []
        for side in ("installed", "rust"):
            binary = getattr(args, side).resolve()
            dialects = getattr(args, side + "_dialects")
            try:
                tools[side] = dict(sha256=digest(binary.read_bytes()), dialects=dialects)
            except OSError as error:
                tools[side] = dict(reason=error.strerror, dialects=dialects)
            runners.append(command(binary, dialects, Path(directory) / "source",
                                   tools[side].get("reason")))
        rows = [compare(case, *runners) for case in CASES]
    receipt = dict(schema="scanner-v1", tools=tools, cases=rows)
    with args.output.open("x") as output:
        output.write(json.dumps(receipt, indent=2) + "\n")
    return int(any(row["status"] != "pass" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
