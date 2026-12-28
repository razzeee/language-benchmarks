import json
from statistics import mean

from compiler_backends import BACKENDS, STEADY, UNSUPPORTED, summarize
from compiler_corpus import SHAPES, generate, graph_contracts
from compiler_edits import CACHE_BYTES, SOURCE, failures, sequence
from workloads import digest


REVISION = "871d064418c053306081c1e4b715af28aa7f4f43"
METADATA = ("shape", "functions", "seed", "revision", "compiler_sha256")


def original(data, expected):
    if digest((json.dumps(data) + "\n").encode()) != expected:
        raise ValueError("receipt differs from the recorded measurement")


def require(row, **expected):
    if not expected.items() <= row.items():
        raise ValueError(f"expected {expected}")


def check_commands(run, steps):
    order = [(scope, step) for scope in ("build", "verify") for step in steps]
    for row, (scope, step) in zip(run["commands"], order, strict=True):
        require(row, scope=scope, phase=step.phase, interrupted=False,
                source_sha256=digest(step.source), exit=int(step.expected is None))
    require(run, cycles=2, interval_ms=1, idle_ms=100, workspace_exit=0)
    controls = {r["phase"]: r for r in run["parity"]["rows"] if r["scope"] == "workspace"}
    checkpoints = [(cycle, step) for cycle in (1, 2) for step in [*steps[cycle-1:], None]]
    for row, (cycle, step) in zip(run["workspace"], checkpoints, strict=True):
        require(row, cycle=cycle, phase=step.phase if step else "idle")
        if step:
            control = controls[step.phase]
            require(row, source_sha256=digest(step.source), reply=control["warm"],
                    changed=step.changed, affected=control["affected"], notification=control["notification"])


def check_timing(run, steps):
    require(run, rounds=2, warmup_rounds=1, backends=["c"],
            native_cache_bytes=CACHE_BYTES, proof_cache_bytes=CACHE_BYTES)
    order = [(turn, scope, step) for turn in (0, 1, 2) for scope in ("build", "verify") for step in steps]
    if len(run["warmups"]) != 16:
        raise ValueError("incomplete warm-up")
    for row, (turn, scope, step) in zip(run["warmups"] + run["samples"], order, strict=True):
        require(row, round=turn, scope=scope, backend="c" if scope == "build" else None,
                phase=step.phase, source_sha256=digest(step.source), timeout=False,
                exit=int(step.expected is None))
        if scope == "build":
            require(row, output_sha256=digest(step.expected) if step.expected else None)
        if turn:
            profile = row["profile"]
            if (min(row["wall_ns"], row["cpu_ns"]) <= 0 or not profile["stages"]
                    or any(min(s["calls"], s["elapsed_ns"]) <= 0 for s in profile["stages"].values())):
                raise ValueError("invalid timed sample or profile")
            for key, value in row.get("proof_counters", {}).items():
                if profile["counters"]["proof." + key] != value:
                    raise ValueError("different proof work")


def check_disk(run):
    require(run, backend="direct", scope="build", cycles=2, interval_ms=1)
    clean = {"corpus": {r["phase"]: r["clean"] for r in run["parity"]["rows"] if r["scope"] == "build"},
             "scalar": run["scalar_clean"]}
    budgets = {"disabled": 0, "constrained": 384, "normal": CACHE_BYTES}

    def replay(workload, budget, cycles):
        for cycle in range(1, cycles + 1):
            for phase in list(clean[workload])[cycle-1:]:
                yield dict(workload=workload, budget=budget, phase=phase, cycle=cycle,
                           observed=clean[workload][phase])

    def check(rows, expected):
        for row, control in zip(rows, expected, strict=True):
            if not control.items() <= row.items():
                raise ValueError(f"disk replay differs at {control['phase']}")
            for kind in ("native", "proof"):
                require(row[kind], budget_bytes=budgets[row["budget"]])

    check(run["rows"], (row for w in clean for b in budgets for row in replay(w, b, 2)))
    faults = [(w, k, f) for w, k in (("corpus", "proof"), ("scalar", "native"), ("scalar", "proof"))
              for f in ("corrupt", "interrupt")]
    for recovery, (workload, kind, fault) in zip(run["recovery"], faults, strict=True):
        require(recovery, workload=workload, kind=kind, fault=fault, repaired=True)
        check(recovery["rows"], replay(workload, "normal", 1))


