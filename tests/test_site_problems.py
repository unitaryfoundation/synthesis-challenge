"""What the pages say a task asks for: generated from the task files, and in step with the verifier."""

import re

import pytest

import certified
import site_pages
import site_problems
import site_refs
import verify

SUITE = verify.load_suite()
TASKS = {t["id"]: verify.load_task(t["id"])[0] for t in SUITE["tasks"]}
FAMILIES = {f["id"]: verify.load_family(SUITE, f["id"]) for f in SUITE["families"]}
MEMBERS = {m["task_id"]: m["task"] for f in FAMILIES.values() for m in f["members"]}
HUBBARD_2X2 = "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3"
BOUND = [t for t in TASKS.values() if t.get("check") == "bound"]


@pytest.fixture(scope="module")
def board():
    """The suite's tasks and families with no entries: the pages must state a problem before anyone has solved it."""
    empty = {"baselines": [], "submissions": [], "frontier": [], "cells": {0: []}, "significance_frontier": []}
    return {"suite": SUITE, "entries": {}, "merged_order": [], "fieldnotes": [],
            "tasks": {i: {"id": i, "task": t, "meta": next(m for m in SUITE["tasks"] if m["id"] == i), **empty}
                      for i, t in TASKS.items()},
            "families": {i: {"id": i, "family": f, **empty} for i, f in FAMILIES.items()}}


def test_the_rules_page_says_which_tasks_follow_the_spectral_rule(board):
    ruled = {i for i, t in {**TASKS, **MEMBERS}.items() if site_problems.follows_spectral_rule(t)}
    assert ruled == {t["id"] for t in SUITE["tasks"] if t["suite_version"] == "0.1.0"}
    assert all(site_problems.follows_spectral_rule(t) is None for t in BOUND)
    text = site_pages.rules_page(board).split("<h2>Evolution times</h2>")[1].split("<h2")[0]
    assert f"{len(ruled)} of the {len(TASKS)} single tasks" in text and "families do not follow" in text
    for family in FAMILIES.values():
        assert str(family["members"][0]["task"]["t"]) in text


def test_the_rules_page_covers_the_tasks_checked_by_a_bound(board):
    rules = site_pages.rules_page(board)
    section = rules.split("<h3 id=checked-by-a-bound>")[1].split("<h2")[0]
    assert BOUND and all(f"tasks/{t['id']}.html" in section for t in BOUND)
    assert "verify/certified.py" in section and "upper bound" in section
    assert "a fixed layout" in rules.split("<h2 id=counting-t-depth>")[1].split("<h2")[0]


def test_term_summaries_count_the_task_file():
    for task in [*TASKS.values(), *MEMBERS.values()]:
        rest, identity = site_problems.terms(task)
        assert len(rest) + (identity is not None) == len(task["terms"])
        summary = site_problems.term_summary([task])
        assert summary.startswith(f"{len(rest)} Pauli terms") and ("identity" in summary) == (identity is not None)
        assert "e-" not in summary
    assert site_problems.term_summary([TASKS[HUBBARD_2X2]]) == (
        "28 Pauli terms and the identity, with coefficients of size 0.5")
    assert site_problems._size(0.0007042) == "0.0007" and site_problems._size(1.0) == "1"


def test_the_pass_condition_fits_how_each_task_is_checked():
    for task in TASKS.values():
        text = site_problems.pass_condition(task)
        assert f"&epsilon; = {task['epsilon']}" in text
        if task in BOUND:
            assert "r &times; (b + w)" in text and "&phi;" not in text
        else:
            assert "min<sub>&phi;</sub>" in text and ("|1&#10217;&#10216;1|" in text) == task["controlled"]
            assert ("ancillas" in text) == (task["max_ancillas"] > 0)


def test_the_bound_condition_is_the_one_the_verifier_uses():
    """r (b + w), with b and w the figures of one step."""
    task = {"terms": [["XX", 1.0], ["ZI", 0.5]], "t": 0.1, "max_work": 10**6}
    factors = [[(0b11, 0, 0.05, "")], [(0, 0b1, 0.025, "")]]
    got = certified.certify(certified.Formula(2, 2, factors), task)
    H = {k: c / 2 for k, c in certified.hamiltonian(task).items()}
    b = certified.formula_bound([{(x, z): c for x, z, c, _ in f} for f in factors], H, 2, certified._Work(10**6))
    w = sum(certified.word_error(word, c) + certified.WORD_SLACK for f in factors for *_, c, word in f)
    assert got["certified_error"] == pytest.approx(2 * (b + w), rel=1e-12)


