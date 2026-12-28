from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import scanner_comparison as scanner


class ScannerComparison(unittest.TestCase):
    def test_missing_scanner_preserves_other_observations_and_prior_run(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "scanner.json"
            command = [sys.executable, scanner.__file__, output,
                       "--installed", Path(directory) / "missing", "--rust", "/bin/true"]
            self.assertEqual(subprocess.run(command).returncode, 1)
            data = json.loads(output.read_text())
            self.assertTrue(data["tools"]["installed"]["reason"])
            self.assertEqual(data["cases"][0]["installed"]["status"], "failed")
            self.assertEqual(data["cases"][0]["rust"]["events"], [])
            command[-1] = "/bin/false"
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(json.loads(output.read_text()), data)

    @unittest.skipUnless(os.getenv("GILT_SCAN") and os.getenv("RUST_SCAN"),
                         "requires installed and Rust scanners")
    def test_scanners_match_the_frozen_events(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "scanner.json"
            run = subprocess.run([
                sys.executable, scanner.__file__, str(output),
                "--installed", os.environ["GILT_SCAN"], "--rust", os.environ["RUST_SCAN"],
            ])
            self.assertEqual(run.returncode, 0, output.read_text())

    def test_agreement_cannot_hide_a_one_byte_error(self):
        case = deepcopy(next(c for c in scanner.CASES if c["name"] == "suffix"))
        case["expected"][-1][1] -= 1

        def scan(source, dialect):
            return [[0, 2, 0], [2, 5, 0], [7, 9, 2]]

        row = scanner.compare(case, scan, scan)
        self.assertEqual(row["status"], "mismatch")
        for side in ("installed", "rust"):
            self.assertEqual(row[side]["difference"], {
                "index": 2, "expected": [7, 8, 2], "actual": [7, 9, 2]})
        self.assertNotIn("reduced", row)

    def test_reduce_confirmed_error_span_disagreement_without_editing_input(self):
        case = dict(name="unicode", dialect="pure", source="  🦀 ",
                    expected=[[2, 6, 4]])

        def faulty(source, dialect):
            if "🦀" not in source:
                return []
            i = source.index("🦀")
            return [[i, i + 1, 4]]

        def correct(source, dialect):
            return [[i, i + 4, 4] for i, char in enumerate(source) if char == "🦀"]

        row = scanner.compare(case, faulty, correct)
        self.assertEqual(row["reduced"], dict(source="🦀", installed=[[0, 1, 4]],
                                              rust=[[0, 4, 4]]))
        self.assertEqual(case["source"], "  🦀 ")
        self.assertEqual(row["source"], case["source"])

    def test_receipt_keeps_unsupported_dialects_and_broken_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "scanner.json"
            run = subprocess.run([
                sys.executable, scanner.__file__, str(output),
                "--installed", "/bin/false", "--installed-dialects", "pure",
                "--rust", "/bin/true",
            ])
            self.assertEqual(run.returncode, 1)
            rows = json.loads(output.read_text())["cases"]
        for dialect in ("pure", "web", "runtime"):
            cases = [row for row in rows if row["dialect"] == dialect]
            self.assertEqual({row["expected"][-1][2] >= 2 for row in cases}, {False, True})
            for row in cases:
                status = "failed" if dialect == "pure" else "unsupported"
                self.assertEqual(row["installed"]["status"], status)
                self.assertEqual(row["rust"]["status"], "mismatch")
                self.assertNotEqual(row["status"], "pass")
