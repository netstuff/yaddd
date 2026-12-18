"""Layer isolation rules for yaddd projects."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Layer:
    """A named architectural layer."""

    name: str

    def __str__(self) -> str:
        return self.name


DOMAIN = Layer("domain")
APPLICATION = Layer("application")
INFRASTRUCTURE = Layer("infrastructure")
PRESENTATION = Layer("presentation")
TESTING = Layer("testing")
UNKNOWN = Layer("unknown")

# Layer import rules: current_layer -> allowed imported layers.
# Stdlib and third-party imports are always allowed.
ALLOWED_IMPORTS: dict[Layer, set[Layer]] = {
    DOMAIN: {DOMAIN},
    APPLICATION: {DOMAIN, APPLICATION},
    INFRASTRUCTURE: {DOMAIN, APPLICATION, INFRASTRUCTURE},
    PRESENTATION: {DOMAIN, APPLICATION, PRESENTATION},
    TESTING: {DOMAIN, APPLICATION, INFRASTRUCTURE, PRESENTATION, TESTING},
    UNKNOWN: set(),
}


LAYER_BY_NAME: dict[str, Layer] = {
    "domain": DOMAIN,
    "application": APPLICATION,
    "infrastructure": INFRASTRUCTURE,
    "presentation": PRESENTATION,
}

# Third-party modules the domain layer may import besides ``yaddd`` itself:
# the pydantic serialization stack behind ``PydanticVO`` (``annotated_types``
# constraints and ``pydantic.Field`` included).
DOMAIN_ALLOWED_THIRD_PARTY: frozenset[str] = frozenset({"annotated_types", "pydantic", "yaddd_pydantic"})


def directories_below_import_root(parts: list[str]) -> list[str]:
    """Return the directory segments that live under the project's import root.

    A ``src``-layout project imports from ``src``, so only the segments below
    the last ``src`` count. A flat layout (``app/domain/mod.py``) has no
    ``src`` segment, so every directory except the file itself is considered.
    """
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx] == "src":
            return parts[idx + 1 : -1]
    return parts[:-1]


def layer_from_path(path: Path) -> Layer:
    """Infer the architectural layer from a file path.

    A layer is the first directory named after a layer below the import root,
    so both layouts are recognised by shape, not by package name: flat
    (``app/domain/…``) and src (``<package>/src/<layer>/…``, …). Projects that
    do not happen to be called ``yaddd`` (``packages/yaddd-sqlalchemy/…``,
    ``apps/orders/src/application/…``) are checked too.
    """
    parts = list(path.parts)

    # Tests are allowed to import anything.
    if "tests" in parts or path.name.startswith("test_"):
        return TESTING

    # Plugin packages live in infrastructure by default.
    if "yaddd_sqlalchemy" in parts or "yaddd_pydantic" in parts:
        return INFRASTRUCTURE

    for directory in directories_below_import_root(parts):
        layer = LAYER_BY_NAME.get(directory)
        if layer is not None:
            return layer

    return UNKNOWN


def layer_from_module(module_name: str) -> Layer:
    """Infer the architectural layer from a fully qualified module name.

    Any ``<package>.<layer>.…`` module is recognised, not only ``yaddd.…``, so
    applications built on yaddd (``app.domain.orders``, …) get the same layer
    isolation rules. Slice-first layouts (``app.<slice>.<layer>.…``) are
    recognised too: the layer is the first segment named after a layer at any
    depth. A bare ``<layer>`` module (relative imports such as
    ``from .domain import …`` resolving to ``domain``) is recognised as well.
    """
    if module_name.startswith("yaddd_sqlalchemy") or module_name.startswith("yaddd_pydantic"):
        return INFRASTRUCTURE

    for part in module_name.split("."):
        layer = LAYER_BY_NAME.get(part)
        if layer is not None:
            return layer
    return UNKNOWN


def is_first_party_path(path: Path, module_name: str) -> bool:
    """Return True when ``module_name`` resolves into the project owning ``path``.

    The top-level package of a first-party import is always one of the
    directories containing the importing file: ``app`` for both
    ``app/domain/mod.py`` and the slice-first ``app/orders/domain/mod.py``,
    ``orders`` for ``packages/orders/src/orders/domain/mod.py``. Checking the
    file's own ancestors works for relative and absolute paths alike and does
    not require locating the project root, which a bare path cannot reveal.
    """
    top = module_name.split(".")[0]
    return any(parent.name == top for parent in path.parents)
