"""Layer import rules backed by ``import-linter``.

The layer policy (``.yaddd/layers.json`` or the built-in defaults) is turned
into ``import-linter`` contracts:

* one ``forbidden`` contract per layer for the first-party layers it may not
  import (``YDDD003``);
* one ``yaddd_third_party`` contract per layer with a third-party allowlist
  (``YDDD004``) — ``import-linter`` only has deny-lists, so the allowlist is a
  custom contract type defined here.

The contracts run in-process on a ``grimp`` import graph and broken contracts
are mapped back to :class:`~yaddd_linter.rules.Violation` objects. The same
contracts can be exported as a ``[tool.importlinter]`` table, so plain
``lint-imports`` enforces exactly the same rules.
"""

from __future__ import annotations

import copy
import importlib.util
import sys
from collections.abc import Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, TypedDict, cast

import grimp
from importlinter import Contract, ContractCheck, fields, output
from importlinter.configuration import configure
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain import helpers

from yaddd_linter.config import LayerPolicy
from yaddd_linter.layers import ALLOWED_IMPORTS, DOMAIN_ALLOWED_THIRD_PARTY, LAYER_BY_NAME
from yaddd_linter.rules import Violation

# ``ForbiddenContract.check`` relies on import-linter's settings (timer, …),
# which are normally configured by its CLI entry point.
configure()

TESTING = "testing"

#: Framework packages whose layers are checked like the project's own:
#: ``app.domain`` must not import ``yaddd.infrastructure`` either.
FRAMEWORK_PACKAGES: tuple[str, ...] = ("yaddd",)

THIRD_PARTY_CONTRACT_TYPE = "yaddd_third_party"
THIRD_PARTY_CONTRACT_PATH = "yaddd_linter.import_contracts.ThirdPartyAllowlistContract"


# --------------------------------------------------------------------------
# Custom contract
# --------------------------------------------------------------------------


class IllegalImport(TypedDict):
    """One import of a third-party package that is not on the allowlist."""

    importer: str
    imported: str
    line_numbers: tuple[int, ...]


def _is_stdlib(module_name: str) -> bool:
    top = module_name.split(".")[0]
    return top in sys.stdlib_module_names or top in {"__future__", "_typeshed"}


class ThirdPartyAllowlistContract(Contract):
    """Source modules may only import the listed third-party packages.

    Configuration options:
        - source_modules:      Packages whose imports are checked.
        - allowed_packages:    Top-level third-party packages that may be imported.
                               The standard library is always allowed.

    Requires ``include_external_packages = true``: external packages are
    squashed into their top-level name by grimp, which is exactly the
    granularity of the allowlist.
    """

    type_name = THIRD_PARTY_CONTRACT_TYPE

    source_modules = fields.ListField(subfield=fields.ModuleExpressionField())
    allowed_packages = fields.ListField(subfield=fields.StringField(), required=False, default=[])

    def check(self, graph: grimp.ImportGraph, verbose: bool) -> ContractCheck:
        allowed = set(cast(list[str], self.allowed_packages))
        sources = helpers.module_expressions_to_modules(graph, cast(Any, self.source_modules))
        illegal: list[IllegalImport] = []
        for source in sorted(sources, key=lambda module: module.name):
            importers = {source.name} | graph.find_descendants(source.name)
            for importer in sorted(importers):
                for imported in sorted(graph.find_modules_directly_imported_by(importer)):
                    if not graph.is_module_squashed(imported) or _is_stdlib(imported):
                        continue
                    if imported.split(".")[0] in allowed:
                        continue
                    details = graph.get_import_details(importer=importer, imported=imported)
                    illegal.append(
                        IllegalImport(
                            importer=importer,
                            imported=imported,
                            line_numbers=tuple(sorted({d["line_number"] for d in details})),
                        )
                    )
        return ContractCheck(kept=not illegal, metadata={"illegal_imports": illegal})

    def render_broken_contract(self, check: ContractCheck) -> None:
        for item in cast(list[IllegalImport], check.metadata["illegal_imports"]):
            lines = ", ".join(str(n) for n in item["line_numbers"])
            output.print_error(f"{item['importer']} -> {item['imported']} (l. {lines})")
            output.new_line()


# --------------------------------------------------------------------------
# Layout discovery
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ProjectLayout:
    """The root packages of a project and where they are imported from."""

    import_root: Path
    root_packages: tuple[str, ...]


