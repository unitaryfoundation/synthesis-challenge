"""Tests for external code contributor credits and use-report issue template label (issue #660)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))

import site_pages  # noqa: E402


def test_code_contributors_loaded_and_rendered():
    rows = site_pages.load_code_contributors()
    handles = {r["handle"] for r in rows}
    assert {"@ZuhalSicim", "@dantebo3010", "@balax-24"} <= handles
    suite = {"status": "frozen", "significance_bar": "0.05", "tracks": {}}
    board = {"suite": suite, "tasks": {}, "families": {}, "entries": {}, "contributors": [], "fieldnotes": []}
    html = site_pages.contributors_page(board)
    assert "Code and tools contributors" in html
    for handle in ("@balax-24", "@dantebo3010", "@ZuhalSicim"):
        assert handle in html
    assert html.index("@balax-24") < html.index("@dantebo3010") < html.index("@ZuhalSicim")
    assert "/pull/453" in html and "/pull/145" in html and "/pull/286" in html


def test_use_report_template_has_label():
    text = (ROOT / ".github" / "ISSUE_TEMPLATE" / "use-report.yml").read_text(encoding="utf-8")
    assert "labels: [use-report]" in text
