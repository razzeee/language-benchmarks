import argparse
import json
import os
import random
import tempfile
import time
from pathlib import Path

from bench import ROOT, measure, summarize, version
from workloads import digest

SOURCE = ROOT / "kernels/reverse.gilt"
PROVE = "gilt runtime reverse.gilt --verify"
RUN = "out/program 65536 32767"


def compare(rounds):
    source = SOURCE.read_bytes()
    rng = random.Random(41)
    modes = {"gilt-runtime": "gilt runtime reverse.gilt", "gilt-verified": PROVE}
    rows = {
        key: {"samples": [], "commands": ["", cmd + " --out out", RUN, "out/program"]}
        for key, cmd in modes.items()
    }
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    order = []
    code = set()
    binaries = set()
    for _ in range(rounds):
        order.append(rng.sample(list(modes), 2))
        for key in order[-1]:
            row = rows[key]
            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp)
                (d / "reverse.gilt").write_bytes(source)
                sample = {"compile_clean": measure(d, row["commands"][1])}
                report = json.loads((d / "out/build.json").read_text())
                proof = report["source_proof"]
                if report["source_sha256"] != digest(source):
                    raise ValueError("wrong source")
                if key == "gilt-verified":
                    if (
                        not proof
                        or proof["status"] != "passed"
                        or proof["loops"] != 2
                        or proof["u64_arguments"] != [1, 2]
                    ):
                        raise ValueError("missing loop proof")
                    if row.setdefault("proof", proof) != proof:
                        raise ValueError("proof changed across rounds")
                    sample["prove"] = measure(d, PROVE)
                elif proof is not None:
                    raise ValueError("unexpected proof")
                code.add(digest((d / "out/program.c").read_bytes()))
                binary = (d / "out/program").read_bytes()
                binaries.add(digest(binary))
                sample["artifact_bytes"] = len(binary)
                sample["workspace_bytes"] = sum(
                    p.stat().st_size for p in d.rglob("*") if p.is_file()
                )
                for n, i in [
                    (0, 0),
                    (1, 0),
                    (7, 3),
                    (8, 7),
                    (8, 8),
                    (65536, 0),
                    (65536, 65535),
                    (65537, 0),
                    (2**64 - 1, 2**64 - 1),
                ]:
                    count, probe = n % 65537, i % 65536
                    expected = count - 1 - probe if probe < count else 0
                    measure(
                        d, f"out/program {n} {i}", expected=f"{expected}\n".encode()
                    )
                sample["execute"] = measure(d, RUN, expected=b"32768\n")
                row["samples"].append(sample)
    if len(code) != 1:
        raise ValueError("C output differs between modes")
    for row in rows.values():
        row.update(status="matched", summary=summarize(row["samples"]))
    return {
        "schema": 1,
        "tier": "exploratory",
        "task": "reverse",
        "source_sha256": digest(source),
        "started_utc": started,
        "c_sha256": code.pop(),
        "binary_sha256": sorted(binaries),
        "proof_command": PROVE,
        "tools": {
            "gilt": version("gilt"),
            "gcc": version("gcc"),
            "solver": version(os.getenv("GILT_Z3", os.getenv("PROOF_Z3", "z3"))),
        },
        "rounds": rounds,
        "order": order,
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    if args.rounds < 1 or args.output.exists():
        parser.error("use positive rounds and a new output file")
    results = compare(args.rounds)
    with args.output.open("x") as f:
        json.dump(results, f, indent=2)
        f.write("\n")
