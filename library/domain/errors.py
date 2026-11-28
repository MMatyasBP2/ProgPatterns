"""Errors raised by the domain layer."""

from __future__ import annotations


class LibraryError(Exception):
    """Common ancestor of every business error. The CLI catches and prints it."""


class NotFoundError(LibraryError):
    """No such item or member."""


class IllegalTransitionError(LibraryError):
    """The action is not defined while the item is in its current state.

    Raised by the default (rejecting) implementation in the state base class.
    """


class PolicyViolationError(LibraryError):
    """The action would make sense, but a circulation rule forbids it.

    For example: a magazine cannot be borrowed, or the loan has run out of
    extensions.
    """
