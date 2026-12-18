import json
from collections.abc import Callable
from typing import Annotated, Any

import pytest
from annotated_types import Gt, Lt, MinLen
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from yaddd.domain import SensitiveValueObject, ValueObject
from yaddd.exceptions import SensitiveValueAccessError
from yaddd.testing import VoSerializationContract
from yaddd_pydantic import PydanticVO, vo


class PositiveTotal(PydanticVO[int]):
    pydantic_type = Annotated[int, Field(gt=0)]


class Secret(SensitiveValueObject[str], PydanticVO[str]):
    pydantic_type = Annotated[str, Field(min_length=8)]


class OrderModel(BaseModel):
    total: PositiveTotal


class Credentials(BaseModel):
    password: Secret


def test_raw_input_becomes_vo_instance():
    model = OrderModel(total=5)

    assert isinstance(model.total, PositiveTotal)
    assert model.total.value == 5


def test_vo_instance_input_is_preserved():
    total = PositiveTotal(10)

    assert OrderModel(total=total).total is total


def test_pydantic_constraint_violation_raises():
    with pytest.raises(ValidationError):
        OrderModel(total=-1)


def test_vo_construction_outside_model_uses_pydantic_validation():
    with pytest.raises(ValidationError):
        PositiveTotal(0)


def test_model_dump_contains_primitive():
    dumped = OrderModel(total=5).model_dump()

    assert dumped["total"] == 5
    assert not isinstance(dumped["total"], ValueObject)


def test_model_dump_json_contains_primitive():
    assert json.loads(OrderModel(total=5).model_dump_json())["total"] == 5


def test_json_schema_shows_primitive_shape():
    schema = OrderModel.model_json_schema()

    assert schema["properties"]["total"]["type"] == "integer"
    assert schema["properties"]["total"]["exclusiveMinimum"] == 0


def test_sensitive_vo_repr_is_masked():
    model = Credentials(password="super-secret-1")

    assert "super-secret-1" not in repr(model)
    assert "MASKED" in repr(model)


def test_sensitive_vo_explicit_dump_contains_raw_value():
    assert Credentials(password="super-secret-1").model_dump()["password"] == "super-secret-1"


def test_sensitive_vo_constraint_violation_raises():
    with pytest.raises(ValidationError):
        Credentials(password="short")


PositiveTotalFlat = vo("PositiveTotalFlat", int, Field(gt=0))


class FlatOrderModel(BaseModel):
    total: PositiveTotalFlat


def test_vo_factory_creates_flat_vo_type():
    total = PositiveTotalFlat(5)

    assert isinstance(total, PydanticVO)
    assert type(total).__name__ == "PositiveTotalFlat"
    assert total.value == 5


def test_vo_factory_validates_constraints():
    with pytest.raises(ValidationError):
        PositiveTotalFlat(0)


def test_vo_factory_works_as_pydantic_field():
    model = FlatOrderModel(total=7)

    assert isinstance(model.total, PositiveTotalFlat)
    assert model.model_dump() == {"total": 7}


SecretFlat = vo("SecretFlat", str, Field(min_length=8), sensitive=True)


class SecretFlatModel(BaseModel):
    token: SecretFlat


def test_sensitive_vo_factory_masks_repr_and_dump_behavior():
    model = SecretFlatModel(token="super-secret-1")

    assert isinstance(model.token, SecretFlat)
    assert "super-secret-1" not in repr(model)
    with pytest.raises(SensitiveValueAccessError):
        str(model.token)
    assert model.model_dump() == {"token": "super-secret-1"}


def test_vo_factory_legacy_name_kwarg():
    legacy = vo(int, Field(gt=0), name="LegacyPositive")

    assert legacy.__name__ == "LegacyPositive"
    assert legacy(1).value == 1