def _is_package(directory: Path) -> bool:
    return (directory / "__init__.py").is_file()


def _top_package(directory: Path) -> Path:
    """Walk up from a package directory to its top-level package."""
    while _is_package(directory.parent):
        directory = directory.parent
    return directory


def discover_layouts(paths: Iterable[Path]) -> list[ProjectLayout]:
    """Find the import roots of the requested paths and their root packages.

    ``app`` and ``tests`` in a flat layout share the project directory as their
    import root; ``src`` itself is not a package, so its children are the roots.
    """
    import_roots: list[Path] = []
    for raw in paths:
        path = raw.resolve()
        directory = path if path.is_dir() else path.parent
        root = _top_package(directory).parent if _is_package(directory) else directory
        if root not in import_roots:
            import_roots.append(root)
    layouts: list[ProjectLayout] = []
    for root in import_roots:
        # Every package next to the requested one is first-party: ``tests`` imports
        # ``app`` even when only ``tests`` is linted.
        names = tuple(sorted(child.name for child in root.iterdir() if child.is_dir() and _is_package(child)))
        if names:
            layouts.append(ProjectLayout(import_root=root, root_packages=names))
    return layouts


def _is_test_package(module: str) -> bool:
    return any(part == "tests" or part.startswith("test_") for part in module.split("."))


def layer_modules(modules: Iterable[str], root_packages: Sequence[str]) -> dict[str, set[str]]:
    """Map each layer to the packages implementing it.

    A layer package is the first module segment named after a layer
    (``app.domain``, ``app.orders.domain``); test packages form the ``testing``
    layer, mirroring :func:`yaddd_linter.layers.layer_from_path`.
    """
    result: dict[str, set[str]] = {}
    for root in root_packages:
        if _is_test_package(root):
            result.setdefault(TESTING, set()).add(root)
    for module in modules:
        parts = module.split(".")
        if parts[0] not in root_packages or _is_test_package(parts[0]):
            continue
        for idx, part in enumerate(parts[1:], start=1):
            if part in LAYER_BY_NAME:
                result.setdefault(part, set()).add(".".join(parts[: idx + 1]))
                break
    return result


# --------------------------------------------------------------------------
# Contract generation
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EffectivePolicy:
    """Import policy for one layer after defaults are applied."""

    imports: frozenset[str]
    #: ``None`` means any third-party package is allowed.
    third_party: frozenset[str] | None


def effective_policies(configured: Mapping[str, LayerPolicy] | None) -> dict[str, EffectivePolicy]:
    """Return the policy per layer: ``layers.json`` wins over the defaults."""
    policies: dict[str, EffectivePolicy] = {}
    for layer, allowed in ALLOWED_IMPORTS.items():
        if layer.name == "unknown":
            continue
        third_party = DOMAIN_ALLOWED_THIRD_PARTY if layer.name == "domain" else None
        policies[layer.name] = EffectivePolicy(frozenset(a.name for a in allowed), third_party)
    for name, policy in (configured or {}).items():
        policies[name] = EffectivePolicy(policy.imports, policy.third_party)
    return policies


@dataclass(frozen=True, slots=True)
class ContractSpec:
    """An import-linter contract together with the yaddd code it enforces."""

    code: str
    layer: str
    name: str
    type: str
    options: dict[str, str | list[str]] = field(default_factory=dict[str, str | list[str]])


