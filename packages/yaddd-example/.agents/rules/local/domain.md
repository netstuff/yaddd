# Domain layer: project specifics

Additive to the base domain rules. Never relaxes core rules; on conflict, core
wins.

- **Pydantic at the domain edge:** use `yaddd_pydantic` value objects (the
  `yaddd-pydantic` extension pack sanctions `pydantic`, `annotated_types` and
  `yaddd_pydantic`; no other third-party package is allowed in this layer).
  Prefer the one-liner `vo(...)` for simple (one value) VOs, `vo(..., sensitive=True)` for simple
  sensitive (one secret value) VOs, and `PydanticVO` for composite
  (several values) VOs. Use an explicit `PydanticVO` class only for custom cases
  that the one-liners cannot express. Prefer inline `Annotated` constraints;
  use `pydantic.Field(...)` only for field-specific options (e.g. `pattern`).
- **Never leak a card token.** `CardToken` is sensitive: it must not appear in
  a response body, a log line or a `repr`.
