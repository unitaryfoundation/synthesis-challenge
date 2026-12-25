"""The ledger of frontier changes: ledger.json, the Changes page, dates on the significant records and the feed."""

import json
import re
import xml.etree.ElementTree as ET

import site_exports
import site_ledger
import site_pages
import site_render
from site_data import frontier
from test_site import SMOKE, built, smoke_circuit  # noqa: F401  fixtures

TASK = "task-a"
FAMILY = "family-b"


def _entry(sid, figures, *, baseline=False, passed=True, task=TASK, family=None, merged_at=None):
    """A board entry. `figures` is (T-count, T-depth, ancillas), or {size: (...)} for a family entry."""
    def res(f):
        return dict(zip(frontier.OBJECTIVES, f))
    receipt = ({"passed": passed, "sizes": [{"size": n, "scored": True, "resources": res(f)} for n, f in figures.items()]}
               if isinstance(figures, dict) else {"passed": passed, "resources": res(figures)})
    return {"id": sid, "baseline": baseline, "task_id": None if family else task, "family_id": family, "receipt": receipt,
            "envelope": {"authors": ["@a"]}, "level": "valid", "board_advancing": False, "significance": None,
            **({"merged_at": merged_at} if merged_at else {})}


def _board(baselines, merged, families=None):
    """A board as load_board returns it, with the levels and flags frontier.replay gives `merged` in this order."""
    entries = {e["id"]: e for e in baselines + merged}
    for i, e in enumerate(merged):
        e["merge_index"] = i
    boards = {"tasks": {}, "families": {}}
    for kind, key in (("tasks", "task_id"), ("families", "family_id")):
        for bid in {e[key] for e in baselines + merged if e[key]}:
            bases = [e for e in baselines if e[key] == bid]
            subs = [e for e in merged if e[key] == bid]
            levels, _ = frontier.replay([{**e["receipt"], "submission_id": e["id"]} for e in bases],
                                        [{**e["receipt"], "submission_id": e["id"]} for e in subs], "0.05")
            for e in subs:
                lv = levels[e["id"]]
                e.update(level=lv["level"], board_advancing=lv["board_advancing"], significance=lv)
            boards[kind][bid] = {"baselines": bases, "submissions": subs}
    return {"entries": entries, "merged_order": [e["id"] for e in merged], **boards,
            "suite": {"version": "0.0", "status": "draft"}}


def test_each_record_gives_the_figures_the_best_earlier_value_and_what_it_displaced():
    base = _entry("base", (100, 50, 0), baseline=True)
    board = _board([base], [
        _entry("deeper", (90, 60, 0)),     # a new trade-off: removes nothing
        _entry("broken", (1, 1, 0), passed=False),
        _entry("both", (80, 50, 0)),       # beats the baseline, and deeper too
        _entry("tie", (80, 50, 0)),        # an exact tie moves nothing
        _entry("worse", (120, 70, 0)),
    ])
    recs = {r["submission_id"]: r for r in site_ledger.ledger_records(board)}
    assert [r["submission_id"] for r in site_ledger.ledger_records(board)] == ["deeper", "broken", "both", "tie", "worse"]
    deeper = recs["deeper"]["figures"][0]
    assert deeper["size"] is None and deeper["t_count"] == {"value": 90, "best_before": 100, "change": -10}
    assert deeper["t_depth"] == {"value": 60, "best_before": 50, "change": 10}
    assert recs["deeper"]["board_advancing"] and recs["deeper"]["removed_from_frontier"] == []
    # The best earlier value is taken on each axis alone: T-count from "deeper", T-depth from the baseline.
    assert recs["both"]["figures"][0]["t_count"]["best_before"] == 90
    assert recs["both"]["figures"][0]["t_depth"]["best_before"] == 50
    assert recs["both"]["removed_from_frontier"] == ["deeper", "base"]  # board order: by T-count
    assert recs["tie"]["board_advancing"] is False and recs["tie"]["removed_from_frontier"] == []
    assert recs["worse"]["board_advancing"] is False and recs["worse"]["figures"][0]["t_count"]["change"] == 40
    assert recs["broken"]["figures"] is None and recs["broken"]["level"] == "invalid"
    assert recs["both"]["axes"] == ["t_count", "t_depth", "ancillas"]
    # Every flag is the replay's: nothing that pushes an entry off the frontier fails to move it.
    assert all(r["board_advancing"] for r in recs.values() if r["removed_from_frontier"])


def test_a_family_record_has_a_point_per_scored_size_and_boards_do_not_mix():
    fam = dict(family=FAMILY)
    board = _board([_entry("fam-base", {4: (100, 50, 0), 6: (300, 90, 0)}, baseline=True, **fam),
                    _entry("task-base", (10, 10, 0), baseline=True)],
                   [_entry("fam-one", {4: (90, 50, 0), 6: (310, 90, 0)}, **fam), _entry("task-one", (9, 10, 0))])
    recs = {r["submission_id"]: r for r in site_ledger.ledger_records(board)}
    one = recs["fam-one"]
    assert one["family_id"] == FAMILY and one["task_id"] is None
    assert [row["size"] for row in one["figures"]] == [4, 6]
    assert one["figures"][1]["t_count"] == {"value": 310, "best_before": 300, "change": 10}
    assert one["board_advancing"] and one["removed_from_frontier"] == []
    assert recs["task-one"]["figures"][0]["t_count"]["best_before"] == 10  # the family's entries are not listed here
    assert recs["task-one"]["removed_from_frontier"] == ["task-base"]
    text = site_ledger.figures_text(one)
    assert text.startswith("at 4 qubits: T-count 90 (\u221210, \u221210.0%, against 100)") and "; at 6 qubits:" in text


