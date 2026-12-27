import argparse
from contextlib import contextmanager, suppress
from functools import partial
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
from threading import Event, Thread
import time

import compiler_edits as edits
from compiler_corpus import generate, SHAPES, SIZES
from workloads import digest


INTERVAL_MS = 1


class Peaks:
    def __init__(self):
        self.rss_bytes = dict(compiler=None, solver=None, tree=None)
        self.samples = 0
        self.missed = 0

    def sample(self, pid, proc=Path("/proc")):
        pending = {pid}
        seen = set()
        tree = 0
        solver = None
        try:
            while pending:
                child = pending.pop()
                seen.add(child)
                path = proc / str(child)
                fields = dict(line.split(":", 1) for line in (path / "status").read_text().splitlines())
                value, unit = fields["VmRSS"].split()
                if unit != "kB" or not value.isdecimal():
                    raise ValueError("invalid VmRSS")
                rss = int(value) * 1024
                tree += rss
                if child == pid:
                    compiler = rss
                elif fields["Name"].strip() == "z3":
                    solver = (solver or 0) + rss
                for task in (path / "task").iterdir():
                    pending.update(map(int, (task / "children").read_text().split()))
                pending.difference_update(seen)
        except (OSError, KeyError, ValueError):
            self.missed += 1
            return None
        self.samples += 1
        current = dict(compiler=compiler, solver=solver, tree=tree)
        for key, value in current.items():
            if value is not None:
                self.rss_bytes[key] = max(self.rss_bytes[key] or 0, value)
        return current


@contextmanager
def monitor(pid, row, checkpoint=False):
    peaks = Peaks()
    done = Event()

    def collect():
        while not done.is_set():
            peaks.sample(pid)
            done.wait(INTERVAL_MS / 1000)

    worker = Thread(target=collect)
    worker.start()
    try:
        yield
    except BaseException:
        row["interrupted"] = True
        raise
    finally:
        done.set()
        worker.join()
        if checkpoint and not row.get("interrupted"):
            row["retained_rss_bytes"] = peaks.sample(pid)
        row.update(peak_rss_bytes=peaks.rss_bytes, samples=peaks.samples, missed=peaks.missed)


def run(row, command, *, timeout, capture_output, **kwargs):
    pipe = subprocess.PIPE if capture_output else None
    with subprocess.Popen(command, stdout=pipe, stderr=pipe, start_new_session=True, **kwargs) as proc:
        try:
            with monitor(proc.pid, row):
                stdout, stderr = proc.communicate(timeout=timeout)
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            row.update(interrupted=True, exit=proc.returncode)
            raise
        row.update(interrupted=proc.returncode < 0, exit=proc.returncode)
        return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)


def workspace(root, result, controls, steps):
    timeout = result["timeout_seconds"]
    edits.write(root, steps[0], True)
    with edits.workspace(root, timeout) as server:
        for cycle in range(1, result["cycles"] + 1):
            for step in steps[0 if cycle == 1 else 1:]:
                control = controls["workspace", step.phase]
                row = dict(cycle=cycle, pid=server.pid, phase=step.phase, changed=step.changed,
                           affected=control["affected"], notification=control["notification"])
                result["workspace"].append(row)
                if step.phase != "clean":
                    edits.write(root, step, False)
                with monitor(server.pid, row, checkpoint=True):
                    row["reply"] = edits.reply(server, timeout, row["notification"])
                row["source_sha256"] = digest((root / edits.SOURCE).read_bytes())
                if (row["source_sha256"] != control["source_sha256"]
                        or row["reply"] != control["warm"]):
                    raise ValueError(f"workspace cycle {cycle} {step.phase}: parity mismatch")
            row = dict(cycle=cycle, pid=server.pid, phase="idle", notification=None)
            result["workspace"].append(row)
            with monitor(server.pid, row, checkpoint=True):
                time.sleep(result["idle_ms"] / 1000)
            if server.poll() is not None:
                raise ValueError("workspace exited while idle")
    result["workspace_exit"] = server.returncode
    if server.returncode:
        raise ValueError(f"workspace exited {server.returncode}")


def measure(shape, size, seed, cycles=2, idle_ms=100, timeout=60):
    if cycles < 2 or idle_ms <= 0 or timeout <= 0:
        raise ValueError("use at least two cycles and positive idle and timeout values")
    parity = edits.check(shape, size, seed, timeout)
    result = dict(parity=parity, eligible=False, failures=list(parity["failures"]),
                  cycles=cycles, idle_ms=idle_ms, timeout_seconds=timeout, interval_ms=INTERVAL_MS,
                  workspace=[], commands=[], live_allocation_bytes=None,
                  allocations_unavailable="gilt exposes no live allocator counter",
                  accounting="Linux /proc VmRSS in bytes (kB * 1024). Compiler is the root. "
                  "Solver sums descendants named z3. Tree sums root and descendants per scan. "
                  "Shared pages count once per process. Peaks use complete scans only. "
                  "Missed counts incomplete scans. Sequential reads and the delay between scans "
                  "can miss brief peaks or children. Null means no observation. Retained RSS "
                  "is a snapshot after a reply or idle period.")
    if not parity["eligible"]:
        return result
    controls = {(r["scope"], r["phase"]): r for r in parity["rows"]}
    steps = list(edits.sequence(shape, size, seed))
    _, inputs, _, _ = generate(shape, size, seed)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            edits.prepare(root, parity["workspace"], edits.baseline(size, seed))
            workspace(root, result, controls, steps)
            for scope in ("build", "verify"):
                for step in steps:
                    control = controls[scope, step.phase]
                    edits.write(root, step, step.phase == "clean")
                    row = dict(scope=scope, phase=step.phase,
                               source_sha256=digest((root / edits.SOURCE).read_bytes()))
                    result["commands"].append(row)
                    actual = edits.observe(root, step, inputs, timeout, scope, run_command=partial(run, row))
                    if row["source_sha256"] != control["source_sha256"] or actual != control["clean"]:
                        row["observed"] = actual
                        raise ValueError(f"{scope} {step.phase}: parity mismatch")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        result["failures"].append(str(error))
        result["timeout"] = isinstance(error, (TimeoutError, subprocess.TimeoutExpired))
        return result
    result["eligible"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description="Sample gilt RSS outside timed rounds")
    parser.add_argument("--shape", choices=SHAPES, default="fan-out")
    parser.add_argument("--size", type=int, choices=SIZES, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--cycles", type=int, default=2)
    parser.add_argument("--idle-ms", type=int, default=100)
    parser.add_argument("--timeout", type=int, default=60, help="seconds per command")
    try:
        result = measure(**vars(parser.parse_args()))
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result))
    return int(not result["eligible"])


if __name__ == "__main__":
    raise SystemExit(main())
