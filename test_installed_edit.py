import os
import tempfile
import unittest
from pathlib import Path

import installed_edit


class InstalledEdit(unittest.TestCase):
    @unittest.skipUnless(os.getenv("GILT_STAGE") and os.getenv("GILT_ROOT"),
                         "requires installed stage and gilt examples")
    def test_installed_direct_costs(self):
        workloads = [installed_edit.transfer(Path(os.environ["GILT_ROOT"])), installed_edit.graph()]
        result = installed_edit.compare({"standalone": Path(os.environ["GILT_STAGE"])},
                                        workloads, 1, ["direct"])
        self.assertEqual(result["failures"], [])
        self.assertEqual(len(result["samples"]), 6)
        for sample in result["samples"]:
            for key in ("elapsed_ns", "cpu_seconds", "peak_rss_kib", "retained_bytes",
                        "temporary_peak_sampled_bytes", "solver_ns"):
                self.assertGreater(sample[key], 0)
        clean, unchanged, edited = result["samples"][:3]
        self.assertEqual(clean["source_sha256"], unchanged["source_sha256"])
        self.assertNotEqual(clean["source_sha256"], edited["source_sha256"])
        self.assertEqual(clean["output_sha256"], edited["output_sha256"])

    def test_stale_graph_edit_is_retained_without_timings(self):
        workload = installed_edit.graph()
        with tempfile.TemporaryDirectory() as tmp:
            compiler = Path(tmp) / "gilt"
            compiler.write_text("""#!/bin/sh
value=1
if grep -q '{ 7 }' "$2" && ! test -f "$0.warm"; then
    touch "$0.warm"
    value=7
fi
while test "$1" != --out; do shift; done
mkdir "$2"
echo '{"source_proof":{"status":"passed"},"artifacts":[{"backend":"direct"}]}' > "$2/build.json"
printf '#!/bin/sh\\nwhile read line; do echo %s; done\\n' "$value" > "$2/program"
chmod +x "$2/program"
""")
            compiler.chmod(0o700)
            result = installed_edit.compare({"standalone": compiler}, [workload], 2, ["direct"])
        self.assertEqual(result["samples"], [])
        failure, = result["failures"]
        self.assertEqual(failure["phase"], "edit")
        self.assertEqual(failure["pass"], "timed")
        self.assertEqual(failure["status"], "failed")
        self.assertIn("expected 7", failure["error"])
        self.assertNotIn("elapsed_ns", failure)