def build_contracts(
    layers: Mapping[str, set[str]],
    policies: Mapping[str, EffectivePolicy],
    framework_layers: Mapping[str, set[str]] | None = None,
    *,
    indirect: bool = False,
) -> list[ContractSpec]:
    """Translate the layer policy into import-linter contracts.

    ``framework_layers`` (``yaddd.domain``, …) are forbidden by the same matrix
    but only for direct imports: chains inside the framework are not the
    project's business.
    """
    specs: list[ContractSpec] = []
    framework_layers = framework_layers or {}
    for layer in sorted(layers):
        sources = sorted(layers[layer])
        policy = policies.get(layer)
        if policy is None:
            continue

        forbidden_layers = [other for other in sorted(layers) if other not in policy.imports]
        forbidden = sorted({m for other in forbidden_layers for m in layers[other]})
        if forbidden:
            specs.append(
                ContractSpec(
                    code="YDDD003",
                    layer=layer,
                    name=f"yaddd: {layer} layer must not import {', '.join(forbidden_layers)}",
                    type=ForbiddenContract.type_name,
                    options={
                        "source_modules": sources,
                        "forbidden_modules": forbidden,
                        "allow_indirect_imports": "false" if indirect else "true",
                    },
                )
            )

        framework_forbidden_layers = [other for other in sorted(framework_layers) if other not in policy.imports]
        framework_forbidden = sorted({m for other in framework_forbidden_layers for m in framework_layers[other]})
        if framework_forbidden:
            specs.append(
                ContractSpec(
                    code="YDDD003",
                    layer=layer,
                    name=f"yaddd: {layer} layer must not import framework {', '.join(framework_forbidden_layers)}",
                    type=ForbiddenContract.type_name,
                    options={
                        "source_modules": sources,
                        "forbidden_modules": framework_forbidden,
                        "allow_indirect_imports": "true",
                    },
                )
            )

        if policy.third_party is not None:
            specs.append(
                ContractSpec(
                    code="YDDD004",
                    layer=layer,
                    name=f"yaddd: {layer} layer third-party allowlist",
                    type=THIRD_PARTY_CONTRACT_TYPE,
                    options={
                        "source_modules": sources,
                        "allowed_packages": sorted(policy.third_party | set(FRAMEWORK_PACKAGES)),
                    },
                )
            )
    return specs


def render_importlinter_config(root_packages: Sequence[str], specs: Sequence[ContractSpec]) -> str:
    """Render the contracts as a ``[tool.importlinter]`` TOML table."""

    def value(raw: str | list[str]) -> str:
        if isinstance(raw, list):
            return "[" + ", ".join(f'"{item}"' for item in raw) + "]"
        if raw in {"true", "false"}:
            return raw
        return f'"{raw}"'

    lines = [
        "[tool.importlinter]",
        f"root_packages = {value(list(root_packages))}",
        "include_external_packages = true",
        f'contract_types = ["{THIRD_PARTY_CONTRACT_TYPE}: {THIRD_PARTY_CONTRACT_PATH}"]',
    ]
    for spec in specs:
        lines += ["", "[[tool.importlinter.contracts]]", f'name = "{spec.name}"', f'type = "{spec.type}"']
        lines += [f"{key} = {value(raw)}" for key, raw in spec.options.items()]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Running
# --------------------------------------------------------------------------

_CONTRACT_CLASSES: dict[str, type[Contract]] = {
    ForbiddenContract.type_name: ForbiddenContract,
    THIRD_PARTY_CONTRACT_TYPE: ThirdPartyAllowlistContract,
}


@contextmanager
def _on_sys_path(directory: Path) -> Generator[None]:
    entry = str(directory)
    sys.path.insert(0, entry)
    try:
        yield
    finally:
        sys.path.remove(entry)


@contextmanager
def _isolated_root_packages(root_packages: Sequence[str]) -> Generator[None]:
    """Hide already-imported root packages while grimp resolves their locations.

    ``importlib.util.find_spec`` (used by grimp) checks ``sys.modules`` before
    ``sys.path``: without this, a ``tests`` or ``app`` package imported from
    another project (e.g. by pytest or a previous LSP workspace) shadows the
    package under ``layout.import_root``.
    """
    prefixes = tuple(f"{name}." for name in root_packages)
    saved = {name: module for name, module in sys.modules.items() if name in root_packages or name.startswith(prefixes)}
    for name in saved:
        del sys.modules[name]
    try:
        yield
    finally:
        for name in list(sys.modules):
            if name in root_packages or name.startswith(prefixes):
                del sys.modules[name]
        sys.modules.update(saved)


def _available_framework_packages(root_packages: Sequence[str]) -> list[str]:
    return [
        name for name in FRAMEWORK_PACKAGES if name not in root_packages and importlib.util.find_spec(name) is not None
    ]


@dataclass(frozen=True, slots=True)
class PreparedProject:
    """A built import graph with the contracts that apply to it."""

    layout: ProjectLayout
    graph: grimp.ImportGraph
    specs: list[ContractSpec]
    #: Framework packages (``yaddd``) added to the graph as internal packages.
    framework_packages: tuple[str, ...] = ()

    @property
    def root_packages(self) -> tuple[str, ...]:
        """Every package import-linter must treat as internal."""
        return (*self.layout.root_packages, *self.framework_packages)


class GraphUnavailableError(Exception):
    """The import graph could not be built (syntax error, missing package, …)."""


