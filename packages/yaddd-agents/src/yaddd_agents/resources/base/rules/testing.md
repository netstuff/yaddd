# Testing

Additive to the core rules. Never relaxes core rules; on conflict, core wins.

- **`tests/unit/`** — pure logic, no I/O.
- **`tests/integration/`** — real adapters, real edge transports, real
  infrastructure where practical.
- **`tests/contract/`** — inherit from `yaddd.testing`; only the fixtures are
  local, never the assertions.
- **Run async tests without markers** when the project uses
  `asyncio_mode = "auto"`; write plain `async def test_...`.
- **Reuse the same constants as production code;** shared fixtures live in
  `tests/shared/`.
- **Name the test module after the unit under test.** Within each test kind,
  mirror the production package path (`tests/unit/infrastructure/…`) once a
  second context appears; until then a flat layout is fine. When mirroring,
  add `__init__.py` or keep file names unique — pytest rejects duplicate
  basenames in different directories.
- **Domain rules still apply in tests:** no external aggregate mutation.
