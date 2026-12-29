import argparse
from contextlib import nullcontext
from dataclasses import replace
import json
import os
from pathlib import Path
import platform
import re
import shutil
from statistics import median
import subprocess
import sys
import tempfile
import time

from compiler_corpus import check_proof
from installed_edit import Workload, check_answers, graph, profile, sequence
from integer_cost import solver_metrics, solver_probe, validate
from native_edit import CACHE_BYTES, environment, measure
from workloads import digest


WIDTHS = ("u8", "u16", "u32", "u64", "i8", "i16", "i32", "i64")
TIMED = dict(cpu_seconds=(.10, .005), elapsed_ns=(.15, 10_000_000),
             peak_rss_kib=(.10, 2048), artifact_bytes=(.05, 512), execution_ns=(.15, 1_000_000))
PROFILE = dict(cpu_seconds=(.10, .005), elapsed_ns=(.15, 10_000_000),
               peak_rss_kib=(.10, 2048), query_bytes=(.05, 512))


def budget(metric, control, variant):
    if len(control) != len(variant):
        raise ValueError("unpaired rounds")
    relative, absolute = (TIMED | PROFILE)[metric]
    pairs = sum(a is not None and b is not None for a, b in zip(control, variant))
    result = dict(pairs=pairs, breach=None)
    if pairs and pairs == len(control):
        before, after = median(control), median(variant)
        limit = before + max(relative * before, absolute)
        result.update(control=before, variant=after, limit=limit)
        if pairs >= 5:
            result["breach"] = after > limit
    return result


def integer(ty, full=False):
    base = graph()
    contracts = json.loads(base.baseline)
    for contract in contracts["functions"].values():
        contract["parameters"] = [["x", ty]]
        if not full:
            contract["requires"] = ["((x >= 0) && (x <= 127))"]

    def source(body):
        body = body.replace(b"x: u8", f"x: {ty}".encode())
        return body if full else body.replace(b"ensures", b"requires x >= 0 && x <= 127; ensures")

    values = range(128)
    if full:
        bits = int(ty[1:])
        lo = -(1 << (bits - 1)) if ty.startswith("i") else 0
        hi = lo + (1 << bits) - 1
        values = range(lo, hi + 1) if bits == 8 else sorted({lo, lo + 1, 0, 127, hi - 1, hi})
    count = len(contracts["functions"]) * len(values)
    inputs = b"".join(f"{i} {x}\n".encode() for i in range(24) for x in values)
    return Workload(("full-" if full else "shared-") + ty, source(base.clean), source(base.edited),
                    json.dumps(contracts).encode(), inputs, b"1\n" * count, b"7\n" * count)


def shared(control, variant):
    if control != integer("u8"):
        raise ValueError("expected the shared-u8 control graph")
    width = variant.name.removeprefix("shared-")
    if width not in WIDTHS:
        raise ValueError(f"unknown graph width: {width}")
    parameter = f"x: {width}".encode()
    expected = replace(control, name="shared-" + width, baseline=integer(width).baseline,
                       clean=control.clean.replace(b"x: u8", parameter),
                       edited=control.edited.replace(b"x: u8", parameter))
    if variant != expected:
        raise ValueError(f"unmatched shared graph: {variant.name}")
    return len(control.inputs.splitlines())


def baseline(**functions):
    return json.dumps(dict(schema_version=1, semantics="proof-pure-unsigned-v2",
                           functions=functions)).encode()


def floating(ty):
    limit, bits = {
        "f32": ("16777216.0", ("4b800000", "4b800001", "7f800000", "7fc00000")),
        "f64": ("9007199254740992.0", ("4340000000000000", "4340000000000001",
                                      "7ff0000000000000", "7ff8000000000000")),
    }[ty]
    trusted = baseline(crosses=dict(parameters=[["x", ty]], returns="bool", requires=[],
                                    ensures=[f"(result == (x.is_finite && (x > {limit})))"]))
    source = f"""fn crosses(x: {ty}) -> bool
    ensures result == (x.is_finite && x > {limit});
{{ x.is_finite && x + 1.0 > {limit} }}
""".encode()
    edited = source.replace(b"{ x.is_finite", b"{ !!x.is_finite")
    inputs = "".join(f'0 {{"type":"{ty}","bits":"0x{x}"}}\n' for x in bits).encode()
    answers = b"0\n1\n0\n0\n"
    return Workload("full-" + ty, source, edited, trusted, inputs, answers, answers)


