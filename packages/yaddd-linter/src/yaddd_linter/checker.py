"""AST-based linters for yaddd projects."""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from yaddd_linter.aggregate import find_aggregate_classes, is_aggregate_classdef
from yaddd_linter.config import LayerPolicy
from yaddd_linter.layers import (
    ALLOWED_IMPORTS,
    APPLICATION,
    DOMAIN,
    DOMAIN_ALLOWED_THIRD_PARTY,
    PRESENTATION,
    TESTING,
    UNKNOWN,
    Layer,
    directories_below_import_root,
    is_first_party_path,
    layer_from_module,
    layer_from_path,
)
from yaddd_linter.rules import Rule, Violation

_STDLIB_NAMES: frozenset[str] = frozenset(sys.stdlib_module_names)


def _matches_third_party(module_name: str, allowed: frozenset[str]) -> bool:
    """Return True when the module matches an allowed entry or its dotted prefix.

    Top-level entries cover their submodules (``fastapi`` allows
    ``fastapi.responses``); dotted entries sanction exactly that seam
    (``sqlalchemy.ext.asyncio`` allows itself and below, but not ``sqlalchemy``).
    """
    return any(module_name == entry or module_name.startswith(f"{entry}.") for entry in allowed)


def _is_stdlib(module_name: str) -> bool:
    """Return True if the module is part of the Python standard library."""
    top = module_name.split(".")[0]
    return top in _STDLIB_NAMES or top == "_typeshed"


def _is_test_first_party(path: Path, module_name: str) -> bool:
    """Return True for project packages imported by a test file."""
    parts = list(path.parts)
    if "tests" not in parts:
        return False
    index = len(parts) - 1 - parts[::-1].index("tests")
    root = Path(*parts[:index])
    if not root.is_dir():
        return False
    top = module_name.split(".")[0]
    return (root / top).is_dir()


def _is_first_party(path: Path, module_name: str) -> bool:
    """Return True if the module belongs to the project being linted.

    ``yaddd`` itself and every module whose top-level package contains the
    importing file (``app`` in flat and slice-first layouts, ``src/<package>``
    in a src layout) count as first-party; anything else (including
    third-party packages) does not.
    """
    top = module_name.split(".")[0]
    if top == "yaddd":
        return True
    return is_first_party_path(path, module_name)


def _plugin_name(path: Path) -> str | None:
    """Return the plugin package name for files under yaddd_sqlalchemy/yaddd_pydantic."""
    parts = path.parts
    if "yaddd_sqlalchemy" in parts:
        return "yaddd_sqlalchemy"
    if "yaddd_pydantic" in parts:
        return "yaddd_pydantic"
    return None


def _imported_plugin(module_name: str) -> str | None:
    """Return the plugin package name if the imported module is a yaddd plugin."""
    top = module_name.split(".")[0]
    if top in {"yaddd_sqlalchemy", "yaddd_pydantic"}:
        return top
    return None


def _extract_module_name(alias: ast.alias) -> str | None:
    """Return the canonical module name from an import alias."""
    if alias.name:
        return alias.name
    return None


def _is_aggregate_type(name: str, aggregates: set[str]) -> bool:
    """Return True if the given type name refers to a known aggregate/entity."""
    if name in aggregates:
        return True
    # Handle yaddd.domain.entities.AggregateRoot style references lazily.
    if "." in name:
        return name.split(".")[-1] in aggregates
    return False


