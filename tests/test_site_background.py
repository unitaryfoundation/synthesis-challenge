"""The Background page: it builds, cites only refs.bib, links only to what exists, and shows no figure of the board."""

import html
import pathlib
import re

import pytest

import site_assets
import site_background
import site_pages
import site_refs
import site_render
import verify
from test_site import built, smoke_circuit  # noqa: F401  both are fixtures

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUITE = verify.load_suite()
TASKS = {t["id"]: verify.load_task(t["id"])[0] for t in SUITE["tasks"]}
BIB_KEYS = {e["key"] for e in site_refs.parse_refs((ROOT / "refs.bib").read_text(encoding="utf-8"))}
# The sections that explain, in reading order; the page's last one only points elsewhere.
EXPLAINED = ("why-simulate", "why-t-gates", "formula", "words", "board")


def empty_board(suite=SUITE, tasks=TASKS):
    """The suite's tasks with no entries: the page must read the same before anyone has submitted."""
    return {"suite": suite, "entries": {}, "merged_order": [], "fieldnotes": [], "families": {},
            "tasks": {i: {"id": i, "task": t} for i, t in tasks.items()}}


def words(markup):
    """The words a reader meets: inline markup goes without a space, block markup with one, a set formula is one word."""
    markup = re.sub(r"<span class='?eq\b.*?</span>", " formula ", markup)
    markup = re.sub(r"</?(sup|sub|b|a|code|span)\b[^>]*>", "", markup)
    return len(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def github_anchors(path):
    """The anchors GitHub gives a Markdown file's headings: lower case, punctuation dropped, spaces to hyphens."""
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")
            for h in re.findall(r"^#+ (.+)$", (ROOT / path).read_text(encoding="utf-8"), re.M)}


def test_the_page_is_built_and_every_list_of_pages_knows_it(built):  # noqa: F811
    out, board = built
    page = (out / "background.html").read_text()
    assert page.count("<h1>") == 1 and "<h1>Background</h1>" in page
    assert [i for i in re.findall(r"<h2 id=([\w-]+)>", page)] == [*EXPLAINED, "next"]
    # Right after the board in the navigation, and marked as the current page on its own page only.
    assert site_render.NAV[:2] == (("index.html", "Board"), ("background.html", "Background"))
    assert '<a href="background.html" aria-current=page>Background</a>' in page
    home = (out / "index.html").read_text()
    assert '<a href="background.html">Background</a>' in home
    assert "<a href='background.html'>" in home[:home.index("class=participate")]
    assert f"<loc>{site_render.SITE_URL}/background.html</loc>" in (out / "sitemap.xml").read_text()
    assert f"{site_render.SITE_URL}/background.html" in (out / "llms.txt").read_text()
    assert f'<link rel=canonical href="{site_render.SITE_URL}/background.html">' in page


def test_every_citation_is_an_entry_of_the_bibliography(built):  # noqa: F811
    out, _ = built
    references = (out / "references.html").read_text()
    sections = dict(zip(EXPLAINED, site_background.sections(empty_board())))
    for name, text in sections.items():
        assert f"<h2 id={name}>" in text, name
        cited = set(re.findall(r"references\.html#([\w-]+)", text))
        assert cited <= BIB_KEYS and len(cited) >= 2, name
        for key in cited:
            assert f'<div class=ref id="{key}">' in references, key
    with pytest.raises(KeyError):
        site_background.ref("nobody1900nothing", "Nobody (1900)")


def test_every_link_points_at_something_the_build_writes_or_the_repository_holds(built):  # noqa: F811
    out, _ = built
    page = (out / "background.html").read_text()
    main = page[page.index("<main"):page.index("</main>")]
    links = re.findall(r"""<a\b[^>]*?href=['"]([^'"]+)['"]""", main)
    assert len(links) > 30
    for link in links:
        target, _, anchor = link.partition("#")
        if target.startswith(site_render.REPO + "/"):
            path = target[len(site_render.REPO) + 1:]
            assert (ROOT / path).exists(), link
            assert not anchor or anchor in github_anchors(path), link
            continue
        assert not target.startswith(("http:", "https:", "/")), link
        text = (out / target).read_text() if target else page
        assert not anchor or re.search(rf"""\bid=['"]?{re.escape(anchor)}['"]?[\s>]""", text), link
    # A term's dotted link goes to the glossary, and the starter command is the one the task pages give.
    assert set(re.findall(r"class=term href='rules\.html#([\w-]+)'", main)) <= set(site_pages.GLOSSARY)
    command = re.search(r"<code>uv run --frozen python (\S+)</code>", main)
    assert command and (ROOT / command[1]).is_file()


