"""Business rules of the orders slice.

Rules are specifications: reusable, composable with ``&``, ``|``, ``~`` and
``^``. ``INVARIANTS`` checks them after construction; ``rule.check(x)`` raises
``BusinessRuleViolationError`` at a transition.

Each rule declares the state it needs as a protocol instead of importing the
aggregate. That keeps the slice acyclic — ``aggregates`` imports ``rules``, never
the other way round — and states the dependency honestly: ``total_must_be_positive``
needs a total, not an entire order.

Rule names are phrased in the imperative: they describe the constraint that
must hold, e.g. ``total_must_be_positive`` or ``order_must_be_placed``.

Rule form:
- ``rule(lambda ..., message="...")`` for a simple one-line rule.
- ``@rule(message="...")`` for a multi-line rule with a simple signature.
- ``@dataclass(frozen=True, slots=True)`` class inheriting ``BusinessRule``
  with ``matches()`` for a parameterized/named rule or complex signature.
"""

from typing import Protocol

from yaddd import rule

from app.domain.orders.constants import OrderErrorMessage, OrderStatus
from app.domain.orders.value_objects import Money


__all__ = [
    "OrderRuleView",
    "order_must_be_placed",
    "total_must_be_positive",
]


class OrderRuleView(Protocol):
    """The part of an order the rules of this slice depend on."""

    total: Money
    status: OrderStatus


@rule(message=OrderErrorMessage.TOTAL_MUST_BE_POSITIVE)
def total_must_be_positive(candidate: OrderRuleView) -> bool:
    """An order total must be greater than zero."""
    return candidate.total.value > 0


@rule(message=OrderErrorMessage.ORDER_MUST_BE_PLACED)
def order_must_be_placed(candidate: OrderRuleView) -> bool:
    """An order must be placed before it can be paid."""
    return candidate.status == OrderStatus.PLACED
