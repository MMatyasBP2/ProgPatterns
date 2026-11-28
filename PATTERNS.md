# Design patterns in the code

This document describes **where** each of the three patterns is implemented,
**why** it is justified there, and **what the code would look like without it**.
The program's code and output deliberately say nothing about patterns — the
application is a library lending system, not a pattern showcase. The pattern
markers in the code all use one uniform form:

```
grep -rn "DESIGN PATTERN" library
```

| Pattern | Marker | Implementation |
|---|---|---|
| 1/3 Strategy | `library/domain/policies.py:24` | `policies.py:40–127` |
| 2/3 State | `library/domain/states.py:32` | `states.py:53–240`, `context.py` |
| 3/3 Observer | `library/application/events.py:73` | `events.py:91–135`, `observers.py` |

---

## 1. Strategy — the circulation rules

### Where

| Role | Location |
|---|---|
| Abstract strategy | `library/domain/policies.py:40` — `CirculationPolicy` |
| Concrete strategy | `policies.py:70` — `BookPolicy` |
| Concrete strategy | `policies.py:84` — `DvdPolicy` |
| Concrete strategy | `policies.py:99` — `MagazinePolicy` |
| Selection | `policies.py:120` — `policy_for()` |
| Context (holds the strategy) | `library/domain/context.py:28` — `CirculationContext.policy` |
| Delegating call | `context.py:107` — `late_fee()` |
| Usage | `library/application/circulation_service.py:137` (goes into the context) |

### Why it is justified

It is not enough that the numbers differ — the **late fee algorithm** differs
too:

```python
# BookPolicy: linear, no upper limit
return max(0, days_late) * self.DAILY_FEE            # 50 per day

# DvdPolicy: linear, BUT capped
return min(max(0, days_late) * self.DAILY_FEE, self.FEE_CAP)   # 200 per day, max 3000

# MagazinePolicy: undefined
return 0
```

Parameters cannot express this: the `min(...)` cap simply is not there for
books. Three genuinely different calculations → interchangeable algorithm
objects.

A rule set provides more than the fee: it also gives the loan period
(`loan_period_days`), the extension limit (`max_extensions`) and the
replacement fee (`replacement_fee`) — these form one rule together and are not
meaningful separately.

### What it would look like without the pattern

An `if item.media_type == MediaType.DVD: ... elif ...` chain in **three separate
places**: the due date calculation (`context.py:open_loan`), the extension check
(`states.py:BorrowedState.extend`) and the fee calculation
(`states.py:OverdueState.return_item`). Adding a new media type (an audiobook,
say) would reopen existing code in all three.

### Evidence

`tests/test_policies.py` — `test_three_distinct_implementations_exist`, plus
separate tests for the cap and for linearity.

In the running program: `python main.py rules`

---

## 2. State — the circulation states of an item

### Where

| Role | Location |
|---|---|
| Abstract state | `library/domain/states.py:53` — `ItemState` |
| Rejecting default | `states.py:89` — `_reject()` |
| Concrete state | `states.py:118` — `AvailableState` |
| Concrete state | `states.py:139` — `ReservedState` |
| Concrete state | `states.py:159` — `BorrowedState` |
| Concrete state | `states.py:193` — `OverdueState` |
| Terminal state (empty class) | `states.py:212` — `LostState` |
| Selection | `states.py:233` — `state_for()` |
| Context | `library/domain/context.py` — `CirculationContext` |
| Delegation | `library/application/circulation_service.py:144` |

### Why it is justified

Five states × seven actions = 35 cases, and the set of permitted actions differs
per state:

| State | reserve | cancel | borrow | extend | return | report lost | mark overdue |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Available | ✓ | – | ✓ | – | – | ✓ | – |
| Reserved | – | ✓ | ✓ | – | – | – | – |
| On loan | – | – | – | ✓ | ✓ | ✓ | ✓ |
| Overdue | – | – | – | **–** | ✓ | ✓ | – |
| Lost | – | – | – | – | – | – | – |

