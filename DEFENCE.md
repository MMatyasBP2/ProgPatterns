# Defence notes — benchmark against the course samples

This document compares the implementation in this repository with the reference
samples of the course (`Design_patterns`, C#: `Strategy/`, `State/`,
`Observer/`, and the patterns that were considered and rejected). It exists so
that any question can be answered immediately, with a concrete reference.

**How to use it:** section 1 shows the role-by-role mapping (this is what proves
the pattern is really there), section 2 lists the deliberate deviations with
their justification, section 3 is a list of ready answers to likely questions,
and section 4 covers the course samples that were *not* used.

Related documents: [PATTERNS.md](PATTERNS.md) (where and why each pattern is
implemented), [README.md](README.md) (how to run the program).

---

## 1. Role-by-role mapping

### 1.1 Strategy — course sample: `Strategy/` (`Aggregation`)

| GoF role | Course sample (C#) | This project (Python) |
|---|---|---|
| Strategy (interface) | `interface Aggregation` — `GetAggregatedValue(List<int>)` | `CirculationPolicy` (ABC) — `late_fee(days_late)` · `policies.py:40` |
| Concrete strategy | `AddAggregation` | `BookPolicy` — linear · `policies.py:70` |
| Concrete strategy | `MultiplyAggregation` | `DvdPolicy` — capped · `policies.py:84` |
| Concrete strategy | `AverageAggregation` | `MagazinePolicy` — not lendable · `policies.py:99` |
| Context (holds the strategy) | `Aggregator.aggregationMethod` | `CirculationContext.policy` · `context.py:28` |
| Delegating call | `Aggregator.GetAggregatedValue()` → `aggregationMethod.GetAggregatedValue()` | `CirculationContext.late_fee()` → `policy.late_fee()` · `context.py:107` |
| Strategy selection | constructor / `SetAggregationMethod()` | `policy_for(media_type)` · `policies.py:120` |

Side by side, the varying algorithm:

```csharp
// AverageAggregation.cs (course sample)
public int GetAggregatedValue(List<int> values)
{
    int sum = 0;
    foreach (int value in values) { sum += value; }
    int avg = 0;
    if (sum != 0) { avg = sum / values.Count; }
    return avg;
}
```

```python
# DvdPolicy (this project) - a capped formula, which BookPolicy does not have
def late_fee(self, days_late: int) -> int:
    return min(max(0, days_late) * self.DAILY_FEE, self.FEE_CAP)
```

And the context delegating instead of calculating:

```csharp
// Aggregator.cs
public int GetAggregatedValue(List<int> values)
{
    return aggregationMethod.GetAggregatedValue(values);
}
```

```python
# CirculationContext.late_fee()
loan = self.require_active_loan()
raw_fee = self.policy.late_fee(loan.days_late(self.today))
return self.apply_member_discount(raw_fee)
```

### 1.2 State — course sample: `State/` (`Account`)

| GoF role | Course sample (C#) | This project (Python) |
|---|---|---|
| State (abstract) | `abstract class State` — `Deposit`, `Withdraw`, `PayInterest` | `ItemState` (ABC) — 7 actions · `states.py:53` |
| Concrete state | `SilverState` (the default) | `AvailableState` · `states.py:118` |
| Concrete state | `RedState` | `ReservedState` · `states.py:139` |
| Concrete state | `GoldState` | `BorrowedState` · `states.py:159` |
| Concrete state | — | `OverdueState` · `states.py:193` |
| Concrete state | — | `LostState` (terminal, empty) · `states.py:212` |
| Context (holds the state) | `Account.state` + `State` property | `Item.state_code` + `CirculationContext` · `context.py:28` |
| Delegation from the context | `Account.Deposit()` → `state.Deposit()` | `CirculationService._execute()` → `state_for(...).borrow(ctx, member)` · `circulation_service.py:144` |
| Transition | `account.State = new SilverState(this)` inside `StateChangeCheck()` | `ctx.transition_to(CirculationState.RESERVED)` · `context.py:75` |

Both implementations let **the state itself** decide and trigger the
transition — this is the essence of the pattern, and it is identical in the two:

```csharp
// SilverState.cs - the state performs the transition
private void StateChangeCheck()
{
    if (balance < lowerLimit)      { account.State = new RedState(this); }
    else if (balance > upperLimit) { account.State = new GoldState(this); }
}
```

```python
# AvailableState.borrow() - the state performs the transition
def borrow(self, ctx, member):
    ctx.require_lendable()
    ctx.open_loan(member)
    ctx.transition_to(CirculationState.BORROWED)
```

### 1.3 Observer — course sample: `Observer/` (`Stock`)

| GoF role | Course sample (C#) | This project (Python) |
|---|---|---|
| Observer (interface) | `interface Subscriber` — `Update(Stock)` | `CirculationObserver` (ABC) — `update(event)` · `events.py:91` |
| Subject | `Stock` — `subscribers` list | `CirculationEventPublisher` · `events.py:103` |
| Attach | `Stock.Attach(subscriber)` | `publisher.attach(observer)` · `events.py:109` |
| Detach | `Stock.Detach(subscriber)` | `publisher.detach(observer)` · `events.py:113` |
| Notify | `Stock.Notify()` | `publisher.notify(event)` · `events.py:121` |
| Concrete observer | `Investor` | `AuditLogObserver` · `observers.py:17` |
| Concrete observer | — | `NotificationObserver` · `observers.py:49` |
| Concrete observer | — | `StatisticsObserver` · `observers.py:86` |
| Registration | `ibm.Attach(investor1)` in `Program.Main` | `container.py:52–54` (composition root) |

The dispatch loop is the same shape:

```csharp
// Stock.cs
public void Notify()
{
    foreach (Subscriber subscriber in subscribers)
    {
        subscriber.Update(this);
    }
}
```

```python
# CirculationEventPublisher.notify()
for observer in self._observers:
    try:
        observer.update(event)
    except Exception as exc:
        print(f"[WARNING] Subscriber {observer.name} reported an error: {exc}",
              file=sys.stderr)
```

---

## 2. Deliberate deviations, and why

Each of these is a conscious decision, not an oversight. If asked, the short
answer is in the last column.

| # | Course sample | This project | Why |
|---|---|---|---|
| 1 | `abstract class State` — every concrete state **must** implement all three actions | `ItemState` provides a **rejecting default**; states override only what they allow | With 5 states × 7 actions = 35 cases, "must implement everything" means 35 method bodies, most of which only refuse. With a rejecting default, a forgotten action is automatically forbidden instead of silently wrong. `LostState` becomes an empty class. |
| 2 | `RedState.Withdraw()` refuses by **printing a message** | the base class raises `IllegalTransitionError` | A domain layer must not write to the console (it has no UI), and the caller must be able to detect the refusal. The CLI turns the exception into `[ERROR] ...` and a non-zero exit code. |
| 3 | `Subscriber.Update(Stock stock)` receives the **subject** (pull model) | `CirculationObserver.update(event)` receives an immutable **event** (push model) | The interesting data is the *transition that just happened* (`from_state → to_state`, the fee charged). After the action the item no longer holds its previous state, so passing the item would lose exactly the information the log needs. |
| 4 | `Stock` is both the subject and the domain object; `Notify()` fires from the `Price` setter | a separate `CirculationEventPublisher`; `notify()` is called by the service | Seven use cases publish events. If the subject role lived in the domain object, the subscriber list and the dispatch loop would be duplicated. Also the event must go out *after* the change is persisted but *before* commit, so the log and the counters land in the same transaction. |
| 5 | `Stock.Notify()` has no fault isolation | each observer gets its own `try/except` | A loan that has already been carried out must not fail because the statistics broke. Covered by `test_one_failing_subscriber_does_not_block_the_others`. |
| 6 | `Aggregator.SetAggregationMethod()` allows swapping the strategy at runtime | no setter; `policy_for(media_type)` resolves it | The rule set is determined by the item's media type. A DVD must not be charged by book rules — a setter would make an invalid state reachable. The strategy is still selected at runtime, just not arbitrarily. |
| 7 | `RedState` etc. carry data (`balance`) and are instantiated per transition | state and policy objects are **stateless and shared** (`_STATES`, `_POLICIES`) | The mutable data lives in the database (`items.state`) and in `CirculationContext`. Stateless state objects can be reused, and all the extrinsic data arrives as a parameter — the same technique as `Character.Display(pointSize)` in the `Flyweight` sample. |
| 8 | `Strategy` interface has exactly one method | `CirculationPolicy` has one abstract method plus four class-level fields | The four fields (`lendable`, `loan_period_days`, `max_extensions`, `replacement_fee`) are *parameters of the same rule set*, not a second responsibility. They always change together with the fee algorithm, and they are never read without it. |

---

## 3. Ready answers to likely questions

### 3.1 "Your `_execute()` is a Template Method — that is a fourth pattern."

**Answer.** Template Method requires inheritance: in the course sample
`DataAccessor` is abstract and `Categories` / `Products` override `Connect`,
`Select`, `Process`, `Disconnect`.

```csharp
// DataAccessor.cs - the course's Template Method
public abstract void Connect();
public abstract void Select();
public abstract void Process(int top);
public abstract void Disconnect();

public void Run(int top)        // the 'Template Method'
{
    Connect(); Select(); Process(top); Disconnect();
}
```

`CirculationService` has **no subclass and no overridable step**. `_execute()` is
a private helper, and the varying part is not an overridden method but a
parameter:

```python
def _execute(self, action, item_id, today, operation, member_id=None):
    ...
    operation(state_for(item.state_code), ctx)   # a callback, not an override
```

To make it a real Template Method I would need seven subclasses of
`CirculationService` (`BorrowService`, `ReturnService`, …), each overriding one
step. That is exactly the superfluous pattern the assignment forbids.

### 3.2 "`policy_for()` and `state_for()` are Factory Methods."

**Answer.** In the course sample a Factory Method is a **hierarchy of creators**
with polymorphic creation:

```csharp
public abstract class CardFactory { public abstract CreditCard GetCreditCard(); }
public class TitaniumFactory : CardFactory { ... return new TitaniumCreditCard(...); }
public class MoneyBackFactory : CardFactory { ... }
```

`policy_for()` creates nothing. It is a dictionary lookup that returns an
**already existing, shared** instance:

```python
_POLICIES = {MediaType.BOOK: BookPolicy(), MediaType.DVD: DvdPolicy(), ...}

def policy_for(media_type):
    return _POLICIES[media_type]
```

There is no creator hierarchy and nothing to subclass. A factory class here
would be empty ceremony around a `dict`.

### 3.3 "Then `_STATES` is a Flyweight — still a fourth pattern."

**Answer.** It is the same *technique*, and I say so openly: shared immutable
instances looked up by key, with the extrinsic data passed as a parameter —
exactly as in the `Flyweight` sample, where `CharacterFactory` caches characters
in a `Dictionary<char, Character>` and `Display(pointSize)` takes the varying
part as an argument.

I do not claim it as one of the three patterns because **Flyweight solves a
memory problem** — thousands of objects that would otherwise be duplicated.
Here there are 5 states and 3 rule sets. The sharing is a *consequence* of the
objects being stateless, not an optimisation. Claiming it would be exactly the
kind of pattern inflation the assignment rules out. (See `PATTERNS.md`,
section 5.)

### 3.4 "Why is the database connection not a Singleton? That is how the course sample does it."

**Answer.** The course sample is correct for its scope: `Database` holds one
fixed in-memory dataset, so one instance is all anyone could want.

```csharp
public static Database GetInstance()
{
    lock (padlock) { if (instance == null) { instance = new Database(); } return instance; }
}
```

In this program the database file is a **runtime parameter**:

- `python main.py --db mine.db items` — any file,
- the demo uses `demo.db` and deletes it on every run,
- the 66 tests each open their own `:memory:` database.

`GetInstance()` has no way to say *which* database, and no way to close and
reopen one. With a Singleton the 66 tests would share one global connection and
leak state into each other; `setUp`/`tearDown` isolation would be impossible.

Instead the connection is created at the entry point and passed in through
constructors (`library/container.py`) — dependency injection, the standard
replacement for Singleton. The benefit is directly visible: the tests run
against an in-memory database with no files and no cleanup.

### 3.5 "The Decorator sample is a library with `Borrowable`. Why no Decorator here?"

This is the most likely question, because the course's Decorator sample uses the
same domain as this project.

**Answer.** In the sample, `Borrowable` wraps a `LibraryItem` and adds lending
to it:

```csharp
public class Borrowable : Decorator
{
    public void BorrowItem(string name) { borrowers.Add(name); libraryItem.NumCopies--; }
    public void ReturnItem(string name) { borrowers.Remove(name); libraryItem.NumCopies++; }
}
```

Three reasons it does not fit here:

1. **A decorator chain needs at least two stackable, optional modifiers.** Here
   there would be exactly one (`Borrowable`), so the chain would never have
   depth. One decorator is just a wrapper.
2. **`BorrowItem` / `ReturnItem` are not on the `LibraryItem` interface.** To
   call them you must hold the concrete `Borrowable` type, so the decorator is
   not transparent. In this program `python main.py items` lists every item
   uniformly, and lendability has to be *queryable* without changing the
   object's type — `MagazinePolicy.lendable = False` does that.
3. **Lending here is a state machine, not a capability bolt-on.** The sample has
   no states: an item is borrowed when its name is in a list. This program has
   five states and seven actions, with a rule about which action is legal when
   (an overdue loan cannot be extended). A Decorator cannot express that; State
   can.

The capability that the sample models with a decorator is in this project a
*rule* (`lendable`), and that rule is part of the Strategy — which is why
borrowing a magazine is refused by `PolicyViolationError` rather than by the
absence of a wrapper.

### 3.6 "Why no Command? The program has commands."

**Answer.** In the course sample Command exists in order to support **undo and a
history**:

```csharp
public interface Command { void Execute(); void Undo(); }

public class CommandContainer   // stores the history, can Undo the last one
```

This domain has no undo: a loan recorded by mistake is corrected by a return,
not by rolling back the action, and the history already exists as the audit log
(`activity_log`, written by `AuditLogObserver`). Without `Undo()` and without
queueing, Command would be an extra layer between `argparse` and the service
that adds nothing. The CLI subcommands are argparse configuration, not command
objects.

### 3.7 "`CirculationPolicy` has fields, not just a method. Is that still Strategy?"

**Answer.** Yes. The varying part is the `late_fee()` algorithm; the four fields
are parameters of the same rule. The test that proves the algorithms really
differ:

```python
# DvdPolicy: 19 x 200 = 3800, but the cap is 3000
self.assertEqual(3000, DvdPolicy().late_fee(19))
# BookPolicy: no cap at all
self.assertEqual(5000, BookPolicy().late_fee(100))
```

If the only difference were the numbers, one parameterised class would do. The
cap exists in one policy and not in the other, so it cannot be a parameter.

### 3.8 "Why does the State base class not use abstract methods?"

**Answer.** Deviation #1 in section 2. Worth adding out loud: the course's
`RedState` already refuses an action —

```csharp
public override void Withdraw(double amount)
{
    Console.WriteLine("No funds available for withdrawal!");
}
```

— so the *intent* is the same. The difference is only that there the refusal has
to be written out by hand in every state, while here it is the default. With 35
combinations that is the difference between 35 hand-written bodies and 16
overridden ones, and a forgotten case fails safe instead of silently allowing
the action.

### 3.9 "Show me that the three patterns are really independent."

**Answer.** Three one-line demonstrations:

| Claim | Command | What it shows |
|---|---|---|
| Strategy is swappable | `python main.py rules` | three different fee formulas, one interface |
| State governs legality | `python main.py extend 1 --today 2026-12-05` | the refusal comes from the base class, not from an `if` |
| Observer is detachable | `container.build(conn, with_observers=False)` | lending still works, the log stays empty |

The third one as a runnable snippet is in `README.md`; the test is
`test_lending_works_without_any_subscribers`.

### 3.10 "What happens to the database if an action is rejected?"

**Answer.** Nothing is written. One use case = one transaction; the service
commits at the end and rolls back on any exception
(`circulation_service.py:163`). Demonstration on a fresh database:

```bash
python main.py --db t.db init
python main.py --db t.db borrow 6 1 --today 2026-11-02   # magazine -> rejected
python main.py --db t.db extend 1 --today 2026-11-02      # wrong state -> rejected
python main.py --db t.db log                              # (the log is empty)
python main.py --db t.db stats                            # (no statistics yet)
```

Test: `test_a_rejected_action_writes_nothing`.

### 3.11 "Is `Repository` not a fourth pattern?"

**Answer.** It is an architectural pattern from the *Patterns of Enterprise
Application Architecture* catalogue, not a GoF behavioural pattern. It is here
because the layering requires it: without it SQL would appear in the domain and
in the presentation layer. Its responsibility is deliberately narrow — no lazy
loading, no cache, no unit of work. See `PATTERNS.md`, section 6.

### 3.12 "Why Python and not C#, like the course samples?"

**Answer.** The assignment allowed SQLite / DuckDB / C# / Python. Python with
`sqlite3` needs no external package at all, so the whole project runs with
`python main.py` and the 66 tests with `python -m unittest` — no build step, no
NuGet restore. The pattern structures are language-independent; section 1 maps
every GoF role onto the same roles in the C# samples.

---

## 4. Course samples that were not used

| Sample | Verdict | One-line reason |
|---|---|---|
| `Strategy` | **used** | three genuinely different fee algorithms |
| `State` | **used** | 5 states × 7 actions, different legality per state |
| `Observer` | **used** | three independent side effects after one action |
| `Decorator` | rejected | only one modifier; lendability is a rule, not a wrapper (3.5) |
| `Singleton` | rejected | the database file is a runtime parameter; tests need isolation (3.4) |
| `Factory` | rejected | no polymorphic creation, only a `dict` lookup (3.2) |
| `TemplateMethod` | rejected | no inheritance, no overridable step (3.1) |
| `Flyweight` | rejected | no memory problem to solve; sharing is a side effect (3.3) |
| `Command` | rejected | no undo, no queue; the audit log is the history (3.6) |
| `Adapter` | not applicable | nothing external to adapt; one data source only |
| `Facade` | not applicable | `CirculationService` is already the only entry point |
| `Composite` | not applicable | items form no tree, there are no item sets |
| `Iterator` | not applicable | Python's own iteration protocol covers it |
| `Memento` | not applicable | no undo; history is in `activity_log` |
| `Mediator`, `Bridge`, `Builder`, `Prototype`, `Proxy`, `ResponsibilityChain`, `Visitor` | not applicable | no corresponding problem in this domain |

---

## 5. Numbers to quote

| Fact | Value |
|---|---|
| Patterns used | 3 (Strategy, State, Observer) |
| Automated tests | 66, all passing |
| External dependencies | 0 (standard library only) |
| Transition matrix covered | 5 states × 7 actions = 35 combinations |
| Lines of Python | ~2870 including tests |
| Pattern markers in the code | 4 (`grep -rn "DESIGN PATTERN" library`) |
| Rejected patterns documented | 5, with reasons |
| Late fee, DVD, 19 days | 19 × 200 = 3800 → capped at **3000** |
| Late fee, book, 12 days, student | 12 × 50 = 600 → ×0.5 = **300** |
