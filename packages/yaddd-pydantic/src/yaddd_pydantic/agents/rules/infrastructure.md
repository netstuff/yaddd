# Pydantic models in infrastructure

Additive to the base infrastructure rules.

- **Every `BaseModel` attribute is declared with `pydantic.Field` and a
  `description`.** No bare annotations and no plain defaults: write
  `name: str = Field(description="...")`, or
  `name: Annotated[str, Field(description="...")]`. Descriptions feed JSON
  Schema and OpenAPI, so the contract stays self-documenting. This applies to
  every pydantic model in every layer: value objects, DTOs, request and
  response schemas, settings.
