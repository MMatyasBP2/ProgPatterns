"""Circulation events and the subscriber interface.

Every successful action (borrow, return, extend, ...) produces exactly one
`CirculationEvent`. `CirculationEventPublisher` dispatches that event to the
subscribers wired up by the composition root (`library/container.py`): the
audit log, the member notifier and the statistics counters.

None of those tasks is part of lending: a loan is still correct without
statistics, and the log does not care whether notifications went out.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from ..domain.enums import CirculationState
from ..domain.models import Item, Loan, Member

#: Display name of the fee unit.
CURRENCY = "credits"

#: Human readable names of the action codes (used by the CLI and the notifier).
ACTION_LABELS: Dict[str, str] = {
    "reserve": "Reserved",
    "cancel_reservation": "Reservation cancelled",
    "borrow": "Borrowed",
    "extend": "Extended",
    "return": "Returned",
    "report_lost": "Reported lost",
    "mark_overdue": "Marked overdue",
}

#: Names of the actions themselves, as listed by the `states` command.
ACTION_VERBS: Dict[str, str] = {
    "reserve": "reserve",
    "cancel_reservation": "cancel reservation",
    "borrow": "borrow",
    "extend": "extend",
    "return_item": "return",
    "report_lost": "report lost",
    "mark_overdue": "mark overdue",
}


@dataclass(frozen=True)
class CirculationEvent:
    """One circulation action that has happened. Immutable (frozen)."""

    action: str
    item: Item
    member: Optional[Member]
    from_state: CirculationState
    to_state: CirculationState
    fee: int
    occurred_on: date
    loan: Optional[Loan] = None
    closed: bool = False

    @property
    def action_label(self) -> str:
        return ACTION_LABELS.get(self.action, self.action)

    @property
    def state_changed(self) -> bool:
        return self.from_state is not self.to_state


# =============================================================================
# DESIGN PATTERN 3/3 - OBSERVER
#
# Where:    CirculationObserver (interface) + CirculationEventPublisher
#           (dispatch) in this module; the concrete subscribers live in
#           library/application/observers.py (AuditLogObserver,
#           NotificationObserver, StatisticsObserver).
#           Wired up in library/container.py build().
# Why:      after a successful action three unrelated things must happen (audit
#           log, member notification, statistics), each with its own decision
#           logic. This way CirculationService knows about none of them: it
#           only publishes an event.
# Without:  CirculationService would call all three directly, so it would have
#           to know the logger, the notifier and the statistics; every new side
#           effect (SMS, report, webhook) would modify the service.
# More:     PATTERNS.md, section 3
# =============================================================================


class CirculationObserver(ABC):
    """A subscriber to circulation events."""

    @abstractmethod
    def update(self, event: CirculationEvent) -> None:
        """React to the event. Must not return a value."""

    @property
    def name(self) -> str:
        return type(self).__name__


class CirculationEventPublisher:
    """Keeps track of the subscribers and dispatches events to them."""

    def __init__(self) -> None:
        self._observers: List[CirculationObserver] = []

    def attach(self, observer: CirculationObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: CirculationObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    @property
    def observers(self) -> List[CirculationObserver]:
        return list(self._observers)

    def notify(self, event: CirculationEvent) -> None:
        """Dispatch the event to every subscriber.

        A failing subscriber must not break a loan that has already been
        carried out, and must not stop the other subscribers either - which is
        why each one gets its own try/except.
        """
        for observer in self._observers:
            try:
                observer.update(event)
            except Exception as exc:  # noqa: BLE001 - isolation is intentional
                print(
                    f"[WARNING] Subscriber {observer.name} reported an error: {exc}",
                    file=sys.stderr,
                )
