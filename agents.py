import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

import repair
from calibrate import STUDY, protocol, select_model
from workloads import digest

MATCHED = {
    repair.STUDY: "clearing",
    STUDY: "clearing",
    "clearing-default": "clearing",
    "clearing-author": "clearing",
    "escrow-author": "escrow",
    "ledger-author": "batch",
}


def load(path):
    return json.loads(path.read_text())


def schedule(root, selected_study=None):
    for study, task in MATCHED.items():
        if selected_study and study != selected_study:
            continue
        folder = root / study
        if not folder.exists():
            continue
        meta = load(folder / "freeze.json")
        if study in (STUDY, "clearing-default", repair.STUDY) and meta != protocol(
            study == STUDY, study == repair.STUDY
        ):
            raise ValueError("unexpected clearing protocol")
        for model, lang, repeat in meta["schedule"]:
            spec = {"providerID": "openai", "id": model, "variant": meta["variant"]}
            yield (
                folder / f"{model}-{lang}-{repeat}",
                study,
                task,
                lang,
                spec,
                meta["faults"],
            )
    if selected_study:
        return
    for study in (
        "frontend-search-matrix",
        "blood-maintenance",
        "native-transfer-maintenance",
        "search-author",
        "finance-author",
        "bend-author",
    ):
        folder = root / study
        meta = load(folder / "freeze.json")
        for row in meta.get("schedule", []):
            name = "-".join(map(str, row))
            lang = row[0] if study == "native-transfer-maintenance" else row[2]
            if study == "blood-maintenance":
                lang = "blood-" + lang
            yield folder / name, study, row[1], lang, meta["model"], []
        if study == "search-author":
            for lang in meta["arms"]:
                for i in range(2):
                    yield (
                        folder / f"{lang}-{i}",
                        study,
                        "search",
                        lang,
                        meta["model"],
                        meta["faults"],
                    )
        if study == "finance-author":
            for task in ("ledger", "transfer"):
                faults = meta["faults"] + (
                    meta["additional_ledger"] if task == "ledger" else []
                )
                for lang in ["blood", "rust", "verus"] + (
                    ["proof-lang"] if task == "transfer" else []
                ):
                    for i in range(2):
                        yield (
                            folder / f"{task}-{lang}-{i}",
                            study,
                            task,
                            lang,
                            meta["model"],
                            faults,
                        )
        if study == "bend-author":
            for i in range(2):
                yield (
                    folder / str(i),
                    study,
                    "search",
                    "bend+lean",
                    meta["model"],
                    meta["faults"],
                )


def outcome(grade):
    stage = grade["stage"]
    if stage == "executed":
        if grade["public"] is False:
            return "public-fail"
        if grade["public"] is True and grade["hidden"] is False:
            return "hidden-fail"
        if grade["public"] is True and grade["hidden"] is True:
            return "pass"
        raise ValueError(grade)
    if stage in ("pass", "passed", "verified"):
        return "pass"
    if stage in ("timeout", "transport"):
        return stage
    if stage in (
        "compile",
        "proof",
        "scope",
        "runtime",
        "rejected",
        "reject",
        "format",
        "invalid JSON",
    ):
        return "public-fail"
    raise ValueError(grade)


