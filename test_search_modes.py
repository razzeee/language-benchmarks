import os
import subprocess
import unittest
from unittest.mock import patch

from search_modes import compare, run, validate


class SearchModes(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("GILT_BIN"), "requires a native gilt compiler")
    def test_both_inputs_are_released_even_when_cancelled_before_dispatch(self):
        report = run()
        for mode, depth in [("sequential", 0), ("cooperative", 2), ("parallel", 2)]:
            row = report["samples"][mode]
            for case in ("search", "cancel"):
                self.assertEqual(row[case]["queue_depth"], depth)
                self.assertEqual(row[case]["admitted_bytes"], 4)
                self.assertEqual(row[case]["retained_bytes"], 0)
            self.assertGreater(row["searches_per_second"], 0)
            self.assertGreaterEqual(row["cancellation_ns"], 0)

    def test_bad_parallel_cancellation_blocks_all_samples(self):
        def replay(args, **kwargs):
            output = b"7\n3\n" if args[2] == "7" else b"17\n29\n"
            if args[1] == "cancel" and args[0] != "two":
                output = b"42\n"
            return subprocess.CompletedProcess(args, 0, output, b"")

        with patch("search_modes.subprocess.run", replay), patch("search_modes.perf_counter_ns") as clock:
            with self.assertRaises(ValueError):
                compare({"sequential": "plain", "cooperative": "one", "parallel": "two"})
            clock.assert_not_called()

    def test_only_the_ordered_pair_can_replace_the_prior_result(self):
        for cancel, output in [(False, b"7\n3\n"), (True, b"42\n")]:
            validate(subprocess.CompletedProcess([], 0, output, b""), cancel)
            for wrong in [b"3\n7\n", b"7\n", output + output,
                          b"7\n3\n" if cancel else b"42\n"]:
                with self.assertRaises(ValueError):
                    validate(subprocess.CompletedProcess([], 0, wrong, b""), cancel)
            for status, error in [(2, b""), (0, b"failure")]:
                with self.assertRaises(ValueError):
                    validate(subprocess.CompletedProcess([], status, output, error), cancel)
