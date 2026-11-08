"""Uniform error body of the HTTP API."""

from pydantic import BaseModel, Field

from app.presentation.api.constants import ErrorFieldDescription


__all__ = ["ErrorResponse"]


class ErrorResponse(BaseModel):
    """Uniform error body for every handler of this API."""

    code: str = Field(description=ErrorFieldDescription.CODE)
    message: str = Field(description=ErrorFieldDescription.MESSAGE)
