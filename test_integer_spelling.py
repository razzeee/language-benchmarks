from itertools import permutations
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from integer_spelling import plan


class SpellingPlan(unittest.TestCase):
    def test_all_six_orders_share_one_review_and_task(self):
        study = plan()
        names = ["short", "descriptive", "byte"]
        self.assertCountEqual(study["orders"], list(permutations(names)))
        starters = study["starters"]
        short = starters["short"]
        self.assertTrue(short.startswith("fn fee(n: u8, enabled: bool) -> u64\n"))
        self.assertIn(
            "ensures (result == if (enabled && (n <= 127)) { 10 } else { 0 });", short
        )
        for name, small in [("descriptive", "uint8"), ("byte", "byte")]:
            self.assertEqual(
                starters[name], short.replace("u8", small).replace("u64", "uint64")
            )


@unittest.skipUnless(os.getenv("GILT_BIN"), "set GILT_BIN to an existing compiler")
class IntegerSpelling(unittest.TestCase):
    def test_fixed_patches_keep_their_scores_across_spellings(self):
        script = Path(__file__).with_name("integer_spelling.py")
        report = json.loads(subprocess.check_output([sys.executable, script]))
        self.assertEqual(report["protocol"], "integer-spelling-v1")
        variants = report["variants"]
        self.assertEqual(set(variants), {"short", "descriptive", "byte"})
        for name, variant in variants.items():
            with self.subTest(name=name):
                correct = variant["correct"]
                faulty = variant["exclusive"]
                self.assertEqual(correct["correctness"], "pass")
                self.assertEqual(faulty["correctness"], "fail")
                self.assertEqual(faulty["feedback"], {"enabled": True, "n": 127})
                for score in [correct, faulty]:
                    self.assertEqual(score["format_changed"], name != "short")
                    self.assertIsNone(score["repairs"])
                    self.assertIsNone(score["tokens"])
