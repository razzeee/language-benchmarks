import argparse
import json
import os
import re
import shutil
import tempfile
import time
import urllib.request
from pathlib import Path

from bench import ROOT, measure, summarize, version
from workloads import digest

PIN = "a093f1b164ce82a11b5e2d418816631dace3a19e"
BASE = f"https://raw.githubusercontent.com/anomalyco/blood-benchmarks/{PIN}/results/v0.0.17/"
HASHES = {
    "cli-suite": "954f9f6a31d475bff5c98474999e8f5384006b67273a52593990503f848f0321",
    "film-cli6": "307b7b8b888c27869eebe9ce21f16e17a53a089d02c4c8337843d67e339664ab",
    "zlib": "7c61eecdae02d8889376524559e29b2cc3f3d18dc39ee8a3ea74edf635bab02b",
    "json": "0ef2801e9cdbddaaa7d44b4fa213508ddd5c042c56cf27bcde1e3cbeefda1f25",
    "image": "a75f9a5df02b4f644e41c0be627a647a6abee7f7b0df4dc6c150f7769ed6814f",
    "float-parse": "104c099c9fbbf0505a99448aefd281a5441f64595a45bf10b5d81918c2f14a41",
    "wasm-sizes": "38803538a3051e875e2ebe3bf085eac65da1c9be904952e99d106e2bfaff313e",
}
PASSES = {
    "zlib": r"^\S+\s+(?:zc|zd)\s+(\d+)\s+\d+\s",
    "json": r"\s(\d+)$",
    "image": r"^\S+\s+(?:dec|dec_lossy|enc_\w+)\s+(\d+)\s+",
    "float-parse": r"\s--iters\s+(\d+)\b",
}
LOG_ID = "corpus_log_regex_1t_pipe"
PATTERN = "svc-(0[0-9]|1[0-5]).*ms=[89][0-9]{2}"
LOG_HASH = "5cd8bb327d8124c941add4ff761722957628528ea7ac02b142b62b2ff62663a4"
OUTPUT_HASH = "ddf22ccd0ed11ebbf06c36470c816a7ebd2d9a10dd953b90d7ec583e90e2e0d5"
OUTPUT_BLAKE3 = "d6c83699f71ac82657152fee3c2dcb5704a3e2ac70318f4e01983376875f1900"


