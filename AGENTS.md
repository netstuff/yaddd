# Rules for AI agents working in this repository

## Creating a new project from the template

`packages/yaddd-example` is a template, not a library to depend on. Always
create a new project from it with the root Makefile:

```bash
make standalone NAME=<project-name> [OUTPUT=<path>]
```

This runs `scripts/standalone.py`, which rewrites the project identity, drops
monorepo-only `[tool.uv.sources]`, and ignores `.venv`, caches and `uv.lock`.
Never copy `packages/yaddd-example` with `cp`/`cp -r`.

## WPS configuration

WPS rules are configured explicitly in two independent files:

- `./.flake8` — for the `yaddd` libraries in this monorepo;
- `packages/yaddd-example/.flake8` — for the application template and every
  new project copied from it.

Neither config uses `--config` to point at the other. WPS lives in dev
`linting` dependency groups only and is never a runtime dependency.
