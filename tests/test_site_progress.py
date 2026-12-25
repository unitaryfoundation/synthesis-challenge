"""Progress over time: the charts by merge date on every ranked axis, on task and family pages, and the home-page table."""

import re

import site_charts
import site_pages
from site_data import frontier
from test_site import SMOKE, built, smoke_circuit  # noqa: F401  fixtures


def _entry(sid, figures, *, baseline=False, merged_at=None, level="valid", advancing=False, merge_index=0, scored=None):
    """A board entry. `figures` is (T-count, T-depth, ancillas), or {size: (...)} for a family entry, whose `scored`
    maps each size to whether it counts."""
    def res(f):
        return dict(zip(frontier.OBJECTIVES, f))
    family = isinstance(figures, dict)
    receipt = ({"passed": True, "sizes": [{"size": n, "scored": scored[n], "resources": res(f)} for n, f in figures.items()]}
               if family else {"passed": True, "resources": res(figures)})
    return {"id": sid, "baseline": baseline, "receipt": receipt, "envelope": {"authors": ["@a"]}, "level": level,
            "task_id": None if family else SMOKE, "family_id": "a-family" if family else None,
            "board_advancing": advancing, "merge_index": merge_index, **({"merged_at": merged_at} if merged_at else {})}


def _task(built, baselines, submissions, role="scored"):  # noqa: F811
    """The built board with the smoke task holding these entries instead."""
    _, board = built
    tb = board["tasks"][SMOKE]
    tb = {**tb, "task": {**tb["task"], "role": role}, "baselines": baselines, "submissions": submissions,
          "frontier": [e["id"] for e in submissions[:1]], "cells": {0: []}}
    entries = {e["id"]: e for e in baselines + submissions}
    return {**board, "tasks": {SMOKE: tb}, "families": {}, "entries": entries, "merged_order": [e["id"] for e in submissions]}


def test_the_chart_is_drawn_against_merge_dates_and_runs_on_to_the_latest_merge():
    day = 86400
    t0 = 1_766_620_800  # 2025-12-25T00:00:00Z
    series = [{"name": "T-count", "colour": None, "base": 1000,
               "points": [(t0 + day, 800, "first", True), (t0 + 3 * day, 900, "worse", False)]}]
    svg = site_charts.progress_svg(series, "T-count", start=t0, end=t0 + 6 * day, timed=True)
    assert "Merged on main (UTC)" in svg and ">26 Dec</text>" in svg and ">31 Dec</text>" in svg
    assert "first: T-count 800, 2025-12-26 00:00 UTC, a significant record" in svg
    run = re.search(r'<path class=run d="([^"]+)"', svg).group(1)
    # Flat at the baseline until the first entry, down to it, then flat to the last merge on the board: nothing after
    # "first" was lower.
    assert run.count("V") == 1 and run.endswith("H690.0") and "class=ref" in svg
    # Several series, as on a family page: each in its own colour, and no single baseline line.
    two = site_charts.progress_svg([{**series[0], "name": "8 qubits", "colour": "#2a78d6"},
                                    {**series[0], "name": "10 qubits", "colour": "#eb6834", "base": 3000}],
                                   "T-count", start=t0, end=t0 + 6 * day, timed=True)
    assert "stroke:#eb6834" in two and "class=ref" not in two and "worse: 10 qubits, T-count 900" in two


def test_the_time_ticks_are_round_and_few():
    t0 = 1_766_620_800
    for span, labels in ((5 * 3600, ["25 Dec 01:00", "02:00"]), (36 * 3600, ["25 Dec 06:00", "12:00", "18:00", "26 Dec"]),
                         (6 * 86400, ["26 Dec", "27 Dec"]), (60 * 86400, [])):
        ticks = site_charts._time_ticks(t0 + 1, t0 + span)
        assert 1 <= len(ticks) <= 7 and all(t0 < t <= t0 + span for t, _ in ticks)
        assert [text for _, text in ticks[:len(labels)]] == labels