def _annotation_name(node: ast.expr | None) -> str | None:
    """Extract a simple name from a type annotation node."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parts: list[str] = []
        current: ast.expr = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
        return ".".join(reversed(parts))
    return None


_ABSTRACT_BASES: frozenset[str] = frozenset({"ABC", "Protocol", "ABCMeta"})


def _base_names(node: ast.ClassDef) -> set[str]:
    """Return the simple names of all base classes, including subscripted bases."""
    names: set[str] = set()
    for base in node.bases:
        target = base.value if isinstance(base, ast.Subscript) else base
        name = _annotation_name(target)
        if name:
            names.add(name.split(".")[-1])
    return names


def _is_abstract_classdef(node: ast.ClassDef) -> bool:
    """Return True for abstract classes (ABC, Protocol, ABCMeta metaclass)."""
    if _base_names(node) & _ABSTRACT_BASES:
        return True
    for keyword in node.keywords:
        name = _annotation_name(keyword.value)
        if name and name.split(".")[-1] == "ABCMeta":
            return True
    return False


def _has_annotated_fields(node: ast.ClassDef) -> bool:
    """Return True when the class declares annotated fields (a data carrier)."""
    return any(isinstance(item, ast.AnnAssign) for item in node.body)


def _is_dunder_all(node: ast.stmt) -> bool:
    """Return True for a module-level ``__all__`` assignment."""
    if isinstance(node, ast.AnnAssign):
        return isinstance(node.target, ast.Name) and node.target.id == "__all__"
    if isinstance(node, ast.Assign):
        return all(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets)
    return False


def _snake_case(name: str) -> str:
    """Convert a CamelCase class name to snake_case."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


class LayerIsolationChecker(Rule):
    """Ensure dependency direction between architectural layers.

    YDDD003/YDDD004 run on import-linter contracts by default
    (``import_contracts``) in both the CLI and the LSP server. This checker is
    the fallback wherever the import graph cannot be trusted: unsaved editor
    buffers and stdin, modules without ``__init__.py``, projects whose graph
    fails to build (e.g. a syntax error in any module). It also owns YDDD005.

    TODO(import-linter): drop ``--engine ast`` (deprecated in 0.3.0) in 0.4.0.
    The checker itself stays as the fallback.
    """

    def __init__(self, layers: Mapping[str, LayerPolicy] | None = None) -> None:
        self._layers = layers or {}

    def check(self, path: Path, source: str) -> list[Violation]:
        violations: list[Violation] = []
        current_layer = layer_from_path(path)
        if current_layer is UNKNOWN:
            return violations

        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return violations

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module = _extract_module_name(alias)
                    if module is None:
                        continue
                    violations.extend(self._check_import(path, node.lineno, node.col_offset, current_layer, module))
            elif isinstance(node, ast.ImportFrom):
                if node.module is None:
                    continue
                # Relative imports are only checked if they cross layer boundaries.
                if node.level and node.level > 0:
                    imported_layer = layer_from_module(node.module)
                    if imported_layer is UNKNOWN:
                        continue
                    if imported_layer.name in self._allowed_layer_names(current_layer):
                        continue
                    # Same-layer relative imports are allowed.
                    if imported_layer == current_layer:
                        continue
                    violations.append(
                        Violation(
                            str(path),
                            node.lineno,
                            node.col_offset,
                            "YDDD003",
                            f"{current_layer} layer relative-imports from disallowed layer: {node.module}",
                        )
                    )
                    continue
                module = node.module
                violations.extend(self._check_import(path, node.lineno, node.col_offset, current_layer, module))
        return violations

    def _check_import(
        self,
        path: Path,
        line: int,
        col: int,
        current_layer: Layer,
        module: str,
    ) -> list[Violation]:
        if module == "__future__" or _is_stdlib(module):
            return []

        # YDDD005: plugins must not import each other.
        current_plugin = _plugin_name(path)
        imported_plugin = _imported_plugin(module)
        if current_plugin is not None and imported_plugin is not None and current_plugin != imported_plugin:
            return [
                Violation(
                    str(path),
                    line,
                    col,
                    "YDDD005",
                    f"Plugin {current_plugin!r} imports another plugin: {imported_plugin!r}",
                )
            ]

        if not _is_first_party(path, module) and not _is_test_first_party(path, module):
            if self._third_party_allowed(current_layer, module):
                return []
            return [
                Violation(
                    str(path),
                    line,
                    col,
                    "YDDD004",
                    f"{str(current_layer).capitalize()} layer imports third-party module: {module!r}",
                )
            ]

        imported_layer = layer_from_module(module)
        if imported_layer is UNKNOWN:
            return []
        if imported_layer.name in self._allowed_layer_names(current_layer):
            return []
        return [
            Violation(
                str(path),
                line,
                col,
                "YDDD003",
                f"{current_layer} layer imports from {imported_layer} layer: {module!r}",
            )
        ]

    def _allowed_layer_names(self, current_layer: Layer) -> set[str]:
        """Return allowed first-party layer names for the current layer."""
        policy = self._layers.get(current_layer.name)
        if policy is not None:
            return set(policy.imports)
        return {layer.name for layer in ALLOWED_IMPORTS.get(current_layer, set())}

    def _third_party_allowed(self, current_layer: Layer, module: str) -> bool:
        """Return True when a third-party import is allowed in the layer."""
        policy = self._layers.get(current_layer.name)
        if policy is not None:
            return _matches_third_party(module, policy.third_party)
        if current_layer.name == "domain":
            return _matches_third_party(module, DOMAIN_ALLOWED_THIRD_PARTY)
        return True


