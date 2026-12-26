import argparse
import json
import math
import tomllib
from pathlib import Path

from workloads import digest

REVISION = "0e90979cd3e180ba52350dc0aea21c9154237f90"
LATEST = "v0.0.17"


def documents(node, path=()):
    if isinstance(node, dict):
        if node.get("schema") == "bbench.v1" and isinstance(node.get("results"), list):
            yield path, node
            return
        items = node.items()
    elif isinstance(node, list):
        items = enumerate(node)
    else:
        return
    for key, child in items:
        yield from documents(child, (*path, key))


def arm(row):
    seconds = row["stats"]["median_s"]
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError(row["name"])
    return {
        "name": row["name"],
        "ms": seconds * 1000,
        "noisy": any("noisy" in s.lower() for s in row.get("warnings") or []),
        "disqualified": row["disqualified"],
        "rss_bytes": (row.get("resources") or {}).get("peak_rss_median_bytes"),
        "baseline": row.get("is_baseline"),
    }


def catalog(root):
    files = {}
    suites = {}
    for folder in sorted((root / "benches").iterdir()):
        if not folder.is_dir():
            continue
        path = folder / "bench.toml"
        data = tomllib.loads(path.read_text()) if path.exists() else {}
        meta = data.get("benchmark", data)
        if not isinstance(meta, dict):
            meta = data
        if path.exists():
            files[str(path.relative_to(root))] = digest(path.read_bytes())
        suites[folder.name] = {
            "title": meta.get("title", folder.name),
            "category": meta.get("category"),
            "runner": (folder / "run.sh").is_file(),
        }
    versions = {}
    receipts = {}
    for path in sorted((root / "results").rglob("*.json")):
        rel = str(path.relative_to(root))
        raw = path.read_bytes()
        files[rel] = digest(raw)
        data = json.loads(raw)
        version = path.relative_to(root / "results").parts[0]
        runs = versions.setdefault(version, [])
        receipts[rel] = {"schema": data.get("schema"), "documents": 0}
        for location, doc in documents(data):
            runs.append(
                {
                    "file": rel,
                    "path": location,
                    "checked": doc.get("parity_checked"),
                    "parity": doc.get("parity_ok"),
                    "arms": [arm(row) for row in doc["results"]],
                }
            )
            receipts[rel]["documents"] += 1
    latest = versions[LATEST]
    arms = [a for run in latest for a in run["arms"]]
    counts = (
        len(suites),
        len(receipts),
        len(latest),
        len(arms),
        sum(a["noisy"] for a in arms),
        sum(bool(r["checked"]) for r in latest),
    )
    if counts != (42, 162, 235, 887, 564, 233):
        raise ValueError(f"unexpected upstream coverage: {counts}")
    return {
        "revision": REVISION,
        "files": files,
        "suites": suites,
        "receipts": receipts,
        "versions": versions,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = catalog(args.root)
    if (
        args.output.exists()
        and json.loads(args.output.read_text())["files"] != result["files"]
    ):
        raise ValueError("upstream files changed")
    args.output.write_text(
        json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n"
    )
