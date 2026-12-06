# Domain layer

Additive to the core rules. Never relaxes core rules; on conflict, core wins.

- **Imports:** stdlib, `yaddd`, and the project's own domain layer only.
  Third-party packages are not allowed unless an active extension pack
  explicitly sanctions them (`YDDD004`).
- **Aggregates live in `domain/<slice>/aggregates/`**, one aggregate per
  module. The module name matches the aggregate name in snake_case:
  `aggregates/order.py` for `Order`. The module contains nothing but the
  aggregate itself — entities, value objects, constants, rules and helpers
  live in their own modules (`entities.py`, `value_objects.py`,
  `constants.py`, `rules.py`) and are imported (`YDDD008`).
- **Aggregates and entities subclass the framework bases.** An aggregate
  inherits `yaddd.AggregateRoot`, an entity inherits `yaddd.Entity` — never a
  bare `@dataclass`. The bases wire in invariant checks, identity equality and
  the event stream; a plain dataclass silently skips all three (`YDDD006`).
- **Value objects subclass the `yaddd.domain.value_object` bases.** A
  composite value object inherits `yaddd.domain.value_object.ValueObject`; a
  scalar wrapper inherits the matching typed base from
  `yaddd.domain.value_object.base_types` (`StringValueObject`,
  `IntValueObject`, `DecimalValueObject`, …) — never a bare `@dataclass` or a
  raw `str`/`int`. The bases wire in validate-on-init and value equality; a
  plain dataclass silently skips both. An active extension pack may replace
  these bases with its own sanctioned VO base.
- **Business-rule names are imperative.** A rule describes the constraint that
  must hold: `TotalMustBePositive` or `OrderMustBePlaced`, never
  `PositiveTotal` or `PlacedOnly`. A rule is a small object with
  `is_satisfied_by`, a `message`, and `&`/`|` composition. Put invariants in
  `INVARIANTS`; put behavioural rules on the aggregate as `ClassVar` instances.
- **Rules declare the state they need as a `Protocol`**, not by importing the
  aggregate. `aggregates` imports `rules`, never the other way round.
- **State changes go through aggregate methods that emit events.** Never assign
  to aggregate fields from outside, including in tests.
- **Domain vocabulary lives in `domain/<slice>/constants.py`**, close to the
  concept it names.
