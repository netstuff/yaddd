from typing import Any
from uuid import UUID, uuid4

import pytest

from yaddd.domain import AggregateRoot, BusinessRule, DomainEvent, Entity, check, invariants
from yaddd.exceptions import InvariantViolationError


class User(Entity):
    id: UUID
    name: str


class Order(Entity):
    id: UUID
    total: int


class _PositiveTotal(BusinessRule[Any]):
    message = "total must be positive"

    def matches(self, candidate: Any) -> bool:
        return candidate.total > 0


class _PositiveQuantity(BusinessRule[Any]):
    message = "quantity must be positive"

    def matches(self, candidate: Any) -> bool:
        return candidate.quantity > 0


@invariants(_PositiveQuantity())
class OrderLine(Entity):
    id: UUID
    quantity: int


class OrderPlaced(DomainEvent):
    order_id: UUID


@invariants(_PositiveTotal())
class PlacedOrder(AggregateRoot):
    id: UUID
    total: int


def test_entity_equality_by_identity():
    uid = uuid4()
    assert User(id=uid, name="alice") == User(id=uid, name="bob")


def test_entity_not_equal_on_different_pk():
    assert User(id=uuid4(), name="alice") != User(id=uuid4(), name="alice")


def test_entity_not_equal_across_classes():
    uid = uuid4()
    assert User(id=uid, name="alice") != Order(id=uid, total=1)


def test_entity_hash_by_pk():
    uid = uuid4()
    assert hash(User(id=uid, name="alice")) == hash(User(id=uid, name="bob"))


def test_entity_fields_are_kw_only():
    with pytest.raises(TypeError):
        User(uuid4(), "alice")  # type: ignore[misc]


def test_entity_to_dict():
    uid = uuid4()
    assert User(id=uid, name="alice").to_dict() == {"id": uid, "name": "alice"}


def test_entity_invariants_checked_on_construction():
    OrderLine(id=uuid4(), quantity=1)
    with pytest.raises(InvariantViolationError, match="Invariant violated: _PositiveQuantity"):
        OrderLine(id=uuid4(), quantity=0)


def test_aggregate_invariants_pass():
    PlacedOrder(id=uuid4(), total=10)


def test_aggregate_invariant_violation():
    with pytest.raises(InvariantViolationError, match="Invariant violated: _PositiveTotal"):
        PlacedOrder(id=uuid4(), total=-1)


def test_aggregate_events_collected_and_pulled():
    order = PlacedOrder(id=uuid4(), total=10)
    event = OrderPlaced(order_id=order.pk)

    order.add_event(event)
    assert order.pull_events() == [event]
    assert order.pull_events() == []


def test_invariants_decorator_sets_rules():
    rule = _PositiveTotal()

    @invariants(rule)
    class O(AggregateRoot):
        id: UUID
        total: int

    assert O.INVARIANTS == (rule,)


def test_invariants_decorator_supports_multiple_rules():
    r1 = _PositiveTotal()
    r2 = _PositiveQuantity()

    @invariants(r1, r2)
    class O(Entity):
        id: UUID
        total: int
        quantity: int

    assert O.INVARIANTS == (r1, r2)


def test_invariants_decorator_requires_at_least_one_rule():
    with pytest.raises(ValueError, match="at least one business rule"):

        @invariants()
        class O(Entity):
            id: UUID