def historical(root, selected_study=None):
    for d, study, task, lang, model, faults in schedule(root, selected_study):
        trial = {
            "study": study,
            "task": task,
            "language": {"proof-lang": "gilt", "proof-web": "gilt-web"}.get(lang, lang),
            "model": model,
            "id": d.name,
            "turns": [],
            "faults": {},
        }
        if (d / "timing.json").is_file():
            trial["timing"] = load(d / "timing.json")
        if (d / "environment.json").is_file():
            trial["environment"] = load(d / "environment.json")
        usage = "transport" if study == "frontend-search-matrix" else "usage"
        for n in (1, 2):
            grade = d / f"grade-{n}.json"
            if (
                n == 2
                and not grade.exists()
                and not (d / f"prompt-{n}.json").exists()
                and not (d / f"prompt-{n}.txt").exists()
            ):
                break
            state = outcome(load(grade)) if grade.exists() else "missing"
            receipt = d / f"{usage}-{n}.json"
            record = load(receipt) if receipt.exists() else {}
            tokens = record.get("known_usage") if record.get("usage_complete") else None
            if state == "pass" and not (d / f"response-{n}.json").is_file():
                raise ValueError(f"{d}: pass without response")
            if study in MATCHED and (d / f"response-{n}.json").exists():
                response = load(d / f"response-{n}.json")
                if response["model"] != model or response["usage"] != tokens:
                    raise ValueError(f"{d}: mismatched model or token receipt")
            trial["turns"].append(
                {
                    "outcome": state,
                    "tokens": tokens,
                    "grade_sha256": digest(grade.read_bytes())
                    if grade.exists()
                    else None,
                }
            )
        if faults and trial["turns"][-1]["outcome"] == "pass":
            audit = load(d / "audit.json")
            if study in MATCHED:
                trial["audit_sha256"] = digest((d / "audit.json").read_bytes())
                stages = [audit[k]["stage"] for k in ("independent", "reference")]
                if task == "clearing":
                    trial["independent"], trial["reference"] = stages
                    if any(
                        stage not in ("pass", "reject", "timeout") for stage in stages
                    ):
                        raise ValueError(f"inconclusive audit: {d}")
                if "timeout" in stages:
                    trial["turns"][-1]["outcome"] = "timeout"
                    yield trial
                    continue
                if "reject" in stages:
                    trial["turns"][-1]["outcome"] = "hidden-fail"
                    yield trial
                    continue
            controls = {
                "search-author": ["correct", "execution"],
                "finance-author": ["reference", "independent"],
                **dict.fromkeys(MATCHED, ("reference", "independent")),
                "bend-author": ["original"],
            }[study]
            if any(audit[k]["stage"] != "pass" for k in controls):
                raise ValueError(f"failed reference: {d}")
            if study == "bend-author" and not (
                audit["execution"]["js"] and audit["execution"]["native"]
            ):
                raise ValueError(f"failed execution: {d}")
            for fault in faults:
                status = audit[fault]["stage"]
                if status not in ("pass", "reject"):
                    raise ValueError(f"inconclusive fault: {d} {fault}")
                trial["faults"][fault] = "caught" if status == "reject" else "missed"
        yield trial


def timing_summary(rows):
    requests, checks, passes = [], [], []
    for trial in rows:
        if "timing" not in trial:
            continue
        timing = trial["timing"]
        turns = trial["turns"]
        passed = turns[-1]["outcome"] == "pass"
        if not isinstance(timing, dict) or not all(
            isinstance(timing.get(key), list) for key in ("requests", "checks")
        ):
            raise ValueError("invalid trial timing")
        calls, grades = timing["requests"], timing["checks"]
        if len(calls) != len(turns) or len(grades) > len(turns) + 2:
            raise ValueError("inconsistent timing counts")
        samples = calls + grades
        if "elapsed" in timing:
            samples.append(timing["elapsed"])
        if any(type(s) not in (int, float) or not math.isfinite(s) or s < 0 for s in samples):
            raise ValueError("invalid trial duration")
        if passed and "elapsed" not in timing:
            raise ValueError("missing time to pass")
        if "elapsed" in timing and (
            len(grades) < 3 or timing["elapsed"] + 1e-9 < sum(calls) + sum(grades)
        ):
            raise ValueError("inconsistent elapsed time")
        requests.extend(calls)
        if grades:
            checks.append(sum(grades))
        if passed:
            passes.append(timing["elapsed"])
    return {
        key: {"median": median(values), "samples": len(values)}
        for key, values in (
            ("request_seconds", requests),
            ("grading_seconds", checks),
            ("pass_seconds", passes),
        )
        if values
    }


