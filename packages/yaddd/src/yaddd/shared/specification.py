"""Specification pattern with logical combinators.

Specifications are composable predicates: call them like functions
(``spec(candidate) -> bool``) and combine with ``&``, ``|``, ``~``, ``^``.

Implement logic in :meth:`Specification.matches` (a regular method, not a
magic method). For simple cases use :func:`spec` / ``@spec``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, cast, overload


__all__ = ["Predicate", "Specification", "spec"]

type Predicate[C] = Callable[[C], bool]


class Specification[C](ABC):
    """Reusable, composable predicate over a candidate of type ``C``."""

    def __call__(self, candidate: C) -> bool:
        """Return True if the candidate satisfies the specification."""
        return self.matches(candidate)

    @abstractmethod
    def matches(self, candidate: C) -> bool:
        """Implementation hook: return True when the candidate satisfies this spec."""

    def __and__(self, other: Predicate[C]) -> Specification[C]:
        return _And((self, _as_spec(other)))

    def __rand__(self, other: Predicate[C]) -> Specification[C]:
        return _And((_as_spec(other), self))

    def __or__(self, other: Predicate[C]) -> Specification[C]:
        return _Or((self, _as_spec(other)))

    def __ror__(self, other: Predicate[C]) -> Specification[C]:
        return _Or((_as_spec(other), self))

    def __invert__(self) -> Specification[C]:
        return _Not(self)

    def __xor__(self, other: Predicate[C]) -> Specification[C]:
        return _Xor(self, _as_spec(other))

    def __rxor__(self, other: Predicate[C]) -> Specification[C]:
        return _Xor(_as_spec(other), self)


@overload
def spec[C](predicate: Predicate[C], /) -> Specification[C]: ...
@overload
def spec[C]() -> Callable[[Predicate[C]], Specification[C]]: ...


def spec[C](predicate: Predicate[C] | None = None, /) -> Specification[C] | Callable[[Predicate[C]], Specification[C]]:
    """Lift a callable into a composable :class:`Specification`.

    Can be used directly or as a decorator::

        is_active = spec(lambda u: u.is_active)

        @spec
        def can_access(u: User) -> bool:
            return u.is_active and not u.banned
    """

    def wrap(fn: Predicate[C]) -> Specification[C]:
        if isinstance(fn, Specification):
            return cast("Specification[C]", fn)
        return _FnSpec(fn)

    if predicate is None:
        return wrap
    return wrap(predicate)


def _as_spec[C](value: Predicate[C]) -> Specification[C]:
    if isinstance(value, Specification):
        return cast("Specification[C]", value)
    return _FnSpec(value)


@dataclass(frozen=True, slots=True)
class _FnSpec[C](Specification[C]):
    fn: Predicate[C] = field(repr=False)

    def matches(self, candidate: C) -> bool:
        return bool(self.fn(candidate))

    def __repr__(self) -> str:
        name = getattr(self.fn, "__name__", repr(self.fn))
        return f"spec({name})"


@dataclass(frozen=True, slots=True)
class _And[C](Specification[C]):
    specs: tuple[Specification[C], ...]

    def __and__(self, other: Predicate[C]) -> Specification[C]:
        other = _as_spec(other)
        if isinstance(other, _And):
            return _And((*self.specs, *other.specs))
        return _And((*self.specs, other))

    def matches(self, candidate: C) -> bool:
        return all(spec(candidate) for spec in self.specs)


@dataclass(frozen=True, slots=True)
class _Or[C](Specification[C]):
    specs: tuple[Specification[C], ...]

    def __or__(self, other: Predicate[C]) -> Specification[C]:
        other = _as_spec(other)
        if isinstance(other, _Or):
            return _Or((*self.specs, *other.specs))
        return _Or((*self.specs, other))

    def matches(self, candidate: C) -> bool:
        return any(spec(candidate) for spec in self.specs)


@dataclass(frozen=True, slots=True)
class _Not[C](Specification[C]):
    spec: Specification[C]

    def matches(self, candidate: C) -> bool:
        return not self.spec(candidate)


@dataclass(frozen=True, slots=True)
class _Xor[C](Specification[C]):
    left: Specification[C]
    right: Specification[C]

    def matches(self, candidate: C) -> bool:
        return bool(self.left(candidate)) ^ bool(self.right(candidate))
