import argparse
import json
import math
import tomllib
from pathlib import Path

from workloads import digest

REVISION = "0e90979cd3e180ba52350dc0aea21c9154237f90"
LATEST = "v0.0.17"
GAPS = {
    "1brc": "The reduced fixture uses three stations. Match Blood's key distribution and row count.",
    "blood-test": "Match test discovery, assertions and process startup.",
    "bob-3d": "Freeze the scene and compare rendered frames.",
    "brotli": "Compare decoded bytes on the same compressed corpus.",
    "bsqlite": "Replay the same transactions and compare query results.",
    "bvr41": "Map the 41 rival cases to independent expected outputs.",
    "clbg-kernels": "Only Fannkuch N=10 has a local adapter. Check the other kernels.",
    "cli-suite": "Search covers selected commands. The compiler snapshot differs. Match the remaining tools.",
    "compile-scale": "Split uses different file chains and edits. Replay the upstream project sizes.",
    "compile-time": "Match build steps and cache state across compilers.",
    "csv": "The local fixture compares gilt and Python. Match Blood's quoting and rejection rules.",
    "float-url": "Compare float bits and parsed URL components.",
    "grep": "The CLI subset omits the full Linux and OpenSubtitles search corpus.",
    "http": "Match request payloads and validate response bodies.",
    "http-c10k": "Reproduce the concurrency barrier and count completed requests.",
    "image": "Check decoded pixels per codec.",
    "json": "Local checks cover event traversal only. Check DOM and typed decoding separately.",
    "lossless": "Compare decoded audio samples and video frames.",
    "lz4": "Check block and frame round trips separately.",
    "markdown": "Compare rendered output under the same extension rules.",
    "ninja": "Match build graphs and verify rebuilt targets.",
    "order-book": "Replay orders and compare fills and remaining depth.",
    "parquet": "Verify projected values and nulls by column.",
    "pdf-toolkit": "Check page counts and extracted text.",
    "proto": "Compare wire bytes and decoded messages.",
    "ray-tracer": "Render the same stairs scene and check pixels.",
    "regex": "CLI search uses different tools. Compare engine match offsets.",
    "related-post-gen": "Match corpus size and tie breaking for related posts.",
    "scheduler": "Match task limits and count completed tasks.",
    "smhasher3-hash": "Check hash vectors at each message size.",
    "svg-render": "Compare raster output at fixed dimensions.",
    "temporal-mini": "Replay workflow histories and check final states.",
    "toml": "Check parsed values and comment preservation.",
    "tree-sitter": "Compare fresh trees and trees after identical edits.",
    "wasm": "Published sizes omit runtime checks. Validate both engines.",
    "wasm-opt": "Check module behavior before and after optimization.",
    "wireguard": "Verify packet round trips on matched payloads.",
    "workflows-10k": "Check retries and committed results per workflow.",
    "yaml": "Match parser schemas and compare decoded values.",
    "zlib": "Match compression levels and check decompressed bytes.",
    "zoekt": "Build the same index and compare search hits.",
    "zstd": "Match compression settings and verify round trips.",
}


def receipt_suite(path):
    name = Path(path).stem
    for prefix, suite in (
        ("clbg-", "clbg-kernels"),
        ("film-cli6", "cli-suite"),
        ("float-parse", "float-url"),
        ("url-parse", "float-url"),
    ):
        if name.startswith(prefix):
            return suite
    if name in GAPS:
        return name
    for suite in GAPS:
        if name.startswith(suite + "-"):
            return suite
    raise ValueError(f"unclassified receipt: {path}")


def coverage(data):
    if digest(json.dumps(data["files"], sort_keys=True).encode()) != (
        "9b10197baa605fe223a6ae7de216fefd566b461447b2455988d400b30a377516"
    ):
        raise ValueError("upstream file digest manifest changed")
    difference = data["suites"].keys() ^ GAPS.keys()
    if data["revision"] != REVISION or difference:
        raise ValueError(f"expected {REVISION}, suite differences: {sorted(difference)}")
    if digest(json.dumps(data, sort_keys=True).encode()) != (
        "5548e2d9be8b955549ed7310553d40e478aa92eb258c881126708f568de2d371"
    ):
        raise ValueError(f"historical catalog differs from {REVISION}")
    rows = {
        key: dict(runner=data["suites"][key]["runner"], files=0, documents=0,
                  unchecked=0, failed=0, noisy=0, disqualified=0, gap=gap)
        for key, gap in GAPS.items()
    }
    files = {}
    for path in data["receipts"]:
        if path == "results/v0.0.12-main-std/post-merge-verify.json":
            continue
        files[path] = rows[receipt_suite(path)]
        files[path]["files"] += 1
    for docs in data["versions"].values():
        for doc in docs:
            row = files[doc["file"]]
            row["documents"] += 1
            if doc["checked"] is not True:
                row["unchecked"] += 1
            elif doc["parity"] is not True:
                row["failed"] += 1
            for flag in ("noisy", "disqualified"):
                row[flag] += sum(bool(arm[flag]) for arm in doc["arms"])
    return rows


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
    result = {
        "revision": REVISION,
        "files": files,
        "suites": suites,
        "receipts": receipts,
        "versions": versions,
    }
    coverage(result)
    return result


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
