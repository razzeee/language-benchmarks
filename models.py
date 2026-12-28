import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from workloads import digest

GILT = os.getenv("GILT", "gilt")
SOLVERS = {
    "z3": [os.getenv("GILT_Z3", "z3"), "-in", "-smt2"],
    "cvc5": [os.getenv("GILT_TEST_CVC5", "cvc5"), "--lang=smt2", "--produce-models"],
}
CLAIM = "result == 0"


def source(case):
    body = {"faulty": "x", "weak": "0"}[case]
    return f"""fn leaf(x:u64)->u64 ensures result <= x; {{ {body} }}
fn caller(a:u8,b:u8,item:Option<u64>,state:Result<u8,u16>)->u64
    requires a < b;
    ensures {CLAIM};
{{
    if a == 1 && b == 255 {{
        match item {{
            None => 0,
            Some(n) => match state {{
                Ok(k) => 0,
                Err(e) => if n == 18446744073709551615 && e == 65535 {{ leaf(1) }} else {{ 0 }}
            }}
        }}
    }} else {{ 0 }}
}}
"""


def arguments(response):
    pair = r"\(\s*(p[0-3])\s+([0-9]+)\s*\)"
    if not re.fullmatch(r"sat\s*\(\s*(?:" + pair + r"\s*){4}\)", response.strip()):
        raise ValueError("malformed model")
    values = dict(re.findall(pair, response))
    if len(values) != 4:
        raise ValueError("duplicate argument")
    a, b, item, state = (int(values[f"p{i}"]) for i in range(4))
    if a >= 256 or b >= 256 or item > 2**64 or state >= 256 + 65536:
        raise ValueError("outside declared domain")
    return [
        str(a), str(b),
        "None" if item == 0 else f"Some({item - 1})",
        f"Ok({state})" if state < 256 else f"Err({state - 256})",
    ]


def replay(text, response):
    try:
        args = arguments(response)
    except ValueError as error:
        return dict(classification="unreplayable", reason=str(error))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "probe.gilt"
        path.write_text(text + f"test replay {{ caller({', '.join(args)}) == 0 }}\n")
        run = subprocess.run([GILT, "samples", path, "--json"], capture_output=True,
                             text=True, timeout=5)
        report = json.loads(run.stdout)
    start = text.index(CLAIM)
    if run.returncode == 1 and len(report["diagnostics"]) == 1:
        diagnostic = report["diagnostics"][0]
        if (diagnostic["code"], diagnostic["start"], diagnostic["end"]) == (
            "postcondition", start, start + len(CLAIM)
        ):
            return dict(classification="genuine-failure", arguments=args)
        reason = diagnostic["code"]
    elif run.returncode == 0 and report["tests_passed"] == 1:
        reason = "no violation"
    else:
        return dict(classification="incomplete", reason="sample execution failed")
    return dict(classification="unreplayable", arguments=args, reason=reason)


def queries(text):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "probe.gilt"
        path.write_text(text)
        out = Path(tmp) / "proof"
        run = subprocess.run([GILT, "prove", path, "--modular", "--emit", out],
                             capture_output=True, text=True, timeout=15)
        if run.returncode != 1:
            raise ValueError(run.stderr or run.stdout)
        return {
            stage: (out / f"caller.{name}.smt2").read_text().replace(
                "(set-option :timeout 5000)\n", ""
            )
            for stage, name in [("abstract", "violation"), ("concrete", "concrete-violation")]
        }


def classify(text, ask):
    abstract = ask("abstract")
    if abstract != "sat":
        return dict(classification="incomplete", reason=f"abstract: {abstract}")
    concrete = ask("concrete")
    if concrete == "unsat":
        return dict(classification="insufficient-contract")
    if concrete != "sat":
        return dict(classification="incomplete", reason=f"concrete: {concrete}")
    model = ask("model")
    if model.split()[:1] != ["sat"]:
        return dict(classification="incomplete", reason=f"model: {model}")
    return replay(text, model)


def identity(tool):
    path = shutil.which(tool)
    if not path:
        return dict(reason="missing executable")
    try:
        return dict(sha256=digest(Path(path).read_bytes()))
    except OSError as error:
        return dict(reason=error.strerror)


def compare():
    for case in ("faulty", "weak"):
        text = source(case)
        try:
            inputs = queries(text)
            inputs["model"] = inputs["concrete"] + "(get-value (p0 p1 p2 p3))\n"
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            for solver in SOLVERS:
                yield dict(case=case, solver=solver, source_sha256=digest(text.encode()),
                           classification="incomplete", reason=str(error))
            continue
        for solver, command in SOLVERS.items():
            responses = {}

            def ask(stage):
                run = subprocess.run(command, input=inputs[stage], capture_output=True,
                                     text=True, timeout=5)
                responses[stage] = run.stdout.strip()
                if run.returncode or run.stderr:
                    raise ValueError(run.stderr or f"solver exited {run.returncode}")
                return responses[stage]

            try:
                result = classify(text, ask)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                result = dict(classification="incomplete", reason=str(error))
            yield dict(case=case, solver=solver, source_sha256=digest(text.encode()),
                       query_sha256={k: digest(inputs[k].encode()) for k in responses},
                       responses=responses, **result)


if __name__ == "__main__":
    tools = {name: identity(command[0]) for name, command in SOLVERS.items()}
    tools["gilt"] = identity(GILT)
    rows = list(compare())
    print(json.dumps(dict(version=1, tools=tools, results=rows), indent=2))
    expected = {"faulty": "genuine-failure", "weak": "insufficient-contract"}
    raise SystemExit(any(row["classification"] != expected[row["case"]] for row in rows))
