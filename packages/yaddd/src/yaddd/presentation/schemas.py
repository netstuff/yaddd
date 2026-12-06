"""Schema contracts linking the presentation edge to the application layer.

The two contracts are asymmetric on purpose. Every request schema carries an
intent into a use case, so the link to ``application`` is mandatory and the
contract is behavioural (``to_message``). A response may be purely
presentational (errors, health fragments, static payloads), so the link is
optional and declared nominally: subclassing :class:`ApplicationResponse`
states "this body renders application data" and binds the ``from_dto``
construction contract.
"""

from typing import Protocol, Self

from yaddd.application.commands import Command, Query


__all__ = ["ApplicationResponse", "RequestSchema"]


class RequestSchema[M: Command | Query](Protocol):
    """Request body that converts into an application message.

    The generic parameter is the only place that knows whether the message is
    a command or a query, so routers stay uniform for any endpoint:
    ``await bus.dispatch(payload.to_message())`` — ``MessageBus.dispatch``
    accepts exactly ``M``.
    """

    def to_message(self) -> M:
        """Build the command or query this request carries."""
        ...


class ApplicationResponse[D](Protocol):
    """Response body rendered from an application-layer object.

    ``D`` is the application data being rendered — usually a DTO, but any
    application-layer object qualifies (a health report, a projection).
    """

    @classmethod
    def from_dto(cls, dto: D) -> Self:
        """Render application data as a response body."""
        ...
