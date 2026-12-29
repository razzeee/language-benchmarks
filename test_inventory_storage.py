import unittest

import inventory_storage as inventory


class InventoryStorageTest(unittest.TestCase):
    def test_retained_slots_after_removal(self):
        requests = [("add", 10, 0), ("add", 2, 255), ("remove", 2, 0)]
        reports = ["added 1 10:0", "added 2 2:255 10:0", "removed 2 10:0"]
        self.assertEqual(
            inventory.compare(requests, reports),
            {"map_bytes": [9, 18, 18], "fixed_bytes": 27},
        )

    def test_rejection_must_preserve_every_entry_and_order(self):
        requests = [("add", 10, 0), ("add", 2, 255), ("increase", 2, 1)]
        reports = ["added 1 10:0", "added 2 2:255 10:0"]
        for bad in [
            "overflow 2 2:255 10:1",
            "overflow 2 10:0 2:255",
            "overflow 1 2:255 10:0",
            "adjusted 2 2:255 10:0",
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                inventory.compare(requests, reports + [bad])
        with self.assertRaises(ValueError):
            inventory.compare(requests, reports)
