# Application layer

Additive to the core rules. Never relaxes core rules; on conflict, core wins.

- **Framework free:** may import `yaddd`, the domain layer and its own layer.
  Do not import presentation frameworks, database drivers or broker clients.
- **Prefer handler shapes in this order:**
  1. A plain `callable` for one-step, stateless business logic.
  2. A `Scenario` subclass when the use case has multiple steps that share a
     mutable `Context` and may branch or skip steps conditionally.
  3. A `class` implementing `CommandHandler` only when the previous two shapes
     do not fit; this should be rare.
- **Encapsulate step business logic in reusable callables.** A `Scenario` step
  is a thin adapter that delegates to a standalone callable — a function or a
  class with `async def __call__`. The callable owns the business logic, can be
  reused across scenarios, and keeps scenario methods free of deep domain
  orchestration.
- **Contents:** commands, handlers (`@command_handler`), DTOs, mappers, the
  unit-of-work port, projections, scenarios and the health vocabulary.
- **Commands, queries and DTOs subclass the framework bases.** A command
  inherits `yaddd.Command`, a query inherits `yaddd.Query`, a DTO inherits
  `yaddd.DTO` — never a bare dataclass or a pydantic model. Mappers subclass
  `yaddd.Mapper[DTO, Aggregate]`, and the unit of work is declared as a
  `UnitOfWork[Repositories]` alias over the port (`YDDD007`).
- **Unit of work:** receive it through the constructor; one per operation, never
  shared across concurrent requests. Publish only through the unit of work,
  after commit.
- **Application exposes data, adapters render it.** No serialization or
  transport rendering in the application layer — no `to_payload`, `to_json`
  or JSON shapes. Rendering lives in presentation/infrastructure adapters
  (`YDDD011`).
- **Health vocabulary is reused, not reinvented.** `ProbeStatus`,
  `CheckResult`, `HealthReport`, the probe ports and `CompositeHealthProbe`
  come from `yaddd.shared.application.health`; dependency probes come from
  the plugins (`DatabaseCheck` in `yaddd-sqlalchemy`). App-specific checks
  implement the standard `NamedCheck` port; only genuinely new operational
  vocabulary earns a place in the application layer.
- **Application wire formats** — payload keys, command names, health
  vocabulary — live in `application/*/constants.py`.
