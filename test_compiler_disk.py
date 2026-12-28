import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import compiler_disk as disk


class Storage(unittest.TestCase):
    def test_unavailable_space_is_not_zero(self):
        with patch.object(shutil, "disk_usage", side_effect=OSError):
            self.assertIsNone(disk.available(Path.cwd()))

    def test_temporary_peak_excludes_output_and_retained_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "clean").mkdir()
            (root / "clean/program").write_bytes(bytes(1024))
            cache = root / "build/PROOF/proof-v1"
            cache.mkdir(parents=True)
            (cache / ("a" * 64)).write_bytes(bytes(64))
            (root / "build/NATIVE").mkdir()
            row = {}
            disk.run(row, [sys.executable, "-c", """
import os, time
from pathlib import Path
paths = [Path(os.environ["TMPDIR"]) / "work", Path(".tmpstage/program"),
         Path("build/PROOF/proof-v1/.gilt-part-test")]
for path, size in zip(paths, [75, 12, 3]):
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(bytes(size))
time.sleep(.1)
for path in paths:
    path.unlink()
"""], cwd=root, env=os.environ.copy(), check=True, timeout=5)
            self.assertEqual(row["temporary_peak_bytes"], 90)


@unittest.skipUnless(all(shutil.which(x) for x in ("gilt", "z3", "gcc")), "needs gilt, Z3 and GCC")
@unittest.skipUnless(platform.system() == "Linux" and platform.machine() == "x86_64", "needs direct")
class Budgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = disk.measure("fan-out", 10, 7)

    def test_budget_replays(self):
        result = self.result
        self.assertTrue(result["eligible"], result["failures"])
        for workload, kind in (("corpus", "proof"), ("scalar", "native")):
            rows = [r for r in result["rows"] if r["workload"] == workload]
            self.assertEqual({r["budget"] for r in rows}, {"disabled", "constrained", "normal"})
            for row in rows:
                self.assertGreater(row["available_before_bytes"], 0)
                self.assertGreater(row["available_after_bytes"], 0)
                self.assertEqual(row["output_bytes"] > 0, row["observed"]["exit"] == 0)
                for cache in ("native", "proof"):
                    self.assertLessEqual(row[cache]["retained_bytes"], row[cache]["budget_bytes"])
            self.assertTrue(any(r[kind]["evicted_entries"] for r in rows if r["budget"] == "constrained"))
            self.assertTrue(any(r[kind]["retained_bytes"] for r in rows if r["budget"] == "normal"))
            for budget in ("normal", "constrained", "disabled"):
                phases = [r["phase"] for r in rows if r["budget"] == budget]
                self.assertEqual(phases.count("restore"), 2)
                self.assertEqual(phases.count("unsafe"), 2)

    def test_independent_recovery(self):
        controls = self.result["recovery"]
        self.assertIn("corpus native", " ".join(self.result["unsupported"]))
        for workload, kind in (("corpus", "proof"), ("scalar", "native")):
            for fault in ("corrupt", "interrupt"):
                control, = [c for c in controls if (c["workload"], c["kind"], c["fault"])
                            == (workload, kind, fault)]
                self.assertTrue(control["repaired"])
                if fault == "interrupt":
                    self.assertLess(control["exit"], 0)
                    self.assertFalse(control["published"])
                    self.assertGreater(control["partial_bytes"], 0)
                    self.assertLess(control["partial_bytes"], control["entry_bytes"])
                phases = {r["phase"]: r["observed"] for r in control["rows"]}
                self.assertTrue(phases["unsafe"]["diagnostics"])
                self.assertFalse(phases["unsafe"]["published"])
                self.assertTrue(phases["restore"]["publication_valid"])
                self.assertEqual(phases["restore"]["output_sha256"], phases["clean"]["output_sha256"])

    def test_failed_publication_after_interruption(self):
        case = disk.scalar(60)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrapper = root / "gilt"
            wrapper.write_text(f"""#!/usr/bin/env python3
import os, signal, subprocess, sys
from pathlib import Path
out = Path(sys.argv[-1])
compiler = {shutil.which("gilt")!r}
if out.name == "unsafe":
    status = subprocess.call([compiler, *sys.argv[1:]])
    out.mkdir()
    sys.exit(status)
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
os.execv(compiler, sys.argv)
""")
            wrapper.chmod(0o700)
            rows = []
            control = dict(kind="native", fault="interrupt")
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                with self.assertRaisesRegex(ValueError, "unsafe: parity mismatch"):
                    disk.replay(root, "scalar", case, "normal", 1, rows, 60, control)
            self.assertTrue(control["repaired"])
            self.assertTrue(rows[-1]["observed"]["published"])
