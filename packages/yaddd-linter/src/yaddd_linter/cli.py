"""CLI entry point for yaddd-linter."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from yaddd_linter import __version__, import_contracts
from yaddd_linter.checker import (
    AggregateBaseChecker,
    AggregateModuleChecker,
    AggregateMutationChecker,
    ApplicationBaseChecker,
    ApplicationSerializationChecker,
    DomainClassRoleChecker,
    EntityPlacementChecker,
    LayerIsolationChecker,
    ModuleShapeChecker,
    PresentationSchemaChecker,
    collect_aggregate_names,
)
from yaddd_linter.config import Config, LayerPolicy, load_config
from yaddd_linter.rules import ALL_CODES, Violation


class _CliError(Exception):
    """An error that should be reported to the user with exit code 2."""


class _JsonEncoder(json.JSONEncoder):
    """Encode pathlib objects as strings for JSON output."""

    def default(self, o: Any) -> Any:
        if isinstance(o, Path):
            return str(o)
        return super().default(o)


def _parse_codes(value: str | None) -> frozenset[str] | None:
    """Parse a comma-separated list of rule codes."""
    if value is None:
        return None
    return frozenset(code.strip() for code in value.split(",") if code.strip())


def _resolve_codes(
    cli_select: frozenset[str] | None,
    cli_ignore: frozenset[str] | None,
    config: Config,
) -> frozenset[str]:
    """Combine CLI flags and config into the final enabled code set."""
    select = cli_select if cli_select is not None else config.select
    ignore = cli_ignore if cli_ignore is not None else config.ignore
    unknown = (select | ignore) - ALL_CODES
    if unknown:
        raise ValueError(f"Unknown yaddd-linter rule codes: {sorted(unknown)}")
    if select:
        return frozenset(code for code in select if code not in ignore)
    return ALL_CODES - ignore


def _load_sources(
    paths: list[Path],
    stdin_filename: Path | None,
) -> list[tuple[Path, str]]:
    """Return (path, source) pairs for all requested inputs."""
    sources: list[tuple[Path, str]] = []
    for path in paths:
        if path.name == "-":
            filename = stdin_filename or Path("<stdin>")
            try:
                sources.append((filename, sys.stdin.read()))
            except OSError as exc:
                raise _CliError(f"Cannot read stdin: {exc}") from exc
            continue

        if path.is_file() and path.suffix == ".py":
            try:
                sources.append((path, path.read_text(encoding="utf-8")))
            except OSError as exc:
                raise _CliError(f"Cannot read {path}: {exc}") from exc
        elif path.is_dir():
            for file in path.rglob("*.py"):
                try:
                    sources.append((file, file.read_text(encoding="utf-8")))
                except OSError as exc:
                    raise _CliError(f"Cannot read {file}: {exc}") from exc
    return sources


#: Codes produced by import-linter contracts when ``--engine import-linter`` is used.
_CONTRACT_CODES: frozenset[str] = frozenset({"YDDD003", "YDDD004"})


def _check_sources(
    sources: list[tuple[Path, str]],
    enabled_codes: frozenset[str],
    layers: Mapping[str, LayerPolicy] | None = None,
    max_module_lines: int = 300,
    max_module_public_names: int = 10,
    *,
    engine: str = "import-linter",
    paths: list[Path] | None = None,
    indirect: bool = False,
    stdin_paths: frozenset[Path] = frozenset(),
) -> list[Violation]:
    """Run all rules against the given sources and filter by enabled codes.

    With the import-linter engine YDDD003/YDDD004 come from contracts for every
    file in the import graph. Files the graph cannot see — modules outside a
    package and sources read from stdin (the buffer may differ from the file on
    disk) — fall back to the AST layer checker, so no file loses the rules.
    """
    files = [path for path, _ in sources]
    aggregates = collect_aggregate_names(files)

    rules = [
        LayerIsolationChecker(layers),
        AggregateMutationChecker(aggregates),
        AggregateBaseChecker(),
        AggregateModuleChecker(),
        DomainClassRoleChecker(),
        EntityPlacementChecker(),
        ApplicationBaseChecker(),
        PresentationSchemaChecker(),
        ApplicationSerializationChecker(),
        ModuleShapeChecker(max_module_lines, max_module_public_names),
    ]

    violations: list[Violation] = []
    covered: frozenset[Path] = frozenset()
    if engine == "import-linter" and enabled_codes & _CONTRACT_CODES:
        disk_paths = [path for path in paths or [] if path.name != "-"]
        result = import_contracts.check_paths(disk_paths, layers, indirect=indirect)
        covered = result.covered
        for warning in result.warnings:
            print(f"warning: {warning}; falling back to AST layer checks", file=sys.stderr)
        violations.extend(v for v in result.violations if v.code in enabled_codes)

    for path, source in sources:
        handled_by_contracts = path not in stdin_paths and path.resolve() in covered
        codes = enabled_codes - _CONTRACT_CODES if handled_by_contracts else enabled_codes
        for rule in rules:
            for violation in rule.check(path, source):
                if violation.code in codes:
                    violations.append(violation)
    return violations


def _stdin_paths(paths: list[Path], stdin_filename: Path | None) -> frozenset[Path]:
    """Return the path a stdin source is reported under, if stdin is read."""
    if any(path.name == "-" for path in paths):
        return frozenset({stdin_filename or Path("<stdin>")})
    return frozenset()


def _print_importlinter_config(paths: list[Path], layers: Mapping[str, LayerPolicy], indirect: bool) -> None:
    """Print the generated ``[tool.importlinter]`` configuration."""
    for layout in import_contracts.discover_layouts(paths):
        try:
            project = import_contracts.prepare(layout, layers, indirect=indirect)
        except import_contracts.GraphUnavailableError as exc:
            raise _CliError(str(exc)) from exc
        print(import_contracts.render_importlinter_config(project.root_packages, project.specs))


def _print_text(violations: list[Violation]) -> None:
    """Print violations in ruff-compatible text format."""
    for violation in violations:
        print(violation)


def _print_json(violations: list[Violation]) -> None:
    """Print violations as a JSON array."""
    payload = [
        {
            "path": violation.path,
            "line": violation.line,
            "col": violation.col,
            "code": violation.code,
            "message": violation.message,
        }
        for violation in violations
    ]
    print(json.dumps(payload, cls=_JsonEncoder, indent=2))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="yaddd-linter",
        description="DDD-aware linter for yaddd projects.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Files or directories to lint. Use '-' for stdin.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--stdin-filename",
        type=Path,
        default=None,
        help="Filename to use when reading from stdin (affects layer detection).",
    )
    parser.add_argument(
        "--select",
        type=str,
        default=None,
        help="Comma-separated list of rule codes to enable.",
    )
    parser.add_argument(
        "--ignore",
        type=str,
        default=None,
        help="Comma-separated list of rule codes to disable.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to pyproject.toml containing [tool.yaddd-linter].",
    )
    parser.add_argument(
        "--layers-config",
        type=Path,
        default=None,
        help="Path to .yaddd/layers.json with per-layer import policies.",
    )
    parser.add_argument(
        "--engine",
        choices=("ast", "import-linter"),
        default=None,
        help="Backend for layer import rules YDDD003/YDDD004 (default: import-linter). "
        "'ast' is deprecated and will be removed.",
    )
    parser.add_argument(
        "--indirect-imports",
        action="store_true",
        help="With --engine import-linter, also report indirect import chains between layers.",
    )
    parser.add_argument(
        "--print-importlinter-config",
        action="store_true",
        help="Print the layer rules as a [tool.importlinter] table for lint-imports and exit.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    args = parser.parse_args(argv)

    if not args.paths:
        parser.error("the following arguments are required: paths")

    engine: str = args.engine or "import-linter"
    if args.engine == "ast":
        print(
            "warning: --engine ast is deprecated since 0.3.0 and will be removed in 0.4.0; "
            "layer rules now run on import-linter by default.",
            file=sys.stderr,
        )

    try:
        config = load_config(args.config, args.layers_config)
        cli_select = _parse_codes(args.select)
        cli_ignore = _parse_codes(args.ignore)
        enabled_codes = _resolve_codes(cli_select, cli_ignore, config)
        if args.print_importlinter_config:
            _print_importlinter_config(args.paths, config.layers, args.indirect_imports)
            return 0
        sources = _load_sources(args.paths, args.stdin_filename)
        violations = _check_sources(
            sources,
            enabled_codes,
            config.layers,
            max_module_lines=config.max_module_lines,
            max_module_public_names=config.max_module_public_names,
            engine=engine,
            paths=args.paths,
            indirect=args.indirect_imports,
            stdin_paths=_stdin_paths(args.paths, args.stdin_filename),
        )
    except _CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        _print_json(violations)
    else:
        _print_text(violations)

    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
