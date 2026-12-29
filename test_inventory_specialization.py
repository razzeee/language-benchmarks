import unittest

from inventory_specialization import check_lookup, specialization_count


class InventorySpecializationTest(unittest.TestCase):
    def test_require_the_expected_number_of_distinct_instances(self):
        profile = {"measurements": {"counters": {"parse.specializations": 6}}}
        self.assertEqual(specialization_count(profile, 6), 6)
        with self.assertRaises(ValueError):
            specialization_count(profile, 4)
        with self.assertRaises(KeyError):
            specialization_count({"measurements": {"counters": {}}}, 0)

    def test_missing_is_distinct_from_zero_and_padding_is_zero(self):
        check_lookup(1, 0, 1, (0, 0))
        check_lookup(1, 0, 2, (1, 0))
        check_lookup(2, 300, 2, (0, 300))
        for result in [(0, 0), (1, 300), (2, 0)]:
            with self.assertRaises(ValueError):
                check_lookup(2, 300, 1, result)
