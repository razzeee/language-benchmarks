import argparse
import json
from pathlib import Path

from agents import aggregate
from bench import summarize
from blood import LOG_HASH, LOG_ID, OUTPUT_HASH, PATTERN
from calibrate import RULE, select_model
from catalog import REVISION, coverage
from compiler_decision import sections
import comparisons
from efficiency import paired_times
from workloads import corpus, digest


def table(columns, rows):
    yield "| " + " | ".join(columns) + " |"
    yield "| " + " | ".join("---" for _ in columns) + " |"
    for row in rows:
        yield "| " + " | ".join(str(x) for x in row) + " |"
    yield ""


def phase(summary, key, metric="ms", stat="median"):
    if key not in summary:
        return ""
    if key.endswith("_bytes"):
        return f"{summary[key][stat] / 1024:,.1f}"
    return f"{summary[key][metric][stat]:,.2f}"


def verify(row, rounds):
    if row["status"] in ("missing-tool", "error", "no-adapter"):
        if "summary" in row:
            raise ValueError("unscored row has summary")
        return {}
    if row["status"] not in ("matched", "check-only") or len(row["samples"]) != rounds:
        raise ValueError("missing observations")
    summary = summarize(row["samples"])
    if summary != row["summary"] or ("execute" in summary) != (
        row["status"] == "matched"
    ):
        raise ValueError("incorrect summary")
    return summary


def load_results(directory):
    def read(name):
        return json.loads((directory / f"{name}.json").read_text())

    local = read("local")
    local["comparisons"] = list(comparisons.sections(directory))
    if (directory / "compiler.json").exists():
        local["decision"] = list(sections(read("compiler")))
    for name in (
        "search",
        "stream",
        "million",
        "catalog",
        "verification",
        "verification-before",
    ):
        if (directory / f"{name}.json").exists():
            local[name] = read(name)
    if (directory / "loops.json").exists():
        local["loops"] = read("loops")
    if (directory / "kernels.json").exists():
        kernels = read("kernels")
        if (
            kernels["cpu"] != local["cpu"]
            or kernels["platform"] != local["platform"]
            or [s["task"] for s in kernels["suites"]] != ["fannkuch"]
        ):
            raise ValueError("unexpected kernel receipt")
        local["suites"] = [
            s for s in local["suites"] if s["task"] != "fannkuch"
        ] + kernels["suites"]
        local["kernel_start"] = kernels["started_utc"]
    return (
        local,
        read("log" if (directory / "log.json").exists() else "grep"),
        read("agents"),
        read("blood-targets"),
        read("scale"),
    )


