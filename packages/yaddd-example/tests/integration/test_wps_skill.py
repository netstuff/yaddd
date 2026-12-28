"""Integration checks: the WPS skill reference stays in sync with `.flake8`."""

import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FLAKE8_PATH = PROJECT_ROOT / ".flake8"
REFERENCE_PATH = PROJECT_ROOT / ".agents" / "skills" / "wps" / "references" / "wps-codes.md"
CODE_PATTERN = re.compile(r"\bWPS\d{3}\b")
HEADING_PATTERN = re.compile(r"^## (Active|Retired) WPS codes \((\d+)\)$", re.MULTILINE)


def _selected_codes() -> set[str]:
    text = FLAKE8_PATH.read_text(encoding="utf-8")
    select = text.split("select =", maxsplit=1)[1].split("max-line-length", maxsplit=1)[0]
    return set(CODE_PATTERN.findall(select))


def _sections() -> dict[str, tuple[int, set[str]]]:
    text = REFERENCE_PATH.read_text(encoding="utf-8")
    headings = list(HEADING_PATTERN.finditer(text))
    sections: dict[str, tuple[int, set[str]]] = {}
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        body = text[match.end() : end]
        codes = {row.split("|", maxsplit=2)[1].strip() for row in body.splitlines() if "| WPS" in row}
        sections[match.group(1)] = (int(match.group(2)), codes)
    return sections


def test_flake8_select_matches_active_reference_table() -> None:
    expected_count, active = _sections()["Active"]
    assert _selected_codes() == active
    assert expected_count == len(active)


def test_retired_reference_table_is_not_selected() -> None:
    expected_count, retired = _sections()["Retired"]
    assert expected_count == len(retired)
    assert retired.isdisjoint(_selected_codes())
