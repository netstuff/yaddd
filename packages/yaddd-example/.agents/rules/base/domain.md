# Domain layer

Additive to the core rules. Never relaxes core rules; on conflict, core wins.

- **Imports:** stdlib, `yaddd`, and the project's own domain layer only.
  Third-party packages are not allowed unless an active extension pack
  explicitly sanctions them (`YDDD004`).
- **Aggregates live in `domain/<slice>/aggregates/`**, one aggregate per
  module. The module name matches the aggregate name in snake_case:
  `aggregates/order.py` for `Order`. The package holds only aggregates —
  value objects, constants, rules and helpers live in their own modules
  (`value_objects.py`, `constants.py`, `rules.py`) and are imported
  (`YDDD008`).
- **Entities live next to `aggregates/`, never inside it.** An entity gets a
  module in `domain/<slice>/entities/` (a package, one entity per module) or,
  as the only alternative, a single `domain/<slice>/entities.py` module — both
  at the same level as `aggregates/`. The `aggregates` package holds only
  `AggregateRoot` subclasses (`YDDD013`).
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
- **Every domain class has an explicit role (`YDDD012`).** No ad-hoc/plain
  classes in the domain layer. Use role modules:
  `aggregates/` for `AggregateRoot`, `entities/` or `entities.py` for `Entity`
  (`YDDD013`), `value_objects.py` for value objects, `events.py` for
  `DomainEvent`, `rules.py` for `BusinessRule`/`Specification` (and `Protocol`
  dependencies of rules), `repositories.py` for repository ports,
  `services.py`/`factories.py` for `DomainService`/`Factory`, and
  `constants.py` for domain vocabulary.
- **Business-rule names are imperative.** A rule describes the constraint that
  must hold: `total_must_be_positive` / `TotalMustBePositive` or
  `order_must_be_placed` / `OrderMustBePlaced`, never `positive_total` or
  `placed_only`. A specification/rule is a callable predicate (`__call__ -> bool`)
  with `&`/`|`/`~`/`^` composition; implement logic in `matches()` (regular
  method, not `__call__`). Put invariants in `INVARIANTS`; put behavioural rules
  on the aggregate as `ClassVar` instances.
- **Business-rule form is explicit (prefer the simplest).** Choose exactly one:
  - `rule(lambda candidate: ..., message="...")` for a simple one-line rule
    with a simple signature (no parameters, no name beyond the variable) —
    preferred for single comparisons;
  - `@rule(message="...")` decorating a function for a multi-line rule with a
    simple signature (no parameters/state) — preferred over a class when no
    state/parameters are needed;
  - a `@dataclass(frozen=True, slots=True)` class inheriting `BusinessRule`
    with `matches(self, candidate)` only for a parameterized/named rule or a
    complex signature/state. Do not put business logic in `__call__` and do not
    hand-roll `__init__` for rules/specifications.
- **Rules declare the state they need as a `Protocol`**, not by importing the
  aggregate. `aggregates` imports `rules`, never the other way round. Name the
  protocol by role (e.g. `OrderRuleView`), not `*State`: `yaddd.application.handlers.state.State`
  is a different application-layer handler-state container, not a domain rule contract.
- **State changes go through aggregate methods that emit events.** Never assign
  to aggregate fields from outside, including in tests.
- **Check behavioural rules with `@check` around the method.** When a
  business rule must hold before or after a state transition, decorate the
  aggregate method with `@check(rule1, rule2, ..., when="before"|"after")`
  from `yaddd` instead of calling `rule.check(self)` manually in the method
  body (`when` defaults to `"before"`). The decorator runs the rules against
  `self` and raises `BusinessRuleViolationError` on the first violation,
  keeping the guard declarative and the method body focused on the state
  change. Use `@check(..., when="before")` for preconditions and
  `@check(..., when="after")` for post-conditions; keep aggregate-wide
  consistency rules with `@invariants(...)`.
- **Domain vocabulary lives only in `domain/<slice>/constants.py`**. Put
  statuses, field names, error messages and other closed vocabularies there as
  `StrEnum`/`IntEnum`/`Enum` or literal constant-holder classes. Enums are
  value vocabularies, not state machines: no transition/business logic in them.
  If it models a value, make it a Value Object; if it models state, make it an
  Aggregate/Entity; otherwise it is a constant.
