"""Tests for the import-linter backed layer rules."""

import io
import json
import textwrap
from pathlib import Path

import pytest

from yaddd_linter import import_contracts as ic
from yaddd_linter.cli import main
from yaddd_linter.config import LayerPolicy


def _write(root: Path, files: dict[str, str]) -> None:
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(source), encoding="utf-8")


def _flat_project(root: Path, extra: dict[str, str] | None = None) -> None:
    """A flat-layout project ``app`` with all four layers and a composition root."""
    files = {
        "app/__init__.py": "",
        "app/composition.py": "from app.infrastructure.repo import Repo\n",
        "app/domain/__init__.py": "",
        "app/domain/order.py": "class Order: ...\n",
        "app/application/__init__.py": "",
        "app/application/handlers.py": "from app.domain.order import Order\n",
        "app/infrastructure/__init__.py": "",
        "app/infrastructure/repo.py": "from app.domain.order import Order\nclass Repo: ...\n",
        "app/presentation/__init__.py": "",
        "app/presentation/api.py": "from app.composition import Repo\n",
        "tests/__init__.py": "",
        "tests/test_order.py": "import pytest\nfrom app.infrastructure.repo import Repo\n",
    }
    files.update(extra or {})
    _write(root, files)


def _codes(violations: list[object]) -> list[tuple[str, int, str]]:
    return sorted((Path(v.path).name, v.line, v.code) for v in violations)  # type: ignore[attr-defined]


def test_discover_layouts_groups_flat_packages(tmp_path: Path) -> None:
    _flat_project(tmp_path)
    layouts = ic.discover_layouts([tmp_path / "app" / "domain"])
    assert layouts == [ic.ProjectLayout(import_root=tmp_path.resolve(), root_packages=("app", "tests"))]


def test_discover_layouts_src_layout(tmp_path: Path) -> None:
    _write(tmp_path, {"src/shop/__init__.py": "", "src/shop/domain/__init__.py": ""})
    layouts = ic.discover_layouts([tmp_path / "src"])
    assert layouts == [ic.ProjectLayout(import_root=(tmp_path / "src").resolve(), root_packages=("shop",))]


def test_layer_modules_finds_nested_layers_and_tests() -> None:
    modules = {"app", "app.domain", "app.domain.x", "app.orders.infrastructure.db", "tests", "tests.domain"}
    layers = ic.layer_modules(modules, ("app", "tests"))
    assert layers == {
        "domain": {"app.domain"},
        "infrastructure": {"app.orders.infrastructure"},
        "testing": {"tests"},
    }


def test_build_contracts_from_default_matrix() -> None:
    layers = {"domain": {"app.domain"}, "infrastructure": {"app.infrastructure"}, "application": {"app.application"}}
    specs = ic.build_contracts(layers, ic.effective_policies(None))
    by_name = {(s.layer, s.code): s for s in specs}

    domain = by_name[("domain", "YDDD003")]
    assert domain.type == "forbidden"
    assert domain.options["forbidden_modules"] == ["app.application", "app.infrastructure"]
    assert domain.options["allow_indirect_imports"] == "true"
    assert by_name[("domain", "YDDD004")].options["allowed_packages"] == [
        "annotated_types",
        "pydantic",
        "yaddd",
        "yaddd_pydantic",
    ]
    # Infrastructure may import everything present, and any third-party package by default.
    assert ("infrastructure", "YDDD003") not in by_name
    assert ("infrastructure", "YDDD004") not in by_name


def test_layers_json_policy_replaces_defaults() -> None:
    layers = {"domain": {"app.domain"}, "application": {"app.application"}}
    policies = ic.effective_policies({"application": LayerPolicy(imports=frozenset({"application"}))})
    specs = ic.build_contracts(layers, policies)
    application = [s for s in specs if s.layer == "application"]
    assert {s.code for s in application} == {"YDDD003", "YDDD004"}
    forbidden = next(s for s in application if s.code == "YDDD003")
    assert forbidden.options["forbidden_modules"] == ["app.domain"]


def test_direct_violations(tmp_path: Path) -> None:
    _flat_project(
        tmp_path,
        {
            "app/domain/order.py": """\
                import sqlalchemy
                from app.infrastructure.repo import Repo


                def lazy() -> None:
                    from ..application import handlers
            """,
        },
    )
    violations = ic.check_paths([tmp_path / "app", tmp_path / "tests"], None).violations
    assert _codes(violations) == [("order.py", 1, "YDDD004"), ("order.py", 2, "YDDD003"), ("order.py", 6, "YDDD003")]
    relative = next(v for v in violations if v.line == 6)
    assert relative.col == 4
    assert "domain layer imports from application layer: 'app.application.handlers'" in relative.message


def test_composition_root_is_only_reported_with_indirect_imports(tmp_path: Path) -> None:
    _flat_project(tmp_path)
    assert ic.check_paths([tmp_path / "app"], None).violations == []

    violations = ic.check_paths([tmp_path / "app"], None, indirect=True).violations
    assert _codes(violations) == [("api.py", 1, "YDDD003")]
    assert "app.presentation.api -> app.composition -> app.infrastructure.repo" in violations[0].message


def test_only_requested_paths_are_reported(tmp_path: Path) -> None:
    _flat_project(tmp_path, {"app/domain/order.py": "import sqlalchemy\n"})
    assert ic.check_paths([tmp_path / "app" / "application"], None).violations == []
    assert len(ic.check_paths([tmp_path / "app" / "domain" / "order.py"], None).violations) == 1


