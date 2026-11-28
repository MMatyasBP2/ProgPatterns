"""Tests for the circulation rules: does each media type really run a
different calculation?"""

from __future__ import annotations

import unittest

from library.domain.enums import MediaType
from library.domain.policies import (
    BookPolicy,
    CirculationPolicy,
    DvdPolicy,
    MagazinePolicy,
    all_policies,
    policy_for,
)


class PolicySelectionTest(unittest.TestCase):
    def test_every_media_type_has_a_policy(self):
        for media_type in MediaType:
            self.assertIsInstance(policy_for(media_type), CirculationPolicy)

    def test_media_type_selects_the_right_implementation(self):
        self.assertIsInstance(policy_for(MediaType.BOOK), BookPolicy)
        self.assertIsInstance(policy_for(MediaType.DVD), DvdPolicy)
        self.assertIsInstance(policy_for(MediaType.MAGAZINE), MagazinePolicy)

    def test_three_distinct_implementations_exist(self):
        # Each media type has its own rule set.
        implementations = {type(policy) for policy in all_policies().values()}
        self.assertEqual(3, len(implementations))


class BookPolicyTest(unittest.TestCase):
    def setUp(self):
        self.policy = BookPolicy()

    def test_parameters(self):
        self.assertTrue(self.policy.lendable)
        self.assertEqual(21, self.policy.loan_period_days)
        self.assertEqual(2, self.policy.max_extensions)

    def test_linear_fee(self):
        self.assertEqual(0, self.policy.late_fee(0))
        self.assertEqual(50, self.policy.late_fee(1))
        self.assertEqual(600, self.policy.late_fee(12))

    def test_no_upper_limit(self):
        self.assertEqual(5000, self.policy.late_fee(100))

    def test_negative_lateness_yields_no_fee(self):
        self.assertEqual(0, self.policy.late_fee(-3))


class DvdPolicyTest(unittest.TestCase):
    def setUp(self):
        self.policy = DvdPolicy()

    def test_parameters(self):
        self.assertEqual(7, self.policy.loan_period_days)
        self.assertEqual(1, self.policy.max_extensions)

    def test_daily_rate_below_the_cap(self):
        self.assertEqual(1000, self.policy.late_fee(5))

    def test_cap_applies(self):
        # 19 days x 200 = 3800, but the cap is 3000.
        self.assertEqual(3000, self.policy.late_fee(19))
        self.assertEqual(3000, self.policy.late_fee(500))

    def test_more_expensive_than_a_book(self):
        self.assertGreater(DvdPolicy().late_fee(5), BookPolicy().late_fee(5))


class MagazinePolicyTest(unittest.TestCase):
    def test_not_lendable(self):
        self.assertFalse(MagazinePolicy().lendable)

    def test_no_fee_can_arise(self):
        self.assertEqual(0, MagazinePolicy().late_fee(30))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
