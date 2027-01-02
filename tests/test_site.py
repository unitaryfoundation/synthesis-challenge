"""The board build: pages, escaping, levels and exports, on a small synthetic repository."""

import csv
import hashlib
import http.client
import io
import json
import pathlib
import re

import pytest

import baselines
import blobs
import board_memo
import build
import site_data
import site_exports
import site_fonts
import site_assets
import site_charts
import site_pages
import site_render
import verify
from test_verifier import SMOKE, valid_envelope


@pytest.fixture(scope="module")
def smoke_circuit():
    task, _ = verify.load_task(SMOKE)
    return baselines.build_trotter_circuit(task, baselines.GridSynth(), steps=12, precision=1e-5,
                                           variant="trotter2-gridsynth", submission_id="x")


def add(root, sid, circuit, authors=("@someone",), tamper=False):
    d = root / "submissions" / sid
    d.mkdir(parents=True)
    text = verify.dumps_circuit(circuit["task_id"], circuit["n_qubits"], circuit["gates"])
    (d / "circuit.txt").write_text(text if not tamper else text.replace("CNOT 0 1", "CNOT 1 0", 1))
    env = valid_envelope(sid, circuit, text)
    env["authors"] = list(authors)
    (d / "submission.json").write_text(json.dumps(env, indent=1) + "\n")


def no_baselines():
    """The suite without its baseline list, for synthetic trees that hold no baselines."""
    real = verify.load_suite()
    return pytest.MonkeyPatch.context(), dict(real, baselines=[])


@pytest.fixture(scope="module")
def built(tmp_path_factory, smoke_circuit):
    ctx, suite = no_baselines()
    with ctx as mp:  # patched for this build only, never for the other tests
        mp.setattr(verify, "load_suite", lambda: suite)
        return _built(tmp_path_factory, smoke_circuit)


def _built(tmp_path_factory, smoke_circuit):
    root = tmp_path_factory.mktemp("repo")
    add(root, "alpha-entry", smoke_circuit)
    add(root, "evil-entry", smoke_circuit, authors=("<script>alert(1)</script>", "=cmd|' /C calc'!A0"))
    add(root, "broken-entry", smoke_circuit, tamper=True)
    out = tmp_path_factory.mktemp("site")
    board = build.build(out, root=root)
    return out, board


def test_every_page_and_export_is_written(built):
    out, board = built
    for rel in ("index.html", "rules.html", "significant-records.html", "fieldnotes.html", "references.html", "faq.html",
                "background.html",
                "404.html", "style.css", "favicon.svg", "og-image.png", "leaderboard.json", "leaderboard.csv", "stats.json",
                "feed.xml", "sitemap.xml", "robots.txt", "llms.txt", ".nojekyll"):
        assert (out / rel).is_file(), rel
    for tid in board["tasks"]:
        assert (out / "tasks" / f"{tid}.html").is_file()
    for sid in ("alpha-entry", "evil-entry", "broken-entry"):
        assert (out / "entries" / f"{sid}.html").is_file() and (out / "receipts" / f"{sid}.json").is_file()


def test_levels_come_from_the_verifier(built):
    _, board = built
    e = board["entries"]
    assert e["alpha-entry"]["receipt"]["passed"] and e["alpha-entry"]["level"] in ("valid", "record")
    assert not e["broken-entry"]["receipt"]["passed"] and e["broken-entry"]["level"] == "invalid"
    assert e["evil-entry"]["level"] == "invalid" and "author" in e["evil-entry"]["receipt"]["reason"]
    # An entry rejected before its task loaded is still listed on its declared task.
    smoke = board["tasks"][SMOKE]
    assert {x["id"] for x in smoke["submissions"]} == {"alpha-entry", "evil-entry", "broken-entry"}
    # The smoke task never has significant records.
    assert all(x["level"] != "significant_record" for x in e.values())


def test_submitted_strings_are_escaped_everywhere(built):
    out, _ = built
    for p in out.rglob("*.html"):
        assert "<script>alert(1)" not in p.read_text(), p
    rows = list(csv.DictReader(io.StringIO((out / "leaderboard.csv").read_text())))
    evil = next(r for r in rows if r["submission_id"] == "evil-entry")
    assert not evil["authors"].startswith(("=", "+", "-", "@"))


def test_exports_are_consistent_with_the_board(built):
    out, board = built
    data = json.loads((out / "leaderboard.json").read_text())
    assert data["draft"] is (board["suite"].get("status") != "frozen")
    assert {r["submission_id"] for r in data["entries"]} == {"alpha-entry", "evil-entry", "broken-entry"}
    stats = json.loads((out / "stats.json").read_text())
    assert stats["submissions"] == 3 and stats["valid_submissions"] == 1  # the malformed author is refused
    # The data release, counted from the pins at build time (issue #484), once in stats.json and once on the Rules page.
    pins = blobs.load_pins()
    assert stats["data_release"] == {"assets": len(pins), "bytes": sum(p["size"] for p in pins.values())}
    assert stats["data_release"]["assets"] >= 1
    rules = (out / "rules.html").read_text()
    assert (f"They come to {stats['data_release']['assets']:,} files and "
            f"{stats['data_release']['bytes'] / 1e6:,.1f} MB") in rules
    sitemap = (out / "sitemap.xml").read_text()
    assert "index.html" in sitemap and "fieldnotes.html" in sitemap and "404.html" not in sitemap


def test_every_page_carries_the_draft_banner_until_freeze_and_none_after(built):
    out, board = built
    frozen = board["suite"].get("status") == "frozen"
    pages = list(out.rglob("*.html"))
    assert pages
    for p in pages:
        assert ("class=draftbar" in p.read_text()) != frozen, p


def test_pages_stay_small(built):
    out, _ = built
    for p in out.rglob("*.html"):
        assert p.stat().st_size < 200_000, p


