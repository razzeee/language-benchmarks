import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import installed_edit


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
            compiler = Path(tmp) / "gilt"
            for field in ["path", "sha256", "compiler_sha256", "compiler"]:
                compiler.write_text("""#!/bin/sh
while test "$1" != --out; do shift; done
mkdir "$2"
printf '#!/bin/sh\\ntouch %s.ran\\n' "$0" > "$2/program"
chmod +x "$2/program"
hash=$(sha256sum < "$2/program")
hash=${hash%% *}
echo "{\\"compiler\\":\\"gilt standalone\\",\\"compiler_sha256\\":\\"$hash\\",\\"source_proof\\":{\\"status\\":\\"passed\\"},\\"artifacts\\":[{\\"target\\":\\"native\\",\\"path\\":\\"program\\",\\"sha256\\":\\"$hash\\",\\"backend\\":\\"direct\\"}]}" |
""" + f"""sed 's/"{field}":/"missing":/' > "$2/build.json"
""")
                compiler.chmod(0o700)
                result = installed_edit.compare({"standalone": compiler}, [installed_edit.graph()], 1, ["direct"])
                self.assertFalse(compiler.with_suffix(".ran").exists(), field)
                self.assertEqual(result["failures"][0]["status"], "failed")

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
            compiler = Path(tmp) / "gilt"
            compiler.write_text("""#!/bin/sh
value=1
if grep -q '{ 7 }' "$2" && ! test -f "$0.warm"; then
    touch "$0.warm"
    value=7
fi
while test "$1" != --out; do shift; done
mkdir "$2"
printf '#!/bin/sh\\nwhile read line; do echo %s; done\\n' "$value" > "$2/program"
chmod +x "$2/program"
hash=$(sha256sum < "$2/program")
hash=${hash%% *}
echo "{\\"compiler\\":\\"gilt standalone\\",\\"compiler_sha256\\":\\"$hash\\",\\"source_proof\\":{\\"status\\":\\"passed\\"},\\"artifacts\\":[{\\"target\\":\\"native\\",\\"path\\":\\"program\\",\\"sha256\\":\\"$hash\\",\\"backend\\":\\"direct\\"}]}" > "$2/build.json"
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
