"""Console user interface.

Responsibilities of the presentation layer: parse arguments, format output,
present errors in a readable way. It makes no business decisions.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import List, Optional, Sequence

from .. import container
from ..application.events import (
    ACTION_LABELS,
    ACTION_VERBS,
    CURRENCY,
    CirculationEvent,
)
from ..domain.enums import CirculationState, MediaType
from ..domain.errors import LibraryError
from ..domain.policies import all_policies
from ..domain.states import state_classes
from ..persistence import database
from ..persistence.repository import LibraryRepository

DEFAULT_DB = "library.db"


class MessageBuffer:
    """Collects notifications so they print after the result of the action.

    The console, the tests and the demo all write to a different place, so the
    destination of the notifications is supplied from outside.
    """

    def __init__(self) -> None:
        self.messages: List[str] = []

    def __call__(self, message: str) -> None:
        self.messages.append(message)

    def flush(self) -> None:
        for message in self.messages:
            print(message)
        self.messages.clear()


# ----------------------------------------------------------------------
# Formatting
# ----------------------------------------------------------------------


def _parse_today(value: Optional[str]) -> date:
    if not value:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise SystemExit(f"[ERROR] Invalid date: {value!r} (format: YYYY-MM-DD)")


def print_event(event: CirculationEvent) -> None:
    """The outcome of one successful action."""
    arrow = (
        f"{event.from_state.label} -> {event.to_state.label}"
        if event.state_changed
        else f"{event.to_state.label} (state unchanged)"
    )
    print(f"[OK] {event.action_label}: #{event.item.id} {event.item.title} | {arrow}")

    details: List[str] = []
    if event.member is not None:
        details.append(f"member: {event.member.name} ({event.member.category.label})")
    if event.loan is not None and not event.loan.is_closed:
        details.append(f"due: {event.loan.due_on}")
        if event.loan.extensions:
            details.append(f"extensions: {event.loan.extensions}x")
    if event.fee:
        details.append(f"payable: {event.fee} {CURRENCY}")
    if details:
        print("     " + " | ".join(details))


def print_items(items: Sequence, repository: LibraryRepository) -> None:
    if not items:
        print("(no match)")
        return
    members = {m.id: m.name for m in repository.list_members()}
    print(f"{'ID':>3}  {'TITLE':<28} {'TYPE':<10} {'STATE':<12} NOTE")
    print("-" * 80)
    for item in items:
        note = ""
        if item.state_code is CirculationState.RESERVED and item.reserved_for:
            note = f"reserved for: {members.get(item.reserved_for, item.reserved_for)}"
        elif item.state_code in (CirculationState.BORROWED, CirculationState.OVERDUE):
            loan = repository.find_active_loan(item.id)
            if loan:
                note = f"{members.get(loan.member_id, loan.member_id)}, due {loan.due_on}"
        print(
            f"{item.id:>3}  {item.title[:28]:<28} {item.media_type.label:<10} "
            f"{item.state_code.label:<12} {note}"
        )


# ----------------------------------------------------------------------
# Commands
# ----------------------------------------------------------------------


def cmd_init(args, wiring, repository) -> None:
    seeded = database.seed_demo_data(repository.connection, force=args.force)
    print(f"[OK] Database ready: {args.db}")
    print(
        "     Demo seed data loaded."
        if seeded
        else "     Data was already present, nothing reloaded (use --force to overwrite)."
    )


def cmd_items(args, wiring, repository) -> None:
    state = CirculationState.from_code(args.state) if args.state else None
    media_type = MediaType.from_code(args.type) if args.type else None
    print_items(repository.list_items(state=state, media_type=media_type), repository)


def cmd_members(args, wiring, repository) -> None:
    print(f"{'ID':>3}  {'NAME':<22} {'CATEGORY':<12} LATE FEE MULTIPLIER")
    print("-" * 62)
    for member in repository.list_members():
        print(
            f"{member.id:>3}  {member.name:<22} {member.category.label:<12} "
            f"x{member.category.fee_multiplier}"
        )


def cmd_loans(args, wiring, repository) -> None:
    loans = repository.list_loans(active_only=args.active)
    if not loans:
        print("(no loans)")
        return
    print(
        f"{'ID':>3} {'ITEM':>6} {'MEMBER':>7}  {'BORROWED':<12} {'DUE':<12} "
        f"{'RETURNED':<12} {'EXT.':>5} {'FEE':>8}"
    )
    print("-" * 80)
    for loan in loans:
        print(
            f"{loan.id:>3} {loan.item_id:>6} {loan.member_id:>7}  "
            f"{str(loan.borrowed_on):<12} {str(loan.due_on):<12} "
            f"{str(loan.returned_on or '-'):<12} {loan.extensions:>5} {loan.fee:>8}"
        )


def cmd_log(args, wiring, repository) -> None:
    rows = repository.list_log(limit=args.limit)
    if not rows:
        print("(the log is empty)")
        return
    print(
        f"{'DATE':<12} {'ACTION':<24} {'ITEM':>5} {'TRANSITION':<26} {'FEE':>7}  NOTE"
    )
    print("-" * 104)
    for row in rows:
        transition = f"{row['from_state']} -> {row['to_state']}"
        action = ACTION_LABELS.get(row["action"], row["action"])
        print(
            f"{row['occurred_on']:<12} {action:<24} "
            f"{row['item_id']:>5} {transition:<26} {row['fee']:>7}  {row['note']}"
        )


def cmd_stats(args, wiring, repository) -> None:
    counters = repository.counters()
    if not counters:
        print("(no statistics yet)")
        return
    print("AGGREGATED STATISTICS")
    print("-" * 44)
    for name, value in counters:
        print(f"  {name:<30} {value:>10}")


def cmd_rules(args, wiring, repository) -> None:
    print(f"CIRCULATION RULES BY MEDIA TYPE (amounts in {CURRENCY})")
    print("-" * 94)
    print(
        f"{'TYPE':<10} {'LENDABLE':<9} {'LOAN PERIOD':>12} {'EXTENSIONS':>11} "
        f"{'REPLACEMENT':>12}  LATE FEE"
    )
    examples = [1, 5, 20]
    for media_type, policy in all_policies().items():
        fees = ", ".join(f"{d}d: {policy.late_fee(d)}" for d in examples)
        print(
            f"{media_type.label:<10} "
            f"{('yes' if policy.lendable else 'no'):<9} "
            f"{str(policy.loan_period_days) + ' days':>12} "
            f"{str(policy.max_extensions) + 'x':>11} "
            f"{policy.replacement_fee:>12}  {fees}"
        )
    print(
        "\nThe membership multiplier is applied on top of the late fee "
        "(student x0.5, senior x0.75)."
    )


def cmd_states(args, wiring, repository) -> None:
    print("STATES AND THE ACTIONS ALLOWED IN THEM")
    print("-" * 72)
    print(f"{'STATE':<14} ALLOWED ACTIONS")
    for state_code, state_class in state_classes().items():
        labels = ", ".join(
            ACTION_VERBS.get(action, action) for action in state_class.allowed_actions()
        )
        print(f"{state_code.label:<14} {labels or '(none - terminal state)'}")
    print("\nAny action not listed above is not allowed in that state.")


def cmd_reserve(args, wiring, repository) -> None:
    print_event(wiring.service.reserve(args.item_id, args.member_id, _parse_today(args.today)))


def cmd_cancel_reservation(args, wiring, repository) -> None:
    print_event(wiring.service.cancel_reservation(args.item_id, _parse_today(args.today)))


def cmd_borrow(args, wiring, repository) -> None:
    print_event(wiring.service.borrow(args.item_id, args.member_id, _parse_today(args.today)))


def cmd_extend(args, wiring, repository) -> None:
    print_event(wiring.service.extend(args.item_id, _parse_today(args.today)))


def cmd_return(args, wiring, repository) -> None:
    print_event(wiring.service.return_item(args.item_id, _parse_today(args.today)))


def cmd_report_lost(args, wiring, repository) -> None:
    print_event(wiring.service.report_lost(args.item_id, _parse_today(args.today)))


def cmd_check_overdue(args, wiring, repository) -> None:
    today = _parse_today(args.today)
    events = wiring.service.check_overdue(today)
    if not events:
        print(f"[OK] {today}: no overdue loans.")
        return
    print(f"[OK] {today}: {len(events)} loan(s) became overdue.")
    for event in events:
        print_event(event)


def cmd_demo(args, wiring, repository) -> None:  # pragma: no cover - interactive
    from .demo import run_demo

    run_demo(db_path=args.demo_db)


# ----------------------------------------------------------------------
# Arguments
# ----------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Library lending system",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python main.py init\n"
            "  python main.py demo                      # the full scenario\n"
            "  python main.py borrow 4 2 --today 2026-11-02\n"
            "  python main.py extend 4 --today 2026-11-05\n"
            "  python main.py check-overdue --today 2026-12-05\n"
            "  python main.py return 4 --today 2026-12-05\n"
            "  python main.py rules\n"
            "  python main.py states\n"
            "  python main.py log\n"
        ),
    )
    parser.add_argument("--db", default=DEFAULT_DB, help=f"database file (default: {DEFAULT_DB})")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name: str, handler, help_text: str):
        sub = subparsers.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(handler=handler)
        return sub

    sub = add("init", cmd_init, "Create the database and load the demo seed data")
    sub.add_argument("--force", action="store_true", help="load even if data is present")

    sub = add("items", cmd_items, "List items")
    sub.add_argument("--state", help="filter by state (available, reserved, borrowed, overdue, lost)")
    sub.add_argument("--type", help="filter by media type (book, dvd, magazine)")

    add("members", cmd_members, "List members")

    sub = add("loans", cmd_loans, "List loans")
    sub.add_argument("--active", action="store_true", help="open loans only")

    sub = add("log", cmd_log, "Audit log: every action that happened")
    sub.add_argument("-n", "--limit", type=int, default=20, help="how many rows (default: 20)")

    add("stats", cmd_stats, "Aggregated statistics")
    add("rules", cmd_rules, "Circulation rules by media type")
    add("states", cmd_states, "States and the actions allowed in them")

    def add_with_today(name: str, handler, help_text: str):
        sub = add(name, handler, help_text)
        sub.add_argument(
            "--today",
            help="date of the action in YYYY-MM-DD form (default: today)",
        )
        return sub

    sub = add_with_today("reserve", cmd_reserve, "Reserve an item for a member")
    sub.add_argument("item_id", type=int, metavar="ITEM_ID")
    sub.add_argument("member_id", type=int, metavar="MEMBER_ID")

    sub = add_with_today("cancel-reservation", cmd_cancel_reservation, "Cancel a reservation")
    sub.add_argument("item_id", type=int, metavar="ITEM_ID")

    sub = add_with_today("borrow", cmd_borrow, "Borrow an item")
    sub.add_argument("item_id", type=int, metavar="ITEM_ID")
    sub.add_argument("member_id", type=int, metavar="MEMBER_ID")

    sub = add_with_today("extend", cmd_extend, "Extend a loan")
    sub.add_argument("item_id", type=int, metavar="ITEM_ID")

    sub = add_with_today("return", cmd_return, "Return an item (with a fee if applicable)")
    sub.add_argument("item_id", type=int, metavar="ITEM_ID")

    sub = add_with_today("report-lost", cmd_report_lost, "Report an item as lost")
    sub.add_argument("item_id", type=int, metavar="ITEM_ID")

    add_with_today("check-overdue", cmd_check_overdue, "End of day: mark overdue loans")

    sub = add("demo", cmd_demo, "Run the full scenario")
    sub.add_argument("--demo-db", default="demo.db", help="the demo database (default: demo.db)")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    # The demo builds its own database, so it does not need this connection.
    if args.command == "demo":  # pragma: no cover - interactive
        args.handler(args, None, None)
        return 0

    connection = database.connect(args.db)
    try:
        database.init_schema(connection)
        buffer = MessageBuffer()
        wiring = container.build(connection, notifier=buffer)
        try:
            args.handler(args, wiring, wiring.repository)
            buffer.flush()
        except LibraryError as error:
            buffer.messages.clear()
            print(f"[ERROR] {error}", file=sys.stderr)
            return 1
        except ValueError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return 1
    finally:
        connection.close()
    return 0
