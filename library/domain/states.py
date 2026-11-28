"""Circulation states of an item and the actions allowed in each of them.

A library copy is always in exactly one of five states, and every state allows
a different set of actions with different side effects:

    available : can be reserved, can be borrowed, can be lost (stock loss)
    reserved  : only the reserving member may borrow it; may be cancelled
    on loan   : can be returned, extended, marked overdue, reported lost
    overdue   : can be returned (with a fee) or reported lost - not extended
    lost      : terminal state, no action is defined

The `ItemState` base class rejects every action by default, and the concrete
states override only what they allow. As a result, anything not explicitly
permitted is automatically forbidden.
"""

from __future__ import annotations

from abc import ABC
from datetime import timedelta
from typing import TYPE_CHECKING, Dict, NoReturn

from .enums import CirculationState
from .errors import IllegalTransitionError, PolicyViolationError
from .models import Member

if TYPE_CHECKING:  # type checking only, to avoid a circular import
    from .context import CirculationContext


# =============================================================================
# DESIGN PATTERN 2/3 - STATE
#
# Where:    ItemState (abstract, rejects everything) + AvailableState /
#           ReservedState / BorrowedState / OverdueState / LostState.
#           Context: library/domain/context.py (CirculationContext).
#           Selected by state_for().
# Why:      five states x seven actions = 35 cases, and the set of permitted
#           actions differs per state. Here the permitted actions *are* the
#           methods overridden in the class, so CirculationService contains
#           NOT A SINGLE state-checking `if`.
# Key:      OverdueState deliberately does NOT override extend(), so the base
#           class rejects it - an overdue loan cannot be extended. A missing
#           method replaces an if-branch, and a new state cannot forget it.
#           LostState is an empty class: a terminal state where nothing is
#           allowed.
# Without:  nested `if item.state == ... and ...` chains scattered across the
#           seven service methods.
# More:     PATTERNS.md, section 2
# =============================================================================


class ItemState(ABC):
    """What may be done to an item while it is in this state.

    The default answer to every action is rejection. State objects hold no
    instance state, so a single instance of each can be reused - see the
    `_STATES` registry at the bottom of this module.
    """

    #: Which stored state code this class belongs to.
    code: CirculationState

    # --- default, rejecting implementations of every action ---

    def reserve(self, ctx: "CirculationContext", member: Member) -> None:
        self._reject("reserve")

    def cancel_reservation(self, ctx: "CirculationContext") -> None:
        self._reject("cancel reservation")

    def borrow(self, ctx: "CirculationContext", member: Member) -> None:
        self._reject("borrow")

    def extend(self, ctx: "CirculationContext") -> None:
        self._reject("extend")

    def return_item(self, ctx: "CirculationContext") -> None:
        self._reject("return")

    def report_lost(self, ctx: "CirculationContext") -> None:
        self._reject("report lost")

    def mark_overdue(self, ctx: "CirculationContext") -> None:
        self._reject("mark overdue")

    # --- helpers ---

    def _reject(self, action: str) -> NoReturn:
        raise IllegalTransitionError(
            f"Action '{action}' is not allowed while the item is "
            f"'{self.code.label}'."
        )

    @property
    def allowed_actions(self) -> list:
        """Which actions are permitted in this state.

        Checks whether the method is present in the class's own dictionary,
        i.e. whether it is something other than the rejecting default. Listed
        by the `states` command.
        """
        actions = [
            "reserve",
            "cancel_reservation",
            "borrow",
            "extend",
            "return_item",
            "report_lost",
            "mark_overdue",
        ]
        return [a for a in actions if a in type(self).__dict__]

    def __repr__(self) -> str:  # pragma: no cover - display only
        return f"{type(self).__name__}()"


