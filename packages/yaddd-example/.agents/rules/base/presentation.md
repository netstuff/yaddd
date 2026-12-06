# Presentation layer

Additive to the core rules. Never relaxes core rules; on conflict, core wins.

- **Parse → dispatch → render.** No business logic and no direct database
  access; talk to `application` through injected ports.
- **HTTP routers, message consumers and the CLI** each stay thin adapters.
- **Adapters conform to the `yaddd.presentation` protocols.** HTTP handlers,
  CLI commands and resolvers implement `HttpHandler`, `CliCommand` and
  `Resolver` structurally; framework types stay inside the adapter.
- **Request schemas implement `RequestSchema[Message]`**: `to_message()`
  builds the command or query, so routers dispatch uniformly —
  `await bus.dispatch(payload.to_message())`. Responses bound to application
  data implement `ApplicationResponse[DTO]` with a `from_dto()` factory;
  purely presentational responses stay plain schemas (`YDDD009`).
- **Use VO types in request and response schemas** so validation happens at the
  edge.
- **Surface strings live in `presentation/*/constants.py`:** route tags, CLI
  command names, error messages, health-check names.
- **Health endpoints reuse the standard rendering** from
  `yaddd.shared.presentation.health` (`report_payload`, `health_status_code`);
  never re-declare the payload shape or the ready-to-status-code mapping.
- **Closed string vocabularies are `StrEnum`, never bare namespace classes.**
  Surface messages (summaries, descriptions, error texts) form a message
  catalog: the member name is the stable key, the value is the default text —
  a `Translator` port wraps them at the edge when i18n arrives. Route paths
  and parameter names are literals at the declaration site: they *are* the
  contract, and tests pin them by repeating them literally. Singleton
  strings live as module-level `Final` constants next to their consumer.
