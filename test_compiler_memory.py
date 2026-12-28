import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import compiler_memory as memory


class Accounting(unittest.TestCase):
    def test_missing_counters(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "1").mkdir()
            (proc / "1/status").write_text("Name:\tgilt\n")
            peaks = memory.Peaks()
            self.assertIsNone(peaks.sample(1, proc))
            self.assertEqual(peaks.missed, 1)
            self.assertEqual(peaks.rss_bytes, dict(compiler=None, solver=None, tree=None))

    @unittest.skipUnless(Path("/proc/self/task").exists(), "needs Linux procfs")
    def test_interrupted_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "z3").symlink_to(sys.executable)
            row = {}
            with self.assertRaises(subprocess.TimeoutExpired):
                memory.run(row, [sys.executable, "-c", """
import subprocess, time
for name in ("./z3", "python3"):
    subprocess.Popen([name, "-c", "import time; data = bytearray(4000000); time.sleep(10)"])
time.sleep(10)
"""], cwd=tmp, timeout=0.5, capture_output=True)
            self.assertTrue(row["interrupted"])
            peaks = row["peak_rss_bytes"]
            self.assertGreater(peaks["solver"], 4000000)
            self.assertGreater(peaks["tree"], peaks["solver"] + 4000000)
            self.assertLess(row["exit"], 0)

    def test_overlapping_children_peak_at_different_times(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            for pid, children in (("1", "2 3"), ("2", ""), ("3", "")):
                task = proc / pid / "task" / pid
                task.mkdir(parents=True)
                (task / "children").write_text(children)
            peaks = memory.Peaks()
            for sizes in [(100, 5, 1), (10, 70, 5), (10, 2, 80)]:
                for pid, size in enumerate(sizes, 1):
                    name = "gilt" if pid == 1 else "z3"
                    (proc / str(pid) / "status").write_text(f"Name:\t{name}\nVmRSS:\t{size} kB\n")
                peaks.sample(1, proc)
            self.assertEqual(peaks.rss_bytes, dict(compiler=102400, solver=83968, tree=108544))


@unittest.skipUnless(all(shutil.which(x) for x in ("gilt", "z3", "gcc")), "needs gilt, Z3 and GCC")
class Workspace(unittest.TestCase):
    def test_stale_second_restoration(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp) / "gilt"
            wrapper.write_text(f"""#!/usr/bin/env python3
import json, os, subprocess, sys
compiler = {shutil.which("gilt")!r}
if sys.argv[1] != "workspace":
    os.execv(compiler, sys.argv)
with subprocess.Popen([compiler, *sys.argv[1:]], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE, text=True) as server:
    print(server.stdout.readline(), end="", flush=True)
    for index, line in enumerate(sys.stdin, 1):
        server.stdin.write(line)
        server.stdin.flush()
        reply = json.loads(server.stdout.readline())
        if index == 14:
            reply["errors"] = {{"1": "stale error"}}
        print(json.dumps(reply), flush=True)
    server.stdin.close()
sys.exit(server.returncode)
""")
            wrapper.chmod(0o700)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                result = memory.measure("fan-out", 10, 7)
        self.assertFalse(result["eligible"])
        self.assertEqual(result["failures"], ["workspace cycle 2 restore: parity mismatch"])
        self.assertEqual(result["workspace"][-1]["reply"]["errors"], {"1": "stale error"})
        self.assertEqual(result["commands"], [])

    def test_repeat_and_restore(self):
        result = memory.measure("fan-out", 10, 7, cycles=2, idle_ms=10)
        self.assertTrue(result["eligible"], result["failures"])
        self.assertIsNone(result["live_allocation_bytes"])
        self.assertEqual(result["workspace_exit"], 0)
        rows = result["workspace"]
        phases = ["unchanged", "leaf", "fan-out", "contract", "unsafe", "signature", "restore", "idle"]
        self.assertEqual([r["phase"] for r in rows], ["clean"] + phases * 2)
        self.assertEqual(len({r["pid"] for r in rows}), 1)
        for r in rows:
            if Path("/proc/self/status").exists():
                self.assertGreater(r["retained_rss_bytes"]["compiler"], 0)
            self.assertIsNone(r["peak_rss_bytes"]["solver"])
            if r["phase"] == "signature":
                self.assertEqual(set(r["reply"]["errors"]), set(map(str, range(1, 10))))
            elif r["phase"] == "restore":
                self.assertEqual(r["reply"]["errors"], {})
                self.assertEqual(r["source_sha256"], rows[0]["source_sha256"])
        self.assertEqual(len(result["commands"]), 16)
        if Path("/proc/self/status").exists():
            self.assertTrue(any(r["peak_rss_bytes"]["solver"] for r in result["commands"]))
