"""What the pages say a task asks for: generated from the task files, and in step with the verifier."""

import html
import os
import pathlib
import re
import shlex
import subprocess
import sys

import numpy as np
import pytest

import certified
import site_pages
import site_problems
import site_refs
import verify

SUITE = verify.load_suite()
ALL_TASKS = {t["id"]: verify.load_task(t["id"])[0] for t in SUITE["tasks"]}
# The evolution tasks. The block-encoding track (issue 381) states its problem in site_block, tested in
# tests/test_site_block.py.
TASKS = {i: t for i, t in ALL_TASKS.items() if t["track"] not in ("block-encoding", "arithmetic")}
FAMILIES = {f["id"]: verify.load_family(SUITE, f["id"]) for f in SUITE["families"]}
MEMBERS = {m["task_id"]: m["task"] for f in FAMILIES.values() for m in f["members"]}
HUBBARD_2X2 = "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3"
# Every page with a problem to state: its id, its tasks and its family, if it is a family's.
PAGES = {i: ([t], None) for i, t in TASKS.items()} | {i: ([m["task"] for m in f["members"]], f) for i, f in FAMILIES.items()}
LATTICE = [t for t in [*TASKS.values(), *MEMBERS.values()] if t["model"].startswith(("hubbard", "heisenberg", "tfim"))]
# The tasks whose worked example a page shows: every simulated task, and the first scored member of each family.
EXAMPLES = [t for t in TASKS.values() if t.get("check") != "bound"] + [
    next(m["task"] for m in f["members"] if m["scored"]) for f in FAMILIES.values()]
BOUND = [t for t in TASKS.values() if t.get("check") == "bound"]
DRIVEN = [t for t in TASKS.values() if t.get("target") == "time-ordered"]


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
    # 0.2.0 added the families' models, and no task checked by a bound has a spectrum to follow the rule with
    assert ruled == {t["id"] for t in SUITE["tasks"] if t["suite_version"] != "0.2.0" and t.get("check") != "bound"
                     and t["track"] not in ("block-encoding", "arithmetic")  # a block encoding or arithmetic task has no time
                     and t["model"] not in site_problems.DRIVEN_MODEL_NAME
                     and t["model"] not in site_problems.FIXED_TIME_MODEL_NAME}
    assert all(site_problems.follows_spectral_rule(t) is None for t in BOUND)
    text = site_pages.rules_page(board).split("<h2>Evolution times</h2>")[1].split("<h2")[0]
    assert f"{len(ruled)} of the {len(TASKS)} single evolution tasks" in text and "families do not follow" in text
    for family in FAMILIES.values():
        assert str(family["members"][0]["task"]["t"]) in text
    for task in BOUND:
        assert f"t = {task['t']} for the {site_problems.BOUND_MODEL_NAME[task['model']]}" in text
    for task in DRIVEN:
        assert f"t = {task['t']} for the {site_problems.DRIVEN_MODEL_NAME[task['model']]}" in text
    for task in [t for t in TASKS.values() if t.get("time_rule") == "fixed"]:
        assert f"t = {task['t']} for the {site_problems.FIXED_TIME_MODEL_NAME[task['model']]}" in text


def test_the_rules_page_covers_the_tasks_checked_by_a_bound(board):
    rules = site_pages.rules_page(board)
    section = rules.split("<h3 id=checked-by-a-bound>")[1].split("<h2")[0]
    assert BOUND and all(f"tasks/{t['id']}.html" in section for t in BOUND)
    assert "verify/certified.py" in section and "upper bound" in section
    assert "a fixed layout" in rules.split("<h2 id=counting-t-depth>")[1].split("<h2")[0]


def test_term_summaries_count_the_task_file():
    for task in [*TASKS.values(), *MEMBERS.values()]:
        rest, identity = site_problems.terms(task)
        assert len(rest) + (identity is not None) == len(task["terms"]) + len(task.get("drive", []))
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
    w = sum(certified.word_error(word, c) + certified.word_slack(word) for f in factors for *_, c, word in f)
    assert got["certified_error"] == pytest.approx(2 * (b + w), rel=1e-12)


def test_the_qubit_order_is_the_verifiers():
    """Character k acts on qubit k, or k + 1 behind a control, and qubit 0 is the most significant bit."""
    task = {"terms": [["ZI", 1.0]], "system_qubits": 2, "target_qubits": 2, "controlled": False, "t": 0.3}
    U = verify.target_unitary({**task, "id": "order-a"})
    assert np.allclose(np.diag(U), np.exp(-0.3j * np.array([1, 1, -1, -1])))
    assert "acts on qubit k." in site_problems.qubit_order(task)
    controlled = {**task, "controlled": True, "target_qubits": 3, "id": "order-b"}
    U = verify.target_unitary(controlled)
    assert np.allclose(np.diag(U), [1] * 4 + list(np.exp(-0.3j * np.array([1, 1, -1, -1]))))
    assert "acts on qubit k + 1." in site_problems.qubit_order(controlled)