def report(local, grep, agent, published, scale, *, studies=None):
    checks = {}
    yield "# Language benchmark results"
    yield ""
    for title, notes, columns, rows in local.get("decision", []):
        yield f"## {title}"
        yield ""
        for note in notes:
            yield note
            yield ""
        if columns:
            yield from table(columns, rows)
    if "decision" in local:
        yield "## Local language comparisons"
        yield ""
    yield f"Exploratory run on {local['cpu']}, {local['platform']}. Started {local['started_utc']}. Times are in milliseconds. Blank cells mean no measurement."
    yield ""
    for suite in local["suites"]:
        policy = suite["task"] == "publish"
        inputs, answers = (
            corpus() if policy else (b"", b"73196\nPfannkuchen(10) = 38\n")
        )
        if (
            digest(inputs) != suite["input_sha256"]
            or digest(answers) != suite["output_sha256"]
        ):
            raise ValueError("unexpected workload")
        yield "## Search publication" if policy else "## Fannkuch redux, N = 10"
        yield ""
        yield f"Median of {suite['rounds']} rounds. Each round uses fresh directories. Execution includes startup and I/O."
        yield ""
        if policy:
            yield "The reference and equivalent edit each had to match 131,072 answers. Check commands differ in scope. Verus includes proof. gilt checks types with `samples` and no examples. Both compilers prove during builds. See the [commands](local.json)."
            yield ""
        else:
            yield f"Run started {local.get('kernel_start', local['started_utc'])}. gilt uses runtime checks only. Implementations and compiler flags differ."
            yield ""
        rows = []
        costs = []
        for lang, row in suite["rows"].items():
            summary = verify(row, suite["rounds"])
            if not policy and row["status"] == "no-adapter" and lang != "gilt":
                continue
            label = "gilt native" if lang == "gilt" else lang
            rows.append(
                [
                    label,
                    row["status"],
                    *(
                        phase(summary, k)
                        for k in (
                            "check_clean",
                            "check_noop",
                            "check_edit",
                            "prove",
                            "compile_clean",
                            "compile_edit",
                            "execute",
                        )
                    ),
                ]
            )
            if summary:
                costs.append(
                    [
                        label,
                        phase(summary, "check_edit", stat="p95"),
                        phase(summary, "compile_clean", stat="p95"),
                        phase(summary, "execute", stat="p95"),
                        *(
                            phase(summary, k, "max_rss_kib")
                            for k in ("check_edit", "compile_clean", "execute")
                        ),
                        phase(summary, "artifact_bytes"),
                        phase(summary, "workspace_bytes"),
                    ]
                )
        if suite["task"] == "fannkuch" and suite["upstream"] == REVISION:
            if all(suite["rows"].get(k, {}).get("status") == "matched" for k in ("gilt", "blood")):
                checks["clbg-kernels"] = "Fannkuch N=10"
        yield from table(
            [
                "Language",
                "Status",
                "Check",
                "No edit",
                "Edit check",
                "Separate proof",
                "Build",
                "Edit build",
                "Run",
            ],
            rows,
        )
        yield "Peak RSS is the median of each command's maximum RSS in KiB. File sizes are in KiB. The workspace includes the artifact."
        yield ""
        yield from table(
            [
                "Language",
                "Edit check p95",
                "Build p95",
                "Run p95",
                "Edit check RSS",
                "Build RSS",
                "Run RSS",
                "Artifact",
                "Workspace",
            ],
            costs,
        )
    if "loops" in local:
        loops = local["loops"]
        proof = loops["rows"]["gilt-verified"]["proof"]
        if (
            loops["task"] != "reverse"
            or proof["status"] != "passed"
            or proof["loops"] != 2
            or proof["obligations"] < 1
        ):
            raise ValueError("unexpected loop proof")
        yield "## gilt prefix reversal"
        yield ""
        yield f"Median of {loops['rounds']} rounds starting {loops['started_utc']}. The verified build discharged {proof['obligations']} obligations. Both modes keep runtime checks and emit identical C. Execution includes startup and a reversal of 65,536 entries."
        yield ""
        rows = []
        for name, row in loops["rows"].items():
            s = verify(row, loops["rounds"])
            rows.append(
                [
                    name,
                    phase(s, "prove"),
                    phase(s, "compile_clean"),
                    phase(s, "compile_clean", "max_rss_kib"),
                    phase(s, "execute"),
                    phase(s, "artifact_bytes"),
                ]
            )
        yield from table(
            ["Mode", "Separate proof", "Build", "Build RSS KiB", "Run", "Artifact KiB"],
            rows,
        )
    yield "## Check time by source size"
    yield ""
    yield f"Median of {scale['rounds']} rounds per size. Each checker had to reject an undefined name in the last function. The edit reverses the equality in that function. These checks omit proof."
    yield ""
    rows = []
    for group in scale["results"]:
        for lang, row in group["rows"].items():
            s = verify(row, scale["rounds"])
            rows.append(
                [
                    group["added_functions"],
                    lang,
                    row["status"],
                    row.get("source_bytes", ""),
                    phase(s, "check_clean"),
                    phase(s, "check_edit"),
                    phase(s, "check_clean", "max_rss_kib"),
                ]
            )
    yield from table(
        [
            "Added functions",
            "Language",
            "Status",
            "Source bytes",
            "Check",
            "Edit check",
            "Check RSS KiB",
        ],
        rows,
    )
    if (
        grep["workload"] != LOG_ID
        or grep["input_sha256"] != LOG_HASH
        or grep["output_sha256"] != OUTPUT_HASH
        or grep["pattern"] != PATTERN
    ):
        raise ValueError("unexpected log")
    yield "## Blood's 50 MB regex workload"
    yield ""
    yield "Local times include draining 28,166 matching lines. Blood's published measurements used different hardware and tool versions. The gilt implementation specializes in this single pattern. The other tools accept arbitrary regexes."
    yield ""
    rows = []
    for lang, row in grep["rows"].items():
        s = verify(row, grep["rounds"])
        rows.append(
            [
                lang,
                row["status"],
                phase(s, "execute"),
                phase(s, "execute", stat="p95"),
                phase(s, "execute", "max_rss_kib"),
            ]
        )
    yield from table(["Tool", "Status", "Median", "p95", "Peak RSS KiB"], rows)
    if all(grep["rows"].get(k, {}).get("status") == "matched" for k in ("bgrep", "gilt-fixed")):
        checks["cli-suite"] = "fixed log pattern"
    for key, heading, note in (
        (
            "search",
            "General search",
            "gilt uses PCRE2 or literal search. In mt cases gilt requests eight workers and rivals choose their worker count. All tools use one worker in 1t cases. Compiler inputs use Blood 0.0.21.",
        ),
        (
            "stream",
            "JSON traversal",
            "Each invocation traverses the document three times. The oracle checks counts, decoded string hashes and number bits.",
        ),
    ):
        if key not in local:
            continue
        yield f"## {heading}"
        yield ""
        yield note
        yield ""
        reference = "gilt-pcre2" if key == "search" else "gilt"
        groups = local[key]["groups"]
        rival = "bgrep" if key == "search" else "blood"
        if groups and all(
            group["rows"].get(tool, {}).get("status") == "matched"
            for group in groups.values()
            for tool in (reference, rival)
        ):
            if key == "search":
                checks["cli-suite"] = f"{len(groups)} searches"
            else:
                checks["json"] = "traversal"
        yield "Each ratio divides the target time by gilt time in the same round. Below 1 means faster. The interval covers the median ratio with at least 95% confidence under independent, identically distributed rounds. A range spanning 1 leaves the ordering uncertain. Intervals require six rounds and exclude self-comparisons. CPU time sums user and system time across workers."
        yield ""
        rows = []
        metrics = {}
        for task, group in local[key]["groups"].items():
            unavailable = group.get("energy_unavailable")
            if unavailable:
                yield f"{task}: package energy unavailable. {unavailable}"
                yield ""
            for name, row in group["rows"].items():
                summary = verify(row, group["rounds"])
                if "execute" not in summary:
                    yield f"{task}: {name} excluded ({row['status']})."
                    yield ""
                    continue
                ratio, interval = None, None
                if group["rows"].get(reference, {}).get("status") == "matched":
                    ratio, interval = paired_times(group, name, reference)
                if bool(group.get("package_ranges_uj") and not unavailable) != (
                    "package_j" in summary["execute"]
                ):
                    raise ValueError("package counter metadata mismatch")
                for metric, label in (("cpu_ms", "CPU ms"), ("package_j", "Package J")):
                    if metric in summary["execute"]:
                        metrics[metric] = label
                rows.append(
                    [
                        task,
                        name,
                        phase(summary, "execute"),
                        phase(summary, "execute", stat="p95"),
                        phase(summary, "execute", "max_rss_kib"),
                        f"{ratio:.3f}" if ratio is not None else "",
                        f"{interval[0]:.3f} to {interval[1]:.3f}"
                        if interval and name != reference
                        else "",
                        summary["execute"],
                    ]
                )
        for row in rows:
            execution = row.pop()
            row.extend(
                f"{execution[m]['median']:.4f}" if m in execution else ""
                for m in metrics
            )
        yield from table(
            [
                "Task",
                "Target",
                "Median ms",
                "p95 ms",
                "Peak KiB, median",
                "Median ratio",
                "Interval",
                *metrics.values(),
            ],
            rows,
        )
    if "verification" in local:
        yield "## Verification of a byte policy"
        yield ""
        yield "Both gilt commands rejected the same boundary mutation with the same witness. Timings cover valid inputs and include process startup. Each added boolean gate doubles the domain and increases expression size."
        yield ""
        rows = []
        for count, group in local["verification"]["groups"].items():
            earlier = local.get("verification-before", {}).get("groups", {}).get(count)
            if earlier:
                if (
                    earlier["source"] != group["source"]
                    or earlier["witness"] != group["witness"]
                ):
                    raise ValueError("verification tasks differ")
                prior = verify(earlier["rows"]["Exhaustive"], earlier["rounds"])
                rows.append(
                    [
                        count,
                        "Exhaustive before reuse",
                        phase(prior, "prove"),
                        phase(prior, "prove", stat="p95"),
                        phase(prior, "prove", "max_rss_kib"),
                    ]
                )
            for name, row in group["rows"].items():
                summary = verify(row, group["rounds"])
                rows.append(
                    [
                        count,
                        name,
                        phase(summary, "prove"),
                        phase(summary, "prove", stat="p95"),
                        phase(summary, "prove", "max_rss_kib"),
                    ]
                )
        yield from table(
            ["Inputs", "Method", "Median ms", "p95 ms", "Median peak KiB"], rows
        )
    if "million" in local:
        m = local["million"]
        yield "## Incremental type checking"
        yield ""
        yield f"{m['lines']:,} lines in {m['files']:,} files. One cold run took {m['cold_ms']:.2f} ms. Peak RSS was {m['peak_kib']:,} KiB. Warm edits use explicit notifications. Proof and code generation are excluded."
        yield ""
        yield from table(
            ["Edit", "Median ms", "p95 ms"],
            (
                [k, round(s["median"], 4), round(s["p95"], 4)]
                for k, s in m["summary_ms"].items()
            ),
        )
    for title, notes, columns, rows in local.get("comparisons", []):
        if studies is not None:
            studies.append((title, notes, columns, rows))
        yield f"## {title}"
        yield ""
        for note in notes:
            yield note
            yield ""
        yield from table(columns, rows)
    if "catalog" in local:
        yield "## Imported Blood receipts"
        yield ""
        yield "These [upstream measurements](catalog.json) ran on separate hardware. Each row below counts whole invocations across the version's timing documents."
        yield ""
        rows = []
        for version, docs in local["catalog"]["versions"].items():
            arms = [a for d in docs for a in d["arms"]]
            rows.append(
                [
                    version,
                    len(docs),
                    sum(bool(d["checked"] and d["parity"]) for d in docs),
                    len(arms),
                    sum(bool(a["noisy"]) for a in arms),
                ]
            )
        yield from table(["Version", "Documents", "Parity", "Commands", "Noisy"], rows)
        yield "## Blood suite coverage"
        yield ""
        yield f"Catalog revision `{REVISION}`. Run `python3 report.py results` to rebuild this table offline. Runner means the suite has a top-level `run.sh`."
        yield ""
        yield "Local parity names only the subset where gilt and Blood matched the local oracle. None means no matching pair here. See the local sections above for inputs and tool differences."
        yield ""
        yield "Files include all published versions except the cross-suite post-merge verification record. CLI includes film-cli6. Files can contain no timing documents. Unchecked includes missing parity checks. Failed counts checked documents without confirmed parity. Noisy and disqualified count whole commands. The separate per-pass figures below never count as local checks."
        yield ""
        columns = ["Suite", "Runner", "Local parity", "Upstream files", "Documents",
                   "Unchecked", "Failed", "Noisy", "Disqualified", "Difference or next step"]
        rows = [
            [name, "yes" if row["runner"] else "no", checks.get(name, "none"),
             row["files"], row["documents"], row["unchecked"], row["failed"],
             row["noisy"], row["disqualified"], row["gap"]]
            for name, row in coverage(local["catalog"]).items()
        ]
        if studies is not None:
            studies.append(("Blood suite coverage", [
                f"Revision {REVISION}. Local parity requires gilt and Blood to match the same oracle. The other columns count upstream receipts and whole commands across versions.",
            ], columns, rows))
        yield from table(columns, rows)
    if aggregate(agent["trials"]) != agent["summary"]:
        raise ValueError("incorrect agent totals")
    choice = select_model(agent["trials"])
    if choice != agent.get("calibration"):
        raise ValueError("incorrect model selection")
    if choice:
        yield "## Clearing model selection"
        yield ""
        yield f"Default: {choice['selected'] or 'none'}. Each model tried the same task twice per language. A hidden failure passed the public checks. Only independent passes enter the mutation audit."
        yield ""
        yield RULE
        yield ""
        yield from table(
            [
                "Model",
                "Eligible",
                "Public passes",
                "Independent passes",
                "Hidden failures",
                "Languages with hidden failures",
                "Repairs",
                "Missed mutations",
                "Distinct misses",
                "Output tokens",
            ],
            (
                [
                    model,
                    "Yes" if s["eligible"] else "No",
                    s["public"],
                    s["public"] - s["hidden"],
                    s["hidden"],
                    s["languages"],
                    s["repairs"],
                    f"{s['missed']}/{s['audited']}",
                    s["distinct"],
                    s["output"],
                ]
                for model, s in choice["scores"].items()
            ),
        )
    yield "## Recorded agent trials"
    yield ""
    models = sorted({json.dumps(a["model"], sort_keys=True) for a in agent["summary"]})
    for i, model in enumerate(models, 1):
        yield f"Model {i}: `{model}`"
        yield ""
    yield f"Source: {agent['source']}. First and final passes use scheduled tasks as the denominator. Defect counts measure separate seeded regressions."
    yield ""
    yield "Total tokens include input, output, reasoning and cache reads and writes across all attempts. Tokens per pass divide that total, including failed attempts, by final passes after independent checks. Missing receipts leave affected totals blank. Zero passes leave the ratio blank."
    yield ""
    rows = []
    for a in agent["summary"]:
        t = a["known_tokens"]
        rows.append(
            [
                a["study"],
                a["task"],
                a["language"],
                models.index(json.dumps(a["model"], sort_keys=True)) + 1,
                a["scheduled"],
                a["first_pass"],
                a["final_pass"],
                a["repair_requests"],
                a["rejected"],
                a["hidden_fail"],
                a["timeouts"],
                a["no_response"],
                a["unknown_usage"],
                *[
                    a[key] if a[key] is not None else ""
                    for key in ("initial_input", "repair_input")
                ],
                *[
                    t[k] if not a["unknown_usage"] else ""
                    for k in ("input", "output", "reasoning")
                ],
                a["total_tokens"] if a["total_tokens"] is not None else "",
                f"{a['tokens_per_pass']:.2f}"
                if a["tokens_per_pass"] is not None
                else "",
                f"{a['missed_defects']}/{a['defects']}" if a["defects"] else "",
            ]
        )
    yield from table(
        [
            "Study",
            "Task",
            "Language",
            "Model",
            "Planned",
            "First",
            "Final",
            "Retries",
            "Rejected",
            "Hidden failures",
            "Timeouts",
            "No response",
            "Unknown usage",
            "Initial input",
            "Repair input",
            "Input",
            "Output",
            "Reasoning",
            "Total tokens",
            "Tokens per pass",
            "Missed defects",
        ],
        rows,
    )
    timed = [a for a in agent["summary"] if "timing" in a]
    if timed:
        yield "### Agent timing"
        yield ""
        yield "Medians in seconds with sample counts. Request time includes failed calls. Grading sums checks per assessed trial. Time to pass includes repairs and covers successful trials only. All three exclude seeded defects. Provider load, network latency and hardware vary."
        yield ""
        rows = []
        for a in timed:
            row = [a["study"], a["task"], a["language"], models.index(json.dumps(a["model"], sort_keys=True)) + 1]
            for key in ("request_seconds", "grading_seconds", "pass_seconds"):
                sample = a["timing"].get(key)
                row.append(f"{sample['median']:.4f}, n={sample['samples']}" if sample else "")
            rows.append(row)
        yield from table(
            ["Study", "Task", "Language", "Model", "Request", "Grading", "Time to pass"],
            rows,
        )
    yield "## Published targets"
    yield ""
    yield f"Blood {published['version']}. The site reports time per pass. These figures come from the [pinned upstream results](https://github.com/anomalyco/blood-benchmarks/tree/{published['pin']}/results/v0.0.17)."
    yield ""
    yield from table(
        ["Workload", "Blood ms", "Rival", "Rival ms", "Site verdict"],
        (
            [
                r["workload"],
                f"{r['blood_ms']:.3f}",
                r["rival"],
                f"{r['rival_ms']:.3f}",
                "tie"
                if r["tie"]
                else ("Blood faster" if r["rival_over_blood"] > 1 else "rival faster"),
            ]
            for r in published["rows"]
        ),
    )
    yield f"WebAssembly sizes in bytes after gzip. Blood {published['wasm']['blood']}."
    yield ""
    yield from table(
        ["Build", "Blood", "Rust"],
        (
            [r["build"], r["blood_gzip"], r["rust_gzip"]]
            for r in published["wasm"]["rows"]
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    text = "\n".join(report(*load_results(args.directory)))
    print(text.rstrip())