class AggregateMutationChecker(Rule):
    """Detect direct mutation of aggregate/entity fields outside their own methods."""

    def __init__(self, aggregate_names: set[str]) -> None:
        self.aggregate_names = aggregate_names

    def check(self, path: Path, source: str) -> list[Violation]:
        violations: list[Violation] = []
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return violations

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                violations.extend(self._check_class(path, node))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                violations.extend(self._check_function(path, node, False, ""))
        return violations

    def _check_class(self, path: Path, class_node: ast.ClassDef) -> list[Violation]:
        violations: list[Violation] = []
        class_is_aggregate = is_aggregate_classdef(class_node)

        for item in class_node.body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            violations.extend(self._check_function(path, item, class_is_aggregate, class_node.name))
        return violations

    def _check_function(
        self,
        path: Path,
        func: ast.FunctionDef | ast.AsyncFunctionDef,
        class_is_aggregate: bool,
        class_name: str,
    ) -> list[Violation]:
        violations: list[Violation] = []
        local_types: dict[str, str] = {}

        if class_is_aggregate:
            # The first positional argument in a method is 'self' and its type is the aggregate.
            local_types["self"] = class_name

        # Collect types from annotated arguments.
        for arg in func.args.args + func.args.kwonlyargs:
            ann = _annotation_name(arg.annotation)
            if ann and _is_aggregate_type(ann, self.aggregate_names):
                local_types[arg.arg] = ann

        # Collect types from annotated assignments in the function body.
        for node in ast.walk(func):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                ann = _annotation_name(node.annotation)
                if ann:
                    local_types[node.target.id] = ann

        # Collect types from constructor calls and aggregate-returning calls.
        for node in ast.walk(func):
            if isinstance(node, ast.Assign):
                value_name = _annotation_name(node.value)
                if not value_name and isinstance(node.value, ast.Call):
                    if isinstance(node.value.func, ast.Name):
                        value_name = node.value.func.id
                    elif isinstance(node.value.func, ast.Attribute):
                        value_name = node.value.func.attr
                if value_name and _is_aggregate_type(value_name, self.aggregate_names):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            local_types[target.id] = value_name

        # Now check for mutations.
        for node in ast.walk(func):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
                for target in targets:
                    if isinstance(target, ast.Attribute):
                        violation = self._check_attribute_mutation(
                            path, target, local_types, class_is_aggregate, class_name
                        )
                        if violation:
                            violations.append(violation)
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Attribute):
                violation = self._check_attribute_mutation(
                    path, node.target, local_types, class_is_aggregate, class_name
                )
                if violation:
                    violations.append(violation)
            elif isinstance(node, ast.Call):
                # Detect mutating calls on aggregate attributes, e.g. order.items.append(x).
                func_node = node.func
                if isinstance(func_node, ast.Attribute) and isinstance(func_node.value, ast.Attribute):
                    inner = func_node.value
                    if isinstance(inner.value, ast.Name):
                        var_name = inner.value.id
                        if var_name == "self" and class_is_aggregate:
                            continue
                        var_type = local_types.get(var_name)
                        if var_type and _is_aggregate_type(var_type, self.aggregate_names):
                            violations.append(
                                Violation(
                                    str(path),
                                    node.lineno,
                                    node.col_offset,
                                    "YDDD002",
                                    f"Mutating call on aggregate attribute '{inner.attr}' "
                                    f"of variable '{var_name}' outside aggregate methods",
                                )
                            )
        return violations

    def _check_attribute_mutation(
        self,
        path: Path,
        target: ast.Attribute,
        local_types: dict[str, str],
        class_is_aggregate: bool,
        class_name: str,
    ) -> Violation | None:
        if not isinstance(target.value, ast.Name):
            return None
        var_name = target.value.id
        if var_name == "self" and class_is_aggregate:
            return None
        var_type = local_types.get(var_name)
        if var_type and _is_aggregate_type(var_type, self.aggregate_names):
            return Violation(
                str(path),
                target.lineno,
                target.col_offset,
                "YDDD001",
                f"Direct mutation of aggregate field '{target.attr}' "
                f"of variable '{var_name}' outside aggregate methods",
            )
        return None


