from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter_ns


MODES = {"sequential": 0, "cooperative": 1, "parallel": 2}


def validate(run, cancel, pair=b"7\n3\n"):
    expected = b"42\n" if cancel else pair
    if (run.returncode, run.stdout, run.stderr) != (0, expected, b""):
        raise ValueError(f"expected {expected!r}, got {run}")


def execute(program, cancel, inputs=("7", "3")):
    return subprocess.run(
        [program, "cancel" if cancel else "search", *inputs],
        capture_output=True, timeout=5,
    )


def compare(programs):
    if set(programs) != MODES.keys():
        raise ValueError("all three modes are required")
    for program in programs.values():
        for cancel in (False, True):
            validate(execute(program, cancel), cancel)
            validate(execute(program, cancel, ("17", "29")), cancel, b"17\n29\n")
    elapsed = {}
    for mode, program in programs.items():
        start = perf_counter_ns()
        run = execute(program, False)
        elapsed[mode] = perf_counter_ns() - start
        validate(run, False)
    return elapsed


def instrument(source, tasks):
    start = "U v_admitted=0ULL;"
    end = "U v_drained=0ULL;"
    if source.count(start) != (2 if tasks else 1) or source.count(end) != 1:
        raise ValueError("unrecognized gilt measurement sites")
    probe = """
#include <time.h>
static struct timespec begin, finish;
static size_t depth, admitted;
"""
    count = """
    for(size_t i=0;i<task_count;i++) depth+=tasks[i].state==PENDING;
""" if tasks else ""
    return probe + source.replace(start, count + """
    admitted=4-remaining;
    if(clock_gettime(CLOCK_MONOTONIC,&begin)) abort();
""").replace(end, r"""
    if(clock_gettime(CLOCK_MONOTONIC,&finish)) abort();
    fprintf(stderr,"%zu %zu %zu %lld\n",depth,admitted,(size_t)(4-remaining),
        (finish.tv_sec-begin.tv_sec)*1000000000LL+finish.tv_nsec-begin.tv_nsec);
""")


def profile(program, cancel, expected_depth):
    result = execute(program, cancel)
    depth, admitted, retained, ns = map(int, result.stderr.split())
    result.stderr = b""
    validate(result, cancel)
    if depth != expected_depth or ns < 0 or admitted != 4 or retained != 0:
        raise ValueError(f"{program}: unexpected depth, time or buffer counts: "
                         f"{depth}, {ns}, {admitted}, {retained}")
    return dict(queue_depth=depth, admitted_bytes=admitted, retained_bytes=retained), ns


def run():
    compiler = Path(os.environ["GILT_BIN"]).resolve()
    root = Path(__file__).parent
    report = {"compiler_sha256": sha256(compiler.read_bytes()).hexdigest(), "samples": {}}
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        programs = {}
        profiles = {}
        for name in ("sequential", "tasks"):
            subprocess.run([
                compiler, "runtime", root / f"search_{name}.gilt", "--backend", "c",
                "--out", base / name,
            ], check=True, stdout=subprocess.PIPE, timeout=30)
            build = json.loads((base / name / "build.json").read_text())
            if build["compiler_sha256"] != report["compiler_sha256"]:
                raise ValueError(f"{name}: compiler changed during the comparison")
        for mode, workers in MODES.items():
            path = base / ("tasks" if workers else "sequential") / "program.c"
            measured = base / f"{mode}.c"
            measured.write_text(instrument(path.read_text(), workers))
            programs[mode] = base / f"{mode}-plain"
            profiles[mode] = base / f"{mode}-profile"
            for source, binary in [(path, programs[mode]), (measured, profiles[mode])]:
                subprocess.run([
                    "gcc", "-O0", "-pthread", f"-DGILT_TASK_WORKERS={workers or 1}",
                    "-DGILT_TASK_LIMIT=2", "-DGILT_TASK_QUEUE=2", "-DGILT_TASK_BYTES=4",
                    source, "-o", binary,
                ], check=True, timeout=30)
        elapsed = compare(programs)
        for mode, binary in profiles.items():
            depth = 2 if MODES[mode] else 0
            search, _ = profile(binary, False, depth)
            cancel, latency = profile(binary, True, depth)
            report["samples"][mode] = dict(
                search=search, cancel=cancel, cancellation_ns=latency,
                elapsed_ns=elapsed[mode], searches_per_second=1e9 / elapsed[mode],
            )
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
