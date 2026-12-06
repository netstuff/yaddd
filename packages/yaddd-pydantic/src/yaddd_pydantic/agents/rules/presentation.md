# Pydantic models in presentation

Additive to the base presentation rules. This pack relaxes the presentation
import rule for `yaddd_pydantic` and provides the concrete pydantic bases for
the schema contracts declared by the core.

- **Every `BaseModel` attribute is declared with `pydantic.Field` and a
  `description`.** No bare annotations and no plain defaults: write
  `name: str = Field(description="...")`, or
  `name: Annotated[str, Field(description="...")]`. Descriptions feed JSON
  Schema and OpenAPI, so the contract stays self-documenting. This applies to
  every pydantic model in every layer: value objects, DTOs, request and
  response schemas, settings.
- **Schemas of incoming and outgoing data are always `BaseModel` subclasses
  and live in modules matching `**/schemas/*.py`.** Request and response
  bodies, query and header models, consumed and published message payloads
  — all of them. No dataclasses, `TypedDict`s or bare `dict`s at the edge, and
  no schema classes defined inside routers, consumers or other modules. Group
  them by slice, e.g. `presentation/api/schemas/orders.py`.
- **Request schemas subclass `PydanticRequestSchema[Message]`.** The generic
  parameter is the command or query the request carries; implement
  `to_message()` and dispatch uniformly:
  `await bus.dispatch(payload.to_message())`.
- **Responses bound to application data subclass
  `PydanticApplicationResponse[DTO]`** and implement the `from_dto()`
  factory. Purely presentational responses — error bodies, health fragments,
  static payloads — stay plain `BaseModel` schemas.
- **Do not re-declare validation.** Constraints live on the value objects and
  on `pydantic.Field`, so an invalid payload never reaches a use case.
- **Render health reports with `HealthResponse`** from `yaddd_pydantic.health`
  instead of declaring per-app health schemas.