def test_the_first_entry_on_a_board_without_baselines_has_nothing_to_compare_with():
    board = _board([], [_entry("first", (5, 5, 0))])
    rec = site_ledger.ledger_records(board)[0]
    assert rec["figures"][0]["t_count"] == {"value": 5, "best_before": None, "change": None}
    assert site_ledger.figures_text(rec) == "T-count 5, T-depth 5, ancillas 0"
    assert "(\u00b10, against 0)" in site_ledger.axis_text("ancillas", {"value": 0, "best_before": 0, "change": 0})
    assert site_ledger.axis_text("t_depth", {"value": 76012, "best_before": 2532, "change": 73480}) == \
        "T-depth 76,012 (+73,480, +2,902.1%, against 2,532)"


def _pages_board(built):  # noqa: F811
    """The synthetic board above, with the real suite's smoke task standing in as its task, so the pages can name it."""
    _, real = built
    base = _entry("base", (100, 50, 0), baseline=True, task=SMOKE)
    board = _board([base], [_entry("older", (90, 60, 0), task=SMOKE, merged_at="2026-12-20T08:05:00Z"),
                            _entry("level", (120, 70, 0), task=SMOKE, merged_at="2026-12-21T09:00:00Z"),
                            _entry("newer", (80, 40, 0), task=SMOKE, merged_at="2026-12-22T10:30:00Z")])
    tb = real["tasks"][SMOKE]
    board["tasks"][SMOKE] = {**tb, **board["tasks"][SMOKE]}
    return {**real, **board, "families": {}}


def test_the_changes_page_lists_only_merges_that_moved_a_frontier_newest_first(built):  # noqa: F811
    page = site_pages.changes_page(_pages_board(built))
    body = page.split("<tbody>")[1]
    # "newer" pushes "older" and the baseline off the frontier; "older" was a new trade-off beside the baseline.
    assert re.findall(r"entries/([\w-]+)\.html", body) == ["newer", "older", "base", "older"]
    assert "<time datetime='2026-12-22T10:30:00Z'>2026-12-22&nbsp;10:30</time>" in body
    assert "T-count 80 (\u221210, \u221211.1%, against 90)" in body and "level" not in re.findall(r"entries/([\w-]+)", body)
    assert "2 merges of 3 moved" in page and "href='ledger.json'" in page and "href='feed.xml'" in page
    assert body.count("<td data-label='Pushed off the frontier'>none</td>") == 1


def test_the_significant_records_page_dates_each_record(built):  # noqa: F811
    board = _pages_board(built)
    for e in board["entries"].values():
        if e["id"] == "newer":
            e["level"], e["significance"] = "significant_record", {"advances_by": ["t_count"], "significance_witness": "base"}
    page = site_pages.significant_records_page(board)
    assert "<th>Merged (UTC)</th>" in page and "<td data-label='Merged (UTC)'><time datetime='2026-12-22T10:30:00Z'>" in page


def test_feed_items_carry_the_figures_and_the_change(built):  # noqa: F811
    board = _pages_board(built)
    items = ET.fromstring(site_exports.feed_xml(board)).findall("./channel/item")
    text = {i.findtext("title").split()[0]: i.findtext("description") for i in items}
    assert text["newer"].endswith("T-count 80 (\u221210, \u221211.1%, against 90), T-depth 40 (\u221210, \u221220.0%, "
                                  "against 50), ancillas 0 (\u00b10, against 0). Each change is against the best earlier "
                                  "value on that axis. Moved the frontier, removing older, base.")
    assert text["level"].endswith("Did not move the frontier.") and text["newer"].startswith(
        site_pages.task_title(board["tasks"][SMOKE]["task"]) + ". T-count 80")


def test_the_build_writes_the_ledger_and_every_page_links_the_feed(built):  # noqa: F811
    out, board = built
    data = json.loads((out / "ledger.json").read_text())
    assert [r["submission_id"] for r in data["records"]] == board["merged_order"]
    assert set(data["fields"]) == set(data["records"][0])
    assert all(r["merged_at"] is None for r in data["records"])  # the test tree is not a git checkout
    assert (out / "changes.html").is_file() and "changes.html" in (out / "sitemap.xml").read_text()
    for p in out.rglob("*.html"):
        text = p.read_text()
        assert 'type="application/rss+xml"' in text and text.count("feed.xml") >= 2, p
    assert "ledger.json" in (out / "llms.txt").read_text() and "ledger.json" in (out / "index.html").read_text()
    assert ("changes.html", "Changes") in site_render.NAV