def validate(receipt):
    if set(receipt) != {"revision", "split", "cpu", "python", "rustc", "compilers", "original_sha256",
                        "backends", "timing", "memory", "disk", "isolation", "candidate", "controls",
                        "fresh", "fresh_split", "large"}:
        raise ValueError("unexpected compiler receipt fields")
    hashes = receipt["original_sha256"]
    original(hashes, "9c24e84f9d01ebbbe56c8ff28bc2f9c9176b76fc948af422e5c1ae7de9d339c5")
    original(receipt["backends"], "5abcf2743b0b98a08fa3c8003b6280610aeaea11f50b4114399ad8775a40cf42")
    original(receipt["fresh"], hashes["fresh.json"])
    require(receipt, revision=REVISION, split="0ab035a9eecccb54270a8fd1dc074b4e4dbf4217",
            cpu="AMD Ryzen 5 3600XT, 6 cores, 12 threads", python="3.15.3", rustc="1.100.1",
            fresh_split="0162b2b31dc6dcad605e665d0541a2750c426170")
    candidate = receipt["candidate"]
    require(candidate, revision=REVISION, tracked_changes=True,
            binary="sha256:addba0b50272ac314acaeea07ea41ec14ab08e8e13df5345b27fb3dd6c87a2d9")
    compiler = receipt["compilers"]["production"]["compiler_sha256"]
    steps = list(sequence("fan-out", 100, 7))
    for key, size in (("timing", 100), ("memory", 100), ("disk", 10)):
        before = receipt[key]
        require(before, shape="fan-out", seed=7, functions=size, revision=REVISION, compiler_sha256=compiler)
        parity = before["parity"]
        require(parity, shape="fan-out", seed=7, functions=size, eligible=True, failures=[])
        if failures(parity) or candidate[key]["parity"] != parity:
            raise ValueError("incompatible clean controls")
        for label, run in (("before", before), ("after", candidate[key])):
            require(run, eligible=True, failures=[], timeout_seconds=15)
            if key == "timing":
                check_timing(run, steps)
            elif key == "memory":
                check_commands(run, steps)
            else:
                check_disk(run)
            raw = {k: v for k, v in run.items() if k not in METADATA} if label == "before" else run
            original(raw, hashes[f"{label}-{key}-{size}.json"])
    baseline = isolation(False)
    if receipt["isolation"] != {"before-repeat": baseline, "restored-isolation": baseline,
                                "after-repeat": isolation(True)}:
        raise ValueError("review the solver failure control")
    for label in ("before-repeat", "after-repeat", "restored-isolation"):
        control = receipt["controls"][label]
        original(control, hashes[label + ".json"])
        require(control, exit=3, stderr="")
        require(control["report"], exit=3, status="incomplete")
        expected = receipt["isolation"][label]["results"]
        if control["report"]["results"][-len(expected)-1:-1] != expected:
            raise ValueError("different isolation evidence")
    large = receipt["large"]
    require(large, revision=REVISION, compiler_sha256=compiler, timeout_seconds=3,
            split="6121794ae2fd94caa4f563a46d767f909cd2fffa", total_seconds=35,
            sampled_scratch_limit_bytes=2**26, interval_ms=50, address_space_bytes=2**29, file_bytes=2**24)
    cases = [(size, shape) for size in (1000, 5000) for shape in SHAPES]
    for row, (size, shape) in zip(large["rows"], cases, strict=True):
        require(row, **generate(shape, size, 7)[3], requested_functions=size,
                baseline_sha256=digest(graph_contracts(size, 7)))
    if digest("".join(json.dumps(r) + "\n" for r in large["rows"]).encode()) != hashes["scaling.jsonl"]:
        raise ValueError("different large corpus results")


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


def backend_rows(receipt, compiler, fresh=False):
    run = receipt["fresh" if fresh else "backends"]
    if ([w["name"] for w in run["workloads"]] != ["scalar", "transfer", "graph"]
            or (run["rounds"], run["warmup_rounds"], run["shape"], run["size"], run["seed"])
            != (2, 1, "fan-out", 10, 7)
            or run["build"] != "verified native executable with fresh cache directories"
            or run["startup"] != "empty stdin, process launch through exit"
            or run["order"] != "forward on odd rounds, reverse on even rounds and warmup"
            or run["cache_bytes_per_kind"] != CACHE_BYTES or run["timeout_seconds"] != 60
            or run["steady"] != (STEADY if fresh else "wall time reading the middle of three equal output blocks")):
        raise ValueError("unexpected backend protocol")
    for case in run["workloads"]:
        routes = case["routes"] if fresh else [
            dict(route, identity=receipt["compilers"][route["compiler"]]) for route in case["routes"]]
        if [r["backend"] for r in routes if r["compiler"] == compiler] != list(BACKENDS):
            raise ValueError("incomplete backend matrix")
        scores = {(s["compiler"], s["backend"]): s
                  for s in summarize(dict(case, routes=routes), run["rounds"])}
        for route in routes:
            if route["compiler"] != compiler:
                continue
            backend = route["backend"]
            require(route, identity=receipt["compilers"][compiler],
                    scope="inline" if compiler == "production" else "standalone")
            if not fresh:
                require(route, revision=REVISION, workload=case["name"], method="fresh-native-stream")
            label = [case["name"], backend if backend == "direct" else backend.upper()]
            failure = UNSUPPORTED.get((compiler, case["name"], backend))
            if failure:
                if (route["status"] != "unsupported" or route["exit"] != 2
                        or route["error"] != failure.decode() or route["samples"]):
                    raise ValueError("changed backend support")
                yield [*label, 0, "unsupported", "", "", ""]
                continue
            if (compiler, backend) not in scores:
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
    for step in sequence("fan-out", 100, 7):
        rows = [r for r in run["samples"] if r["phase"] == step.phase]
        values = [step.phase, "rejected" if step.expected is None else "passed"]
        for scope in ("build", "verify"):
            group = [r for r in rows if r["scope"] == scope]
            values.append(milliseconds(mean(r["wall_ns"] for r in group)))
            if scope == "build":
                values.append(mean(r["proof_counters"]["cache_hits"] for r in group))
        yield values


