from statistics import mean

from compiler_backends import BACKENDS, UNSUPPORTED, summarize
from compiler_edits import SOURCE, sequence


def isolation(grouped):
    source = next(step.source for step in sequence("fan-out", 100, 7) if step.phase == "unsafe")
    statuses = ["inconclusive"] * 4 if grouped else ["inconclusive", "verified", "verified", "failed"]
    rows = [dict(id=f"{SOURCE}::f{i}", phase="function", status=status)
            for i, status in enumerate(statuses, 96)]
    for i, status in enumerate(statuses, 96):
        if status == "verified":
            continue
        if status == "failed":
            expression = b"f0((x + 1))"
            diagnostic = dict(code="precondition", counterexample={"x": "255"},
                              message="call to `f0` violates its precondition")
        else:
            expression = b"(f0((x + 1)) + 99)" if i == 99 else f"(f0(x) + {i})".encode()
            diagnostic = dict(code="proof-inconclusive", counterexample=None,
                              message=f"f{i}: solver failed: injected solver failure for f96\n")
        start = source.index(expression, source.index(f"fn f{i}(".encode()))
        rows.append(dict(id=SOURCE, phase="diagnostic", status="error",
                         line=source.count(b"\n", 0, start) + 1, column=start - source.rindex(b"\n", 0, start),
                         diagnostic=dict(diagnostic, start=start, end=start + len(expression))))
    return dict(exit=3, results=rows)


def milliseconds(ns):
    return f"{ns / 1_000_000:,.3f}"


def backend_rows(receipt, compiler):
    run = receipt["backends"]
    if ([w["name"] for w in run["workloads"]] != ["scalar", "transfer", "graph"]
            or (run["rounds"], run["warmup_rounds"], run["shape"], run["size"], run["seed"])
            != (2, 1, "fan-out", 10, 7)
            or run["build"] != "verified native executable with fresh cache directories"
            or run["startup"] != "empty stdin, process launch through exit"
            or run["steady"] != "wall time reading the middle of three equal output blocks"):
        raise ValueError("unexpected backend protocol")
    for case in run["workloads"]:
        routes = [dict(route, identity=receipt["compilers"][route["compiler"]])
                  for route in case["routes"]]
        if [r["backend"] for r in routes if r["compiler"] == compiler] != list(BACKENDS):
            raise ValueError("incomplete backend matrix")
        scores = {(s["compiler"], s["backend"]): s
                  for s in summarize(dict(case, routes=routes), run["rounds"])}
        for route in routes:
            if route["compiler"] != compiler:
                continue
            backend = route["backend"]
            expected = dict(revision=receipt["revision"], workload=case["name"],
                            scope="inline" if compiler == "production" else "standalone",
                            method="fresh-native-stream")
            if not expected.items() <= route.items():
                raise ValueError("incompatible compiler measurement")
            label = [case["name"], backend if backend == "direct" else backend.upper()]
            failure = UNSUPPORTED.get((compiler, case["name"], backend))
            if failure:
                if (route["status"] != "unsupported" or route["exit"] != 2
                        or route["error"] != failure.decode() or route["samples"]):
                    raise ValueError("changed backend support")
                yield [*label, 0, "unsupported", "", "", ""]
                continue
            if (compiler, backend) not in scores or route["warmup"]["round"] != 0:
                raise ValueError("unmatched backend samples")
            score = scores[compiler, backend]
            c = scores.get((compiler, "c"))
            if backend != "c" and (not c or score["steady_ns"]["mean"] <= c["steady_ns"]["mean"]
                    or backend == "direct" and any(score[k]["mean"] >= c[k]["mean"]
                                                  for k in ("build_ns", "startup_ns"))):
                raise ValueError("review the backend recommendation")
            yield [*label, score["count"],
                   *(milliseconds(score[k]["mean"]) for k in ("build_ns", "startup_ns", "steady_ns")),
                   mean(s["artifact_bytes"] for s in route["samples"])]


def edits(run):
    phases = ("clean", "unchanged", "leaf", "fan-out", "contract", "unsafe", "signature", "restore")
    if (run["rounds"], run["warmup_rounds"], run["backends"], len(run["samples"])) != (2, 1, ["c"], 32):
        raise ValueError("unexpected edit protocol")
    for phase in phases:
        rejected = phase in ("contract", "unsafe", "signature")
        rows = [r for r in run["samples"] if r["phase"] == phase]
        if len({r["source_sha256"] for r in rows}) != 1:
            raise ValueError("different edits")
        values = [phase, "rejected" if rejected else "passed"]
        for scope, backend in (("build", "c"), ("verify", None)):
            group = [r for r in rows if r["scope"] == scope]
            if ([r["round"] for r in group] != [1, 2]
                    or any(r["backend"] != backend or r["timeout"] or r["exit"] != int(rejected)
                           for r in group)):
                raise ValueError("unmatched edit samples")
            values.append(milliseconds(mean(r["wall_ns"] for r in group)))
            if backend:
                values.append(mean(r["proof_counters"]["cache_hits"] for r in group))
        yield values


