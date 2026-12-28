import shutil
import sys
import unittest

from station_comparison import benchmark, compare
from workloads import digest


class StationComparison(unittest.TestCase):
    def test_partial_block_rejects_wrong_mean_under_resource_limits(self):
        command = [sys.executable, "-c", """
import resource
assert resource.getrlimit(resource.RLIMIT_AS) == (67108864, 67108864)
assert resource.getrlimit(resource.RLIMIT_CPU) == (10, 10)
print("AA 3 11 12 12")
print("AB 2 -12 -11 -11")
print("BA 3 -999 999 3")
"""]
        with self.assertRaisesRegex(ValueError, "AA 3 11 12 11"):
            compare({"control": command}, rounds=1, rows=8,
                    measure=lambda *a, **kw: self.fail("timed incorrect mean"))

    @unittest.skipUnless(shutil.which("gilt"), "requires gilt")
    def test_reduced_pair_checks_signed_ties_and_extremes(self):
        report = benchmark(rounds=2, rows=7)
        expected = b"AA 2 11 12 12\nAB 2 -12 -11 -11\nBA 3 -999 999 3\n"
        self.assertEqual(report["output_sha256"], digest(expected))
        self.assertEqual(report["input_rows"], 7)
        self.assertEqual(report["size"], "reduced")
        self.assertEqual(report["order"], [["gilt", "python"], ["python", "gilt"]])
        for name in ("gilt", "python"):
            self.assertEqual(len(report["rows"][name]["samples"]), 2)

    def test_full_request_skips_before_build_or_input_generation(self):
        report = benchmark(rounds=1, rows=1_000_000_000)
        self.assertEqual(report["size"], "full")
        self.assertEqual(report["status"], "skipped")
        self.assertEqual(report["rows"], {})
        self.assertIn(str(report["limits"]["max_rows"]), report["reason"])

    def test_merging_stations_preserves_count_but_stops_timing(self):
        merged = [sys.executable, "-c", "print('AA 4 -12 12 0\\nBA 3 -999 999 3')"]
        with self.assertRaisesRegex(ValueError, "first: station"):
            compare({"first": merged, "second": merged}, rounds=1, rows=7,
                    measure=lambda *a, **kw: self.fail("timed merged stations"))
