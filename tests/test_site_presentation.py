"""How the board presents itself: the home page's highlights, the figures first on task and entry pages, the quickstart,
the page descriptions, the build stamp, the citation block and the colours. Nothing here ranks anything."""

import html
import pathlib
import re
import shlex
import sys
from fractions import Fraction

import pytest

import site_assets
import site_charts
import site_pages
import site_render
from site_data import ROOT
from test_site import SMOKE, built, smoke_circuit  # noqa: F401  fixtures
from test_site_progress import _entry, _task

sys.path.insert(0, str(ROOT / "cli"))
import synth  # noqa: E402


def _text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def _card(home, tid):
    """The home page's card of one task."""
    return next(c for c in home.split("<div class=taskcard>")[1:] if f"<a href='tasks/{tid}.html'>" in c)


def _scored(built, baselines, submissions, significance=()):  # noqa: F811
    """The smoke task, scored, holding these entries, with `significance` as its significance frontier."""
    board = _task(built, baselines, submissions)
    tb = board["tasks"][SMOKE]
    every = baselines + submissions
    tb.update(significance_frontier=list(significance),
              frontier=[e["submission_id"] for e in site_pages.frontier.pareto_frontier(
                  [{**e["receipt"], "submission_id": e["id"]} for e in every if e["receipt"]["passed"]])])
    return board


# ---- The significant-record line is read off the verifier's own significance rule, and agrees with synth.py targets ----

def test_the_record_line_is_the_loosest_box_of_synth_targets(built):  # noqa: F811
    base = _entry("base", (1000, 300, 0), baseline=True)
    board = _scored(built, [base], [], significance=["base"])
    tb = board["tasks"][SMOKE]
    found = site_pages.record_target(board, tb)
    as_entry = {**base["receipt"], "submission_id": "base", "baseline": True}
    rule = site_pages.next_rule(board["suite"])
    assert rule == "eps_dominance_5"  # suite 0.19.0 (#571): a new entry may not trade T-depth for T-count
    cells = synth.targets([as_entry], [as_entry], tb["task"]["max_ancillas"], board["suite"]["significance_bar"],
                          rule=rule)
    assert found == (0, next(b for b in cells[0]["significant"] if b["axis"] == "t_count"))
    assert found[1]["max_t_count"] == 950 and found[1]["max_t_depth"] == 300 and found[1]["witness"] == "base"
    line = _text(site_pages.target_text(tb["task"], found, rule))
    assert line == "Significant record at T-count ≤ 950 and T-depth ≤ 300, with no ancillas"
    # Under the rule before 0.19.0, T-depth may rise by the bar, and the witness's ancillas are a floor.
    old = {**board, "suite": {k: v for k, v in board["suite"].items() if k != "significance_rule"}}
    k, box = site_pages.record_target(old, tb)
    assert (k, box["max_t_count"], box["max_t_depth"]) == (0, 950, 315)
    assert _text(site_pages.target_text(tb["task"], (k, box))) == "Significant record at T-count ≤ 950 and T-depth ≤ 315"
    # A witness with ancillas sets a looser box, which only a circuit with as many ancillas can use.
    wide = _entry("wide", (2000, 300, 2), baseline=True)
    board = _scored(built, [base, wide], [], significance=["base", "wide"])
    tb = board["tasks"][SMOKE]
    if tb["task"]["max_ancillas"] >= 2:
        k, box = site_pages.record_target(board, tb)
        assert (k, box["max_t_count"], box["witness"]) == (2, 1900, "wide")
        assert "with at most 2 ancillas" in site_pages.target_text(tb["task"], (k, box), rule)
        assert "with 2 ancillas or more" in site_pages.target_text(tb["task"], (k, box))
    # No line on a task that is not scored, or that has no significance point.
    plain = _scored(built, [base], [])
    assert site_pages.record_target(plain, plain["tasks"][SMOKE]) is None
    assert site_pages.target_text(tb["task"], None) == ""


@pytest.mark.parametrize("figures", [
    [(1000, 300, 0)], [(1000, 300, 0), (2000, 300, 2)], [(1000, 300, 0), (1100, 200, 0)], [(7, 3, 0)],
    [(3_333_350_336, 57_423_676, 0), (3_464_707_648, 60_000_001, 1)], [(21, 20, 0), (19, 400, 1)]])
