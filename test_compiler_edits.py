from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import compiler_edits as edits


class CompilerEdits(unittest.TestCase):
    def test_partial_workspace_reply_expires(self):
        code = "import time; print('{', end='', flush=True); time.sleep(1)"
        with subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE) as proc:
            try:
                with self.assertRaises(TimeoutError):
                    edits.reply(proc, 0.2)
            finally:
                proc.kill()

    def test_edit_order_and_affected_functions(self):
        steps = list(edits.sequence("fan-out", 10, 7))
        self.assertEqual([s.phase for s in steps], [
            "clean", "unchanged", "leaf", "fan-out", "contract", "unsafe", "signature", "restore"])
        self.assertEqual([s.changed for s in steps], [
            list(range(10)), [], [9], [0], [0], [0, 9], [0, 9], [0]])
        self.assertEqual(steps[2].affected, [9])
        self.assertEqual(steps[3].affected, list(range(10)))
        self.assertEqual(steps[0].source, steps[-1].source)
        self.assertEqual(steps[2].expected.splitlines()[-3:], [b"17", b"18", b"272"])
        self.assertEqual(steps[3].expected.splitlines()[-3:], [b"18", b"19", b"273"])
        self.assertEqual(steps[3].expected.splitlines()[:3], [b"8", b"9", b"263"])
        self.assertEqual(steps[-1].expected, steps[0].expected)


@unittest.skipUnless(all(shutil.which(x) for x in ("gilt", "z3", "gcc")), "needs gilt, Z3 and GCC")
class EditParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fan_out = edits.check("fan-out", 10, 7)

    def test_shared_stale_output_and_corrupted_expectation(self):
        for routes in (["warm"], ["clean", "warm"], ["expected"]):
            with self.subTest(routes=routes):
                result = deepcopy(self.fan_out)
                builds = {r["phase"]: r for r in result["rows"] if r["scope"] == "build"}
                stale = builds["clean"]["warm"]["output_sha256"]
                for route in routes:
                    if route == "expected":
                        builds["leaf"]["expected_sha256"] = stale
                    else:
                        builds["leaf"][route]["output_sha256"] = stale
                self.assertIn("leaf: build mismatch", edits.failures(result))

    def test_same_stale_executable_and_failed_build_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp) / "gilt"
            wrapper.write_text(f"""#!/usr/bin/env python3
import hashlib, json, shutil, subprocess, sys
from pathlib import Path

compiler = {shutil.which("gilt")!r}
if sys.argv[1] != "build":
    import os
    os.execv(compiler, [compiler, *sys.argv[1:]])
run = subprocess.run([compiler, *sys.argv[1:]], stdout=subprocess.PIPE)
out = Path(sys.argv[-1])
saved = Path(__file__).with_name("stale")
if out.name == "clean":
    shutil.copy(out / "program", saved)
if out.name == "unsafe":
    out.mkdir()
report = json.loads(run.stdout)
if out.name == "leaf":
    shutil.copy(saved, out / "program")
    report["artifacts"][0]["sha256"] = hashlib.sha256(saved.read_bytes()).hexdigest()
    (out / "build.json").write_text(json.dumps(report))
print(json.dumps(report))
sys.exit(run.returncode)
""")
            wrapper.chmod(0o700)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                result = edits.check("fan-out", 10, 7)
        self.assertFalse(result["eligible"])
        self.assertEqual(result["failures"], ["leaf: build mismatch", "unsafe: build mismatch"])
        builds = {r["phase"]: r for r in result["rows"] if r["scope"] == "build"}
        for route in ("clean", "warm"):
            self.assertTrue(builds["leaf"][route]["publication_valid"])
            self.assertEqual(builds["leaf"][route]["output_sha256"], builds["clean"][route]["output_sha256"])
            self.assertTrue(builds["unsafe"][route]["published"])
            self.assertEqual(builds["restore"][route]["exit"], 0)

    def test_reject_stale_diagnostics_incomplete_proof_and_bad_publication(self):
        for phase, scope, key, value in [
            ("restore", "workspace", "errors", {"1": "dependency failed"}),
            ("restore", "build", "functions", []),
            ("unsafe", "build", "published", True),
            ("unsafe", "build", "exit", 0),
            ("unsafe", "build", "diagnostics", []),
            ("restore", "build", "publication_valid", False),
        ]:
            with self.subTest(phase=phase, key=key):
                result = deepcopy(self.fan_out)
                row = next(r for r in result["rows"] if r["phase"] == phase and r["scope"] == scope)
                for route in ("clean", "warm"):
                    row[route][key] = value
                self.assertIn(f"{phase}: {scope} mismatch", edits.failures(result))

    def test_project_must_check_the_whole_project(self):
        result = deepcopy(self.fan_out)
        row = next(r for r in result["rows"] if r["phase"] == "restore" and r["scope"] == "verify")
        for route in ("clean", "warm"):
            row[route]["report"]["results"][0]["id"] = "src/main.gilt"
        self.assertIn("restore: verify mismatch", edits.failures(result))

    def test_real_edit_replay(self):
        for shape in ("fan-out", "independent", "chain"):
            with self.subTest(shape=shape):
                result = self.fan_out if shape == "fan-out" else edits.check(shape, 10, 7)
                self.assertTrue(result["eligible"], result["failures"])
                self.assertEqual(len(result["rows"]), 24)
                rows = {(r["phase"], r["scope"]): r["warm"] for r in result["rows"]}
                self.assertEqual(rows["unsafe", "build"]["diagnostics"][0]["counterexample"], {"x": 255})
                self.assertTrue(rows["unsafe", "workspace"]["typechecked"])
                self.assertFalse(rows["unsafe", "workspace"]["proved"])
                for phase in ("contract", "unsafe", "signature"):
                    self.assertFalse(rows[phase, "build"]["published"])
                    self.assertEqual(rows[phase, "verify"]["exit"], 1)
                self.assertTrue(rows["signature", "workspace"]["errors"])
                self.assertFalse(rows["restore", "workspace"]["errors"])
                self.assertEqual(rows["restore", "build"]["output_sha256"],
                                 rows["clean", "build"]["output_sha256"])
