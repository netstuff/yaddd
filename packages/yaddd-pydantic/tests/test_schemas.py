"""Tests for the pydantic presentation schema bases."""

import pytest
from pydantic import Field

from yaddd.application import Command, Query
from yaddd.presentation import ApplicationResponse, RequestSchema
from yaddd_pydantic import PydanticApplicationResponse, PydanticRequestSchema


class PlaceOrder(Command):
    reference: str
    total: int


class GetOrder(Query):
    order_id: int


class PlaceOrderPayload(PydanticRequestSchema[PlaceOrder]):
    reference: str = Field(min_length=1)
    total: int = Field(gt=0)

    def to_message(self) -> PlaceOrder:
        return PlaceOrder(reference=self.reference, total=self.total)


class GetOrderPayload(PydanticRequestSchema[GetOrder]):
    order_id: int

    def to_message(self) -> GetOrder:
        return GetOrder(order_id=self.order_id)


class OrderResponse(PydanticApplicationResponse[dict[str, object]]):
    reference: str

    @classmethod
    def from_dto(cls, dto: dict[str, object]) -> "OrderResponse":
        return cls(reference=str(dto["reference"]))


def test_request_schema_builds_command():
    payload = PlaceOrderPayload(reference="ord-1", total=100)
    assert payload.to_message() == PlaceOrder(reference="ord-1", total=100)


def test_request_schema_builds_query():
    payload = GetOrderPayload(order_id=42)
    assert payload.to_message() == GetOrder(order_id=42)


def test_request_schema_validates_on_the_way_in():
    with pytest.raises(ValueError):
        PlaceOrderPayload(reference="", total=-1)


def test_request_schema_is_abstract_without_to_message():
    class Incomplete(PydanticRequestSchema[PlaceOrder]):
        reference: str

    with pytest.raises(TypeError):
        Incomplete(reference="ord-1")  # type: ignore[abstract]


def test_response_schema_is_abstract_without_from_dto():
    class Incomplete(PydanticApplicationResponse[dict[str, object]]):
        reference: str

    with pytest.raises(TypeError):
        Incomplete(reference="ord-1")  # type: ignore[abstract]


def test_application_response_renders_dto():
    response = OrderResponse.from_dto({"reference": "ord-1"})
    assert response.reference == "ord-1"
    assert response.model_dump() == {"reference": "ord-1"}


def test_structural_conformance_with_core_protocols():
    payload: RequestSchema[PlaceOrder] = PlaceOrderPayload(reference="ord-1", total=1)
    response: ApplicationResponse[dict[str, object]] = OrderResponse.from_dto({"reference": "ord-1"})
    assert payload.to_message().reference == response.reference
