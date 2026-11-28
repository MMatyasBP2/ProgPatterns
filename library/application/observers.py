"""Subscribers to the circulation events.

Three responsibilities that do not build on each other: audit log, member
notification, statistics. Any of them can be removed from
`library/container.py` without changing how lending works.
"""

from __future__ import annotations

from typing import Callable, List

from ..domain.enums import CirculationState
from ..persistence.repository import LibraryRepository
from .events import CURRENCY, CirculationEvent, CirculationObserver


class AuditLogObserver(CirculationObserver):
    """Writes every event into the `activity_log` table.

    A complete, searchable trail - listed by the `log` command.
    """

    def __init__(self, repository: LibraryRepository) -> None:
        self._repository = repository

    def update(self, event: CirculationEvent) -> None:
        self._repository.append_log(
            occurred_on=event.occurred_on,
            action=event.action,
            item_id=event.item.id,
            member_id=event.member.id if event.member else None,
            from_state=event.from_state,
            to_state=event.to_state,
            fee=event.fee,
            note=self._note(event),
        )

    @staticmethod
    def _note(event: CirculationEvent) -> str:
        if event.action == "extend" and event.loan is not None:
            return f"new due date: {event.loan.due_on} (extension #{event.loan.extensions})"
        if event.action == "borrow" and event.loan is not None:
            return f"due date: {event.loan.due_on}"
        if event.action == "reserve" and event.member is not None:
            return f"reserved for: {event.member.name}"
        return ""


class NotificationObserver(CirculationObserver):
    """Notifies the member - but only when there is a reason to.

    It has its own decision logic (not every event is interesting to the
    member), so it cannot be replaced by the audit log.
    """

    def __init__(self, writer: Callable[[str], None] = print) -> None:
        self._writer = writer

    def update(self, event: CirculationEvent) -> None:
        for message in self._messages(event):
            self._writer(f"  [NOTICE] {message}")

    def _messages(self, event: CirculationEvent) -> List[str]:
        messages: List[str] = []
        recipient = event.member.name if event.member else "unknown member"

        if event.to_state is CirculationState.OVERDUE and event.loan is not None:
            days = event.loan.days_late(event.occurred_on)
            messages.append(
                f"{recipient}: the loan of '{event.item.title}' is overdue "
                f"({days} days late). Please bring it back."
            )
        if event.fee > 0:
            reason = "replacement fee" if event.action == "report_lost" else "late fee"
            messages.append(
                f"{recipient}: {reason} due: {event.fee} {CURRENCY}."
            )
        if event.action == "reserve":
            messages.append(
                f"{recipient}: '{event.item.title}' is reserved and ready for "
                f"pickup at the desk."
            )
        return messages


class StatisticsObserver(CirculationObserver):
    """Maintains aggregated counters in the `counters` table.

    The same numbers could be derived from the audit log, but that would mean
    reading it in full for every question; this way the `stats` command answers
    with a single read.
    """

    def __init__(self, repository: LibraryRepository) -> None:
        self._repository = repository

    def update(self, event: CirculationEvent) -> None:
        repo = self._repository

        if event.action == "borrow":
            repo.increment_counter("loans")
        elif event.action == "return":
            repo.increment_counter("returns")
        elif event.action == "extend":
            repo.increment_counter("extensions")
        elif event.action == "mark_overdue":
            repo.increment_counter("overdue loans")
        elif event.action == "report_lost":
            repo.increment_counter("lost items")

        if event.fee > 0:
            repo.increment_counter(f"fees collected ({CURRENCY})", amount=event.fee)