Snapshot = tuple[tuple[str, int], ...]


def _snapshot(layout: ProjectLayout) -> Snapshot:
    """Modification times of every module in the project's root packages."""
    entries: list[tuple[str, int]] = []
    for package in layout.root_packages:
        for file in sorted((layout.import_root / package).rglob("*.py")):
            try:
                entries.append((str(file), file.stat().st_mtime_ns))
            except OSError:
                continue
    return tuple(entries)


@contextmanager
def _without_cached_modules(root_packages: Sequence[str]) -> Generator[None]:
    """Evict same-named packages from ``sys.modules`` while grimp scans the project.

    Test runners and host apps may already have imported a package named like a
    linted root package (e.g. ``tests``); grimp would reuse its ``__path__``.
    """
    cached = {
        name: module
        for name, module in list(sys.modules.items())
        if name in root_packages or name.startswith(tuple(f"{pkg}." for pkg in root_packages))
    }
    for name in cached:
        sys.modules.pop(name, None)
    try:
        yield
    finally:
        for name in list(sys.modules):
            if name in root_packages or name.startswith(tuple(f"{pkg}." for pkg in root_packages)):
                sys.modules.pop(name, None)
        sys.modules.update(cached)


def _build_graph(layout: ProjectLayout) -> tuple[grimp.ImportGraph, tuple[str, ...]]:
    with _on_sys_path(layout.import_root), _without_cached_modules(layout.root_packages):
        framework = tuple(_available_framework_packages(layout.root_packages))
        importlib.invalidate_caches()
        try:
            graph = grimp.build_graph(
                *layout.root_packages,
                *framework,
                include_external_packages=True,
                cache_dir=None,
            )
        except Exception as exc:  # grimp raises its own exceptions and ValueError/OSError
            raise GraphUnavailableError(f"cannot build import graph for {layout.import_root}: {exc}") from exc
    return graph, framework


class GraphCache:
    """Reuse import graphs until a module of the project changes on disk.

    Meant for long-running processes such as the LSP server, where many
    documents of one project are checked between edits.
    """

    def __init__(self) -> None:
        self._entries: dict[ProjectLayout, tuple[Snapshot, grimp.ImportGraph, tuple[str, ...]]] = {}

    def get(self, layout: ProjectLayout) -> tuple[grimp.ImportGraph, tuple[str, ...]]:
        """Return the graph and framework packages for ``layout``."""
        snapshot = _snapshot(layout)
        cached = self._entries.get(layout)
        if cached is not None and cached[0] == snapshot:
            return cached[1], cached[2]
        graph, framework = _build_graph(layout)
        self._entries[layout] = (snapshot, graph, framework)
        return graph, framework


def prepare(
    layout: ProjectLayout,
    configured: Mapping[str, LayerPolicy] | None,
    *,
    indirect: bool = False,
    cache: GraphCache | None = None,
) -> PreparedProject:
    """Build (or reuse) the import graph for ``layout`` and derive its contracts.

    Raises:
        GraphUnavailableError: if grimp cannot build the graph.
    """
    graph, framework = cache.get(layout) if cache is not None else _build_graph(layout)
    modules = graph.modules
    layers = layer_modules(modules, layout.root_packages)
    framework_layers: dict[str, set[str]] = {}
    for package in framework:
        for layer in LAYER_BY_NAME:
            if f"{package}.{layer}" in modules:
                framework_layers.setdefault(layer, set()).add(f"{package}.{layer}")
    specs = build_contracts(layers, effective_policies(configured), framework_layers, indirect=indirect)
    return PreparedProject(layout=layout, graph=graph, specs=specs, framework_packages=framework)


def _module_path(import_root: Path, module: str) -> Path:
    base = import_root.joinpath(*module.split("."))
    package_init = base / "__init__.py"
    return package_init if package_init.is_file() else base.with_suffix(".py")


def _indent(path: str, line: int) -> int:
    """Column of the import statement: grimp only reports line numbers."""
    try:
        text = Path(path).read_text(encoding="utf-8").splitlines()[line - 1]
    except (OSError, IndexError):
        return 0
    return len(text) - len(text.lstrip())


def _layer_of(module: str) -> str:
    if _is_test_package(module.split(".")[0]):
        return TESTING
    return next((part for part in module.split(".")[1:] if part in LAYER_BY_NAME), "unknown")