def aggregate(trials):
    groups = defaultdict(list)
    seen = set()
    for t in trials:
        key = (
            t["study"],
            t["task"],
            json.dumps(t["model"], sort_keys=True),
            t["language"],
        )
        if (key, t["id"]) in seen or not t["turns"]:
            raise ValueError("duplicate or empty trial")
        seen.add((key, t["id"]))
        groups[key].append(t)
    results = []
    for (study, task, model, lang), rows in sorted(groups.items()):
        turns = [a for t in rows for a in t["turns"]]
        faults = [v for t in rows for v in t["faults"].values()]
        states = [a["outcome"] for a in turns]
        if set(states) - {
            "pass",
            "public-fail",
            "hidden-fail",
            "missing",
            "timeout",
            "transport",
        } or set(faults) - {"caught", "missed"}:
            raise ValueError("unknown outcome")
        counts = defaultdict(int)
        for a in turns:
            if a["tokens"] is None:
                continue
            receipt = a["tokens"]
            for name in ("input", "output", "reasoning"):
                value = receipt[name]
                if type(value) is not int or value < 0:
                    raise ValueError("invalid token count")
                counts[name] += value
            for name in ("read", "write"):
                value = receipt.get("cache", {}).get(name, 0)
                if type(value) is not int or value < 0:
                    raise ValueError("invalid cache token count")
                counts["cache_" + name] += value
        initial = [t["turns"][0]["tokens"] for t in rows]
        repairs = [a["tokens"] for t in rows for a in t["turns"][1:]]
        passed = sum(t["turns"][-1]["outcome"] == "pass" for t in rows)
        unknown = sum(a["tokens"] is None for a in turns)
        total = None if unknown else sum(counts.values())
        timing = timing_summary(rows)
        results.append(
            {
                **({"timing": timing} if timing else {}),
                "study": study,
                "task": task,
                "language": lang,
                "model": json.loads(model),
                "scheduled": len(rows),
                "first_pass": sum(t["turns"][0]["outcome"] == "pass" for t in rows),
                "final_pass": passed,
                "turns": len(turns),
                "repair_requests": len(turns) - len(rows),
                "rejected": states.count("public-fail"),
                "hidden_fail": states.count("hidden-fail"),
                "no_response": states.count("transport") + states.count("missing"),
                "timeouts": states.count("timeout"),
                "unknown_usage": unknown,
                "initial_input": None
                if None in initial
                else sum(t["input"] for t in initial),
                "repair_input": None
                if None in repairs
                else sum(t["input"] for t in repairs),
                "total_tokens": total,
                "tokens_per_pass": total / passed
                if passed and total is not None
                else None,
                "known_tokens": dict(counts),
                "defects": len(faults),
                "missed_defects": faults.count("missed"),
            }
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--evidence", type=Path)
    source.add_argument("--trials", type=Path)
    source.add_argument("--calibration", type=Path)
    source.add_argument("--default-run", type=Path)
    source.add_argument("--compact", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.calibration or args.default_run or args.compact:
        study = (
            repair.STUDY
            if args.compact
            else STUDY
            if args.calibration
            else "clearing-default"
        )
        prior = load(Path(__file__).parent / "results/agents.json")["trials"]
        trials = [t for t in prior if t["study"] != study]
        new = list(
            historical(args.calibration or args.default_run or args.compact, study)
        )
        if not new:
            raise ValueError(f"missing evidence for {study}")
        trials.extend(new)
    else:
        trials = (
            list(historical(args.evidence))
            if args.evidence
            else load(args.trials)["trials"]
        )
    report = {
        "schema": 1,
        "source": "import" if args.trials else "recorded trials",
        "summary": aggregate(trials),
        "trials": trials,
    }
    if choice := select_model(trials):
        report["calibration"] = choice
    with args.output.open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