class AvailableState(ItemState):
    """Available: on the shelf, anyone could take it."""

    code = CirculationState.AVAILABLE

    def reserve(self, ctx: "CirculationContext", member: Member) -> None:
        ctx.require_lendable()
        ctx.item.reserved_for = member.id
        ctx.transition_to(CirculationState.RESERVED)

    def borrow(self, ctx: "CirculationContext", member: Member) -> None:
        ctx.require_lendable()
        ctx.open_loan(member)
        ctx.transition_to(CirculationState.BORROWED)

    def report_lost(self, ctx: "CirculationContext") -> None:
        # Stock loss: a copy can disappear from the shelf too, and then there
        # is no loan to close.
        ctx.transition_to(CirculationState.LOST)


class ReservedState(ItemState):
    """Reserved: put aside for one specific member."""

    code = CirculationState.RESERVED

    def borrow(self, ctx: "CirculationContext", member: Member) -> None:
        if ctx.item.reserved_for != member.id:
            raise PolicyViolationError(
                f"Item #{ctx.item.id} is reserved for member "
                f"#{ctx.item.reserved_for}."
            )
        ctx.item.reserved_for = None
        ctx.open_loan(member)
        ctx.transition_to(CirculationState.BORROWED)

    def cancel_reservation(self, ctx: "CirculationContext") -> None:
        ctx.item.reserved_for = None
        ctx.transition_to(CirculationState.AVAILABLE)


class BorrowedState(ItemState):
    """On loan: there is an open loan that is still within its due date."""

    code = CirculationState.BORROWED

    def extend(self, ctx: "CirculationContext") -> None:
        loan = ctx.require_active_loan()
        if loan.extensions >= ctx.policy.max_extensions:
            raise PolicyViolationError(
                f"A {ctx.item.media_type.label} loan may be extended at most "
                f"{ctx.policy.max_extensions} time(s) (so far: "
                f"{loan.extensions})."
            )
        loan.extensions += 1
        loan.due_on = loan.due_on + timedelta(days=ctx.policy.loan_period_days)
        ctx.touch_loan()  # the loan changed, but the state stays the same

    def return_item(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=0)  # no fee within the due date
        ctx.transition_to(CirculationState.AVAILABLE)

    def report_lost(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=ctx.replacement_fee())
        ctx.transition_to(CirculationState.LOST)

    def mark_overdue(self, ctx: "CirculationContext") -> None:
        loan = ctx.require_active_loan()
        if loan.days_late(ctx.today) == 0:
            raise IllegalTransitionError(
                f"The due date ({loan.due_on}) has not passed yet."
            )
        ctx.transition_to(CirculationState.OVERDUE)


class OverdueState(ItemState):
    """Overdue: the loan is still open, but the due date has passed.

    Extension is deliberately not implemented here: under the library rules an
    overdue loan cannot be extended, only returned (with a late fee) or
    reported lost.
    """

    code = CirculationState.OVERDUE

    def return_item(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=ctx.late_fee())
        ctx.transition_to(CirculationState.AVAILABLE)

    def report_lost(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=ctx.replacement_fee())
        ctx.transition_to(CirculationState.LOST)


class LostState(ItemState):
    """Lost: terminal state.

    The body is empty: since the base class rejects every action and nothing is
    overridden here, no transition leads out of this state.
    """

    code = CirculationState.LOST


# State code -> behaviour. State objects hold no instance state, so a single
# instance of each can be shared.
_STATES: Dict[CirculationState, ItemState] = {
    CirculationState.AVAILABLE: AvailableState(),
    CirculationState.RESERVED: ReservedState(),
    CirculationState.BORROWED: BorrowedState(),
    CirculationState.OVERDUE: OverdueState(),
    CirculationState.LOST: LostState(),
}


def state_for(state_code: CirculationState) -> ItemState:
    """The behaviour that belongs to this state code."""
    return _STATES[state_code]


def all_states() -> Dict[CirculationState, ItemState]:
    """Every state (listed by the `states` command)."""
    return dict(_STATES)