def receipt(name):
    url = BASE + name + ".json"
    if name == "wasm-sizes":
        url = "https://raw.githubusercontent.com/anomalyco/blood/v0.0.21/site/wasm-sizes.json"
    path = ROOT / ".cache" / PIN / (name + ".json")
    if path.exists():
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
    if digest(data) != HASHES[name]:
        raise ValueError(f"unrecognized receipt: {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(data)
    return json.loads(data)


def comparison(name, key, run, blood, rival):
    arms = {a["name"]: a for a in run["results"]}
    b, r = arms[blood], arms[rival]
    cfg = run["config"]
    if not (
        run["parity_checked"]
        and run["parity_ok"]
        and cfg["locked"]
        and cfg["hw"]
        and cfg["runs"] == 10
        and run["host"]["os"] == "Linux"
        and run["host"]["arch"] == "x86_64"
        and b["is_baseline"] != r["is_baseline"]
        and all(a["parity"]["matches_baseline"] for a in arms.values())
        and not (b["disqualified"] or r["disqualified"])
    ):
        raise ValueError(key)

    def passes(arm):
        return int(re.search(PASSES[name], arm["command"])[1]) if name in PASSES else 1

    n = passes(b)
    if n < 1 or n != passes(r):
        raise ValueError(key)
    bt, rt = [a["stats"]["median_s"] * 1000 / n for a in (b, r)]
    verdict = next(iter((r if b["is_baseline"] else b)["speedup"]))
    expected = "Slower" if (bt < rt) == b["is_baseline"] else "Faster"
    if verdict not in (expected, "Inconclusive"):
        raise ValueError(key)
    tie = verdict == "Inconclusive" or (bt < rt) != (
        b["hw"]["cycles_median"] < r["hw"]["cycles_median"]
    )
    return {
        "suite": name,
        "workload": key,
        "blood": blood,
        "rival": rival,
        "passes": n,
        "blood_ms": bt,
        "rival_ms": rt,
        "tie": tie,
        "rival_over_blood": rt / bt,
    }


def targets():
    rows = []
    for name in HASHES:
        data = receipt(name)
        if name == "wasm-sizes":
            wasm = data
            continue
        if data["source"]["tag"] != "v0.0.17":
            raise ValueError(name)
        runs = data.get("runs")
        if name == "cli-suite":
            keys = [
                (k, "bgrep", "rg")
                for k in (
                    LOG_ID,
                    "compiler_pub_fn_1t_pipe",
                    "corpus_tree_count_mt_nosort",
                    "compiler_pub_fn_mt",
                    "compiler_lineage_mt",
                    "compiler_rare_mt",
                )
            ]
        elif name == "film-cli6":
            runs = {w["id"]: w["bbench"] for w in data["workloads"]}
            keys = [("bjq_array_select", "bjq", r) for r in ("jq-1.7", "jaq-3.2.0")]
            keys.extend(("bawk_tsv_sum", "bawk", r) for r in ("gawk", "mawk"))
        elif name == "zlib":
            keys = [
                ("zlib_" + k, "blood-deflate", "libdeflate")
                for k in ("compress_l1", "compress_l6", "compress_l9", "decompress")
            ]
        elif name == "json":
            keys = [
                ("stream_" + k, "blood-pull-rel", "simdjson-od-reuse")
                for k in ("gsoc", "canada", "citm", "twitter")
            ]
        elif name == "float-parse":
            keys = [
                ("direct_" + k, "blood-thin", "ff-memchr")
                for k in ("canada_it20", "hard_it5", "mesh_it20")
            ]
        else:
            if not data["parity"]["decode_all_6_maxd0_sse0"]:
                raise ValueError(name)
            keys = [
                (k, "blood-image", "libjpeg-turbo" if "jpg" in k else "libwebp")
                for k in (
                    "dec_photo_4k_jpg420",
                    "dec_ui_4k_vp8l",
                    "dec_photo_4k_vp8",
                    "enc_photo_4k_jpg420",
                )
            ]
        rows.extend(comparison(name, k, runs[k], b, r) for k, b, r in keys)
    return {
        "schema": 1,
        "source": "published",
        "pin": PIN,
        "sha256": HASHES,
        "version": "0.0.17",
        "rows": rows,
        "wasm": wasm,
    }


def make_log(path):
    words = [
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
        "zeta",
        "eta",
        "theta",
        "iota",
        "kappa",
        "lambda",
        "mu",
    ]
    x, y = 7, 11
    expected = bytearray()
    with path.open("xb") as f:
        for i in range(500000):
            x, y = (251 * x + 11) % 32749, (241 * y + 7) % 32719
            value = x * 32719 + y
            level = {0: "ERROR", 1: "WARN", 2: "DEBUG"}.get(value % 20, "INFO")
            service, ms = value % 32, 1 + value % 900
            line = (
                f"2026-12-10T12:{i // 60 % 60:02}:{i % 60:02}Z level={level} svc=svc-{service:02} "
                f"host=node-{value % 128:03} req={i:07} ms={ms:03} trace={value:08x} "
                f"msg={words[value % 12]}{' NEEDLE_A' if i % 997 == 0 else ''}\n"
            ).encode()
            f.write(line)
            if service < 16 and ms >= 800:
                expected.extend(line)
    if (
        digest(path.read_bytes()) != LOG_HASH
        or digest(expected) != OUTPUT_HASH
        or len(expected) != 2835982
        or expected.count(b"\n") != 28166
    ):
        raise ValueError("fixture differs from the published workload")
    return bytes(expected)


def grep(extra, gilt=False):
    os.environ.update(LC_ALL="C", BGREP_NO_CACHE="1")
    os.environ.pop("RIPGREP_CONFIG_PATH", None)
    commands = {
        tool: f"{tool} {flag} {PATTERN} log50m.txt"
        for tool, flag in [("bgrep", "-j1"), ("rg", "-j1"), ("grep", "-E")]
    }
    if extra:
        if (
            not extra.is_file()
            or not os.access(extra, os.X_OK)
            or any(c.isspace() or c == ";" for c in str(extra.resolve()))
        ):
            raise ValueError("use an executable path without whitespace or semicolons")
        commands["candidate"] = f"{extra.resolve()} -j1 {PATTERN} log50m.txt"
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        expected = make_log(d / "log50m.txt")
        if gilt:
            src = (ROOT / "kernels/log.gilt").read_bytes()
            (d / "log.gilt").write_bytes(src)
            build = measure(d, "gilt runtime log.gilt --out out")
            commands["gilt-fixed"] = f"{d}/out/program -j1 {PATTERN} log50m.txt"
        for name, cmd in commands.items():
            path = shutil.which(cmd.split()[0])
            if not path:
                rows[name] = {"status": "missing-tool"}
                continue
            rows[name] = {
                "status": "matched",
                "tool": version("gilt") if name == "gilt-fixed" else version(path),
                "binary_bytes": Path(path).stat().st_size,
                "binary_sha256": digest(Path(path).read_bytes()),
                "samples": [],
            }
            if name == "gilt-fixed":
                rows[name].update(source_sha256=digest(src), build=build)
        names = [n for n in commands if rows[n]["status"] == "matched"]
        if len(names) < 2:
            raise ValueError("need at least two grep tools")
        for i in range(-3, 10):
            for name in names if i % 2 == 0 else reversed(names):
                timing = measure(d, commands[name], expected=expected)
                if i >= 0:
                    rows[name]["samples"].append({"execute": timing})
        for name in names:
            rows[name]["summary"] = summarize(rows[name]["samples"])
    return {
        "schema": 1,
        "tier": "exploratory",
        "workload": LOG_ID,
        "pattern": PATTERN,
        "input_sha256": LOG_HASH,
        "published_output_blake3": OUTPUT_BLAKE3,
        "output_sha256": digest(expected),
        "matches": 28166,
        "warmups": 3,
        "rounds": 10,
        "order": "alternating",
        "rows": rows,
        "load_end": os.getloadavg(),
        "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["targets", "grep"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--gilt", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    result = targets() if args.task == "targets" else grep(args.candidate, args.gilt)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
