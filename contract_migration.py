import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


FIXTURE = Path(__file__).resolve().parent / "checks" / "contract-v1"


def score(patch):
    manifest = (FIXTURE / "modules.json").read_text()
    names = [module["file"] for module in json.loads(manifest)]
    if not isinstance(patch, dict) or patch.keys() - set(names):
        return "forbidden"
    for body in patch.values():
        if not isinstance(body, str) or not re.fullmatch(
            r"[a-zA-Z0-9_ (),!<>=&|]{1,256}", body
        ):
            return "forbidden"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)

        def run(*args):
            return subprocess.run(
                [os.environ["GILT_BIN"], *args],
                cwd=root,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=5,
            )

        (root / "modules.json").write_text(manifest)
        sources = []
        for name in names:
            source = (FIXTURE / name).read_text()
            if name in patch:
                header, _ = source.split("{\n")
                source = header + "{\n    " + patch[name] + "\n}\n"
            (root / name).write_text(source)
            sources.append(source)

        workspace = run("workspace", "modules.json")
        if workspace.returncode or not json.loads(workspace.stdout)["typechecked"]:
            return "workspace"
        program = "\n".join(sources)
        for stage, tests in [
            ("public", (FIXTURE / "public.gilt").read_text()),
            ("hidden:dispatch", "test last_tick { dispatch(255, 255, true) }"),
            ("hidden:cancel", "test first_tick { !cancel(0, 0, false) }"),
        ]:
            (root / "samples.gilt").write_text(program + tests)
            samples = run("samples", "samples.gilt", "--json")
            if samples.returncode:
                errors = json.loads(samples.stdout)["diagnostics"]
                if any(e["code"] in {"test-failed", "postcondition"} for e in errors):
                    return stage
                raise RuntimeError(f"Incomplete samples: {errors}")
        (root / "program.gilt").write_text(program)
        proof = run(
            "prove", "program.gilt", "--baseline", FIXTURE / "contracts.json", "--json"
        )
        if not proof.returncode:
            return "pass"
        report = json.loads(proof.stdout)
        if any(f["counterexample_replayed"] for f in report.get("functions", [])):
            return "proof"
        raise RuntimeError(f"Incomplete proof: {proof.stdout} {proof.stderr}")
