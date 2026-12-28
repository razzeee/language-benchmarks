import os
import unittest

from stale_result import score


class TrustedInputs(unittest.TestCase):
    def test_only_callback_guard_choices_are_editable(self):
        for patch in ({"contracts.json": "always"}, {"hidden.json": []},
                      {"success": "true"}, {"failure": None}, []):
            with self.subTest(patch=patch):
                self.assertEqual(score(patch), "forbidden")


@unittest.skipUnless(os.getenv("GILT_WEB"), "set GILT_WEB to an existing compiler")
class StaleResult(unittest.TestCase):
    def test_only_the_current_request_can_publish(self):
        self.assertEqual(score({}), "public")
        self.assertEqual(score({"success": "accepted", "failure": "accepted"}), "pass")

    def test_fixing_only_cancelled_errors_allows_a_late_success(self):
        self.assertEqual(score({"failure": "accepted"}), "hidden:late-success")

    def test_activity_alone_allows_stale_callbacks_during_a_new_request(self):
        for kind in ("success", "failure"):
            patch = {"success": "accepted", "failure": "accepted", kind: "active"}
            with self.subTest(kind=kind):
                self.assertEqual(score(patch), "hidden:pending")

    def test_ticket_match_alone_publishes_cancelled_success(self):
        patch = {"success": "current", "failure": "accepted"}
        self.assertEqual(score(patch), "hidden:cancel")