def test_the_record_line_agrees_with_synth_targets_on_every_box(built, figures):  # noqa: F811
    bases = [_entry(f"b{i}", f, baseline=True) for i, f in enumerate(figures)]
    later = _entry("later", (figures[0][0] - 1, figures[0][1], 0), merged_at="2026-12-20T10:00:00Z")
    board = _scored(built, bases, [later], significance=[b["id"] for b in bases])
    tb = board["tasks"][SMOKE]
    found = site_pages.record_target(board, tb)
    every = [{**e["receipt"], "submission_id": e["id"], "baseline": e["baseline"]} for e in bases + [later]]
    points = site_pages.frontier.board_order(every[:len(bases)])
    cells = synth.targets(every, points, tb["task"]["max_ancillas"], board["suite"]["significance_bar"],
                          rule=site_pages.next_rule(board["suite"]))
    boxes = [(k, b) for k in sorted(cells) for b in cells[k]["significant"] if b["axis"] == "t_count"]
    # Each witness's box first appears at its own ancilla count; the loosest of those is the line.
    own = {f"b{i}": f[2] for i, f in enumerate(figures)}
    usable = [(k, b) for k, b in boxes if k == own[b["witness"]]]
    best = max(usable, key=lambda kb: kb[1]["max_t_count"])  # max keeps the first of equals
    assert found == best


def test_a_task_card_and_its_page_show_the_record_line_and_an_open_task_says_so(built):  # noqa: F811
    base = _entry("base", (1000, 300, 0), baseline=True)
    board = _scored(built, [base], [], significance=["base"])
    home = site_pages.home_page(board)
    card = _card(home, SMOKE)
    assert "<p class=target>" in card and "T-count &le; 950 and T-depth &le; 300" in card
    assert site_pages.OPEN_CHIP in card
    page = site_pages.task_page(board, SMOKE)
    strip = page.split("<section class=figstrip")[1].split("</section>")[0]
    assert page.index("class=figstrip") < page.index("<h2 id=problem>")  # the figures before the prose
    assert "To clear the bar:" in strip and "T-count &le; 950" in strip and "best baseline 1,000" in strip
    # A valid entry takes the open chip away.
    one = _entry("one", (800, 320, 0), merged_at="2026-12-20T10:00:00Z", advancing=True)
    card = _card(site_pages.home_page(_scored(built, [base], [one], significance=["base"])), SMOKE)
    assert site_pages.OPEN_CHIP not in card


# ---- The highlights, chosen by a rule the page states ----

def test_the_highlights_follow_the_stated_rule(built):  # noqa: F811
    _, real = built
    base = _entry("base", (1000, 300, 0), baseline=True)
    one = _entry("one", (800, 320, 0), merged_at="2026-12-20T10:00:00Z", advancing=True)
    board = _scored(built, [base], [one], significance=["base"])
    band = site_pages.stat_band(board)
    assert site_pages.STAT_RULE in band and "never by hand" in band and "not a ranking across tasks" in band
    track = board["tasks"][SMOKE]["task"]["track"]
    card = band.split(f"{site_pages.track_name(track)}: largest cut below a baseline")[1].split("</div>")[0]
    assert "&minus;20.0%" in card and "entries/one.html'>800</a>" in card and "best baseline's 1,000" in card
    # The card is the table's row with the largest cut: the same figures as "Where each task stands".
    row = next(r for r in site_pages.baseline_progress(board) if r["track"] == track)
    assert row["cut"] == Fraction(1, 5) and row["top"]["id"] == "one"
    # A track with nothing below a baseline is open, and says so.
    empty = site_pages.stat_band(_scored(built, [base], []))
    assert "<p class=statfig>open</p>" in empty
    assert "1 entry merged" in band and "frontier move" in band
    home = site_pages.home_page(board)
    assert home.index("class=statsbar") < home.index("class=participate") < home.index("<h2 id=progress>") \
        < home.index("class=taskgrid")


def test_the_cut_takes_a_float_figure(built, monkeypatch):  # noqa: F811
    # alpha x T per use, the block-encoding track's first axis, is a float; Fraction(a, b) refused it and the board
    # build crashed on main (issue 548). Shift every figure by a half to give the progress rows floats.
    base = _entry("base", (1000, 300, 0), baseline=True)
    one = _entry("one", (800, 320, 0), merged_at="2026-12-20T10:00:00Z", advancing=True)
    board = _scored(built, [base], [one], significance=["base"])
    at = site_pages._value_at
    monkeypatch.setattr(site_pages, "_value_at", lambda e, axis, size=None: at(e, axis, size) + 0.5)
    track = board["tasks"][SMOKE]["task"]["track"]
    row = next(r for r in site_pages.baseline_progress(board) if r["track"] == track)
    assert abs(float(row["cut"]) - (1000.5 - 800.5) / 1000.5) < 1e-12
    assert "largest cut below a baseline" in site_pages.stat_band(board)


