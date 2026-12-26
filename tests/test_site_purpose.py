"""Why each task is on the board: every page says where its model comes from and why this instance, citing only refs.bib."""

import html
import re

import pytest

import site_pages
import site_problems
import site_purpose
import site_refs
import verify

SUITE = verify.load_suite()
TASKS = {t["id"]: verify.load_task(t["id"])[0] for t in SUITE["tasks"]}
FAMILIES = {f["id"]: verify.load_family(SUITE, f["id"]) for f in SUITE["families"]}
MEMBERS = [m["task"] for f in FAMILIES.values() for m in f["members"]]
ROWS = ("Where it comes from", "Why this instance", "Read more")


@pytest.fixture(scope="module")
def board():
    empty = {"baselines": [], "submissions": [], "frontier": [], "cells": {0: []}, "significance_frontier": []}
    return {"suite": SUITE, "entries": {}, "merged_order": [], "fieldnotes": [],
            "tasks": {i: {"id": i, "task": t, "meta": next(m for m in SUITE["tasks"] if m["id"] == i), **empty}
                      for i, t in TASKS.items()},
            "families": {i: {"id": i, "family": f, **empty} for i, f in FAMILIES.items()}}


@pytest.fixture(scope="module")
def pages(board):
    return {i: site_pages.task_page(board, i) for i in TASKS} | {i: site_pages.family_page(board, i) for i in FAMILIES}


def _fact(page, name):
    block = page.split("<section class=problem>")[1].split("<details")[0]
    m = re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", block, re.S)
    return m and m[1]


def _text(markup):
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def test_every_model_has_a_kind_with_a_text_and_every_text_is_used():
    models = {t["model"] for t in [*TASKS.values(), *MEMBERS]}
    kinds = {site_purpose.kind(m) for m in models}
    assert None not in kinds and kinds <= set(site_purpose.BACKGROUND)
    # "hubbard" is the fallback for a Hubbard model of a geometry the board does not have yet.
    assert set(site_purpose.BACKGROUND) - kinds <= {"hubbard"}
    # A new model of a kind the board has picks up its text by the start of its name.
    assert site_purpose.kind("hubbard_chain_couplings") == "hubbard-chain"
    assert site_purpose.kind("hubbard_triangular") == "hubbard" and site_purpose.kind("unknown") is None


def test_every_page_has_the_purpose_rows_in_order(pages):
    for i, page in pages.items():
        block = page.split("<section class=problem>")[1].split("<details")[0]
        names = re.findall(r"<dt>([^<]+)</dt>", block)
        assert all(name in names for name in ROWS), i
        assert names.index("Why it matters") < names.index("Where it comes from") < names.index("Why this instance") \
            < names.index("Where it is hard") < names.index("Read more"), i
        assert "[[" not in page and "]]" not in page, i


def test_every_citation_is_in_refs_bib_and_listed_under_read_more(pages):
    keys = {e["key"] for e in site_refs.parse_refs((verify.ROOT / "refs.bib").read_text(encoding="utf-8"))}
    for text in [b.source + b.time for b in site_purpose.BACKGROUND.values()]:
        assert set(site_purpose.cited(text)) <= keys
    for i, page in pages.items():
        cited = re.findall(r"references\.html#([\w-]+)", _fact(page, "Where it comes from") + _fact(page, "Why this instance"))
        listed = re.findall(r"references\.html#([\w-]+)", _fact(page, "Read more"))
        assert cited and listed == list(dict.fromkeys(cited)), i
        assert set(listed) <= keys, i
        for key in listed:
            e = site_purpose.REF[key]
            assert html.escape(e["title"]) in _fact(page, "Read more") and f"({e['year']})" in _fact(page, "Read more"), i


def test_a_missing_key_fails_the_build():
    with pytest.raises(KeyError, match="refs.bib does not have"):
        site_purpose.render("A claim [[nosuchpaper2099]].")
    with pytest.raises(KeyError):
        site_purpose.render("[[nosuchpaper2099|Nobody et al.]] said so.")


def test_citations_read_as_one_bracket_or_as_the_authors_named():
    out = site_purpose.render("Phase estimation [[kitaev1995quantum]] [[abrams1999quantum]] reads it.")
    assert _text(out) == "Phase estimation (Kitaev 1995; Abrams and Lloyd 1999) reads it."
    assert out.count("<a href='references.html#") == 2
    out = site_purpose.render("As [[childs2018toward|Childs et al.]] found.", rel="../")
    assert out == "As <a href='../references.html#childs2018toward'>Childs et al.</a> found."


