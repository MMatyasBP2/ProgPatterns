"""The circulation use cases.

This layer makes no business decisions. Every use case follows the same steps:
load the data it needs, let the item's current state decide, save the change,
publish the event, then commit. On any error nothing is written.
"""

from __future__ import annotations

from datetime import date
from typing import Callable, List, Optional

from ..domain.context import CirculationContext
from ..domain.models import Member
from ..domain.policies import policy_for
from ..domain.states import ItemState, state_for
from ..persistence.repository import LibraryRepository
from .events import CirculationEvent, CirculationEventPublisher

#: One action: receives the current state and the context.
Operation = Callable[[ItemState, CirculationContext], None]


class CirculationService:
    """Circulation operations.

    Receives its dependencies (repository, event publisher) in the constructor
    from the composition root (`library/container.py`), which is what makes it
    testable with an in-memory database and arbitrary subscribers.
    """

    def __init__(
        self,
        repository: LibraryRepository,
        publisher: CirculationEventPublisher,
    ) -> None:
        self._repository = repository
        self._publisher = publisher

    # ------------------------------------------------------------------
    # Use cases
    # ------------------------------------------------------------------

    def reserve(self, item_id: int, member_id: int, today: date) -> CirculationEvent:
        return self._execute(
            action="reserve",
            item_id=item_id,
            today=today,
            member_id=member_id,
            operation=lambda state, ctx: state.reserve(ctx, ctx.actor),
        )

    def cancel_reservation(self, item_id: int, today: date) -> CirculationEvent:
        return self._execute(
            action="cancel_reservation",
            item_id=item_id,
            today=today,
            operation=lambda state, ctx: state.cancel_reservation(ctx),
        )

    def borrow(self, item_id: int, member_id: int, today: date) -> CirculationEvent:
        return self._execute(
            action="borrow",
            item_id=item_id,
            today=today,
            member_id=member_id,
            operation=lambda state, ctx: state.borrow(ctx, ctx.actor),
        )

    def extend(self, item_id: int, today: date) -> CirculationEvent:
        return self._execute(
            action="extend",
            item_id=item_id,
            today=today,
            operation=lambda state, ctx: state.extend(ctx),
        )

    def return_item(self, item_id: int, today: date) -> CirculationEvent:
        return self._execute(
            action="return",
            item_id=item_id,
            today=today,
            operation=lambda state, ctx: state.return_item(ctx),
        )

    def report_lost(self, item_id: int, today: date) -> CirculationEvent:
        return self._execute(
            action="report_lost",
            item_id=item_id,
            today=today,
            operation=lambda state, ctx: state.report_lost(ctx),
        )

    def check_overdue(self, today: date) -> List[CirculationEvent]:
        """End of day: mark the loans that have passed their due date.

        Only touches items that really are on loan and whose due date has
        passed, so the transition is guaranteed to be permitted.
        """
        events: List[CirculationEvent] = []
        for item_id in self._repository.item_ids_with_overdue_loans(today):
            events.append(
                self._execute(
                    action="mark_overdue",
                    item_id=item_id,
                    today=today,
                    operation=lambda state, ctx: state.mark_overdue(ctx),
                )
            )
        return events

    # ------------------------------------------------------------------
    # Shared skeleton
    # ------------------------------------------------------------------

    def _execute(
        self,
        action: str,
        item_id: int,
        today: date,
        operation: Operation,
        member_id: Optional[int] = None,
    ) -> CirculationEvent:
        """The common course of every use case.

        The load / execute / save / publish / commit order is identical for all
        of them; only the action itself differs, and that arrives in the
        `operation` parameter. One use case = one transaction.
        """
        item = self._repository.get_item(item_id)
        active_loan = self._repository.find_active_loan(item_id)
        actor = self._resolve_actor(member_id, active_loan)

        ctx = CirculationContext(
            item=item,
            policy=policy_for(item.media_type),
            today=today,
            actor=actor,
            active_loan=active_loan,
        )

        try:
            # The item's current state makes the decision.
            operation(state_for(item.state_code), ctx)

            self._persist(ctx)

            event = CirculationEvent(
                action=action,
                item=ctx.item,
                member=ctx.actor,
                from_state=ctx.from_state,
                to_state=ctx.to_state,
                fee=ctx.charged_fee,
                occurred_on=today,
                loan=ctx.active_loan,
                closed=ctx.closed_loan is not None,
            )
            # The subscribers write inside the same transaction (log,
            # counters), so the commit comes only after them.
            self._publisher.notify(event)
        except Exception:
            # Rejected transition or rule violation: nothing is written.
            self._repository.rollback()
            raise

        self._repository.commit()
        return event

    def _resolve_actor(self, member_id: Optional[int], active_loan) -> Optional[Member]:
        """Who the action concerns.

        The caller's member if given (borrow, reserve); otherwise the member of
        the open loan - a return needs it too, for the discount and the
        notification.
        """
        if member_id is not None:
            return self._repository.get_member(member_id)
        if active_loan is not None:
            return self._repository.get_member(active_loan.member_id)
        return None

    def _persist(self, ctx: CirculationContext) -> None:
        """Write out the changes collected in the context."""
        self._repository.save_item(ctx.item)
        if ctx.opened_loan is not None:
            self._repository.insert_loan(ctx.opened_loan)
        elif ctx.loan_changed and ctx.active_loan is not None:
            self._repository.update_loan(ctx.active_loan)
