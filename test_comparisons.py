import json
import tempfile
import unittest
from pathlib import Path

from dashboard import build
from report import load_results, report

RESULTS = Path(__file__).with_name("results")


class Comparisons(unittest.TestCase):
    def editable(self, name):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for path in RESULTS.glob("*.json"):
            if path.name != name:
                (root / path.name).symlink_to(path)
        data = json.loads((RESULTS / name).read_text())

        def regenerate():
            (root / name).write_text(json.dumps(data))
            return "\n".join(report(*load_results(root)))

        return root, data, regenerate

    def test_missing_search_tool_does_not_hide_the_workload(self):
        args = load_results(RESULTS)
        task, group = next(iter(args[0]["search"]["groups"].items()))
        group["rows"]["bgrep"] = {"status": "missing-tool"}
        lines = list(report(*args))
        self.assertIn(f"{task}: bgrep excluded (missing-tool).", lines)
        self.assertFalse(any(line.startswith(f"| {task} | bgrep |") for line in lines))

    def test_tagged_mismatch_cannot_publish_a_batch(self):
        _, data, regenerate = self.editable("tagged-replay.json")
        route = data["routes"]["web"]
        rows = route["rows"]
        rows["result/escaping"]["status"] = "failed"
        del rows["scalar/immediate"]["status"]
        del rows["option/immediate"]["input_sha256"]
        rows["option/escaping"]["output_sha256"] = "0" * 64
        rows["unknown"] = rows.pop("result/immediate")
        del data["routes"]["native"]["status"]
        text = regenerate()
        self.assertIn("web result/escaping: failed", text)
        self.assertIn("| web | scalar/escaping |", text)
        for name in ("result/escaping", "scalar/immediate", "option/immediate", "option/escaping", "unknown"):
            self.assertNotIn(f"| web | {name} |", text)
        self.assertNotIn("| native | scalar/immediate |", text)

    def test_unavailable_profile_cannot_report_zero_bytes(self):
        _, data, regenerate = self.editable("tagged-replay.json")
        row = data["routes"]["web"]["rows"]["scalar/immediate"]
        row["allocation"] = {"status": "unavailable", "bytes": 0}
        line = next(line for line in regenerate().splitlines()
                    if line.startswith("| web | scalar/immediate |"))
        self.assertTrue(line.endswith("| unavailable |"), line)

    def test_tagged_startup_requires_alternating_rounds(self):
        _, data, regenerate = self.editable("tagged-replay.json")
        for order in ([], [["native", "web", "wasm"]] * data["rounds"]):
            with self.subTest(order=order):
                data["startup_order"] = order
                text = regenerate()
                self.assertNotIn("| web | scalar/immediate |", text)
                self.assertIn("invalid startup order", text)

    def test_paired_tagged_batches_compare_the_same_use(self):
        _, data, regenerate = self.editable("tagged-replay.json")
        rows = data["routes"]["native"]["rows"]
        rows["scalar/escaping"]["steady_ns"] = [10, 20, 30, 40, 50, 60]
        rows["option/escaping"]["steady_ns"] = [20, 20, 60, 120, 100, 240]
        self.assertIn("| native | option/escaping | 1152 | 6 | 80.0 | 2.000 | 1.000 to 4.000 |", regenerate())

    def test_dashboard_separates_catalog_and_local_checks(self):
        page = build(RESULTS)
        self.assertIn('id="study"', page)
        self.assertIn('id="study-filter"', page)
        self.assertIn("<td>csv</td><td>yes</td><td>none</td>", page)
        self.assertIn('<tr data-filter="No local parity"><td>csv</td>', page)
        self.assertIn('<tr data-filter="Local parity"><td>json</td>', page)
        self.assertIn('<tr data-filter="web"><td>web</td><td>scalar/immediate</td>', page)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        catalog = json.loads(data)[0]["catalog"]
        docs = [doc for version in catalog["versions"].values() for doc in version]
        self.assertEqual(len(docs), 1034)
        self.assertTrue(any(doc["excluded"] for doc in docs))
        for doc in docs:
            if not (doc["checked"] and doc["parity"]):
                self.assertEqual(doc["arms"], [])
            self.assertFalse(any(a["disqualified"] for a in doc["arms"]))

    def test_local_pairs_require_the_same_validated_work(self):
        root, data, regenerate = self.editable("csv.json")
        self.assertIn("12.166 | 11.184 to 12.846", regenerate())
        self.assertIn("11.411 | 10.245 to 12.637", regenerate())
        data["rows"]["python"]["input_rows"] = 30001
        text = regenerate()
        self.assertIn("python: mismatched input_rows", text)
        self.assertNotIn("12.166 | 11.184 to 12.846", text)
        data["rows"]["python"] = {"status": "missing-tool"}
        self.assertIn("python: missing-tool", regenerate())
        self.assertIn("python: missing-tool", build(root))

    def test_csv_replay_compares_binary_hashes(self):
        _, data, regenerate = self.editable("csv-replay.json")
        self.assertIn("different gilt binary", regenerate())
        data.update(json.loads((RESULTS / "csv.json").read_text()))
        self.assertNotIn("different gilt binary", regenerate())

    def test_tagged_and_skipped_work(self):
        text = "\n".join(report(*load_results(RESULTS)))
        self.assertNotIn("native | scalar/immediate | 1152 | 2 | 2150", text)
        self.assertIn("no validated calls", text)
        self.assertIn("No native allocation counter", text)
        self.assertIn("row budget is 1000000", text)
        self.assertIn("| 70000 | 10 |", text)
        self.assertIn("| csv | yes | none |", text)

    def test_scanner_checks_each_event_against_the_fixture(self):
        _, data, regenerate = self.editable("scanner.json")
        case = next(c for c in data["cases"] if c["name"] == "comment")
        case["rust"]["events"][0] = [0, 7, 1]
        case["rust"]["status"] = "mismatch"
        self.assertIn("Scanner: pure comment | mismatch", regenerate())
        case["rust"]["status"] = "pass"
        case["installed"]["events"] = case["expected"] = case["rust"]["events"]
        self.assertIn("Scanner: pure comment | mismatch", regenerate())

    def test_solver_failures_and_missing_receipts(self):
        lines = list(report(*load_results(RESULTS)))
        self.assertIn("| arrays-exp | fresh | z3 | 48 | 46 | timeout: 2 | 1024 |", lines)
        self.assertIn("| arrays-exp | fresh | cvc5 | 48 | 35 | timeout: 11, unknown: 2 | 1024 |", lines)
        self.assertTrue(any("process_failure" in line for line in lines))
        self.assertTrue(any("Scanner: web suffix | pass" in line for line in lines))
        self.assertTrue(any("Model replay: cvc5 weak | insufficient-contract" in line for line in lines))
        for name in ("scanner", "models"):
            data = json.loads((RESULTS / f"{name}.json").read_text())
            for tool in data["tools"].values():
                self.assertIn(tool["sha256"], "\n".join(lines))
        root, _, _ = self.editable("scanner.json")
        self.assertIn("No scanner.json receipt", build(root))