def test_the_hubbard_family_says_why_it_has_no_public_compiler_entry(board):
    for fid in FAMILIES:
        page = site_pages.family_page(board, fid)
        # the compilers were run on the 0.2.0 Hubbard chain only, not on the one at three couplings
        assert ("id=public-compilers" in page) == (fid == "lattice-evolution.hubbard-chain-t0.97-eps1e-3")
    for fid, (_, slug) in site_pages.COMPILERS_OVER_CAP.items():
        text = _text(site_pages.compiler_reference(FAMILIES[fid], "../"))
        assert "Qiskit" in text and "TKET" in text and "PyZX" in text
        assert "400,000 gates at the 10-qubit member" in text and "the verifier has not checked them" in text
        assert f"href='../fieldnotes/{slug}.html'" in site_pages.compiler_reference(FAMILIES[fid], "../")
        note = (pathlib.Path(verify.ROOT) / "fieldnotes" / f"{slug}.md").read_text(encoding="utf-8")
        assert fid in note and note.count("no: `10q` over the gate cap") == 3


def test_a_task_file_need_not_name_its_model(board):
    bare = lambda task: {k: v for k, v in task.items() if k != "model"}  # noqa: E731
    fid = next(iter(FAMILIES))
    family = {**FAMILIES[fid], "members": [{**m, "task": bare(m["task"])} for m in FAMILIES[fid]["members"]]}
    changed = {**board, "tasks": {**board["tasks"], HUBBARD_2X2: {**board["tasks"][HUBBARD_2X2], "task": bare(TASKS[HUBBARD_2X2])}},
               "families": {**board["families"], fid: {**board["families"][fid], "family": family}}}
    assert "28 Pauli terms" in site_pages.task_page(changed, HUBBARD_2X2)
    assert "Pauli terms" in site_pages.family_page(changed, fid)
    assert site_pages.prose(TASKS[HUBBARD_2X2]["description"]) in site_pages.home_page(changed)


def test_a_sectors_lowest_energy_is_not_called_the_ground_state(board):
    page = site_pages.task_page(board, HUBBARD_2X2)
    assert "Ground state" not in page and "&minus;2.8284271247 among states with 4 electrons" in page
    assert "over all states" in site_problems.lowest_energy(next(t for t in TASKS.values() if t.get("ground_state_sector") == "full space"))
    assert site_problems.lowest_energy(BOUND[0]) == ""


def test_every_page_states_its_problem(board):
    pages = {i: site_pages.task_page(board, i) for i in TASKS} | {i: site_pages.family_page(board, i) for i in FAMILIES}
    keys = {e["key"] for e in site_refs.parse_refs((verify.ROOT / "refs.bib").read_text())}
    for i, page in pages.items():
        assert "class=eq" in page and "Pauli terms" in page and "acts on qubit k" in page, i
        assert "Lower is better on T-count, T-depth and ancillas." in page, i
        assert "{" not in re.sub(r"(?s)<(script|style).*?</\1>", "", page), i  # an unfilled template
        assert ("Childs et al.</a>" in page) == ("heisenberg" in i and "6x6" not in i and "10x10" not in i and "driven" not in i), i
        assert ("Casares et al.</a>" in page) == ("driven" in i), i
        assert ("Decker et al.</a>" in page) == ("heisenberg-6x6" in i or "heisenberg-10x10" in i), i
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
    assert [_text(c) for c in re.findall(r"<td class=num [^>]*>(.*?)</td>", row)] == ["200", "201", "2", "110", "11", "0.110"]
    assert "Heisenberg chain, 4 to 10 qubits: figures at 10 qubits</span>" in row
    # A refused entry has no figures to show, and says what it was for.
    refused = _family_entry([])
    assert site_pages.entry_about(board, refused) == "Heisenberg chain, 4 to 10 qubits"
    assert re.findall(r"<td class=num [^>]*>([^<]*)", site_pages.entry_row(refused))[:5] == ["-"] * 5


# ---- "The problem" block ----

@pytest.fixture(scope="module")
def pages(board):
    return {i: site_pages.family_page(board, i) if family else site_pages.task_page(board, i)
            for i, (_, family) in PAGES.items()}


