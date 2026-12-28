import argparse
import json
import math
import os
import platform
import random
import resource
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from efficiency import COUNTER_ERRORS, counters, joules
from workloads import REV, corpus, digest, policy, upstream

ROOT = Path(__file__).resolve().parent
TS = "tsc --strict --skipLibCheck --module nodenext --target ES2022 policy.mts"
BLOOD = "blood --db .db"
ELM = "elm make Main.elm +RTS -N1 -RTS"
GILT = "gilt build policy.gilt --baseline trusted.json --target"
POLICY = {
    "gilt": (
        "gilt samples policy.gilt",
        GILT + " native --out out",
        "out/program",
        "out/program",
    ),
    "gilt-wasm": (
        "gilt samples policy.gilt",
        GILT + " wasm --out out",
        "node host.mjs",
        "out/program.wasm host.mjs",
    ),
    "gilt-js": (
        "gilt samples policy.gilt",
        GILT + " web --out out",
        "node host.mjs",
        "out/program.mjs host.mjs",
    ),
    "blood": (
        BLOOD + " check",
        BLOOD
        + " build --release policy --emit cdylib -o policy.so;gcc -O3 host.c ./policy.so -o app",
        "./app",
        "app policy.so",
    ),
    "blood-wasm": (
        BLOOD + " check",
        BLOOD
        + " build --release policy --emit cdylib --target wasm32-unknown -o policy.wasm",
        "node host.mjs",
        "policy.wasm host.mjs",
    ),
    "rust": (
        "rustc --emit metadata main.rs",
        "rustc -O main.rs -o app",
        "./app",
        "app",
    ),
    "verus": (
        "verus --no-cheating main.rs",
        "verus --no-cheating --compile main.rs -O -o app",
        "./app",
        "app",
    ),
    "c": ("gcc -fsyntax-only main.c", "gcc -O3 main.c -o app", "./app", "app"),
    "cpp": ("g++ -fsyntax-only main.cpp", "g++ -O3 main.cpp -o app", "./app", "app"),
    "go": ("go vet main.go", "go build -o app main.go", "./app", "app"),
    "typescript": (TS + " --noEmit", TS, "node host.mjs", "policy.mjs host.mjs"),
    "elm": (
        ELM + " --output=/dev/null",
        ELM + " --optimize --output=app.js",
        "node host.cjs",
        "app.js host.cjs",
    ),
    "roc": ("roc check Policy.roc", "", "", ""),
    "bend": ("bend Policy.bend --check-only", "", "", ""),
    "mojo": ("mojo build --emit object policy.mojo -o policy.o", "", "", ""),
    "valen": ("", "valec build --no-std main=src", "./build/main", "build/main"),
    "lean": ("lean Policy.lean", "", "", ""),
}
FANNKUCH = {
    "gilt": ("", "gilt runtime main.gilt --out out", "out/program 10", "out/program"),
    "blood": (
        "",
        BLOOD + " build --release fannkuch_redux.main -o app",
        "./app 10",
        "app",
    ),
    "c": ("", "clang -O3 -march=x86-64-v3 c/main.c -o app", "./app 10", "app"),
}
PROVE = "gilt prove policy.gilt --baseline trusted.json"


def write_files(directory, files):
    for name, text in files.items():
        file = directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists() or file.read_text() != text:
            file.write_text(text)