class AggregateBaseChecker(Rule):
    """Ensure aggregate modules subclass AggregateRoot/Entity instead of bare dataclasses."""

    def check(self, path: Path, source: str) -> list[Violation]:
        if layer_from_path(path) is not DOMAIN or "aggregates" not in path.parts:
            return []
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        violations: list[Violation] = []
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            if is_aggregate_classdef(node) or _is_abstract_classdef(node):
                continue
            violations.append(
                Violation(
                    str(path),
                    node.lineno,
                    node.col_offset,
                    "YDDD006",
                    f"Aggregate class {node.name!r} must inherit from yaddd AggregateRoot/Entity; "
                    "a bare dataclass skips invariant checks, identity equality and the event stream",
                )
            )
        return violations


class AggregateModuleChecker(Rule):
    """Ensure an aggregate module holds exactly one aggregate and nothing else."""

    def check(self, path: Path, source: str) -> list[Violation]:
        if layer_from_path(path) is not DOMAIN or "aggregates" not in path.parts:
            return []
        if path.name == "__init__.py":
            return []
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        violations: list[Violation] = []
        classes: list[ast.ClassDef] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                classes.append(node)
                if len(classes) > 1:
                    violations.append(
                        Violation(
                            str(path),
                            node.lineno,
                            node.col_offset,
                            "YDDD008",
                            f"Aggregate module must contain exactly one class; move {node.name!r} to its own module",
                        )
                    )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                violations.append(
                    Violation(
                        str(path),
                        node.lineno,
                        node.col_offset,
                        "YDDD008",
                        f"Aggregate module must not define functions; move {node.name!r} out",
                    )
                )
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and not _is_dunder_all(node):
                violations.append(
                    Violation(
                        str(path),
                        node.lineno,
                        node.col_offset,
                        "YDDD008",
                        "Aggregate module must not declare module-level constants; move them to constants.py",
                    )
                )

        if classes:
            expected = _snake_case(classes[0].name)
            if path.stem != expected:
                violations.append(
                    Violation(
                        str(path),
                        classes[0].lineno,
                        classes[0].col_offset,
                        "YDDD008",
                        f"Aggregate class {classes[0].name!r} does not match module name {path.stem!r}; "
                        f"expected module {expected!r}",
                    )
                )
        return violations


