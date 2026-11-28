# Library lending system

A console application in Python with an SQLite database and a layered
architecture. It keeps the lending records of a small library.

> The design patterns used in the program are described in a separate
> document: **[PATTERNS.md](PATTERNS.md)**.

---

## 1. Running it

No external dependencies, only the Python standard library (3.8 or newer).

```bash
python main.py init          # database + demo seed data
python main.py demo          # full scenario of one day at the library
python main.py --help        # every command
```

Tests (70 of them):

```bash
python -m unittest discover -s tests -t .
```

Looking at the stock and the rules:

```bash
python main.py items         # items and their state
python main.py members       # members and their fee multiplier
python main.py rules         # circulation rules by media type
python main.py states        # states and the actions allowed in them
python main.py log           # audit log
python main.py stats         # aggregated statistics
```

A manual scenario. The `--today` option simulates any date - **it is worth
always passing it**, otherwise the current date is used and the late fees are
not reproducible:

```bash
python main.py reserve 1 1 --today 2026-11-02     # reserve for Anna Clarke
python main.py borrow 1 1 --today 2026-11-02      # lend the book (+21 days)
python main.py borrow 4 2 --today 2026-11-02      # lend the DVD (+7 days)
python main.py extend 4 --today 2026-11-05        # extend
python main.py check-overdue --today 2026-12-05   # end of day
python main.py return 4 --today 2026-12-05        # return with a late fee
python main.py report-lost 5 --today 2026-12-05   # report as lost
```

Every command can use its own database file: `python main.py --db mine.db items`.
Note that `--db` is a global option, so it must come **before** the command.

---

## 2. What the application does

- keeps track of items (book, DVD, magazine) and members,
- reservation, lending, extension, return, loss reporting,
- end of day: marking loans that passed their due date as overdue,
- late fee and replacement fee calculation, with the membership discount,
- audit log, member notifications, aggregated statistics.

### Circulation rules

| Type | Lendable | Loan period | Extensions | Late fee | Replacement |
|---|---|---|---|---|---|
| Book | yes | 21 days | max 2x | 50 / day | 5000 |
| DVD | yes | 7 days | max 1x | 200 / day, **at most 3000** | 8000 |
| Magazine | **no** (reading room) | - | - | - | - |

The membership multiplier is applied on top of the late fee: student x0.5,
adult x1.0, senior x0.75. All amounts are in `credits`.

### States

An item is always in one of five states, and each state allows a different set
of actions:

```mermaid
stateDiagram-v2
    [*] --> Available
    Available --> Reserved : reserve
    Reserved --> Available : cancel reservation
    Reserved --> OnLoan : borrow (reserving member only)
    Available --> OnLoan : borrow
    OnLoan --> OnLoan : extend
    OnLoan --> Available : return
    OnLoan --> Overdue : end of day
    Overdue --> Available : return (with fee)
    Available --> Lost : report lost
    OnLoan --> Lost : report lost (replacement fee)
    Overdue --> Lost : report lost (replacement fee)
```

An overdue loan **cannot be extended**, and `Lost` is a terminal state.

---

## 3. Architecture

A layered architecture where the dependencies always point **inwards**, towards
the domain. The domain layer knows nothing about the database or the console.

```mermaid
flowchart TD
    CLI["presentation<br/>cli.py, demo.py"]
    APP["application<br/>circulation_service.py, events.py, observers.py"]
    DOM["domain<br/>states.py, policies.py, context.py, models.py"]
    PER["persistence<br/>repository.py, database.py, schema.sql"]
    DB[("SQLite<br/>library.db")]

    CLI --> APP
    APP --> DOM
    APP --> PER
    PER --> DOM
    PER --> DB
```

Composition root: [`library/container.py`](library/container.py). This is the one
and only place that decides which components are assembled into the
application. Every class receives its dependencies in its constructor, so there
is no globally reachable service and the tests work with an in-memory database.

**Transaction handling:** one use case = one transaction. The service commits at
the end of the action and rolls back on any error, so a rejected action writes
nothing - no log, no counters.

One small simplification: **writes** always go through the service (that is
where the transaction handling lives), while **read-only** listings are
requested by the CLI straight from the repository. An empty pass-through
service layer would add nothing for those.

---

## 4. Data model

```mermaid
erDiagram
    MEMBERS ||--o{ LOANS : "borrows"
    ITEMS   ||--o{ LOANS : "is lent"
    MEMBERS ||--o{ ITEMS : "reserves"
    ITEMS   ||--o{ ACTIVITY_LOG : "events"

    MEMBERS { int id PK; text name; text category }
    ITEMS { int id PK; text title; text media_type; text state; int reserved_for FK }
    LOANS { int id PK; int item_id FK; int member_id FK; text borrowed_on; text due_on; text returned_on; int extensions; int fee }
    ACTIVITY_LOG { int id PK; text occurred_on; text action; text from_state; text to_state; int fee }
    COUNTERS { text name PK; int value }
```

The `items.state` column stores only the state *code*. When an item is loaded,
it receives its own state object of the matching class from `domain/states.py`,
and from then on every action is delegated to that object. A partial unique index on
the `loans` table guarantees that an item can have at most one open loan at a
time. Dates are stored as ISO-8601 text.

---

## 5. Tests

```
tests/test_policies.py   - the circulation rules and the fee calculation
tests/test_states.py     - the full transition matrix (5 states x 7 actions)
tests/test_observers.py  - event dispatch, unsubscribing, fault tolerance
tests/test_service.py    - end to end, against a real SQLite database
```

70 tests in total, with no external dependencies:

```bash
python -m unittest discover -s tests -t .
```

---

## 6. File layout

```
ProgPatterns/
├── main.py                          entry point
├── README.md                        this file
├── PATTERNS.md                      description of the design patterns
├── Library_Lending_System.pptx      the presentation
├── library/
│   ├── container.py                 composition root
│   ├── domain/                      business rules, knows nothing about the DB
│   │   ├── enums.py                 media type, member category, state code
│   │   ├── errors.py                domain errors
│   │   ├── models.py                Item, Member, Loan
│   │   ├── policies.py              circulation rules per media type
│   │   ├── states.py                states and the actions they allow
│   │   └── context.py               the context of one action
│   ├── application/
│   │   ├── circulation_service.py   use cases, transaction handling
│   │   ├── events.py                event + dispatch
│   │   └── observers.py             audit log, notification, statistics
│   ├── persistence/
│   │   ├── database.py              connection, schema, seed data
│   │   ├── repository.py            data access
│   │   └── schema.sql
│   └── presentation/
│       ├── cli.py                   command line interface
│       └── demo.py                  sample scenario
└── tests/                           70 tests
```
