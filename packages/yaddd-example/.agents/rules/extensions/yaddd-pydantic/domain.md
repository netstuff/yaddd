# Pydantic value objects

Additive to the base domain rules. This pack relaxes the domain import rule:
the domain may use `pydantic`, `annotated_types` and `yaddd_pydantic`.

- **Overrides the base value-object rule.** Value objects use `yaddd_pydantic`
  bases instead of `yaddd.domain.value_object.*`. They are the sanctioned bases
  for value objects that double as request and column types, so validation runs
  on the way in and on the way out.
- **Choose the form by shape (prefer the simplest).**
  - **Simple (one value):** use the one-liner factory `vo(...)` — no class
    declaration. Prefer inline constraints (`annotated_types` / Pydantic
    metadata) so `vo` stays a concise one-liner:
    `PositiveTotal = vo("PositiveTotal", int, Gt(0))`.
    Multiple constraints are passed as separate arguments and keep their order:
    `Percent = vo("Percent", int, Gt(0), Lt(100))`.
  - **Simple sensitive (one secret value):** use `vo(..., sensitive=True)` — no
    class declaration:
    `CardToken = vo("CardToken", str, MinLen(8), sensitive=True)`.
    It masks `repr()` and forbids `str()`.
  - **Composite (several values):** subclass `PydanticVO` and declare
    fields directly on the class with inline `Annotated` constraints:
    `class Money(PydanticVO): amount: Annotated[int, Gt(0)]; ...`
  - **Custom behavior:** use an explicit class inheriting `PydanticVO` (or
    `SensitiveValueObject` + `PydanticVO`) and declare
    `pydantic_type = Annotated[...]` only when the one-liner/composite forms
    cannot express the case.
- **Constraints:** `vo(..., *constraints)` accepts any `Annotated` metadata
  Pydantic v2 understands (`annotated_types` like `Gt`/`Ge`/`Lt`/`Le`/`MinLen`/
  `MaxLen`, `StringConstraints`, validators/serializers, etc.). Prefer inline
  constraints. Use `pydantic.Field(...)` only when a case requires
  `Field`-specific options (e.g. `pattern`, `description`/schema metadata):
  `OrderReference = vo("OrderReference", str, Field(pattern=r"^ORD-[0-9A-F]{8}$"))`.
  Do not duplicate validation in schemas or adapters.
- **Every `BaseModel` attribute is declared with `pydantic.Field` and a
  `description`.** No bare annotations and no plain defaults: write
  `name: str = Field(description="...")`, or
  `name: Annotated[str, Field(description="...")]`. Descriptions feed JSON
  Schema and OpenAPI, so the contract stays self-documenting. This applies to
  every pydantic model in every layer: value objects, DTOs, request and
  response schemas, settings.
- **Value-object constraints are not field declarations.** `vo(...)` is a
  type factory, not a `BaseModel` field declaration: prefer inline constraints
  and do not add `description=` unless it is intentionally part of the VO's
  schema contract. Keep schema descriptions on actual `BaseModel` fields.
- **Do not use arbitrary Pydantic models as domain entities.** The relaxation
  is for value objects, not for persistence models, request DTOs or framework
  wiring.