def test_testing_layer_allowlist_from_policy(tmp_path: Path) -> None:
    _flat_project(tmp_path)
    policy = {"testing": LayerPolicy(imports=frozenset(ic.LAYER_BY_NAME) | {"testing"}, third_party=frozenset())}
    violations = ic.check_paths([tmp_path / "tests"], policy).violations
    assert _codes(violations) == [("test_order.py", 1, "YDDD004")]


def test_check_paths_ignores_same_named_package_in_sys_modules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib
    import sys

    foreign = tmp_path / "foreign"
    project = tmp_path / "project"
    _write(foreign, {"tests/__init__.py": "", "tests/test_foreign.py": "import sqlalchemy\n"})
    _flat_project(project)
    monkeypatch.syspath_prepend(str(foreign))
    monkeypatch.delitem(sys.modules, "tests", raising=False)
    monkeypatch.delitem(sys.modules, "tests.test_foreign", raising=False)
    foreign_module = importlib.import_module("tests.test_foreign")

    result = ic.check_paths([project / "tests"], None)

    assert result.violations == []
    assert (project / "tests" / "test_order.py").resolve() in result.covered
    assert (foreign / "tests" / "test_foreign.py").resolve() not in result.covered
    # The previously imported package is restored untouched afterwards.
    assert sys.modules["tests.test_foreign"] is foreign_module


def test_render_importlinter_config_is_valid_toml(tmp_path: Path) -> None:
    import tomllib

    _flat_project(tmp_path)
    layout = ic.discover_layouts([tmp_path / "app"])[0]
    project = ic.prepare(layout, None)
    config = tomllib.loads(ic.render_importlinter_config(project.root_packages, project.specs))["tool"]["importlinter"]
    assert "app" in config["root_packages"]
    assert config["include_external_packages"] is True
    assert {c["type"] for c in config["contracts"]} == {"forbidden", "yaddd_third_party"}


def test_cli_engine_import_linter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _flat_project(tmp_path, {"app/domain/order.py": "from app.application import handlers\n"})
    monkeypatch.chdir(tmp_path)
    exit_code = main(["--engine", "import-linter", "--format", "json", "app"])
    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 1
    assert [(p["path"], p["line"], p["code"]) for p in payload] == [("app/domain/order.py", 1, "YDDD003")]


def test_cli_engine_import_linter_respects_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _flat_project(tmp_path, {"app/domain/order.py": "from app.application import handlers\n"})
    monkeypatch.chdir(tmp_path)
    assert main(["--engine", "import-linter", "--ignore", "YDDD003", "app"]) == 0


def test_check_paths_reports_covered_files(tmp_path: Path) -> None:
    _flat_project(tmp_path, {"scripts/loose.py": "import sqlalchemy\n"})
    covered = ic.check_paths([tmp_path / "app", tmp_path / "scripts"], None).covered
    assert (tmp_path / "app" / "domain" / "order.py").resolve() in covered
    assert (tmp_path / "app" / "__init__.py").resolve() in covered
    assert (tmp_path / "scripts" / "loose.py").resolve() not in covered


def test_graph_cache_reuses_graph_until_a_module_changes(tmp_path: Path) -> None:
    import os

    _flat_project(tmp_path)
    layout = ic.discover_layouts([tmp_path / "app"])[0]
    cache = ic.GraphCache()
    first, _ = cache.get(layout)
    assert cache.get(layout)[0] is first

    module = tmp_path / "app" / "domain" / "order.py"
    module.write_text("import sqlalchemy\n", encoding="utf-8")
    stat = module.stat()
    os.utime(module, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    rebuilt, _ = cache.get(layout)
    assert rebuilt is not first
    assert "sqlalchemy" in rebuilt.find_modules_directly_imported_by("app.domain.order")


def test_check_paths_skips_project_with_syntax_error(tmp_path: Path) -> None:
    _flat_project(tmp_path, {"app/application/broken.py": "def broken(:\n"})
    result = ic.check_paths([tmp_path / "app"], None)
    assert result.violations == []
    assert result.covered == frozenset()
    assert len(result.warnings) == 1
    assert "broken.py" in result.warnings[0]


def test_cli_falls_back_to_ast_on_syntax_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _flat_project(
        tmp_path,
        {
            "app/domain/order.py": "from app.application import handlers\n",
            "app/application/broken.py": "def broken(:\n",
        },
    )
    monkeypatch.chdir(tmp_path)
    assert main(["app"]) == 1
    captured = capsys.readouterr()
    assert captured.out.count("YDDD003") == 1
    assert "falling back to AST layer checks" in captured.err


def test_cli_default_engine_is_import_linter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _flat_project(tmp_path, {"app/domain/order.py": "from app.application import handlers\n"})
    monkeypatch.chdir(tmp_path)
    assert main(["app"]) == 1
    # The contract message names the resolved submodule; the AST checker would say 'app.application'.
    assert "'app.application.handlers'" in capsys.readouterr().out


def test_cli_falls_back_to_ast_outside_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # No __init__.py: grimp cannot see the module, the AST checker still does.
    _write(tmp_path, {"svc/domain/order.py": "from svc.application.commands import CreateOrder\n"})
    monkeypatch.chdir(tmp_path)
    assert main(["svc"]) == 1
    out = capsys.readouterr().out
    assert out.count("YDDD003") == 1


def test_cli_stdin_uses_ast_even_inside_a_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The editor buffer differs from the file on disk, so the graph must not be trusted for it.
    _flat_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO("from app.infrastructure.repo import Repo\n"))
    assert main(["--stdin-filename", "app/domain/order.py", "-"]) == 1
    out = capsys.readouterr().out
    assert out.count("YDDD003") == 1
    assert "app/domain/order.py:1:0" in out


def test_cli_print_importlinter_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _flat_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert main(["--print-importlinter-config", "app"]) == 0
    assert "[tool.importlinter]" in capsys.readouterr().out
