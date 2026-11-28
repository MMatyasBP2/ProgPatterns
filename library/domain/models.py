"""Domain entities: member, item, loan."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from .enums import CirculationState, MediaType, MemberCategory


@dataclass
class Member:
    """A library member."""

    id: int
    name: str
    category: MemberCategory

    def __str__(self) -> str:  # pragma: no cover - display only
        return f"#{self.id} {self.name} ({self.category.label})"


@dataclass
class Item:
    """A single physical copy on the shelf.

    The `state_code` field stores only the *identifier* of the state; the
    behaviour comes from the object returned by `domain.states.state_for()`.
    """

    id: int
    title: str
    author: str
    media_type: MediaType
    state_code: CirculationState
    reserved_for: Optional[int] = None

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
