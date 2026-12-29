from itertools import permutations
import json
import os
from pathlib import Path
import subprocess
import tempfile


PROTOCOL = "integer-spelling-v1"
REVIEW = Path(__file__).with_name("checks") / f"{PROTOCOL}.gilt"
TYPES = {
    "short": ("u8", "u64"),
    "descriptive": ("uint8", "uint64"),
    "byte": ("byte", "uint64"),
}
PATCHES = {
    "correct": "if (enabled && (n <= 127)) { 10 } else { 0 }",
    "exclusive": "if (enabled && (n < 127)) { 10 } else { 0 }",
}


def plan():
    review = REVIEW.read_text()
    return {
        "protocol": PROTOCOL,
        "task": "Change only the body. Charge 10 when enabled and n is at most 127, otherwise 0.",
        "orders": list(permutations(TYPES)),
        "starters": {
            name: review.replace(": u8,", f": {small},").replace("-> u64", f"-> {large}")
            for name, (small, large) in TYPES.items()
        },
    }


def score(starter, patch):
    source = starter.replace("\n    0\n", f"\n    {PATCHES[patch]}\n")
    compiler = os.environ["GILT_BIN"]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "fee.gilt"
        path.write_text(source)
        check = subprocess.run(
            [compiler, "check", path, "--json"], capture_output=True, text=True, timeout=5
        )
        report = json.loads(check.stdout)
        [function] = report["functions"]
        if (
            report["evidence_kind"] != "exhaustive-verification"
            or function["name"] != "fee"
            or function["total_inputs"] != 512
        ):
            raise RuntimeError(report)
        feedback = None
        if (
            check.returncode == 0
            and report["status"] == "passed"
            and function["status"] == "verified"
            and function["admitted_inputs"] == 512
            and not report["diagnostics"]
        ):
            correctness = "pass"
        elif (
            check.returncode == 1
            and report["status"] == function["status"] == "failed"
            and len(report["diagnostics"]) == 1
            and report["diagnostics"][0]["code"] == "postcondition"
        ):
            correctness = "fail"
            feedback = report["diagnostics"][0]["counterexample"]
        else:
            raise RuntimeError(report)
        subprocess.run([compiler, "fmt", path], check=True, timeout=5)
        return {
            "correctness": correctness,
            "feedback": feedback,
            "format_changed": path.read_text() != source,
            "repairs": None,
            "tokens": None,
        }


if __name__ == "__main__":
    study = plan()
    study["variants"] = {
        name: {patch: score(starter, patch) for patch in PATCHES}
        for name, starter in study["starters"].items()
    }
    print(json.dumps(study, indent=2))
