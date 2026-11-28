"""Circulation states of an item and the actions allowed in each of them.

A library copy is always in exactly one of five states, and every state allows
a different set of actions with different side effects:

    available : can be reserved, can be borrowed, can be lost (stock loss)
    reserved  : only the reserving member may borrow it; may be cancelled
    on loan   : can be returned, extended, marked overdue, reported lost
    overdue   : can be returned (with a fee) or reported lost - not extended
    lost      : terminal state, no action is defined

Every item (book, DVD, magazine) owns its *own* state object, and that state
object holds a reference back to the item it belongs to (`self.item`). The item
delegates every action to its current state object; a transition replaces the
item's state object with a new one bound to the same item.

The `ItemState` base class rejects every action by default, and the concrete
states override only what they allow. As a result, anything not explicitly
permitted is automatically forbidden.
"""

from __future__ import annotations

from abc import ABC
from datetime import timedelta
from typing import TYPE_CHECKING, ClassVar, Dict, List, NoReturn, Type

from .enums import CirculationState
from .errors import IllegalTransitionError, PolicyViolationError

if TYPE_CHECKING:  # type checking only, to avoid a circular import
    from .context import CirculationContext
    from .models import Item, Member


# =============================================================================
# DESIGN PATTERN 2/3 - STATE
#
# Where:    ItemState (abstract, rejects everything) + AvailableState /
#           ReservedState / BorrowedState / OverdueState / LostState.
#           Context: Item (library/domain/models.py) - every item holds its
#           own state object in `Item._state`, and every state object holds
#           a back-reference to its item in `ItemState.item`.
#           Item.borrow() / return_item() / ... delegate to that object.
#           A transition (ItemState._transition_to) gives the item a NEW
#           state object bound to the same item.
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


ACTIONS = (
    "reserve",
    "cancel_reservation",
    "borrow",
    "extend",
    "return_item",
    "report_lost",
    "mark_overdue",
)


class ItemState(ABC):
    """What may be done to *this particular item* while it is in this state.

    Every instance belongs to exactly one item: it is created for that item
    and keeps a reference to it (`self.item`). The default answer to every
    action is rejection.
    """

    #: Which stored state code this class belongs to.
    code: ClassVar[CirculationState]

    def __init__(self, item: "Item") -> None:
        self._item = item

    @property
    def item(self) -> "Item":
        """The item this state object belongs to."""
        return self._item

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

    def _transition_to(self, state_class: Type["ItemState"]) -> None:
        """Move the item into a new state.

        Creates a new state object for the *same* item and hands it over to
        the item, which from then on delegates to the new object.
        """
        self._item.change_state(state_class(self._item))

    def _reject(self, action: str) -> NoReturn:
        raise IllegalTransitionError(
            f"Action '{action}' is not allowed while item #{self._item.id} "
            f"is '{self.code.label}'."
        )

    @classmethod
    def allowed_actions(cls) -> List[str]:
        """Which actions are permitted in this state.

        Checks whether the method is present in the class's own dictionary,
        i.e. whether it is something other than the rejecting default. Listed
        by the `states` command.
        """
        return [a for a in ACTIONS if a in cls.__dict__]

    def __repr__(self) -> str:  # pragma: no cover - display only
        return f"{type(self).__name__}(item=#{self._item.id})"


class AvailableState(ItemState):
    """Available: on the shelf, anyone could take it."""

    code = CirculationState.AVAILABLE

    def reserve(self, ctx: "CirculationContext", member: Member) -> None:
        ctx.require_lendable()
        self.item.reserved_for = member.id
        self._transition_to(ReservedState)

    def borrow(self, ctx: "CirculationContext", member: Member) -> None:
        ctx.require_lendable()
        ctx.open_loan(member)
        self._transition_to(BorrowedState)

    def report_lost(self, ctx: "CirculationContext") -> None:
        # Stock loss: a copy can disappear from the shelf too, and then there
        # is no loan to close.
        self._transition_to(LostState)


class ReservedState(ItemState):
    """Reserved: put aside for one specific member."""

    code = CirculationState.RESERVED

    def borrow(self, ctx: "CirculationContext", member: Member) -> None:
        if self.item.reserved_for != member.id:
            raise PolicyViolationError(
                f"Item #{self.item.id} is reserved for member "
                f"#{self.item.reserved_for}."
            )
        self.item.reserved_for = None
        ctx.open_loan(member)
        self._transition_to(BorrowedState)

    def cancel_reservation(self, ctx: "CirculationContext") -> None:
        self.item.reserved_for = None
        self._transition_to(AvailableState)


class BorrowedState(ItemState):
    """On loan: there is an open loan that is still within its due date."""

    code = CirculationState.BORROWED

    def extend(self, ctx: "CirculationContext") -> None:
        loan = ctx.require_active_loan()
        if loan.extensions >= ctx.policy.max_extensions:
            raise PolicyViolationError(
                f"A {self.item.media_type.label} loan may be extended at most "
                f"{ctx.policy.max_extensions} time(s) (so far: "
                f"{loan.extensions})."
            )
        loan.extensions += 1
        loan.due_on = loan.due_on + timedelta(days=ctx.policy.loan_period_days)
        ctx.touch_loan()  # the loan changed, but the state stays the same

    def return_item(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=0)  # no fee within the due date
        self._transition_to(AvailableState)

    def report_lost(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=ctx.replacement_fee())
        self._transition_to(LostState)

    def mark_overdue(self, ctx: "CirculationContext") -> None:
        loan = ctx.require_active_loan()
        if loan.days_late(ctx.today) == 0:
            raise IllegalTransitionError(
                f"The due date ({loan.due_on}) has not passed yet."
            )
        self._transition_to(OverdueState)


class OverdueState(ItemState):
    """Overdue: the loan is still open, but the due date has passed.

    Extension is deliberately not implemented here: under the library rules an
    overdue loan cannot be extended, only returned (with a late fee) or
    reported lost.
    """

    code = CirculationState.OVERDUE

    def return_item(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=ctx.late_fee())
        self._transition_to(AvailableState)

    def report_lost(self, ctx: "CirculationContext") -> None:
        ctx.close_loan(fee=ctx.replacement_fee())
        self._transition_to(LostState)


class LostState(ItemState):
    """Lost: terminal state.

    The body is empty: since the base class rejects every action and nothing is
    overridden here, no transition leads out of this state.
    """

    code = CirculationState.LOST


# State code -> state class. Used only when an item is loaded from the
# database: the stored code tells which state object the item starts with.
_STATE_CLASSES: Dict[CirculationState, Type[ItemState]] = {
    cls.code: cls
    for cls in (AvailableState, ReservedState, BorrowedState, OverdueState, LostState)
}


def create_state(state_code: CirculationState, item: "Item") -> ItemState:
    """A new state object of the given kind, bound to `item`."""
    return _STATE_CLASSES[state_code](item)


def state_classes() -> Dict[CirculationState, Type[ItemState]]:
    """Every state class (listed by the `states` command)."""
    return dict(_STATE_CLASSES)
