"""Data access: SQL rows <-> domain objects.

This layer only moves data around, it makes no business decisions. It exists
because the layering requires it: without it SQL would leak into the domain and
the presentation layer. Its responsibility is deliberately narrow - no lazy
loading, no cache, no unit of work.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional, Sequence, Tuple

from ..domain.enums import CirculationState, MediaType, MemberCategory
from ..domain.errors import NotFoundError
from ..domain.models import Item, Loan, Member

ISO = "%Y-%m-%d"


def _to_date(value: Optional[str]) -> Optional[date]:
    return date.fromisoformat(value) if value else None


def _from_date(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value else None


class LibraryRepository:
    """Access to the library data over a single SQLite connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._conn = connection

    @property
    def connection(self) -> sqlite3.Connection:
        """The raw connection (for schema and seed data operations)."""
        return self._conn

    # ------------------------------------------------------------------
    # Transaction handling
    #
    # Simplification: one use case = one transaction. The service calls commit
    # at the end of the action, so nothing is written when a state rejects the
    # action. A separate unit of work class would be overkill here.
    # ------------------------------------------------------------------

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    # ------------------------------------------------------------------
    # Members
    # ------------------------------------------------------------------

    def get_member(self, member_id: int) -> Member:
        row = self._conn.execute(
            "SELECT id, name, category FROM members WHERE id = ?", (member_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"No member with id #{member_id}.")
        return self._map_member(row)

    def list_members(self) -> List[Member]:
        rows = self._conn.execute(
            "SELECT id, name, category FROM members ORDER BY id"
        ).fetchall()
        return [self._map_member(row) for row in rows]

    # ------------------------------------------------------------------
    # Items
    # ------------------------------------------------------------------

    def get_item(self, item_id: int) -> Item:
        row = self._conn.execute(
            "SELECT id, title, author, media_type, state, reserved_for "
            "FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"No item with id #{item_id}.")
        return self._map_item(row)

    def list_items(
        self,
        state: Optional[CirculationState] = None,
        media_type: Optional[MediaType] = None,
    ) -> List[Item]:
        sql = (
            "SELECT id, title, author, media_type, state, reserved_for FROM items"
        )
        conditions: List[str] = []
        params: List[object] = []
        if state is not None:
            conditions.append("state = ?")
            params.append(state.code)
        if media_type is not None:
            conditions.append("media_type = ?")
            params.append(media_type.code)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY id"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._map_item(row) for row in rows]

    def save_item(self, item: Item) -> None:
        self._conn.execute(
            "UPDATE items SET title = ?, author = ?, media_type = ?, state = ?, "
            "reserved_for = ? WHERE id = ?",
            (
                item.title,
                item.author,
                item.media_type.code,
                item.state_code.code,
                item.reserved_for,
                item.id,
            ),
        )

    def add_item(self, title: str, author: str, media_type: MediaType) -> Item:
        cursor = self._conn.execute(
            "INSERT INTO items (title, author, media_type, state) VALUES (?, ?, ?, ?)",
            (title, author, media_type.code, CirculationState.AVAILABLE.code),
        )
        return Item(
            id=int(cursor.lastrowid),
            title=title,
            author=author,
            media_type=media_type,
            state_code=CirculationState.AVAILABLE,
        )

    # ------------------------------------------------------------------
    # Loans
    # ------------------------------------------------------------------

    def find_active_loan(self, item_id: int) -> Optional[Loan]:
        row = self._conn.execute(
            "SELECT id, item_id, member_id, borrowed_on, due_on, returned_on, "
            "extensions, fee FROM loans "
            "WHERE item_id = ? AND returned_on IS NULL",
            (item_id,),
        ).fetchone()
        return self._map_loan(row) if row else None

    def insert_loan(self, loan: Loan) -> Loan:
        cursor = self._conn.execute(
            "INSERT INTO loans (item_id, member_id, borrowed_on, due_on, "
            "returned_on, extensions, fee) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                loan.item_id,
                loan.member_id,
                _from_date(loan.borrowed_on),
                _from_date(loan.due_on),
                _from_date(loan.returned_on),
                loan.extensions,
                loan.fee,
            ),
        )
        loan.id = int(cursor.lastrowid)
        return loan

    def update_loan(self, loan: Loan) -> None:
        if loan.id is None:
            raise ValueError("The loan has no id yet; insert it first.")
        self._conn.execute(
            "UPDATE loans SET due_on = ?, returned_on = ?, extensions = ?, fee = ? "
            "WHERE id = ?",
            (
                _from_date(loan.due_on),
                _from_date(loan.returned_on),
                loan.extensions,
                loan.fee,
                loan.id,
            ),
        )

    def list_loans(self, active_only: bool = False) -> List[Loan]:
        sql = (
            "SELECT id, item_id, member_id, borrowed_on, due_on, returned_on, "
            "extensions, fee FROM loans"
        )
        if active_only:
            sql += " WHERE returned_on IS NULL"
        sql += " ORDER BY id"
        return [self._map_loan(row) for row in self._conn.execute(sql).fetchall()]

    def item_ids_with_overdue_loans(self, today: date) -> List[int]:
        """Ids of the items that should be marked overdue.

        Deliberately narrowed to the `borrowed` state, so the service always
        asks the state object for a transition that is permitted.
        """
        rows = self._conn.execute(
            "SELECT l.item_id FROM loans l JOIN items i ON i.id = l.item_id "
            "WHERE l.returned_on IS NULL AND l.due_on < ? AND i.state = ? "
            "ORDER BY l.item_id",
            (today.isoformat(), CirculationState.BORROWED.code),
        ).fetchall()
        return [int(row["item_id"]) for row in rows]

    # ------------------------------------------------------------------
    # Audit log
    # ------------------------------------------------------------------

    def append_log(
        self,
        occurred_on: date,
        action: str,
        item_id: Optional[int],
        member_id: Optional[int],
        from_state: CirculationState,
        to_state: CirculationState,
        fee: int,
        note: str = "",
    ) -> None:
        self._conn.execute(
            "INSERT INTO activity_log (occurred_on, action, item_id, member_id, "
            "from_state, to_state, fee, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                occurred_on.isoformat(),
                action,
                item_id,
                member_id,
                from_state.code,
                to_state.code,
                fee,
                note,
            ),
        )

    def list_log(self, limit: int = 20) -> List[sqlite3.Row]:
        return self._conn.execute(
            "SELECT occurred_on, action, item_id, member_id, from_state, to_state, "
            "fee, note FROM activity_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Counters
    # ------------------------------------------------------------------

    def increment_counter(self, name: str, amount: int = 1) -> None:
        self._conn.execute(
            "INSERT INTO counters (name, value) VALUES (?, ?) "
            "ON CONFLICT (name) DO UPDATE SET value = value + excluded.value",
            (name, amount),
        )

    def counters(self) -> Sequence[Tuple[str, int]]:
        rows = self._conn.execute(
            "SELECT name, value FROM counters ORDER BY name"
        ).fetchall()
        return [(row["name"], int(row["value"])) for row in rows]

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    @staticmethod
    def _map_member(row: sqlite3.Row) -> Member:
        return Member(
            id=int(row["id"]),
            name=row["name"],
            category=MemberCategory.from_code(row["category"]),
        )

    @staticmethod
    def _map_item(row: sqlite3.Row) -> Item:
        return Item(
            id=int(row["id"]),
            title=row["title"],
            author=row["author"],
            media_type=MediaType.from_code(row["media_type"]),
            state_code=CirculationState.from_code(row["state"]),
            reserved_for=row["reserved_for"],
        )

    @staticmethod
    def _map_loan(row: sqlite3.Row) -> Loan:
        return Loan(
            id=int(row["id"]),
            item_id=int(row["item_id"]),
            member_id=int(row["member_id"]),
            borrowed_on=_to_date(row["borrowed_on"]),
            due_on=_to_date(row["due_on"]),
            returned_on=_to_date(row["returned_on"]),
            extensions=int(row["extensions"]),
            fee=int(row["fee"]),
        )
