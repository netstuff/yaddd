"""Pydantic bases for presentation schemas.

``RequestSchema`` and ``ApplicationResponse`` are structural contracts, so
these bases do not inherit them nominally — a ``BaseModel`` metaclass and a
``Protocol`` metaclass cannot be combined. Instead they mirror the contracts
and enforce them at instantiation time: the abstract methods make an
unconverted schema fail loudly instead of slipping through to runtime, while
type checkers still accept every subclass wherever the core protocols are
expected.
"""

from abc import ABC, abstractmethod
from typing import Self

from pydantic import BaseModel

from yaddd.application.commands import Command, Query


__all__ = ["PydanticApplicationResponse", "PydanticRequestSchema"]


class PydanticRequestSchema[M: Command | Query](BaseModel, ABC):
    """Pydantic request body that must convert into an application message.

    Structurally conforms to ``yaddd.presentation.RequestSchema``. The generic
    parameter is the command or query the request carries; routers dispatch
    uniformly: ``await bus.dispatch(payload.to_message())``.
    """

    @abstractmethod
    def to_message(self) -> M:
        """Build the command or query this request carries."""


class PydanticApplicationResponse[D](BaseModel, ABC):
    """Pydantic response body rendered from an application-layer object.

    Structurally conforms to ``yaddd.presentation.ApplicationResponse``.
    """

    @classmethod
    @abstractmethod
    def from_dto(cls, dto: D) -> Self:
        """Render application data as a response body."""
