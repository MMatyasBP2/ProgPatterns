"""Scripted scenario: one day at the library lending desk.

Works with fixed dates so that the due dates and the late fees are
predictable and repeatable.

Run it with:  python main.py demo
"""

from __future__ import annotations

from datetime import date
from typing import Callable

from .. import container
from ..domain.errors import LibraryError
from ..persistence import database
from .cli import MessageBuffer, print_event, print_items

# Fixed dates, so the fees stay predictable and repeatable.
DAY_START = date(2026, 11, 2)
DAY_CLOSING = date(2026, 12, 5)

WIDTH = 78


def _banner(text: str) -> None:
    print()
    print("=" * WIDTH)
    print(text)
    print("=" * WIDTH)


def _step(number: int, text: str) -> None:
    print()
    print(f"--- {number:02d}. {text}")


def _expect_failure(label: str, action: Callable[[], object]) -> None:
    """A step that the system is supposed to reject."""
    try:
        action()
    except LibraryError as error:
        print(f"[REJECTED] {label}")
        print(f"           {type(error).__name__}: {error}")
    else:  # pragma: no cover - this would mean a logic error
        print(f"[UNEXPECTED] The action succeeded but should have failed: {label}")


def run_demo(db_path: str = "demo.db") -> None:
    """Run the whole scenario on a clean database."""
    database.reset(db_path)
    connection = database.connect(db_path)
    try:
        database.init_schema(connection)
        database.seed_demo_data(connection)

        buffer = MessageBuffer()
        wiring = container.build(connection, notifier=buffer)
        service = wiring.service
        repository = wiring.repository

        def run(label: str, action: Callable[[], object]) -> None:
            event = action()
            print_event(event)
            buffer.flush()

        _banner(
            "LIBRARY LENDING SYSTEM - SAMPLE SCENARIO\n"
            f"Opening day: {DAY_START}   End of day: {DAY_CLOSING}\n"
            f"Database: {db_path}"
        )

        print("\nStarting stock:")
        print_items(repository.list_items(), repository)

        # ------------------------------------------------------------------
        _banner(f"PART I - AT THE LENDING DESK ({DAY_START})")

        _step(1, "A magazine is requested for loan (reading room only)")
        _expect_failure(
            "borrow 6 1  (National Geographic)",
            lambda: service.borrow(6, 1, DAY_START),
        )

        _step(2, "A DVD is lent to Peter Hale")
        run("borrow 4 2", lambda: service.borrow(4, 2, DAY_START))

        _step(3, "A book is lent to Anna Clarke")
        run("borrow 1 1", lambda: service.borrow(1, 1, DAY_START))

        # ------------------------------------------------------------------
        _banner("PART II - EXTENSION")

        _step(4, "Peter Hale extends the DVD loan")
        run("extend 4", lambda: service.extend(4, DAY_START))

        _step(5, "He tries to extend the same DVD a second time")
        _expect_failure("extend 4", lambda: service.extend(4, DAY_START))

        # ------------------------------------------------------------------
        _banner(f"PART III - END OF DAY ({DAY_CLOSING})")

        _step(6, "Loans past their due date are marked overdue")
        for event in service.check_overdue(DAY_CLOSING):
            print_event(event)
        buffer.flush()

        _step(7, "Someone tries to extend an overdue loan")
        _expect_failure("extend 4", lambda: service.extend(4, DAY_CLOSING))

        # ------------------------------------------------------------------
        _banner("PART IV - RETURNS AND LATE FEES")

        _step(8, "The DVD is returned (200 per day, but at most 3000)")
        run("return 4", lambda: service.return_item(4, DAY_CLOSING))

        _step(9, "The book is returned (50 per day, half price for a student)")
        run("return 1", lambda: service.return_item(1, DAY_CLOSING))

        # ------------------------------------------------------------------
        _banner("PART V - RESERVATION")

        _step(10, "An item is reserved for Peter Hale")
        run("reserve 3 2", lambda: service.reserve(3, 2, DAY_CLOSING))

        _step(11, "Another member asks for the reserved item")
        _expect_failure("borrow 3 1", lambda: service.borrow(3, 1, DAY_CLOSING))

        _step(12, "The reserving member picks it up")
        run("borrow 3 2", lambda: service.borrow(3, 2, DAY_CLOSING))

        # ------------------------------------------------------------------
        _banner("PART VI - LOST ITEM")

        _step(13, "Maria Doyle reports that she lost the book she borrowed")
        run("borrow 2 3", lambda: service.borrow(2, 3, DAY_CLOSING))
        run("report-lost 2", lambda: service.report_lost(2, DAY_CLOSING))

        _step(14, "Someone tries to borrow the lost item")
        _expect_failure("borrow 2 1", lambda: service.borrow(2, 1, DAY_CLOSING))

        # ------------------------------------------------------------------
        _banner("PART VII - END OF DAY REPORT")

        print("\nAudit log (last 15 entries):")
        print()
        from .cli import cmd_log  # local import to avoid a circular import

        class _Args:
            limit = 15

        cmd_log(_Args(), wiring, repository)

        print("\nAggregated statistics:")
        print()
        for name, value in repository.counters():
            print(f"  {name:<30} {value:>10}")

        print("\nStock at closing time:")
        print_items(repository.list_items(), repository)

        _banner(
            "END OF SCENARIO\n"
            f"The database was kept: {db_path}\n"
            f"Explore it further, e.g.:  python main.py --db {db_path} items\n"
            f"                           python main.py --db {db_path} log -n 30"
        )
    finally:
        connection.close()