def test_the_table_puts_open_tasks_last_and_marks_them(built):  # noqa: F811
    _, board = built
    table = site_pages.progress_table(board)  # no baselines in this build, so every row is open
    assert "<h2 id=progress>Where each task stands</h2>" in table and "not a ranking across tasks" in table
    rows = re.findall(r"<tr( class=open)?><td", table)
    assert rows and all(rows) and table.count(site_pages.OPEN_CHIP) == len(rows)


# ---- Participate: the quickstart is runnable ----

def test_the_quickstart_commands_parse(built, monkeypatch):  # noqa: F811
    _, board = built
    lines = site_pages.quickstart(board)
    assert lines[0] == f"git clone {site_render.REPO_ROOT}" and lines[2] == "uv sync --frozen --group dev"
    smoke = board["suite"]["smoke_task"]
    task = board["tasks"][smoke]["task"]
    assert lines[3] == site_pages.site_problems.first_command([task])[1]  # the line the smoke task's page shows
    seen = []
    for name in ("cmd_new", "cmd_submit"):
        monkeypatch.setattr(synth, name, lambda args, name=name: seen.append((name, args)) or 0)
    for line in lines:
        words = shlex.split(line.replace("\\\n", " "))
        if "cli/synth.py" in words:
            assert synth.main(words[words.index("cli/synth.py") + 1:]) in (0, None)
    assert [n for n, _ in seen] == ["cmd_new", "cmd_submit"]
    new = seen[0][1]
    assert new.task_id == smoke and new.training_regime == "general" and new.tag == ["trotter-product"]
    assert "trotter-product" in board["suite"]["method_tags"]
    home = site_pages.home_page(board)
    assert "<pre class=quickstart" in home and f"{site_pages.REPO}/AGENTS.md" in home
    for path in ("AGENTS.md", "research/AUTORESEARCH.md", "starter/example_trotter.py"):
        assert (ROOT / path).is_file(), path


# ---- Entry pages: figures first, and a citation ----

def test_an_entry_page_opens_on_its_figures_and_ends_with_how_to_cite_it(built, monkeypatch):  # noqa: F811
    base = _entry("base", (1000, 300, 0), baseline=True)
    one = _entry("one", (800, 320, 0), merged_at="2026-12-20T10:00:00Z", advancing=True)
    two = _entry("two", (700, 300, 0), merged_at="2026-12-21T10:00:00Z", advancing=True, merge_index=1)
    board = _scored(built, [base], [one, two], significance=["base"])
    monkeypatch.setattr(site_render, "BUILD", {"sha": "a" * 40, "time": "2026-12-26T23:07:33Z", "suite": "9.9.9"})
    page = site_pages.entry_page(board, "one")
    strip = _text(page.split("<section class=figstrip")[1].split("</section>")[0])
    assert "T-count 800 −20.0% against the best baseline, 1,000" in strip and "+6.7%" in strip
    assert "Pushed off the frontier by two on 2026-12-21" in strip and "Merge 1 of 2" in strip
    assert "On the Pareto frontier now." in _text(site_pages.entry_page(board, "two"))
    assert page.index("class=figstrip") < page.index("Verified resources")
    cite = page.split("<h2 id=cite>")[1]
    title = re.search(r'^title: "(.+)"$', (ROOT / "CITATION.cff").read_text(), re.M)[1]
    assert f"Ben Castanon, Matthew Coudron, Farrokh Labib, Mathys Rennela, Vincent Russo, and William J. Zeng, \u201c{html.escape(title)}\u201d, entry submissions/one/, board at commit {'a' * 40}" in cite
    assert f"{site_pages.REPO}/CITATION.cff" in cite
    # No share links: the board links out only where its content does.
    for host in ("twitter.com", "x.com/intent", "bsky.app", "linkedin.com"):
        assert host not in page
    # Its description names its figures.
    assert '<meta name=description content="one: T-count 800, T-depth 320, ancillas 0 for ' in page


