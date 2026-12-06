"""Integration tests of the HTTP layer.

The real ASGI app is built from the real container against a temporary SQLite
database. Only the ASGI transport is replaced — routers, error handlers,
validation, serialization and the command bus are the production ones.
"""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine
from yaddd import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from yaddd.shared.application.health import ProbeStatus
from yaddd_sqlalchemy import DATABASE_CHECK_NAME

from app.composition import build_container
from app.domain.orders.constants import OrderStatus
from app.infrastructure.config.settings import Settings
from app.infrastructure.health import BROKER_CHECK_NAME
from app.presentation.api.app import create_app
from app.presentation.api.constants import ApiTag
from app.presentation.api.schemas import ErrorResponse
from tests.shared.constants import TEST_BASE_URL, TEST_CARD_TOKEN, TEST_REFERENCE, TEST_TOTAL


@pytest.fixture
async def api(settings: Settings, engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """A client bound to the production app wired to the test database.

    The ``engine`` fixture is requested for its side effect: it creates the
    schema before the test and drops it afterwards.
    """
    container = build_container(settings)
    app = create_app(container)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url=TEST_BASE_URL) as client:
        yield client


async def test_place_order_returns_201(api: AsyncClient) -> None:
    response = await api.post("/orders", json={"reference": TEST_REFERENCE, "total": TEST_TOTAL})

    assert response.status_code == 201
    body = response.json()
    assert body["reference"] == TEST_REFERENCE
    assert body["total"] == TEST_TOTAL
    assert body["status"] == OrderStatus.PLACED


async def test_place_order_rejects_a_malformed_reference(api: AsyncClient) -> None:
    response = await api.post("/orders", json={"reference": "nope", "total": TEST_TOTAL})

    assert response.status_code == 422


async def test_place_order_rejects_a_negative_total(api: AsyncClient) -> None:
    response = await api.post("/orders", json={"reference": TEST_REFERENCE, "total": -1})

    assert response.status_code == 422


async def test_duplicate_reference_maps_to_conflict(api: AsyncClient) -> None:
    payload = {"reference": "ORD-2B3C4D5E", "total": 500}
    assert (await api.post("/orders", json=payload)).status_code == 201

    response = await api.post("/orders", json=payload)

    assert response.status_code == 409
    assert ErrorResponse.model_validate(response.json()).code == ConflictError.__name__


async def test_pay_marks_the_order_as_paid(api: AsyncClient) -> None:
    created = (await api.post("/orders", json={"reference": "ORD-3C4D5E6F", "total": 900})).json()

    response = await api.post(f"/orders/{created['order_id']}/pay")

    assert response.status_code == 200
    assert response.json()["status"] == OrderStatus.PAID


async def test_pay_twice_maps_to_conflict(api: AsyncClient) -> None:
    created = (await api.post("/orders", json={"reference": "ORD-4D5E6F7A", "total": 900})).json()
    await api.post(f"/orders/{created['order_id']}/pay")

    response = await api.post(f"/orders/{created['order_id']}/pay")

    assert response.status_code == 409
    assert ErrorResponse.model_validate(response.json()).code == BusinessRuleViolationError.__name__


async def test_pay_unknown_order_maps_to_404(api: AsyncClient) -> None:
    response = await api.post(f"/orders/{uuid4()}/pay")

    assert response.status_code == 404
    assert ErrorResponse.model_validate(response.json()).code == EntityNotFoundError.__name__


async def test_pay_with_a_malformed_identifier_maps_to_422(api: AsyncClient) -> None:
    response = await api.post("/orders/not-a-uuid/pay")

    assert response.status_code == 422


async def test_card_token_is_never_echoed_back(api: AsyncClient) -> None:
    response = await api.post(
        "/orders",
        json={"reference": "ORD-5E6F7A8B", "total": 900, "card_token": TEST_CARD_TOKEN},
    )

    assert response.status_code == 201
    assert TEST_CARD_TOKEN not in response.text


async def test_liveness_is_ok(api: AsyncClient) -> None:
    response = await api.get("/health/live")

    assert response.status_code == 200
    assert response.json()["ready"] is True


async def test_health_reports_every_dependency(api: AsyncClient) -> None:
    response = await api.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert {check["name"] for check in body["checks"]} == {DATABASE_CHECK_NAME, BROKER_CHECK_NAME}
    assert next(check for check in body["checks"] if check["name"] == DATABASE_CHECK_NAME)["status"] == ProbeStatus.OK


async def test_readiness_reports_503_without_its_dependency(api: AsyncClient) -> None:
    response = await api.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["ready"] is False


async def test_openapi_document_is_served(api: AsyncClient) -> None:
    response = await api.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert set(paths) >= {
        "/orders",
        "/orders/{order_id}/pay",
        "/health",
        "/health/live",
        "/health/ready",
    }


async def test_api_routes_are_registered_under_their_prefixes(api: AsyncClient) -> None:
    schema = (await api.get("/openapi.json")).json()

    assert ApiTag.ORDERS in [
        tag for path in schema["paths"].values() for op in path.values() for tag in op.get("tags", [])
    ]
