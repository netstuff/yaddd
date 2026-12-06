from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from yaddd.application import Command, CommandBus, Query, QueryBus
from yaddd.presentation import (
    ApplicationResponse,
    CliCommand,
    HttpHandler,
    HttpRequest,
    HttpResponse,
    RequestSchema,
    Resolver,
)


def test_http_request_defaults():
    request = HttpRequest(method="GET", path="/orders")
    assert request.headers == {}
    assert request.body == b""


def test_http_request_is_frozen_and_kw_only():
    request = HttpRequest(method="GET", path="/orders", headers={"Accept": "application/json"})
    with pytest.raises(FrozenInstanceError):
        request.method = "POST"  # type: ignore[misc]
    with pytest.raises(TypeError):
        HttpRequest("GET", "/orders")  # type: ignore[misc]


def test_http_response_defaults():
    response = HttpResponse(status=200)
    assert response.headers == {}
    assert response.body == b""


async def test_http_handler_port():
    class HealthHandler:
        async def handle(self, request: HttpRequest) -> HttpResponse:
            assert request.path == "/health"
            return HttpResponse(status=200, body=b'{"status": "ok"}')

    handler: HttpHandler = HealthHandler()
    response = await handler.handle(HttpRequest(method="GET", path="/health"))

    assert response.status == 200
    assert response.body == b'{"status": "ok"}'


def test_cli_command_port():
    class ListOrders:
        def run(self, args: list[str]) -> int:
            return 0 if "--all" in args else 1

    command: CliCommand = ListOrders()
    assert command.run(["--all"]) == 0
    assert command.run([]) == 1


async def test_resolver_port():
    class OrderResolver:
        async def resolve(self, root: Any, info: Any, **args: Any) -> dict[str, Any]:
            return {"order_id": args["order_id"]}

    resolver: Resolver = OrderResolver()
    result = await resolver.resolve(None, None, order_id="42")

    assert result == {"order_id": "42"}


class PlaceOrder(Command):
    reference: str


class GetOrder(Query):
    order_id: int


def test_request_schema_structural_conformance():
    class PlaceOrderPayload:
        def __init__(self, reference: str) -> None:
            self.reference = reference

        def to_message(self) -> PlaceOrder:
            return PlaceOrder(reference=self.reference)

    payload: RequestSchema[PlaceOrder] = PlaceOrderPayload("ord-1")
    assert payload.to_message() == PlaceOrder(reference="ord-1")


async def test_request_schema_dispatches_through_both_buses():
    class Payload:
        def __init__(self, message: PlaceOrder | GetOrder) -> None:
            self._message = message

        def to_message(self) -> Any:
            return self._message

    command_bus: CommandBus[PlaceOrder, str] = CommandBus()
    command_bus.register(PlaceOrder, lambda cmd: _echo(cmd.reference))

    query_bus: QueryBus[GetOrder, int] = QueryBus()
    query_bus.register(GetOrder, lambda qry: _echo(qry.order_id))

    assert await command_bus.dispatch(Payload(PlaceOrder(reference="ord-1")).to_message()) == "ord-1"
    assert await query_bus.dispatch(Payload(GetOrder(order_id=42)).to_message()) == 42


async def _echo(value: Any) -> Any:
    return value


def test_application_response_structural_conformance():
    class OrderResponse:
        def __init__(self, reference: str) -> None:
            self.reference = reference

        @classmethod
        def from_dto(cls, dto: dict[str, Any]) -> "OrderResponse":
            return cls(reference=dto["reference"])

    response: ApplicationResponse[dict[str, Any]] = OrderResponse.from_dto({"reference": "ord-1"})
    assert response.reference == "ord-1"
