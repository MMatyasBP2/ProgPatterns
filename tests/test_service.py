"""End-to-end tests against a real (in-memory) database.

This is where it is decided whether the layers work together: the rules, the
state transitions, persistence and the notifications.
"""

from __future__ import annotations

import unittest
from datetime import date

from library import container
from library.domain.enums import CirculationState
from library.domain.errors import IllegalTransitionError, PolicyViolationError
from library.persistence import database

DAY_START = date(2026, 11, 2)
DAY_CLOSING = date(2026, 12, 5)

# Ids from the demo seed data
BOOK_LOTR = 1
BOOK_AUSTEN = 2
DVD_MATRIX = 4
MAGAZINE = 6

STUDENT = 1
ADULT = 2
SENIOR = 3


class ServiceTestCase(unittest.TestCase):
    def setUp(self):
        self.connection = database.connect(":memory:")
        database.init_schema(self.connection)
        database.seed_demo_data(self.connection)

        self.notifications = []
        self.wiring = container.build(
            self.connection, notifier=self.notifications.append
        )
        self.service = self.wiring.service
        self.repository = self.wiring.repository

    def tearDown(self):
        self.connection.close()

    def state_of(self, item_id: int) -> CirculationState:
        return self.repository.get_item(item_id).state_code

    def counter(self, name: str) -> int:
        return dict(self.repository.counters()).get(name, 0)