def strings():
    source = """fn clip(s: string, start: u64, n: u64) -> string
    requires start + n <= s.scalar_count;
    ensures result.scalar_count == n;
{ s.slice(start, n) }
fn prefix(s: string, n: u64) -> string
    requires s.utf8_bytes <= 1048576 && n <= s.scalar_count;
    ensures result.scalar_count == n;
{ ("x" + s).slice(0, n) }
fn join(s: string) -> string
    requires s.utf8_bytes <= 1048576;
    ensures result.utf8_bytes == s.utf8_bytes + 2;
{ s + "é" }
""".encode()
    s, start, n = ["s", "string"], ["start", "u64"], ["n", "u64"]
    trusted = baseline(
        clip=dict(parameters=[s, start, n], returns="string",
                  requires=["((start + n) <= s.scalar_count)"], ensures=["(result.scalar_count == n)"]),
        prefix=dict(parameters=[s, n], returns="string",
                    requires=["((s.utf8_bytes <= 1048576) && (n <= s.scalar_count))"],
                    ensures=["(result.scalar_count == n)"]),
        join=dict(parameters=[s], returns="string", requires=["(s.utf8_bytes <= 1048576)"],
                  ensures=["(result.utf8_bytes == (s.utf8_bytes + 2))"]))
    return Workload("full-string", source, source.replace(b'"x"', b'"y"'), trusted, b"",
                    b"x\0\xf0\x9f\x98\x80", b"y\0\xf0\x9f\x98\x80")


def allocations(output):
    match = re.fullmatch(rb"peak (\d+) bytes, retained 0 bytes\n", output)
    if not match or int(match[1]) < 18:
        raise ValueError(f"invalid string allocation profile: {output!r}")
    peak = int(match[1])
    return dict(peak_bytes=peak, retained_bytes=0, iterations=1000, peak_breach=peak > 36)


PHASES = ("clean", "no-op", "edit")
CALLER = "aff3feb47ed8c353c88ae1abdb8163c4af878682bc66ccde8d50fe0b0b169326"


def string_sequence(root, compiler, case, context, caller):
    if digest(caller) != CALLER:
        raise ValueError("unreviewed string caller")
    (root / "caller.c").write_bytes(caller)
    cache = root / "cache"
    cache.mkdir()
    trusted = root / "contracts.json"
    trusted.write_bytes(case.baseline)
    source = root / "policy.gilt"
    source.write_bytes(case.clean)
    rows = []
    for phase in PHASES:
        context["phase"] = phase
        if phase == "edit":
            source.write_bytes(case.edited)
        scratch = root / phase
        scratch.mkdir()
        out = scratch / "out"
        log = root / f"{phase}.json"
        env = dict(environment(), TMPDIR=str(scratch), GILT_NATIVE_CACHE=str(cache))
        command = [str(compiler), "build", str(source), "--baseline", str(trusted),
                   "--backend", "c", "--emit", "sharedlib", "--out", str(out)]
        mode = context["pass"]
        metrics = {}
        if mode == "profile":
            metrics = profile(command, env, root, scratch, log, False)
        elif mode == "timed":
            metrics = measure(command, env, log)
            metrics["artifact_bytes"] = (out / "libprogram.so").stat().st_size
        else:
            log.write_bytes(subprocess.check_output(command, env=env, timeout=120))
        report = json.loads(log.read_bytes())
        if trusted.read_bytes() != case.baseline:
            raise ValueError("string baseline changed")
        if sorted(a["path"] for a in report["artifacts"]) != ["libprogram.so", "program.h"]:
            raise ValueError("unexpected string artifacts")
        for artifact in report["artifacts"]:
            path = out / artifact["path"]
            if (artifact["backend"] != "c" or artifact["target"] != "native" or path.is_symlink()
                    or digest(path.read_bytes()) != artifact["sha256"]):
                raise ValueError("wrong string artifact")
        program = out / "program"
        gcc = ["gcc", "-std=c11", "-O1", "-I.", root / "caller.c"]
        subprocess.run([*gcc, "-L.", "-lprogram", "-Wl,-rpath,$ORIGIN", "-o", "program"],
                       cwd=out, check=True, timeout=30)
        output = subprocess.check_output([program], timeout=10)
        expected = case.edited_answers if phase == "edit" else case.original_answers
        check_answers(b"prefix(kept, 3)", expected, output)
        if mode == "profile":
            subprocess.run([*gcc, "-DTRACK_ALLOCATIONS", "program.c",
                            "-Wl,--wrap=malloc,--wrap=free", "-o", "tracked"],
                           cwd=out, check=True, timeout=30)
            tracked = subprocess.check_output([out / "tracked"], timeout=10)
            check_answers(b"prefix(kept, 3)", expected, tracked[:len(expected)])
            metrics["allocations"] = allocations(tracked[len(expected):])
        rows.append(dict(context, **metrics, compiler_identity=report["compiler"],
                         compiler_sha256=report["compiler_sha256"], source_sha256=digest(source.read_bytes()),
                         output_sha256=digest(output)))
    return rows


