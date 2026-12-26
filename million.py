import argparse
import json
import resource
import subprocess
import tempfile
import time
from pathlib import Path

from bench import stats, version


def source(i, edit="x"):
    functions = []
    for j in range(21):
        body = edit if j == 0 else "x"
        if j == 1 and i >= 90:
            body = f"m{i - 90}_0(x)"
        functions.append(f"""fn m{i}_{j}(x:u64) -> u64
{{
    if x < {i * 21 + j + 1} {{
        {body}
    }} else {{
        if x == 18446744073709551615 {{
            0
        }} else {{
            x + 1
        }}
    }} }}""")
    return "\n".join(functions) + "\n"


def run(root, rounds):
    manifest = []
    lines = size = 0
    for i in range(4500):
        file = f"{i}.gilt"
        text = source(i)
        lines += text.count("\n")
        size += len(text)
        (root / file).write_text(text)
        manifest.append({"file": file, "imports": [i - 90] if i >= 90 else []})
    (root / "modules.json").write_text(json.dumps(manifest))
    tool = version("gilt")
    samples = {
        name: [] for name in ["body", "signature", "restore", "invalid", "repair"]
    }

    def receive(start, count, errors):
        row = json.loads(proc.stdout.readline())
        ms = (time.perf_counter_ns() - start) / 1e6
        if (
            row["proved"]
            or row["checked"] != count
            or len(row["errors"]) != errors
            or row["typechecked"] != (errors == 0)
        ):
            raise RuntimeError(str(row)[:500])
        return ms

    start = time.perf_counter_ns()
    with subprocess.Popen(
        ["gilt", "workspace", "modules.json"],
        cwd=root,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:
        try:
            clean = receive(start, 4500, 0)
            for _ in range(rounds):
                for name, index, text, count, errors in [
                    ("body", 0, source(0, "x + 0"), 1, 0),
                    ("signature", 0, source(0).replace("m0_0(", "renamed("), 50, 49),
                    ("restore", 0, source(0), 50, 0),
                    ("invalid", 4499, source(4499, "undefinedbenchmarkname"), 1, 1),
                    ("repair", 4499, source(4499), 1, 0),
                ]:
                    (root / f"{index}.gilt").write_text(text)
                    start = time.perf_counter_ns()
                    proc.stdin.write(json.dumps([index]) + "\n")
                    proc.stdin.flush()
                    samples[name].append(receive(start, count, errors))
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("workspace failed")
    return {
        "tool": tool,
        "lines": lines,
        "files": 4500,
        "functions": 94500,
        "source_bytes": size,
        "rounds": rounds,
        "cold_ms": clean,
        "peak_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        "samples_ms": samples,
        "summary_ms": {name: stats(values) for name, values in samples.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = run(Path(tmp), 10)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
