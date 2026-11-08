# Pydantic models in presentation

Additive to the base presentation rules.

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
