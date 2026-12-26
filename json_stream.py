import argparse
import json
import os
import random
import struct
import tempfile
from pathlib import Path

from bench import ROOT, measure, version
from search import timed
from workloads import digest

FIXTURES = {
    "canada.json": "f83b3b354030d5dd58740c68ac4fecef64cb730a0d12a90362a7f23077f50d78",
    "citm_catalog.json": "a73e7a883f6ea8de113dff59702975e60119b4b58d451d518a929f31c92e2059",
    "gsoc-2018.json": "72f1ef4898d88049da856c2ab8f4ec3e2c968ce209b2bbfd16cef842eb2e185f",
    "twitter.json": "30721e496a8d73cfc50658923c34eb2c0fbe15ee6835005e43ee624d8dedf200",
}


def oracle(data, runs):
    class ObjectPairs(list):
        pass

    mask = (1 << 64) - 1
    fields = "objs arrs keys strs nums trues falses nulls key_bytes str_bytes key_hash str_hash num_bits_sum"
    stats = dict.fromkeys(fields.split(), 0)

    def string(value, key):
        raw = value.encode()
        h = 14695981039346656037
        for b in raw:
            h = ((h ^ b) * 1099511628211) & mask
        stats[key + "_hash"] += h
        stats[key + "_bytes"] += len(raw)
        stats[key + "s"] += 1

    def visit(value):
        if isinstance(value, ObjectPairs):
            stats["objs"] += 1
            for k, v in value:
                string(k, "key")
                visit(v)
        elif isinstance(value, list):
            stats["arrs"] += 1
            for v in value:
                visit(v)
        elif isinstance(value, str):
            string(value, "str")
        elif value is None or isinstance(value, bool):
            stats[json.dumps(value) + "s"] += 1
        else:
            stats["nums"] += 1
            stats["num_bits_sum"] += struct.unpack("<Q", struct.pack("<d", value))[0]

    visit(json.loads(data, object_pairs_hook=ObjectPairs, parse_int=float))
    result = f"iters={runs}"
    for k, v in stats.items():
        number = v * runs & mask
        result += (
            " "
            + k
            + "="
            + (f"{number:016x}" if k.endswith(("hash", "sum")) else str(number))
        )
    return (result + "\n").encode()


def benchmark(root, rounds, runs):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        return run(root, rounds, runs, Path(tmp).relative_to(root) / "json-out")


def run(root, rounds, runs, out):
    os.environ.update(GOMAXPROCS="1", LC_ALL="C")
    rng = random.Random(741)
    src = ROOT / "kernels/json.gilt"
    build = measure(root, ["gilt", "runtime", str(src), "--out", str(out)])
    binaries = {
        "gilt": [str(out / "program")],
        "blood": ["./blood-json", "pull"],
        "go": ["./go-json", "decoder"],
        "simdjson": ["./simdjson-bench", "ondemand-reuse"],
    }
    groups = {}
    for file, h in FIXTURES.items():
        data = (root / file).read_bytes()
        if digest(data) != h:
            raise ValueError(file)
        commands = {k: cmd + [file, str(runs)] for k, cmd in binaries.items()}
        groups[file] = timed(root, commands, oracle(data, runs), False, rng, rounds)
    return {
        "tier": "exploratory",
        "groups": groups,
        "iterations": runs,
        "build": build,
        "inputs": FIXTURES,
        "source": digest(src.read_bytes()),
        "tools": {k: version(k) for k in ("gilt", "blood", "go", "g++")},
        "binaries": {
            k: digest((root / cmd[0]).read_bytes()) for k, cmd in binaries.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--iterations", type=int, default=3)
    args = parser.parse_args()
    result = benchmark(args.root, args.rounds, args.iterations)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
