import json
import os
from pathlib import Path
import shutil
import statistics
import tempfile
import unittest
from unittest.mock import patch

import compiler_edits as edits
import compiler_timing as timing


class Timing(unittest.TestCase):
    def test_incomplete_rotations(self):
        for options in (dict(rounds=3), dict(warmups=0), dict(backends=["c", "c"])):
            with self.assertRaises(ValueError):
                timing.compare("fan-out", 10, 7, **options)

    def test_parity_timeout_prevents_timing(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp) / "gilt"
            wrapper.write_text("#!/bin/sh\nexec sleep 5\n")
            wrapper.chmod(0o700)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                result = timing.compare("fan-out", 10, 7, timeout=0.1)
        self.assertFalse(result["eligible"])
        self.assertTrue(result["parity"]["timeout"])
        self.assertEqual(result["samples"], [])
        self.assertEqual(result["warmups"], [])

    def test_isolated_compiler_environment(self):
        inherited = {prefix + key: "external" for prefix in ("PROOF_", "GILT_")
                     for key in ("PROFILE", "NATIVE_CACHE", "PROOF_CACHE",
                                 "NATIVE_CACHE_BYTES", "PROOF_CACHE_BYTES")}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, inherited):
            env = edits.environment(Path(tmp))
            self.assertNotIn("PROOF_PROFILE", env)
            self.assertNotIn("GILT_PROFILE", env)
            for kind in ("PROOF", "NATIVE"):
                key = f"GILT_{kind}_CACHE"
                self.assertEqual(env[key], str(Path(tmp) / kind))
                self.assertEqual(env[key + "_BYTES"], "67108864")
            self.assertFalse(set(inherited.values()) & {env.get(k) for k in inherited})


@unittest.skipUnless(all(shutil.which(x) for x in ("gilt", "z3", "gcc")), "needs gilt, Z3 and GCC")
class EditTiming(unittest.TestCase):
    def test_timed_timeout_retains_partial_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp) / "gilt"
            wrapper.write_text(f"""#!/usr/bin/env python3
import os, sys, time
from pathlib import Path
marker = Path(__file__).with_name("warmed")
if "direct" in sys.argv and Path(sys.argv[-1]).name == "leaf":
    if marker.exists():
        time.sleep(10)
    marker.touch()
os.execv({shutil.which("gilt")!r}, sys.argv)
""")
            wrapper.chmod(0o700)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                result = timing.compare("fan-out", 10, 7, backends=["direct"], timeout=3)
        self.assertFalse(result["eligible"])
        self.assertEqual(result["summary"], [])
        self.assertTrue(result["incomplete"]["timeout"])
        self.assertEqual(result["incomplete"]["mode"], "timed")
        rows = result["incomplete"]["rows"]
        self.assertEqual([r["phase"] for r in rows], ["clean", "unchanged", "leaf"])
        self.assertGreaterEqual(rows[-1]["wall_ns"], 3_000_000_000)
        self.assertTrue(rows[-1]["timeout"])
        self.assertIn("leaf", result["failures"][0])

    def test_reject_mismatched_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp) / "gilt"
            wrapper.write_text(f"""#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
compiler = {shutil.which("gilt")!r}
if "GILT_PROFILE" not in os.environ:
    os.execv(compiler, sys.argv)
status = subprocess.call([compiler, *sys.argv[1:]])
path, = Path(os.environ["GILT_PROFILE"]).glob("*.json")
report = json.loads(path.read_text())
report["measurements"]["counters"]["proof.cache_hits"] = 100
path.write_text(json.dumps(report))
sys.exit(status)
""")
            wrapper.chmod(0o700)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                result = timing.compare("fan-out", 10, 7, backends=["c"])
        self.assertFalse(result["eligible"])
        self.assertIn("cache_hits", result["failures"][0])
        self.assertEqual(result["summary"], [])
        self.assertEqual(len(result["incomplete"]["timed"]), 16)

    def test_paired_rounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "calls"
            wrapper = Path(tmp) / "gilt"
            wrapper.write_text(f"""#!/usr/bin/env python3
import json, os, sys
with open({str(log)!r}, "a") as stream:
    print(json.dumps([os.getenv(k) for k in ("GILT_PROFILE", "PROOF_PROFILE",
          "GILT_NATIVE_CACHE", "GILT_PROOF_CACHE", "GILT_NATIVE_CACHE_BYTES",
          "GILT_PROOF_CACHE_BYTES")]), file=stream)
os.execv({shutil.which("gilt")!r}, sys.argv)
""")
            wrapper.chmod(0o700)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                            GILT_PROFILE=tmp, PROOF_PROFILE=tmp, GILT_NATIVE_CACHE_BYTES="1",
                            GILT_PROOF_CACHE_BYTES="1", GILT_PROOF_CACHE=tmp, GILT_NATIVE_CACHE=tmp):
                result = timing.compare("fan-out", 10, 7, rounds=2)
            self.assertTrue(result["eligible"], result["failures"])
            self.assertFalse(list(Path(tmp).glob("*.json")))
            calls = [json.loads(line) for line in log.read_text().splitlines()]
            for profile, legacy, native, proof, nb, pb in calls:
                self.assertIsNone(legacy)
                self.assertEqual((nb, pb), ("67108864", "67108864"))
                self.assertEqual(len({native, proof, tmp}), 3)
            self.assertEqual([bool(c[0]) for c in calls[-120:]],
                             [False] * 24 + ([False] * 24 + [True] * 24) * 2)
            for index in (2, 3):
                self.assertEqual(len({c[index] for c in calls[-120:]}), 15)
                self.assertFalse({c[index] for c in calls[:-120]} & {c[index] for c in calls[-120:]})
        samples = result["samples"]
        self.assertEqual(len(samples), 48)
        builds = [r for r in samples if r["phase"] == "clean" and r["scope"] == "build"]
        self.assertEqual([r["backend"] for r in builds], ["c", "direct", "direct", "c"])
        for row in samples:
            self.assertIn(row["round"], (1, 2))
            self.assertGreater(row["wall_ns"], 0)
            self.assertGreater(row["cpu_ns"], 0)
            if row["phase"] == "unchanged" and row["scope"] == "build":
                self.assertGreater(row["profile"]["counters"]["proof.cache_hits"], 0)
                self.assertTrue(row["profile"]["stages"])
        summary = next(r for r in result["summary"] if r["backend"] == "c" and r["phase"] == "clean")
        for metric in ("wall_ns", "cpu_ns"):
            self.assertEqual(summary[metric]["variance"], statistics.variance(
                [builds[0][metric], builds[-1][metric]]))
