import argparse
import json
import random
import subprocess
import tempfile
from pathlib import Path

from bench import measure, summarize, version


def source(flags):
    params = "".join(f", gate{i}: bool" for i in range(flags))
    guard = "".join(f"gate{i} && " for i in range(flags))
    return f"""fn allowed(x: u8{params}) -> bool
    ensures result == ({guard}x >= 48 && x <= 57);
{{
    {guard}x >= 48 && x < 58
}}
"""


def compare(root, rounds):
    rng = random.Random(971)
    groups = {}
    for flags in (0, 2, 4, 6, 7, 8):
        program = source(flags)
        path = root / "policy.gilt"
        count = 256 << flags
        rows = {}
        for mode, name in [("prove", "SMT"), ("check", "Exhaustive")]:
            cmd = ["gilt", mode, path.name, "--json"]
            path.write_text(program.replace("x < 58", "x < 57"))
            bad = subprocess.run(
                cmd, cwd=root, capture_output=True, timeout=30, check=False
            )
            diag = json.loads(bad.stdout)["diagnostics"][0]
            witness = {"x": 57, **{f"gate{i}": True for i in range(flags)}}
            if (
                not bad.returncode
                or diag["code"] != "postcondition"
                or diag["counterexample"] != witness
            ):
                raise ValueError(diag)
            path.write_text(program)
            good = json.loads(subprocess.check_output(cmd, cwd=root, timeout=30))
            fn = good["functions"][0]
            if good["status"] != "passed" or fn["status"] != "verified":
                raise ValueError(good)
            if mode == "prove":
                if fn["non_vacuity"] != "sat" or fn["counterexample_query"] != "unsat":
                    raise ValueError(fn)
                solver = good["solver"]
            elif fn["admitted_inputs"] != count:
                raise ValueError(fn)
            rows[name] = {
                "command": " ".join(cmd),
                "status": "check-only",
                "samples": [],
            }
        order = []
        for _ in range(rounds):
            order.append(rng.sample(list(rows), len(rows)))
            for name in order[-1]:
                row = rows[name]
                row["samples"].append({"prove": measure(root, row["command"])})
        for row in rows.values():
            row["summary"] = summarize(row["samples"])
        groups[count] = {
            "rows": rows,
            "order": order,
            "rounds": rounds,
            "source": program,
            "witness": witness,
        }
    return {"tool": version("gilt"), "solver": solver, "groups": groups}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = compare(Path(tmp), 10)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
