import json
from pathlib import Path
import unittest

from report import load_results, report
from compiler_decision import sections
from dashboard import build


RESULTS = Path(__file__).parent / "results"


class CompilerDecision(unittest.TestCase):
    def test_incomplete_or_unrelated_solver_evidence(self):
        for change in ("empty", "truncated", "swapped", "fault", "exit", "status", "expression"):
            with self.subTest(change=change):
                data = json.loads((RESULTS / "compiler.json").read_text())
                control = data["isolation"]
                after = control["after-repeat"]
                rows = after["results"]
                if change == "empty":
                    rows.clear()
                elif change == "truncated":
                    rows.pop()
                elif change == "swapped":
                    rows[0], rows[1] = rows[1], rows[0]
                elif change == "fault":
                    rows[-1]["diagnostic"]["message"] = "unrelated error"
                elif change == "exit":
                    after["exit"] = 1
                elif change == "status":
                    rows[1]["status"] = "verified"
                else:
                    for label in ("before-repeat", "restored-isolation"):
                        control[label]["results"][-1]["diagnostic"]["start"] += 1
                with self.assertRaises(ValueError):
                    list(sections(data))

    def test_recommendation_uses_recorded_rounds(self):
        text = "\n".join(report(*load_results(RESULTS)))
        self.assertIn("Keep C as the default", text[:2000])
        self.assertIn("| scalar | C | 2 | 129.438 | 0.636 | 0.374 |", text[:3000])

    def test_incompatible_routes_stop_publication(self):
        for field, value in (("scope", "standalone"), ("workload", "transfer"),
                             ("revision", "other"), ("method", "warm")):
            with self.subTest(field=field):
                data = json.loads((RESULTS / "compiler.json").read_text())
                data["backends"]["workloads"][0]["routes"][1][field] = value
                with self.assertRaises(ValueError):
                    list(sections(data))

    def test_edit_scope_cannot_be_substituted(self):
        data = json.loads((RESULTS / "compiler.json").read_text())
        data["timing"]["samples"][0]["scope"] = "verify"
        with self.assertRaises(ValueError):
            list(sections(data))

    def test_offline_tables(self):
        page = build(RESULTS)
        self.assertIn('href="#compiler"', page.split('<div class="tools">')[1].split("</div>")[0])
        decision = page.split('id="compiler"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(decision.count("<table"), 4)
        self.assertEqual(decision.count(">unsupported<"), 5)
        for value in ("1,697.471", "204.284", "1579", "x = 255", "871d064"):
            self.assertIn(value, decision)
