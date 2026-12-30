import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import repair

ROOT = Path(__file__).resolve().parent
STUDY = "clearing-calibration"
MODELS = ("gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.3-astra")
LANGUAGES = ("gilt", "blood", "rust", "verus")
RULE = (
    "Require at least six public passes out of eight, at least one per language, "
    "and no missing responses, transport failures or timeouts. Prefer more languages "
    "with hidden failures, then more hidden failures, then more distinct missed "
    "mutations across successful audits, then fewer repairs, then fewer output tokens. "
    "Break exact ties in schedule order for the first language."
)


def schedule():
    rows = []
    for repeat in range(2):
        for i, lang in enumerate(LANGUAGES):
            order = MODELS[i:] + MODELS[:i]
            for model in order if repeat == 0 else reversed(order):
                rows.append([model, lang, repeat])
    return rows


def select_model(trials):
    rows = [t for t in trials if t["study"] == STUDY]
    if not rows:
        return None
    expected = {f"{m}-{lang}-{i}": (m, lang) for m, lang, i in schedule()}
    if len(rows) != len(expected) or {t["id"] for t in rows} != set(expected):
        raise ValueError("incomplete calibration schedule")
    faults = set(
        json.loads((ROOT / "results/clearing-protocol.json").read_text())["faults"]
    )
    for t in rows:
        model, lang = expected[t["id"]]
        if t["model"] != {"providerID": "openai", "id": model, "variant": "medium"} or (
            t["language"] != lang or t["task"] != "clearing"
        ):
            raise ValueError("calibration arm mismatch")
        if len(t["turns"]) not in (1, 2) or any(
            turn["outcome"] != "public-fail" for turn in t["turns"][:-1]
        ):
            raise ValueError("invalid calibration repair")
        outcome = t["turns"][-1]["outcome"]
        if outcome in ("pass", "hidden-fail"):
            stages = [t["independent"], t["reference"]]
            if not set(stages) <= {"pass", "reject"} or ("reject" in stages) != (
                outcome == "hidden-fail"
            ):
                raise ValueError("inconsistent independent result")
        if set(t["faults"]) != (faults if outcome == "pass" else set()):
            raise ValueError("inconsistent calibration audit")
    scores = {}
    ranking = {}
    for model in MODELS:
        arm = [t for t in rows if t["model"]["id"] == model]
        turns = [a for t in arm for a in t["turns"]]
        public = [
            t for t in arm if t["turns"][-1]["outcome"] in ("pass", "hidden-fail")
        ]
        hidden = [t for t in public if t["turns"][-1]["outcome"] == "hidden-fail"]
        languages = len({t["language"] for t in hidden})
        missed = [k for t in arm for k, v in t["faults"].items() if v == "missed"]
        repairs = len(turns) - len(arm)
        output = sum(a["tokens"]["output"] for a in turns if a["tokens"] is not None)
        eligible = (
            len(public) >= 6
            and {t["language"] for t in public} == set(LANGUAGES)
            and all(
                a["outcome"] in ("pass", "public-fail", "hidden-fail")
                and a["tokens"] is not None
                for a in turns
            )
        )
        scores[model] = {
            "public": len(public),
            "hidden": len(hidden),
            "languages": languages,
            "missed": len(missed),
            "distinct": len(set(missed)),
            "audited": sum(len(t["faults"]) for t in arm),
            "repairs": repairs,
            "output": output,
            "eligible": eligible,
        }
        if eligible:
            ranking[model] = (
                languages,
                len(hidden),
                len(set(missed)),
                -repairs,
                -output,
            )
    return {"selected": max(ranking, key=ranking.get, default=None), "scores": scores}


def protocol(compare, compact=False):
    parent = json.loads((ROOT / "results/clearing-protocol.json").read_text())
    if compare:
        if compact:
            raise ValueError("calibration uses the original repair protocol")
        return dict(parent, schedule=schedule(), selection=RULE)
    if compact:
        parent["repair_sha256"] = hashlib.sha256(
            Path(repair.__file__).read_bytes()
        ).hexdigest()
    archive = json.loads((ROOT / "results/agents.json").read_text())
    choice = select_model(archive["trials"])
    if not choice or not choice["selected"]:
        raise ValueError("no eligible model")
    return dict(
        parent, schedule=[row for row in schedule() if row[0] == choice["selected"]]
    )


