"""Database connection, schema and demo seed data."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable, Tuple

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(db_path: str) -> sqlite3.Connection:
    """Open a connection.

    The connection is created by the entry point and handed to the layers,
    which is why the tests can run against `:memory:` while the demo uses a
    file of its own.
    """
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_schema(connection: sqlite3.Connection) -> None:
    """Create the schema (idempotent: CREATE TABLE IF NOT EXISTS)."""
    connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    connection.commit()


#: (name, category code)
DEMO_MEMBERS: Tuple[Tuple[str, str], ...] = (
    ("Anna Clarke", "student"),
    ("Peter Hale", "adult"),
    ("Maria Doyle", "senior"),
)

#: (title, author, media type code)
DEMO_ITEMS: Tuple[Tuple[str, str, str], ...] = (
    ("The Lord of the Rings", "J. R. R. Tolkien", "book"),
    ("Pride and Prejudice", "Jane Austen", "book"),
    ("Moby-Dick", "Herman Melville", "book"),
    ("The Matrix", "The Wachowskis", "dvd"),
    ("Star Wars: A New Hope", "George Lucas", "dvd"),
    ("National Geographic 2026/3", "", "magazine"),
)


def seed_demo_data(connection: sqlite3.Connection, force: bool = False) -> bool:
    """Load the demo seed data.

    Only loads when the table is empty (or `force=True`), so running `init`
    several times does not duplicate the stock.

    :return: True if data was loaded.
    """
    already = connection.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    if already and not force:
        return False

    connection.executemany(
        "INSERT INTO members (name, category) VALUES (?, ?)", DEMO_MEMBERS
    )
    connection.executemany(
        "INSERT INTO items (title, author, media_type, state) VALUES (?, ?, ?, 'available')",
        DEMO_ITEMS,
    )
    connection.commit()
    return True


def reset(db_path: str) -> None:
    """For the demo: delete an existing database file."""
    path = Path(db_path)
    if path.exists():
        path.unlink()


def table_names(connection: sqlite3.Connection) -> Iterable[str]:  # pragma: no cover
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    )
    return [row["name"] for row in rows]
