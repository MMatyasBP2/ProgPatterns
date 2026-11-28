"""The context of a single circulation action.

Holds everything an action needs (the item, the circulation rules, the date,
the member, the active loan) and collects what changed.

The context knows nothing about the database: it only *records* the changes,
writing them out is the job of the application layer. That is what makes the
whole state machine testable without a database.

DESIGN PATTERN 2/3 - STATE: this is the context of the state classes.
The pattern itself is described in library/domain/states.py and in
PATTERNS.md, section 2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from .enums import CirculationState
from .errors import IllegalTransitionError, PolicyViolationError
from .models import Item, Loan, Member
from .policies import CirculationPolicy


@dataclass
class CirculationContext:
    """The context and the result of one action."""

    item: Item
    policy: CirculationPolicy
    today: date
    actor: Optional[Member] = None
    active_loan: Optional[Loan] = None

    # --- the result, filled in by the state classes ---
    from_state: CirculationState = field(init=False)
    opened_loan: Optional[Loan] = field(init=False, default=None)
    closed_loan: Optional[Loan] = field(init=False, default=None)
    loan_changed: bool = field(init=False, default=False)
    charged_fee: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.from_state = self.item.state_code

    # --- queries ---

    @property
    def to_state(self) -> CirculationState:
        return self.item.state_code

    @property
    def state_changed(self) -> bool:
        return self.from_state is not self.to_state

    # --- checks shared by several states ---

    def require_lendable(self) -> None:
        if not self.policy.lendable:
            raise PolicyViolationError(
                f"A {self.item.media_type.label} cannot be borrowed "
                f"(reading room only)."
            )

    def require_active_loan(self) -> Loan:
        if self.active_loan is None:
            raise IllegalTransitionError(
                f"Item #{self.item.id} has no open loan."
            )
        return self.active_loan

    # --- changes triggered by the state classes ---

    def transition_to(self, state_code: CirculationState) -> None:
        """State transition. Only a state class may call this."""
        self.item.state_code = state_code

    def open_loan(self, member: Member) -> Loan:
        """Open a new loan with the due date given by the rules."""
        loan = Loan(
            item_id=self.item.id,
            member_id=member.id,
            borrowed_on=self.today,
            due_on=self.today + timedelta(days=self.policy.loan_period_days),
        )
        self.opened_loan = loan
        self.active_loan = loan
        return loan

    def close_loan(self, fee: int) -> Loan:
        """Close the loan with the given fee."""
        loan = self.require_active_loan()
        loan.returned_on = self.today
        loan.fee = fee
        self.closed_loan = loan
        self.charged_fee = fee
        self.loan_changed = True
        return loan

    def touch_loan(self) -> None:
        """The loan changed but was not closed (e.g. an extension)."""
        self.loan_changed = True

    # --- fee calculation: delegated to the circulation rules ---

    def late_fee(self) -> int:
        """Late fee payable for the active loan.

        The context does not calculate anything itself: it asks the media
        type's rule set for the amount and then applies the membership
        discount on top of it.
        """
        loan = self.require_active_loan()
        raw_fee = self.policy.late_fee(loan.days_late(self.today))
        return self.apply_member_discount(raw_fee)

    def replacement_fee(self) -> int:
        """Replacement fee payable for a lost item, as given by the rules."""
        return self.policy.replacement_fee

    def apply_member_discount(self, amount: int) -> int:
        """Apply the membership discount to an already calculated amount."""
        if self.actor is None:
            return amount
        return int(round(amount * self.actor.category.fee_multiplier))