The base class rejects **every** action, and the concrete states override only
what they allow. Two things follow from that:

1. `CirculationService` contains **not a single state-checking `if`**.
2. Anything not explicitly permitted is automatically forbidden.

### The strongest argument

`OverdueState` **deliberately does not override `extend()`**. The extension is
not blocked by an `if`, but by a method that does not exist:

```
$ python main.py extend 1 --today 2026-12-05
[ERROR] Action 'extend' is not allowed while the item is 'Overdue'.
```

That message comes from the base class's `_reject()`. If a sixth state arrives
tomorrow (say "under repair"), everything not explicitly permitted there is
immediately forbidden as well — **a branch cannot be forgotten**. In an if-chain
it can.

`LostState` is an **empty class** for the same reason: it overrides nothing, so
it is a terminal state.

### What it would look like without the pattern

Nested `if item.state == "borrowed" and ...` chains scattered across the seven
service methods. Adding a new state would modify every one of them.

### Evidence

`tests/test_states.py` — the **full 5 × 7 transition matrix** is tested: every
"–" in the table above is asserted to raise.

In the running program: `python main.py states`

---

## 3. Observer — the side effects after an action

### Where

| Role | Location |
|---|---|
| Observer interface | `library/application/events.py:91` — `CirculationObserver` (`update()` at 95) |
| Subject | `events.py:103` — `CirculationEventPublisher` (`attach()` 109, `detach()` 113) |
| Dispatch + fault tolerance | `events.py:121` — `notify()` |
| Event (immutable) | `events.py:50` — `CirculationEvent` |
| Subscriber | `library/application/observers.py:17` — `AuditLogObserver` |
| Subscriber | `observers.py:49` — `NotificationObserver` |
| Subscriber | `observers.py:86` — `StatisticsObserver` |
| Wiring | `library/container.py:52–54` |
| Publication | `library/application/circulation_service.py:161` — `publisher.notify(event)` |

### Why it is justified

After a successful action three **unrelated** things must happen:

| Subscriber | Responsibility | Own decision logic |
|---|---|---|
| `AuditLogObserver` | every event into the `activity_log` table | none, logs everything |
| `NotificationObserver` | notifies the member | **yes**: only overdue, fees and reservations matter |
| `StatisticsObserver` | aggregated counters in the `counters` table | **yes**: a different counter per action |

None of these is part of lending: a loan is still correct without statistics,
and the log does not care whether notifications went out.

`CirculationService` knows about none of them — it only publishes an event.

### Fault tolerance

A failing subscriber must not break a loan that has **already been carried
out**, and must not stop the other subscribers either, which is why each one
gets its own `try/except` (`events.py:129–135`).

### What it would look like without the pattern

`CirculationService` would call all three directly, so it would have to know the
logger, the notifier and the statistics. Every new side effect (SMS, report,
webhook) would mean modifying the service, even though the lending logic did not
change at all.

### Evidence

`tests/test_observers.py` — dispatch, subscribing twice, unsubscribing, and that
a **subscriber raising an exception does not block** the others.

`tests/test_service.py` — `test_lending_works_without_any_subscribers`: with
`container.build(..., with_observers=False)` lending is still correct, only the
log stays empty.

In the running program: `python main.py log`, `python main.py stats`

---

## 4. The three patterns together

The path of one `return` action (`circulation_service.py:116` `_execute()`):

```
1. load           repository.get_item() / find_active_loan()
2. rules          policy_for(item.media_type)                  <- STRATEGY
3. context        CirculationContext(...)                      <- STATE context
4. decision       state_for(item.state_code).return_item(ctx)   <- STATE
     within it:   ctx.late_fee() -> policy.late_fee(...)       <- STRATEGY
5. persist        repository.save_item() / update_loan()
6. notify         publisher.notify(event)                      <- OBSERVER
7. commit         (rollback on error, nothing is written)
```