class EntityPlacementChecker(Rule):
    """Ensure domain entities live in the entities package, never in aggregates."""

    def check(self, path: Path, source: str) -> list[Violation]:
        if layer_from_path(path) is not DOMAIN:
            return []
        in_entities = "entities" in path.parts or path.name == "entities.py"
        if in_entities and self._at_slice_level(path):
            return []
        in_aggregates = "aggregates" in path.parts
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        violations: list[Violation] = []
        for node in tree.body:
            if not isinstance(node, ast.ClassDef) or _is_abstract_classdef(node):
                continue
            bases = _base_names(node)
            if "Entity" not in bases or "AggregateRoot" in bases:
                continue
            if in_aggregates:
                message = (
                    f"Domain entity {node.name!r} must not live in the aggregates package; "
                    "the aggregates package holds only aggregates — move the entity to the entities package"
                )
            else:
                message = (
                    f"Domain entity {node.name!r} must live in the entities package; "
                    "move it to domain/<slice>/entities/ or entities.py, next to aggregates/"
                )
            violations.append(
                Violation(
                    str(path),
                    node.lineno,
                    node.col_offset,
                    "YDDD013",
                    message,
                )
            )
        return violations

    def _at_slice_level(self, path: Path) -> bool:
        """Return True when the entities module/package sits next to ``aggregates/``.

        ``entities``/``entities.py`` is valid directly inside the domain
        directory (slice-first and slice-less layouts) or inside a single
        slice directory below it — the same level where ``aggregates/`` lives.
        """
        parts = list(path.parts)
        below = directories_below_import_root(parts)
        if "domain" not in below:
            return True
        domain_pos = below.index("domain")
        if "entities" in below[domain_pos:]:
            return below.index("entities", domain_pos) - domain_pos <= 2
        return len(below) - 1 - domain_pos <= 1


class ApplicationBaseChecker(Rule):
    """Ensure commands, queries and DTOs subclass the yaddd application bases."""

    _REQUIRED_BASES: dict[str, tuple[frozenset[str], str]] = {
        "commands.py": (frozenset({"Command", "Query"}), "yaddd Command/Query"),
        "dto.py": (frozenset({"DTO"}), "yaddd DTO"),
    }

    def check(self, path: Path, source: str) -> list[Violation]:
        requirement = self._REQUIRED_BASES.get(path.name)
        if requirement is None or layer_from_path(path) is not APPLICATION:
            return []
        required, label = requirement
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        violations: list[Violation] = []
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            # Only data carriers are checked: constant holders and abstract
            # bases may live in the same module without inheriting anything.
            if _is_abstract_classdef(node) or not _has_annotated_fields(node):
                continue
            if _base_names(node) & required:
                continue
            violations.append(
                Violation(
                    str(path),
                    node.lineno,
                    node.col_offset,
                    "YDDD007",
                    f"Data class {node.name!r} must inherit from {label}; "
                    "a bare dataclass or pydantic model bypasses the application contract",
                )
            )
        return violations


class PresentationSchemaChecker(Rule):
    """Ensure presentation schemas follow the request/response conversion contracts."""

    _APPLICATION_RESPONSE_BASES: frozenset[str] = frozenset({"ApplicationResponse", "PydanticApplicationResponse"})

    def check(self, path: Path, source: str) -> list[Violation]:
        in_schemas = path.name == "schemas.py" or "schemas" in path.parts
        if layer_from_path(path) is not PRESENTATION or not in_schemas:
            return []
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        violations: list[Violation] = []
        for node in tree.body:
            if not isinstance(node, ast.ClassDef) or _is_abstract_classdef(node):
                continue
            if node.name.endswith("Request") and not self._defines_method(node, "to_message"):
                violations.append(
                    Violation(
                        str(path),
                        node.lineno,
                        node.col_offset,
                        "YDDD009",
                        f"Request schema {node.name!r} must define to_message(); "
                        "routers dispatch uniformly via bus.dispatch(payload.to_message())",
                    )
                )
            if _base_names(node) & self._APPLICATION_RESPONSE_BASES and not self._defines_method(node, "from_dto"):
                violations.append(
                    Violation(
                        str(path),
                        node.lineno,
                        node.col_offset,
                        "YDDD009",
                        f"Response schema {node.name!r} declares an application link "
                        "but must define a from_dto() factory",
                    )
                )
        return violations

    def _defines_method(self, node: ast.ClassDef, name: str) -> bool:
        """Return True when the class body defines a method with the given name."""
        return any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == name for item in node.body
        )


