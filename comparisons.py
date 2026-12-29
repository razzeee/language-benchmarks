import json
from collections import Counter
from pathlib import Path
from statistics import median

import csv_comparison as csv
import scanner_comparison as scanner
import station_comparison as stations
import tagged_calls as tagged
from bench import summarize
from efficiency import paired_ratio, paired_times
from workloads import digest

ROOT = Path(__file__).resolve().parent
CHECKS = ROOT / "checks"


def solver_table():
    manifest = (CHECKS / "quantified-v1.json").read_bytes()
    fingerprint = digest(manifest)
    expected = {(r["goal"], r["case"], r["size"]): r for r in json.loads(manifest)}
    notes = [
        f"python3 quantified.py checks {len(expected)} cases. SHA-256 of checks/quantified-v1.json: {fingerprint}.",
        "Each case has admission and violation queries. One observation per query and configuration gives no confidence interval. A lost session leaves the second query unanswered.",
        "The default cvc5 configuration rejected constant arrays. See checks/solver-limits-v1.md for resource limits and individual query receipts.",
    ]
    rows = []
    for label, suffix, flag in [("default", "-default-arrays", " --default-arrays"),
                                ("arrays-exp", "", "")]:
        data = json.loads((CHECKS / f"solver-limits-v1{suffix}.json").read_bytes())
        if data["version"] != 1 or data["quantified_v1_sha256"] != fingerprint:
            raise ValueError("solver input manifest mismatch")
        notes.append(f"python3 solver_limits.py{flag}: " + ", ".join(data["versions"].values()))
        for mode in ("fresh", "paired"):
            for solver in ("z3", "cvc5"):
                failures = Counter()
                sizes = []
                pending = expected.copy()
                for case in data["cases"]:
                    if case["mode"] != mode:
                        continue
                    fixture = pending.pop((case["goal"], case["case"], case["size"]))
                    for query in ("admission", "violation"):
                        outcome = case[solver][query]["outcome"]
                        if outcome != fixture["expected_" + query]:
                            failures[outcome] += 1
                            sizes.append(case["size"])
                if pending:
                    raise ValueError("missing solver cases")
                n = len(expected) * 2
                rows.append([label, mode, solver, n, n - len(sizes),
                             ", ".join(f"{k}: {v}" for k, v in sorted(failures.items())),
                             min(sizes, default="none")])
    return ("Quantified solver limits v1", notes,
            ["cvc5 arrays", "Session", "Solver", "Queries", "Expected answers",
             "Other outcomes", "First failing size"], rows)


def provenance(data, names):
    sources = {name: digest((ROOT / "kernels" / name).read_bytes()) for name in names}
    if data.get("sources") != sources:
        raise ValueError("unverified sources")
    tools = []
    for name, version in data["tools"].items():
        if not version:
            raise ValueError(f"{name}: missing-tool")
        tools.append(f"{name}: {version[0] if isinstance(version, list) else version}")
    return [f"Input SHA-256: {data['input_sha256']}.", "; ".join(tools)]


def local_pair(data, csv_task, notes):
    count = data["input_rows"]
    if csv_task:
        copies = data["copies"]
        if count != 3 * copies or copies < 1:
            raise ValueError("mismatched input_rows")
        expected = dict(task="local-csv-v1", input_sha256=digest(csv.DATA * copies),
                        output_sha256=digest(csv.EXPECTED * copies),
                        rejected={k: digest(v) for k, v in csv.INVALID.items()})
        sources = ["csv.gilt", "decode_csv.py"]
    else:
        spec = stations.receipt(data["rounds"], count)
        if spec.get("status") == "skipped":
            raise ValueError(spec["reason"])
        copies, tail = divmod(count, len(stations.READINGS))
        payload = stations.fixture(copies, tail)
        expected = {key: spec[key] for key in ("task", "size", "limits", "validation")}
        expected.update(input_sha256=digest(payload), output_sha256=digest(stations.oracle(copies, tail)))
        sources = ["stations.gilt", "stations.py"]
    expected["input_rows"] = count
    for key, value in expected.items():
        if data.get(key) != value:
            raise ValueError(f"mismatched {key}")
    medians = []
    for tool in ("gilt", "python"):
        row = data["rows"].get(tool, {})
        if row.get("status") != "matched":
            raise ValueError(f"{tool}: {row.get('status', 'missing-tool')}")
        if not data["tools"].get(tool):
            raise ValueError(f"{tool}: missing-tool")
        for key, value in expected.items():
            if row.get(key, value) != value:
                raise ValueError(f"{tool}: mismatched {key}")
        if row["summary"] != summarize(row["samples"]):
            raise ValueError(f"{tool}: incorrect summary")
        medians.append(f"{row['summary']['execute']['ms']['median']:.3f}")
    notes.extend(provenance(data, sources))
    ratio, interval = paired_times(dict(data, warmups=0), "python", "gilt")
    return [[count, data["rounds"], *medians, *format_ratio(ratio, interval)]]