def test_an_entry_page_links_its_references_and_refuses_an_unknown_key(built):  # noqa: F811
    one = _entry("one", (800, 320, 0), advancing=True)
    one["envelope"] = {"authors": ["@a"], "provenance": {
        "source_repository": "unpublished", "source_revision": "unpublished", "agent_model": "Claude Opus 5.5",
        "references": ["arXiv:2209.03478", "doi:10.1073/pnas.1801723115", "childs2018toward"]}}
    page = site_pages.entry_page(_scored(built, [], [one]), "one")
    facts = page.split("<dt>References</dt><dd>")[1].split("</dd>")[0]
    assert page.index("<dt>AI model</dt>") < page.index("<dt>References</dt>")
    assert facts == ("<a href='https://arxiv.org/abs/2209.03478'>arXiv:2209.03478</a>, "
                     "<a href='https://doi.org/10.1073/pnas.1801723115'>doi:10.1073/pnas.1801723115</a>, "
                     "<a href='../references.html#childs2018toward'>childs2018toward</a>")
    assert "<dt>References</dt>" not in site_pages.entry_page(_scored(built, [], [_entry("two", (800, 320, 0))]), "two")
    for bad in (["nosuchkey2099"], ["arxiv:2209.03478"], [], "arXiv:2209.03478"):
        one["envelope"]["provenance"]["references"] = bad
        with pytest.raises(ValueError, match="submissions/one/submission.json: provenance.references"):
            site_pages.entry_page(_scored(built, [], [one]), "one")


# ---- Every page: a description of its own, a build stamp, no hidden sprite ----

def test_every_page_has_its_own_description_and_the_build_stamp(built):  # noqa: F811
    out, board = built
    descriptions = {}
    for p in out.rglob("*.html"):
        if p.name == "404.html":
            continue
        text = p.read_text()
        m = re.search(r'<meta name=description content="([^"]*)">', text)
        assert m and m[1], p
        descriptions.setdefault(m[1], []).append(p.relative_to(out).as_posix())
        assert "display:none" not in text and "<symbol" not in text, p  # no unused sprite
    shared = {d: ps for d, ps in descriptions.items() if len(ps) > 1}
    assert not shared, shared
    task = (out / "tasks" / f"{SMOKE}.html").read_text()
    assert re.search(r'<meta name=description content="H₂, 4 qubits: [^"]*submitted entr', task)
    # Outside git the build knows the suite but not a commit.
    home = (out / "index.html").read_text()
    rules = f"<a href='{site_render.REPO}/CONTRIBUTING.md#suite-versions'>{board['suite']['version']}</a>"
    assert f"<div class=buildstamp>suite rules {rules}</div>" in home


def test_the_build_stamp_names_the_commit_in_the_footer_and_the_dataset(monkeypatch):
    sha = "0123456789abcdef0123456789abcdef01234567"
    monkeypatch.setattr(site_render, "BUILD", {"sha": sha, "time": "2026-12-26T23:07:33Z", "suite": "0.11.0"})
    stamp = site_render.page_footer()
    assert f"<a href='{site_render.REPO_ROOT}/commit/{sha}'><code>0123456</code></a>" in stamp
    # The version labels the rules; the commit, not the version, says which tasks the board holds.
    assert ("committed 2026-12-26 23:07 UTC &middot; suite rules "
            f"<a href='{site_render.REPO}/CONTRIBUTING.md#suite-versions'>0.11.0</a>") in stamp
    data = site_pages.dataset_markup({"suite": {"version": "0.11.0"}})
    assert f'"version": "{sha}"' in data and '"dateModified": "2026-12-26T23:07:33Z"' in data
    monkeypatch.setattr(site_render, "BUILD", None)
    assert "buildstamp" not in site_render.page_footer() and "dateModified" not in site_pages.dataset_markup(
        {"suite": {"version": "0.11.0"}})


def test_the_build_stamp_of_a_checkout_is_its_head(tmp_path):
    import site_data
    assert site_data.build_stamp(tmp_path, "1.0") == {"sha": None, "time": None, "suite": "1.0"}
    stamp = site_data.build_stamp(ROOT, "1.0")
    if (ROOT / ".git").exists():
        assert re.fullmatch(r"[0-9a-f]{40}", stamp["sha"]) and stamp["time"].endswith("Z")


def test_no_unused_icon_is_kept():
    for name in ("X_ICON", "BSKY_ICON", "LI_ICON", "LINK_ICON", "MARK_SPRITE", "HEX_MARK", "prune_sprite"):
        assert not hasattr(site_assets, name), name


# ---- Colours: WCAG contrast ----

def _luminance(colour):
    if len(colour) == 4:
        colour = "#" + "".join(ch * 2 for ch in colour[1:])
    c = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_and_chart_colours_meet_wcag():
    css = site_assets.SYNTH_CSS
    badge = re.search(r"\.badge\{[^}]*background:(#[0-9a-f]{6});color:(#[0-9a-f]{6})", css)
    assert _contrast(badge[2], badge[1]) >= 4.5  # small text: AA
    selfrep = re.search(r"\.selfrep\{color:(#[0-9a-f]{3,6})", css)[1]
    assert _contrast(selfrep, "#fbfbfd") >= 4.5
    for colour in (*site_charts.SERIES, site_charts.OTHER):
        assert _contrast(colour, "#ffffff") >= 3, colour  # graphical objects: 3:1


