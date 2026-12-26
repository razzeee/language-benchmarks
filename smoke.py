import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from workloads import corpus, digest


ROOT = Path(__file__).resolve().parent
LANGUAGES = ("gilt", "blood", "rust", "c")


def validate(report, identity):
    suite, = report["suites"]
    inputs, answers = corpus()
    if (suite["task"] != "publish" or suite["rounds"] != 3 or suite["input_rows"] != 131072
            or suite["input_sha256"] != digest(inputs) or suite["output_sha256"] != digest(answers)):
        raise ValueError("unexpected publication workload or round count")
    if suite["tools"]["gilt"] != identity:
        raise ValueError("gilt binary differs from the release build")
    rows = suite["rows"]
    for language in LANGUAGES:
        row = rows.get(language, {})
        if row.get("status") != "matched" or len(row["samples"]) != 3:
            reason = row.get("missing") or row.get("error") or row.get("status", "absent")
            raise ValueError(f"{language}: expected three matching rounds, got {reason}")
    if (set(rows) != set(LANGUAGES) or len(suite["order"]) != 3
            or any(sorted(order) != sorted(LANGUAGES) for order in suite["order"])):
        raise ValueError("incomplete or unexpected language selection")


def release(root):
    result = subprocess.run(
        ["cargo", "build", "--release", "--locked", "--bin", "gilt",
         "--message-format=json-render-diagnostics"],
        cwd=root, text=True, stdout=subprocess.PIPE, check=True,
    )
    binary, = (Path(item["executable"]) for item in map(json.loads, result.stdout.splitlines())
               if item["reason"] == "compiler-artifact" and item.get("executable")
               and item["target"]["name"] == "gilt")
    return binary


def revision(root):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    return {"revision": git("rev-parse", "HEAD"),
            "tracked_changes": bool(git("status", "--porcelain", "-uno"))}


def main():
    parser = argparse.ArgumentParser(description="Build gilt and verify the four-language publication benchmark")
    parser.add_argument("--gilt-root", type=Path, default=os.getenv("GILT_ROOT", ROOT.parent / "gilt"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or Path(tempfile.mkdtemp(prefix="split-")) / "policy.json"
    if output.exists():
        parser.error("use a new receipt path")
    root = args.gilt_root.resolve()
    if not (root / "Cargo.toml").is_file():
        parser.error("set GILT_ROOT or pass --gilt-root pointing to the gilt checkout")
    provenance = revision(root)
    binary = release(root)
    identity = "sha256:" + digest(binary.read_bytes())
    env = dict(os.environ, PATH=f"{binary.parent}{os.pathsep}{os.environ['PATH']}")
    if shutil.which("gilt", path=env["PATH"]) != str(binary):
        raise ValueError("release compiler is not first on PATH")
    print(f"Receipt: {output}", flush=True)
    result = subprocess.run([sys.executable, ROOT / "bench.py", output, "--tasks", "publish",
                             "--languages", *LANGUAGES, "--rounds", "3"], env=env)
    if not output.is_file():
        raise ValueError("runner did not produce a receipt")
    report = json.loads(output.read_text())
    report["gilt_build"] = {**provenance, "binary": identity}
    output.write_text(json.dumps(report, indent=2) + "\n")
    validate(report, identity)
    result.check_returncode()
    if revision(root) != provenance or "sha256:" + digest(binary.read_bytes()) != identity:
        raise ValueError("compiler checkout or binary changed during the benchmark")
    print(f"gilt {provenance['revision']} {identity}")
    print("gilt, Blood, Rust and C matched all 131,072 inputs in each of three rounds.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"smoke: {error}")
