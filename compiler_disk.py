import argparse
from functools import partial
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import tempfile
from threading import Event, Thread

import compiler_edits as edits
from compiler_corpus import generate, SHAPES, SIZES
import native_edit
from workloads import digest


INTERVAL_MS = 1
BUDGETS = {"disabled": 0, "constrained": 384, "normal": edits.CACHE_BYTES}
KINDS = ("native", "proof")


def files(root, prefix=""):
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                yield from files(entry.path, prefix)
            elif entry.name.startswith(prefix) and entry.is_file(follow_symlinks=False):
                yield Path(entry.path), entry.stat().st_size


def run(row, command, *, cwd, env, **kwargs):
    for kind in KINDS:
        key = f"GILT_{kind.upper()}_CACHE"
        if kind in row:
            env[key + "_BYTES"] = str(row[kind]["budget_bytes"])
    scratch = cwd / "scratch"
    scratch.mkdir(exist_ok=True)
    env.update(TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
    done = Event()
    row.update(temporary_peak_bytes=None, samples=0, missed=0)

    def collect():
        while not done.is_set():
            try:
                total = sum(size for path in [scratch, *cwd.glob(".tmp*")]
                            for _, size in files(path))
                total += sum(size for _, size in files(cwd / "build", ".gilt-part-"))
                row["temporary_peak_bytes"] = max(total, row["temporary_peak_bytes"] or 0)
                row["samples"] += 1
            except OSError:
                row["missed"] += 1
            done.wait(INTERVAL_MS / 1000)

    worker = Thread(target=collect)
    worker.start()
    try:
        return subprocess.run(command, cwd=cwd, env=env, **kwargs)
    finally:
        done.set()
        worker.join()


def scalar(timeout):
    functions = {
        name: dict(parameters=[["x", "u8"]], returns="u8", requires=[], ensures=[post])
        for name, post in (("choose", "(result <= 10)"), ("identity", "(result == x)"))}
    trusted = json.dumps(dict(schema_version=1, semantics="proof-pure-unsigned-v2",
                              functions=functions)).encode()
    steps, clean = [], {}
    source = native_edit.REVIEWED
    for phase, text, value in (("clean", source, 1), ("unchanged", source, 1),
                               ("leaf", native_edit.EDITED, 7),
                               ("unsafe", source.replace("{ 1 }", "{ 11 }"), None),
                               ("restore", source, 1)):
        expected = None if value is None else b"".join(f"{value}\n{x}\n".encode() for x in range(256))
        step = edits.Edit(phase, [text], [0], [0], expected)
        steps.append(step)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            edits.prepare(root, [], trusted)
            edits.write(root, step, True)
            actual = edits.observe(root, step, native_edit.INPUTS, timeout, "build", "direct")
        failed = value is None
        if (actual["exit"] != int(failed) or actual["published"] == failed
                or actual["source_sha256"] != digest(step.source)
                or actual["baseline_sha256"] != digest(trusted)
                or actual["proof_mode"] != "inline"
                or actual["status"] != ("failed" if failed else "passed")
                or [(f["name"], f["status"]) for f in actual["functions"]] != [
                    ("choose", "failed" if failed else "verified"), ("identity", "verified")]
                or [d["code"] for d in actual["diagnostics"]] != (["postcondition"] if failed else [])
                or not failed and (not actual["publication_valid"] or actual["program_exit"]
                                   or actual["program_stderr"] or actual["output_sha256"] != digest(expected))):
            raise ValueError(f"scalar {phase}: invalid clean build")
        clean[phase] = actual
    return steps, trusted, native_edit.INPUTS, clean


def available(root):
    try:
        return shutil.disk_usage(root).free
    except OSError:
        return None


def snapshot(root):
    return {kind: dict(files(root / "build" / kind.upper())) for kind in KINDS}


def damage(root, entries, control, timeout):
    path = min(entries)
    original = path.read_bytes()
    control.update(entry=path.name, entry_bytes=len(original), repaired=False)
    if control["fault"] == "corrupt":
        path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    else:
        import resource

        limit = len(original) // 2

        def interrupt():
            signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

        path.unlink()
        out = root / "clean"
        proc = subprocess.run(["gilt", "build", edits.SOURCE, "--baseline", "baseline.json",
                               "--backend", "direct", "--out", out], cwd=root,
                              env=edits.environment(root / "build"), preexec_fn=interrupt,
                              capture_output=True, timeout=timeout)
        parts = list(path.parent.glob(".gilt-part-*"))
        control.update(exit=proc.returncode, published=os.path.lexists(out),
                       partial_bytes=sum(p.stat().st_size for p in parts),
                       stderr=proc.stderr.decode(errors="replace"))
        if (proc.returncode != -signal.SIGXFSZ or control["published"] or path.exists()
                or len(parts) != 1 or parts[0].read_bytes() != original[:limit]):
            raise ValueError(f"{control['kind']}: interruption missed the cache write")
    return path, original


def replay(root, workload, case, budget, cycles, rows, timeout, control=None):
    steps, trusted, inputs, clean = case
    edits.prepare(root, [], trusted)
    edits.environment(root / "build")
    before = snapshot(root)
    for cycle in range(1, cycles + 1):
        for step in steps[0 if cycle == 1 else 1:]:
            if control and step.phase == "unchanged":
                target, original = damage(root, before[control["kind"]], control, timeout)
            edits.write(root, step, step.phase == "clean")
            row = dict(workload=workload, budget=budget, phase=step.phase, cycle=cycle,
                       available_before_bytes=available(root))
            rows.append(row)
            for kind in KINDS:
                row[kind] = dict(budget_bytes=BUDGETS[budget])
            actual = edits.observe(root, step, inputs, timeout, "build", "direct", partial(run, row))
            out = root / step.phase
            row.update(observed=actual, available_after_bytes=available(root),
                       output_bytes=sum(size for _, size in files(out)) if out.is_dir() else 0)
            after = snapshot(root)
            for kind, entries in after.items():
                removed = before[kind].keys() - entries.keys()
                row[kind].update(retained_bytes=sum(entries.values()), entries=len(entries),
                                 evicted_entries=len(removed),
                                 evicted_bytes=sum(before[kind][p] for p in removed))
                if sum(entries.values()) > BUDGETS[budget]:
                    raise ValueError(f"{kind} cache over budget")
            if actual != clean[step.phase]:
                raise ValueError(f"{workload} {budget} cycle {cycle} {step.phase}: parity mismatch")
            if control and step.phase == "unchanged":
                control["repaired"] = (target.read_bytes() == original
                                       and not any(target.parent.glob(".gilt-part-*")))
                if not control["repaired"]:
                    raise ValueError(f"{workload} {control['kind']}: cache not repaired")
            if actual["published"]:
                shutil.rmtree(out)
            before = after


def measure(shape, size, seed, cycles=2, timeout=60):
    if cycles < 2 or timeout <= 0:
        raise ValueError("use at least two cycles and a positive timeout")
    parity = edits.check(shape, size, seed, timeout)
    result = dict(parity=parity, eligible=False, failures=list(parity["failures"]),
                  backend="direct", scope="build", cycles=cycles, timeout_seconds=timeout,
                  interval_ms=INTERVAL_MS, rows=[], recovery=[], unsupported=[],
                  accounting="Logical file bytes. Disabled uses empty roots with zero retention. "
                  "Output includes the whole published directory. "
                  "Peak samples sum TMPDIR, sibling .tmp staging and .gilt-part- cache writes. "
                  "Sequential scans can miss short writes. Missed counts incomplete scans. "
                  "Evictions count prior files absent after a command, excluding entries created "
                  "and pruned within it. Available space is filesystem free space for this user. "
                  "Null means unavailable.")
    if not parity["eligible"]:
        return result
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        result["unsupported"].append("direct builds require Linux x86-64")
        return result
    corpus = (list(edits.sequence(shape, size, seed)), edits.baseline(size, seed),
              generate(shape, size, seed)[1],
              {r["phase"]: r["clean"] for r in parity["rows"] if r["scope"] == "build"})
    try:
        cases = {"corpus": corpus, "scalar": scalar(timeout)}
        result["scalar_clean"] = cases["scalar"][3]
        for workload, case in cases.items():
            for budget in BUDGETS:
                with tempfile.TemporaryDirectory() as tmp:
                    replay(Path(tmp), workload, case, budget, cycles, result["rows"], timeout)
            first = next(r for r in result["rows"] if r["workload"] == workload
                         and r["budget"] == "normal" and r["phase"] == "clean")
            for kind in KINDS:
                if not first[kind]["entries"]:
                    result["unsupported"].append(
                        f"{workload} {kind}: no clean entries for corruption or interruption")
                    continue
                for fault in ("corrupt", "interrupt"):
                    control = dict(workload=workload, kind=kind, fault=fault, rows=[])
                    result["recovery"].append(control)
                    with tempfile.TemporaryDirectory() as tmp:
                        replay(Path(tmp), workload, case, "normal", 1, control["rows"], timeout, control)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        result["failures"].append(str(error))
        result["timeout"] = isinstance(error, subprocess.TimeoutExpired)
    if not result["failures"]:
        for kind in KINDS:
            if not any(r[kind]["evicted_entries"] for r in result["rows"] if r["budget"] == "constrained"):
                result["failures"].append(f"no constrained {kind} eviction observed")
            for fault in ("corrupt", "interrupt"):
                if not any(c["kind"] == kind and c["fault"] == fault for c in result["recovery"]):
                    result["failures"].append(f"no {kind} {fault} control")
    result["eligible"] = not result["failures"]
    return result


def main():
    parser = argparse.ArgumentParser(description="Check gilt cache budgets and recovery outside timed rounds")
    parser.add_argument("--shape", choices=SHAPES, default="fan-out")
    parser.add_argument("--size", type=int, choices=SIZES, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--cycles", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=60, help="seconds per command")
    try:
        result = measure(**vars(parser.parse_args()))
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result))
    return int(not result["eligible"])


if __name__ == "__main__":
    raise SystemExit(main())