class ApplicationSerializationChecker(Rule):
    """Keep transport rendering out of the application layer."""

    _SERIALIZATION_METHODS: frozenset[str] = frozenset({"to_payload", "to_json", "to_jsonable"})

    def check(self, path: Path, source: str) -> list[Violation]:
        if layer_from_path(path) is not APPLICATION:
            return []
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        violations: list[Violation] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for item in node.body:
                if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if item.name in self._SERIALIZATION_METHODS:
                    violations.append(
                        Violation(
                            str(path),
                            item.lineno,
                            item.col_offset,
                            "YDDD011",
                            f"Application layer must not render transport payloads; "
                            f"move {item.name!r} to a presentation adapter",
                        )
                    )
        return violations


class DomainClassRoleChecker(Rule):
    """Ensure domain classes have an explicit allowed role.

    The domain layer allows only role-specific classes in role-specific modules.
    This prevents ad-hoc classes/enums from leaking into the domain model.
    """

    _VO_BASES: frozenset[str] = frozenset(
        {
            "ValueObject",
            "PydanticVO",
            "SensitiveValueObject",
            "StringValueObject",
            "IntValueObject",
            "FloatValueObject",
            "DecimalValueObject",
            "BoolValueObject",
            "BytesValueObject",
            "DatetimeValueObject",
            "DateValueObject",
            "DictValueObject",
            "ListValueObject",
            "SetValueObject",
            "TupleValueObject",
            "UUIDValueObject",
            "AnyStrValueObject",
            "NumericValueObject",
        }
    )
    _ENUM_BASES: frozenset[str] = frozenset({"Enum", "StrEnum", "IntEnum", "IntFlag", "Flag"})

    def check(self, path: Path, source: str) -> list[Violation]:
        if layer_from_path(path) is not DOMAIN or path.name == "__init__.py":
            return []
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return []

        role = self._module_role(path)
        violations: list[Violation] = []
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            # Aggregate modules are validated by YDDD006/YDDD008.
            if role == "aggregate":
                continue
            allowed, reason = self._is_allowed(role, node)
            if not allowed:
                violations.append(
                    Violation(
                        str(path),
                        node.lineno,
                        node.col_offset,
                        "YDDD012",
                        reason,
                    )
                )
        return violations

    def _module_role(self, path: Path) -> str:
        parts = path.parts
        if "aggregates" in parts:
            return "aggregate"
        name = path.stem
        if name in {"value_objects", "value_object"} or "value_objects" in parts:
            return "value_objects"
        if name in {"events", "event"}:
            return "events"
        if name in {"rules", "rule", "specifications", "specification"}:
            return "rules"
        if name in {"repositories", "repository"}:
            return "repositories"
        if name in {"services", "service"}:
            return "services"
        if name in {"factories", "factory"}:
            return "factories"
        if name == "constants":
            return "constants"
        if name in {"entities", "entity"} or "entities" in parts or "entity" in parts:
            return "entities"
        return "other"

    def _is_allowed(self, role: str, node: ast.ClassDef) -> tuple[bool, str]:
        bases = _base_names(node)
        name = node.name
        if role == "value_objects":
            if bases & self._VO_BASES or any(b.endswith("ValueObject") or b == "PydanticVO" for b in bases):
                return True, ""
            return False, (
                f"Domain value object {name!r} must inherit a sanctioned value-object base "
                "(e.g. PydanticVO/ValueObject); plain classes and enums belong in constants.py"
            )
        if role == "events":
            if "DomainEvent" in bases:
                return True, ""
            return False, f"Domain event {name!r} must inherit DomainEvent"
        if role == "rules":
            if bases & {"BusinessRule", "Specification"} or _is_abstract_classdef(node):
                return True, ""
            return False, (
                f"Domain rule module may define BusinessRule/Specification classes or Protocol dependencies; "
                f"{name!r} is not an allowed rule role"
            )
        if role == "repositories":
            if _is_abstract_classdef(node) or bases & {"CrudRepository", "Repository"}:
                return True, ""
            return False, (
                f"Domain repository module may define repository ports (Protocol/ABC/CrudRepository); "
                f"{name!r} is not an allowed repository role"
            )
        if role == "entities":
            if "Entity" in bases or _is_abstract_classdef(node):
                return True, ""
            return False, f"Domain entity {name!r} must inherit Entity"
        if role == "services":
            if "DomainService" in bases or _is_abstract_classdef(node):
                return True, ""
            return False, f"Domain service {name!r} must inherit DomainService"
        if role == "factories":
            if "Factory" in bases or _is_abstract_classdef(node):
                return True, ""
            return False, f"Domain factory {name!r} must inherit Factory"
        if role == "constants":
            if bases & self._ENUM_BASES:
                return True, ""
            # allow plain namespace/constant-holder classes (no bases or object-like)
            if not bases or bases <= {"object"}:
                if self._has_only_constant_like_members(node):
                    return True, ""
                return False, (
                    f"Constant-holder class {name!r} in constants.py must contain only constant assignments; "
                    "move behavior/state to a domain model"
                )
            return False, (
                f"Domain constants module may contain only Enum/StrEnum/IntEnum or literal constant-holder classes; "
                f"{name!r} must not be a domain model"
            )
        return False, (
            f"Domain class {name!r} is not allowed in this module; "
            "place it in a role module (entities/value_objects/events/rules/repositories/services/factories/constants) "
            "or make it a sanctioned domain abstraction"
        )

    def _has_only_constant_like_members(self, node: ast.ClassDef) -> bool:
        for item in node.body:
            if isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant):
                continue  # docstring
            if isinstance(item, (ast.Assign, ast.AnnAssign)):
                continue
            # allow pass/ellipsis
            if isinstance(item, ast.Pass):
                continue
            if isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant) and item.value.value is Ellipsis:
                continue
            return False
        return True