def format_ratio(ratio, interval):
    return f"{ratio:.3f}", f"{interval[0]:.3f} to {interval[1]:.3f}" if interval else "unavailable"


def tagged_rows(data, notes):
    n, repeats = data["rounds"], data["repeats"]
    if (data["task"] != "tagged-calls-v1" or n < 1 or not 1 <= repeats <= 10000
            or data["input_sha256"] != digest(tagged.DATA * repeats)):
        raise ValueError("mismatched tagged input")
    for tool in ("gilt", "gcc", "node"):
        if not data["tools"].get(tool):
            raise ValueError(f"{tool}: missing-tool")
    notes.extend(provenance(data, ["tagged.gilt", "tagged.c", "tagged.mjs"]))
    expected = {
        f"{kind}/{use}": digest("".join(
            tagged.expected(kind, use, x) + "\n" for x in tagged.INPUTS
        ).encode() * repeats)
        for kind, use in tagged.CALLS
    }

    def complete(values):
        return len(values) == n and all(type(x) is int and x > 0 for x in values)

    rows = []
    routes = ["native", "web", "wasm"]
    for route in routes:
        group = data["routes"].get(route, {})
        if group.get("status") != "matched":
            notes.append(f"{route}: {group.get('status', 'missing validation status')}.")
            continue
        if not complete(group["startup_ns"]):
            raise ValueError(f"{route}: incomplete startup samples")
        validated = {}
        for name in sorted(group["rows"].keys() - expected.keys()):
            notes.append(f"{route} {name}: unknown call.")
        for name, output in expected.items():
            row = group["rows"].get(name, {})
            if row.get("status") != "matched":
                notes.append(f"{route} {name}: {row.get('status', 'missing validation status')}.")
                continue
            if (row.get("calls") != repeats * len(tagged.INPUTS)
                    or not complete(row.get("steady_ns", []))
                    or row.get("input_sha256") != data["input_sha256"]
                    or row.get("output_sha256") != output):
                notes.append(f"{route} {name}: mismatched work.")
                continue
            validated[name] = row["steady_ns"]
            kind, use = name.split("/")
            reference = validated.get(f"scalar/{use}")
            ratio = ("", "")
            if kind != "scalar" and reference:
                ratio = format_ratio(*paired_ratio(row["steady_ns"], reference))
            allocation = row.get("allocation") or {}
            count = allocation.get("bytes")
            profile = "unavailable"
            if allocation.get("status") == "unavailable":
                profile = allocation.get("reason") or "unavailable"
            elif (allocation.get("status") == "measured" and route != "native"
                  and allocation.get("counter") == "V8 total_allocated_bytes"
                  and allocation.get("samples") == 1 and type(count) is int and count >= 0):
                profile = count
            rows.append([route, name, row["calls"], n, median(row["steady_ns"]), *ratio,
                         median(group["startup_ns"]), profile])
    if not rows:
        raise ValueError("no validated calls")
    order = data.get("startup_order", [])
    if len(order) != n or any(turn != (routes[::-1] if i % 2 else routes)
                              for i, turn in enumerate(order)):
        raise ValueError("invalid startup order")
    return rows


