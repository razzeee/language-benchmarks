import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import tagged_calls as calls


class TaggedCalls(unittest.TestCase):
    @unittest.skipUnless(all(map(shutil.which, ("gilt", "gcc", "node"))), "needs gilt, gcc and Node")
    def test_compiled_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tagged.json"
            command = [sys.executable, calls.__file__, path, "--rounds", "2", "--repeats", "2"]
            subprocess.run(command, check=True)
            report = json.loads(path.read_text())
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(json.loads(path.read_text()), report)
        self.assertEqual(report["startup_order"], [["native", "web", "wasm"], ["wasm", "web", "native"]])
        self.assertEqual(set(report["routes"]), {"native", "web", "wasm"})
        for name, route in report["routes"].items():
            self.assertEqual(route["status"], "matched")
            self.assertEqual(len(route["startup_ns"]), 2)
            self.assertEqual(len(route["rows"]), 6)
            for row in route["rows"].values():
                self.assertEqual(row["status"], "matched")
                self.assertEqual(row["input_sha256"], report["input_sha256"])
                self.assertRegex(row["output_sha256"], "^[a-f0-9]{64}$")
                self.assertEqual(row["calls"], 18)
                self.assertEqual(len(row["steady_ns"]), 2)
                profile = row["allocation"]
                if name == "native" or profile["status"] == "unavailable":
                    self.assertEqual(profile["status"], "unavailable")
                    self.assertIsNone(profile["bytes"])
                    self.assertTrue(profile["reason"])
                else:
                    self.assertGreaterEqual(profile["bytes"], 0)

    def test_truncated_result_stops_before_sampling(self):
        broken = [sys.executable, "-c", """
import sys
mode, kind, use = sys.argv[1:]
if mode != 'check':
    sys.exit(9)
for line in sys.stdin:
    if kind == 'option' and use == 'escaping':
        print('0 0' if line == '1\\n' else '1 ' + line.strip())
    elif kind == 'result' and use == 'escaping':
        print('1 255' if line == '1\\n' else '0 ' + str(int(line) & 0xffffffff))
    else:
        print('255' if line == '1\\n' else line.strip())
"""]
        with self.assertRaisesRegex(ValueError, "result/escaping.*4294967296"):
            calls.compare({"native": broken, "web": broken}, 1, 1)
