"""Enumerations.

Every member carries a `code` (this is what gets stored in the database) and a
human readable `label` (this is what gets displayed). That way the stored data
stays stable even if the wording on the screen changes.
"""

from __future__ import annotations

from enum import Enum
from typing import TypeVar

E = TypeVar("E", bound="CodedEnum")


class CodedEnum(Enum):
    """Shared behaviour: look up a member by its stored code."""

    @classmethod
    def from_code(cls, code: str):
        for member in cls:
            if member.code == code:
                return member
        valid = ", ".join(m.code for m in cls)
        raise ValueError(f"Unknown code: {code!r} (valid: {valid})")

    def __str__(self) -> str:  # pragma: no cover - display only
        return self.label


class MediaType(CodedEnum):
    """Type of media. This determines which circulation rules apply."""

    BOOK = ("book", "Book")
    DVD = ("dvd", "DVD")
    MAGAZINE = ("magazine", "Magazine")

    def __init__(self, code: str, label: str) -> None:
        self.code = code
        self.label = label


class MemberCategory(CodedEnum):
    """Membership category. Provides the late fee multiplier."""

    STUDENT = ("student", "Student", 0.5)
    ADULT = ("adult", "Adult", 1.0)
    SENIOR = ("senior", "Senior", 0.75)

    def __init__(self, code: str, label: str, fee_multiplier: float) -> None:
        self.code = code
        self.label = label
        self.fee_multiplier = fee_multiplier


class CirculationState(CodedEnum):
    """Identifier of an item's circulation state.

    This is only the *code* (the value stored in the database). The matching
    behaviour lives in the state classes of `domain.states`.
    """

    AVAILABLE = ("available", "Available")
    RESERVED = ("reserved", "Reserved")
    BORROWED = ("borrowed", "On loan")
    OVERDUE = ("overdue", "Overdue")
    LOST = ("lost", "Lost")

    def __init__(self, code: str, label: str) -> None:
        self.code = code
        self.label = label