def disk_rows(run):
    for budget in ("disabled", "constrained", "normal"):
        rows = [r for r in run["rows"] if r["budget"] == budget and r["workload"] == "corpus"]
        yield [budget, len(rows), max(r["output_bytes"] for r in rows),
               max(r["temporary_peak_bytes"] for r in rows),
               *(rows[-1][kind]["retained_bytes"] for kind in ("native", "proof"))]


def sections(receipt):
    try:
        validate(receipt)
        yield from tables(receipt)
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise ValueError(f"incomplete compiler evidence: {error}") from error


def tables(receipt):
    run = receipt["backends"]
    tools = ", ".join(t["version"] for t in run["tools"].values())
    counts = ", ".join(f"{w['name']} {w['requests']:,}" for w in run["workloads"])
    yield "Native backend decision", [
        "Keep C as the default. Changing it needs separate approval. C handled all three small cases "
        "and had the shortest mean wall time for each block on a warm process. Direct built and "
        "started faster where supported. Production direct rejected the transfer signature. LLVM rejected the graph "
        "precondition and the installed compiler has no LLVM backend.",
        f"{receipt['cpu']}. {run['host']}. {receipt['compilers']['production']['compiler']} "
        f"at {receipt['revision'][:7]}, Python {receipt['python']}, "
        f"rustc {receipt['rustc']}, {tools}.",
        "Mean times in ms on one shared host. After one warm-up, Split ran two rounds and "
        "reversed the order for the second. "
        "Build includes verification with fresh caches. Start measures empty input through exit. "
        f"Requests per block: {counts}. "
        "Bytes measure the executable alone. Graph uses 10 functions in a fan-out, seed 7. "
        "Compare one workload, compiler and timing method at a time. Both methods include I/O."
    ], [], []
    for fresh, metric, method in (
        (True, "Block", f"Split {receipt['fresh_split'][:7]} read 4,096 warm-up bytes before starting "
         "the timer. Block includes submitting the requests, the last warm-up reply, output and process exit."),
        (False, "Read", f"Split {receipt['split'][:7]} supplied all input up front. Read measures the "
         "parent reading the middle of three blocks. The child could already have buffered output.")
    ):
        for compiler, title, note in (
            ("production", "Production", "Split checked each inline proof and the executable output."),
            ("installed", "Installed", "Split checked standalone proof status and output. "
             "The stage reports less proof detail.")
        ):
            columns = ["Workload", "Backend", "n", "Build", "Start", metric, "Bytes"]
            name = f"{title} compiler, " + ("warm process" if fresh else "historical read")
            yield name, [note, method], columns, list(backend_rows(receipt, compiler, fresh))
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
        "no native cache entries to damage. Recovery matched clean builds after corruption and "
        "interrupted writes for graph proofs and both scalar caches. This sweep cannot rank backends by disk use."
    ], ["Budget", "n", "Output", "Temporary", "Native", "Proof"], list(disk_rows(receipt["disk"]))
    large = receipt["large"]["rows"]
    yield "Larger C builds", [
        "Each build had three seconds. Both chains exceeded the supported call depth of 64. "
        "The other builds timed out. These attempts give no completed build times."
    ], ["Functions", *SHAPES], [[size, *(r["status"] for r in large if r["functions"] == size)]
                                for size in (1000, 5000)]
    memory = receipt["memory"]
    peak = max(r["peak_rss_bytes"]["tree"] for r in memory["commands"] if r["scope"] == "verify")
    idle = memory["workspace"][-1]["retained_rss_bytes"]["tree"]
    def seconds(run):
        return " and ".join(f"{sum(r['wall_ns'] for r in run['timing']['samples'] if r['round'] == turn and r['scope'] == 'verify') / 1e9:.3f}"
                            for turn in (1, 2))

    yield "Verification limits", [
        f"One separate 100-function verify cycle peaked at {peak / 2**20:.2f} MiB of sampled tree RSS. "
        f"The workspace retained {idle / 2**20:.2f} MiB after two cycles and 100 ms idle. "
        "Scans can miss peaks and count shared pages twice. Live allocations were unavailable. "
        "Other work overlapped the memory measurements, so the before and after peaks cannot establish a regression bound.",
        f"Two project verification rounds took {seconds(receipt)} seconds before grouping Z3 queries "
        f"and {seconds(receipt['candidate'])} seconds with grouping. We rejected the change. "
        "When the solver failed on f96, grouping hid the f99 "
        "counterexample x = 255. Restoring the original compiler restored the diagnostic. "
        "All tables use the original compiler."
    ], [], []
