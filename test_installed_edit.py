import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import installed_edit


def fake_compiler(root, fault):
    compiler = root / "gilt"
    compiler.write_text(f"#!{sys.executable}\nfault = {fault!r}\n" + r'''
import hashlib, json, os, sys
from pathlib import Path
compiler = Path(__file__)
out = Path(sys.argv[sys.argv.index("--out") + 1])
out.mkdir()
program = out / "program"
value = 7 if "{ 7 }" in Path(sys.argv[2]).read_text() else 1
if fault == "stale" and value == 7:
    if compiler.with_suffix(".warm").exists():
        value = 1
    compiler.with_suffix(".warm").touch()
program.write_text(f"#!/bin/sh\ntouch '{compiler}.ran'\nwhile read line; do echo {value}; done\n")
program.chmod(0o700)
artifact = {"backend": "direct", "target": "native", "path": "program",
            "sha256": hashlib.sha256(program.read_bytes()).hexdigest()}
report = {"compiler": "gilt standalone", "compiler_sha256": hashlib.sha256(compiler.read_bytes()).hexdigest(),
          "artifacts": [artifact], "source_proof": {"status": "passed"}}
if fault in artifact:
    artifact[fault] = "wrong"
if fault in report:
    del report[fault]
if fault == "changed" and "GILT_PROFILE" in os.environ:
    report["compiler_sha256"] = "0" * 64
(out / "build.json").write_text(json.dumps(report))
''')
    compiler.chmod(0o700)
    return compiler


class InstalledEdit(unittest.TestCase):
    def test_only_known_direct_signature_is_unsupported(self):
        workload = replace(installed_edit.graph(), name="transfer")
        with tempfile.TemporaryDirectory() as tmp:
            compiler = Path(tmp) / "gilt"
            for error in ["expression", "requires clause", "signature", "signature in other"]:
                compiler.write_text("#!/bin/sh\necho 'targets: native' >&2\n"
                                    f"echo 'gilt: direct: unsupported {error} in can_transfer' >&2\nexit 2\n")
                compiler.chmod(0o700)
                result = installed_edit.compare({"production": compiler}, [workload], 1, ["direct"])
                failure, = result["failures"]
                self.assertEqual(failure["status"], "unsupported" if error == "signature" else "failed")

    def test_invalid_evidence_blocks_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            for field in ["path", "sha256", "compiler_sha256", "compiler"]:
                compiler = fake_compiler(Path(tmp), field)
                result = installed_edit.compare({"standalone": compiler}, [installed_edit.graph()], 1, ["direct"])
                self.assertFalse(compiler.with_suffix(".ran").exists(), field)
                self.assertEqual(result["failures"][0]["status"], "failed")

    def test_profile_requires_same_compiler(self):
        with tempfile.TemporaryDirectory() as tmp:
            compiler = fake_compiler(Path(tmp), "changed")
            result = installed_edit.compare({"standalone": compiler}, [installed_edit.graph()], 1, ["direct"])
        self.assertEqual(result["samples"], [])
        self.assertIn("unmatched compiler_sha256", result["failures"][0]["error"])

    @unittest.skipUnless(os.getenv("GILT_STAGE") and os.getenv("GILT_ROOT"),
                         "requires installed stage and gilt examples")
    def test_installed_direct_costs(self):
        workloads = [installed_edit.transfer(Path(os.environ["GILT_ROOT"])), installed_edit.graph()]
        result = installed_edit.compare({"standalone": Path(os.environ["GILT_STAGE"])},
                                        workloads, 1, ["direct"])
        self.assertEqual(result["failures"], [])
        self.assertEqual(len(result["samples"]), 6)
        for sample in result["samples"]:
            for key in ("elapsed_ns", "cpu_seconds", "peak_rss_kib", "retained_bytes", "solver_ns"):
                self.assertGreater(sample[key], 0)
            if sample["temporary_peak_sampled_bytes"] is None:
                self.assertEqual(sample["temporary_unavailable"], "no temporary bytes observed")
            else:
                self.assertGreater(sample["temporary_peak_sampled_bytes"], 0)
        clean, unchanged, edited = result["samples"][:3]
        self.assertEqual(clean["source_sha256"], unchanged["source_sha256"])
        self.assertNotEqual(clean["source_sha256"], edited["source_sha256"])
        self.assertEqual(clean["output_sha256"], edited["output_sha256"])

    def test_stale_graph_edit_is_retained_without_timings(self):
        workload = installed_edit.graph()
        with tempfile.TemporaryDirectory() as tmp:
            compiler = fake_compiler(Path(tmp), "stale")
            result = installed_edit.compare({"standalone": compiler}, [workload], 2, ["direct"])
        self.assertEqual(result["samples"], [])
        failure, = result["failures"]
        self.assertEqual(failure["phase"], "edit")
        self.assertEqual(failure["pass"], "timed")
        self.assertEqual(failure["status"], "failed")
        self.assertIn("expected 7", failure["error"])
        self.assertNotIn("elapsed_ns", failure)
