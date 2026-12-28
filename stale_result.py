import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


FIXTURE = Path(__file__).resolve().parent / "checks" / "stale-v1"


def score(patch):
    if not isinstance(patch, dict) or patch.keys() - {"success", "failure"}:
        return "forbidden"
    choices = ("always", "never", "active", "current", "accepted")
    if any(value not in choices for value in patch.values()):
        return "forbidden"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        subprocess.run(
            [
                os.environ["GILT_WEB"], "build", FIXTURE / "policy.vts",
                FIXTURE / "contracts.json", root / "policy.mjs",
            ],
            check=True, timeout=5, stdout=subprocess.PIPE,
        )
        for name in ("controller.mjs", "replay.mjs"):
            shutil.copyfile(FIXTURE / name, root / name)
        stages = {"public": json.loads((FIXTURE / "public.json").read_text())}
        stages.update(json.loads((FIXTURE / "hidden.json").read_text()))
        for stage, traces in stages.items():
            result = subprocess.run(
                ["node", root / "replay.mjs", json.dumps(patch), json.dumps(traces)],
                text=True, check=True, timeout=5, stdout=subprocess.PIPE,
            )
            if result.stdout.strip() == "mismatch":
                return stage
            if result.stdout.strip() != "pass":
                raise RuntimeError(result.stdout)
        return "pass"