def _block(page):
    """The section, without the collapsed part of qubit order, scenario and terms (the folded background stays in)."""
    return page.split("<section class=problem>")[1].split("</section>")[0].split("<details class=more><summary>Qubit order")[0]


def _text(markup):
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def _fact_html(page, name):
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", _block(page), re.S)[1]


def _fact(page, name):
    return _text(_fact_html(page, name))


def test_every_model_has_a_problem_and_no_problem_is_left_over():
    assert {t["model"] for t in [*TASKS.values(), *MEMBERS.values()]} == set(site_problems.PROBLEMS)


def test_every_page_opens_with_its_problem(pages):
    for i, (tasks, family) in PAGES.items():
        page, problem = pages[i], site_problems.PROBLEMS[tasks[0]["model"]]
        block = _block(page)
        assert page.count("<section class=problem>") == page.count("</section>") == 1, i
        after = page.index("<h2 id=cost>" if family else "<h2 id=frontier>")
        assert page.index("<section class=problem>") < page.index("</section>") < after, i
        assert f"href='#{'cost' if family else 'frontier'}'" in block, i
        assert problem.formula in block and problem.qubits in block and html.escape(
            site_problems.lead(tasks, bool(family))) in page.split("<section class=problem>")[0], i
        assert f"t = {tasks[0]['t']}" in block and site_problems.pass_condition(tasks[0]) in block, i
        small = "do not carry over to useful sizes" in block
        assert small == (tasks[0] not in BOUND), i
        assert "TRACKS.md" in block and "SUBMIT.md" in block, i
        assert ("First command." in block) == (tasks[0] not in BOUND), i  # without entries, a bound page has none to check


def test_a_model_without_a_text_still_gets_a_page(board, monkeypatch):
    monkeypatch.setattr(site_problems, "PROBLEMS", {})
    for i, (_, family) in PAGES.items():
        page = site_pages.family_page(board, i) if family else site_pages.task_page(board, i)
        assert "<section class=problem>" in page and "Pauli terms" in page and ">None<" not in page
    assert site_pages.prose(TASKS[HUBBARD_2X2]["description"]) in site_pages.home_page(board)


def _coupling(task, problem):
    """The U of a Hubbard page's formula: a number, or the symbol U, which is the member's own and its description gives."""
    U = re.search(r"\) \+ (\d+|U) &Sigma;", problem.formula)[1]
    if U != "U":
        return float(U)
    U = float(re.fullmatch(r".* U = ([\d.]+)\.", task["description"])[1])
    assert f"{U:g}" in problem.symbols and "(U/4) (I &minus; Z<sub>a</sub>" in problem.pauli_rule
    return U