def sample(root, compiler, case, context, caller, identity):
    mode = context["pass"]
    with solver_probe(root) if mode == "profile" else nullcontext():
        if case.name == "full-string":
            rows = string_sequence(root, compiler, case, context, caller)
        else:
            rows = sequence(root, compiler, "c", case, context)
    validate(case, rows, identity["sha256"])
    for row in rows:
        phase = row["phase"]
        context["phase"] = phase
        if row["compiler_identity"] != identity["version"]:
            raise ValueError("compiler version changed")
        source = case.edited if phase == "edit" else case.clean
        proof = json.loads((root / f"{phase}.json").read_bytes())["source_proof"]
        check_proof(proof, source, case.baseline)
        if mode == "timed":
            program = root / phase / "out" / "program"
            start = time.perf_counter_ns()
            output = subprocess.check_output([program], input=case.inputs, timeout=10)
            row["execution_ns"] = time.perf_counter_ns() - start
            check_answers(case.inputs, case.edited_answers if phase == "edit" else case.original_answers, output)
            if "retained_bytes" in row:
                row["retained_disk_bytes"] = row.pop("retained_bytes")
        elif mode == "profile":
            log = root / f"{phase}-profiles" / "queries"
            processes = list(map(json.loads, log.read_text().splitlines())) if log.exists() else []
            row["solver_queries"] = proof.get("solver_queries")
            row["solver"] = solver_metrics(processes, row["solver_queries"])
    return rows


def comparisons(cases, samples, rounds):
    index = {(r["workload"], r["pass"], r["phase"], r["round"]): r for r in samples}
    if len(index) != len(samples):
        raise ValueError("duplicate samples")
    control, *rest = cases
    result = {}
    for case in rest:
        if not case.name.startswith("shared-"):
            continue
        shared(control, case)
        phases = result[case.name] = {}
        for phase in PHASES:
            phases[phase] = {}
            for mode, metrics in (("timed", TIMED), ("profile", PROFILE)):
                def values(name, key):
                    rows = [index[name, mode, phase, turn] for turn in range(1, rounds + 1)]
                    return [(r if mode == "timed" else r["solver"])[key] for r in rows]

                phases[phase][mode] = {key: budget(key, values(control.name, key), values(case.name, key))
                                       for key in metrics}
    return result


def tools(compiler):
    if "PROOF_PROFILE" in os.environ or ("PROOF_Z3" in os.environ and "GILT_Z3" not in os.environ):
        raise ValueError("unset PROOF_PROFILE and set GILT_Z3 explicitly for a custom solver")
    result = {}
    for name, tool, flag in (("gilt", compiler, "--version"), ("z3", os.getenv("GILT_Z3", "z3"), "-version"),
                             ("gcc", "gcc", "--version"), ("python", sys.executable, "--version")):
        found = shutil.which(str(tool))
        if not found:
            raise FileNotFoundError(f"missing executable: {tool}")
        path = Path(found).resolve()
        result[name] = dict(sha256=digest(path.read_bytes()),
                            version=subprocess.check_output([path, flag], text=True).splitlines()[0])
    return result


def collect(compiler, gilt_root, cases, rounds):
    compiler = compiler.resolve()
    identity = tools(compiler)
    caller = (gilt_root / "tests/native_strings.c").read_bytes()
    samples, failures = [], []
    workloads = {}
    for case in cases:
        count = shared(cases[0], case) if case.name.startswith("shared-") else len(case.inputs.splitlines())
        workloads[case.name] = dict(requests=count if case.inputs else None,
                                    input_sha256=digest(case.inputs) if case.inputs else digest(caller),
                                    baseline_sha256=digest(case.baseline),
                                    clean_sha256=digest(case.clean), edit_sha256=digest(case.edited),
                                    original_sha256=digest(case.original_answers),
                                    edited_sha256=digest(case.edited_answers))
    for turn in range(rounds + 1):
        for mode in (("timed", "profile") if turn else ("warmup",)):
            for case in (cases if not turn or turn % 2 else reversed(cases)):
                context = {"compiler": "production", "workload": case.name, "pass": mode,
                           "round": turn, "backend": "c"}
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        rows = sample(Path(tmp), compiler, case, context, caller, identity["gilt"])
                    if turn:
                        samples.extend(rows)
                except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    failures.append(dict(context, error=str(exc)))
                    break
            if failures:
                break
        if failures:
            break
    if identity != tools(compiler):
        failures.append(dict(error="tool identity changed"))
    return dict(protocol="type-cost-v1", host=platform.platform(), tools=identity, rounds=rounds,
                warmup_rounds=1, native_cache_bytes=CACHE_BYTES, workloads=workloads, samples=samples,
                failures=failures, comparisons={} if failures else comparisons(cases, samples, rounds))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check shared graph costs and unrestricted type workloads")
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--gilt-root", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("use at least one round")
    cases = [integer(ty, full) for full in (False, True) for ty in WIDTHS]
    cases.extend([floating("f32"), floating("f64"), strings()])
    result = collect(args.compiler, args.gilt_root, cases, args.rounds)
    print(json.dumps(result, indent=2))
    sys.exit(int(bool(result["failures"])))
