# Pydantic value objects

Additive to the base domain rules. This pack relaxes the domain import rule:
the domain may use `pydantic` and `yaddd_pydantic`.

- **Overrides the base value-object rule.** Value objects subclass
  `PydanticVO` instead of the `yaddd.domain.value_object.*` bases. It is the
  sanctioned base for value objects that double as request and column types,
  so validation runs on the way in and on the way out.
- **Declare constraints with `pydantic.Field`** on the VO's fields rather than
  duplicating validation in schemas or adapters.
- **Every `BaseModel` attribute is declared with `pydantic.Field` and a
  `description`.** No bare annotations and no plain defaults: write
  `name: str = Field(description="...")`, or
  `name: Annotated[str, Field(description="...")]`. Descriptions feed JSON
  Schema and OpenAPI, so the contract stays self-documenting. This applies to
  every pydantic model in every layer: value objects, DTOs, request and
  response schemas, settings.
- **Do not use arbitrary Pydantic models as domain entities.** The relaxation
  is for value objects, not for persistence models, request DTOs or framework
  wiring.
