import shutil
import sys
import unittest

import tagged_calls as calls


class TaggedCalls(unittest.TestCase):
    @unittest.skipUnless(all(map(shutil.which, ("gilt", "gcc", "node"))), "needs gilt, gcc and Node")
    def test_compiled_routes(self):
        report = calls.benchmark(1, 2)
        self.assertEqual(set(report["routes"]), {"native", "web", "wasm"})
        for name, route in report["routes"].items():
            self.assertEqual(len(route["startup_ns"]), 1)
            self.assertEqual(len(route["rows"]), 6)
            for row in route["rows"].values():
                self.assertEqual(row["calls"], 18)
                self.assertEqual(len(row["steady_ns"]), 1)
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