def timings(directory):
    original = None
    for name, title, policy, command in (
        ("csv", "Local CSV v1", "Check every field and reject four malformed inputs.",
         "csv_comparison.py csv.json --copies {copies}"),
        ("csv-replay", "Local CSV replay v1", "Each run has its own paired interval.",
         "csv_comparison.py csv-replay.json --copies {copies}"),
        ("stations", "Local 1BRC v1", "Check each station on generated ASCII rows. The budget limits reduced runs to one million rows.",
         "station_comparison.py stations.json --rows {input_rows}"),
        ("stations-reduced", "Local 1BRC reduced v1", "Check counts, extrema and rounded means for three stations on generated ASCII rows.",
         "station_comparison.py stations-reduced.json --rows {input_rows}"),
        ("tagged", "Tagged calls v1", "Compare batches within one route and use. Startup covers a separate process. Each V8 allocation profile includes host overhead.",
         "tagged_calls.py tagged.json --repeats {repeats}"),
        ("tagged-replay", "Tagged calls replay v1", "Startup covers a separate process. Each V8 allocation profile includes host overhead.",
         "tagged_calls.py tagged-replay.json --repeats {repeats}"),
    ):
        path = directory / f"{name}.json"
        if name.endswith(("-replay", "-reduced")) and not path.exists():
            continue
        notes = [policy]
        try:
            if not path.exists():
                raise ValueError(f"No {path.name} receipt. Run python3 {command.split(' --')[0]}")
            data = json.loads(path.read_bytes())
            if name.startswith("stations"):
                notes.append(f"Requested size: {data['size']}. This receipt covers only that size.")
            notes.append(f"python3 {command.format(**data)} --rounds {data['rounds']}")
            if data.get("status", "matched") != "matched":
                raise ValueError(f"{data['status']}: {data.get('reason', 'no measurement')}")
            if name.startswith("tagged"):
                columns = ["Route", "Call", "Calls", "Rounds", "Median batch ns", "Batch / scalar",
                           "95% interval", "Median startup ns", "Profile bytes"]
                rows = tagged_rows(data, notes)
                notes.append("Ratios pair batches with the scalar call in the same round, route and use. Intervals for the median assume independent rounds.")
                if data["rounds"] < 6:
                    notes.append("Fewer than six rounds give no paired 95% interval.")
            else:
                columns = ["Rows", "Rounds", "gilt median ms", "Python median ms", "Python / gilt", "95% interval"]
                rows = local_pair(data, name.startswith("csv"), notes)
                if name == "csv":
                    original = data["tools"]["gilt"]
                elif name == "csv-replay" and original:
                    binary = "the same" if data["tools"]["gilt"] == original else "a different"
                    notes.append(f"This repeat uses {binary} gilt binary.")
                notes.append("Times include startup and I/O. The interval for the median paired ratio assumes independent rounds. These inputs differ from Blood's.")
        except (ValueError, KeyError, IndexError, TypeError) as error:
            columns, rows = ["Evidence", "Reason"], [["unavailable", str(error)]]
        yield title, notes, columns, rows


def scanner_status(case):
    fixture = next((item for item in scanner.CASES
                    if (item["dialect"], item["name"]) == (case["dialect"], case["name"])), None)
    if not fixture or case.get("source_sha256") != digest(fixture["source"].encode()):
        return "mismatch"
    statuses = {case.get("status")}
    if any(case.get(key) != value for key, value in fixture.items()):
        statuses.add("mismatch")
    for side in ("installed", "rust"):
        result = case.get(side, {})
        statuses.add(result.get("status"))
        if result.get("status") == "pass" and result.get("events") != fixture["expected"]:
            statuses.add("mismatch")
    if statuses == {"pass"}:
        return "pass"
    return next((s for s in ("failed", "mismatch", "unsupported") if s in statuses), "unavailable")


def sections(directory):
    yield solver_table()
    yield from timings(directory)
    rows = []
    identities = []
    for title, name, command, schema, version, key, field, label in (
        ("Model replay", "models", "python3 models.py", "version", 1,
         "results", "classification", "{solver} {case}"),
        ("Scanner", "scanner", "python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST",
         "schema", "scanner-v1", "cases", "status", "{dialect} {name}"),
    ):
        path = directory / f"{name}.json"
        if not path.exists():
            rows.append([title, "unavailable", f"No {path.name} receipt", command])
            continue
        data = json.loads(path.read_bytes())
        if data.get(schema) != version:
            raise ValueError(f"unknown {name} receipt")
        for tool, info in data.get("tools", {}).items():
            identity = info.get("sha256") or info.get("reason", "unavailable")
            identities.append(f"{title} {tool} SHA-256: {identity}.")
        for case in data[key]:
            status = scanner_status(case) if name == "scanner" else case[field]
            rows.append([f"{title}: {label.format(**case)}", status,
                         case.get("source_sha256", "unavailable"), command])
    rows.extend([
        ["Contract migration", "controls only", "Inclusive deadlines and partial repairs", "python3 -m unittest test_contract_migration"],
        ["Stale result", "controls only", "Old and cancelled callbacks", "python3 -m unittest test_stale_result"],
        ["Package energy", "synthetic controls", "Wrap, denied access and ambiguous intervals", "python3 -m unittest test_suite.Benchmarks.test_energy_interval test_suite.Benchmarks.test_paired_energy"],
    ])
    yield ("Correctness checks v1", [
        *identities,
        "The maintenance protocols specify deterministic scorer checks. They give no estimate of agent success. No rehearsal results are archived here.",
        "Synthetic counters give no measured joules. Only search and JSON runs with package readings can report energy.",
    ], ["Study", "Evidence", "Source SHA-256 or scope", "Command"], rows)
