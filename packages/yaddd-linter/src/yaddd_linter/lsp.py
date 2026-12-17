"""LSP server for yaddd-linter."""
# pyright: reportUnknownMemberType=false

from __future__ import annotations

import logging
import sys
from pathlib import Path

from lsprotocol.types import (
    TEXT_DOCUMENT_DID_CHANGE,
    TEXT_DOCUMENT_DID_CLOSE,
    TEXT_DOCUMENT_DID_OPEN,
    TEXT_DOCUMENT_DID_SAVE,
    Diagnostic,
    DiagnosticSeverity,
    DidChangeTextDocumentParams,
    DidCloseTextDocumentParams,
    DidOpenTextDocumentParams,
    DidSaveTextDocumentParams,
    Position,
    Range,
)
from pygls.server import LanguageServer

from yaddd_linter import __version__, import_contracts
from yaddd_linter.checker import (
    AggregateMutationChecker,
    DomainClassRoleChecker,
    LayerIsolationChecker,
    collect_aggregate_names,
)
from yaddd_linter.config import Config, load_config_for_path
from yaddd_linter.rules import Violation

logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
logger = logging.getLogger(__name__)

server = LanguageServer("yaddd-linter", __version__)


def _violation_to_diagnostic(violation: Violation) -> Diagnostic:
    """Convert a linter violation to an LSP diagnostic."""
    line = max(0, violation.line - 1)
    col = max(0, violation.col)
    return Diagnostic(
        range=Range(
            start=Position(line=line, character=col),
            end=Position(line=line, character=col),
        ),
        message=violation.message,
        severity=DiagnosticSeverity.Error,
        code=violation.code,
        source="yaddd-linter",
    )


#: Layer codes produced by import-linter contracts.
_CONTRACT_CODES: frozenset[str] = frozenset({"YDDD003", "YDDD004"})

#: Import graphs are reused across documents until a module changes on disk.
_graph_cache = import_contracts.GraphCache()


def _matches_disk(path: Path, source: str) -> bool:
    """Return True if the buffer is what is saved on disk."""
    try:
        return path.read_text(encoding="utf-8") == source
    except OSError:
        return False


def _contract_violations(path: Path, config: Config) -> list[Violation] | None:
    """Layer violations for ``path`` from import-linter, or None if the graph does not cover it."""
    result = import_contracts.check_paths([path], config.layers, cache=_graph_cache)
    for warning in result.warnings:
        logger.warning("%s; falling back to AST layer checks", warning)
    if path.resolve() not in result.covered:
        return None
    return result.violations


def check_document(uri: str, source: str, path: Path) -> list[Diagnostic]:
    """Run yaddd-linter rules against a single in-memory document.

    Layer rules (YDDD003/YDDD004) come from import-linter contracts while the
    buffer matches the file on disk (open, save). An unsaved buffer differs
    from what the import graph sees, so its layer rules run on the AST checker
    against the buffer itself — as do files outside the import graph.
    """
    try:
        config = load_config_for_path(path)
    except ValueError as exc:
        logger.warning("Invalid yaddd-linter config for %s: %s", path, exc)
        return []

    contract_violations: list[Violation] | None = None
    if any(config.is_enabled(code) for code in _CONTRACT_CODES) and _matches_disk(path, source):
        contract_violations = _contract_violations(path, config)

    aggregates = collect_aggregate_names([path])
    rules = [
        LayerIsolationChecker(config.layers),
        AggregateMutationChecker(aggregates),
        DomainClassRoleChecker(),
    ]

    violations: list[Violation] = list(contract_violations or [])
    for rule in rules:
        for violation in rule.check(path, source):
            if contract_violations is not None and violation.code in _CONTRACT_CODES:
                continue
            violations.append(violation)
    return [_violation_to_diagnostic(v) for v in violations if config.is_enabled(v.code)]


@server.feature(TEXT_DOCUMENT_DID_OPEN)
def did_open(params: DidOpenTextDocumentParams) -> None:
    """Lint a document when it is opened."""
    text_doc = server.workspace.get_text_document(params.text_document.uri)
    diagnostics = check_document(
        text_doc.uri,
        text_doc.source,
        Path(text_doc.path),
    )
    server.publish_diagnostics(text_doc.uri, diagnostics)


@server.feature(TEXT_DOCUMENT_DID_CHANGE)
def did_change(params: DidChangeTextDocumentParams) -> None:
    """Lint a document when its content changes."""
    text_doc = server.workspace.get_text_document(params.text_document.uri)
    diagnostics = check_document(
        text_doc.uri,
        text_doc.source,
        Path(text_doc.path),
    )
    server.publish_diagnostics(text_doc.uri, diagnostics)


@server.feature(TEXT_DOCUMENT_DID_SAVE)
def did_save(params: DidSaveTextDocumentParams) -> None:
    """Lint a document when it is saved."""
    text_doc = server.workspace.get_text_document(params.text_document.uri)
    diagnostics = check_document(
        text_doc.uri,
        text_doc.source,
        Path(text_doc.path),
    )
    server.publish_diagnostics(text_doc.uri, diagnostics)


@server.feature(TEXT_DOCUMENT_DID_CLOSE)
def did_close(params: DidCloseTextDocumentParams) -> None:
    """Clear diagnostics when a document is closed."""
    server.publish_diagnostics(params.text_document.uri, [])


def main() -> None:
    """Start the LSP server over stdio."""
    server.start_io()


if __name__ == "__main__":
    main()
