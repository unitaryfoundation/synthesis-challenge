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
        _entry("deeper", (98, 60, 0)),     # a new trade-off: removes nothing
        _entry("broken", (1, 1, 0), passed=False),
        _entry("both", (97, 49, 0)),       # beats the baseline, and deeper too, but by less than the bar
        _entry("tie", (97, 49, 0)),        # an exact tie moves nothing
        _entry("worse", (120, 70, 0)),
    ])
    recs = {r["submission_id"]: r for r in site_ledger.ledger_records(board)}
    assert [r["submission_id"] for r in site_ledger.ledger_records(board)] == ["deeper", "broken", "both", "tie", "worse"]
    assert not any(r["level"] == "significant_record" for r in recs.values())
    deeper = recs["deeper"]["figures"][0]
    assert deeper["size"] is None and deeper["t_count"] == {"value": 98, "best_before": 100, "change": -2,
                                                             "against": "base"}
    assert deeper["t_depth"] == {"value": 60, "best_before": 50, "change": 10, "against": "base"}
    assert recs["deeper"]["board_advancing"] and recs["deeper"]["removed_from_frontier"] == []
    assert recs["deeper"]["compared_with"] == "best_with_no_more_ancillas"
    # The best earlier value is taken on each axis alone: T-count from "deeper", T-depth from the baseline.
    assert recs["both"]["figures"][0]["t_count"]["best_before"] == 98
    assert recs["both"]["figures"][0]["t_count"]["against"] == "deeper"
    assert recs["both"]["figures"][0]["t_depth"]["best_before"] == 50
    assert recs["both"]["figures"][0]["t_depth"]["against"] == "base"
    assert recs["both"]["removed_from_frontier"] == ["deeper", "base"]  # board order: by T-count
    assert recs["tie"]["board_advancing"] is False and recs["tie"]["removed_from_frontier"] == []
    assert recs["worse"]["board_advancing"] is False and recs["worse"]["figures"][0]["t_count"]["change"] == 23
    assert recs["worse"]["figures"][0]["t_count"]["against"] == "both"  # the first entry listed with that value
    assert recs["broken"]["figures"] is None and recs["broken"]["level"] == "invalid"
    assert recs["broken"]["compared_with"] is None
    assert recs["both"]["axes"] == ["t_count", "t_depth", "ancillas"]
    # Every flag is the replay's: nothing that pushes an entry off the frontier fails to move it.
    assert all(r["board_advancing"] for r in recs.values() if r["removed_from_frontier"])


def test_an_entry_that_is_not_a_significant_record_is_compared_only_with_entries_with_no_more_ancillas():
    board = _board([_entry("base", (100, 50, 0), baseline=True), _entry("base-wide", (100, 40, 3), baseline=True)], [
        _entry("plain", (98, 48, 0)),  # under the bar: 2% and 4% below the baseline it fits
        _entry("one", (97, 48, 1)),
        _entry("wide", (96, 48, 3)),
    ])
    recs = {r["submission_id"]: r for r in site_ledger.ledger_records(board)}
    assert not any(r["level"] == "significant_record" for r in recs.values())
    assert all(r["compared_with"] == "best_with_no_more_ancillas" for r in recs.values())
    # Not the 40 of base-wide, which uses 3 ancillas.
    assert recs["plain"]["figures"][0]["t_depth"] == {"value": 48, "best_before": 50, "change": -2, "against": "base"}
    assert site_ledger.figures_text(recs["plain"]).startswith(
        "T-count 98 (\u22122, \u22122.0%, against 100 in base), T-depth 48 (\u22122, \u22124.0%, against 50 in base)")
    # An entry with 1 ancilla is compared with the earlier entries with 0 or 1, never with 3.
    one = recs["one"]["figures"][0]
    assert one["t_count"] == {"value": 97, "best_before": 98, "change": -1, "against": "plain"}
    assert one["t_depth"] == {"value": 48, "best_before": 48, "change": 0, "against": "plain"}
    assert one["ancillas"] == {"value": 1, "best_before": 0, "change": 1, "against": "base"}
    # One with 3 ancillas is compared with everything listed before it, base-wide included.
    wide = recs["wide"]["figures"][0]
    assert wide["t_depth"] == {"value": 48, "best_before": 40, "change": 8, "against": "base-wide"}
    assert wide["t_count"] == {"value": 96, "best_before": 97, "change": -1, "against": "one"}
    assert all(r["board_advancing"] for r in recs.values())