class ModuleShapeChecker(Rule):
    """Enforce module decomposition limits: no grab-bag names, bounded size."""

    _GRAB_BAG_NAMES: frozenset[str] = frozenset({"utils.py", "helpers.py", "common.py", "misc.py"})

    def __init__(self, max_lines: int = 300, max_public_names: int = 10) -> None:
        self.max_lines = max_lines
        self.max_public_names = max_public_names

    def check(self, path: Path, source: str) -> list[Violation]:
        if path.name == "__init__.py":
            return []

        violations: list[Violation] = []
        if path.name in self._GRAB_BAG_NAMES:
            violations.append(
                Violation(
                    str(path),
                    1,
                    0,
                    "YDDD010",
                    f"Grab-bag module {path.name!r} is forbidden; "
                    "give the shared concept a named module close to the concept it serves",
                )
            )

        if layer_from_path(path) is TESTING:
            return violations
        line_count = len(source.splitlines())
        if line_count > self.max_lines:
            violations.append(
                Violation(
                    str(path),
                    1,
                    0,
                    "YDDD010",
                    f"Module has {line_count} lines (limit {self.max_lines}); split it by context",
                )
            )
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            return violations
        public_names = self._public_names(tree)
        if len(public_names) > self.max_public_names:
            violations.append(
                Violation(
                    str(path),
                    1,
                    0,
                    "YDDD010",
                    f"Module exposes {len(public_names)} public names (limit {self.max_public_names}); "
                    "split it by context",
                )
            )
        return violations

    def _public_names(self, tree: ast.Module) -> list[str]:
        """Collect top-level public names: classes, functions and assignments."""
        names: list[str] = []
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    names.append(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
                for target in targets:
                    if isinstance(target, ast.Name) and not target.id.startswith("_"):
                        names.append(target.id)
        return names


def collect_aggregate_names(paths: list[Path]) -> set[str]:
    """Scan the given paths and collect all aggregate/entity class names."""
    aggregates: set[str] = set()
    for path in paths:
        if path.is_file() and path.suffix == ".py":
            aggregates.update(find_aggregate_classes(path))
        elif path.is_dir():
            for file in path.rglob("*.py"):
                aggregates.update(find_aggregate_classes(file))
    return aggregates
