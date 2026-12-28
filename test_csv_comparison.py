import shutil
import sys
import unittest

from bench import ROOT
from csv_comparison import EXPECTED, benchmark, compare


class CSVComparison(unittest.TestCase):
    @unittest.skipUnless(shutil.which("gilt"), "requires gilt")
    def test_local_commands_match_before_paired_rounds(self):
        report = benchmark(rounds=2, copies=2000)
        self.assertEqual(report["input_rows"], 6000)
        self.assertEqual(report["order"], [["gilt", "python"], ["python", "gilt"]])
        for name in ("gilt", "python"):
            self.assertEqual(len(report["rows"][name]["samples"]), 2)

    def test_accepting_invalid_records_stops_timing(self):
        first = [sys.executable, str(ROOT / "kernels/decode_csv.py")]
        accepts_all = [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({EXPECTED!r})"]
        with self.assertRaisesRegex(ValueError, "second: unterminated"):
            compare({"first": first, "second": accepts_all},
                    rounds=1, copies=1,
                    measure=lambda *a, **kw: self.fail("timed invalid output"))

    def test_equal_row_counts_cannot_hide_a_missing_quoted_field(self):
        wrong = [sys.executable, "-c", r"""
import sys
sys.stdout.buffer.write(b'1\0say "hi"\0\x1e2\0a\nb\0\0\x1e3\0c\r\nd\0end\0\x1e')
"""]
        with self.assertRaisesRegex(ValueError, "first: decoded"):
            compare({"first": wrong, "second": wrong}, rounds=1, copies=1,
                    measure=lambda *a, **kw: self.fail("timed invalid output"))