def test_a_build_outside_git_falls_back_to_id_order(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    add(root, "beta-entry", smoke_circuit)
    add(root, "alpha-entry", smoke_circuit)
    board = build.build(tmp_path / "site", root=root)
    assert board["merged_order"] == ["alpha-entry", "beta-entry"]


def test_the_build_fails_without_its_baselines(tmp_path, smoke_circuit):
    root = tmp_path / "repo"
    add(root, "alpha-entry", smoke_circuit)
    with pytest.raises(ValueError, match="baselines missing"):
        build.build(tmp_path / "site", root=root)


def test_merge_order_follows_main_not_branch_commit_dates(tmp_path, smoke_circuit, monkeypatch):
    import subprocess
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    root.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org", "HOME": str(tmp_path), "PATH": __import__("os").environ["PATH"]}
    def git(*a, date=None):
        e = dict(env, **({"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}))
        subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, env=e)
    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "start", date="2026-01-01T00:00:00")
    git("checkout", "-q", "-b", "pr2")
    add(root, "late-entry", smoke_circuit)
    git("add", "-A")
    git("commit", "-q", "-m", "backdated", date="2026-01-02T00:00:00")  # a date the contributor chose
    git("checkout", "-q", "main")
    add(root, "first-entry", smoke_circuit)
    git("add", "-A")
    git("commit", "-q", "-m", "first", date="2026-02-01T00:00:00")
    git("merge", "-q", "--no-ff", "pr2", "-m", "merge pr2", date="2026-03-01T00:00:00")
    board = site_data.load_board(root)
    assert board["merged_order"] == ["first-entry", "late-entry"]


def test_a_malformed_but_accepted_envelope_does_not_break_the_build(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    add(root, "odd-tags", smoke_circuit)
    p = root / "submissions" / "odd-tags" / "submission.json"
    env = json.loads(p.read_text()); env["method"] = {"name": "m", "tags": 5}
    p.write_text(json.dumps(env) + "\n")
    (root / "submissions" / "deep").mkdir()
    (root / "submissions" / "deep" / "submission.json").write_text("[" * 100000 + "]" * 100000)
    (root / "submissions" / "deep" / "circuit.txt").write_text("x\n")
    board = build.build(tmp_path / "site", root=root)
    assert board["entries"]["odd-tags"]["level"] == "invalid"  # the verifier refuses non-list tags
    assert board["entries"]["deep"]["level"] == "invalid"


def test_rules_show_the_bar_as_a_percentage(built):
    out, board = built
    rules = (out / "rules.html").read_text()
    assert "at least 5%" in rules and "at least 0.05" not in rules
    assert "<h2 id=counting-t-depth>T-depth</h2>" in rules and "submitted gate order" in rules
    assert "<h3 id=scheduling>Scheduling is part of the challenge</h3>" in rules
    assert "<h2>Verified badges</h2>" in rules and "error-headroom" in rules and "verified-current" not in rules
    assert "<p>.</p>" not in rules and ".." not in rules.split("Evolution times")[-1][:400]


def test_missing_values_render_as_a_dash():
    import site_pages
    assert site_pages.num(None) == "-" and site_pages.num(1234) == "1,234"
    assert site_pages.percent("0.05") == "5%" and site_pages.percent("0.125") == "12.5%"


def test_submit_template_is_canonical_json():
    import json
    import pathlib
    import re
    text = (pathlib.Path(__file__).resolve().parent.parent / "SUBMIT.md").read_text()
    block = re.search(r"```json\n(.*?)\n```", text, re.S).group(1)
    assert block == json.dumps(json.loads(block), indent=1, ensure_ascii=False)


def test_verified_badges_awarded_and_withheld():
    base_receipt = {
        "passed": True,
        "error": {"epsilon_target": 1e-3, "achieved_error": 5e-4, "numerical_upper_bound": 5.1e-4,
                  "ancilla_leakage": 0.0},
        "resources": {"ancillas": 0},
    }
    assert site_data.compute_badges(base_receipt) == ["error-headroom", "zero-ancilla"]
    # Passing re-verification is what `passed` says; there is no badge for it.
    assert "verified-current" not in site_data.BADGE_INFO
    # Invalid receipt earns zero badges.
    assert site_data.compute_badges({**base_receipt, "passed": False}) == []
    # error-headroom reads the bound pass/fail uses (error plus margin), not the bare error:
    # an achieved error under 0.98 eps whose bound is over it earns nothing.
    tight = {**base_receipt, "error": {"epsilon_target": 1e-3, "achieved_error": 0.97e-3,
                                       "numerical_upper_bound": 0.99e-3, "ancilla_leakage": 0.0}}
    assert "error-headroom" not in site_data.compute_badges(tight)
    edge = {**base_receipt, "error": {"epsilon_target": 1e-3, "achieved_error": 0.9e-3,
                                      "numerical_upper_bound": 0.98e-3, "ancilla_leakage": 0.0}}
    assert "error-headroom" in site_data.compute_badges(edge)
    no_bound = {**base_receipt, "error": {"epsilon_target": 1e-3, "achieved_error": 1e-4}}
    assert "error-headroom" not in site_data.compute_badges(no_bound)
    # Positive ancillas earn clean-ancilla only when leakage <= 1e-12.
    clean = {**base_receipt, "resources": {"ancillas": 2},
             "error": {**base_receipt["error"], "ancilla_leakage": 1e-13}}
    assert "clean-ancilla" in site_data.compute_badges(clean)
    assert "zero-ancilla" not in site_data.compute_badges(clean)
    leaky = {**clean, "error": {**base_receipt["error"], "ancilla_leakage": 1e-8}}
    assert "clean-ancilla" not in site_data.compute_badges(leaky)


def test_a_family_entry_earns_a_badge_only_when_every_member_does():
    def member(ancillas=0, upper=5e-4, leakage=0.0, scored=True):
        return {"scored": scored, "resources": {"ancillas": ancillas},
                "error": {"epsilon_target": 1e-3, "numerical_upper_bound": upper, "ancilla_leakage": leakage}}

    def badges(*members, passed=True):
        # Like a real family receipt: no figures at the top level.
        return site_data.compute_badges({"passed": passed, "resources": None, "error": None, "sizes": [],
                                         "members": {str(i): m for i, m in enumerate(members)}})

    assert badges(member(), member()) == ["error-headroom", "zero-ancilla"]
    assert badges(member(), member(), passed=False) == []
    assert badges(member(), member(upper=0.99e-3)) == ["zero-ancilla"]
    assert badges(member(), member(upper=0.99e-3, scored=False)) == ["zero-ancilla"]
    # One member with ancillas ends zero-ancilla, and clean-ancilla then asks only about members that use some.
    assert badges(member(), member(ancillas=2, leakage=1e-13)) == ["error-headroom", "clean-ancilla"]
    assert badges(member(ancillas=1), member(ancillas=2)) == ["error-headroom", "clean-ancilla"]
    assert badges(member(ancillas=1), member(ancillas=2, leakage=1e-8)) == ["error-headroom"]
    assert badges(member(ancillas=1, leakage=None), member()) == ["error-headroom"]
    # A member without figures proves nothing.
    assert badges(member(), {"resources": None, "error": None}) == []
    assert badges() == []


def test_badges_from_a_real_receipt_use_its_upper_bound(smoke_circuit):
    text = verify.dumps_circuit(smoke_circuit["task_id"], smoke_circuit["n_qubits"], smoke_circuit["gates"])
    r = verify.verify_circuit_bytes(text.encode(), submission_id="x")
    assert r["passed"]
    err = r["error"]
    assert ("error-headroom" in site_data.compute_badges(r)) == (
        err["numerical_upper_bound"] <= site_data.HEADROOM_RATIO * err["epsilon_target"])


def test_tag_filter_badges_regime_notes_and_fieldnotes(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    add(root, "alpha-entry", smoke_circuit)
    # Declare training_regime on alpha-entry
    p = root / "submissions" / "alpha-entry" / "submission.json"
    env = json.loads(p.read_text())
    env["training_regime"] = "general"
    p.write_text(json.dumps(env, indent=1) + "\n")
    # Entry write-up with hostile HTML + orphan note for missing submission
    (root / "notes").mkdir()
    (root / "notes" / "alpha-entry.md").write_text("# Method\n\nUsed **Trotter** <script>alert(2)</script>\n")
    (root / "notes" / "ghost-entry.md").write_text("Orphan note for missing entry.\n")
    # Fieldnote with frontmatter + hostile HTML
    (root / "fieldnotes").mkdir()
    (root / "fieldnotes" / "2026-04-01-qdrift.md").write_text(
        "---\n"
        'title: "qDRIFT attempt <img src=x onerror=alert(3)>"\n'
        'date: "2026-04-01"\n'
        'author: "@alice"\n'
        f'task: "{SMOKE}"\n'
        "---\n\n"
        "Abandoned due to **high T-count** <script>alert(4)</script>.\n"
    )
    out = tmp_path / "site"
    build.build(out, root=root)

    # Task page: tag filter bar, data-tags, badge chips, untouched frontier
    task_html = (out / "tasks" / f"{SMOKE}.html").read_text()
    assert "class=tagfilter" in task_html and "data-tag='trotter-product'" in task_html
    assert "data-tags='trotter-product'" in task_html
    assert "class='badge'" in task_html

    assert "data-attr='data-regime'" in task_html and "data-tag='general'" in task_html
    assert "data-regime='general'" in task_html and "data-tag='instance_specific'" not in task_html

    # Entry page: badges, self-reported training_regime, escaped write-up
    entry_html = (out / "entries" / "alpha-entry.html").read_text()
    assert "<h2>Verified badges</h2>" in entry_html
    assert "general (self-reported)" in entry_html
    assert "<h2 id=write-up>Write-up</h2>" in entry_html and "<b>Trotter</b>" in entry_html
    assert "<script>alert(2)</script>" not in entry_html

    # Fieldnotes: the index names the note, its own page renders it, both escaped; an orphan note makes no page
    fn_html = (out / "fieldnotes.html").read_text()
    note_html = (out / "fieldnotes" / "2026-04-01-qdrift.html").read_text()
    assert "qDRIFT attempt" in fn_html and "href='fieldnotes/2026-04-01-qdrift.html'" in fn_html
    assert "qDRIFT attempt" in note_html and "<b>high T-count</b>" in note_html
    for page in (fn_html, note_html):
        assert "<img src=x" not in page and "<script>alert(4)</script>" not in page
    assert "fieldnotes/2026-04-01-qdrift.html" in (out / "sitemap.xml").read_text()
    assert not (out / "entries" / "ghost-entry.html").exists()

    # leaderboard.json exports badges, method_tags, and training_regime
    lb = json.loads((out / "leaderboard.json").read_text())
    row = next(r for r in lb["entries"] if r["submission_id"] == "alpha-entry")
    assert "verified-current" not in row["badges"] and "zero-ancilla" in row["badges"]
    assert row["method_tags"] == ["trotter-product"]
    assert row["training_regime"] == "general"
    res = verify.verify_submission_dir(root / "submissions" / "alpha-entry")["resources"]
    csv_row = next(csv.DictReader(io.StringIO((out / "leaderboard.csv").read_text())))
    for k in ("two_qubit_count", "two_qubit_depth", "pauli_layers"):
        assert row[k] == res[k] > 0 and csv_row[k] == str(res[k])


def test_receipt_figures_are_labelled_and_keep_their_digits():
    assert site_pages.sci(0.0009729354565338019) == (
        "<span title='0.0009729354565338019'>9.7294 &times; 10<sup>&minus;4</sup></span>")
    assert site_pages.sci(1e-3) == "<span title='0.001'>10<sup>&minus;3</sup></span>" and site_pages.sci(0.0) == "0"
    assert site_pages.num(2860.0) == "2,860" and site_pages.num(286.25) == "286.25" and site_pages.num(1144) == "1,144"
    page = site_pages.field_list({"t_count": 1144, "new_field<": 2}, lambda k, v: site_pages.num(v))
    assert "<dt>T-count</dt><dd>1,144</dd>" in page and "<dt>new_field&lt;</dt><dd>2</dd>" in page
    assert site_pages.error_figure("certified", True) == "yes"


def test_an_entry_checked_by_a_bound_does_not_show_its_rotations_as_total_gates(built):
    _, board = built
    e = board["entries"]["alpha-entry"]
    assert "<dt>Total gates</dt>" in site_pages.entry_page(board, "alpha-entry")
    res = {**e["receipt"]["resources"], "rotations": 7, "total_gates": 7}
    entries = {**board["entries"], "alpha-entry": {**e, "receipt": {**e["receipt"], "resources": res}}}
    page = site_pages.entry_page({**board, "entries": entries}, "alpha-entry")
    assert "<dt>Rotations</dt><dd>7</dd>" in page and "Total gates" not in page


def test_every_receipt_field_has_a_label(smoke_circuit):  # noqa: F811
    receipt = verify.verify_circuit(smoke_circuit)
    assert receipt["passed"] and set(receipt["resources"]) | set(receipt["error"]) <= set(site_pages.FIELD)


def test_every_style_names_a_class_the_site_can_emit():
    css = re.sub(r"/\*.*?\*/|url\([^)]*\)", "", site_assets.CSS + site_assets.SYNTH_CSS, flags=re.S)
    selectors = " ".join(re.findall(r"[^{}]+(?=\{)", css))
    source = "".join(p.read_text() for p in (ROOT / "site").glob("*.py") if p.name != "site_assets.py")
    source += site_assets.HERO_FLOW + site_assets.UF_LOGO
    assert set(re.findall(r"\.([A-Za-z_][\w-]*)", selectors)) - set(re.findall(r"[A-Za-z_][\w-]*", source)) == set()


def test_navigation_is_grouped_and_reaches_every_page_in_one_click():
    hero = site_render.page_hero("Title", "Lead")
    assert [n for n, _ in site_render.NAV_GROUPS] == [None, "Learn", "Results"]
    assert hero.count("class=navname") == 2 and len(site_render.NAV) == 9
    plain = re.sub(r"<span><span class=navlong>([^<]*)</span>([^<]*)</span>|<span class=navlong>([^<]*)</span>", r"\1\2\3", hero)
    plain = re.sub(r" aria-label='[^']*'", "", plain)
    for path, label in site_render.NAV:
        assert f'<a href="{path}">{label}</a>' in plain
    assert "aria-label='Significant records'><span><span class=navlong>Significant </span>records</span></a>" in hero


def test_navigation_marks_the_current_page():
    for path, _ in site_render.NAV:
        hero = site_render.page_hero("Title", "Lead", path=path)
        assert hero.count("aria-current=page") == 1 and f'href="{path}" aria-current=page' in hero
    assert "aria-current" not in site_render.page_hero("Title", "Lead", "../", path="tasks/x.html")
    assert "aria-current" not in site_render.page_hero("Title", "Lead")


def test_phones_get_the_hooks_their_shorter_layout_needs(built):
    # Issue #569: on a phone the board hides each card's shared facts, lays entry rows out side by side and caps tables
    # at ten rows. The hooks must stay in the markup, and the rules that use them only under the phone breakpoint.
    out, _ = built
    home = (out / "index.html").read_text()
    assert "class=cardlead" in home and "class=minor" in home and "class='board stands'" in home
    assert "class='board entries'" in home and "matches?10:20" in home
    css = (out / "style.css").read_text()
    phone = css[css.index("/* Phones (issue #569)"):]
    phone = phone[phone.index("@media(max-width:560px){"):]
    assert ".taskcard dl.facts .minor" in phone and "table.entries tr" in phone
    assert ".taskcard dl.facts .minor" not in css[:css.index("/* Phones (issue #569)")]
    hero = site_render.page_hero("Title", "Lead")
    assert "aria-label=GitHub" in hero and "<span class=navlong>GitHub</span>" in hero


def test_ancilla_budgets_show_only_the_frontiers_that_differ():
    def entry(sid, t, a):
        return {"id": sid, "baseline": True, "level": "record", "envelope": {},
                "receipt": {"resources": {"t_count": t, "t_depth": 1, "ancillas": a}}}

    ents = {e["id"]: e for e in (entry("none", 9, 0), entry("two", 5, 2))}

    def show(cells):
        tb = {"cells": cells, "frontier": cells[max(cells)]}
        return site_pages.ancilla_budgets(tb, ents, site_pages.frontier.OBJECTIVES)

    assert show({0: ["none"]}) == ""
    same = show({0: ["none"], 1: ["none"]})
    assert "from no ancillas to 1, has the frontier above" in same and "<table" not in same
    html = show({0: ["none"], 1: ["none"], 2: ["none", "two"], 3: ["none", "two"]})
    assert html.count("<table") == 1 and "<h3>At most 1 ancilla</h3>" in html and "two.html" not in html
    assert "With 2 or more allowed, it is the task's full <a href='#frontier'>" in html
    assert "<h3>No ancillas</h3>" in show({0: ["none"], 1: ["none", "two"]})


def test_the_fieldnotes_page_is_an_index_and_each_note_has_its_own_page():
    notes = [{"slug": "2026-01-02-b", "meta": {"title": "B <i>", "date": "2026-01-02", "task": SMOKE, "author": "@alice"},
              "body": "Text **b**.", "path": "fieldnotes/2026-01-02-b.md"},
             {"slug": "2026-01-01-a", "meta": {}, "body": "Text."},
             {"slug": "bad/../slug", "meta": {"title": "Odd"}, "body": "Text."}]
    task = verify.load_task(SMOKE)[0]
    board = {"suite": {"status": "frozen"}, "fieldnotes": notes, "tasks": {SMOKE: {"task": task}}}
    page = site_pages.fieldnotes_page(board)
    assert "3 notes" in page and "<details" not in page and "Text" not in page.split("</main>", 1)[0]  # titles only: the bodies are elsewhere
    # An old fieldnotes.html#<slug> link still lands on the note's item, which links to its page; the script follows it.
    item = page.split("<li id='2026-01-02-b'>")[1].split("</li>")[0]
    assert "<a data-note href='fieldnotes/2026-01-02-b.html'>B &lt;i&gt;</a>" in item
    assert "2026-01-02" in item and site_pages.esc(site_pages.task_title(task)) in item and "@alice" in item
    assert site_pages.OPEN_NOTE_SCRIPT in page and "a[data-note]" in site_pages.OPEN_NOTE_SCRIPT
    # A slug that is not safe as a file name gets no page and no link, only its title.
    assert [fn["slug"] for fn in site_pages.fieldnote_pages(board)] == ["2026-01-02-b", "2026-01-01-a"]
    assert "<span>Odd</span>" in page and "bad/../slug.html" not in page
    note = site_pages.fieldnote_page(board, notes[0])
    assert "<b>b</b>" in note and "href='../fieldnotes.html'" in note and "href='../tasks/" in note
    assert f"{site_pages.REPO}/fieldnotes/2026-01-02-b.md" in note
    assert '<link rel=canonical href="https://unitaryfoundation.github.io/synthesis-challenge/fieldnotes/2026-01-02-b.html">' in note
    assert '<meta name=description content="Fieldnote of 2026-01-02: B &lt;i&gt;">' in note


def test_t_depth_example_follows_the_verifier():
    gates = [(name, qubits) for name, qubits, _ in site_pages.T_DEPTH_EXAMPLE]
    for k, counters in enumerate(site_pages.t_depth_trace(site_pages.T_DEPTH_EXAMPLE, 3), start=1):
        assert max(counters) == verify.count_resources(3, 0, gates[:k])["t_depth"]
    res = verify.count_resources(3, 0, gates)
    assert f"T-depth is {res['t_depth']}. The T-count is {res['t_count']}." in site_pages.t_depth_example()


def test_every_link_into_the_rules_page_has_a_target(built):
    out, _ = built
    ids = re.findall(r"\bid=([\w-]+)", (out / "rules.html").read_text())
    assert len(ids) == len(set(ids)) and set(site_pages.GLOSSARY) <= set(ids)
    linked = set()
    for page in out.rglob("*.html"):
        text = page.read_text()
        linked |= set(re.findall(r"rules\.html#([\w-]+)", text))
        if page.name == "rules.html":
            linked |= set(re.findall(r"href='#([\w-]+)'", text))
    assert {"glossary", "t-count", "level", "counting-t-depth"} <= linked <= set(ids)


def test_entry_row_shows_two_qubit_cost_and_the_right_regime():
    def row(baseline=False, **env):
        res = {"t_count": 11, "t_depth": 12, "ancillas": 13, "cnot_count": 14, "two_qubit_count": 15, "two_qubit_depth": 16}
        return site_pages.entry_row({"id": "x", "baseline": baseline, "level": "valid", "envelope": env,
                                     "receipt": {"passed": True, "resources": res}}, show_tags=True)
    cells = re.findall(r"<td class=num [^>]*>([^<]*)", row())
    assert cells[:5] == ["11", "12", "13", "15", "16"]
    for regime in ("general", "instance_specific"):
        assert f"data-regime='{regime}'" in row(training_regime=regime)
    assert "data-regime=''" in row() and "data-regime=''" in row(training_regime="other")
    assert "data-regime=''" in row(training_regime="baseline")  # only the suite makes a baseline
    assert "data-regime='baseline'" in row(baseline=True)


def test_hostile_tags_are_escaped_in_the_filter_and_pills(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    add(root, "alpha-entry", smoke_circuit)
    add(root, "hostile-tags", smoke_circuit)
    hostile = ["x' onmouseover='alert(1)", '"><script>alert(5)</script>', "a>b<c", "q\"uote"]
    p = root / "submissions" / "hostile-tags" / "submission.json"
    env = json.loads(p.read_text())
    env["method"]["tags"] = ["trotter-product", *hostile]
    p.write_text(json.dumps(env, indent=1) + "\n")
    out = tmp_path / "site"
    board = build.build(out, root=root)
    assert board["entries"]["hostile-tags"]["level"] == "invalid"  # not in the vocabulary
    html_text = (out / "tasks" / f"{SMOKE}.html").read_text()
    row = next(r for r in html_text.split("<tr") if "hostile-tags.html" in r)
    # The data-tags attribute stays one single-quoted attribute: every quote is an entity.
    attr = row.split("data-tags='", 1)[1].split("'", 1)[0]
    assert attr == ("trotter-product x&#x27; onmouseover=&#x27;alert(1) &quot;&gt;&lt;script&gt;alert(5)&lt;/script&gt; "
                    "a&gt;b&lt;c q&quot;uote")
    assert "onmouseover='" not in html_text and "<script>alert(5)" not in html_text and "a>b<c" not in html_text
    # Each pill holds its tag as text.
    assert "<span class=tagpill>&quot;&gt;&lt;script&gt;alert(5)&lt;/script&gt;</span>" in row
    assert "<span class=tagpill>x&#x27; onmouseover=&#x27;alert(1)</span>" in row
    # Only vocabulary tags become filter buttons.
    bar = html_text.split("class=tagfilter", 1)[1].split("</div>", 1)[0]
    assert "data-tag='trotter-product'" in bar and "onmouseover" not in bar and "script" not in bar


def test_fieldnote_with_repeated_or_case_variant_keys_is_not_rendered(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    add(root, "alpha-entry", smoke_circuit)
    fdir = root / "fieldnotes"
    fdir.mkdir()
    (fdir / "2026-04-01-spoof.md").write_text('---\ntitle: "Spoofed"\nauthor: "@attacker"\nAuthor: "@victim"\n---\n\nx\n')
    (fdir / "2026-04-02-dup.md").write_text('---\ntitle: "Doubled"\nauthor: "@a"\nauthor: "@victim"\n---\n\nx\n')
    (fdir / "2026-04-03-case.md").write_text('---\ntitle: "Cased"\nAuthor: "@victim"\n---\n\nx\n')
    (fdir / "2026-04-04-ok.md").write_text('---\ntitle: "Fine"\nauthor: "Alice"\n---\n\nok\n')
    board = site_data.load_board(root)
    assert [fn["slug"] for fn in board["fieldnotes"]] == ["2026-04-04-ok"]
    assert board["fieldnotes"][0]["meta"]["author"] == "@alice"
    out = tmp_path / "site"
    build.build(out, root=root)
    fn_html = (out / "fieldnotes.html").read_text()
    assert "victim" not in fn_html and "Spoofed" not in fn_html and "Fine" in fn_html
    assert sorted(p.name for p in (out / "fieldnotes").iterdir()) == ["2026-04-04-ok.html"]


@pytest.mark.parametrize("md, html_out", [
    ("[**](https://e.com/a**)", '<p><a href="https://e.com/a**" rel="nofollow ugc">**</a></p>'),
    ("**a `b** c`", "<p>**a <code>b** c</code></p>"),
    ("**x** `**y**` [**z**](https://e.com/?a=1&b=2)",
     '<p><b>x</b> <code>**y**</code> <a href="https://e.com/?a=1&amp;b=2" rel="nofollow ugc"><b>z</b></a></p>'),
    ('[t](https://e.com/"onmouseover=x)', '<p><a href="https://e.com/&quot;onmouseover=x" rel="nofollow ugc">t</a></p>'),
    ("[t](javascript:alert(1))", "<p>[t](javascript:alert(1))</p>"),
])
def test_inline_markdown_is_well_nested(md, html_out):
    import re
    import site_render
    got = site_render.md_to_html(md)
    assert got == html_out
    stack = []
    for close, tag in re.findall(r"<(/?)([a-z]+)[^>]*>", got):
        if close:
            assert stack and stack.pop() == tag, got
        else:
            stack.append(tag)
    assert not stack


TABLE_OPEN = ("<div class=mdtable tabindex=0 role=region aria-label='Table, scrolls sideways on a narrow screen'>"
              "<table>")


def test_pipe_table_renders_with_escaped_cells():
    md = ("Figures by size:\n"
          "| | <b>8q</b> | 10q & up |\n"
          "|:--|--:|:-:|\n"
          "| **T-count** | `a\\|b<i>` | [x](https://e.com/?a=1&b=2) |\n"
          "| short |\n"
          "| a | b | c | dropped |\n"
          "\n"
          "after")
    assert site_render.md_to_html(md) == "\n".join([
        "<p>Figures by size:</p>",
        TABLE_OPEN,
        "<thead><tr><th></th><th class=r>&lt;b&gt;8q&lt;/b&gt;</th><th class=c>10q &amp; up</th></tr></thead>",
        "<tbody><tr><td><b>T-count</b></td><td class=r><code>a|b&lt;i&gt;</code></td>"
        '<td class=c><a href="https://e.com/?a=1&amp;b=2" rel="nofollow ugc">x</a></td></tr>'
        "<tr><td>short</td><td class=r></td><td class=c></td></tr>"
        "<tr><td>a</td><td class=r>b</td><td class=c>c</td></tr></tbody>",
        "</table></div>",
        "<p>after</p>",
    ])
    # Without leading and trailing pipes, as GitHub allows; a header with no body rows has no tbody.
    assert site_render.md_to_html("a | b\n--- | ---") == "\n".join([
        TABLE_OPEN, "<thead><tr><th>a</th><th>b</th></tr></thead>", "</table></div>"])


@pytest.mark.parametrize("md", [
    "| a | b |\n| c | d |",                    # no delimiter row
    "| a | b |\n|---|\n| c | d |",             # the delimiter row has fewer cells than the header
    "| a | b |\n|---|---|---|",                # or more
    "| a | b |\n| -- | x- |",                  # a delimiter cell that is not dashes
    "| a | b |\n| : | --- |",                  # or has no dash at all
    "a\n---",                                  # no pipe: never a table
    "| a | b |\n\n|---|---|",                  # the delimiter row must follow the header
    "# a | b\n|---|---|",                      # a heading stays a heading
    "```\n| a | b |\n|---|---|\n```",          # inside fenced code
    "| <script> | b |\n|---|-x-|",             # malformed, and still escaped
])
def test_malformed_pipe_table_stays_literal(md):
    got = site_render.md_to_html(md)
    assert "<table>" not in got and "<script>" not in got
    assert all(t in ("p", "pre", "h3", "b") for t in re.findall(r"</?([a-z0-9]+)", got)), got


def test_pipe_table_is_well_nested_and_escaped():
    md = "| **a | b** | `c |\n|---|---|---|\n| [**](https://e.com/a**) | d` | <img src=x onerror=1> |"
    got = site_render.md_to_html(md)
    assert "<img" not in got and "&lt;img src=x onerror=1&gt;" in got
    stack = []
    for close, tag in re.findall(r"<(/?)([a-z]+)[^>]*>", got):
        if close:
            assert stack and stack.pop() == tag, got
        else:
            stack.append(tag)
    assert not stack


def test_board_receipt_cache_reuses_and_invalidates(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    cache = tmp_path / "memo"
    add(root, "alpha-entry", smoke_circuit)
    calls = []
    real_verify = verify.verify_submission_dir
    monkeypatch.setattr(verify, "verify_submission_dir", lambda d: calls.append(d.name) or real_verify(d))

    b1 = site_data.load_board(root, cache_dir=cache, jobs=1)
    assert calls == ["alpha-entry"] and b1["entries"]["alpha-entry"]["receipt"]["passed"]

    calls.clear()
    b2 = site_data.load_board(root, cache_dir=cache, jobs=1)
    assert calls == [] and b2["entries"]["alpha-entry"]["receipt"]["passed"]
    # A hit is the fresh receipt, key order included (the pages render in that order).
    fresh, hit = b1["entries"]["alpha-entry"]["receipt"], b2["entries"]["alpha-entry"]["receipt"]
    assert hit == fresh and list(hit) == list(fresh)
    assert list(hit["resources"]) == list(fresh["resources"])

    # A different numpy, scipy or Python invalidates the memo.
    real_env = board_memo.environment
    monkeypatch.setattr(board_memo, "environment", lambda r, p: {**real_env(r, p), "numpy": "0.0.0"})
    site_data.load_board(root, cache_dir=cache, jobs=1)
    assert calls == ["alpha-entry"]
    monkeypatch.setattr(board_memo, "environment", real_env)

    # A memo file whose receipt does not match the current inputs is never served.
    calls.clear()
    for f in cache.glob("*.json"):
        data = json.loads(f.read_text())
        data["receipt"]["evaluator_sha256"] = {"verify/verify.py": "0" * 64}
        f.write_text(json.dumps(data))
    site_data.load_board(root, cache_dir=cache, jobs=1)
    assert calls == ["alpha-entry"]
    calls.clear()

    # Changing verifier hashes invalidates the cache.
    orig_hashes = verify.verifier_hashes()
    monkeypatch.setattr(verify, "verifier_hashes", lambda: {**orig_hashes, "verify/verify.py": "0" * 64})
    b3 = site_data.load_board(root, cache_dir=cache, jobs=1)
    assert calls == ["alpha-entry"] and b3["entries"]["alpha-entry"]["receipt"]["passed"]


@pytest.mark.parametrize("cut", [KeyboardInterrupt, TypeError, OSError])
def test_a_memo_write_cut_off_midway_leaves_only_whole_receipts(tmp_path, cut, monkeypatch):
    """The board job saves its memo after a failed or timed-out build too: a write that stops partway
    leaves the previous receipt intact, or no file, and never a truncated one or a temporary file."""
    cache = tmp_path / "memo"
    path = cache / ("0" * 64 + ".json")
    board_memo.write(path, {}, {"passed": True, "n": 1})
    before = path.read_bytes()

    class Stop:  # serialized after part of the receipt is already written out
        pass

    real_default = json.JSONEncoder.default

    def default(self, o):
        if isinstance(o, Stop):
            raise cut("cut off")
        return real_default(self, o)

    monkeypatch.setattr(json.JSONEncoder, "default", default)
    receipt = {"passed": True, "notes": "x" * 100_000, "stop": Stop()}
    if cut is OSError:  # an I/O error only leaves the receipt unmemoized
        board_memo.write(path, {}, receipt)
    else:
        with pytest.raises(cut):
            board_memo.write(path, {}, receipt)
    assert path.read_bytes() == before
    assert sorted(p.name for p in cache.iterdir()) == [path.name]
    # The same with no earlier receipt: nothing at all is left.
    fresh = cache / ("1" * 64 + ".json")
    if cut is OSError:
        board_memo.write(fresh, {}, receipt)
    else:
        with pytest.raises(cut):
            board_memo.write(fresh, {}, receipt)
    assert sorted(p.name for p in cache.iterdir()) == [path.name]


def _site_build_steps():
    """The build job of site.yml: its timeout and its steps, each as its text."""
    text = (ROOT / ".github" / "workflows" / "site.yml").read_text()
    job = text.split("\n  build:\n", 1)[1].split("\n  deploy:\n", 1)[0]
    timeout = int(re.search(r"^    timeout-minutes: (\d+)$", job, re.M).group(1))
    steps = re.split(r"\n      - ", job.split("\n    steps:\n", 1)[1].removeprefix("      - "))
    return timeout, steps


def test_the_board_job_saves_its_memo_even_when_the_build_fails_or_times_out():
    """The combined cache action saves only after a successful job; one timed-out cold build would
    then leave every later build cold, and timing out the same way."""
    timeout, steps = _site_build_steps()
    assert not any(re.search(r"uses: actions/cache@", s) for s in steps)
    [restore] = [i for i, s in enumerate(steps) if "uses: actions/cache/restore@" in s and "board-memo" in s]
    [build_step] = [i for i, s in enumerate(steps) if "--cache-dir build/board-memo" in s]
    [save] = [i for i, s in enumerate(steps) if "uses: actions/cache/save@" in s and "board-memo" in s]
    # The pinned blobs (verify/blobs.py) are restored before the build and saved after it, failed or not.
    [blobs_restore] = [i for i, s in enumerate(steps) if "uses: actions/cache/restore@" in s and "blobs" in s]
    [blobs_save] = [i for i, s in enumerate(steps) if "uses: actions/cache/save@" in s and "blobs" in s]
    assert blobs_restore < build_step < blobs_save and "if: always()" in steps[blobs_save]
    assert restore < build_step < save
    assert "if: always() && github.ref == 'refs/heads/main'" in steps[save]
    assert "if: github.ref == 'refs/heads/main'" in steps[restore]

    def field(step, name):
        return re.search(rf"^\s*{name}: (.+)$", step, re.M).group(1)

    for name in ("path", "key"):
        assert field(steps[save], name) == field(steps[restore], name)
    # The build step's own limit stops it before the job's: the job then fails, its later steps
    # are evaluated as usual, and the save runs, whether or not GitHub would run it on a job timeout.
    assert int(field(steps[build_step], "timeout-minutes")) < timeout
    assert "continue-on-error" not in steps[build_step]


def test_target_unitary_is_cached_and_read_only():
    task, _ = verify.load_task(SMOKE)
    u1 = verify.target_unitary(task)
    u2 = verify.target_unitary(task)
    assert u1 is u2 and not u1.flags.writeable


def test_branch_commit_dates_never_reach_the_board(tmp_path, smoke_circuit, monkeypatch):
    """Only main's first-parent merge times are read; a PR branch's own (backdatable) dates are not."""
    import subprocess
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    root.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org", "HOME": str(tmp_path), "PATH": __import__("os").environ["PATH"]}

    def git(*a, date=None):
        e = dict(env, **({"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}))
        subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, env=e)

    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "start", date="2026-01-01T00:00:00Z")
    git("checkout", "-q", "-b", "pr-a")
    add(root, "pr-a", smoke_circuit)
    git("add", "-A")
    git("commit", "-q", "-m", "pr-a circuit", date="2026-01-02T09:00:00Z")
    git("checkout", "-q", "main")
    git("merge", "-q", "--no-ff", "pr-a", "-m", "merge a", date="2026-01-02T10:00:00Z")
    git("checkout", "-q", "-b", "pr-b")
    add(root, "pr-b", smoke_circuit)
    git("add", "-A")
    git("commit", "-q", "-m", "pr-b circuit, backdated", date="2026-01-01T12:00:00Z")
    git("checkout", "-q", "main")
    git("merge", "-q", "--no-ff", "pr-b", "-m", "merge b", date="2026-01-04T10:00:00Z")

    out = tmp_path / "site"
    board = build.build(out, root=root)
    assert board["merged_order"] == ["pr-a", "pr-b"]
    ea, eb = board["entries"]["pr-a"], board["entries"]["pr-b"]
    assert ea["merged_at"] == "2026-01-02T10:00:00Z" and eb["merged_at"] == "2026-01-04T10:00:00Z"
    assert "circuit_changed_at" not in ea and "circuit_changed_at" not in eb

    # Entry pages render Merged at alongside Merge order.
    page_a = (out / "entries" / "pr-a.html").read_text()
    page_b = (out / "entries" / "pr-b.html").read_text()
    assert "<dt>Merged at</dt><dd><time datetime='2026-01-02T10:00:00Z'>2026-01-02T10:00:00Z</time></dd>" in page_a
    assert "<dt>Merged at</dt><dd><time datetime='2026-01-04T10:00:00Z'>2026-01-04T10:00:00Z</time></dd>" in page_b

    # leaderboard.json and leaderboard.csv both export merged_at.
    lb = json.loads((out / "leaderboard.json").read_text())
    by_id = {r["submission_id"]: r for r in lb["entries"]}
    assert by_id["pr-a"]["merged_at"] == "2026-01-02T10:00:00Z"
    assert by_id["pr-b"]["merged_at"] == "2026-01-04T10:00:00Z"

    csv_rows = {r["submission_id"]: r for r in csv.DictReader(io.StringIO((out / "leaderboard.csv").read_text()))}
    assert csv_rows["pr-a"]["merged_at"] == "2026-01-02T10:00:00Z"
    assert csv_rows["pr-b"]["merged_at"] == "2026-01-04T10:00:00Z"

    # feed.xml emits valid RFC 2822 <pubDate> elements matching merged_at.
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    rss = ET.fromstring((out / "feed.xml").read_text())
    items = rss.findall("./channel/item")
    assert len(items) == 2
    pub_dates = [it.findtext("pubDate") for it in items]
    assert pub_dates == ["Sun, 04 Jan 2026 10:00:00 GMT", "Fri, 02 Jan 2026 10:00:00 GMT"]
    assert [parsedate_to_datetime(p).strftime("%Y-%m-%dT%H:%M:%SZ") for p in pub_dates] == [
        "2026-01-04T10:00:00Z", "2026-01-02T10:00:00Z",
    ]


def test_shallow_clone_leaves_merged_at_unset(tmp_path, smoke_circuit, monkeypatch):
    """A shallow clone would give every entry the boundary commit's time, so merged_at stays unset there."""
    import os
    import subprocess
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)
    root = tmp_path / "repo"
    root.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org", "HOME": str(tmp_path), "PATH": os.environ["PATH"]}

    def git(*a, date=None):
        e = dict(env, **({"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}))
        subprocess.run(["git", *a], check=True, capture_output=True, env=e)

    git("-C", str(root), "init", "-q", "-b", "main")
    git("-C", str(root), "commit", "-q", "--allow-empty", "-m", "start", date="2026-01-01T00:00:00Z")
    add(root, "pr-a", smoke_circuit)
    git("-C", str(root), "add", "-A")
    git("-C", str(root), "commit", "-q", "-m", "a", date="2026-01-02T10:00:00Z")
    git("-C", str(root), "commit", "-q", "--allow-empty", "-m", "later", date="2026-01-05T10:00:00Z")

    full = site_data.load_board(root)
    assert full["entries"]["pr-a"]["merged_at"] == "2026-01-02T10:00:00Z"

    clone = tmp_path / "shallow"
    git("clone", "-q", "--depth", "1", root.resolve().as_uri(), str(clone))
    assert site_data._git_is_shallow(clone)
    board = site_data.load_board(clone)
    assert board["merged_order"] == ["pr-a"]
    assert board["entries"]["pr-a"]["merge_index"] == 0
    assert "merged_at" not in board["entries"]["pr-a"]


@pytest.mark.parametrize("value, expected", [
    ("2026-01-02T10:00:00", "Fri, 02 Jan 2026 10:00:00 GMT"),  # naive: taken as UTC
    ("2026-01-02T12:00:00+02:00", "Fri, 02 Jan 2026 10:00:00 GMT"),  # offset: converted to UTC
    ("2026-01-02T10:00:00Z", "Fri, 02 Jan 2026 10:00:00 GMT"),
    ("2026-01-02", "Fri, 02 Jan 2026 00:00:00 GMT"),  # date only: midnight UTC
    (__import__("datetime").date(2026, 1, 2), None),  # not a string
    ("", None),
    ("   ", None),
    (None, None),
    ("not a date", None),
])
def test_rfc2822_pub_date(value, expected):
    assert site_exports._rfc2822_pub_date(value) == expected


def test_exports_omit_pubdate_and_merged_at_row_when_outside_git(built):
    out, _ = built
    entry_html = (out / "entries" / "alpha-entry.html").read_text()
    assert "<dt>Merged at</dt>" not in entry_html
    assert "<pubDate>" not in (out / "feed.xml").read_text()
    lb = json.loads((out / "leaderboard.json").read_text())
    assert all(r["merged_at"] is None for r in lb["entries"])
    csv_rows = list(csv.DictReader(io.StringIO((out / "leaderboard.csv").read_text())))
    assert all(r["merged_at"] == "" for r in csv_rows)


def _png_chunks(png):
    import struct
    import zlib

    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    chunks, pos = [], 8
    while pos < len(png):
        (n,) = struct.unpack(">I", png[pos:pos + 4])
        tag, data = png[pos + 4:pos + 8], png[pos + 8:pos + 8 + n]
        assert struct.unpack(">I", png[pos + 8 + n:pos + 12 + n])[0] == zlib.crc32(tag + data) & 0xFFFFFFFF, tag
        chunks.append((tag, data))
        pos += 12 + n
    return chunks


def test_social_share_card_and_analytics_disabled(built):
    import hashlib
    import struct
    import zlib

    import site_render

    out, board = built
    png = (out / "og-image.png").read_bytes()
    chunks = _png_chunks(png)
    assert [tag for tag, _ in chunks] == [b"IHDR", b"IDAT", b"IEND"]
    w, h, depth, colour = struct.unpack(">IIBB", chunks[0][1][:10])
    assert (w, h, depth, colour) == (1200, 630, 8, 2)
    raw = zlib.decompress(chunks[1][1])
    assert len(raw) == h * (1 + 3 * w)
    assert all(raw[r * (1 + 3 * w)] == 0 for r in range(h))  # filter byte "None" on every row

    img_url = f"{site_render.SITE_URL}/og-image.png?v={hashlib.sha256(png).hexdigest()[:12]}"
    entry = next(iter(board["entries"]))
    task = next(iter(board["tasks"]))
    for rel in ("index.html", f"tasks/{task}.html", f"entries/{entry}.html"):
        page = (out / rel).read_text()
        assert f'<meta property=og:image content="{img_url}">' in page, rel
        assert '<meta property=og:image:width content="1200">' in page, rel
        assert '<meta property=og:image:height content="630">' in page, rel
        assert "<meta property=og:image:alt content=" in page, rel
        assert "<meta name=twitter:card content=summary_large_image>" in page, rel
        assert f'<meta name=twitter:image content="{img_url}">' in page, rel
        assert "plausible" not in page.lower(), rel
    assert site_render.PLAUSIBLE_SCRIPT_SRC is None


def test_share_card_text_comes_from_the_suite_and_site_url():
    import numpy as np
    import site_og_image as og

    assert og.format_epsilon(0.001) == "1E-3"
    assert og.format_epsilon(1e-4) == "1E-4"
    assert og.format_epsilon(2.5e-4) == "2.5E-4"
    base = og.render_og_image_png(0.001, "https://example.org/board")
    assert og.render_og_image_png(0.001, "https://example.org/board") == base  # deterministic
    assert og.render_og_image_png(1e-4, "https://example.org/board") != base
    assert og.render_og_image_png(0.001, "https://example.org/other") != base
    # Every digit renders: a 4 to 9 changes the canvas, never silently drawing nothing.
    for d in "0123456789":
        canvas = np.zeros((40, 40, 3), dtype=np.float32)
        og._draw_text(canvas, d, 5, 5, 20.0, 28.0, 2.0, np.ones(3, dtype=np.float32) * 255)
        assert canvas.max() > 0, d


def test_share_card_uses_the_foundation_palette_and_wordmark():
    import struct
    import zlib

    import numpy as np
    import site_og_image as og

    png = og.render_og_image_png(0.001, "https://example.org/board")
    w, h = struct.unpack(">II", png[16:24])
    raw = np.frombuffer(zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]), dtype=np.uint8)
    rgb = raw.reshape(h, 1 + 3 * w)[:, 1:].reshape(h, w, 3).astype(int)
    assert (rgb[5, 5] == 255).all()  # white ground, as on unitary.foundation
    yellow = (rgb[..., 0] > 250) & (rgb[..., 1] > 250) & (rgb[..., 2] < 5)
    assert yellow.mean() > 0.05  # the brand yellow #FFFF00 carries the wordmark and the title
    # No colour outside white, black, greys and the yellow: no purple glow or green dot left over.
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    grey = (np.abs(r - g) < 8) & (np.abs(g - b) < 8)
    yellowish = (np.abs(r - g) < 8) & (b < r)
    assert (grey | yellowish).all()
    # The wordmark's path data parses into closed polygons inside its 295 x 69 box.
    for _, parts in og._UF_LOGO_PATHS:
        for poly in og._path_polygons("".join(parts)):
            assert len(poly) >= 3
            assert all(0 <= x <= 295 and 0 <= y <= 69 for x, y in poly)


def test_share_card_fails_on_a_character_with_no_glyph():
    import numpy as np
    import site_og_image as og

    canvas = np.zeros((40, 200, 3), dtype=np.float32)
    with pytest.raises(ValueError, match="'_'"):
        og._draw_text(canvas, "A_B", 0, 0, 10.0, 14.0, 1.0, np.zeros(3, dtype=np.float32))
    with pytest.raises(ValueError, match="no glyph"):
        og.render_og_image_png(0.001, "https://example.org/a_b")


MULTIWORD_BIB = """
@article{vandenberg2020circuit,
  author = {van den Berg, Ewout and Temme, Kristan},
  title = {Circuit optimization of Hamiltonian simulation by simultaneous diagonalization of Pauli clusters},
  eprint = {2003.13599},
}
@article{kissinger2020reducing,
  author = {Kissinger, Aleks and van de Wetering, John},
  title = {Reducing the number of non-Clifford gates in quantum circuits},
  eprint = {1903.10477},
}
@article{firstlast2000,
  author = {Ewout van den Berg and Jane Doe},
  title = {An entry in First von Last form},
}
@article{ross2016optimal,
  author = {Ross, Neil J. and Selinger, Peter},
  title = {Optimal ancilla-free Clifford+T approximation of z-rotations},
}
"""


def test_resolve_ref_matches_multiword_surnames():
    import site_refs

    refs = site_refs.parse_refs(MULTIWORD_BIB)
    assert site_refs._surnames(refs[0]["author"]) == ["van den berg", "temme"]
    assert site_refs._surnames(refs[2]["author"]) == ["van den berg", "doe"]
    assert site_refs.resolve_ref("van den Berg, Temme", refs) == "vandenberg2020circuit"
    assert site_refs.resolve_ref("Temme, van den Berg", refs) == "vandenberg2020circuit"
    assert site_refs.resolve_ref("Kissinger, van de Wetering", refs) == "kissinger2020reducing"
    assert site_refs.resolve_ref("van de Wetering", refs) == "kissinger2020reducing"
    assert site_refs.resolve_ref("van den Berg, Doe", refs) == "firstlast2000"
    # single-word surnames still resolve
    assert site_refs.resolve_ref("Ross, Selinger", refs) == "ross2016optimal"
    assert site_refs.resolve_ref("Selinger", refs) == "ross2016optimal"


@pytest.mark.parametrize("s", ["van", "de", "van de", "van den", "Berg", "Wetering", "van Temme",
                               "Kissinger, van den Wetering", "Ross, Selinger, Kissinger", ""])
def test_resolve_ref_refuses_particles_and_partial_names(s):
    import site_refs

    assert site_refs.resolve_ref(s, site_refs.parse_refs(MULTIWORD_BIB)) is None


def test_resolve_ref_on_the_repository_bib_still_resolves_by_surname():
    import site_refs

    assert site_refs.resolve_ref("Ross, Selinger") == "ross2016optimal"
    assert site_refs.resolve_ref("Amy, Maslov, Mosca") == "amy2014meet"
    assert site_refs.resolve_ref("Childs, Maslov, Nam, Ross, Su") == "childs2018toward"
    assert site_refs.resolve_ref("O'Malley, Babbush") == "omalley2016scalable"
    assert site_refs.resolve_ref("van") is None


def test_the_home_page_carries_dataset_markup_naming_real_exports(built):
    import re
    out, _ = built
    text = (out / "index.html").read_text()
    data = json.loads(re.search(r"<script type='application/ld\+json'>(.+?)</script>", text)[1])
    assert data["@type"] == "Dataset" and data["version"] == verify.load_suite()["version"]
    for d in data["distribution"]:
        assert (out / d["contentUrl"].rsplit("/", 1)[1]).is_file()


def test_a_fieldnote_links_each_of_its_tasks():
    import site_pages
    board = {"suite": {"status": "frozen"}, "tasks": {"t.one": {"task": {"id": "t.one"}}},
             "fieldnotes": [{"slug": "s", "meta": {"task": "t.one, <b>"}, "body": "x"}]}
    page = site_pages.fieldnote_page(board, board["fieldnotes"][0])
    assert "<a href='../tasks/t.one.html'><code>t.one</code></a>" in page
    assert "<code>&lt;b&gt;</code>" in page and "tasks/<b>" not in page


def test_the_regime_bar_needs_two_kinds_of_entry(built):
    _, board = built
    tb = board["tasks"][SMOKE]
    ours = [e for e in tb["submissions"] if e["receipt"]["passed"]][:1]
    base = [{**ours[0], "id": "baseline-x", "baseline": True}]
    entry = {**ours[0], "envelope": {**ours[0]["envelope"], "training_regime": "general"}}

    def page(baselines_, submissions):
        tasks = {**board["tasks"], SMOKE: {**tb, "baselines": baselines_, "submissions": submissions,
                                           "frontier": [], "cells": {}}}
        return site_pages.task_page({**board, "tasks": tasks}, SMOKE)
    assert "data-attr='data-regime'" not in page(base, [])
    bar = page(base, [entry]).split("data-attr='data-regime'", 1)[1].split("</div>", 1)[0]
    assert "data-tag='baseline'" in bar and "data-tag='general'" in bar


ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_every_page_starts_with_a_skip_link_and_ends_with_the_three_challenges(built):
    out, _ = built
    for path in out.rglob("*.html"):
        text = path.read_text()
        first = re.search(r"<a [^>]*>[^<]*", text[text.index("<body>"):]).group(0)
        assert first == '<a class=skip href="#main">Skip to content', path
        assert text.count("id=main") == 1 and "<main class=wrap id=main tabindex=-1>" in text, path
        block = text[text.index("<nav class=challenges"):].split("</nav>")[0]
        assert re.findall(r'href="([^"]+)"', block) == [
            "https://qecchallenge.com/", "https://unitaryfoundation.github.io/decoder-challenge/",
            "https://unitaryfoundation.github.io/synthesis-challenge/"], path


def test_no_page_asks_another_server_for_fonts_and_a_plain_build_needs_no_network(built):
    out, _ = built
    assert "@font-face" not in (out / "style.css").read_text() and not (out / "fonts").exists()
    for path in out.rglob("*.html"):
        text = path.read_text()
        assert "googleapis" not in text and "gstatic" not in text and "preconnect" not in text, path


def test_the_deploy_serves_the_pinned_fonts(tmp_path, monkeypatch):
    assert "--fonts" in (ROOT / ".github" / "workflows" / "site.yml").read_text()
    files = {path: f"font {name}".encode() for name, _, _, _, path, _ in site_fonts.FONTS}
    monkeypatch.setattr(site_fonts, "FONTS", tuple(
        (*f[:5], hashlib.sha256(files[f[4]]).hexdigest()) for f in site_fonts.FONTS))
    site_fonts.write_fonts(tmp_path, lambda url: files[url.removeprefix("https://fonts.gstatic.com/s/")])
    css = site_fonts.font_css()
    urls = re.findall(r"url\(([^)]+)\)", css)
    assert len(urls) == len(files) and all((tmp_path / u).is_file() for u in urls)
    licence = (tmp_path / "fonts" / "OFL.txt").read_text()
    assert "SIL OPEN FONT LICENSE Version 1.1" in licence
    for family in ("Manrope", "Space Grotesk", "Space Mono"):
        assert f"font-family:'{family}'" in css
        assert re.search(rf"^Copyright \d{{4}} The {family} Project Authors", licence, re.M), family
    with pytest.raises(SystemExit, match="does not match"):
        site_fonts.write_fonts(tmp_path, lambda url: b"something else")


@pytest.mark.parametrize("error", [OSError("reset"), http.client.IncompleteRead(b"half")])
def test_a_font_download_is_retried_when_it_fails_or_is_cut_short(monkeypatch, error):
    tries = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            tries.append(1)
            if len(tries) < 3:
                raise error
            return b"font"

    monkeypatch.setattr(site_fonts.urllib.request, "urlopen", lambda *a, **k: Response())
    monkeypatch.setattr(site_fonts.time, "sleep", lambda s: None)
    assert site_fonts._download("https://example.org/font") == b"font" and len(tries) == 3


def test_participate_and_faq_links_point_at_real_places(built):
    out, _ = built
    # GitHub's anchor: lower case, punctuation dropped, spaces to hyphens.
    anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")
               for h in re.findall(r"^#+ (.+)$", (ROOT / "SUBMIT.md").read_text(), re.M)}
    assert {a for _, _, a in site_pages.PARTICIPATE} <= anchors
    home = (out / "index.html").read_text()
    assert home.index("class=participate") < home.index("class=taskgrid") and "href='faq.html'" in home
    faq = (out / "faq.html").read_text()
    questions = re.findall(r"^\*\*(.+?)\*\*", (ROOT / "FAQ.md").read_text(), re.M)
    # Every question is a heading with an anchor of its own, and a link to it.
    ids = re.findall(r"<h3 id='([a-z0-9-]+)'>", faq)
    assert len(ids) == len(set(ids)) == len(questions) > 10 and "<p><b>" not in faq
    assert all(f"<a class=anchor href='#{i}'" in faq for i in ids) and "how-do-i-cite-a-result" in ids
    assert "`" not in faq and 'rel="nofollow ugc"' not in faq
    for path in re.findall(re.escape(site_pages.REPO) + r"/([^\"'#]+)", faq):
        assert (ROOT / path).exists(), path


def test_every_task_and_family_has_a_readable_name_and_no_raw_formula(built):
    out, board = built
    titles = [site_pages.task_title(tb["task"]) for tb in board["tasks"].values()]
    titles += [site_pages.family_title(fb["family"]) for fb in board["families"].values()]
    assert "LiH, 8 qubits, controlled" in titles and len(set(titles)) == len(titles)
    assert not any("eps1e-3" in t for t in titles)
    home = (out / "index.html").read_text()
    for tid in [*board["tasks"], *board["families"]]:
        assert f"<p class=taskid><code>{tid}</code></p>" in home
    # Tracks are headed by name, with their id below.
    for track in board["suite"]["tracks"]:
        assert f"<h2 id='track-{track}'>{site_pages.track_name(track)}</h2><p class=trackid><code>{track}</code>" in home
    assert site_pages.track_name("molecular-evolution") == "Molecules"
    assert site_pages.track_name("block-encoding") == "Block encoding"
    assert " 1 baselines" not in home
    for page in [*(out / "tasks").glob("*.html"), *(out / "families").glob("*.html")]:
        # A block-encoding task asks for no evolution: its page states the block it asks for instead.
        block = page.name.startswith("block-encoding.")
        arith = page.name.startswith("arithmetic.")
        assert ("e<sup>&minus;iHt</sup>" in page.read_text()) != (block or arith), page
        assert ("&#8214;&alpha; B &minus; A&#8214;" in page.read_text()) == block, page
    for path in out.rglob("*.html"):
        assert "e^{" not in path.read_text(), path


def test_an_unnamed_model_is_shown_by_its_id():
    task = {"id": "lattice-evolution.new-model-8q", "model": "new_model", "system_qubits": 8, "controlled": False}
    assert site_pages.task_title(task) == "new-model-8q"
    assert site_pages.count(1, "baseline", "baselines") == "1 baseline"


def test_every_table_cell_is_labelled_for_the_phone_layout(built):
    out, _ = built
    cells = [(path, td) for path in out.rglob("*.html") for td in re.findall(r"<td[^>]*>", path.read_text())]
    assert cells and not [c for c in cells if "data-label" not in c[1]]
    row = site_pages.entry_row({"id": "x", "baseline": False, "level": "valid",
                                "envelope": {"authors": ["@alice", "@bob"]},
                                "receipt": {"passed": True, "resources": {}}})
    assert "<td data-label=Authors><span><a href=\"https://github.com/alice\">@alice</a> and " in row


def _board_entry(sid, count, depth, *, baseline=False, regime=None, passed=True, **more):
    env = {"authors": ["@a"], **({"training_regime": regime} if regime else {})}
    return {"id": sid, "baseline": baseline, "level": "valid", "envelope": env, **more,
            "receipt": {"passed": passed, "resources": {"t_count": count, "t_depth": depth, "ancillas": 0}}}


def _task_page(built, baselines_, submissions, frontier_, role="scored"):
    _, board = built
    tb = board["tasks"][SMOKE]
    tb = {**tb, "task": {**tb["task"], "role": role}, "baselines": baselines_, "submissions": submissions,
          "frontier": frontier_, "general_frontier": [], "cells": {0: frontier_}}
    page = site_pages.task_page({**board, "tasks": {**board["tasks"], SMOKE: tb}}, SMOKE)
    found = re.findall(r"<p class=reference>.*?</p>", page)
    return page, (found[0] if found else "")


def test_the_reference_comparison_names_the_cheapest_baseline_or_general_entry(built):
    base = _board_entry("baseline-x", 1000, 900, baseline=True)
    general = _board_entry("compiler", 1200, 600, regime="general")
    tuned = _board_entry("tuned", 200, 100, regime="instance_specific")
    unknown = _board_entry("undeclared", 300, 200)
    failed = _board_entry("failed", 1, 1, regime="general", passed=False)
    _, text = _task_page(built, [base], [general, tuned, unknown, failed], ["tuned"])
    assert "lowest T-count is 1,000, 5.0 times the frontier's 200" in text
    assert "lowest T-depth is 600, 6.0 times the frontier's 100" in text
    assert "baseline-x</a>, a baseline)" in text and "compiler</a>, self-reported)" in text
    assert "not ranked" in text and "Nobody checks the declared regime" in text
    assert not any(s in text for s in ("tuned.html", "undeclared", "failed", "class='lvl"))
    # A general entry that holds one end of the frontier has no gap there.
    lead = _board_entry("lead", 150, 700, regime="general")
    assert "lowest T-count is 150, the frontier's lowest too" in _task_page(built, [base], [tuned, lead], ["lead", "tuned"])[1]


def test_the_reference_comparison_is_left_out_where_it_says_nothing(built):
    base = _board_entry("baseline-x", 1000, 900, baseline=True)
    general = _board_entry("compiler", 1200, 600, regime="general")
    tuned = _board_entry("tuned", 200, 100, regime="instance_specific")
    assert _task_page(built, [base], [general], ["baseline-x", "compiler"])[1] == ""  # the frontier is the comparison
    assert _task_page(built, [], [tuned], ["tuned"])[1] == ""  # nothing to compare with
    assert _task_page(built, [base], [tuned], ["tuned"], role="smoke")[1] == ""  # not ranked
    assert _task_page(built, [base], [tuned], ["tuned"])[1] != ""


def test_the_scatter_plots_every_valid_entry_and_names_the_frontier(built):
    base = _board_entry("baseline-x", 1000, 900, baseline=True)
    general = _board_entry("compiler", 1200, 600, regime="general")
    tuned = _board_entry("tuned", 200, 100, regime="instance_specific")
    failed = _board_entry("failed", 1, 1, regime="general", passed=False)
    page, _ = _task_page(built, [base], [general, tuned, failed], ["tuned"])
    chart = page.split("<h2>T-depth against T-count</h2>")[1].split("<h2")[0]
    assert set(re.findall(r'<a href="\.\./entries/([^"]+)\.html" aria-label', chart)) == {"baseline-x", "compiler", "tuned"}
    assert re.findall(r"<text class=name [^>]*>([^<]*)<", chart) == ["tuned"] and chart.count('class="mark front"') == 1
    assert "tuned: T-count 200, T-depth 100, 0 ancillas, on the Pareto frontier" in chart
    assert "fitted to this task" in chart and "no regime declared" not in chart
    assert "T-depth against T-count" not in _task_page(built, [base], [], ["baseline-x"])[0]  # nothing to compare
    undeclared = _task_page(built, [base], [_board_entry("old", 5, 0)], ["old"])[0]  # and a zero, which has no logarithm
    assert "no regime declared" in undeclared and "T-depth</text>" in undeclared and "T-count (log scale)</text>" in undeclared


def test_the_best_so_far_chart_has_a_key_for_what_it_draws(built):
    base = _board_entry("baseline-x", 1000, 900, baseline=True)
    first, worse = {**_board_entry("first", 200, 100), "level": "significant_record"}, _board_entry("worse", 400, 100)
    page = _task_page(built, [base], [first, worse], ["first"])[0]
    chart = page.split("<h3>Best T-count so far</h3>")[1].split("<h3")[0]
    assert all(s in chart for s in ("best so far, now 200", "best baseline, 1,000", "significant record when", "other entry"))
    assert chart.count("<title>") == 2 and "first: T-count 200, merge 1, a significant record" in chart
    # Every figure on the ancilla axis is 0, so it gets a sentence and no chart.
    assert "<h3>Best T-depth so far</h3>" in page and "<h3>Fewest ancillas so far</h3>" not in page
    assert "uses no ancillas, so there is no ancilla chart" in page
    some = {**_board_entry("some", 300, 100), "receipt": {"passed": True, "resources": {"t_count": 300, "t_depth": 100,
                                                                                       "ancillas": 1}}}
    assert "<h3>Fewest ancillas so far</h3>" in _task_page(built, [base], [first, some], ["first", "some"])[0]
    alone = _task_page(built, [], [worse], ["worse"])[0].split("<h2 id=progress>")[1].split("<h2")[0]
    assert "baseline" not in alone and "nan" not in alone


@pytest.mark.parametrize("values", [[1], [2, 2], [5814, 5892], [1144, 24244], [65812, 99666], [1, 3000000], [0, 3], [0]])
def test_an_axis_holds_its_values_and_a_few_whole_ticks(values):
    position, ticks, is_log = site_charts._axis(values)
    assert is_log == (min(values) > 0)
    assert 2 <= len(ticks) <= 8 and all(isinstance(t, int) for t in ticks)
    assert all(0 <= position(v) <= 1 for v in values + ticks)


def test_chart_names_stay_apart_and_inside_the_chart():
    point = lambda i, x, y: {"id": f"{i}-{'<' * 70}", "href": "x", "kind": "", "x": x, "y": y, "ancillas": i, "frontier": True}  # noqa: E731
    svg = site_charts.scatter_svg([point(i, 10 ** (1 + i), 100 - i) for i in range(5)], "X", "Y")
    names = [(float(x), float(y), side) for x, y, side in
             re.findall(r"<text class=name x=(\S+) y=(\S+) text-anchor=(\w+)>", svg)]
    assert len(names) == 5 and {side for *_, side in names} == {"start", "end"}
    assert all((720 - x if side == "start" else x) > 46 * 5.6 for x, _, side in names)
    for side in ("start", "end"):
        ys = sorted(y for _, y, s in names if s == side)
        assert all(b - a > 14 for a, b in zip(ys, ys[1:])) and 0 < ys[0] and ys[-1] < 340
    assert "<<" not in svg


def test_the_declared_regime_and_a_recipe_change_no_ranked_figure(tmp_path, smoke_circuit, monkeypatch):
    monkeypatch.setattr(verify, "load_suite", lambda s=no_baselines()[1]: s)

    def ranked(name, regime, recipe):
        root = tmp_path / name
        for sid in ("alpha-entry", "beta-entry"):
            add(root, sid, smoke_circuit)
        p = root / "submissions" / "alpha-entry" / "submission.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "training_regime": regime}, indent=1) + "\n")
        if recipe:
            (root / "recipes").mkdir()
            (root / "recipes" / "alpha-entry.py").write_text("")
        board = build.build(tmp_path / f"{name}-site", root=root)
        rows = json.loads((tmp_path / f"{name}-site" / "leaderboard.json").read_text())["entries"]
        for r in rows:
            assert r.pop("training_regime") == (regime if r["submission_id"] == "alpha-entry" else "general")
            assert r.pop("on_general_frontier") == (r["submission_id"] == "beta-entry" or regime == "general")
            assert r.pop("source_status") == ("recipe" if recipe and r["submission_id"] == "alpha-entry" else "declared-source")
        page = (tmp_path / f"{name}-site" / "tasks" / f"{SMOKE}.html").read_text()
        assert ("class=recipe" in page) is recipe
        stats = json.loads((tmp_path / f"{name}-site" / "stats.json").read_text())
        expected_split = {"general": 1, "instance_specific": 0, "unspecified": 0}
        expected_split[regime] += 1
        assert stats.pop("regime_split") == expected_split
        assert stats.pop("frontier_recipe_coverage") == {
            "recipe": 1 if recipe else 0,
            "declared-source": 1 if recipe else 2,
            "unpublished": 0,
            "total": 2,
            "missing": [],
        }
        tb = board["tasks"][SMOKE]
        return (rows, stats,
                [tb[k] for k in ("frontier", "cells", "significance_frontier")],
                {s: (e["level"], e["board_advancing"], e["badges"]) for s, e in board["entries"].items()})
    assert ranked("a", "general", True) == ranked("b", "instance_specific", False)


@pytest.mark.parametrize("repository, revision, status", [
    ("https://example.org/bob/repo", "0" * 40, "declared-source"),
    ("https://example.org/bob/repo", "a" * 64, "declared-source"),
    ("https://example.org/bob/repo", "main", "unpublished"),
    ("https://example.org/bob/repo", "0" * 7, "unpublished"),
    ("https://example.org/bob/repo", "unpublished", "unpublished"),
    ("https://localhost/repo", "0" * 40, "unpublished"),
    ("javascript:alert(1)//example.org/x", "0" * 40, "unpublished"),
    ("bob's laptop", "0" * 40, "unpublished"),
    ("unpublished", "unpublished", "unpublished"),
    (None, None, "unpublished"),
    (["https://example.org/bob/repo"], 7, "unpublished"),
])
def test_an_entry_is_marked_as_rebuilt_declared_or_unpublished(built, repository, revision, status):
    _, board = built
    e = board["entries"]["alpha-entry"]
    env = {**e["envelope"], "provenance": {"source_repository": repository, "source_revision": revision}}

    def shown(**more):
        entry = {**e, "envelope": env, **more}
        one = {**board, "entries": {"alpha-entry": entry}}
        (row,) = site_exports.leaderboard_rows(one)
        return row, site_pages.entry_row(entry), site_pages.entry_page(one, "alpha-entry")
    row, line, page = shown()
    assert row["source_status"] == status
    assert row["declared_source_repository"] == (repository if isinstance(repository, str) else None)
    assert row["declared_source_revision"] == (revision if isinstance(revision, str) else None)
    assert f"class='source {status}'" in line and "class=recipe" not in line
    assert "<h2 id=no-recipe>" in page and ("The board does not check" in page) == (status == "declared-source")
    # A script that the tests run counts, whatever the submitter declares.
    for more, script in (({"has_recipe": True}, "recipes/alpha-entry.py"), ({"baseline": True}, "baselines/baselines.py")):
        row, line, page = shown(**more)
        assert row["source_status"] == "recipe" and "id=no-recipe" not in page
        assert f"/{script}'" in line and "class='source" not in line


def test_the_rules_page_defines_every_source_status(built):
    rules = (built[0] / "rules.html").read_text()
    for status, text in site_data.SOURCE_STATUS.items():
        assert f"<code>{status}</code>" in rules and site_pages.esc(text) in rules


def test_a_recipe_is_linked_and_told_apart_from_what_the_submitter_declares(built):
    _, board = built
    row = site_pages.entry_row(_board_entry("x", 1, 1, has_recipe=True))
    assert f"<a class=recipe href='{site_pages.REPO}/recipes/x.py'" in row
    assert "class=recipe" not in site_pages.entry_row(_board_entry("x", 1, 1, has_recipe=False))

    def page(repository, **more):
        e = board["entries"]["alpha-entry"]
        env = {**e["envelope"], "provenance": {"source_repository": repository, "source_revision": "abc"}}
        return site_pages.entry_page({**board, "entries": {"alpha-entry": {**e, "envelope": env, **more}}}, "alpha-entry")
    plain = page("unpublished")
    assert "not published (self-reported)" in plain and "<h2>Rebuild</h2>" not in plain
    # A link to a repository is a claim, even to this one: it never earns the rebuild section.
    linked = page(site_pages.REPO)
    assert "(self-reported, not checked)" in linked and "<h2>Rebuild</h2>" not in linked
    built_again = page("unpublished", has_recipe=True)
    assert "recipes/alpha-entry.py</a> builds this entry's circuit again" in built_again
    assert built_again.index("<h2>Rebuild</h2>") < built_again.index("<h2>Declared by the submitter</h2>")
    assert "baselines/baselines.py --rebuild alpha-entry" in page("unpublished", baseline=True)


def test_arith_task_page_renders_entries(built):
    _, board = built
    tid = "arithmetic.mod-mul-12b"
    entry = {
        "id": "arith-entry",
        "baseline": False,
        "envelope": {"authors": ["@alice"], "provenance": {"source_repository": "unpublished"}},
        "receipt": {
            "passed": True,
            "resources": {"and_count": 42, "and_depth": 7, "ancillas": 3},
            "error": {"achieved_error": 0.0, "epsilon_target": 0.0},
        },
        "level": "record",
    }
    task = {
        "id": tid,
        "track": "arithmetic",
        "description": "Modular multiplication.",
        "spec": {"function": "mod_mul", "input_bits": 12, "output_bits": 12, "tolerance": 0},
        "max_ops": 1000,
        "max_qubits": 64,
    }
    fake_board = {
        **board,
        "tasks": {
            **board["tasks"],
            tid: {**board["tasks"][SMOKE], "task": task, "baselines": [], "submissions": [entry], "frontier": ["arith-entry"]},
        },
        "entries": {**board["entries"], "arith-entry": entry},
    }
    page = site_pages.arith_task_page(fake_board, tid)
    assert "arith-entry" in page
    assert "AND-count" in page and "AND-depth" in page
    assert "42" in page and "7" in page
