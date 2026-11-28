-- Library lending system - SQLite schema
--
-- Dates are stored as ISO-8601 text (YYYY-MM-DD), because SQLite has no
-- dedicated date type and this format sorts and compares correctly.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS members (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    category TEXT NOT NULL              -- MemberCategory.code
);

CREATE TABLE IF NOT EXISTS items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    author       TEXT NOT NULL DEFAULT '',
    media_type   TEXT NOT NULL,         -- MediaType.code
    state        TEXT NOT NULL,         -- CirculationState.code
    reserved_for INTEGER REFERENCES members (id)
);

CREATE TABLE IF NOT EXISTS loans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id     INTEGER NOT NULL REFERENCES items (id),
    member_id   INTEGER NOT NULL REFERENCES members (id),
    borrowed_on TEXT    NOT NULL,
    due_on      TEXT    NOT NULL,
    returned_on TEXT,                   -- NULL while the loan is open
    extensions  INTEGER NOT NULL DEFAULT 0,
    fee         INTEGER NOT NULL DEFAULT 0
);

-- An item can have at most one open loan at a time.
CREATE UNIQUE INDEX IF NOT EXISTS idx_loans_one_open_per_item
    ON loans (item_id) WHERE returned_on IS NULL;

-- Every successful action leaves one row here.
CREATE TABLE IF NOT EXISTS activity_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_on TEXT    NOT NULL,
    action      TEXT    NOT NULL,
    item_id     INTEGER REFERENCES items (id),
    member_id   INTEGER REFERENCES members (id),
    from_state  TEXT,
    to_state    TEXT,
    fee         INTEGER NOT NULL DEFAULT 0,
    note        TEXT    NOT NULL DEFAULT ''
);

-- Aggregated counters for the end-of-day report.
CREATE TABLE IF NOT EXISTS counters (
    name  TEXT    PRIMARY KEY,
    value INTEGER NOT NULL DEFAULT 0
);
