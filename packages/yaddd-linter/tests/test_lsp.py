"""Tests for yaddd_linter LSP server."""

import textwrap
from pathlib import Path

from lsprotocol.types import (
    TEXT_DOCUMENT_DID_CHANGE,
    TEXT_DOCUMENT_DID_CLOSE,
    TEXT_DOCUMENT_DID_OPEN,
    TEXT_DOCUMENT_DID_SAVE,
    DiagnosticSeverity,
)

from yaddd_linter.lsp import check_document, server


def test_server_features_registered() -> None:
    features: dict = server.lsp.fm.features  # type: ignore[assignment]
    assert TEXT_DOCUMENT_DID_OPEN in features
    assert TEXT_DOCUMENT_DID_CHANGE in features
    assert TEXT_DOCUMENT_DID_SAVE in features
    assert TEXT_DOCUMENT_DID_CLOSE in features


def test_check_document_reports_violation(tmp_path: Path) -> None:
    path = tmp_path / "packages" / "yaddd" / "src" / "yaddd" / "domain" / "order.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("from yaddd.application.commands import CreateOrder\n", encoding="utf-8")

    diagnostics = check_document(f"file://{path}", path.read_text(), path)

    assert len(diagnostics) == 1
    diagnostic = diagnostics[0]
    assert diagnostic.code == "YDDD003"
    assert diagnostic.severity == DiagnosticSeverity.Error
    assert diagnostic.source == "yaddd-linter"
    assert "domain layer imports from application layer" in diagnostic.message


def test_check_document_no_violations(tmp_path: Path) -> None:
    path = tmp_path / "packages" / "yaddd" / "src" / "yaddd" / "application" / "service.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("from yaddd.domain.order import Order\n", encoding="utf-8")

    diagnostics = check_document(f"file://{path}", path.read_text(), path)

    assert diagnostics == []


def test_check_document_honours_config_ignore(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.yaddd-linter]
            ignore = ["YDDD003"]
            """
        ),
        encoding="utf-8",
    )
    path = tmp_path / "packages" / "yaddd" / "src" / "yaddd" / "domain" / "order.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("from yaddd.application.commands import CreateOrder\n", encoding="utf-8")

    diagnostics = check_document(f"file://{path}", path.read_text(), path)

    assert diagnostics == []


def test_check_document_honours_config_select(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.yaddd-linter]
            select = ["YDDD004"]
            """
        ),
        encoding="utf-8",
    )
    path = tmp_path / "packages" / "yaddd" / "src" / "yaddd" / "domain" / "order.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "from yaddd.application.commands import CreateOrder\nimport sqlalchemy\n",
        encoding="utf-8",
    )

    diagnostics = check_document(f"file://{path}", path.read_text(), path)

    codes = {d.code for d in diagnostics}
    assert codes == {"YDDD004"}


def _flat_app(root: Path) -> Path:
    """A flat ``app`` package whose domain module imports application."""
    files = {
        "app/__init__.py": "",
        "app/domain/__init__.py": "",
        "app/domain/order.py": "from app.application import handlers\n",
        "app/application/__init__.py": "",
        "app/application/handlers.py": "",
    }
    for name, source in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(source, encoding="utf-8")
    return root / "app" / "domain" / "order.py"


def test_check_document_saved_buffer_uses_contracts(tmp_path: Path) -> None:
    path = _flat_app(tmp_path)

    diagnostics = check_document(f"file://{path}", path.read_text(), path)

    assert [d.code for d in diagnostics] == ["YDDD003"]
    # import-linter resolves the submodule; the AST checker would report 'app.application'.
    assert "'app.application.handlers'" in diagnostics[0].message


def test_check_document_unsaved_buffer_uses_ast(tmp_path: Path) -> None:
    path = _flat_app(tmp_path)
    buffer = "\nimport os\nfrom app.application import handlers\n"

    diagnostics = check_document(f"file://{path}", buffer, path)

    # Reported against the buffer (line 3), not the file on disk (line 1).
    assert [(d.code, d.range.start.line) for d in diagnostics] == [("YDDD003", 2)]
    assert "'app.application'" in diagnostics[0].message


def test_check_document_survives_syntax_error_elsewhere(tmp_path: Path) -> None:
    path = _flat_app(tmp_path)
    (tmp_path / "app" / "application" / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    diagnostics = check_document(f"file://{path}", path.read_text(), path)

    assert [d.code for d in diagnostics] == ["YDDD003"]
