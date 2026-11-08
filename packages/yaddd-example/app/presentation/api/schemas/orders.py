"""HTTP schemas of the orders API.

Request bodies speak in value objects: ``PydanticVO`` validates them with the
same constraints the domain uses, so an invalid reference never reaches a use
case. Responses are built from DTOs and deliberately narrower than the domain —
no card token ever leaves the process through this router.
"""

from pydantic import BaseModel, Field

from app.application.dto import OrderDTO
from app.domain.orders.value_objects import CardToken, Money, OrderReference
from app.presentation.api.constants import OrderFieldDescription


__all__ = ["OrderResponse", "PlaceOrderRequest"]


class PlaceOrderRequest(BaseModel):
    """Payload of ``POST /orders``."""

    reference: OrderReference = Field(description=OrderFieldDescription.REFERENCE)
    total: Money = Field(description=OrderFieldDescription.TOTAL)
    card_token: CardToken | None = Field(default=None, description=OrderFieldDescription.CARD_TOKEN)


class OrderResponse(BaseModel):
    """Current state of an order as served over HTTP."""

    order_id: str = Field(description=OrderFieldDescription.ORDER_ID)
    reference: str = Field(description=OrderFieldDescription.REFERENCE)
    total: int = Field(description=OrderFieldDescription.TOTAL)
    status: str = Field(description=OrderFieldDescription.STATUS)

    @classmethod
    def from_dto(cls, dto: OrderDTO) -> "OrderResponse":
        """Render an application DTO as a response body."""
        return cls(
            order_id=str(dto.order_id),
            reference=dto.reference,
            total=dto.total,
            status=dto.status,
        )
