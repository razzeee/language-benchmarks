import json
from pathlib import Path
import unittest

from report import load_results, report
from compiler_decision import sections
from dashboard import build


RESULTS = Path(__file__).parent / "results"


class CompilerDecision(unittest.TestCase):
    def test_paired_evidence_and_methods_are_required(self):
        data = json.loads((RESULTS / "compiler.json").read_text())
        candidate = data["candidate"]
        for obj, key, value in (
                (candidate["memory"], "workspace", []), (candidate["disk"], "recovery", []),
                (candidate["timing"]["samples"][0], "profile", {}),
                (data["timing"]["samples"][0], "profile", candidate["timing"]["samples"][0]["profile"]),
                (data["fresh"], "steady", data["backends"]["steady"]),
                (data["large"], "rows", data["large"]["rows"][:-1]),
                (data["original_sha256"], "after-repeat.json", "other")):
            with self.subTest(key=key):
                old = obj[key]
                obj[key] = value
                with self.assertRaises(ValueError):
                    list(sections(data))
                obj[key] = old

    def test_incompatible_protocols_stop_publication(self):
        data = json.loads((RESULTS / "compiler.json").read_text())
        timing = data["timing"]
        rows = timing["samples"]
        memory, disk = data["memory"], data["disk"]
        matrix = data["backends"]
        for obj, key, value in (
                (timing, "native_cache_bytes", 0), (timing, "proof_cache_bytes", 0),
                (rows[0], "wall_ns", 0), (rows[0], "cpu_ns", 0),
                (rows[0], "method", "profile"), (rows[0], "revision", "other"),
                (rows[0], "source_sha256", rows[2]["source_sha256"]),
                (timing, "warmups", timing["warmups"][:-1]),
                (disk, "interval_ms", 5), (disk["rows"][0]["proof"], "budget_bytes", 32),
                (disk["rows"], 14, disk["rows"][0]),
                (memory, "idle_ms", 1), (memory, "cycles", 1),
                (memory["commands"], -1, memory["commands"][8]),
                (memory["workspace"], -1, memory["workspace"][0]),
                (matrix, "order", "forward"), (matrix, "cache_bytes_per_kind", 0),
                (matrix["workloads"][0]["routes"][0]["warmup"], "startup_ns", 0),
                (data, "revision", "other")):
            with self.subTest(key=key):
                present = isinstance(obj, list) or key in obj
                old = obj[key] if present else None
                obj[key] = value
                with self.assertRaises(ValueError):
                    list(sections(data))
                if present:
                    obj[key] = old
                else:
                    del obj[key]
        for row in rows:
            row["phase"] = {"leaf": "fan-out", "fan-out": "leaf"}.get(row["phase"], row["phase"])
        with self.assertRaises(ValueError):
            list(sections(data))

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
        self.assertIn("| scalar | C | 2 | 126.256 | 0.687 | 0.572 |", text[:3000])
        self.assertIn("| scalar | C | 2 | 129.438 | 0.636 | 0.374 |", text)
        self.assertIn("| 5000 | timeout | unsupported | timeout |", text)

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
        self.assertEqual(decision.count("<table"), 7)
        self.assertEqual(decision.count(">unsupported<"), 12)
        self.assertIn('id="native-run"', decision)
        self.assertIn('id="native-case"', decision)
        self.assertEqual(decision.count('data-native-run='), 4)
        for value in ("1,697.471", "204.284", "1579", "x = 255", "871d064"):
            self.assertIn(value, decision)