def run_contracts(project: PreparedProject) -> list[Violation]:
    """Check every contract and map broken ones to violations."""
    session_options = {"root_packages": list(project.root_packages), "include_external_packages": "true"}
    violations: list[Violation] = []
    for spec in project.specs:
        contract = _CONTRACT_CLASSES[spec.type](spec.name, session_options, dict(spec.options))
        check = contract.check(copy.deepcopy(project.graph), verbose=False)
        if check.kept:
            continue
        if spec.type == THIRD_PARTY_CONTRACT_TYPE:
            violations.extend(_third_party_violations(project.layout, spec, check))
        else:
            violations.extend(_forbidden_violations(project.layout, spec, check))
    return sorted(set(violations), key=lambda v: (v.path, v.line, v.col, v.code, v.message))


def _third_party_violations(layout: ProjectLayout, spec: ContractSpec, check: ContractCheck) -> list[Violation]:
    result: list[Violation] = []
    for item in cast(list[IllegalImport], check.metadata["illegal_imports"]):
        path = str(_module_path(layout.import_root, item["importer"]))
        for line in item["line_numbers"]:
            result.append(
                Violation(
                    path,
                    line,
                    _indent(path, line),
                    spec.code,
                    f"{spec.layer.capitalize()} layer imports third-party module: {item['imported']!r}",
                )
            )
    return result


def _forbidden_violations(
    layout: ProjectLayout,
    spec: ContractSpec,
    check: ContractCheck,
) -> list[Violation]:
    result: list[Violation] = []
    for chains_data in cast(list[dict[str, Any]], check.metadata["invalid_chains"]):
        upstream_layer = _layer_of(cast(str, chains_data["upstream_module"]))
        for chain in cast(list[list[dict[str, Any]]], chains_data["chains"]):
            first = chain[0]
            path = str(_module_path(layout.import_root, cast(str, first["importer"])))
            if len(chain) == 1:
                message = f"{spec.layer} layer imports from {upstream_layer} layer: {first['imported']!r}"
            else:
                route = " -> ".join(
                    [cast(str, link["importer"]) for link in chain] + [cast(str, chain[-1]["imported"])]
                )
                message = f"{spec.layer} layer imports from {upstream_layer} layer indirectly: {route}"
            for line in cast(tuple[int | None, ...], first["line_numbers"]):
                result.append(Violation(path, line or 1, _indent(path, line or 1), spec.code, message))
    return result


@dataclass(frozen=True, slots=True)
class ContractResult:
    """Violations found by the contracts and the files the import graph covered."""

    violations: list[Violation]
    #: Resolved paths of every module in the graph. Files outside it (no
    #: ``__init__.py``, namespace packages, stdin, projects whose graph could
    #: not be built) are left to the AST checker.
    covered: frozenset[Path]
    #: Why a project was skipped, e.g. a syntax error somewhere in it.
    warnings: list[str] = field(default_factory=list[str])


def _covered_files(project: PreparedProject) -> set[Path]:
    roots = project.layout.root_packages
    return {
        _module_path(project.layout.import_root, module).resolve()
        for module in project.graph.modules
        if module.split(".")[0] in roots
    }


def check_paths(
    paths: Iterable[Path],
    configured: Mapping[str, LayerPolicy] | None,
    *,
    indirect: bool = False,
    cache: GraphCache | None = None,
) -> ContractResult:
    """Run the import contracts for every project the paths belong to.

    The graph always covers whole root packages (an import chain does not stop
    at the requested files), but only violations inside the requested paths
    are reported. A project whose graph cannot be built is skipped with a
    warning, so its files fall back to the AST checker.
    """
    requested = [p.resolve() for p in paths]
    cwd = Path.cwd()
    violations: list[Violation] = []
    covered: set[Path] = set()
    warnings: list[str] = []
    for layout in discover_layouts(requested):
        try:
            project = prepare(layout, configured, indirect=indirect, cache=cache)
        except GraphUnavailableError as exc:
            warnings.append(str(exc))
            continue
        covered |= _covered_files(project)
        for violation in run_contracts(project):
            file = Path(violation.path)
            if not any(file == p or p in file.parents for p in requested):
                continue
            # Report paths the way the AST rules do: relative to where the linter runs.
            if file.is_relative_to(cwd):
                violation = replace(violation, path=str(file.relative_to(cwd)))
            violations.append(violation)
    return ContractResult(violations=violations, covered=frozenset(covered), warnings=warnings)
