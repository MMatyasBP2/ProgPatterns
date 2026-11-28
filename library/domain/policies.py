"""Circulation rules per media type.

Every media type has a rule set that says whether the type can be borrowed, for
how long, how many times a loan may be extended, what the replacement fee is,
and how the late fee is calculated:

    book     : 21 days, 2 extensions, 50/day, no upper limit
    DVD      :  7 days, 1 extension, 200/day, but at most 3000
    magazine : cannot be borrowed (reading room only)

The membership discount is not applied here: it depends on the member, not on
the media type.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict

from .enums import MediaType


# =============================================================================
# DESIGN PATTERN 1/3 - STRATEGY
#
# Where:    CirculationPolicy (abstract) + BookPolicy / DvdPolicy /
#           MagazinePolicy (concrete algorithms), selected by policy_for().
# Why:      the late fee differs between media types not only in its
#           parameters but in its ALGORITHM - linear for books, capped for
#           DVDs, undefined for magazines. Three genuinely different
#           calculations: parameters cannot express that, interchangeable
#           algorithm objects can.
# Without:  an `if media_type == ...` chain in three separate places (due date
#           calculation, extension check, fee calculation); a new media type
#           would reopen all three.
# More:     PATTERNS.md, section 1
# =============================================================================


class CirculationPolicy(ABC):
    """The circulation rules of one media type.

    The three class level fields and the `late_fee()` calculation together form
    one rule set; they are not meaningful separately.
    """

    #: Whether the type can be borrowed at all.
    lendable: bool = True
    #: Length of a loan (and of one extension) in days.
    loan_period_days: int = 0
    #: A loan may be extended at most this many times.
    max_extensions: int = 0
    #: Replacement fee charged when the item is lost, before any discount.
    replacement_fee: int = 0

    @abstractmethod
    def late_fee(self, days_late: int) -> int:
        """Late fee, *without* the membership discount.

        The discount is deliberately not applied here: it depends on the
        member rather than on the media type, so it would be identical in
        every policy (duplication).
        """

    @property
    def name(self) -> str:
        return type(self).__name__


class BookPolicy(CirculationPolicy):
    """Book: long loan period, low linear late fee."""

    lendable = True
    loan_period_days = 21
    max_extensions = 2
    replacement_fee = 5000

    DAILY_FEE = 50

    def late_fee(self, days_late: int) -> int:
        return max(0, days_late) * self.DAILY_FEE


class DvdPolicy(CirculationPolicy):
    """DVD: short loan period, high daily rate, but a capped total."""

    lendable = True
    loan_period_days = 7
    max_extensions = 1
    replacement_fee = 8000

    DAILY_FEE = 200
    FEE_CAP = 3000

    def late_fee(self, days_late: int) -> int:
        return min(max(0, days_late) * self.DAILY_FEE, self.FEE_CAP)


class MagazinePolicy(CirculationPolicy):
    """Magazine: cannot be borrowed, so it can never become overdue."""

    lendable = False
    loan_period_days = 0
    max_extensions = 0
    replacement_fee = 0

    def late_fee(self, days_late: int) -> int:
        return 0


# Registry of the rule sets by media type. Policy objects hold no instance
# state, so a single instance of each can be reused.
_POLICIES: Dict[MediaType, CirculationPolicy] = {
    MediaType.BOOK: BookPolicy(),
    MediaType.DVD: DvdPolicy(),
    MediaType.MAGAZINE: MagazinePolicy(),
}


def policy_for(media_type: MediaType) -> CirculationPolicy:
    """The circulation rules that apply to this media type."""
    return _POLICIES[media_type]


def all_policies() -> Dict[MediaType, CirculationPolicy]:
    """Every rule set (listed by the `rules` command)."""
    return dict(_POLICIES)