def measure(directory, command, data=b"", expected=None, *, unordered=False, zones=None,
            max_watts=0):
    elapsed = peak = 0
    cpu = energy = counter_elapsed = 0
    unavailable = None
    for step in command.split(";") if isinstance(command,str) else [command]:
        with tempfile.NamedTemporaryFile() as rss:
            if zones and not unavailable:
                counter_start = time.perf_counter_ns()
                try:
                    before = counters(zones)
                except COUNTER_ERRORS as exc:
                    unavailable = f"{type(exc).__name__}: {exc}"
            if zones is not None:
                usage = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.perf_counter_ns()
            child = subprocess.Popen(
                ["/usr/bin/time", "-f", "%M", "-o", rss.name, *(step.split() if isinstance(step,str) else step)],
                cwd=directory,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            try:
                stdout, stderr = child.communicate(data, timeout=120)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.communicate()
                raise
            elapsed += time.perf_counter_ns() - start
            if zones is not None:
                end = resource.getrusage(resource.RUSAGE_CHILDREN)
                cpu += end.ru_utime - usage.ru_utime + end.ru_stime - usage.ru_stime
            if zones and not unavailable:
                try:
                    after = counters(zones)
                    interval = time.perf_counter_ns() - counter_start
                    counter_elapsed += interval
                    energy += joules(zones, before, after, interval, max_watts)
                except COUNTER_ERRORS as exc:
                    unavailable = f"{type(exc).__name__}: {exc}"
            if child.returncode:
                raise RuntimeError(
                    f"{step}: {(stderr + stdout).decode(errors='replace')[-750:]}"
                )
            peak = max(peak, int(rss.read()))
    if unordered:
        stdout = b"".join(sorted(stdout.splitlines(keepends=True)))
    if expected is not None and stdout != expected:
        raise ValueError(
            f"{command}: output mismatch {digest(stdout)} != {digest(expected)}"
        )
    result = {"ms": elapsed / 1e6, "max_rss_kib": peak}
    if zones is not None:
        result["cpu_ms"] = cpu * 1000
    if unavailable:
        result["energy_unavailable"] = unavailable
    elif zones:
        result["package_j"] = energy
    if counter_elapsed:
        result["counter_elapsed_ns"] = counter_elapsed
    return result


def trial(lang, spec, files, inputs, answers, is_policy):
    check, build, run, artifacts = spec
    sample = {}
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        if check:
            d = base / "check"
            write_files(d, files)
            sample["check_clean"] = measure(d, check)
            sample["check_noop"] = measure(d, check)
            write_files(d, policy(lang, True))
            sample["check_edit"] = measure(d, check)
            if lang.startswith("gilt"):
                sample["prove"] = measure(d, PROVE)
        if build:
            d = base / "build"
            write_files(d, files)
            sample["compile_clean"] = measure(d, build)
            sample["artifact_bytes"] = sum(
                (d / name).stat().st_size for name in artifacts.split()
            )
            sample["workspace_bytes"] = sum(
                p.stat().st_size for p in d.rglob("*") if p.is_file()
            )
            measure(d, run, inputs, answers)
            if is_policy:
                write_files(d, policy(lang, True))
                if (d / "out").exists():
                    shutil.rmtree(d / "out")
                sample["compile_edit"] = measure(d, build)
                measure(d, run, inputs, answers)
            sample["execute"] = measure(d, run, inputs, answers)
    return sample


def stats(values):
    return {
        "median": statistics.median(values),
        "p95": sorted(values)[math.ceil(0.95 * len(values)) - 1],
    }


def summarize(samples):
    phases = {}
    for key in samples[0]:
        if key.endswith("_bytes"):
            phases[key] = stats([s[key] for s in samples])
        else:
            metrics = ["ms", "max_rss_kib"]
            for metric in ("cpu_ms", "package_j"):
                if any(metric in s[key] for s in samples):
                    metrics.append(metric)
            phases[key] = {}
            for metric in metrics:
                values = [s[key].get(metric) for s in samples]
                if any(v is None or not math.isfinite(v) or v < 0 for v in values):
                    raise ValueError(f"invalid {metric} observations")
                phases[key][metric] = stats(values)
    return phases


def version(tool):
    path = shutil.which(tool)
    if not path:
        return None
    flag = {
        "blood": "-V",
        "roc": "version",
        "go": "version",
        "bend": "--help",
        "valec": "--help",
    }.get(tool, "--version")
    if tool == "gilt":
        return "sha256:" + digest(Path(path).read_bytes())
    p = subprocess.run([tool, flag], check=False, capture_output=True, timeout=20)
    return (p.stdout or p.stderr).decode(errors="replace").strip().splitlines()[:3]


def runtime_pair(source, python, compare, rounds, size):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out"
        subprocess.run(["gilt", "runtime", source, "--out", out], check=True, timeout=120)
        report = compare({"gilt": [str(out / "program")],
                          "python": [sys.executable, str(python)]}, rounds, size)
        report["tools"] = {"gilt": version("gilt"), "python": sys.version}
        report["sources"] = {p.name: digest(p.read_bytes()) for p in (source, python)}
        return report


def paired_samples(root, commands, rounds, expected, measure):
    rows = {name: {"status": "matched", "samples": []} for name in commands}
    order = []
    for i in range(rounds):
        order.append(list(reversed(commands)) if i % 2 else list(commands))
        for name in order[-1]:
            sample = measure(root, commands[name], expected=expected)
            rows[name]["samples"].append({"execute": sample})
    for row in rows.values():
        row["summary"] = summarize(row["samples"])
    return order, rows


def benchmark(task, languages, rounds, cache, seed):
    is_policy = task == "publish"
    specs = POLICY if is_policy else FANNKUCH
    sources = {}
    if not is_policy:
        if "gilt" in languages:
            sources["gilt"] = {
                "main.gilt": (ROOT / "kernels/fannkuch.gilt").read_text()
            }
        if {"blood", "c"}.intersection(languages):
            sources.update(dict.fromkeys(("blood", "c"), upstream(cache)))
    data, answers = corpus() if is_policy else (b"", b"73196\nPfannkuchen(10) = 38\n")
    rows = {}
    tools = {"solver": version(os.getenv("GILT_Z3", os.getenv("PROOF_Z3", "z3")))}
    for lang in languages:
        if lang not in specs:
            rows[lang] = {"status": "no-adapter"}
            continue
        commands = specs[lang]
        required = {
            s.split()[0]
            for cmd in commands[:3]
            for s in cmd.split(";")
            if s and "/" not in s.split()[0]
        }
        if lang.startswith("blood"):
            required.add("clang")
        if lang == "blood-wasm":
            required.add("wasm-ld")
        if is_policy and lang.startswith("gilt") and not tools["solver"]:
            required.add("z3")
        if lang == "gilt":
            required.add("gcc")
        for tool in sorted(required):
            if tool not in tools:
                tools[tool] = version(tool)
        files = policy(lang) if is_policy else sources[lang]
        rows[lang] = {
            "status": "pending",
            "commands": commands,
            "samples": [],
            "sources": {k: digest(v.encode()) for k, v in files.items()},
        }
        missing = sorted(tool for tool in required if not tools[tool])
        if missing:
            rows[lang].update(status="missing-tool", missing=missing)
    rng = random.Random(seed)
    order = []
    for i in range(rounds):
        names = [lang for lang in languages if rows[lang]["status"] == "pending"]
        rng.shuffle(names)
        order.append(names)
        for lang in names:
            row = rows[lang]
            try:
                s = trial(
                    lang,
                    specs[lang],
                    policy(lang) if is_policy else sources[lang],
                    data,
                    answers,
                    is_policy,
                )
                row["samples"].append(s)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
                print(lang, e, flush=True)
                row.update(status="error", error=str(e))
    for lang, row in rows.items():
        if row["status"] == "pending":
            row.update(
                status="matched" if specs[lang][2] else "check-only",
                summary=summarize(row["samples"]),
            )
    return {
        "task": task,
        "rounds": rounds,
        "seed": seed,
        "order": order,
        "tools": tools,
        "rows": rows,
        "upstream": None if is_policy else REV,
        "input_sha256": digest(data),
        "output_sha256": digest(answers),
        "input_rows": len(data.splitlines()) if is_policy else None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument(
        "--tasks",
        nargs="+",
        choices=["publish", "fannkuch"],
        default=["publish", "fannkuch"],
    )
    parser.add_argument("--languages", nargs="+", default=list(POLICY) + ["rattle"])
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache")
    args = parser.parse_args()
    if (
        args.rounds < 1
        or args.output.exists()
        or len(set(args.languages)) != len(args.languages)
    ):
        parser.error("use positive rounds, distinct languages and a new output file")
    report = {
        "schema": 1,
        "tier": "exploratory",
        "platform": platform.platform(),
        "cpu": next(
            (
                l.split(":")[1].strip()
                for l in Path("/proc/cpuinfo").read_text().splitlines()
                if l.startswith("model name")
            ),
            None,
        ),
        "load_start": os.getloadavg(),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "runner": {
            f: digest((ROOT / f).read_bytes()) for f in ("bench.py", "workloads.py")
        },
    }
    report["suites"] = [
        benchmark(task, args.languages, args.rounds, args.cache, args.seed)
        for task in args.tasks
    ]
    report["load_end"] = os.getloadavg()
    with args.output.open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    if any(
        row["status"] == "error" for s in report["suites"] for row in s["rows"].values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
