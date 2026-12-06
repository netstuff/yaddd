"""HTTP schemas of the orders API, one module per context.

Request bodies speak in value objects: ``PydanticVO`` validates them with the
same constraints the domain uses, so an invalid reference never reaches a use
case. Requests convert into application messages via ``to_message`` and
application-bound responses render via ``from_dto``, so routers stay uniform:
``bus.dispatch(payload.to_message())`` in, ``Response.from_dto(dto)`` out.
Responses are deliberately narrower than the domain — no card token ever
leaves the process through this router.
"""

from app.presentation.api.schemas.errors import ErrorResponse
from app.presentation.api.schemas.orders import OrderResponse, PlaceOrderRequest


__all__ = [
    "ErrorResponse",
    "OrderResponse",
    "PlaceOrderRequest",
]
