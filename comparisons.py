import json
from collections import Counter
from pathlib import Path
from statistics import median

import csv_comparison as csv
import station_comparison as stations
import tagged_calls as tagged
from bench import summarize
from efficiency import paired_times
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
        payload = stations.BLOCK * copies + b"".join(stations.BLOCK.splitlines(True)[:tail])
        expected = {key: spec[key] for key in ("task", "size", "limits", "validation")}
        expected.update(input_sha256=digest(payload), output_sha256=digest(stations.oracle(copies, tail)))
        sources = ["stations.gilt", "stations.py"]
    expected["input_rows"] = count
    for key, value in expected.items():
        if data.get(key) != value:
            raise ValueError(f"mismatched {key}")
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
    notes.extend(provenance(data, sources))
    ratio, interval = paired_times(dict(data, warmups=0), "python", "gilt")
    return [[count, data["rounds"],
             *(f"{data['rows'][tool]['summary']['execute']['ms']['median']:.3f}" for tool in ("gilt", "python")),
             f"{ratio:.3f}", f"{interval[0]:.3f} to {interval[1]:.3f}" if interval else "unavailable"]]


def tagged_rows(data, notes):
    n, repeats = data["rounds"], data["repeats"]
    if (data["task"] != "tagged-calls-v1" or n < 1 or not 1 <= repeats <= 10000
            or data["input_sha256"] != digest(tagged.DATA * repeats)):
        raise ValueError("mismatched tagged input")
    for tool in ("gilt", "gcc", "node"):
        if not data["tools"].get(tool):
            raise ValueError(f"{tool}: missing-tool")
    notes.extend(provenance(data, ["tagged.gilt", "tagged.c", "tagged.mjs"]))
    rows = []
    for route in ("native", "web", "wasm"):
        group = data["routes"].get(route, {})
        if not group or group.get("status", "matched") != "matched":
            notes.append(f"{route}: {group.get('status', 'unavailable')}.")
            continue
        if len(group["startup_ns"]) != n:
            raise ValueError(f"{route}: incomplete startup samples")
        for name, row in group["rows"].items():
            if row.get("status", "matched") != "matched":
                notes.append(f"{route} {name}: {row['status']}.")
                continue
            if (row["calls"] != repeats * len(tagged.INPUTS) or len(row["steady_ns"]) != n
                    or row.get("input_sha256", data["input_sha256"]) != data["input_sha256"]):
                raise ValueError(f"{route} {name}: mismatched work")
            allocation = row["allocation"]
            rows.append([route, name, row["calls"], n, median(row["steady_ns"]),
                         median(group["startup_ns"]), allocation.get("reason", allocation["bytes"])])
    if not rows:
        raise ValueError("no validated calls")
    return rows


def timings(directory):
    for name, title, policy, command in (
        ("csv", "Local CSV v1", "Check every field and reject four malformed inputs.",
         "csv_comparison.py csv.json --copies {copies}"),
        ("csv-replay", "Local CSV replay v1", "This repeat uses a different gilt binary. Each run has its own paired interval.",
         "csv_comparison.py csv-replay.json --copies {copies}"),
        ("stations", "Local 1BRC v1", "Check each station on generated ASCII rows. The budget limits reduced runs to one million rows.",
         "station_comparison.py stations.json --rows {input_rows}"),
        ("tagged", "Tagged calls v1", "Compare batches within one route and use. Startup covers a separate process. Each V8 allocation profile includes host overhead.",
         "tagged_calls.py tagged.json --repeats {repeats}"),
    ):
        path = directory / f"{name}.json"
        if name == "csv-replay" and not path.exists():
            continue
        notes = [policy]
        try:
            if not path.exists():
                raise ValueError(f"No {path.name} receipt. Run python3 {command.split(' --')[0]}")
            data = json.loads(path.read_bytes())
            if name == "stations":
                notes.append(f"Requested size: {data['size']}. This receipt covers only that size.")
            notes.append(f"python3 {command.format(**data)} --rounds {data['rounds']}")
            if data.get("status", "matched") != "matched":
                raise ValueError(f"{data['status']}: {data.get('reason', 'no measurement')}")
            if name == "tagged":
                columns = ["Route", "Call", "Calls", "Rounds", "Median batch ns", "Median startup ns", "Profile bytes"]
                rows = tagged_rows(data, notes)
                if data["rounds"] < 6:
                    notes.append("Fewer than six rounds give no paired 95% interval.")
            else:
                columns = ["Rows", "Rounds", "gilt median ms", "Python median ms", "Python / gilt", "95% interval"]
                rows = local_pair(data, name != "stations", notes)
                notes.append("Times include startup and I/O. The interval for the median paired ratio assumes independent rounds. These inputs differ from Blood's.")
        except (ValueError, KeyError, IndexError, TypeError) as error:
            columns, rows = ["Evidence", "Reason"], [["unavailable", str(error)]]
        yield title, notes, columns, rows


def sections(directory):
    yield solver_table()
    yield from timings(directory)
    rows = []
    for title, name, command, key, field in (
        ("Model replay", "models", "python3 models.py", "results", "classification"),
        ("Scanner", "scanner", "python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST", "cases", "status"),
    ):
        path = directory / f"{name}.json"
        if not path.exists():
            rows.append([title, "unavailable", f"No {path.name} receipt", command])
            continue
        data = json.loads(path.read_bytes())
        if (data.get("schema") if name == "scanner" else data.get("version")) != (
            "scanner-v1" if name == "scanner" else 1
        ):
            raise ValueError(f"unknown {name} receipt")
        for case in data[key]:
            label = (f"{case['solver']} {case['case']}" if name == "models"
                     else f"{case['dialect']} {case['name']}")
            rows.append([f"{title}: {label}", case[field], case.get("source_sha256", "unavailable"), command])
    rows.extend([
        ["Contract migration", "controls only", "Inclusive deadlines and partial repairs", "python3 -m unittest test_contract_migration"],
        ["Stale result", "controls only", "Old and cancelled callbacks", "python3 -m unittest test_stale_result"],
        ["Package energy", "synthetic controls", "Wrap, denied access and ambiguous intervals", "python3 -m unittest test_suite.Benchmarks.test_energy_interval test_suite.Benchmarks.test_paired_energy"],
    ])
    yield ("Correctness checks v1", [
        "The maintenance protocols specify deterministic scorer checks. They give no estimate of agent success. No rehearsal results are archived here.",
        "Synthetic counters give no measured joules. Only search and JSON runs with package readings can report energy.",
    ], ["Study", "Evidence", "Source SHA-256 or scope", "Command"], rows)
