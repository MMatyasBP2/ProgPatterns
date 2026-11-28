"""Composition root.

This is the one and only place that decides which components are assembled
into the application: which database, which subscribers. No layer creates a
dependency for itself, every one of them receives it in its constructor.

That is why there is no globally reachable service in the program: the tests
use this same function to build a system with an in-memory database and, if
needed, no subscribers at all.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Callable

from .application.circulation_service import CirculationService
from .application.events import CirculationEventPublisher
from .application.observers import (
    AuditLogObserver,
    NotificationObserver,
    StatisticsObserver,
)
from .persistence.repository import LibraryRepository


@dataclass
class Wiring:
    """The assembled components of the application."""

    repository: LibraryRepository
    publisher: CirculationEventPublisher
    service: CirculationService


def build(
    connection: sqlite3.Connection,
    notifier: Callable[[str], None] = print,
    with_observers: bool = True,
) -> Wiring:
    """Assemble the application.

    :param notifier: where NotificationObserver writes its messages.
    :param with_observers: when False there are no subscribers at all; lending
        still behaves exactly the same.
    """
    repository = LibraryRepository(connection)
    publisher = CirculationEventPublisher()

    if with_observers:
        publisher.attach(AuditLogObserver(repository))
        publisher.attach(NotificationObserver(notifier))
        publisher.attach(StatisticsObserver(repository))

    service = CirculationService(repository, publisher)
    return Wiring(repository=repository, publisher=publisher, service=service)
