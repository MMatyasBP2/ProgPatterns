"""Tests for the states and the state transitions.

The most important one here is the TRANSITION MATRIX: in every state exactly
the permitted actions may run, and all the others must fail.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from library.domain.context import CirculationContext
from library.domain.enums import CirculationState, MediaType, MemberCategory
from library.domain.errors import IllegalTransitionError, PolicyViolationError
from library.domain.models import Item, Loan, Member
from library.domain.policies import policy_for
from library.domain.states import state_for

TODAY = date(2026, 11, 2)

#: state -> names of the actions permitted in it
EXPECTED_ALLOWED = {
    CirculationState.AVAILABLE: {"reserve", "borrow", "report_lost"},
    CirculationState.RESERVED: {"borrow", "cancel_reservation"},
    CirculationState.BORROWED: {"extend", "return_item", "report_lost", "mark_overdue"},
    CirculationState.OVERDUE: {"return_item", "report_lost"},
    CirculationState.LOST: set(),
}

ALL_ACTIONS = {
    "reserve",
    "cancel_reservation",
    "borrow",
    "extend",
    "return_item",
    "report_lost",
    "mark_overdue",
}


def make_member(member_id: int = 1, category=MemberCategory.ADULT) -> Member:
    return Member(id=member_id, name="Test Member", category=category)


def make_item(state: CirculationState, media_type=MediaType.BOOK, reserved_for=None) -> Item:
    return Item(
        id=1,
        title="Test Book",
        author="Test Author",
        media_type=media_type,
        state_code=state,
        reserved_for=reserved_for,
    )


def make_loan(days_ago: int = 0, extensions: int = 0, period: int = 21) -> Loan:
    borrowed = TODAY - timedelta(days=days_ago)
    return Loan(
        id=10,
        item_id=1,
        member_id=1,
        borrowed_on=borrowed,
        due_on=borrowed + timedelta(days=period),
        extensions=extensions,
    )


def make_context(item: Item, loan=None, member=None, today=TODAY) -> CirculationContext:
    return CirculationContext(
        item=item,
        policy=policy_for(item.media_type),
        today=today,
        actor=member or make_member(),
        active_loan=loan,
    )


def invoke(state, action: str, ctx: CirculationContext, member: Member) -> None:
    """Call an action by name (used by the matrix test)."""
    if action in ("reserve", "borrow"):
        getattr(state, action)(ctx, member)
    else:
        getattr(state, action)(ctx)


class TransitionMatrixTest(unittest.TestCase):
    """Checks every state / every action combination."""

    def test_forbidden_actions_fail_everywhere(self):
        member = make_member()
        for state_code, allowed in EXPECTED_ALLOWED.items():
            state = state_for(state_code)
            for action in sorted(ALL_ACTIONS - allowed):
                with self.subTest(state=state_code.code, action=action):
                    item = make_item(state_code, reserved_for=member.id)
                    ctx = make_context(item, loan=make_loan(days_ago=1), member=member)
                    with self.assertRaises(IllegalTransitionError):
                        invoke(state, action, ctx, member)

    def test_states_support_exactly_the_expected_actions(self):
        for state_code, allowed in EXPECTED_ALLOWED.items():
            with self.subTest(state=state_code.code):
                self.assertEqual(
                    allowed, set(state_for(state_code).allowed_actions)
                )

    def test_lost_is_a_terminal_state(self):
        self.assertEqual([], state_for(CirculationState.LOST).allowed_actions)


class AvailableStateTest(unittest.TestCase):
    def test_borrowing_opens_a_loan_and_transitions(self):
        item = make_item(CirculationState.AVAILABLE)
        ctx = make_context(item)
        state_for(item.state_code).borrow(ctx, make_member())

        self.assertIs(CirculationState.BORROWED, ctx.to_state)
        self.assertIsNotNone(ctx.opened_loan)
        self.assertEqual(TODAY + timedelta(days=21), ctx.opened_loan.due_on)

    def test_reservation_records_the_member(self):
        item = make_item(CirculationState.AVAILABLE)
        ctx = make_context(item)
        state_for(item.state_code).reserve(ctx, make_member(member_id=7))

        self.assertIs(CirculationState.RESERVED, ctx.to_state)
        self.assertEqual(7, item.reserved_for)

    def test_non_lendable_type_is_rejected(self):
        item = make_item(CirculationState.AVAILABLE, media_type=MediaType.MAGAZINE)
        ctx = make_context(item)
        with self.assertRaises(PolicyViolationError):
            state_for(item.state_code).borrow(ctx, make_member())


class ReservedStateTest(unittest.TestCase):
    def test_reserving_member_may_borrow(self):
        item = make_item(CirculationState.RESERVED, reserved_for=5)
        ctx = make_context(item)
        state_for(item.state_code).borrow(ctx, make_member(member_id=5))

        self.assertIs(CirculationState.BORROWED, ctx.to_state)
        self.assertIsNone(item.reserved_for)

    def test_other_member_may_not_borrow(self):
        item = make_item(CirculationState.RESERVED, reserved_for=5)
        ctx = make_context(item)
        with self.assertRaises(PolicyViolationError):
            state_for(item.state_code).borrow(ctx, make_member(member_id=9))

    def test_reservation_can_be_cancelled(self):
        item = make_item(CirculationState.RESERVED, reserved_for=5)
        ctx = make_context(item)
        state_for(item.state_code).cancel_reservation(ctx)

        self.assertIs(CirculationState.AVAILABLE, ctx.to_state)
        self.assertIsNone(item.reserved_for)


class BorrowedStateTest(unittest.TestCase):
    def test_extension_pushes_the_due_date(self):
        item = make_item(CirculationState.BORROWED)
        loan = make_loan()
        ctx = make_context(item, loan=loan)
        original_due = loan.due_on

        state_for(item.state_code).extend(ctx)

        self.assertEqual(original_due + timedelta(days=21), loan.due_on)
        self.assertEqual(1, loan.extensions)
        self.assertFalse(ctx.state_changed)  # the state does not change
        self.assertTrue(ctx.loan_changed)

    def test_extension_limit(self):
        item = make_item(CirculationState.BORROWED)
        ctx = make_context(item, loan=make_loan(extensions=2))  # book: max 2
        with self.assertRaises(PolicyViolationError):
            state_for(item.state_code).extend(ctx)

    def test_return_within_due_date_is_free(self):
        item = make_item(CirculationState.BORROWED)
        ctx = make_context(item, loan=make_loan())
        state_for(item.state_code).return_item(ctx)

        self.assertIs(CirculationState.AVAILABLE, ctx.to_state)
        self.assertEqual(0, ctx.charged_fee)

    def test_marking_overdue_only_after_due_date(self):
        item = make_item(CirculationState.BORROWED)
        ctx = make_context(item, loan=make_loan())  # not due yet
        with self.assertRaises(IllegalTransitionError):
            state_for(item.state_code).mark_overdue(ctx)

    def test_marking_overdue_after_due_date(self):
        item = make_item(CirculationState.BORROWED)
        ctx = make_context(item, loan=make_loan(days_ago=30))
        state_for(item.state_code).mark_overdue(ctx)
        self.assertIs(CirculationState.OVERDUE, ctx.to_state)


class OverdueStateTest(unittest.TestCase):
    def test_overdue_loan_cannot_be_extended(self):
        """The key example of the project: OverdueState has no extend()."""
        item = make_item(CirculationState.OVERDUE)
        ctx = make_context(item, loan=make_loan(days_ago=30))
        with self.assertRaises(IllegalTransitionError):
            state_for(item.state_code).extend(ctx)

    def test_return_with_late_fee(self):
        item = make_item(CirculationState.OVERDUE)
        loan = make_loan(days_ago=33)  # due date passed 12 days ago
        ctx = make_context(item, loan=loan)
        state_for(item.state_code).return_item(ctx)

        self.assertEqual(12, loan.days_late(TODAY))
        self.assertEqual(600, ctx.charged_fee)  # 12 x 50, adult member
        self.assertIs(CirculationState.AVAILABLE, ctx.to_state)

    def test_student_discount(self):
        item = make_item(CirculationState.OVERDUE)
        ctx = make_context(
            item,
            loan=make_loan(days_ago=33),
            member=make_member(category=MemberCategory.STUDENT),
        )
        state_for(item.state_code).return_item(ctx)
        self.assertEqual(300, ctx.charged_fee)  # half of 600

    def test_dvd_cap_and_discount_together(self):
        item = make_item(CirculationState.OVERDUE, media_type=MediaType.DVD)
        loan = make_loan(days_ago=40, period=7)  # 33 days late
        ctx = make_context(
            item, loan=loan, member=make_member(category=MemberCategory.SENIOR)
        )
        state_for(item.state_code).return_item(ctx)

        # 33 x 200 = 6600 -> cap 3000 -> senior x0.75 = 2250
        self.assertEqual(2250, ctx.charged_fee)


class LostStateTest(unittest.TestCase):
    def test_loss_closes_the_loan_with_replacement_fee(self):
        item = make_item(CirculationState.BORROWED)
        ctx = make_context(item, loan=make_loan())
        state_for(item.state_code).report_lost(ctx)

        self.assertIs(CirculationState.LOST, ctx.to_state)
        self.assertEqual(5000, ctx.charged_fee)  # BookPolicy.replacement_fee

    def test_no_way_out_of_the_terminal_state(self):
        item = make_item(CirculationState.LOST)
        ctx = make_context(item)
        for action in sorted(ALL_ACTIONS):
            with self.subTest(action=action):
                with self.assertRaises(IllegalTransitionError):
                    invoke(state_for(item.state_code), action, ctx, make_member())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