# ---- The cost chart ----

def _point(sid, x, y, ancillas=0, front=False):
    return {"id": sid, "href": f"{sid}.html", "kind": "", "x": x, "y": y, "ancillas": ancillas, "frontier": front}


def test_the_staircase_is_the_set_nothing_beats_on_both_axes_and_is_drawn_under_the_markers():
    figures = [(5, 90), (10, 40), (10, 40), (12, 40), (30, 20), (30, 25), (200, 3), (250, 3), (60, 60), (400, 1)]
    points = [_point(f"p{i}", x, y, ancillas=i) for i, (x, y) in enumerate(figures)]
    beaten = {p["id"] for p in points for q in points
              if q["x"] <= p["x"] and q["y"] <= p["y"] and (q["x"] < p["x"] or q["y"] < p["y"])}
    assert site_charts.staircase(points) == {p["id"] for p in points} - beaten == {"p0", "p1", "p2", "p4", "p6", "p9"}
    svg = site_charts.scatter_svg(points, "X", "Y")
    d = re.search(r'<path class=stair d="([^"]+)"', svg)[1]
    assert svg.index("class=stair") < svg.index('class="mark')
    corners = [tuple(map(float, c.split(","))) for c in re.findall(r"[\d.]+,[\d.]+", d)]
    xs = [float(v) for v in re.findall(r"H([\d.]+)", d)]
    ys = [float(v) for v in re.findall(r"V([\d.]+)", d)]
    assert len(corners) == 1 and len(xs) == len(ys) == 4  # four steps join the five distinct corners
    assert xs == sorted(xs) and ys == sorted(ys)  # right and down the page, as cost falls
    assert 72 <= corners[0][0] < min(xs) and max(xs) <= 720 - 16 and 14 <= corners[0][1] < min(ys) and max(ys) <= 380 - 46
    table = site_charts.scatter_table(points, "X", "Y")
    assert table.count("<td data-label=Staircase>yes</td>") == 6
    assert "class=stair" not in site_charts.scatter_svg([_point("a", 1, 1), _point("b", 5, 5)], "X", "Y")  # a single point


def test_an_arithmetic_task_page_has_the_cost_chart(built):  # noqa: F811
    _, board = built
    tid = "arithmetic.mod-mul-12b"
    tb = board["tasks"][tid]

    def entry(sid, count, depth, ancillas):
        return {"id": sid, "baseline": False, "level": "record", "envelope": {"authors": ["@a"]},
                "receipt": {"passed": True, "resources": {"and_count": count, "and_depth": depth, "ancillas": ancillas},
                            "error": {"achieved_error": 0.0, "epsilon_target": 0.0}}}

    ents = [entry("deep-lean", 40, 30, 20), entry("shallow", 90, 8, 60), entry("few-ancillas", 95, 35, 4)]
    board = {**board, "tasks": {**board["tasks"], tid: {**tb, "baselines": [], "submissions": ents,
                                                        "frontier": [e["id"] for e in ents]}},
             "entries": {**board["entries"], **{e["id"]: e for e in ents}}}
    page = site_pages.arith_task_page(board, tid)
    chart = page.split("<h2>AND-depth against AND-count</h2>")[1].split("<h2")[0]
    assert page.index("<h2 id=frontier>") < page.index("<h2>AND-depth against AND-count</h2>") < page.index("<h2 id=entries>")
    assert "<path class=stair" in chart and "off it are on the frontier because of their ancillas" in chart
    assert chart.count("<td data-label=Staircase>yes</td>") == 2  # few-ancillas is on the frontier for its ancillas only


# ---- The FAQ ----

def test_faq_anchors_are_short_unique_and_stable():
    taken = set()
    assert site_pages._anchor("**How do I cite a result?**", taken) == "how-do-i-cite-a-result"
    assert site_pages._anchor("How do I cite a result?", taken) == "how-do-i-cite-a-result-2"
    long = site_pages._anchor("My method is exact in the physical particle-number sector. Does that count?", taken)
    assert len(long) <= 60 and not long.endswith("-")
    assert site_pages._anchor("What is `verify/`, and [this](https://e.com)?", set()) == "what-is-verify-and-this"


@pytest.mark.parametrize("page", ["faq.html", "fieldnotes.html", "index.html"])
def test_old_anchor_pages_are_still_written(built, page):  # noqa: F811
    out, _ = built
    assert (out / page).is_file()
    assert pathlib.Path(out / page).read_text().count("<main") == 1
