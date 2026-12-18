# yaddd-linter

DDD-aware static analysis for [yaddd](https://github.com/netstuff/yaddd) projects.

## Rules

- **YDDD001** — Direct mutation of an aggregate/entity field outside aggregate methods.
- **YDDD002** — Mutating call on an aggregate attribute outside aggregate methods.
- **YDDD003** — Layer isolation violation between core layers (e.g. domain imports application).
- **YDDD004** — A layer imports a third-party module outside its allowlist. By default
  only the domain layer is restricted (to stdlib, `yaddd` itself, and the pydantic
  serialization stack behind `PydanticVO` — `pydantic`, `yaddd_pydantic` and
  `annotated_types` for field constraints); `.yaddd/layers.json` can set an allowlist
  for any layer.
- **YDDD005** — A yaddd plugin imports another yaddd plugin (e.g. `yaddd_sqlalchemy` imports `yaddd_pydantic`).
- **YDDD006** — A class in `domain/<slice>/aggregates/` does not inherit from `AggregateRoot`/`Entity`
  (a bare dataclass skips invariant checks, identity equality and the event stream).
- **YDDD007** — A data class in `application/**/commands.py` or `application/**/dto.py` does not
  inherit from `yaddd.Command`/`Query`/`DTO` (a bare dataclass or pydantic model bypasses the
  application contract). Constant holders without annotated fields are ignored.
- **YDDD008** — An aggregate module breaks the "one aggregate — one file" rule: more than one
  class, module-level functions or constants, or a module name that does not match the aggregate
  name in snake_case. Entities, value objects, constants and helpers are imported, never declared
  inside an aggregate module.
- **YDDD009** — A presentation schema breaks the layer-linking contract: a `*Request` class in
  `presentation/**/schemas.py` (or a `presentation/**/schemas/` package) does not define
  `to_message()`, or a class inheriting `ApplicationResponse`/`PydanticApplicationResponse` does
  not define a `from_dto()` factory. Purely presentational responses without the application link
  are free of requirements.
- **YDDD010** — Module decomposition limits: a grab-bag module name (`utils.py`, `helpers.py`,
  `common.py`, `misc.py`), more than 300 lines, or more than 10 public top-level names.
  `__init__.py` and test modules are exempt from the size limits. Thresholds are configurable via
  `max_module_lines` and `max_module_public_names` in `[tool.yaddd-linter]`.
- **YDDD011** — Transport rendering in the application layer: a method named `to_payload`,
  `to_json` or `to_jsonable` on an application-layer class. The application layer exposes data;
  rendering into wire formats lives in presentation/infrastructure adapters.
- **YDDD012** — Domain class role violation: a class in the domain layer is declared outside its
  allowed role module or does not use an allowed domain abstraction. Aggregates stay in
  `aggregates/`; entities in `entities/` or `entities.py` (placement enforced by YDDD013);
  value objects in `value_objects.py`; events in `events.py`; rules/specifications
  (and rule dependency Protocols) in `rules.py`; repository ports in `repositories.py`;
  services/factories in their modules; and closed vocabularies (`Enum`/`StrEnum`/`IntEnum` or
  literal constant-holder classes) only in `constants.py`. Plain ad-hoc domain classes are forbidden.
- **YDDD013** — Domain entity placement: an `Entity` subclass (that is not an `AggregateRoot`)
  declared outside the entities location — inside `domain/<slice>/aggregates/`, anywhere else in
  the domain layer, or nested deeper than the slice directory. The `aggregates` package holds only
  aggregates; entities live in `domain/<slice>/entities/` (a package) or `domain/<slice>/entities.py`
  (a single module) — always at the same level as `aggregates/`.

## Usage

```bash
yaddd-linter packages/yaddd/src
```

The default output format is compatible with ruff:

```
packages/yaddd/src/yaddd/application/service.py:42:5: YDDD001 Direct mutation of aggregate field 'status' of variable 'order' outside aggregate methods
```

## CLI options

```
yaddd-linter [OPTIONS] PATHS...

Options:
  --format {text,json}   Output format (default: text).
  --stdin-filename PATH  Filename to use when reading from stdin.
  --select CODES         Comma-separated rule codes to enable.
  --ignore CODES         Comma-separated rule codes to disable.
  --config PATH          Path to pyproject.toml with [tool.yaddd-linter].
  --layers-config PATH   Path to .yaddd/layers.json with per-layer import policies.
  --engine {ast,import-linter}
                         Backend for YDDD003/YDDD004 (default: import-linter;
                         'ast' is deprecated).
  --indirect-imports     Also report indirect import chains between layers.
  --print-importlinter-config
                         Print the layer rules as [tool.importlinter] and exit.
  --version              Show version and exit.
```

## Layer import rules and import-linter

YDDD003 and YDDD004 are checked with [import-linter](https://import-linter.readthedocs.io/):
the layer policy (built-in defaults or `.yaddd/layers.json`) is turned into
import-linter contracts and run on the project's import graph.

- `forbidden` contracts enforce which layers a layer may import (YDDD003);
- a custom `yaddd_third_party` contract enforces the per-layer third-party
  allowlist (YDDD004) — import-linter itself only supports deny-lists.

Wherever the import graph cannot be trusted, the built-in AST checker takes
over, so every file keeps the rules:

- sources read from stdin and unsaved editor buffers (the graph reflects the
  files on disk);
- modules outside a regular package (no `__init__.py`);
- projects whose graph cannot be built, e.g. because of a syntax error in any
  module (the CLI prints a warning).

Only direct imports are reported by default. `--indirect-imports` also reports
import chains (`domain -> shared -> infrastructure`); note that a composition
root importing every layer makes such chains expected.

Export the same rules for plain `lint-imports`:

```bash
yaddd-linter --print-importlinter-config app tests >> pyproject.toml
lint-imports
```

> **Deprecated:** `--engine ast` restores the previous AST-only layer checks.
> It is deprecated since 0.3.0 and planned for removal in 0.4.0.

## Configuration

`yaddd-linter` reads configuration from the nearest `pyproject.toml`:

```toml
[tool.yaddd-linter]
select = ["YDDD001", "YDDD003"]
ignore = ["YDDD004"]
```

CLI flags `--select` and `--ignore` override the configuration file.

Layer policy is read from `.yaddd/layers.json` next to `pyproject.toml`, or from
`--layers-config`:

```json
{
  "schema": 1,
  "layers": {
    "domain": {
      "imports": ["domain"],
      "third_party": ["pydantic", "yaddd_pydantic"]
    }
  }
}
```

Without that file the linter uses the built-in layer rules. The file is
generated by `yaddd-agents`.

## Exit codes

- `0` — no violations found.
- `1` — one or more violations found.
- `2` — CLI or configuration error.

## JSON output

Use `--format json` to emit a machine-readable array:

```bash
echo "from yaddd.application.commands import CreateOrder" \
  | yaddd-linter --stdin-filename app/domain/order.py --format json -
```

```json
[
  {
    "path": "app/domain/order.py",
    "line": 1,
    "col": 0,
    "code": "YDDD003",
    "message": "domain layer imports from application layer: 'yaddd.application.commands'"
  }
]
```

## LSP server

`yaddd-linter` includes a Language Server Protocol server for live diagnostics
in editors.

Start it manually:

```bash
yaddd-linter-lsp
```

The server communicates over stdio and updates diagnostics on:

- `textDocument/didOpen`
- `textDocument/didChange`
- `textDocument/didSave`

Diagnostics are cleared on `textDocument/didClose`.

### Editor setup

- **VSCode**: create an extension that launches `yaddd-linter-lsp` and connects
  via `vscode-languageclient`.
- **Zed**: register `yaddd-linter-lsp` as a language server for Python in
  `settings.json`.
- **JetBrains**: use LSP4IJ or a small plugin that starts `yaddd-linter-lsp`.
- **Neovim / Emacs**: configure the server with your LSP client.

The LSP server reads the same `[tool.yaddd-linter]` configuration from the
nearest `pyproject.toml`.

Layer rules in the editor follow the CLI: while a document matches the file on
disk (open, save) YDDD003/YDDD004 come from import-linter contracts; while it has
unsaved changes they are checked by the AST checker against the buffer. The
import graph is cached and rebuilt only when a module of the project changes on
disk.
