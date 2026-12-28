import json
import unittest
from pathlib import Path

import catalog
from report import load_results, report

RESULTS = Path(__file__).with_name("results")


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((RESULTS / "catalog.json").read_text())

    def test_changed_historical_digest(self):
        path = next(iter(self.data["receipts"]))
        self.data["files"][path] = "0" * 64
        with self.assertRaisesRegex(ValueError, "digest"):
            catalog.coverage(self.data)

    def test_pinned_inventory(self):
        rows = catalog.coverage(self.data)
        self.assertEqual(len(rows), 42)
        self.assertEqual(set(rows), set(self.data["suites"]))
        self.assertEqual(sum(row["files"] for row in rows.values()), 161)
        self.assertEqual(sum(row["documents"] for row in rows.values()), 1034)
        self.assertEqual(rows["1brc"]["unchecked"], 2)
        self.assertEqual(rows["cli-suite"]["unchecked"], 2)
        self.assertEqual(rows["clbg-kernels"]["runner"], False)
        self.data["suites"]["other"] = self.data["suites"].pop("csv")
        with self.assertRaisesRegex(ValueError, "csv"):
            catalog.coverage(self.data)

    def test_local_checks_are_independent_of_upstream_parity(self):
        args = load_results(RESULTS)
        local = args[0]
        lines = list(report(*args))
        self.assertTrue(any(line.startswith("| 1brc | yes | none |") for line in lines))
        self.assertTrue(any(line.startswith("| json | yes | traversal |") for line in lines))
        del local["stream"]
        lines = list(report(*args))
        self.assertTrue(any(line.startswith("| json | yes | none |") for line in lines))
