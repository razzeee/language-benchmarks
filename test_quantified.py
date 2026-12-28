import os
import shutil
import unittest

from quantified import capture, checked_cases, enumerate_small, queries, source


class QuantifiedFill(unittest.TestCase):
    def test_shortening_the_bound_misses_only_the_last_slot(self):
        for goal, guard in (("array", "while i < 4"), ("loop", "a[i] = i < 4")):
            with self.subTest(goal=goal):
                valid = source(goal, 4, "valid")
                changed = valid.replace(guard, guard[:-1] + "3")
                self.assertEqual(changed, source(goal, 4, "faulty"))
                self.assertEqual(enumerate_small(goal, valid), (4, []))
                self.assertEqual(enumerate_small(goal, changed), (4, [3]))
                empty = source(goal, 4, "inadmissible")
                self.assertEqual(enumerate_small(goal, empty), (0, []))

    @unittest.skipUnless(shutil.which(os.getenv("GILT", "gilt")), "requires gilt")
    def test_array_range_quantifier_alone_is_insufficient(self):
        for goal in ("array", "loop"):
            raw = capture(source(goal, 4, "valid"))
            changed = raw.replace("(forall ((index Int))", "(exists ((index Int))")
            self.assertIn("(forall ((i Int))", changed)
            with self.assertRaisesRegex(ValueError, "quantified"):
                queries(changed, goal)

    @unittest.skipUnless(
        shutil.which(os.getenv("GILT", "gilt")) and shutil.which(os.getenv("GILT_Z3", "z3")),
        "requires gilt and Z3",
    )
    def test_frozen_queries_distinguish_vacuity_from_a_proof(self):
        seen = set()
        for row in checked_cases():
            goal, size, case = row["goal"], row["size"], row["case"]
            seen.add((goal, size, case))
            self.assertEqual(row["expected_admission"], "unsat" if case == "inadmissible" else "sat")
            self.assertEqual(row["expected_violation"], "sat" if case == "faulty" else "unsat")
            start, end = row["span"]
            expression = row["source"][start:end]
            self.assertEqual(expression, "forall j < i: a[j] == 1" if goal == "loop" else "a[probe] == 1")
            self.assertIn("(forall ((index Int))", row["violation_smt"])
        self.assertEqual(seen, {
            (goal, size, case)
            for goal in ("array", "loop")
            for size in (4, 64, 1024, 65536)
            for case in ("valid", "faulty", "inadmissible")
        })
