"""Domain entities and aggregate roots."""

from collections.abc import Callable
from dataclasses import asdict
from functools import wraps
from inspect import iscoroutinefunction
from typing import Any, ClassVar, Literal, cast
from uuid import UUID

from yaddd.domain.events import DomainEvent
from yaddd.domain.rules import BusinessRule
from yaddd.exceptions import InvariantViolationError
from yaddd.shared.dataclasses import DataclassMixin


__all__ = ["AggregateRoot", "Entity", "PrimaryKey", "check", "invariants"]

type PrimaryKey = UUID | int | str


def _ensure_rules(rules: tuple[BusinessRule[Any], ...]) -> tuple[BusinessRule[Any], ...]:
    if not rules:
        raise ValueError("at least one business rule is required")
    return rules


def invariants[T: type["Entity"]](*rules: BusinessRule[Any]) -> Callable[[T], T]:
    """Declare entity/aggregate invariants as a class decorator.

    Use instead of assigning ``INVARIANTS`` directly. The rules are checked
    after construction (via ``Entity.__post_init__``); a violated invariant
    raises :class:`~yaddd.exceptions.InvariantViolationError`.

    Example:
        @invariants(total_must_be_positive)
        class Order(AggregateRoot):
            id: UUID
            total: int
    """
    validated = _ensure_rules(rules)

    def decorator(cls: T) -> T:
        cast("type[Entity]", cls).INVARIANTS = validated
        return cls

    return decorator


def check[**P, R](
    *rules: BusinessRule[Any],
    when: Literal["before", "after"] = "before",
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Check business rules before or after executing an entity method.

    By default rules are checked before the method runs (``when="before"``).
    With ``when="after"``, the method runs first and then rules are checked
    against ``self`` — useful for post-conditions.

    If a rule is violated, its :meth:`~yaddd.domain.rules.BusinessRule.check`
    raises :class:`~yaddd.exceptions.BusinessRuleViolationError`.

    Example:
        class Order(AggregateRoot):
            id: UUID
            status: str

            @check(NotCancelled())
            def ship(self) -> None:
                self.status = "shipped"

            @check(HasPositiveTotal(), when="after")
            def recalculate(self) -> None:
                ...
    """
    validated = _ensure_rules(rules)
    if when not in ("before", "after"):
        raise ValueError("check() when must be 'before' or 'after'")

    def _run_checks(args: tuple[Any, ...]) -> None:
        self = cast("Entity", args[0]) if args else None
        if self is None:
            raise TypeError("@check can be used only on Entity instance methods")
        for rule in validated:
            rule.check(self)

    def decorator(method: Callable[P, R]) -> Callable[P, R]:
        if iscoroutinefunction(method):

            @wraps(method)
            async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                if when == "before":
                    _run_checks(args)
                result = await cast(Any, method)(*args, **kwargs)
                if when == "after":
                    _run_checks(args)
                return cast(R, result)

            return cast(Callable[P, R], async_wrapper)

        @wraps(method)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            if when == "before":
                _run_checks(args)
            result = method(*args, **kwargs)
            if when == "after":
                _run_checks(args)
            return result

        return wrapper

    return decorator


class Entity(DataclassMixin):
    """Domain entity: an object defined by identity, not by attributes.

    Equality and hashing are based on the primary key (``pk``) within the
    same class. Subclasses are automatically converted to dataclasses
    (``eq=False, kw_only=True``) on definition — declare fields as annotations:

    Example:
        class User(Entity):
            id: UUID
            name: str

    Invariants are self-consistency rules checked after construction. Declare
    them with the :func:`invariants` class decorator (or by assigning
    ``INVARIANTS`` directly); put aggregate-wide rules on the aggregate root.

    If a subclass defines its own ``__post_init__``, it must call
    ``super().__post_init__()`` to keep the invariant check.
    """

    PRIMARY_KEY_NAME: ClassVar[str] = "id"
    INVARIANTS: ClassVar[tuple[BusinessRule[Any], ...]] = ()

    def __post_init__(self) -> None:
        self.check_invariants()

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, self.__class__) and self.pk == other.pk

    def __hash__(self) -> int:
        return hash(self.pk)

    @property
    def pk(self) -> PrimaryKey:
        """Primary key used for identity checks."""
        return cast("PrimaryKey", getattr(self, self.PRIMARY_KEY_NAME))

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entity fields into a dict."""
        return asdict(cast(Any, self))

    def check_invariants(self) -> None:
        """Raise :class:`InvariantViolationError` if any invariant is violated."""
        for rule in self.INVARIANTS:
            if not rule(self):
                raise InvariantViolationError(f"Invariant violated: {rule}")


class AggregateRoot(Entity):
    """Aggregate root: the single entry point to a cluster of entities.

    Guarantees its ``INVARIANTS`` after construction and collects domain
    events until they are pulled by the application layer.
    """

    def __post_init__(self) -> None:
        self._events: list[DomainEvent] = []
        super().__post_init__()

    def add_event(self, event: DomainEvent) -> None:
        """Record a domain event to be published after a successful commit."""
        self._events.append(event)

    def pull_events(self) -> list[DomainEvent]:
        """Return the collected events and clear the list."""
        events = self._events.copy()
        self._events.clear()
        return events
