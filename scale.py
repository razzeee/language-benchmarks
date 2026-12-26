import argparse
import json
import random
import subprocess
import tempfile
from pathlib import Path

from bench import POLICY, measure, summarize, version, write_files
from workloads import digest, policy

FUNCTIONS = {
    "gilt": (
        "policy.gilt",
        "fn ruleN(active:bool,epoch:u8,ticket:u8) -> bool { EXPR }",
    ),
    "blood": (
        "main.blood",
        "pub fn ruleN(active:bool,epoch:u8,ticket:u8) -> bool { EXPR }",
    ),
    "rust": (
        "main.rs",
        "pub fn ruleN(active:bool,epoch:u8,ticket:u8) -> bool { EXPR }",
    ),
    "c": (
        "main.c",
        "bool ruleN(bool active,unsigned char epoch,unsigned char ticket){ return EXPR; }",
    ),
    "typescript": (
        "policy.mts",
        "export function ruleN(active:boolean,epoch:number,ticket:number):boolean { return EXPR; }",
    ),
}


def sources(lang, count, last):
    filename, template = FUNCTIONS[lang]
    files = policy(lang)
    lines = []
    for i in range(count):
        body = last if i == count - 1 else "active && (epoch == ticket)"
        lines.append(template.replace("N", str(i)).replace("EXPR", body))
    files[filename] += "\n".join(lines) + "\n"
    return files


def run(lang, count, row):
    check = POLICY[lang][0]
    original = sources(lang, count, "active && (epoch == ticket)")
    edited = sources(lang, count, "active && (ticket == epoch)")
    invalid = sources(lang, count, "undefinedbenchmarkname")
    filename = FUNCTIONS[lang][0]
    data = original[filename].encode()
    row.update(source_bytes=len(data), source_sha256=digest(data), command=check)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        write_files(d, original)
        clean = measure(d, check)
        write_files(d, edited)
        edit = measure(d, check)
        write_files(d, invalid)
        try:
            measure(d, check)
        except RuntimeError as err:
            if "undefinedbenchmarkname" not in str(err).lower():
                raise
        else:
            raise ValueError("checker accepted an undefined name in the last function")
        row["samples"].append({"check_clean": clean, "check_edit": edit})


def scale(sizes, rounds):
    rng = random.Random(41)
    tools = {lang: version(POLICY[lang][0].split()[0]) for lang in FUNCTIONS}
    results = []
    for count in sizes:
        rows = {
            lang: {"samples": [], "status": "pending" if tool else "missing-tool"}
            for lang, tool in tools.items()
        }
        for _ in range(rounds):
            for lang in rng.sample(list(rows), len(rows)):
                row = rows[lang]
                if row["status"] != "pending":
                    continue
                try:
                    run(lang, count, row)
                except (
                    OSError,
                    ValueError,
                    RuntimeError,
                    subprocess.TimeoutExpired,
                ) as err:
                    row.update(status="error", error=str(err))
        for row in rows.values():
            if row["status"] == "pending":
                row.update(status="check-only", summary=summarize(row["samples"]))
        results.append({"added_functions": count, "rows": rows})
    return {
        "schema": 1,
        "tier": "exploratory",
        "tools": tools,
        "rounds": rounds,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 10000])
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if args.output.exists() or min(args.sizes) < 1 or args.rounds < 1:
        parser.error("use positive sizes, positive rounds and a new output file")
    result = scale(args.sizes, args.rounds)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    if any(
        row["status"] == "error"
        for s in result["results"]
        for row in s["rows"].values()
    ):
        raise SystemExit(1)
