"""Business rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, overload

from yaddd.exceptions import BusinessRuleViolationError
from yaddd.shared.specification import Predicate, Specification


__all__ = ["BusinessRule", "rule"]


class BusinessRule[C](Specification[C]):
    """A specification with a failure message.

    Use :meth:`check` where a violated rule must raise. Implement the
    predicate in :meth:`matches` (a regular method). For simple cases use
    :func:`rule` / ``@rule``.

    For a parameterized or named rule with complex signature/state, use a
    ``@dataclass(frozen=True, slots=True)`` class inheriting
    :class:`BusinessRule` and implement ``matches()``.
    """

    message: str = ""

    def check(self, candidate: C) -> None:
        """Raise :class:`BusinessRuleViolationError` if the rule is not satisfied."""
        if not self(candidate):
            raise BusinessRuleViolationError(self.message or f"{type(self).__name__} is not satisfied")

    def __repr__(self) -> str:
        return type(self).__name__

    def __str__(self) -> str:
        return repr(self)


@dataclass(frozen=True, slots=True)
class _FnRule[C](BusinessRule[C]):
    fn: Predicate[C] = field(repr=False)
    message: str = ""

    def matches(self, candidate: C) -> bool:
        return bool(self.fn(candidate))

    @property
    def __name__(self) -> str:
        return getattr(self.fn, "__name__", type(self).__name__)

    def __repr__(self) -> str:
        return self.__name__


@overload
def rule[C](fn: Predicate[C], /, *, message: str = "") -> BusinessRule[C]: ...
@overload
def rule[C](*, message: str = "") -> Callable[[Predicate[C]], BusinessRule[C]]: ...


def rule[C](fn: Predicate[C] | None = None, /, *, message: str = "") -> BusinessRule[C] | Callable[[Predicate[C]], BusinessRule[C]]:
    """Lift a callable into a :class:`BusinessRule`.

    Use for simple rules::

        adult = rule(lambda u: u.age >= 18, message="User must be 18+")

        @rule(message="User cannot access workspace")
        def can_access(u: User) -> bool:
            return u.is_active and not u.banned

    For a parameterized or named rule with complex signature/state, use a
    ``@dataclass(frozen=True, slots=True)`` class inheriting
    :class:`BusinessRule` and implement ``matches()``.
    """

    def wrap(fn: Predicate[C]) -> BusinessRule[C]:
        return _FnRule(fn, message=message)

    if fn is None:
        return wrap
    return wrap(fn)
