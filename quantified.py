import hashlib
import json
import os
import re
import subprocess
import tempfile
from itertools import product
from pathlib import Path

FROZEN = Path(__file__).with_name("checks") / "quantified-v1.json"
EXPECTED = {
    "valid": ("sat", "unsat"),
    "faulty": ("sat", "sat"),
    "inadmissible": ("unsat", "unsat"),
}
SIZES = (4, 64, 1024, 65536)


def source(goal, size, case):
    bound = size - 1 if case == "faulty" else size
    limit = 0 if case == "inadmissible" else size
    start = "    let probe = arg(1);\n" if goal == "array" else ""
    end = ""
    if goal == "array":
        end = f"""    if probe < {limit} {{
        assert(a[probe] == 1);
    }}
"""
    return f"""program {{
{start}    let a[{size}];
    let i = 0;
    while i < {bound if goal == "array" else limit}
        invariant i <= {size};
        invariant forall j < i: a[j] == 1;
        decreases {size} - i;
    {{
        a[i] = {"1" if goal == "array" else f"i < {bound}"};
        i = i + 1;
    }}
{end}}}
"""


def enumerate_small(goal, text):
    def number(prefix):
        return int(re.search(re.escape(prefix) + r"(\d+)", text)[1])

    size = number("let a[")
    if size != 4:
        raise ValueError("the exhaustive control requires four slots")
    stop = number("while i < ")
    if goal == "array":
        cells = [0] * size
        for i in range(stop):
            cells[i] = 1
        probes = range(number("if probe < "))
        return len(probes), [p for p in probes if cells[p] != 1]

    failures = set()
    bound = number("a[i] = i < ")
    for i in range(stop):
        for suffix in product((0, 1), repeat=size - i):
            cells = [1] * i + list(suffix)
            cells[i] = int(i < bound)
            if 0 in cells[: i + 1]:
                failures.add(i)
    return stop, sorted(failures)


def capture(text):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "fill.gilt"
        path.write_text(text)
        proxy = root / "capture"
        proxy.write_text('#!/bin/sh\ncat > "$QUERY"\n')
        proxy.chmod(0o700)
        query = root / "query.smt2"
        result = subprocess.run(
            [os.getenv("GILT", "gilt"), "runtime", path, "--verify"],
            env=dict(os.environ, GILT_Z3=str(proxy), QUERY=str(query)),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15,
        )
        if result.returncode != 1 or "invalid or incomplete solver response" not in result.stdout:
            raise ValueError(result.stdout)
        return query.read_text()


def queries(raw, goal):
    context = []
    checks = []
    lines = iter(raw.splitlines())
    for line in lines:
        if line == "(push)":
            claim = next(lines)
            if (next(lines), next(lines)) != ("(check-sat)", "(pop)"):
                raise ValueError("unexpected runtime proof scope")
            checks.append(("".join(context), claim))
        elif line != "(set-option :timeout 3000)":
            context.append(line + "\n")

    if goal == "loop":
        invariants = [
            pair for pair in checks
            if re.match(r"\(assert \(not \(=> v\d+ \(forall ", pair[1])
        ]
        if len(invariants) != 2:
            raise ValueError("expected quantified invariant on entry and after one step")
        context, claim = invariants[1]
    else:
        context, claim = checks[-1]
    match = re.fullmatch(r"\(assert \(not \(=> (v\d+) (.+)\)\)\)", claim)
    if not match or not re.search(
        r"\(forall \(\(index Int\)\).*?\(< index v\d+\).*?\(select v\d+ index\)", context
    ):
        raise ValueError("missing quantified prefix invariant")
    admission = f"(assert {match[1]})"
    return {
        "admission": context + admission + "\n(check-sat)\n",
        "violation": context + claim + "\n(check-sat)\n",
    }


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def cases():
    solver = os.getenv("GILT_Z3", "z3")
    for goal, size, case in product(("array", "loop"), SIZES, EXPECTED):
        text = source(goal, size, case)
        expression = "forall j < i: a[j] == 1" if goal == "loop" else "a[probe] == 1"
        start = text.index(expression)
        row = dict(
            goal=goal, size=size, case=case, span=[start, start + len(expression)],
            source=text, source_sha256=digest(text),
        )
        if size == 4:
            count, failures = enumerate_small(goal, text)
            row["control"] = dict(admitted_indices=count, failing_indices=failures)
            controls = {"valid": (4, []), "faulty": (4, [3]), "inadmissible": (0, [])}
            if (count, failures) != controls[case]:
                raise ValueError(f"unexpected control for {goal} {case}")
        pair = queries(capture(text), goal)
        for kind, expected in zip(("admission", "violation"), EXPECTED[case]):
            smt = pair[kind]
            if size == 4:
                replay = subprocess.run(
                    [solver, "-in", "-smt2"], input=smt, text=True, capture_output=True,
                    timeout=5, check=True,
                )
                if replay.stdout.strip() != expected:
                    raise ValueError(
                        f"{goal} {size} {case} {kind}: expected {expected}, got {replay.stdout}"
                    )
            row["expected_" + kind] = expected
            row[kind + "_sha256"] = digest(smt)
            row[kind + "_smt"] = smt
        yield row


def metadata(row):
    return {k: v for k, v in row.items() if k != "source" and not k.endswith("_smt")}


def checked_cases():
    frozen = json.loads(FROZEN.read_text())
    for row, expected in zip(cases(), frozen, strict=True):
        if metadata(row) != expected:
            raise ValueError(f"changed quantified fixture: {row['goal']} {row['size']} {row['case']}")
        yield row


if __name__ == "__main__":
    print(json.dumps([metadata(row) for row in checked_cases()], indent=2))
