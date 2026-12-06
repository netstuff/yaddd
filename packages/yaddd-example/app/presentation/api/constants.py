"""Message catalog and documentation tags of the HTTP API.

Route paths and parameter names are deliberately NOT here: they are contract
definitions, declared as literals at the route site, and tests pin them by
repeating them literally. What lives here are surface messages — the member
name is the stable key, the value is the default text; a ``Translator`` port
wraps them at the edge when i18n arrives.
"""

from enum import StrEnum


__all__ = ["ApiSummary", "ApiTag", "ErrorFieldDescription", "OrderFieldDescription"]


class ApiTag(StrEnum):
    """OpenAPI tags of the API routes."""

    HEALTH = "health"
    ORDERS = "orders"


class ApiSummary(StrEnum):
    """Route summaries of the API — the message catalog of this edge."""

    PLACE_ORDER = "Place an order"
    PAY_ORDER = "Settle an order"
    HEALTH = "Report every dependency check"
    HEALTH_LIVE = "Liveness probe"
    HEALTH_READY = "Readiness probe"


class OrderFieldDescription(StrEnum):
    """Human-readable descriptions of order fields."""

    ORDER_ID = "Order identifier"
    REFERENCE = "Business reference of the order"
    TOTAL = "Amount in minor currency units"
    CARD_TOKEN = "Tokenised payment card; omit to pay later"
    STATUS = "Current lifecycle status of the order"


class ErrorFieldDescription(StrEnum):
    """Human-readable descriptions of error body fields."""

    CODE = "Machine-readable error code"
    MESSAGE = "Human-readable error message"
