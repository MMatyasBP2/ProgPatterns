"""Tests for event dispatch: subscribing, unsubscribing, fault tolerance."""

from __future__ import annotations

import unittest
from datetime import date

from library.application.events import (
    CirculationEvent,
    CirculationEventPublisher,
    CirculationObserver,
)
from library.application.observers import NotificationObserver
from library.domain.enums import CirculationState, MediaType, MemberCategory
from library.domain.models import Item, Loan, Member

TODAY = date(2026, 12, 5)


def make_event(
    action: str = "borrow",
    fee: int = 0,
    from_state=CirculationState.AVAILABLE,
    to_state=CirculationState.BORROWED,
    loan=None,
) -> CirculationEvent:
    return CirculationEvent(
        action=action,
        item=Item(
            id=1,
            title="The Matrix",
            author="The Wachowskis",
            media_type=MediaType.DVD,
            state_code=to_state,
        ),
        member=Member(id=1, name="Anna Clarke", category=MemberCategory.STUDENT),
        from_state=from_state,
        to_state=to_state,
        fee=fee,
        occurred_on=TODAY,
        loan=loan,
    )


class RecordingObserver(CirculationObserver):
    def __init__(self):
        self.seen = []

    def update(self, event):
        self.seen.append(event)


class FailingObserver(CirculationObserver):
    def update(self, event):
        raise RuntimeError("deliberate failure")


class PublisherTest(unittest.TestCase):
    def setUp(self):
        self.publisher = CirculationEventPublisher()

    def test_every_subscriber_receives_the_event(self):
        first, second = RecordingObserver(), RecordingObserver()
        self.publisher.attach(first)
        self.publisher.attach(second)

        self.publisher.notify(make_event())

        self.assertEqual(1, len(first.seen))
        self.assertEqual(1, len(second.seen))

    def test_subscribing_twice_does_not_duplicate(self):
        observer = RecordingObserver()
        self.publisher.attach(observer)
        self.publisher.attach(observer)

        self.publisher.notify(make_event())

        self.assertEqual(1, len(observer.seen))

    def test_no_events_after_unsubscribing(self):
        observer = RecordingObserver()
        self.publisher.attach(observer)
        self.publisher.detach(observer)

        self.publisher.notify(make_event())

        self.assertEqual(0, len(observer.seen))

    def test_works_without_subscribers(self):
        self.publisher.notify(make_event())  # must not raise

    def test_one_failing_subscriber_does_not_block_the_others(self):
        healthy = RecordingObserver()
        self.publisher.attach(FailingObserver())
        self.publisher.attach(healthy)

        with _suppress_stderr():
            self.publisher.notify(make_event())

        self.assertEqual(1, len(healthy.seen))


class NotificationObserverTest(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.observer = NotificationObserver(writer=self.messages.append)

    def test_plain_loan_produces_no_notice(self):
        self.observer.update(make_event(action="borrow"))
        self.assertEqual([], self.messages)

    def test_notifies_about_overdue(self):
        loan = Loan(
            id=1,
            item_id=1,
            member_id=1,
            borrowed_on=date(2026, 11, 2),
            due_on=date(2026, 11, 16),
        )
        self.observer.update(
            make_event(
                action="mark_overdue",
                from_state=CirculationState.BORROWED,
                to_state=CirculationState.OVERDUE,
                loan=loan,
            )
        )
        self.assertEqual(1, len(self.messages))
        self.assertIn("19 days late", self.messages[0])

    def test_notifies_about_fee(self):
        self.observer.update(
            make_event(
                action="return",
                fee=3000,
                from_state=CirculationState.OVERDUE,
                to_state=CirculationState.AVAILABLE,
            )
        )
        self.assertTrue(any("3000 credits" in m for m in self.messages))
        self.assertTrue(any("late fee" in m for m in self.messages))

    def test_replacement_fee_has_different_wording(self):
        self.observer.update(
            make_event(
                action="report_lost",
                fee=8000,
                from_state=CirculationState.BORROWED,
                to_state=CirculationState.LOST,
            )
        )
        self.assertTrue(any("replacement fee" in m for m in self.messages))

    def test_notifies_about_reservation(self):
        self.observer.update(
            make_event(
                action="reserve",
                from_state=CirculationState.AVAILABLE,
                to_state=CirculationState.RESERVED,
            )
        )
        self.assertTrue(any("reserved" in m for m in self.messages))


class _suppress_stderr:
    """For the fault tolerance test: keep the warning out of the output."""

    def __enter__(self):
        import io
        import sys

        self._original = sys.stderr
        sys.stderr = io.StringIO()
        return self

    def __exit__(self, *exc_info):
        import sys

        sys.stderr = self._original
        return False


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
