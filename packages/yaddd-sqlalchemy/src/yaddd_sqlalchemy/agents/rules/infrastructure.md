# SQLAlchemy persistence

Additive to the base infrastructure rules. This pack relaxes exactly one import
rule: infrastructure may use `sqlalchemy` and `yaddd_sqlalchemy`.

- **Use `SqlTransactionBoundRepository`** for aggregate repositories. It
  registers every created or updated aggregate on the transaction, so the unit
  of work publishes its domain events after a successful commit. Reach for the
  plain `SqlCrudRepository` only where no events exist — lookup tables,
  read-side writes. Do not commit inside a repository.
- **Wire the unit of work as
  `SqlUnitOfWork[Repos](SqlTransaction(SqlSession(session_maker), publisher), repos)`.**
  One `SqlSession` wraps exactly one `AsyncSession` and serves exactly one unit
  of work; never cache sessions or units of work across concurrent requests.
- **Use `VOTypeDecorator`** for columns that hold value objects, so values are
  validated on the way in and on the way out.
- **Use `DatabaseCheck`** as the database probe of the standard health
  vocabulary (`yaddd.shared.application.health`); register it in the
  `CompositeHealthProbe` next to the other dependency checks.
- **Keep SQLAlchemy out of `application`.** The pack also restricts that layer:
  use cases depend on ports, not sessions or tables.