def _lattice_terms(task):
    """The terms the page's formula stands for, by the rules it gives in words."""
    problem, n = site_problems.PROBLEMS[task["model"]], task["system_qubits"]
    out = {}

    def add(coefficient, **at):
        p = "".join(at.get(f"q{k}", "I") for k in range(n))
        out[p] = out.get(p, 0) + coefficient

    if task["model"].startswith("heisenberg_grid"):
        side = int(re.search(r"(\d+) &times; \1 grid", problem.symbols)[1])
        assert side * side == n and f"Qubit {side}r + c" in problem.qubits
        for r in range(side):
            for c in range(side):
                q = side * r + c
                for other in [q + 1] * (c + 1 < side) + [q + side] * (r + 1 < side):
                    for ch in "XYZ":
                        add(1.0, **{f"q{q}": ch, f"q{other}": ch})
        field = {p: c for p, c in task["terms"] if p.count("I") == n - 1}  # data: any strength in the page's range
        assert len(field) == n and all(set(p) == {"I", "Z"} and -1 <= c <= 1 for p, c in field.items())
        return out | field
    if task["model"].startswith("heisenberg"):
        ring = "with site n the same as site 0" in problem.formula
        for j in range(n if ring else n - 1):
            for ch in "XYZ":
                add(1.0, **{f"q{j}": ch, f"q{(j + 1) % n}": ch})
        for p, c in task["terms"]:  # the field is data: any strength in the range the page gives
            if p.count("I") == n - 1:
                assert set(p) == {"I", "Z"} and -1 <= c <= 1
                out[p] = c
        assert len(out) == 3 * (n if ring else n - 1) + n
        return out
    if task["model"].startswith("tfim"):
        side = int(re.search(r"(\d+) &times; \1 grid", problem.symbols)[1])
        J, g = 1.0, float(re.search(r"&minus; (\d+) &Sigma;<sub>a</sub> X", problem.formula)[1])
        assert side * side == n and f"J = {J:g} and the field g = {g:g}" in problem.symbols
        for r in range(side):
            for c in range(side):
                q = side * r + c  # "Qubit 10r + c", for the side of the grid
                if c + 1 < side:
                    add(-J, **{f"q{q}": "Z", f"q{q + 1}": "Z"})
                if r + 1 < side:
                    add(-J, **{f"q{q}": "Z", f"q{q + side}": "Z"})
                add(-g, **{f"q{q}": "X"})
        assert f"Qubit {side}r + c" in problem.qubits and len(out) == 2 * side * (side - 1) + n
        return out
    if kagome := re.search(r"(\d+) &times; \1 kagome lattice with open edges", problem.symbols):
        size = int(kagome[1])  # cells (a, b), site k of a cell is 12a + 3b + k for 4 x 4 cells, as the page says
        assert 3 * size * size == n // 2 and f"Site {3 * size}a + 3b + k is site k of cell (a, b)" in problem.qubits
        site = {(a, b, k): 3 * size * a + 3 * b + k for a in range(size) for b in range(size) for k in range(3)}
        bonds = []
        for a in range(size):
            for b in range(size):
                bonds += [(site[a, b, 0], site[a, b, 1]), (site[a, b, 1], site[a, b, 2]), (site[a, b, 0], site[a, b, 2])]
                for x, y in (((a, b, 1), (a + 1, b, 0)), ((a, b, 2), (a, b + 1, 0)), ((a, b, 1), (a + 1, b - 1, 2))):
                    if y in site:  # "wherever that cell exists"
                        bonds.append((site[x], site[y]))
        assert _coupling(task, problem) == 4 and "the repulsion on a site with qubits a and b is Z<sub>a</sub> Z<sub>b</sub>" in problem.pauli_rule
        for i, j in bonds:
            for spin in (0, 1):
                a, b = sorted((2 * i + spin, 2 * j + spin))
                for ch in "XY":
                    add(-0.5, **{f"q{a}": ch, f"q{b}": ch, **{f"q{k}": "Z" for k in range(a + 1, b)}})
        for i in range(n // 2):
            add(1.0, **{f"q{2 * i}": "Z", f"q{2 * i + 1}": "Z"})  # 4 (n - 1/2)(n - 1/2) = Z Z
        return out
    U = _coupling(task, problem)
    bonds = site_problems.bonds(problem, n // 2)
    if grid := re.search(r"(\d+) &times; (\d+) grid", problem.symbols):  # rows x columns, as the page gives them
        rows, cols = int(grid[1]), int(grid[2])
        assert rows * cols == n // 2 and f"Site {cols}r + c is the site in row r and column c" in problem.qubits
        bonds, honeycomb = [], "only where r + c is even" in problem.symbols
        assert honeycomb == (task["model"] == "hubbard_honeycomb")
        for r in range(rows):
            for c in range(cols):
                bonds += [(cols * r + c, cols * r + c + 1)] if c + 1 < cols else []
                bonds += [(cols * r + c, cols * (r + 1) + c)] if r + 1 < rows and not (honeycomb and (r + c) % 2) else []
        # the page's rule, U / 4 = 1 times (I - Z_a - Z_b + Z_a Z_b), with the U of its formula
        assert U == 4 and ("the repulsion on a site with qubits a and b is I &minus; Z<sub>a</sub> &minus; Z<sub>b</sub> + "
                           "Z<sub>a</sub> Z<sub>b</sub>") in problem.pauli_rule
    for i, j in bonds:
        for spin in (0, 1):
            a, b = sorted((2 * i + spin, 2 * j + spin))
            for ch in "XY":
                add(-0.5, **{f"q{a}": ch, f"q{b}": ch, **{f"q{k}": "Z" for k in range(a + 1, b)}})
    for i in range(n // 2):
        a, b = f"q{2 * i}", f"q{2 * i + 1}"
        for c, at in ((1, {}), (-1, {a: "Z"}), (-1, {b: "Z"}), (1, {a: "Z", b: "Z"})):
            add(U / 4 * c, **at)
    return out


@pytest.mark.parametrize("task", LATTICE, ids=lambda t: t["id"])
def test_the_lattice_formula_expands_to_the_task_files_terms(task):
    want = _lattice_terms(task)
    assert len(want) == len(task["terms"]) and want == pytest.approx(dict(map(tuple, task["terms"])), abs=1e-12)
    problem = site_problems.PROBLEMS[task["model"]]
    if problem.bonds:  # the bonds are also spelled out
        assert all(str(bond) in problem.formula for bond in problem.bonds)


def test_the_schwinger_page_states_the_hops_and_the_range_of_the_rest():
    task = TASKS["lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3"]
    problem, n = site_problems.PROBLEMS[task["model"]], task["system_qubits"]
    assert "&frac14; &Sigma;<sub>j = 0 .. n&minus;2</sub> (X<sub>j</sub> X<sub>j+1</sub> + Y<sub>j</sub> Y<sub>j+1</sub>)" in problem.formula
    hops = {p: c for p, c in task["terms"] if set(p) != {"I", "Z"}}
    assert hops == {"I" * j + ch * 2 + "I" * (n - j - 2): 0.25 for j in range(n - 1) for ch in "XY"}
    diagonal = [[q for q, ch in enumerate(p) if ch == "Z"] for p, _ in task["terms"] if set(p) <= {"I", "Z"}]
    assert "|j &minus; k| &le; 3" in problem.symbols and max(s[-1] - s[0] for s in diagonal) == 3
    assert all(len(s) in (1, 2) for s in diagonal) and "m = 0.5 and the coupling g = 0.3" in problem.symbols


def test_the_hubbard_words_and_the_pauli_strings_are_the_same_operator():
    """The formula in electrons, built from matrices of c, gives H. So the qubit order and "|1> means it is there" hold."""
    for task in [t for t in LATTICE if t["model"].startswith("hubbard") and t["system_qubits"] <= 8]:
        n, problem = task["system_qubits"], site_problems.PROBLEMS[task["model"]]

        def remove(k):
            out = np.eye(1)
            for q in range(n):  # |0><1| on qubit k takes the electron out, and Z on the qubits before it keeps the sign
                out = np.kron(out, np.diag([1.0, -1.0]) if q < k else np.array([[0, 1.0], [0, 0]]) if q == k else np.eye(2))
            return out

        c = [remove(k) for k in range(n)]
        number = [np.diag(m.T @ m) for m in c]
        U = _coupling(task, problem)
        H = np.diag(sum(U * number[2 * i] * number[2 * i + 1] for i in range(n // 2)))
        for i, j in site_problems.bonds(problem, n // 2):
            for spin in (0, 1):
                hop = c[2 * i + spin].T @ c[2 * j + spin]
                H = H - hop - hop.T
        assert np.allclose(H, verify.hamiltonian_matrix(n, task["terms"])), task["id"]


def _evolved(task, start):
    """Probabilities after e^{-iHt}, from the verifier's own matrix and a Taylor series: nothing shared with the page.

    The identity term only adds a phase, and a large one would keep the series from converging.
    """
    H = verify.hamiltonian_matrix(task["system_qubits"], [(p, c) for p, c in task["terms"] if set(p) != {"I"}])
    state = np.zeros(len(H), dtype=complex)
    state[int(start, 2)] = 1
    out, term = state.copy(), state
    for k in range(1, 80):
        term = -1j * task["t"] / k * (H @ term)
        out = out + term
    return np.abs(out) ** 2


@pytest.mark.parametrize("task", EXAMPLES, ids=lambda t: t["id"])
def test_the_worked_example_is_what_the_target_does(task):
    n = task["system_qubits"]
    text = _text(site_problems.PROBLEMS[task["model"]].example(task))
    shown = [float(x) for x in re.findall(r"0\.\d+", text)]
    if task in DRIVEN:  # the verifier's own target, from the flipped spin's column
        column = np.abs(np.asarray(verify.target_unitary(task))[:, 1 << (n - 1)]) ** 2
        at = [column[1 << (n - 1 - q)] for q in range(n)]
        assert shown == [round(x, 3) for x in at if x >= 0.0005]
    elif task["model"].startswith(("hubbard", "heisenberg")):
        start, per_site = "1" + "0" * (n - 1), 2 if task["model"].startswith("hubbard") else 1
        p = _evolved(task, start)
        at = [p[1 << (n - 1 - q)] for q in range(0, n, per_site)]
        assert shown == [round(x, 3) for x in at if x >= 0.0005]
    else:
        states = re.findall(r"\|([01]+)⟩", text)
        p = _evolved(task, states[0])
        assert shown == [round(p[int(s, 2)], 4) for s in states]
        assert np.argsort(p)[::-1][:2].tolist() == [int(s, 2) for s in states]
    assert ("The control is on." in text) == task["controlled"]


def test_the_identity_is_explained_where_it_can_be_detected(pages):
    for i, (tasks, _) in PAGES.items():
        task = tasks[0]
        assert ("<dt>The identity</dt>" in _block(pages[i])) == task["controlled"], i
        if task["controlled"]:
            assert "|0⟩⟨0| ⊗ I + |1⟩⟨1| ⊗ e−iHt" in _text(_block(pages[i]))
            phase = float(re.search(r"(−?[\d.]+) radians", _fact(pages[i], "The identity"))[1].replace("−", "-"))
            assert phase == round(-site_problems.terms(task)[1] * task["t"], 2)
            # It is the phase between the branches: U with the term, over U without it.
            bare = {**task, "system_qubits": 1, "terms": [["I", site_problems.terms(task)[1]]]}
            assert np.angle(verify.target_unitary(bare)[2, 2] * np.exp(-1j * phase)) == pytest.approx(0, abs=0.006)


def test_each_kind_of_page_says_what_only_it_needs(pages):
    for i, (tasks, family) in PAGES.items():
        page, bound = pages[i], tasks[0] in BOUND
        assert ("Start here." in page) == (tasks[0]["role"] != "scored" if not family else False), i
        assert ("#entries-for-a-task-checked-by-a-bound" in page) == bound, i
        assert ("rules.html#checked-by-a-bound'>How" in page) == bound, i
        assert ("<h3>Members</h3>" in page) == bool(family), i
        # The 1x4 chain at U = 2 is a member of both Hubbard chain families, whose U = 2 members are the same H
        assert (" is the same as in " in page) == ("hubbard-1x4" in i or ("hubbard-chain-" in i and i in FAMILIES)), i
        others = {j for j, (ts, _) in PAGES.items() if j != i and ts[0]["model"].split("_")[0] == tasks[0]["model"].split("_")[0]}
        if ("heisenberg" in i or "hubbard" in i) and "driven" not in i:
            assert others and all(f"{j}.html" in _block(page) for j in others), i
        else:
            assert "Not to confuse with" not in page, i
        assert (page.count("<pre class=terms") == 1) == (not family), i
    worst = [i for i, f in FAMILIES.items() if "that of its worst one" in pages[i]]
    assert worst == [i for i, f in FAMILIES.items() if len({m["size"] for m in f["members"]}) < len(f["members"])]
    assert all(("differ in their coupling" in pages[i]) == (FAMILIES[i]["model"] == "hubbard_chain_couplings") for i in worst)


def test_the_term_list_is_the_task_files(pages):
    for i, task in TASKS.items():
        lines = re.search(r"<pre class=terms[^>]*>(.*?)</pre>", pages[i], re.S)[1].split("\n")
        driven = [line.split(" ", 2) for line in lines[len(task["terms"]):]]
        assert [[p, float(a), d] for p, a, d in driven] == [[p, a, f"cos({ph!r} + {w!r} t)"]
                                                            for p, a, ph, w in task.get("drive", [])], i
        lines = lines[:len(task["terms"])]
        assert [float(line.split()[1]) for line in lines] == [c for _, c in task["terms"]], i
        for line, (p, _) in zip(lines, task["terms"]):
            name = line.split()[0]
            if task in BOUND:
                got = dict((int(q), ch) for ch, q in re.findall(r"([XYZ])(\d+)", name))
                name = "".join(got.get(q, "I") for q in range(len(p)))
            assert name == p, i


def test_the_limits_are_the_task_files(pages):
    for i, (tasks, _) in PAGES.items():
        task, text = tasks[0], _fact(pages[i], "Limits")
        if task in BOUND:
            assert f"{task['max_terms']:,} terms" in text and f"{task['max_work']:,} units" in text
            continue
        assert f"{task['max_gates']:,} gates" in text
        assert (f"At most {task['max_ancillas']} ancilla" in text) == (task["max_ancillas"] > 0)
        largest = max(t["target_qubits"] + t["max_ancillas"] for t in tasks)
        assert ("simulates up to 12 qubits" in text) == (largest == SUITE["max_total_qubits"] and task["max_ancillas"] > 0)
        for t in tasks:  # a member with a lower ancilla cap is named
            if t["max_ancillas"] != task["max_ancillas"]:
                assert f"{t['max_ancillas']} at {t['system_qubits']} qubits" in text


def test_the_best_figures_come_from_the_board():
    def entry(i, t_count, t_depth, *, baseline=False, regime=None, passed=True):
        return {"id": i, "baseline": baseline, "envelope": {"training_regime": regime},
                "receipt": {"passed": passed, "resources": {"t_count": t_count, "t_depth": t_depth, "ancillas": 0}}}
    axes = ("t_count", "t_depth", "ancillas")
    best = lambda *subs, base=(): _text(site_pages.best_so_far({"baselines": list(base), "submissions": list(subs)}, axes))  # noqa: E731
    assert best() == best(entry("bad", 1, 1, passed=False)) == ""
    tuned, general = entry("a", 100, 90, regime="instance_specific"), entry("b", 200, 50, regime="general")
    assert best(tuned, general) == ("T-count 100 and T-depth 50. Among untuned baselines and methods that say they were not tuned to "
                                    "this task: T-count 200 and T-depth 50.")
    assert best(general) == "T-count 200 and T-depth 50."
    assert "T-count 150" in best(tuned, general, base=[entry("c", 150, 99, baseline=True)])


def _with_ring_entries(board, *entries):
    """The empty board, with these entries on the headline task. A baseline goes in baselines, the rest in submissions."""
    tid = site_pages.HEADLINE_TASK
    tb = {**board["tasks"][tid], "baselines": [e for e in entries if e["baseline"]],
          "submissions": [e for e in entries if not e["baseline"]]}
    return {**board, "tasks": {**board["tasks"], tid: tb}, "entries": {e["id"]: e for e in entries}}


def _ring_entry(i, t_count, *, baseline=False, passed=True, merged_at="2026-12-25T12:21:23Z"):
    return {"id": i, "baseline": baseline, "envelope": {}, "merged_at": merged_at,
            "receipt": {"passed": passed, "resources": {"t_count": t_count, "t_depth": 1, "ancillas": 0}}}


def _headline(page):
    """The headline card's text, a space where each tag was."""
    card = re.search(r"id=headline>(.*?)one instance\.</p></div>", page, re.S)[1]
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", card)).split()).replace(" ,", ",")


def test_the_headline_is_the_heisenberg_ring_against_its_paper(board):
    """The task is the suite's, the paper is in refs.bib, and the figures are those its task description quotes."""
    assert site_pages.HEADLINE_TASK in TASKS and TASKS[site_pages.HEADLINE_TASK]["model"] == "heisenberg_ring"
    ref = next(r for r in site_refs.REFS if r["key"] == site_pages.HEADLINE_REF)
    assert ref["eprint"] == "1711.10980"
    description = TASKS[site_pages.HEADLINE_TASK]["description"]
    assert f"{site_pages.CHILDS_PROVEN_FOURTH:,} T" in description
    assert "1.35 x 10^9 T for the fourth-order formula and 9.7 x 10^8 T for its best" in description
    assert round(site_pages.CHILDS_EMPIRICAL_FOURTH, -7) == 1.35e9 and round(site_pages.CHILDS_EMPIRICAL_BEST, -7) == 9.7e8
    line = site_pages.headline(_with_ring_entries(board, _ring_entry("b", 3_464_707_648, baseline=True)))
    assert f"href='references.html#{site_pages.HEADLINE_REF}'" in line and "arXiv:1711.10980" in line
    assert f"href='tasks/{site_pages.HEADLINE_TASK}.html'" in line


def test_the_headline_is_computed_from_the_board(board):
    base = _ring_entry("baseline-ring", 3_464_707_648, baseline=True)
    page = site_pages.home_page(_with_ring_entries(board, base))
    assert page.index("id=headline") < page.index("class=participate")  # near the top
    text = _headline(page)
    # Three labelled numbers, and a baseline is never called the best entry.
    assert "Certified here, best on the board (a baseline) 3,464,707,648 T baseline-ring, as of 2026-12-25" in text
    assert "Their estimate, best formula 970,090,617 T empirical, not certified; the best here is 3.57 times that figure" in text
    assert "1,352,640,988" in text and "Their proven count, fourth order 1,010,829,937,718 T 292 times the best here" in text
    assert "averages over random fields" in text and "best entry" not in text  # the caveat
    # A re-tuned baseline about 3% lower, a failed entry far lower and a later entry below the paper: each moves it right.
    retuned = _ring_entry("baseline-ring-retuned", 3_360_000_000, baseline=True)
    moved = _headline(site_pages.headline(_with_ring_entries(board, base, retuned)))
    assert "3,360,000,000 T baseline-ring-retuned" in moved and "3.46 times" in moved
    failed = _ring_entry("broken", 1, passed=False)
    assert "3,464,707,648 T baseline-ring," in _headline(site_pages.headline(_with_ring_entries(board, base, failed)))
    below = _ring_entry("below", 900_000_000, merged_at="2027-01-02T00:00:00Z")
    text = _headline(site_pages.headline(_with_ring_entries(board, base, below)))
    assert "best entry on the board 900,000,000 T below, as of 2027-01-02" in text and "7.2% below it" in text
    close = _ring_entry("close", 1_000_000_000)
    assert "3.1% above it" in _headline(site_pages.headline(_with_ring_entries(board, base, close)))
    tie = _ring_entry("tie", 3_464_707_648)
    assert "(a baseline) 3,464,707,648 T baseline-ring," in _headline(site_pages.headline(_with_ring_entries(board, base, tie)))


def test_the_headline_survives_a_board_without_its_entries_or_its_task(board):
    text = _headline(site_pages.home_page(board))  # no entries at all, and no merge times
    assert "No entry has passed yet." in text and "a weaker target" in text and "best here" not in text
    only_failed = _headline(site_pages.headline(_with_ring_entries(board, _ring_entry("broken", 1, passed=False))))
    assert "No entry has passed yet, as of 2026-12-25." in only_failed
    without = {**board, "tasks": {i: tb for i, tb in board["tasks"].items() if i != site_pages.HEADLINE_TASK}}
    assert site_pages.headline(without) == "" and "id=headline" not in site_pages.home_page(without)


def test_the_home_cards_lead_with_the_plain_sentence(board):
    home = site_pages.home_page(board)
    for tasks, family in PAGES.values():
        assert f"<p class=cardlead>{html.escape(site_problems.lead(tasks, bool(family)))}</p>" in home


# ---- The first command of each page ----

def _command(page):
    line = html.unescape(re.search(r"<pre class=command[^>]*>(.*?)</pre>", page, re.S)[1])
    words = shlex.split(line.replace("\\\n", " "))  # shlex keeps the newline of a continued line, a shell does not
    assert words[:3] == ["uv", "run", "--frozen"] and "python" in words
    return words[words.index("python") + 1:]


@pytest.fixture(scope="module")
def commands(board, pages):
    """A bound page suggests checking a baseline, so give its board one."""
    out = {}
    for i, (tasks, _) in PAGES.items():
        page = pages[i]
        if tasks[0] in BOUND:
            name = next(p.name for p in sorted((verify.ROOT / "submissions").glob("baseline-*-certified*"))
                        if f'"{i}@' in (p / "submission.json").read_text())
            entry = {"id": name, "baseline": True, "envelope": {"authors": ["@a"]}, "level": "frontier", "task_id": i, "family_id": None,
                     "receipt": {"passed": True, "resources": {"t_count": 9, "t_depth": 9, "ancillas": 0}, "error": {
                         "achieved_error": 1e-4, "epsilon_target": 1e-3}}}
            tb = {**board["tasks"][i], "baselines": [entry]}
            page = site_pages.task_page({**board, "tasks": {**board["tasks"], i: tb}, "entries": {name: entry}}, i)
            assert "First command." in _block(page) and f"entries/{name}.html" in _fact_html(page, "Best so far")
        out[i] = _command(page)
    return out


def test_every_page_has_a_first_command_that_names_its_task(commands):
    for i, (tasks, family) in PAGES.items():
        script, *args = commands[i]
        source = (verify.ROOT / script).read_text()
        assert all(f'"{a}"' in source for a in args if a.startswith("--")), i
        if tasks[0] in BOUND:
            assert args[0] == "verify" and (verify.ROOT / "submissions" / args[1] / "circuit.txt").is_file()
        else:
            named = next(a for a in args if "evolution." in a)
            assert named == i if not family else named in {m["task_id"] for m in family["members"] if m["scored"]}


@pytest.mark.skipif(not os.environ.get("SYNTH_FIRST_COMMANDS"), reason="minutes per command: set SYNTH_FIRST_COMMANDS=1")
@pytest.mark.parametrize("page_id", PAGES)
def test_the_first_command_passes(commands, page_id, tmp_path):
    words = [str(tmp_path / w) if before == "--out" else w for before, w in zip(["", *commands[page_id]], commands[page_id])]
    done = subprocess.run([sys.executable, *words], cwd=verify.ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_scheduled_workflow_runs_every_first_command():
    """first-commands.yml sets SYNTH_FIRST_COMMANDS and splits the commands over its matrix, each once (issue 256)."""
    text = (verify.ROOT / ".github" / "workflows" / "first-commands.yml").read_text()
    assert "  schedule:\n    - cron: " in text and "  workflow_dispatch:\n" in text
    assert 'SYNTH_FIRST_COMMANDS: "1"' in text and "tests/test_site_problems.py::test_the_first_command_passes" in text
    listed = re.search(r"^        shard: \[(.+)\]$", text, re.M).group(1).split(", ")
    assert listed == [f"{k}/{len(listed)}" for k in range(1, len(listed) + 1)]
    select = re.search(r"\$\(\(i % n\)\) -eq \$\(\(k - 1\)\)", text)
    assert select and "k=${SHARD%/*} n=${SHARD#*/}" in text
