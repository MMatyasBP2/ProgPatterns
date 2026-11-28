"""Domain entities: member, item, loan."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Optional

from .enums import CirculationState, MediaType, MemberCategory
from .states import create_state

if TYPE_CHECKING:  # type checking only, to avoid a circular import
    from .context import CirculationContext
    from .states import ItemState


@dataclass
class Member:
    """A library member."""

    id: int
    name: str
    category: MemberCategory

    def __str__(self) -> str:  # pragma: no cover - display only
        return f"#{self.id} {self.name} ({self.category.label})"


class Item:
    """A single physical copy on the shelf (a book, a DVD or a magazine).

    DESIGN PATTERN 2/3 - STATE: this is the *context* of the state pattern.
    Every item owns its own state object (`self._state`), created for this
    item and pointing back to it. The item does not decide anything itself:
    each action is delegated to the current state object, and the state object
    replaces itself via `change_state()` when a transition happens.
    """

    def __init__(
        self,
        id: int,
        title: str,
        author: str,
        media_type: MediaType,
        state_code: CirculationState = CirculationState.AVAILABLE,
        reserved_for: Optional[int] = None,
    ) -> None:
        self.id = id
        self.title = title
        self.author = author
        self.media_type = media_type
        self.reserved_for = reserved_for
        # The stored code only tells which state object the item starts with.
        self._state: "ItemState" = create_state(state_code, self)

    # --- the state ---

    @property
    def state(self) -> "ItemState":
        """The item's own, current state object."""
        return self._state

    @property
    def state_code(self) -> CirculationState:
        """Identifier of the current state (this is what gets stored)."""
        return self._state.code

    def change_state(self, new_state: "ItemState") -> None:
        """Switch to a new state object. Called by the state objects only."""
        if new_state.item is not self:
            raise ValueError("A state object can only be given to its own item.")
        self._state = new_state

    # --- actions: all delegated to the current state object ---

    def reserve(self, ctx: "CirculationContext", member: Member) -> None:
        self._state.reserve(ctx, member)

    def cancel_reservation(self, ctx: "CirculationContext") -> None:
        self._state.cancel_reservation(ctx)

    def borrow(self, ctx: "CirculationContext", member: Member) -> None:
        self._state.borrow(ctx, member)

    def extend(self, ctx: "CirculationContext") -> None:
        self._state.extend(ctx)

    def return_item(self, ctx: "CirculationContext") -> None:
        self._state.return_item(ctx)

    def report_lost(self, ctx: "CirculationContext") -> None:
        self._state.report_lost(ctx)

    def mark_overdue(self, ctx: "CirculationContext") -> None:
        self._state.mark_overdue(ctx)

    def __repr__(self) -> str:  # pragma: no cover - display only
        return (
            f"Item(id={self.id!r}, title={self.title!r}, "
            f"media_type={self.media_type.code!r}, state={self.state_code.code!r})"
        )

    def __str__(self) -> str:  # pragma: no cover - display only
        return f"#{self.id} {self.title} ({self.media_type.label})"


@dataclass
class Loan:
    """A single loan. `id` stays None until the database assigns one."""

    item_id: int
    member_id: int
    borrowed_on: date
    due_on: date
    id: Optional[int] = None
    returned_on: Optional[date] = None
    extensions: int = 0
    fee: int = 0

    @property
    def is_closed(self) -> bool:
        return self.returned_on is not None

    def days_late(self, today: date) -> int:
        """How many days past the due date `today` is (never negative)."""
        return max(0, (today - self.due_on).days)
