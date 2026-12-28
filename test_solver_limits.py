import sys
import unittest

from solver_limits import compare, session


class SolverLimits(unittest.TestCase):
    def test_paired_disagreement_and_lost_session_remain_visible(self):
        row = dict(goal="array", size=4, case="valid", expected_admission="sat",
                   expected_violation="unsat", admission_smt="(set-logic ALL)\n(assert true)\n(check-sat)\n",
                   violation_smt="(set-logic ALL)\n(assert false)\n(check-sat)\n")
        commands = {
            "z3": [sys.executable, "-c", """
import sys
for line in sys.stdin:
    if line.startswith('(check-sat'): print('sat', flush=True)
    if line.startswith('(echo'): print('done', flush=True)
"""],
            "cvc5": [sys.executable, "-c", "print('unsat')"],
        }
        report = compare([row], commands)
        fresh, paired = report["cases"]
        self.assertEqual(fresh["disagreements"], ["admission", "violation"])
        self.assertEqual(paired["order"], ["cvc5", "z3"])
        self.assertEqual(paired["cvc5"]["violation"]["outcome"], "session_lost")
        self.assertEqual(paired["z3"]["violation"]["outcome"], "sat")
        self.assertEqual(report["first_failure"]["paired"]["z3"]["array/valid/violation"], 4)

    def test_incomplete_replies_are_never_answers(self):
        for program, outcome in [
            ("import time; time.sleep(3)", "timeout"),
            ("print('unsat\\nsat')", "malformed"),
            ("print('unknown')", "unknown"),
            ("bytearray(256 * 1024**2)", "resource_failure"),
        ]:
            with self.subTest(outcome=outcome):
                result, = session([sys.executable, "-c", program], ["(check-sat)\n"])
                self.assertEqual(result["outcome"], outcome)
                self.assertGreater(result["elapsed_ms"], 0)
                self.assertGreater(result["peak_kib"], 0)