def test_vo_factory_accepts_multiple_inline_constraints():
    percent = vo("Percent", int, Gt(0), Lt(100))

    assert percent(50).value == 50
    for invalid in (0, 100):
        with pytest.raises(ValidationError):
            percent(invalid)


def test_vo_factory_appends_constraints_to_annotated_type():
    bounded = vo("Bounded", Annotated[int, Gt(0)], Lt(10))

    assert bounded(5).value == 5
    for invalid in (0, 10):
        with pytest.raises(ValidationError):
            bounded(invalid)


def test_vo_factory_sets_declaring_module():
    created = vo("DeclaredHere", str, MinLen(1))

    assert created.__module__ == __name__


def test_vo_factory_rejects_invalid_arguments():
    with pytest.raises(TypeError, match="missing pydantic type"):
        vo("MissingType")
    with pytest.raises(TypeError, match="missing required argument: 'name'"):
        vo(int)
    with pytest.raises(TypeError, match="conflicting name"):
        vo("First", int, name="Second")
    with pytest.raises(ValueError, match="non-empty name"):
        vo("", int)


def test_flat_vo_without_pydantic_type_raises_type_error():
    class Undeclared(PydanticVO[int]):
        pass

    with pytest.raises(TypeError, match="must define `pydantic_type`"):
        Undeclared(1)


class Money(PydanticVO):
    amount: Annotated[int, Field(gt=0)]
    currency: Annotated[str, Field(min_length=3, max_length=3)]


class Payment(BaseModel):
    price: Money


def test_composite_vo_accepts_keyword_fields():
    money = Money(amount=5, currency="USD")

    assert money.amount == 5
    assert money.currency == "USD"
    assert money.value.amount == 5


def test_composite_vo_accepts_positional_mapping_and_payload():
    assert Money(5, "USD") == Money(amount=5, currency="USD")
    assert Money({"amount": 5, "currency": "USD"}) == Money(amount=5, currency="USD")
    assert Money(Money(5, "USD").value) == Money(amount=5, currency="USD")


def test_composite_vo_validates_fields():
    with pytest.raises(ValidationError):
        Money(amount=-1, currency="USD")
    with pytest.raises(ValidationError):
        Money(amount=1, currency="US")


def test_composite_vo_works_as_pydantic_field():
    model = Payment(price={"amount": 9, "currency": "EUR"})

    assert isinstance(model.price, Money)
    assert model.model_dump() == {"price": {"amount": 9, "currency": "EUR"}}
    assert model.model_dump_json() == '{"price":{"amount":9,"currency":"EUR"}}'


def test_composite_vo_json_schema_uses_payload_shape():
    schema = Payment.model_json_schema()

    price = schema["properties"]["price"]
    assert price["type"] == "object"
    assert price["title"] == "Money"
    assert price["properties"]["amount"]["exclusiveMinimum"] == 0
    assert price["required"] == ["amount", "currency"]


class TestPydanticVoSerialization(VoSerializationContract):
    """The contract suite proves serialization conformance via pydantic hooks."""

    @pytest.fixture
    def vo(self) -> ValueObject[Any]:
        return PositiveTotal(5)

    @pytest.fixture
    def invalid_raw(self) -> Any:
        return -1

    @pytest.fixture
    def dump(self) -> Callable[[ValueObject[Any]], Any]:
        adapter: TypeAdapter[PositiveTotal] = TypeAdapter(PositiveTotal)
        return adapter.dump_python

    @pytest.fixture
    def load(self) -> Callable[[Any], ValueObject[Any]]:
        adapter: TypeAdapter[PositiveTotal] = TypeAdapter(PositiveTotal)
        return adapter.validate_python

    @pytest.fixture
    def sensitive_vo(self) -> ValueObject[Any]:
        return Secret("super-secret-1")

    @pytest.fixture
    def container_repr(self) -> Callable[[ValueObject[Any]], str]:
        def make_repr(vo: ValueObject[Any]) -> str:
            return repr(Credentials(password=vo))

        return make_repr
