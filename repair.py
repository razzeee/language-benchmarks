import json
import os
import re

STUDY = "clearing-compact"


def encode(value):
    return json.dumps(value, separators=(",", ":"))


def feedback(grade):
    stage = grade["stage"]
    if stage not in ("format", "compile", "reject"):
        raise ValueError("only public rejections allow a repair")
    log = grade.get("log", "")
    result = {"stage": stage}
    error = re.search(r"^error(?:\[([^]]+)\])?: (.+)", log, re.MULTILINE)
    if error:
        result.update(code=error[1], message=error[2][:200])
    else:
        result["message"] = log.strip()[:240]
    witness = re.search(r"^  counterexample: (.+)", log, re.MULTILINE)
    if witness:
        try:
            result["counterexample"] = json.loads(witness[1])
        except ValueError:
            pass
    return result


def repair_prompt(prompt, previous, grade):
    failure = encode(feedback(grade))
    if grade["stage"] == "format":
        return f"{prompt}\nPublic error: {failure}\nReturn a complete corrected JSON object."
    rules = re.sub(
        r"Old body: .*?Old checks only protected recorded\.",
        "",
        prompt,
        flags=re.DOTALL,
    )
    return (
        f"{rules}\nPublic error: {failure}\nCurrent: {encode(previous)}\n"
        'Return only changed entries as JSON, e.g. {"body":{"0":"expression"}}. '
        "Use zero-based indices or replace a whole array. Preserve all requirements."
    )


def apply_patch(previous, changes):
    if not isinstance(changes, dict) or not changes:
        raise ValueError("expected changed fields")
    updated = previous.copy()
    for key, edits in changes.items():
        if key not in ("body", "checks", "cases") or key not in previous:
            raise ValueError("unknown field")
        if isinstance(edits, list):
            updated[key] = edits
            continue
        if not isinstance(edits, dict) or not edits:
            raise ValueError("expected indexed edits")
        values = previous[key].copy()
        for index, value in edits.items():
            if not re.fullmatch(r"0|[1-9][0-9]*", index) or int(index) >= len(values):
                raise ValueError("invalid index")
            values[int(index)] = value
        updated[key] = values
    return updated


def trial(study, row):
    model, lang, repeat = row
    arm = study.adapter(lang)
    folder = study.OUT / f"{model}-{lang}-{repeat}"
    folder.mkdir(exist_ok=True)
    spec = {"providerID": "openai", "id": model, "variant": study.config["variant"]}
    original = study.config["prompts"][lang]
    prompt = original
    previous = None
    for n in (1, 2):
        request, response, grade = [
            folder / f"{key}-{n}.json" for key in ("prompt", "response", "grade")
        ]
        if request.exists():
            if study.load(request) != prompt:
                raise ValueError("changed request")
        else:
            study.f.save(request, prompt)
            try:
                answer = study.f.generate(
                    "opencode",
                    spec,
                    prompt,
                    study.config["timeout"],
                    folder / f"usage-{n}.json",
                    session_root=os.environ["TMPDIR"],
                )
            except study.f.TransportFailure as error:
                timeout = error.evidence["error_type"] in (
                    "TimeoutError",
                    "TimeoutExpired",
                )
                study.f.save(grade, {"stage": "timeout" if timeout else "transport"})
                return
            study.f.save(response, answer)
        if not response.exists():
            return
        answer = study.load(response)
        if answer["model"] != spec:
            raise ValueError("unexpected model")
        try:
            solution = json.loads(answer["text"])
            if previous is not None:
                solution = apply_patch(previous, solution)
            study.f.validate(study.TASK, arm, solution)
        except (ValueError, KeyError, TypeError) as error:
            result = {"stage": "format", "log": str(error)}
        else:
            result = (
                study.load(grade)
                if grade.exists()
                else study.f.assess(study.TASK, arm, solution)
            )
        if not grade.exists():
            study.f.save(grade, result)
        elif study.load(grade) != result:
            raise ValueError("inconsistent grade")
        if result["stage"] == "pass":
            audit = folder / "audit.json"
            if not audit.exists():
                study.f.save(audit, study.audit(arm, solution))
            return
        if n == 2 or result["stage"] == "timeout":
            return
        previous = None if result["stage"] == "format" else solution
        prompt = repair_prompt(original, previous, result)
