import json
import tempfile
import unittest
from pathlib import Path

from dashboard import build
from report import load_results, report

RESULTS = Path(__file__).with_name("results")


class Comparisons(unittest.TestCase):
    def test_missing_search_tool_does_not_hide_the_workload(self):
        args = load_results(RESULTS)
        task, group = next(iter(args[0]["search"]["groups"].items()))
        group["rows"]["bgrep"] = {"status": "missing-tool"}
        lines = list(report(*args))
        self.assertIn(f"{task}: bgrep excluded (missing-tool).", lines)
        self.assertFalse(any(line.startswith(f"| {task} | bgrep |") for line in lines))

    def test_tagged_mismatch_cannot_publish_a_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in RESULTS.glob("*.json"):
                if path.name != "tagged.json":
                    (root / path.name).symlink_to(path)
            data = json.loads((RESULTS / "tagged.json").read_text())
            data["routes"]["web"]["rows"]["result/escaping"]["status"] = "failed"
            (root / "tagged.json").write_text(json.dumps(data))
            text = "\n".join(report(*load_results(root)))
            self.assertIn("web result/escaping: failed", text)
            self.assertNotIn("| web | result/escaping |", text)

    def test_dashboard_separates_catalog_and_local_checks(self):
        page = build(RESULTS)
        self.assertIn('id="study"', page)
        self.assertIn('id="study-filter"', page)
        self.assertIn("<td>csv</td><td>yes</td><td>none</td>", page)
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
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in RESULTS.glob("*.json"):
                if path.name != "csv.json":
                    (root / path.name).symlink_to(path)
            data = json.loads((RESULTS / "csv.json").read_text())

            def regenerate():
                (root / "csv.json").write_text(json.dumps(data))
                return "\n".join(report(*load_results(root)))

            self.assertIn("12.166 | 11.184 to 12.846", regenerate())
            self.assertIn("11.411 | 10.245 to 12.637", regenerate())
            data["rows"]["python"]["input_rows"] = 30001
            text = regenerate()
            self.assertIn("python: mismatched input_rows", text)
            self.assertNotIn("12.166 | 11.184 to 12.846", text)
            data["rows"]["python"] = {"status": "missing-tool"}
            self.assertIn("python: missing-tool", regenerate())
            self.assertIn("python: missing-tool", build(root))

    def test_tagged_and_skipped_work(self):
        text = "\n".join(report(*load_results(RESULTS)))
        self.assertIn("native | scalar/immediate | 1152 | 2 | 2150", text)
        self.assertIn("No native allocation counter", text)
        self.assertIn("row budget is 1000000", text)
        self.assertIn("| csv | yes | none |", text)

    def test_solver_failures_and_missing_receipts(self):
        lines = list(report(*load_results(RESULTS)))
        self.assertIn("| arrays-exp | fresh | z3 | 48 | 46 | timeout: 2 | 1024 |", lines)
        self.assertIn("| arrays-exp | fresh | cvc5 | 48 | 35 | timeout: 11, unknown: 2 | 1024 |", lines)
        self.assertTrue(any("process_failure" in line for line in lines))
        self.assertTrue(any("Scanner" in line and "unavailable" in line for line in lines))