def test_every_bib_entry_the_pages_cite_can_be_checked_at_its_source():
    """Each entry has a DOI or an arXiv id, so that it can be compared with its publisher's or arXiv's page."""
    cited = {k for b in site_purpose.BACKGROUND.values() for k in site_purpose.cited(b.source + b.time)}
    for page_text in ("[[childs2021theory]] [[campbell2017shorter]] [[hastings2017turning]] [[kitaev1995quantum]]",):
        cited |= set(site_purpose.cited(page_text))
    for key in cited:
        e = site_purpose.REF[key]
        assert e.get("doi") or e.get("eprint"), key
        assert e.get("author") and e.get("year") and e.get("title"), key
    keys = [e["key"] for e in site_refs.REFS]
    assert len(keys) == len(set(keys))


def test_why_this_instance_follows_the_task_file(pages):
    for i, page in pages.items():
        family = FAMILIES.get(i)
        tasks = [m["task"] for m in family["members"]] if family else [TASKS[i]]
        task = tasks[0]
        why = _text(_fact(page, "Why this instance"))
        bound = task.get("check") == "bound"
        assert ("commutator bound" in why) == bound, i
        assert ("simulates exactly" in why) == (not bound and task["role"] != "smoke"), i
        assert ("behind a control qubit" in why) == task["controlled"], i
        assert ("Mixtures are admitted here." in why) == bool(task.get("mixtures")), i
        assert ("An entry has to work at every size" in why) == bool(family), i
        assert ("follows the board's rule" in why) == (not family and bool(site_problems.follows_spectral_rule(task))), i
        assert f"t = {task['t']}" in why and "\u03b5 = 10\u22123 is the same on every task" in why, i
        if task["track"] == "molecular-evolution":
            assert f"about {1000 * task['epsilon'] / task['t']:.1f} mHa" in why, i
        else:
            assert "mHa" not in why, i
        if task["max_ancillas"] and not bound:
            assert f"Up to {task['max_ancillas']} ancilla" in why, i
    assert "is not ranked" in _text(_fact(pages["molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3"], "Why this instance"))


def test_a_task_that_shares_a_familys_time_says_which(pages):
    for i, task in TASKS.items():
        if task.get("check") != "bound" or site_purpose.BACKGROUND[site_purpose.kind(task["model"])].time:
            continue
        family = next(f for f in FAMILIES.values() if f["t"] == task["t"])
        why = _fact(pages[i], "Why this instance")
        assert f"the time of the family \u201c{html.escape(site_pages.family_title(family))}\u201d" in why, i
        assert ("to a size the family cannot reach" in why) == (family["model"] == task["model"]), i
    ring = next(i for i, t in TASKS.items() if t["model"] == "heisenberg_ring" and not t.get("mixtures"))
    assert "t = 100 = n" in _text(_fact(pages[ring], "Why this instance")) and TASKS[ring]["t"] == TASKS[ring]["system_qubits"]


def test_the_purpose_rows_hold_no_figure_of_the_board(board):
    """Like the rest of the block they read only the task and the suite: an entry changes nothing in them."""
    for i, task in TASKS.items():
        rows = site_purpose.rows([task], families=site_pages._family_titles(board))
        assert rows and not re.search(r"T-count of \d|entries/", "".join(h for _, h in rows)), i


def test_the_coupling_is_set_against_the_width_of_the_band(pages):
    """1D, square and honeycomb lattices have bands 4, 8 and 6 hops wide; a family at several couplings names each."""
    for i, page in pages.items():
        family = FAMILIES.get(i)
        tasks = [m["task"] for m in family["members"]] if family else [TASKS[i]]
        why = _text(_fact(page, "Why this instance"))
        k = site_purpose.kind(tasks[0]["model"])
        band = {"hubbard-chain": 4, "hubbard-grid": 8, "hubbard-honeycomb": 6}.get(k)
        assert (f"a band {band} times the hop wide" in why) == bool(band), i
        if band:
            us = site_purpose.repulsions(tasks)
            assert us and all(f"U = {u:g} is" in why for u in us), i
            assert all(f"U = {u:g}" in " ".join(t["description"] for t in tasks) for u in us), i
        several = len(site_purpose.repulsions(tasks)) > 1
        assert ("couplings at a size, and the worst of them counting" in why) == bool(family and several), i
