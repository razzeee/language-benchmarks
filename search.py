import argparse
import json
import os
import random
import shutil
import tempfile
from pathlib import Path

from bench import ROOT, measure, summarize, version
from blood import LOG_ID, PATTERN, make_log
from efficiency import packages
from workloads import digest


def tree(root):
    rows = []
    for n in range(10000):
        ext = (["log"] * 4 + ["txt"] * 3 + ["blood"] * 2 + ["json"])[n % 10]
        name = f"tree/d{n // 100:02}/file_{n % 100:03}.{ext}"
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        if n % 37 == 0:
            path.write_text(f"alpha beta gamma\nNEEDLE_A file {n}\n")
            rows.append(f"{name}:1\n")
        else:
            path.write_text(f"alpha beta gamma delta {n}\n")
    return "".join(rows).encode()


def timed(root, commands, expected, unordered, rng, rounds):
    zones = {}
    max_watts = 0
    unavailable = "collection disabled"
    if os.getenv("SPLIT_ENERGY", "0") != "0":
        try:
            max_watts = int(os.getenv("SPLIT_PACKAGE_MAX_WATTS", "0"))
            if max_watts <= 0:
                raise ValueError("SPLIT_PACKAGE_MAX_WATTS must be a positive integer")
            zones = packages()
            unavailable = None
        except (OSError, RuntimeError, ValueError) as exc:
            unavailable = f"{type(exc).__name__}: {exc}"
    load = os.getloadavg()[0]
    excluded = {}
    rows = {
        k: {"status": "matched", "command": " ".join(cmd), "samples": []}
        for k, cmd in commands.items()
    }
    order = []
    for i in range(-1, rounds):
        names = rng.sample(list(commands), len(commands))
        order.append(names)
        for name in names:
            sample = measure(
                root, commands[name], expected=expected, unordered=unordered,
                zones={} if unavailable else zones, max_watts=max_watts
            )
            if "energy_unavailable" in sample:
                unavailable = sample.pop("energy_unavailable")
                excluded["excluded_counter_elapsed_ns"] = sample.get("counter_elapsed_ns")
            if i >= 0:
                rows[name]["samples"].append({"execute": sample})
    for row in rows.values():
        if unavailable:
            for sample in row["samples"]:
                sample["execute"].pop("package_j", None)
        row["summary"] = summarize(row["samples"])
    return {
        "rows": rows,
        "order": order,
        **excluded,
        "validated_runs": rounds * len(commands),
        "loadavg_1m": load,
        "package_max_watts": max_watts if zones else None,
        **({"energy_unavailable": unavailable} if unavailable else {}),
        "package_ranges_uj": {name: limit for name, (_, limit) in zones.items()},
        **({"energy_reader": os.getenv("SPLIT_ENERGY_READER", "direct")} if zones else {}),
        "rounds": rounds,
        "warmups": 1,
        "sorted": unordered,
        "output_sha256": digest(expected),
        "output_bytes": len(expected),
    }


def search(root, source, rounds=10):
    os.environ.update(LC_ALL="C", BGREP_NO_CACHE="1")
    os.environ.pop("RIPGREP_CONFIG_PATH", None)
    rng = random.Random(812)
    shutil.copytree(source / "compiler", root / "compiler")
    src = ROOT / "kernels/search.gilt"
    shutil.copy(src, root)
    build = measure(root, "gilt runtime search.gilt --out out")
    groups = {}

    def run(name, flag, pattern, path, expected, single=False):
        opts = (["-j1"] if single else []) + ([flag] if flag else [])
        commands = {
            "gilt-pcre2": [
                "out/program",
                flag or "-p",
                pattern,
                path,
                "1" if single else "8",
            ],
            **{tool: [tool, *opts, pattern, path] for tool in ("bgrep", "rg")},
        }
        groups[name] = timed(
            root, commands, expected, path != "log50m.txt", rng, rounds
        )

    run(LOG_ID, "", PATTERN, "log50m.txt", make_log(root / "log50m.txt"), True)
    run("corpus_tree_count_mt_nosort", "-c", "NEEDLE_A", "tree", tree(root))
    sources = {}
    for key, pattern in [
        ("pub_fn", "pub fn"),
        ("lineage", "Lineage"),
        ("rare", "VM_MAX_BYTES"),
    ]:
        rows = []
        for file in sorted((root / "compiler").rglob("*")):
            if not file.is_file():
                continue
            data = file.read_bytes()
            name = str(file.relative_to(root))
            sources[name] = digest(data)
            for n, line in enumerate(data.split(b"\n"), 1):
                if pattern.encode() in line:
                    rows.append(f"{name}:{n}:".encode() + line + b"\n")
        expected = b"".join(sorted(rows))
        run(f"compiler_{key}_mt", "-n", pattern, "compiler", expected)
        if key == "pub_fn":
            run("compiler_pub_fn_1t_pipe", "-n", pattern, "compiler", expected, True)
    return {
        "tier": "exploratory",
        "groups": groups,
        "build": build,
        "source": digest(src.read_bytes()),
        "compiler_tree": digest(json.dumps(sources, sort_keys=True).encode()),
        "binary_bytes": (root / "out/program").stat().st_size,
        "tools": {k: version(k) for k in ("gilt", "bgrep", "rg", "pcre2-config")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = search(Path(tmp), args.source, args.rounds)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