@contextmanager
def trial_timer(study):
    worker = threading.local()
    generate, assess = study.f.generate, study.f.assess

    def request(*args, **kwargs):
        start = time.perf_counter_ns()
        if not worker.requests:
            worker.start = start
        try:
            return generate(*args, **kwargs)
        finally:
            worker.requests.append((time.perf_counter_ns() - start) / 1e9)

    def check(task, arm, solution, hidden=0, **kwargs):
        if worker.finished is not None:
            return assess(task, arm, solution, hidden, **kwargs)
        start = time.perf_counter_ns()
        result = assess(task, arm, solution, hidden, **kwargs)
        end = time.perf_counter_ns()
        worker.checks.append((end - start) / 1e9)
        if worker.independent:
            worker.finished = end
        worker.independent = bool(hidden)
        return result

    def timed(row, trial):
        folder = study.OUT / "-".join(map(str, row))
        resumed = (folder / "prompt-1.json").exists()
        worker.requests = []
        worker.checks = []
        worker.independent = False
        worker.finished = None
        trial(row)
        if resumed or not worker.requests:
            return
        timing = {"requests": worker.requests, "checks": worker.checks}
        if worker.finished is not None:
            timing["elapsed"] = (worker.finished - worker.start) / 1e9
        study.f.save(folder / "timing.json", timing)

    study.f.generate, study.f.assess = request, check
    try:
        yield timed
    finally:
        study.f.generate, study.f.assess = generate, assess


def compiler_identity(path):
    if not path.is_file():
        return {}
    identity = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    try:
        version = subprocess.run(
            [str(path.resolve()), "--version"], capture_output=True, text=True, timeout=10
        )
        if version.returncode == 0 and version.stdout.strip():
            identity["version"] = version.stdout.strip().splitlines()[0]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return identity


def run(compiler, evidence, compare, compact=False):
    if not os.getenv("AUTHOR_WORK") or not os.getenv("AUTHOR_GILT"):
        raise ValueError("set AUTHOR_WORK and AUTHOR_GILT")
    sys.path.insert(0, str(compiler.resolve() / "scripts"))
    import clearing_author as study

    study.config = protocol(compare, compact)
    paths = [
        Path(study.__file__),
        Path(study.f.__file__),
        study.f.TEMPLATE,
        Path(study.__file__).with_name("model_transport.py"),
    ]
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    if hashes != study.config["hashes"] or list(study.FAULTS) != study.config["faults"]:
        raise ValueError("clearing evaluator changed")
    study.OUT = evidence.resolve() / (
        repair.STUDY if compact else STUDY if compare else "clearing-default"
    )
    study.OUT.mkdir(parents=True, exist_ok=True)
    freeze = study.OUT / "freeze.json"
    if freeze.exists():
        if study.load(freeze) != study.config:
            raise ValueError("changed calibration protocol")
    else:
        study.f.save(freeze, study.config)

    revision = subprocess.run(
        ["git", "-C", str(compiler), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    tools = {
        "gilt": compiler_identity(Path(os.environ["AUTHOR_GILT"])),
        "rust": compiler_identity(study.f.RUST / "bin/rustc"),
        "verus": compiler_identity(study.f.VERUS / "rust_verify"),
    }

    def trial(row):
        folder = study.OUT / "-".join(map(str, row))
        fresh = not folder.exists()
        started = datetime.now(timezone.utc).isoformat()
        if compact:
            repair.trial(study, row)
        else:
            study.trial(row)
        if fresh and folder.is_dir():
            study.f.save(folder / "environment.json", {
                "started_utc": started,
                "evaluator": revision.stdout.strip() if revision.returncode == 0 else None,
                **tools.get(row[1], {}),
            })

    def trials(language):
        for row in study.config["schedule"]:
            if row[1] == language:
                timed(row, trial)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(study.run, LANGUAGES))
        with trial_timer(study) as timed:
            list(pool.map(trials, LANGUAGES))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("compiler", type=Path)
    parser.add_argument("evidence", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare-models", action="store_true")
    mode.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    run(args.compiler, args.evidence, args.compare_models, args.compact)
