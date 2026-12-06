"""Schemas of the orders context: placing an order and reading it back."""

from pydantic import Field
from yaddd_pydantic import PydanticApplicationResponse, PydanticRequestSchema

from app.application.commands import PlaceOrder
from app.application.dto import OrderDTO
from app.domain.orders.value_objects import CardToken, Money, OrderReference
from app.presentation.api.constants import OrderFieldDescription


__all__ = ["OrderResponse", "PlaceOrderRequest"]


class PlaceOrderRequest(PydanticRequestSchema[PlaceOrder]):
    """Payload of ``POST /orders``."""

    reference: OrderReference = Field(description=OrderFieldDescription.REFERENCE)
    total: Money = Field(description=OrderFieldDescription.TOTAL)
    card_token: CardToken | None = Field(default=None, description=OrderFieldDescription.CARD_TOKEN)

    def to_message(self) -> PlaceOrder:
        """Unwrap the validated value objects into a flat command."""
        return PlaceOrder(
            reference=self.reference.value,
            total=self.total.value,
            card_token=self.card_token.value if self.card_token is not None else None,
        )


class OrderResponse(PydanticApplicationResponse[OrderDTO]):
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
