import os
import json
import subprocess
import sys
import shutil
import unittest

import models


MODEL = "sat\n((p0 1) (p1 255) (p2 18446744073709551616) (p3 65791))"


class ModelReplay(unittest.TestCase):
    def test_exact_domains_and_binding_names(self):
        self.assertEqual(
            models.arguments("sat ((p3 255)(p1 254)(p2 0)(p0 0))"),
            ["0", "254", "None", "Ok(255)"],
        )
        for bad in [
            MODEL.replace("p0", "p1"),
            MODEL.replace("255", "256"),
            MODEL.replace("51616", "51617"),
            MODEL.replace("65791", "65792"),
            MODEL[:-1],
        ]:
            with self.subTest(model=bad):
                result = models.replay(models.source("faulty"), bad)
                self.assertEqual(result["classification"], "unreplayable")

    def test_unknown_never_establishes_a_weak_contract(self):
        for stage in ("abstract", "concrete", "model"):
            answers = {"abstract": "sat", "concrete": "sat", "model": MODEL}
            answers[stage] = "unknown"
            result = models.classify(models.source("weak"), answers.__getitem__)
            self.assertEqual(result["classification"], "incomplete")
            self.assertIn(stage, result["reason"])

    @unittest.skipUnless(shutil.which(models.GILT), "requires gilt")
    def test_only_the_target_failure_counts(self):
        source = models.source("faulty")
        result = models.replay(source, MODEL)
        self.assertEqual(result["classification"], "genuine-failure")
        self.assertEqual(result["arguments"], ["1", "255", "Some(18446744073709551615)", "Err(65535)"])
        swapped = MODEL.replace("p0 1) (p1 255", "p0 255) (p1 1")
        truncated = MODEL.replace("65791", "511")
        for text, reason in [(swapped, "precondition"), (truncated, "no violation")]:
            with self.subTest(reason=reason):
                result = models.replay(source, text)
                self.assertEqual(result["classification"], "unreplayable")
                self.assertEqual(result["reason"], reason)
        wrong = models.replay(models.source("weak"), MODEL)
        self.assertEqual(wrong["classification"], "unreplayable")

    @unittest.skipUnless(all(shutil.which(tool) for tool in [
        models.GILT, os.getenv("GILT_Z3", "z3"), os.getenv("GILT_TEST_CVC5", "cvc5")
    ]), "requires gilt, Z3 and cvc5")
    def test_each_solver_classifies_the_abstract_failure(self):
        data = json.loads(subprocess.check_output([sys.executable, models.__file__]))
        for name in ("gilt", "z3", "cvc5"):
            self.assertRegex(data["tools"][name]["sha256"], "^[a-f0-9]{64}$")
        rows = data["results"]
        self.assertEqual(len(rows), 4)
        for solver in ("z3", "cvc5"):
            faulty, weak = [row for row in rows if row["solver"] == solver]
            self.assertEqual(faulty["classification"], "genuine-failure", faulty)
            self.assertEqual(faulty["arguments"], ["1", "255", "Some(18446744073709551615)", "Err(65535)"])
            self.assertEqual(weak["classification"], "insufficient-contract", weak)
            self.assertEqual(weak["responses"], {"abstract": "sat", "concrete": "unsat"})
            self.assertNotIn("arguments", weak)