def test_a_significant_record_is_compared_with_its_witness():
    """Two tasks as they stood on the board, with the figures of their baselines and entries in merge order.

    Each of the three last entries uses ancillas and was a significant record on T-count or T-depth, but an entry with
    more ancillas, or one that is not its witness, had a lower value on that axis.
    """
    lih = dict(task="lih")
    hub = dict(task="hubbard")
    board = _board(
        [_entry("baseline-lih-8q-ancilla-fanout", (19688, 12126, 3), baseline=True, **lih),
         _entry("baseline-lih-8q-commuting-groups", (19688, 14998, 0), baseline=True, **lih),
         _entry("baseline-hubbard-1x4-8q-ancilla-fanout", (24582, 12696, 3), baseline=True, **hub),
         _entry("baseline-hubbard-1x4-8q-commuting-groups", (24582, 13776, 0), baseline=True, **hub),
         _entry("baseline-hubbard-1x4-8q-term-ordered", (17166, 16728, 0), baseline=True, **hub)],
        [_entry("hubbard-1x4-8q-term-order-search", (13822, 9018, 0), **hub),
         _entry("lih-8q-diagonal-center-error-budget", (17516, 14198, 0), **lih),
         _entry("lih-8q-diagonal-center-error-budget-fanout", (17516, 12290, 3), **lih),
         _entry("hubbard-1x4-8q-term-order-search-fanout", (13822, 6128, 2), **hub),
         _entry("lih-8q-diagonal-center-error-budget-fanout1", (17516, 12334, 1), **lih),
         _entry("hubbard-1x4-8q-term-order-search-fanout1", (13822, 6440, 1), **hub)])
    recs = {r["submission_id"]: r for r in site_ledger.ledger_records(board)}
    assert all(r["level"] == "significant_record" and r["compared_with"] == "significance_witness"
               for r in recs.values())
    for sid, r in recs.items():
        cells = [r["figures"][0][a] for a in r["axes"]]
        assert {c["against"] for c in cells} == {r["significance_witness"]}, sid
        assert r["significance_witness"] == board["entries"][sid]["significance"]["significance_witness"]

    fanout1 = recs["lih-8q-diagonal-center-error-budget-fanout1"]
    assert fanout1["significance_witness"] == "lih-8q-diagonal-center-error-budget"
    assert site_ledger.figures_text(fanout1) == (
        "T-count 17,516 (\u00b10, against 17,516 in lih-8q-diagonal-center-error-budget), "
        "T-depth 12,334 (\u22121,864, \u221213.1%, against 14,198 in lih-8q-diagonal-center-error-budget), "
        "ancillas 1 (+1, against 0 in lih-8q-diagonal-center-error-budget)")

    hubbard = recs["hubbard-1x4-8q-term-order-search-fanout1"]
    assert hubbard["significance_witness"] == "hubbard-1x4-8q-term-order-search"
    assert site_ledger.axis_text("t_depth", hubbard["figures"][0]["t_depth"]) == \
        "T-depth 6,440 (\u22122,578, \u221228.6%, against 9,018 in hubbard-1x4-8q-term-order-search)"

    fanout = recs["lih-8q-diagonal-center-error-budget-fanout"]
    assert fanout["significance_witness"] == "baseline-lih-8q-ancilla-fanout"
    assert site_ledger.figures_text(fanout) == (
        "T-count 17,516 (\u22122,172, \u221211.0%, against 19,688 in baseline-lih-8q-ancilla-fanout), "
        "T-depth 12,290 (+164, +1.4%, against 12,126 in baseline-lih-8q-ancilla-fanout), "
        "ancillas 3 (\u00b10, against 3 in baseline-lih-8q-ancilla-fanout)")
    assert site_ledger.comparison_text(fanout) == (
        "Each change is against its significance witness, baseline-lih-8q-ancilla-fanout, the entry the significance "
        "rule measured it against.")


def test_a_family_record_has_a_point_per_scored_size_and_boards_do_not_mix():
    fam = dict(family=FAMILY)
    board = _board([_entry("fam-base", {4: (100, 50, 0), 6: (300, 90, 0)}, baseline=True, **fam),
                    _entry("task-base", (10, 10, 0), baseline=True)],
                   [_entry("fam-one", {4: (90, 50, 0), 6: (310, 90, 0)}, **fam), _entry("task-one", (9, 10, 0))])
    recs = {r["submission_id"]: r for r in site_ledger.ledger_records(board)}
    one = recs["fam-one"]
    assert one["family_id"] == FAMILY and one["task_id"] is None
    assert [row["size"] for row in one["figures"]] == [4, 6]
    assert one["compared_with"] == "significance_witness" and one["significance_witness"] == "fam-base"
    assert one["figures"][1]["t_count"] == {"value": 310, "best_before": 300, "change": 10, "against": "fam-base"}
    assert one["board_advancing"] and one["removed_from_frontier"] == []
    assert recs["task-one"]["figures"][0]["t_count"]["best_before"] == 10  # the family's entries are not listed here
    assert recs["task-one"]["removed_from_frontier"] == ["task-base"]
    text = site_ledger.figures_text(one)
    assert text.startswith("at 4 qubits: T-count 90 (\u221210, \u221210.0%, against 100 in fam-base)")
    assert "; at 6 qubits: T-count 310 (+10, +3.3%, against 300 in fam-base)" in text


def test_the_first_entry_on_a_board_without_baselines_has_nothing_to_compare_with():
    board = _board([], [_entry("first", (5, 5, 0))])
    rec = site_ledger.ledger_records(board)[0]
    assert rec["figures"][0]["t_count"] == {"value": 5, "best_before": None, "change": None, "against": None}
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
    # "newer" is a significant record, so it is compared with its witness, the baseline, not with "older".
    assert "T-count 80 (\u221220, \u221220.0%, against 100 in base)" in body
    assert "T-count 90 (\u221210, \u221210.0%, against 100 in base)" in body
    assert "level" not in re.findall(r"entries/([\w-]+)", body) and "significance witness" in page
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
    assert text["newer"].endswith("T-count 80 (\u221220, \u221220.0%, against 100 in base), T-depth 40 (\u221210, "
                                  "\u221220.0%, against 50 in base), ancillas 0 (\u00b10, against 0 in base). Each change "
                                  "is against its significance witness, base, the entry the significance rule measured it "
                                  "against. Moved the frontier, removing older, base.")
    assert text["level"].endswith("T-count 120 (+30, +33.3%, against 90 in older), T-depth 70 (+20, +40.0%, against 50 "
                                  "in base), ancillas 0 (\u00b10, against 0 in base). Each change is against the lowest "
                                  "earlier value on that axis among the entries with no more ancillas. Did not move the "
                                  "frontier.")
    assert text["newer"].startswith(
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
