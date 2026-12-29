import os
from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import patch

from installed_edit import graph
from integer_cost import collect, solver_metrics, validate
from workloads import digest


class IntegerCost(unittest.TestCase):
    def test_legacy_solver_cannot_change_only_the_timed_pass(self):
        with patch.dict(os.environ, {"PROOF_Z3": "other-z3"}, clear=True):
            with self.assertRaisesRegex(ValueError, "GILT_Z3"):
                collect(Path(__file__), [], 1)

    @unittest.skipUnless(os.getenv("GILT_COST_COMPILER"), "requires a production gilt binary")
    def test_execution_and_solver_costs_come_from_separate_passes(self):
        samples = collect(Path(os.environ["GILT_COST_COMPILER"]), [graph()], 1)
        self.assertEqual(len(samples), 6)
        for timed, profile in zip(samples[:3], samples[3:], strict=True):
            self.assertEqual(timed["phase"], profile["phase"])
            self.assertGreater(timed["execution_ns"], 0)
            self.assertNotIn("solver", timed)
            self.assertNotIn("execution_ns", profile)
            self.assertGreater(profile["solver"]["query_bytes"], 0)

    @unittest.skipUnless(os.getenv("GILT_COST_COMPILER"), "requires a production gilt binary")
    def test_wrong_executable_answer_stops_before_timing(self):
        workload = graph()
        stale = replace(workload, edited=workload.clean)
        with self.assertRaisesRegex(ValueError, "expected 7, got"):
            collect(Path(os.environ["GILT_COST_COMPILER"]), [stale], 1)

    def test_missing_solver_counters_stay_unavailable(self):
        unavailable = dict(query_bytes=None, cpu_seconds=None, elapsed_ns=None, peak_rss_kib=None)
        first = dict(checks=2, query_bytes=120, cpu_seconds=.01, elapsed_ns=200, peak_rss_kib=8000)
        second = dict(checks=1, query_bytes=160, elapsed_ns=300, peak_rss_kib=7000)
        self.assertEqual(solver_metrics([], 3), unavailable)
        self.assertEqual(solver_metrics([first], 3), unavailable)
        self.assertEqual(solver_metrics([first, second], 3),
                         dict(query_bytes=280, cpu_seconds=None, elapsed_ns=500, peak_rss_kib=8000))

    def test_stale_edit_invalidates_sequence(self):
        workload = graph()
        rows = [dict(phase=phase, source_sha256=digest(source),
                     output_sha256=digest(b"1\n" * 6144), compiler_sha256="a" * 64)
                for phase, source in zip(("clean", "no-op", "edit"),
                                         (workload.clean, workload.clean, workload.edited))]
        with self.assertRaisesRegex(ValueError, "edit.*output"):
            validate(workload, rows, "a" * 64)
        rows[-1]["output_sha256"] = digest(b"7\n" * 6144)
        validate(workload, rows, "a" * 64)