def test_the_qubit_order_is_the_verifiers():
    """Character k acts on qubit k, or k + 1 behind a control, and qubit 0 is the most significant bit."""
    import numpy as np
    task = {"terms": [["ZI", 1.0]], "system_qubits": 2, "target_qubits": 2, "controlled": False, "t": 0.3}
    U = verify.target_unitary({**task, "id": "order-a"})
    assert np.allclose(np.diag(U), np.exp(-0.3j * np.array([1, 1, -1, -1])))
    assert "acts on qubit k." in site_problems.qubit_order(task)
    controlled = {**task, "controlled": True, "target_qubits": 3, "id": "order-b"}
    U = verify.target_unitary(controlled)
    assert np.allclose(np.diag(U), [1] * 4 + list(np.exp(-0.3j * np.array([1, 1, -1, -1]))))
    assert "acts on qubit k + 1." in site_problems.qubit_order(controlled)


def test_a_task_file_need_not_name_its_model(board):
    task = {k: v for k, v in TASKS[HUBBARD_2X2].items() if k != "model"}
    tasks = {**board["tasks"], HUBBARD_2X2: {**board["tasks"][HUBBARD_2X2], "task": task}}
    assert "28 Pauli terms" in site_pages.task_page({**board, "tasks": tasks}, HUBBARD_2X2)


def test_a_sectors_lowest_energy_is_not_called_the_ground_state(board):
    page = site_pages.task_page(board, HUBBARD_2X2)
    assert "Ground state" not in page and "&minus;2.8284271247 among states with 4 electrons" in page
    assert "over all states" in site_problems.lowest_energy(next(t for t in TASKS.values() if t["system_qubits"] == 10))
    assert site_problems.lowest_energy(BOUND[0]) == ""


def test_every_page_states_its_problem(board):
    pages = {i: site_pages.task_page(board, i) for i in TASKS} | {i: site_pages.family_page(board, i) for i in FAMILIES}
    keys = {e["key"] for e in site_refs.parse_refs((verify.ROOT / "refs.bib").read_text())}
    for i, page in pages.items():
        assert "class=eq" in page and "Pauli terms" in page and "acts on qubit k" in page, i
        assert "Lower is better on T-count, T-depth and ancillas." in page, i
        assert "{" not in re.sub(r"(?s)<(script|style).*?</\1>", "", page), i  # an unfilled template
        assert ("Childs et al.</a>" in page) == ("heisenberg" in i), i
        assert set(re.findall(r"references\.html#([\w-]+)", page)) <= keys, i
    for i, family in FAMILIES.items():
        assert site_pages.prose(family["scenario"]) in pages[i] and site_pages.prose(family["member_description"]) in pages[i]


def _family_entry(sizes):
    def member(n):
        return {"passed": True, "task_id": "x", "resources": {"two_qubit_count": 10 * n, "two_qubit_depth": n},
                "error": {"achieved_error": n * 1e-5, "epsilon_target": 1e-3}}
    return {"id": "fam", "baseline": False, "level": "record", "task_id": None, "family_id": next(iter(FAMILIES)),
            "envelope": {"authors": ["@a"]},
            "receipt": {"passed": True, "resources": None, "error": None, "sizes": sizes,
                        "members": {"8a": member(8), "8b": member(9), "10a": member(11), "12a": member(12)}}}


def test_a_family_entry_shows_its_largest_scored_size_in_a_mixed_table(board):
    axes = lambda v: {"t_count": v, "t_depth": v + 1, "ancillas": 2}  # noqa: E731
    e = _family_entry([{"size": 8, "scored": True, "members": ["8a", "8b"], "resources": axes(100)},
                       {"size": 10, "scored": True, "members": ["10a", "8b"], "resources": axes(200)},
                       {"size": 12, "scored": False, "members": ["12a"], "resources": axes(300)}])
    row = site_pages.entry_row(e, about=site_pages.entry_about(board, e))
    assert re.findall(r"<td class=num [^>]*>([^<]*)", row) == ["200", "201", "2", "110", "11", "0.110"]
    assert "Heisenberg chain, 4 to 10 qubits: figures at 10 qubits</span>" in row
    # A refused entry has no figures to show, and says what it was for.
    refused = _family_entry([])
    assert site_pages.entry_about(board, refused) == "Heisenberg chain, 4 to 10 qubits"
    assert re.findall(r"<td class=num [^>]*>([^<]*)", site_pages.entry_row(refused))[:5] == ["-"] * 5