def test_the_page_shows_no_figure_of_the_board(built):  # noqa: F811
    _, board = built
    assert board["entries"]
    page = site_background.background_page(board)
    assert page == site_background.background_page({**empty_board(board["suite"]), "families": board["families"]})
    assert not any(sid in page for sid in board["entries"])
    assert "submissions/" not in page and "class=board" not in page
    # No thousands separator: the only numbers are a year, an exponent, a qubit count or a gate of the figure.
    assert not re.search(r"\d,\d{3}", re.sub(r"<svg.*?</svg>", "", page, flags=re.S))


def test_the_page_states_the_suite_s_own_limits():
    page = "".join(site_background.sections(empty_board()))
    assert f"&epsilon; = {site_pages.sci(SUITE['epsilon'])}" in page
    assert f"Up to {SUITE['max_total_qubits']} qubits, ancillas included, the verifier simulates the whole circuit." in page
    bound = sorted({t["system_qubits"] for t in TASKS.values() if t.get("check") == "bound"})
    assert bound and f"At {' and '.join(map(str, bound))} qubits nothing can be simulated" in page
    other = "".join(site_background.sections(empty_board({**SUITE, "epsilon": 1e-4, "max_total_qubits": 14})))
    assert "10<sup>&minus;4</sup>" in other and "Up to 14 qubits" in other
    # Without a task checked by a bound, the Rules page has no section on them, and the page does not link to one.
    simulated = {i: t for i, t in TASKS.items() if t.get("check") != "bound"}
    small = "".join(site_background.sections(empty_board(tasks=simulated)))
    assert "nothing can be simulated" not in small and "checked-by-a-bound" not in small
    # The frontier is defined in the words of README.md, "What counts".
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "no other entry is at least as good on all of T-count, T-depth and ancillas and better on one" in readme
    assert "no other entry is at least as good on all three and better on one" in re.sub(r"\s+", " ", page)


def test_the_page_is_a_five_minute_read():
    sections = site_background.sections(empty_board())
    assert len(sections) == len(EXPLAINED) + 1
    count = sum(words(s) for s in sections)
    assert 800 <= count <= 1100, count
    for name, text in zip(EXPLAINED, sections):
        assert 120 <= words(text) <= 260, (name, words(text))


def test_the_pipeline_is_drawn_twice_with_a_text_alternative_and_the_site_s_colours():
    wide, tall = site_background.pipeline_svg(), site_background.pipeline_svg(tall=True)
    css = site_assets.SYNTH_CSS
    label = html.escape(site_background.PIPELINE_TEXT, quote=True)
    for svg, name, width in ((wide, "wide", 960), (tall, "tall", 350)):
        assert svg.startswith(f"<svg class='chart pipeline {name}' viewBox='0 0 ") and svg.endswith("</svg>")
        assert f"role=img aria-label='{label}'>" in svg
        assert int(re.search(r"viewBox='0 0 (\d+) ", svg)[1]) <= width
        for stage, lines in site_background.STAGES:
            assert f">{stage}</text>" in svg and all(f">{line}</text>" in svg for line in lines)
        assert svg.count("<rect class=box ") == len(site_background.STAGES) == svg.count("class=arrow") + 1
        # Colours come from the style sheet's variables: the drawing names classes only, and each one is styled.
        assert not re.search(r"\b(fill|stroke|style)=", svg) and " id=" not in svg
        classes = {c for a, b in re.findall(r"class=(?:'([^']+)'|([\w-]+))", svg) for c in (a or b).split()} - {"chart"}
        styled = set(re.findall(r"\.([A-Za-z][\w-]*)", " ".join(re.findall(r"[^{}]+(?=\{)", css))))
        assert len(classes) > 10 and classes <= styled, classes - styled
    # Every panel holds its drawing: no coordinate of a stage leaves its box.
    for art in site_background.ART:
        xs = [float(x) for x in re.findall(r"\b(?:x|cx)=([\d.]+)", art())]
        ys = [float(y) for y in re.findall(r"\b(?:y|cy)=([\d.]+)", art())]
        assert 0 <= min(xs) and max(xs) <= site_background.PANEL_W and 0 <= min(ys) and max(ys) <= site_background.PANEL_H
    figure = site_background.pipeline_figure()
    assert figure.count("<svg") == 2 and "<figcaption>" in figure
    # One of the two is shown: the tall one on a narrow screen, where the wide one's text would be too small to read.
    rules = re.sub(r"\s+", "", css)
    assert ".pipefig.tall{display:none" in rules and "{.pipefig.wide{display:none}.pipefig.tall{display:block}}" in rules


def test_the_example_word_and_strings_are_what_the_figure_says():
    # A word of H, S and T only, made of the syllables HT and SHT, and Pauli strings on one number of qubits.
    assert re.fullmatch(r"(HT|SHT)+", site_background.WORD) and len(site_background.WORD) % 2 == 0
    assert len({len(s) for s in site_background.STRINGS}) == 1 and all(set(s) <= set("IXYZ") for s in site_background.STRINGS)
    assert len(site_background.STRINGS) == len(site_background.TINTS)