def disk_rows(run):
    if (run["backend"], run["scope"], run["cycles"]) != ("direct", "build", 2):
        raise ValueError("unexpected disk protocol")
    for budget in ("disabled", "constrained", "normal"):
        rows = [r for r in run["rows"] if r["budget"] == budget]
        if len(rows) != 15 or any(r["workload"] != "corpus" for r in rows):
            raise ValueError("unexpected disk workload")
        yield [budget, len(rows), max(r["output_bytes"] for r in rows),
               max(r["temporary_peak_bytes"] for r in rows),
               *(rows[-1][kind]["retained_bytes"] for kind in ("native", "proof"))]


def sections(receipt):
    run = receipt["backends"]
    tools = ", ".join(t["version"] for t in run["tools"].values())
    counts = ", ".join(f"{w['name']} {w['requests']:,}" for w in run["workloads"])
    yield "Native backend decision", [
        "Keep C as the default. Changing it needs separate approval. C handled every workload "
        "and took less time to process each steady block. Direct built and started faster where "
        "supported. Production direct rejected the transfer signature. LLVM rejected the graph "
        "precondition and the installed compiler has no LLVM backend.",
        f"{receipt['cpu']}. {run['host']}. {receipt['compilers']['production']['compiler']} "
        f"at {receipt['revision'][:7]}, Split {receipt['split'][:7]}, Python {receipt['python']}, "
        f"rustc {receipt['rustc']}, {tools}.",
        "Mean times in ms on one shared host. After one warm-up, Split ran two rounds and "
        "reversed the order for the second. "
        "Build includes verification with fresh caches. Start measures empty input through exit. "
        f"Steady measures reading the middle of three output blocks, including I/O. Requests per block: {counts}. "
        "Bytes measure the executable alone. Graph uses 10 functions in a fan-out, seed 7. "
        "Compare within one workload and compiler only."
    ], [], []
    for compiler, title, note in (
        ("production", "Production compiler", "Split checked each inline proof and the executable output."),
        ("installed", "Installed compiler", "Split checked the standalone proof status and executable output. "
         "The stage reports less proof detail.")
    ):
        columns = ["Workload", "Backend", "n", "Build", "Start", "Steady", "Bytes"]
        yield title, [note], columns, list(backend_rows(receipt, compiler))
    for key, size in (("timing", 100), ("memory", 100), ("disk", 10)):
        expected = dict(shape="fan-out", seed=7, functions=size, eligible=True, failures=[],
                        revision=receipt["revision"],
                        compiler_sha256=receipt["compilers"]["production"]["compiler_sha256"])
        if not expected.items() <= receipt[key].items():
            raise ValueError(f"incompatible {key} run")
    yield "Clean builds and edits", [
        "100 functions, fan-out, seed 7. Mean wall ms over two rounds after one warm-up. "
        "Clean starts with empty caches. Later steps share 64 MiB per cache. Hits count reused "
        "proof queries in the C build. Project verify runs separately without code generation. "
        "Rejected steps measure time to report an error."
    ], ["Phase", "Result", "C build", "Hits", "Project verify"], list(edits(receipt["timing"]))
    yield "Direct backend disk use", [
        "10 functions. Bytes across one clean build and two edit cycles per budget. "
        "Cache limits per kind were zero, 384 bytes and 64 MiB. "
        "Output and temporary files show maxima. Native and proof caches show final retention. "
        "The 1 ms scans can miss short writes. Zero means none observed. The graph produced "
        "no native cache entries to damage. This sweep cannot rank backends by disk use."
    ], ["Budget", "n", "Output", "Temporary", "Native", "Proof"], list(disk_rows(receipt["disk"]))
    memory = receipt["memory"]
    peak = max(r["peak_rss_bytes"]["tree"] for r in memory["commands"] if r["scope"] == "verify")
    idle = memory["workspace"][-1]["retained_rss_bytes"]["tree"]
    control = receipt["isolation"]
    original = isolation(False)
    if control != {"before-repeat": original, "restored-isolation": original, "after-repeat": isolation(True)}:
        raise ValueError("review the solver failure control")
    yield "Verification limits", [
        f"One separate 100-function verify cycle peaked at {peak / 2**20:.2f} MiB of sampled tree RSS. "
        f"The workspace retained {idle / 2**20:.2f} MiB after two cycles and 100 ms idle. "
        "Scans can miss peaks and count shared pages twice. Live allocations were unavailable. "
        "Other work overlapped the memory measurements, so the before and after peaks cannot establish a regression bound.",
        "We rejected grouping Z3 queries. When the solver failed on f96, grouping hid the f99 "
        "counterexample x = 255. Restoring the original compiler restored the diagnostic. "
        "All tables use the original compiler."
    ], [], []
