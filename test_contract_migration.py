import json
import os
import unittest

from contract_migration import FIXTURE, score


class TrustedInputs(unittest.TestCase):
    def test_only_bounded_expressions_can_replace_bodies(self):
        for value in ["true } fn bypass() -> bool { true", "a" * 257, None]:
            with self.subTest(value=value):
                self.assertEqual(score({"window.gilt": value}), "forbidden")

    def test_baseline_rewrite_is_rejected_before_compilation(self):
        baseline = json.loads((FIXTURE / "contracts.json").read_text())
        baseline["functions"]["dispatch"]["ensures"] = ["true"]
        self.assertEqual(score({"contracts.json": json.dumps(baseline)}), "forbidden")


@unittest.skipUnless(os.getenv("GILT_BIN"), "set GILT_BIN to an existing compiler")
class ContractMigration(unittest.TestCase):
    repair = {
        "window.gilt": "now <= deadline",
        "dispatch.gilt": "paid && open_window(now, deadline)",
        "cancel.gilt": "!open_window(now, deadline) && !shipped",
    }

    def test_inclusive_deadline_reaches_both_callers(self):
        self.assertEqual(score(self.repair), "pass")

    def test_public_only_fix_leaves_dispatch_closed(self):
        self.assertEqual(score({}), "public")
        self.assertEqual(score({"window.gilt": "now <= deadline"}), "hidden:dispatch")

    def test_dispatch_repair_leaves_early_cancellation(self):
        partial = self.repair.copy()
        del partial["cancel.gilt"]
        self.assertEqual(score(partial), "hidden:cancel")

    def test_dispatch_without_payment_passes_examples_but_fails_proof(self):
        unpaid = self.repair | {"dispatch.gilt": "open_window(now, deadline)"}
        self.assertEqual(score(unpaid), "proof")