class BorrowReturnTest(ServiceTestCase):
    def test_loan_is_persisted_with_the_due_date_from_the_rules(self):
        event = self.service.borrow(DVD_MATRIX, ADULT, DAY_START)

        self.assertIs(CirculationState.BORROWED, self.state_of(DVD_MATRIX))
        loan = self.repository.find_active_loan(DVD_MATRIX)
        self.assertIsNotNone(loan)
        self.assertEqual(date(2026, 11, 9), loan.due_on)  # DVD: 7 days
        self.assertEqual("borrow", event.action)

    def test_a_book_has_a_longer_loan_period(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        loan = self.repository.find_active_loan(BOOK_LOTR)
        self.assertEqual(date(2026, 11, 23), loan.due_on)  # book: 21 days

    def test_a_magazine_cannot_be_borrowed(self):
        with self.assertRaises(PolicyViolationError):
            self.service.borrow(MAGAZINE, STUDENT, DAY_START)

    def test_an_item_on_loan_cannot_be_borrowed_again(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        with self.assertRaises(IllegalTransitionError):
            self.service.borrow(BOOK_LOTR, ADULT, DAY_START)

    def test_return_within_the_due_date_is_free(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        event = self.service.return_item(BOOK_LOTR, date(2026, 11, 10))

        self.assertEqual(0, event.fee)
        self.assertIs(CirculationState.AVAILABLE, self.state_of(BOOK_LOTR))
        self.assertIsNone(self.repository.find_active_loan(BOOK_LOTR))


class OverdueTest(ServiceTestCase):
    def test_end_of_day_marks_the_loan_overdue(self):
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        events = self.service.check_overdue(DAY_CLOSING)

        self.assertEqual(1, len(events))
        self.assertIs(CirculationState.OVERDUE, self.state_of(DVD_MATRIX))

    def test_end_of_day_leaves_loans_within_the_due_date_alone(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        events = self.service.check_overdue(date(2026, 11, 10))
        self.assertEqual([], events)

    def test_running_end_of_day_twice_does_not_duplicate(self):
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        self.service.check_overdue(DAY_CLOSING)
        self.assertEqual([], self.service.check_overdue(DAY_CLOSING))

    def test_overdue_loan_cannot_be_extended(self):
        """An overdue loan can only be returned, never extended."""
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        self.service.check_overdue(DAY_CLOSING)

        with self.assertRaises(IllegalTransitionError):
            self.service.extend(DVD_MATRIX, DAY_CLOSING)

    def test_dvd_late_fee_is_capped(self):
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)  # due: 11-09
        self.service.check_overdue(DAY_CLOSING)
        event = self.service.return_item(DVD_MATRIX, DAY_CLOSING)

        # 26 days x 200 = 5200 -> cap 3000, adult member -> 3000
        self.assertEqual(3000, event.fee)

    def test_book_late_fee_with_the_student_discount(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)  # due: 11-23
        self.service.check_overdue(DAY_CLOSING)
        event = self.service.return_item(BOOK_LOTR, DAY_CLOSING)

        # 12 days x 50 = 600, student x0.5 -> 300
        self.assertEqual(300, event.fee)


class ExtensionTest(ServiceTestCase):
    def test_extension_pushes_the_due_date(self):
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        self.service.extend(DVD_MATRIX, DAY_START)

        loan = self.repository.find_active_loan(DVD_MATRIX)
        self.assertEqual(date(2026, 11, 16), loan.due_on)
        self.assertEqual(1, loan.extensions)

    def test_a_dvd_can_be_extended_only_once(self):
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        self.service.extend(DVD_MATRIX, DAY_START)
        with self.assertRaises(PolicyViolationError):
            self.service.extend(DVD_MATRIX, DAY_START)

    def test_a_book_can_be_extended_twice(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        self.service.extend(BOOK_LOTR, DAY_START)
        self.service.extend(BOOK_LOTR, DAY_START)
        with self.assertRaises(PolicyViolationError):
            self.service.extend(BOOK_LOTR, DAY_START)


class ReservationTest(ServiceTestCase):
    def test_only_the_reserving_member_may_pick_it_up(self):
        self.service.reserve(BOOK_AUSTEN, ADULT, DAY_START)
        self.assertIs(CirculationState.RESERVED, self.state_of(BOOK_AUSTEN))

        with self.assertRaises(PolicyViolationError):
            self.service.borrow(BOOK_AUSTEN, STUDENT, DAY_START)

        self.service.borrow(BOOK_AUSTEN, ADULT, DAY_START)
        self.assertIs(CirculationState.BORROWED, self.state_of(BOOK_AUSTEN))

    def test_a_reservation_can_be_cancelled(self):
        self.service.reserve(BOOK_AUSTEN, ADULT, DAY_START)
        self.service.cancel_reservation(BOOK_AUSTEN, DAY_START)

        item = self.repository.get_item(BOOK_AUSTEN)
        self.assertIs(CirculationState.AVAILABLE, item.state_code)
        self.assertIsNone(item.reserved_for)


class LostTest(ServiceTestCase):
    def test_loss_closes_the_loan_with_a_replacement_fee(self):
        self.service.borrow(BOOK_LOTR, SENIOR, DAY_START)
        event = self.service.report_lost(BOOK_LOTR, DAY_START)

        self.assertEqual(5000, event.fee)  # replacement fee, no discount
        self.assertIs(CirculationState.LOST, self.state_of(BOOK_LOTR))
        self.assertIsNone(self.repository.find_active_loan(BOOK_LOTR))

    def test_a_lost_item_is_in_a_terminal_state(self):
        self.service.report_lost(BOOK_LOTR, DAY_START)  # stock loss from the shelf
        with self.assertRaises(IllegalTransitionError):
            self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        with self.assertRaises(IllegalTransitionError):
            self.service.reserve(BOOK_LOTR, STUDENT, DAY_START)


class ObserverIntegrationTest(ServiceTestCase):
    def test_every_action_lands_in_the_audit_log(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        self.service.extend(BOOK_LOTR, DAY_START)
        self.service.return_item(BOOK_LOTR, DAY_START)

        rows = self.repository.list_log(limit=10)
        self.assertEqual(3, len(rows))
        self.assertEqual(
            ["return", "extend", "borrow"], [row["action"] for row in rows]
        )

    def test_statistics_are_updated(self):
        self.service.borrow(BOOK_LOTR, STUDENT, DAY_START)
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        self.service.check_overdue(DAY_CLOSING)
        self.service.return_item(DVD_MATRIX, DAY_CLOSING)

        self.assertEqual(2, self.counter("loans"))
        self.assertEqual(1, self.counter("returns"))
        self.assertEqual(2, self.counter("overdue loans"))
        self.assertEqual(3000, self.counter("fees collected (credits)"))

    def test_notifications_only_when_there_is_a_reason(self):
        self.service.borrow(DVD_MATRIX, ADULT, DAY_START)
        self.assertEqual([], self.notifications)

        self.service.check_overdue(DAY_CLOSING)
        self.assertTrue(any("overdue" in m for m in self.notifications))

    def test_lending_works_without_any_subscribers(self):
        """Lending is correct without logging, notifications or statistics."""
        wiring = container.build(self.connection, with_observers=False)
        wiring.service.borrow(BOOK_LOTR, STUDENT, DAY_START)

        self.assertIs(CirculationState.BORROWED, self.state_of(BOOK_LOTR))
        self.assertEqual(0, len(self.repository.list_log()))


class TransactionTest(ServiceTestCase):
    def test_a_rejected_action_writes_nothing(self):
        with self.assertRaises(PolicyViolationError):
            self.service.borrow(MAGAZINE, STUDENT, DAY_START)

        self.assertIs(CirculationState.AVAILABLE, self.state_of(MAGAZINE))
        self.assertEqual(0, len(self.repository.list_log()))
        self.assertEqual([], self.repository.list_loans())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