def test_a_task_page_charts_every_ranked_axis_by_merge_date(built):  # noqa: F811
    board = _task(built, [_entry("base", (1000, 300, 0), baseline=True)],
                  [_entry("one", (800, 320, 1), merged_at="2026-12-20T10:00:00Z", level="significant_record"),
                   _entry("two", (700, 250, 0), merged_at="2026-12-23T08:00:00Z", merge_index=1)])
    page = site_pages.task_page(board, SMOKE)
    section = page.split("<h2 id=progress>Progress over time</h2>")[1].split("<h2")[0]
    assert [h for h in re.findall(r"<h3>(.*?)</h3>", section)] == [
        "Best T-count so far", "Best T-depth so far", "Fewest ancillas so far"]
    assert section.count("Merged on main (UTC)") == 3 and "runs on to the latest merge on the board" in section
    assert "best so far, now 700" in section and "best so far, now 250" in section and "best baseline, 1,000" in section
    assert "two: T-depth 250, 2026-12-23 08:00 UTC" in section


def test_a_family_page_charts_each_scored_size_on_the_familys_own_figures(built):  # noqa: F811
    _, board = built
    fid, fb = next(iter(board["families"].items()))
    counts = {m["size"]: m["scored"] for m in fb["family"]["members"]}
    scored = sorted(n for n in counts if counts[n])

    def at(*v):
        return {n: (v[0] * (i + 1), v[1], 0) for i, n in enumerate(sorted(counts))}
    fb = {**fb, "family": {**fb["family"], "status": "open"},
          "baselines": [_entry("fam-base", at(100, 50), baseline=True, scored=counts)],
          "submissions": [_entry("fam-one", at(90, 60), merged_at="2026-12-21T00:00:00Z", scored=counts)],
          "frontier": ["fam-one"]}
    board = {**board, "families": {fid: fb}, "entries": {e["id"]: e for e in fb["baselines"] + fb["submissions"]}}
    section = site_pages.family_page(board, fid).split("<h2 id=progress>Progress over time</h2>")[1].split("<h2")[0]
    assert scored and len(scored) < len(counts)  # the unscored sizes get no series
    for n in sorted(counts):
        i = sorted(counts).index(n)
        assert (f"{n} qubits: best so far, now {90 * (i + 1):,}; best baseline, {100 * (i + 1):,}" in section) is counts[n]
        assert (f"fam-one: {n} qubits, T-count {90 * (i + 1):,}" in section) is counts[n]
    assert "on the family's own figures there" in section


def test_the_home_page_table_compares_each_task_with_its_baselines(built):  # noqa: F811
    board = _task(built, [_entry("base", (1000, 300, 0), baseline=True)],
                  [_entry("one", (800, 320, 0), merged_at="2026-12-20T10:00:00Z", advancing=True),
                   _entry("two", (900, 200, 0), merged_at="2026-12-23T08:00:00Z", advancing=True, merge_index=1),
                   _entry("late", (950, 400, 0), merged_at="2026-12-24T08:00:00Z", merge_index=2)])
    table = site_pages.progress_table(board)
    row = re.search(r"<tbody>(.*?)</tbody>", table).group(1)
    assert "<td class=num data-label='Best baseline'>1,000</td>" in row and "entries/one.html'>800</a>" in row
    assert "<td class=num data-label=Reduction>20.0%</td>" in row
    assert "<td data-label='Last change'><time datetime='2026-12-23T08:00:00Z'>2026-12-23</time></td>" in row
    assert "<h2 id=progress>" in site_pages.home_page(board)
    # An entry above the baselines is no reduction, and the smoke test has no row.
    worse = _task(built, [_entry("base", (100, 300, 0), baseline=True)], [_entry("one", (800, 320, 0))])
    assert "data-label=Reduction>none</td>" in site_pages.progress_table(worse)
    assert "Last change'>-</td>" in site_pages.progress_table(worse)
    assert site_pages.progress_table(_task(built, [], [], role="smoke")) == ""
