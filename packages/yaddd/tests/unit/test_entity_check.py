from typing import Any
from uuid import UUID, uuid4

import pytest

from yaddd.domain import AggregateRoot, BusinessRule, Entity, check
from yaddd.exceptions import BusinessRuleViolationError


class NotCancelled(BusinessRule[Any]):
    message = "order is cancelled"

    def matches(self, candidate: Any) -> bool:
        return candidate.status != "cancelled"


class HasItems(BusinessRule[Any]):
    message = "order must have items"

    def matches(self, candidate: Any) -> bool:
        return bool(candidate.items)


class Order(Entity):
    id: UUID
    status: str = "new"
    items: list[str]

    @check(NotCancelled())
    def ship(self) -> str:
        self.status = "shipped"
        return self.status

    @check(NotCancelled(), HasItems())
    def submit(self) -> None:
        self.status = "submitted"

    @check(HasItems())
    async def submit_async(self) -> str:
        self.status = "submitted"
        return self.status


class Root(AggregateRoot):
    id: UUID
    status: str = "new"

    @check(NotCancelled())
    def cancel(self) -> None:
        self.status = "cancelled"


def test_check_allows_method_when_rule_satisfied():
    order = Order(id=uuid4(), items=["book"])

    result = order.ship()

    assert result == "shipped"
    assert order.status == "shipped"


def test_check_raises_business_rule_violation():
    order = Order(id=uuid4(), status="cancelled", items=["book"])

    with pytest.raises(BusinessRuleViolationError, match="order is cancelled"):
        order.ship()

    assert order.status == "cancelled"


def test_check_supports_multiple_rules():
    order = Order(id=uuid4(), items=["book"])
    order.submit()
    assert order.status == "submitted"

    empty = Order(id=uuid4(), items=[])
    with pytest.raises(BusinessRuleViolationError, match="order must have items"):
        empty.submit()


def test_check_reports_first_violated_rule():
    order = Order(id=uuid4(), status="cancelled", items=[])

    with pytest.raises(BusinessRuleViolationError, match="order is cancelled"):
        order.submit()


def test_check_works_on_aggregate_root_methods():
    root = Root(id=uuid4())

    root.cancel()
    assert root.status == "cancelled"

    with pytest.raises(BusinessRuleViolationError, match="order is cancelled"):
        root.cancel()


async def test_check_supports_async_methods():
    order = Order(id=uuid4(), items=["book"])

    result = await order.submit_async()

    assert result == "submitted"
    assert order.status == "submitted"


async def test_check_raises_for_async_methods():
    order = Order(id=uuid4(), items=[])

    with pytest.raises(BusinessRuleViolationError, match="order must have items"):
        await order.submit_async()

    assert order.status == "new"


def test_check_requires_at_least_one_rule():
    with pytest.raises(ValueError, match="at least one business rule"):
        check()


def test_check_preserves_function_metadata():
    assert Order.ship.__name__ == "ship"


class TotalMustStayPositive(BusinessRule[Any]):
    message = "total must stay positive"

    def matches(self, candidate: Any) -> bool:
        return candidate.total > 0


class Account(Entity):
    id: UUID
    total: int

    @check(TotalMustStayPositive(), when="after")
    def apply(self, delta: int) -> None:
        self.total += delta


class AsyncAccount(Entity):
    id: UUID
    total: int

    @check(TotalMustStayPositive(), when="after")
    async def apply(self, delta: int) -> None:
        self.total += delta


def test_check_after_allows_method_when_rule_satisfied():
    account = Account(id=uuid4(), total=10)

    account.apply(5)

    assert account.total == 15


def test_check_after_runs_after_method_and_raises():
    account = Account(id=uuid4(), total=10)

    with pytest.raises(BusinessRuleViolationError, match="total must stay positive"):
        account.apply(-15)

    # method body already ran; post-condition observed the resulting state
    assert account.total == -5


async def test_check_after_supports_async_methods():
    account = AsyncAccount(id=uuid4(), total=10)

    await account.apply(-3)
    assert account.total == 7

    with pytest.raises(BusinessRuleViolationError, match="total must stay positive"):
        await account.apply(-10)
    assert account.total == -3


def test_check_rejects_invalid_when():
    with pytest.raises(ValueError, match="when must be 'before' or 'after'"):
        check(TotalMustStayPositive(), when="during")  # type: ignore[arg-type]
