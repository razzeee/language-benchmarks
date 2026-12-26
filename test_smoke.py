import copy
import unittest

from smoke import LANGUAGES, validate
from workloads import corpus, digest


class Smoke(unittest.TestCase):
    def test_require_complete_parity(self):
        inputs, answers = corpus()
        suite = {
            "task": "publish", "rounds": 3, "input_rows": 131072,
            "input_sha256": digest(inputs), "output_sha256": digest(answers),
            "tools": {"gilt": "expected"}, "order": [LANGUAGES] * 3,
            "rows": {name: {"status": "matched", "samples": [{}, {}, {}]} for name in LANGUAGES},
        }
        validate({"suites": [suite]}, "expected")
        for mutate in (
            lambda s: s["tools"].update(gilt="stale"),
            lambda s: s.update(input_rows=131071),
            lambda s: s.update(output_sha256="changed"),
            lambda s: s["rows"].pop("rust"),
            lambda s: s["rows"]["blood"].update(status="missing-tool", missing=["blood"]),
            lambda s: s["rows"]["gilt"].update(status="error"),
            lambda s: s["rows"]["c"]["samples"].pop(),
            lambda s: s["order"].pop(),
        ):
            modified = copy.deepcopy(suite)
            mutate(modified)
            with self.assertRaises(ValueError):
                validate({"suites": [modified]}, "expected")
