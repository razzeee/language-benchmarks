import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import native_edit
from pathlib import Path

from native_edit import check_output


class NativeEdit(unittest.TestCase):
    def test_timing_excludes_profiles(self):
        timed = []
        def capture(command, env, log):
            timed.append(env)
            raise StopIteration
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, GILT_PROFILE=tmp, GILT_NATIVE_CACHE_BYTES="0"
        ), patch.object(native_edit, "measure", capture), patch.object(
            subprocess, "check_output", side_effect=AssertionError
        ):
            with self.assertRaises(RuntimeError):
                list(native_edit.sequence(Path(tmp), "baseline", 1, "direct"))
        self.assertNotIn("GILT_PROFILE", timed[0])
        self.assertEqual(timed[0]["GILT_NATIVE_CACHE_BYTES"], "67108864")
    def test_stale_edit_fails_even_when_backends_agree(self):
        stale = b"".join(f"1\n{x}\n".encode() for x in range(256))
        check_output(stale, 1)
        with self.assertRaisesRegex(ValueError, "input 0"):
            check_output(stale, 7)

    @unittest.skipUnless(
        sys.platform == "linux" and platform.machine() == "x86_64"
        and shutil.which("gilt") and shutil.which("gcc")
        and shutil.which(os.getenv("GILT_Z3", "z3")),
        "requires Linux x86-64, gilt, GCC and Z3",
    )
    def test_verified_build_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            subprocess.run(
                [sys.executable, Path(__file__).with_name("native_edit.py"),
                 path, "--rounds", "2"], check=True,
            )
            samples = json.loads(path.read_text())["samples"]
        self.assertEqual(len(samples), 12)
        for turn in (1, 2):
            for phase, hits in [("clean", 0), ("no-op", 2), ("edit", 1)]:
                pair = [s for s in samples if s["round"] == turn and s["phase"] == phase]
                self.assertCountEqual([s["backend"] for s in pair], ["c", "direct"])
                self.assertEqual(pair[0]["output_sha256"], pair[1]["output_sha256"])
                for s in pair:
                    self.assertGreater(s["elapsed_ns"], 0)
                    for key in ("solver_ns", "cpu_seconds", "peak_rss_kib", "artifact_bytes"):
                        self.assertGreater(s[key], 0)
                    if s["backend"] == "direct":
                        self.assertEqual(s["functions_reused"], hits)
                        self.assertGreater(s["cache_bytes"], 0)
                    else:
                        self.assertEqual(s["cache_bytes"], 0)
