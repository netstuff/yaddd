# yaddd-pydantic
Pydantic v2 integration for [yaddd](https://github.com/pyDDD/yaddd).

`PydanticVO[V]` makes yaddd value objects first-class field types in pydantic
models: pydantic constraints double as VO validation, models accept both raw
values and VO instances, dumps produce primitives, and JSON Schema shows the
primitive shape. `SensitiveValueObject` masking is preserved.

- Flat one-field VO (functional, preferred): `PositiveTotal = vo("PositiveTotal", int, Gt(0))` (`sensitive=True` for secrets). Legacy `vo(int, Gt(0), name="PositiveTotal")` is also accepted.
- Flat one-field VO (class): `class PositiveTotal(PydanticVO[int]): pydantic_type = Annotated[int, Gt(0)]`
- Composite VO (fields on the class): subclass `PydanticVO` and declare fields directly.

## `vo()` constraints

`vo(name, type, *constraints)` passes `*constraints` as `Annotated[type, *constraints]`
metadata to Pydantic (or appends them when `type` is already `Annotated[...]`).
Any metadata Pydantic v2 understands is accepted: `annotated_types` constraints
(`Gt`/`Ge`/`Lt`/`Le`, `MinLen`/`MaxLen`, etc.), `StringConstraints`, validators/
serializers, `Field(...)`, and other Pydantic metadata objects. Multiple
constraints can be passed at once and keep their order:

```python
from annotated_types import Gt, Lt, MinLen

Percent = vo("Percent", int, Gt(0), Lt(100))
Name = vo("Name", str, MinLen(1))
```

**Agent/style rule:** prefer inline constraints (like the example above) so `vo`
stays a concise one-liner. Use `Field(...)` only for cases that require it,
such as `pattern` (or other `Field`-specific schema options):

```python
from pydantic import Field

OrderReference = vo("OrderReference", str, Field(pattern=r"^ORD-[0-9A-F]{8}$"))
```

Wiring is explicit: subclass `PydanticVO` in your domain, no auto-discovery.
Conformance is proven by `VoSerializationContract` from `yaddd.testing`.