Step 4 is the meeting point: **the state decides whether the action is allowed**
and **the rules decide what it costs**.

One use case = one transaction. The subscribers write inside the same
transaction (log, counters), so the `commit` comes only after them. This is what
`test_a_rejected_action_writes_nothing` proves.

---

## 5. Rejected patterns — and why

The assignment requires that no superfluous pattern appears in the code. These
were considered and **deliberately rejected**:

| Pattern | Where it came up | Why it is not in the code |
|---|---|---|
| **Singleton** | database connection, service | The connection is created at the entry point and passed in through constructors (`library/container.py`). That is what lets the tests run against `:memory:`. A singleton would introduce global state and make the tests affect each other. |
| **Factory Method** | `policy_for()`, `state_for()` | There is no polymorphic creation and no subclassable factory — a `dict` lookup returns a **stateless, reused** instance. A factory class would be empty ceremony here. |
| **Template Method** | the shared skeleton in `_execute()` | There is no inheritance and no overridable step. The varying part is not a subclass but a function passed in (`operation`). Without inheritance there is no Template Method. |
| **Decorator** | the membership discount on the fee | It is a single multiplier, fully described by an enum field (`MemberCategory.fee_multiplier`). A decorator chain would need at least two stackable, optional modifiers. |
| **Command** | the CLI commands | There is no undo, no queueing, no replay from the log. Without those, Command would be just an extra layer between `argparse` and the service. |

## 6. Architectural decisions that are not one of the three patterns

These may come up during the defence, so it is worth stating them clearly:

- **`LibraryRepository`** — "Repository" comes from the *Patterns of Enterprise
  Application Architecture* catalogue, so it is an **architectural** pattern, not
  a GoF behavioural one. It is not here to show off a pattern but because the
  layering requires it: without it SQL would leak into the domain and the
  presentation layer. Its responsibility is deliberately narrow — no lazy
  loading, no cache, no unit of work.
- **`library/container.py` (composition root)** — not a pattern, just the place
  where the dependencies are assembled. This is what replaces the Singleton.
- **Layering** — `presentation → application → domain`, and
  `persistence → domain`. The domain layer imports nothing from outside.

---

## 7. Likely questions at the defence

**Why State and not a `switch`/`match`?**
Because the states differ not only in their *transitions* but in the *set of
permitted actions*. A `match` would be repeated next to every action, and
forgetting a branch would be a silent bug; here a forgotten branch means the
action is forbidden.

**Why Strategy if the difference is "only a few numbers"?**
Because it is not only numbers: `MagazinePolicy` cannot be borrowed at all, and
`DvdPolicy` uses a capped formula instead of a linear one. There are three
genuinely different implementations.

**Where does the program keep the state, if state objects are shared?**
In the database (`items.state`), as a code. State objects hold no instance
state, so a single instance of each is enough — this is flyweight-like reuse.

**What happens if a subscriber raises an exception?**
`notify()` catches it, writes a warning to stderr, and the remaining
subscribers continue. A loan that was already carried out must not fail because
the statistics broke.

**What happens to the database when an action is rejected?**
Nothing. The service commits at the end of the action and rolls back on any
error — there is a dedicated test for this
(`test_a_rejected_action_writes_nothing`). The demo runs five rejected actions
and they leave not a single log row.

**Isn't this `Repository` a fourth pattern?**
It is an architectural pattern (PoEAA), not GoF. It follows from the layering:
without it SQL would leak into the domain and the presentation layer. See
section 6.

**Why do the program's code and output say nothing about the patterns?**
Because a pattern is a means, not an end. The application is a library lending
system; the patterns should be visible in its structure, not in its captions. In
the code the `DESIGN PATTERN n/3` markers show where they are:

```
grep -rn "DESIGN PATTERN" library
```
