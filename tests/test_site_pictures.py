"""The pictures of what a task simulates: drawn from the pinned files, and in step with what the pages say in words."""

import html
import inspect
import itertools
import json
import math
import re

import pytest

import site_assets
import site_pages
import site_pictures
import site_problems
import verify

SUITE = verify.load_suite()
ALL_TASKS = {t["id"]: verify.load_task(t["id"])[0] for t in SUITE["tasks"]}
# The evolution tasks; the block-encoding track (issue 381) is drawn by its own drawer, tested at the end.
TASKS = {i: t for i, t in ALL_TASKS.items() if t["track"] not in ("block-encoding", "arithmetic")}
BLOCK = {i: t for i, t in ALL_TASKS.items() if t["track"] == "block-encoding"}
FAMILIES = {f["id"]: verify.load_family(SUITE, f["id"]) for f in SUITE["families"]}
LIH = "molecular-evolution.lih-8q-controlled-t0.63-eps1e-3"
H2 = "molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3"
N2 = "molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
BEH2 = "molecular-evolution.beh2-stretched-10q-uncontrolled-t0.48-eps1e-3"
HUBBARD_2X2 = "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3"
HUBBARD_1X4 = "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3"
PICTURED = {i: t for i, t in TASKS.items() if t.get("model") in site_pictures.PICTURES}
MOLECULES = {i: t for i, t in PICTURED.items() if isinstance(site_pictures.PICTURES[t["model"]], site_pictures.Molecule)}
LATTICES = {i: t for i, t in PICTURED.items() if isinstance(site_pictures.PICTURES[t["model"]], site_pictures.Lattice)}
GRAPHED = {i: t for i, t in TASKS.items() if isinstance(site_pictures.spec(t), site_pictures.Graph)}
MEMBERS = {m["task_id"]: m["task"] for f in FAMILIES.values() for m in f["members"]}
DRAWN = {**TASKS, **{i: t for i, t in MEMBERS.items() if site_pictures.spec(t) is not None}}  # every task and member


@pytest.fixture(scope="module")
def board():
    empty = {"baselines": [], "submissions": [], "frontier": [], "cells": {0: []}, "significance_frontier": []}
    return {"suite": SUITE, "entries": {}, "merged_order": [], "fieldnotes": [],
            "tasks": {i: {"id": i, "task": t, "meta": next(m for m in SUITE["tasks"] if m["id"] == i), **empty}
                      for i, t in TASKS.items()},
            "families": {i: {"id": i, "family": f, **empty} for i, f in FAMILIES.items()}}


def _pinned_file(task):
    return json.loads((verify.SUITE_DIR / task["hamiltonian_source"]["file"]).read_text())


def _drawings(markup):
    return re.findall(r"<svg.*?</svg>", markup, re.S)


def _label(svg):
    return html.unescape(re.match(r'<svg [^>]*aria-label="([^"]*)"', svg)[1])


def _circles(svg, cls):
    return [(float(x), float(y)) for x, y in re.findall(rf'<circle class="?{cls}"? cx=([\d.]+) cy=([\d.]+)', svg)]


def _numbered(svg):
    """{qubit: is it filled} for the numbered qubits of a drawing."""
    return {int(n): "on" in cls for cls, n in re.findall(r'<text class="?(qn(?: on)?)"? [^>]*>(\d+)</text>', svg)}


def test_every_task_and_family_has_a_picture():
    """The pages are alike: every task, family and family member has a drawing and a thumbnail."""
    assert {LIH, HUBBARD_2X2} <= set(PICTURED) and set(PICTURED) | set(GRAPHED) == set(TASKS)
    for i, task in DRAWN.items():
        assert site_pictures.figure(task).startswith("<figure class=picture>") and site_pictures.thumbnail(task), i
    assert set(MEMBERS) <= set(DRAWN)
    for i, family in FAMILIES.items():
        assert site_pictures.family_figure(family).startswith("<figure class=picture>"), i
        assert site_pictures.family_thumbnail(family) == site_pictures.thumbnail(site_pictures.family_member(family)["task"])
    assert site_pictures.figure({"terms": []}) == "" and site_pictures.thumbnail({"model": "unknown"}) == ""
    assert set(site_pictures.PICTURES) <= set(site_problems.PROBLEMS)


# ---- Molecules ----

def test_a_molecule_is_drawn_to_scale_from_the_pinned_geometry():
    for i, task in MOLECULES.items():
        placed = site_pictures.atoms(task)
        if task["hamiltonian_source"]:
            pinned = _pinned_file(task)["geometry"]
            assert pinned["unit"] == "Angstrom"
            assert [(el, tuple(xyz)) for el, xyz in pinned["atoms"]] == [(el, (y, 0.0, x)) for el, x, y in placed], i
        molecule = _drawings(site_pictures.figure(task))[0]
        centres = _circles(molecule, "back")
        assert len(centres) == len(placed)
        (left, _), (right, _) = centres[0], centres[-1]
        scale = (right - left) / (placed[-1][1] - placed[0][1])  # one scale for the drawing, smaller only where it must fit
        assert scale == pytest.approx(site_pictures.SCALE, rel=2e-3) or (scale < site_pictures.SCALE and len(placed) == 3), i
        for (xa, ya), (xb, yb), (_, a, _), (_, b, _) in zip(centres, centres[1:], placed, placed[1:]):
            assert math.hypot(xb - xa, yb - ya) / scale == pytest.approx(b - a, abs=2e-3), i
            assert f">{site_pictures._length(b - a)}</text>" in molecule, i
        assert "to scale" in _label(molecule)
    lih = site_pictures.figure(TASKS[LIH])
    assert ">1.595 \u00c5</text>" in lih and "1.595 \u00c5 apart" in _label(_drawings(lih)[0])
    assert "The two nuclei of lithium hydride are 1.595 \u00c5 apart." in lih
    assert "1.595 A" in TASKS[LIH]["description"]


def test_the_geometry_typed_for_h2_is_the_task_files():
    spec = site_pictures.PICTURES[TASKS[H2]["model"]]
    assert TASKS[H2]["hamiltonian_source"] is None
    (_, a), (_, b) = spec.geometry
    assert f"R = {math.dist(a, b)} A" in TASKS[H2]["description"]
    assert f"{spec.electrons} electrons" in TASKS[H2]["ground_state_sector"]
    # Its two orbitals are named as the Qubits row names them, the lower one on the first two qubits.
    rows = site_pictures.orbital_rows(TASKS[H2])
    assert [(r.name, r.qubits) for r in rows] == [("lower", (0, 1)), ("upper", (2, 3))]
    assert re.search(r"Qubits 0 and 1 are the molecule's lower orbital.*Qubits 2 and 3 are the upper orbital",
                     site_problems.PROBLEMS[TASKS[H2]["model"]].qubits)
    # Only a model with no file under suite/hamiltonians/ may type its geometry or its electrons.
    for i, task in MOLECULES.items():
        typed = site_pictures.PICTURES[task["model"]]
        assert bool(typed.geometry) == bool(typed.electrons) == (task["hamiltonian_source"] is None), i


def test_a_changed_hamiltonian_file_is_refused():
    task = {**TASKS[LIH], "hamiltonian_source": {**TASKS[LIH]["hamiltonian_source"], "sha256": "0" * 64}}
    with pytest.raises(RuntimeError, match="digest"):
        site_pictures.figure(task)


def test_the_orbitals_of_lih_are_the_pinned_ones_on_the_qubits_the_page_names():
    task, pinned = TASKS[LIH], _pinned_file(TASKS[LIH])
    rows = site_pictures.orbital_rows(task)
    assert [(r.name, r.kind) for r in rows] == [
        ("Li 1s", "full"), ("2\u03c3", "qubits"), ("3\u03c3", "qubits"), ("1\u03c0_x", "qubits"), ("1\u03c0_y", "qubits"),
        ("4\u03c3*", "empty")]
    # The names are those of the pinned description, which spells the Greek letters out.
    spelt = lambda name: name.replace("\u03c3", "sigma").replace("\u03c0", "pi")  # noqa: E731
    kept = [r for r in rows if r.kind == "qubits"]
    assert "{" + ", ".join(spelt(r.name) for r in kept) + "}" in pinned["description"]
    assert f"({spelt(rows[-1].name)} dropped)" in pinned["description"] and f"{rows[0].name} frozen" in pinned["description"]
    assert rows[0].count == len(pinned["frozen_core_orbitals"]) == 1 and len(kept) == len(pinned["active_orbitals"])
    # Qubit 0 is the control, and orbital p has qubits 2p + 1 and 2p + 2, as the Qubits row and the qubit order say.
    assert [r.qubits for r in kept] == [(2 * p + 1, 2 * p + 2) for p in range(4)] and [r.index for r in kept] == [0, 1, 2, 3]
    words = site_problems.PROBLEMS[task["model"]].qubits
    assert "Qubit 0 is the control" in words and "qubit 2p + 1 is \u201ca spin-up electron in orbital p\u201d" in words
    assert "qubit 2p + 2 \u201ca spin-down electron in orbital p\u201d" in words and "four orbitals" in words
    assert "Qubit 0 is the control" in site_problems.qubit_order(task) and "acts on qubit k + 1" in site_problems.qubit_order(task)
    assert "qubit 2p = orbital p up, 2p+1 = orbital p down" in pinned["qubit_ordering"]
    drawing = _drawings(site_pictures.figure(task))[1]
    text = _label(drawing)
    assert "Li 1s: always full, no qubits." in text and "4\u03c3*: left empty, no qubits." in text
    for p, name in enumerate(("2\u03c3", "3\u03c3", "1\u03c0x", "1\u03c0y")):
        assert f"{name}, orbital {p}: qubit {2 * p + 1} for spin up and qubit {2 * p + 2} for spin down." in text
    assert "Qubit 0 is the control." in text and "1\u03c0x and 1\u03c0y have the same energy." in text
    assert sorted(_numbered(drawing)) == list(range(task["target_qubits"]))  # every qubit of the target, once
    assert drawing.count("<rect") == 1 and len(_circles(drawing, "electron")) == 2  # the control, and the two core electrons


def test_every_molecules_qubits_follow_the_pinned_order():
    for i, task in MOLECULES.items():
        rows, q0 = site_pictures.orbital_rows(task), site_pictures.first_qubit(task)
        assert q0 == (1 if task["controlled"] else 0)
        kept = [r for r in rows if r.kind == "qubits"]
        assert [q for r in kept for q in r.qubits] == list(range(q0, q0 + task["system_qubits"])), i
        assert all(r.qubits == (2 * r.index + q0, 2 * r.index + 1 + q0) for r in kept), i
        drawing = _drawings(site_pictures.figure(task))[1]
        assert sorted(_numbered(drawing)) == list(range(task["target_qubits"])), i
        # The two qubits of an orbital are the two spins of one orbital: H treats them alike.
        single = {p.index("Z"): c for p, c in task["terms"] if set(p) == {"I", "Z"} and p.count("Z") == 1}
        for r in kept:
            assert single[2 * r.index] == pytest.approx(single[2 * r.index + 1], abs=1e-9), i


def test_the_orbital_ladder_is_in_the_order_of_the_pinned_energies():
    for i, task in MOLECULES.items():
        if not task["hamiltonian_source"]:
            continue
        pinned, rows = _pinned_file(task), site_pictures.orbital_rows(task)
        energies = [r.energy for r in rows if r.index is not None]
        assert energies == pinned["active_orbital_energies"] == sorted(energies), i
        # Frozen orbitals come before the active ones in the reference calculation, and active ones before any left out.
        assert max(pinned["frozen_core_orbitals"], default=-1) < min(pinned["active_orbitals"]), i
        assert pinned["active_orbitals"] == list(range(pinned["active_orbitals"][0], pinned["active_orbitals"][-1] + 1)), i
        ties = site_pictures._ties(rows)
        equal = [(a, b) for a in range(len(rows)) for b in range(a + 1, len(rows))
                 if rows[a].energy is not None and rows[a].energy == rows[b].energy]
        assert ties == equal, i
        assert ("same" in _drawings(site_pictures.figure(task))[1]) == bool(ties), i
    lih = site_pictures.orbital_rows(TASKS[LIH])
    assert [(lih[a].name, lih[b].name) for a, b in site_pictures._ties(lih)] == [("1\u03c0_x", "1\u03c0_y")]


def test_the_orbital_names_of_stretched_n2_follow_the_pinned_symmetries():
    """An orbital made of 2pz is a sigma, of 2px or 2py a pi along x or y. A star marks the antibonding one: odd under
    inversion (u) for a sigma, even (g) for a pi."""
    task, pinned = TASKS[N2], _pinned_file(TASKS[N2])
    names = []
    for irrep, phase in zip(pinned["active_orbital_irreps"], pinned["active_orbital_phases"]):
        axis = re.search(r"2p([xyz])", phase)[1]
        antibonding = irrep.endswith("u") if axis == "z" else irrep.endswith("g")
        names.append(("\u03c3" if axis == "z" else f"\u03c0_{axis}") + ("*" if antibonding else ""))
    assert list(site_pictures.PICTURES[task["model"]].active) == names
    rows = site_pictures.orbital_rows(task)
    assert rows[0].kind == "full" and rows[0].count == len(pinned["frozen_core_orbitals"]) == 4
    assert "1s and 2s orbitals frozen" in pinned["description"] and rows[0].name == "1s, 2s"
    # The sixth orbital has no qubits, as the Qubits row says, and the picture gives it none.
    assert [r.kind for r in rows[1:]] == ["qubits"] * 5 + ["implied"] and "qubits 10 and 11" in pinned["tapering"]["removed"]
    assert "The sixth orbital needs no qubits" in site_problems.PROBLEMS[task["model"]].qubits
    assert "\u03c0y*: set by the others, no qubits." in _label(_drawings(site_pictures.figure(task))[1])


def test_the_orbital_names_of_stretched_beh2_follow_the_pinned_symmetries():
    """Orbitals are numbered within a symmetry, the frozen one included: Ag is a sigma g, B1u a sigma u, B3u and B2u a pi."""
    task, pinned = TASKS[BEH2], _pinned_file(TASKS[BEH2])
    letter, seen, names = {"Ag": "\u03c3_g", "B1u": "\u03c3_u", "B3u": "\u03c0_x", "B2u": "\u03c0_y"}, {"Ag": 1}, []
    for irrep in pinned["active_orbital_irreps"]:
        seen[irrep] = seen.get(irrep, 0) + 1
        names.append(f"{seen[irrep]}{letter[irrep]}")
    picture = site_pictures.PICTURES[task["model"]]
    assert list(picture.active) == names and picture.dropped == f"{seen['B1u'] + 1}\u03c3_u"
    rows = site_pictures.orbital_rows(task)
    assert [r.kind for r in rows] == ["full"] + ["qubits"] * 5 + ["empty"] and "Be 1s frozen" in pinned["description"]
    assert [(rows[a].name, rows[b].name) for a, b in site_pictures._ties(rows)] == [("1\u03c0_x", "1\u03c0_y")]


def test_the_filled_qubits_are_the_start_of_the_pages_example():
    for i, task in MOLECULES.items():
        example = site_problems.PROBLEMS[task["model"]].example(task)
        start = re.search(r"\|([01]+)&#10217;", example)[1]  # the first state the example writes
        q0 = site_pictures.first_qubit(task)
        want = {q0 + k: bit == "1" for k, bit in enumerate(start)} | ({0: True} if task["controlled"] else {})
        assert ("The control is on." in example) == task["controlled"], i
        assert _numbered(_drawings(site_pictures.figure(task))[1]) == want, i
        if task["hamiltonian_source"]:
            assert start.count("1") == _pinned_file(task)["active_electrons"], i
    for i, task in LATTICES.items():
        example = site_problems.PROBLEMS[task["model"]].example(task)
        assert example.startswith("One electron starts on site 0.") and ("The control is on." in example) == task["controlled"], i
        filled = {q for q, on in _numbered(_drawings(site_pictures.figure(task))[0]).items() if on}
        assert filled == {site_pictures.lattice_qubits(task)[0][0]} | ({0} if task["controlled"] else set()), i
    for task in PICTURED.values():
        assert "example below" in site_pictures.figure(task)
        assert "<dt>Example</dt>" in site_problems.block([task], max_total_qubits=SUITE["max_total_qubits"])


# ---- Lattices ----

def test_a_lattice_is_the_one_the_task_file_holds():
    """Every Pauli term of the task is a hop along a drawn bond between qubits of one spin, or acts on one drawn site."""
    for i, task in LATTICES.items():
        spec, problem = site_pictures.PICTURES[task["model"]], site_problems.PROBLEMS[task["model"]]
        qubits, q0 = site_pictures.lattice_qubits(task), site_pictures.first_qubit(task)
        assert len(spec.sites) == len(set(spec.sites)) == len(qubits) == task["system_qubits"] // 2
        assert [q for pair in qubits for q in pair] == list(range(q0, q0 + task["system_qubits"])), i
        site_of = {q - q0: (s, spin) for s, pair in enumerate(qubits) for spin, q in enumerate(pair)}
        bonds = site_problems.bonds(problem, len(spec.sites))
        assert all(math.dist(spec.sites[a], spec.sites[b]) == 1 for a, b in bonds), i  # a bond joins neighbours in the drawing
        hops, repelling = set(), set()
        for pauli, _ in task["terms"]:
            ends = [k for k, ch in enumerate(pauli) if ch in "XY"]
            if ends:
                (a, spin_a), (b, spin_b) = site_of[ends[0]], site_of[ends[1]]
                assert len(ends) == 2 and spin_a == spin_b, (i, pauli)
                hops.add((a, b))
            elif pauli.count("Z") == 2:
                (a, _), (b, _) = (site_of[k] for k, ch in enumerate(pauli) if ch == "Z")
                assert a == b, (i, pauli)
                repelling.add(a)
        assert hops == {tuple(sorted(b)) for b in bonds} and repelling == set(range(len(spec.sites))), i
        drawing = _drawings(site_pictures.figure(task))[0]
        assert drawing.count("<line class=bond") == len(bonds) and drawing.count("<rect class=site") == len(spec.sites), i
        assert sorted(_numbered(drawing)) == list(range(task["target_qubits"])), i
        text = _label(drawing)
        for s, (up, down) in enumerate(qubits):
            assert f"Site {s}: qubit {up} for spin up and qubit {down} for spin down." in text, i
            assert f">site {s}</text>" in drawing, i
        assert ("Qubit 0 is the control." in text) == task["controlled"], i
    ring = TASKS[HUBBARD_2X2]
    assert site_pictures.lattice_qubits(ring) == [(0, 1), (2, 3), (4, 5), (6, 7)]
    assert "Qubit 2i is" in site_problems.PROBLEMS[ring["model"]].qubits and "qubit 2i + 1" in site_problems.PROBLEMS[ring["model"]].qubits
    assert "by the bonds 0\u20131, 1\u20132, 2\u20133 and 3\u20130." in _label(_drawings(site_pictures.figure(ring))[0])
    assert site_pictures.lattice_qubits(TASKS[HUBBARD_1X4]) == [(1, 2), (3, 4), (5, 6), (7, 8)]
    assert "qubit 2i + 1 is" in site_problems.PROBLEMS[TASKS[HUBBARD_1X4]["model"]].qubits


def test_the_strengths_on_a_lattice_are_read_from_the_pauli_terms():
    for i, task in LATTICES.items():
        hop, repulsion = site_pictures.hubbard_strengths(task)
        assert (hop, repulsion) == (1, 2) and "t_hop = 1, U = 2" in task["description"], i
        figure = site_pictures.figure(task)
        assert ">U = 2</text>" in figure and "with strength 1," in figure and "an energy U = 2." in figure, i
        assert "strength 1." in _label(_drawings(figure)[0]) and "energy U = 2." in _label(_drawings(figure)[0]), i
    assert ">strength 1</text>" in site_pictures.figure(TASKS[HUBBARD_2X2])
    # Terms that disagree give no figure to draw, and a different strength is the one drawn.
    stronger = {**TASKS[HUBBARD_2X2], "terms": [[p, 2 * c] for p, c in TASKS[HUBBARD_2X2]["terms"]]}
    assert site_pictures.hubbard_strengths(stronger) == (2, 4) and ">U = 4</text>" in site_pictures.figure(stronger)
    uneven = {**stronger, "terms": stronger["terms"] + [["XZX" + "I" * 5, 0.25], ["ZZ" + "I" * 6, 0.25]]}
    assert site_pictures.hubbard_strengths(uneven) == (None, None)


# ---- Every drawing, and where the pages put it ----

def test_every_drawing_has_a_text_alternative_and_takes_its_colours_from_the_stylesheet():
    for i, task in DRAWN.items():
        full, small = site_pictures.figure(task), site_pictures.thumbnail(task)
        assert full.startswith("<figure class=picture><svg") and full.endswith("</figcaption></figure>"), i
        assert len(_drawings(full)) == (2 if i in MOLECULES else 1) and len(_drawings(small)) == 1 and small.startswith("<svg"), i
        for svg in _drawings(full) + [small]:
            assert re.match(r'<svg class="pic \w+" viewBox="0 0 [\d.]+ [\d.]+" width="[\d.]+" height="[\d.]+" role=img aria-label="[^"]{20,}">', svg), i
            assert not re.search(r"#[0-9a-fA-F]{3,6}\b|fill=|stroke=|style=|href|url\(|<script|<image|<a |<title", svg), i
            assert "{" not in svg and "None" not in svg and "nan" not in svg, i
            width, height = (float(v) for v in re.match(r'<svg [^>]*viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
            assert width <= site_pictures.W, i
            xs = [float(x) for x in re.findall(r" (?:x|cx|x1|x2)=(-?[\d.]+)", svg)]
            ys = [float(y) for y in re.findall(r" (?:y|cy|y1|y2)=(-?[\d.]+)", svg)]
            assert 0 <= min(xs) and max(xs) <= width and 0 <= min(ys) and max(ys) <= height, i
        assert "pic thumb" in small and _label(small) and "<text class=qn" not in small
        assert len(_label(small)) < 120, i
    css = site_assets.SYNTH_CSS
    drawn = "".join(site_pictures.figure(t) + site_pictures.thumbnail(t) for t in DRAWN.values())
    used = {name for quoted, bare in re.findall(r'class=(?:"([^"]+)"|([\w-]+))', drawn) for name in (quoted or bare).split()}
    assert {"pic", "thumb", "q", "on", "bond", "site", "atom", "level", "el-Li", "link", "c0", "c3", "dot", "field", "bar"} <= used
    for name in used - {"molecule", "orbitals", "lattice", "graph"}:  # these only name the kind of drawing
        assert f".{name}" in css, name
    # Every colour of a drawing is one of the site's variables, but for the white figure on a filled qubit.
    colours = re.findall(r"\.pic[^{]*\{[^}]*?(?:fill|stroke|color):([^;}]+)", css)
    assert len(colours) > 10 and set(colours) - {"none", "#fff"} <= {f"var(--{v})" for v in ("ink", "mut", "ln", "ac", "bg", "soft")}


def test_a_picture_holds_no_figure_of_the_board(board):
    """A picture is made from the task alone, so no entry can change it, and it names no cost."""
    assert list(inspect.signature(site_pictures.figure).parameters) == ["task"]
    assert list(inspect.signature(site_pictures.thumbnail).parameters) == ["task"]
    for i, task in TASKS.items():
        figure = site_pictures.figure(task)
        assert figure in site_pages.task_page(board, i)
        assert not re.search(r"T-count|T-depth|ancilla|gate", figure), i


def test_a_model_without_a_text_has_no_picture(monkeypatch):
    """The caption points at the example of the model's text, and a lattice takes its bonds from it."""
    monkeypatch.setattr(site_problems, "PROBLEMS", {})
    assert all(site_pictures.figure(t) == "" and site_pictures.thumbnail(t) == "" for t in TASKS.values())


def test_the_task_page_shows_the_picture_above_the_facts(board):
    pages = [site_pages.task_page(board, i) for i in TASKS] + [site_pages.family_page(board, i) for i in FAMILIES]
    for page in pages:
        block = page.split("<section class=problem>")[1].split("</section>")[0]
        assert block.count("<figure class=picture>") == 1
        assert block.index("<h2 id=problem>") < block.index("<figure class=picture>") < block.index("<dl class=facts>")
    for fid, family in FAMILIES.items():
        assert site_pictures.family_figure(family) in site_pages.family_page(board, fid)


def test_a_page_without_a_picture_is_unchanged(board, monkeypatch):
    """With no picture to show, the block and the home page are what they were before pictures existed."""
    tasks = [TASKS[LIH]]
    plain = site_problems.block(tasks, max_total_qubits=SUITE["max_total_qubits"])
    assert "figure" not in plain and "<svg" not in plain
    assert site_problems.block(tasks, max_total_qubits=SUITE["max_total_qubits"], picture="<figure>x</figure>") == plain.replace(
        "</a>.</p><dl class=facts>", "</a>.</p><figure>x</figure><dl class=facts>", 1)
    with_pictures = {i: site_pages.task_page(board, i) for i in TASKS}
    home = site_pages.home_page(board)
    monkeypatch.setattr(site_pictures, "PICTURES", {})
    monkeypatch.setattr(site_pictures, "GRAPHS", ())
    bare = site_pages.home_page(board)
    assert "<svg class=\"pic" not in bare and "class=picture" not in bare
    for i, task in TASKS.items():
        page = site_pages.task_page(board, i)
        assert "class=\"pic" not in page
        assert page != with_pictures[i], i
    monkeypatch.undo()
    assert re.sub(r'<svg class="pic thumb".*?</svg>', "", home, flags=re.S) == bare


def test_the_home_page_shows_a_thumbnail_on_every_card(board):
    home = site_pages.home_page(board)
    cards = re.findall(r"<div class=taskcard>(.*?)</dl></div>", home, re.S)
    assert len(cards) == len(TASKS) + len(FAMILIES)
    for card in cards:
        tid = re.search(r"<p class=taskid><code>([^<]+)</code>", card)[1]
        assert card.startswith('<svg class="pic thumb"') and card.count("<svg") == 1, tid
        want = site_pictures.thumbnail(TASKS[tid]) if tid in TASKS else site_pictures.family_thumbnail(FAMILIES[tid])
        assert want in card, tid
    assert home.count('class="pic thumb"') == len(TASKS) + len(FAMILIES)


# ---- Interaction graphs ----

def _file_bonds(task, graph):
    out = []
    for p, _ in task["terms"]:
        flips = [k for k, ch in enumerate(p) if ch in "XY"]
        acting = [k for k, ch in enumerate(p) if ch != "I"]
        if graph.fermions and flips:
            out.append((flips[0] // 2, flips[-1] // 2))
        elif graph.staggered and flips:
            out.append((flips[0], flips[-1]))
        elif not (graph.fermions or graph.staggered) and len(acting) == 2:
            out.append(tuple(acting))
    return out


def _neighbours(graph, n, a, b):
    if graph.layout == "ring":
        return b == a + 1 or (a, b) == (0, n - 1)
    if graph.layout == "row":
        return b == a + 1
    if graph.layout == "kagome":  # one bond apart where the drawing places them, and in cells that exist
        (xa, ya), (xb, yb) = (site_pictures._places(graph, n)[k] for k in (a, b))
        return math.isclose(math.hypot(xb - xa, yb - ya), 1.0) and n == 3 * graph.shape[0] * graph.shape[1]
    columns = graph.shape[1]
    (ra, ca), (rb, cb) = divmod(a, columns), divmod(b, columns)
    across, down = ra == rb and cb == ca + 1, ca == cb and rb == ra + 1
    return across or (down and (graph.layout == "grid" or (ra + ca) % 2 == 0))


def test_a_graph_is_the_one_the_task_file_holds():
    """Every bond drawn is a pair of neighbours in the layout, every pair the terms couple is drawn, and every group is
    a set of disjoint bonds. On a grid or a brick wall the groups are the task file's own colours, in its order."""
    for i, task in {**GRAPHED, **{k: t for k, t in MEMBERS.items() if k in DRAWN and isinstance(site_pictures.spec(t), site_pictures.Graph)}}.items():
        graph = site_pictures.spec(task)
        n = site_pictures.sites_of(task, graph)
        bonds, field = site_pictures.graph_bonds(task, graph)
        assert set(bonds) == set(_file_bonds(task, graph)) and len(bonds) == len(set(bonds)), i
        assert all(a < b and _neighbours(graph, n, a, b) for a, b in bonds), i
        groups = {}
        for a, b in bonds:
            groups.setdefault(site_pictures.group(graph, a, b), []).append((a, b))
        for members in groups.values():
            sites = [s for bond in members for s in bond]
            assert len(sites) == len(set(sites)), i  # no two bonds of a group share a site
        if graph.layout in ("grid", "brick", "kagome"):
            # The task file lists the bonds colour by colour: each group is one run of the file's order.
            runs = [k for k, _ in itertools.groupby(site_pictures.group(graph, a, b) for a, b in _file_bonds(task, graph))]
            assert sorted(runs) == sorted(groups) and len(runs) == len(set(runs)), i
            assert len(groups) == len(site_pictures.group_names(graph)), i
        figure = site_pictures.figure(task)
        svg = _drawings(figure)[0]
        shown = min(n, site_pictures.SHOWN) if graph.staggered else n
        drawn = [(a, b) for a, b in bonds if b < shown]
        assert len(re.findall(r'class="link c\d"', svg)) == len(drawn) + len({site_pictures.group(graph, a, b) for a, b in drawn}), i
        text = _label(svg)
        assert text.startswith(f"{n} ") and f"joined by {len(bonds)} " in text, i
        assert f"{site_pictures.NUMBER[len(groups)]} groups of disjoint bonds" in text, i
        # The field is the task's single Z terms, a tick or a bar for each spin that is drawn.
        singles = {p.index("Z"): c for p, c in task["terms"] if set(p) == {"I", "Z"} and p.count("Z") == 1}
        assert field == ({} if graph.fermions or graph.staggered or len(set(singles.values())) <= 1 else singles), i
        assert svg.count('class="field bar"') + svg.count("class=field ") == len([s for s in field if s < shown]), i
        assert ("random field" in figure) == bool(field), i


def test_the_ring_closes_with_an_odd_bond_and_the_row_folds():
    ring = next(t for t in TASKS.values() if t["model"] == "heisenberg_ring")
    graph = site_pictures.spec(ring)
    n = ring["system_qubits"]
    assert (0, n - 1) in site_pictures.graph_bonds(ring, graph)[0]
    assert site_pictures.group(graph, 0, n - 1) == site_pictures.group(graph, 1, 2) == 1
    assert f"The bond from qubit {n - 1} back to qubit 0 closes the ring, and is one of the bonds from an odd site." in site_pictures.figure(ring)
    assert "ring" in problem_text(ring) and "the bond that closes it goes with the odd bonds" in problem_text(ring)
    chain = next(t for t in TASKS.values() if t["model"] == "heisenberg_chain")
    svg = _drawings(site_pictures.figure(chain))[0]
    turns = chain["system_qubits"] // site_pictures.ROW_LENGTH - 1
    assert svg.count("<path class=\"link") == turns and f"turns back every {site_pictures.ROW_LENGTH} sites" in site_pictures.figure(chain)


def problem_text(task):
    return site_problems.PROBLEMS[task["model"]].difficulty


def test_the_schwinger_line_shows_the_reach_of_the_diagonal_terms():
    task = next(t for t in TASKS.values() if t["model"].startswith("schwinger"))
    shown = site_pictures.SHOWN
    q = site_pictures.reach_shown(task, shown)
    partners = site_pictures.diagonal_partners(task, q)
    assert partners and max(partners) < shown and max(abs(k - q) for k in partners) <= 3
    assert "|j &minus; k| &le; 3" in site_problems.PROBLEMS[task["model"]].symbols
    figure = site_pictures.figure(task)
    svg = _drawings(figure)[0]
    assert svg.count("<path class=dim d=\"M") == len(partners) + shown // 2  # the arcs, and a bracket for each spatial site
    assert f">ZZ terms of qubit {q}</text>" in svg and f"qubit {task['system_qubits'] - 1}</text>" in svg
    assert sorted(_numbered(svg)) == list(range(shown)) and f"Qubits 0 to {shown - 1} of the {task['system_qubits']} are drawn" in figure
    # Even qubits are where an electron can be and odd ones a positron, as the Qubits row says.
    assert svg.count(">e\u207b</text>") == svg.count(">e\u207a</text>") == shown // 2
    assert "An even qubit holds charge &minus;1 in |0&#10217;" in site_problems.PROBLEMS[task["model"]].qubits


def test_the_hubbard_lattices_name_their_strengths_and_strings():
    for i, task in GRAPHED.items():
        graph = site_pictures.spec(task)
        if not graph.fermions:
            continue
        hop, repulsion = site_pictures.hubbard_strengths(task)
        figure = site_pictures.figure(task)
        assert f"It hops with strength {hop:g}, and two electrons on one site repel with energy U = {repulsion:g}." in figure, i
        assert f"U = {repulsion:g}" in task["description"].replace("U = ", "U = "), i
        if graph.layout == "kagome":  # strings of several lengths: the picture and the task name the longest
            longest = max(b - a for a, b in site_pictures.graph_bonds(task, graph)[0])
            assert f"Z on up to the {2 * longest - 1} qubits between its ends" in figure, i
            assert f"the longest string acts on {2 * longest + 1} qubits" in task["scenario"], i
        elif graph.layout != "row":
            assert f"Z on the {2 * graph.shape[1] - 1} qubits between its ends" in figure, i
            assert f"Jordan-Wigner string of {2 * graph.shape[1] - 1} Z" in task["description"], i


def test_a_new_model_of_a_kind_already_drawn_gets_its_picture(monkeypatch):
    """A family of Hubbard chains at other couplings, as a later suite may add, is drawn by its kind, and its picture
    says which coupling the drawing shows."""
    fid = next(i for i in FAMILIES if "hubbard-chain" in i)
    base = FAMILIES[fid]
    monkeypatch.setitem(site_problems.PROBLEMS, "hubbard_chain_couplings", site_problems.PROBLEMS["hubbard_chain"])

    def at(task, u):
        terms = [[p, c * u / 2 if set(p) == {"I", "Z"} and p.count("Z") == 2 else c] for p, c in task["terms"]]
        return {**task, "model": "hubbard_chain_couplings", "terms": terms}
    members = [{**m, "label": f"{m['label']}-u{u}", "task": at(m["task"], u)} for m in base["members"] for u in (2, 4)]
    family = {**base, "model": "hubbard_chain_couplings", "members": members}
    figure = site_pictures.family_figure(family)
    assert figure and "The members have U = 2 and 4, and the drawing shows U = 2." in figure
    big = at(next(t for t in TASKS.values() if t["model"] == "hubbard_chain"), 6)
    assert isinstance(site_pictures.spec(big), site_pictures.Graph) and "U = 6." in site_pictures.figure(big)


# ---- The block-encoding track ----

def test_a_hydrogen_chain_block_encoding_is_drawn_from_its_integrals_file():
    """Atoms on a line at the file's spacing, and under each atom the two qubits of its orbital, 2p and 2p + 1."""
    chains = {i: t for i, t in BLOCK.items() if t["model"] == "hydrogen_chain"}
    assert chains
    for i, task in chains.items():
        data = json.loads((verify.ROOT / task["hamiltonian_source"]).read_text())
        # The file the drawing reads holds the integrals that the task file pins inline.
        assert data["one_body"] == task["target"]["one_body"] and data["two_body"] == task["target"]["two_body"], i
        assert data["atoms"] == data["orbitals"] == task["system_qubits"] // 2 and data["basis"] == "STO-3G", i
        full, small = site_pictures.figure(task), site_pictures.thumbnail(task)
        molecule, qubits = _drawings(full)
        assert len(_circles(molecule, "atom")) == data["atoms"] and small.startswith('<svg class="pic thumb"'), i
        assert sorted(_numbered(qubits)) == list(range(task["system_qubits"])) and not any(_numbered(qubits).values()), i
        assert f"neighbouring nuclei are {data['spacing_angstrom']:g} \u00c5 apart" in html.unescape(full), i
        assert f"{task['system_qubits']} in all" in _label(qubits), i
        # Each atom's two qubits sit under it.
        atoms_x = sorted(x for x, _ in _circles(molecule, "atom"))
        qubits_x = sorted({x for x, _ in _circles(qubits, "q")})
        assert all(math.isclose(a, q, abs_tol=0.11) for a, q in zip(atoms_x, qubits_x)) and len(qubits_x) == len(atoms_x), i
        for svg in (molecule, qubits, small):
            assert re.match(r'<svg class="pic \w+" viewBox="0 0 [\d.]+ [\d.]+" width="[\d.]+" height="[\d.]+" role=img '
                            r'aria-label="[^"]{20,}">', svg), i
            assert not re.search(r"#[0-9a-fA-F]{3,6}\b|fill=|stroke=|style=|href|<script|<title", svg), i
            width, height = (float(v) for v in re.match(r'<svg [^>]*viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
            xs = [float(x) for x in re.findall(r" (?:x|cx|x1|x2)=(-?[\d.]+)", svg)]
            ys = [float(y) for y in re.findall(r" (?:y|cy|y1|y2)=(-?[\d.]+)", svg)]
            assert width <= site_pictures.W and 0 <= min(xs) and max(xs) <= width and 0 <= min(ys) and max(ys) <= height, i
        assert not re.search(r"T-count|T-depth|ancilla|gate", full), i


FEMOCO = {i: t for i, t in BLOCK.items() if t["model"].startswith("femoco")}
ARITHMETIC = {i: t for i, t in ALL_TASKS.items() if t["track"] == "arithmetic"}


def _check_drawing(svg):
    assert re.match(r'<svg class="pic \w+" viewBox="0 0 [\d.]+ [\d.]+" width="[\d.]+" height="[\d.]+" role=img '
                    r'aria-label="[^"]{20,}">', svg)
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b|fill=|stroke=|style=|href|<script|<title|None|nan", svg)
    width, height = (float(v) for v in re.match(r'<svg [^>]*viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
    xs = [float(x) for x in re.findall(r" (?:x|cx|x1|x2)=(-?[\d.]+)", svg)]
    ys = [float(y) for y in re.findall(r" (?:y|cy|y1|y2)=(-?[\d.]+)", svg)]
    for x, y in re.findall(r"[ML\"](-?[\d.]+),(-?[\d.]+)", svg):
        xs.append(float(x)), ys.append(float(y))
    assert width <= site_pictures.W and 0 <= min(xs) and max(xs) <= width and 0 <= min(ys) and max(ys) <= height
    classes = {n for q, b in re.findall(r'class=(?:"([^"]+)"|([\w-]+))', svg) for n in (q or b).split()}
    assert all(f".{name}" in site_assets.SYNTH_CSS for name in classes - {"function", "integrals", "molecule", "orbitals"})


def test_every_task_of_the_other_tracks_has_a_picture():
    assert ARITHMETIC and FEMOCO
    for i, task in {**BLOCK, **ARITHMETIC}.items():
        full, small = site_pictures.figure(task), site_pictures.thumbnail(task)
        assert full.startswith("<figure class=picture><svg") and small.startswith('<svg class="pic thumb"'), i
        assert len(_label(small)) < 120, i
        for svg in _drawings(full) + [small]:
            _check_drawing(svg)
        assert not re.search(r"T-count|T-depth|ancilla|gate", full), i


def test_an_arithmetic_picture_is_drawn_from_the_tasks_function():
    for i, task in ARITHMETIC.items():
        s, points = task["spec"], site_pictures.function_points(task)
        svg = _drawings(site_pictures.figure(task))[0]
        assert svg.count('<rect class="bit" ') == s["input_bits"] and svg.count('<rect class="bit full" ') == s["output_bits"], i
        if s["function"] == "mod_mul":
            assert points == [(x, s["multiplier"] * x % s["modulus"]) for x in range(site_pictures.DOTS)], i
            assert svg.count("<circle class=point") == site_pictures.DOTS, i
            continue
        letter, argument, shift, _, _ = site_pictures.ARGUMENTS[s["function"]]
        assert f"{argument} = {letter} / 2^{shift}" in task["description"], i  # the scale typed is the task's
        real = {"rsqrt": lambda a: 1 / math.sqrt(a), "arcsin": lambda a: 2 / math.pi * math.asin(math.exp(-a / 2))}
        for x, y in points:
            assert y / 2 ** s["output_bits"] == pytest.approx(real[s["function"]](x / 2 ** shift), abs=2 ** -s["output_bits"] * 2), i


def test_a_femoco_picture_shows_the_exchange_integrals_of_the_pinned_data():
    drawings = set()
    for i, task in FEMOCO.items():
        matrix, data = site_pictures.exchange(task), verify.task_data(task)
        n = task["system_qubits"] // 2
        assert len(matrix) == n == data["one_body"].shape[0] and all(len(row) == n for row in matrix), i
        assert all(matrix[p][q] == matrix[q][p] for p in range(n) for q in range(n)), i
        # (00|00) is the first of the packed integrals and (n-1 n-1|n-1 n-1) the last.
        packed = data["two_body_unique"]
        assert matrix[0][0] == abs(packed[0]) and matrix[-1][-1] == abs(packed[-1]), i
        assert matrix[1][0] == abs(packed[2]), i  # (10|10)
        svg = _drawings(site_pictures.figure(task))[0]
        assert re.findall(r'class="heat h(\d)"', svg) == ["1", "2", "3", "4"], i
        drawings.add(svg)
    assert len(drawings) == 1  # the tasks differ in delta alone


def test_an_arithmetic_task_page_shows_its_picture(board):
    for i, task in ARITHMETIC.items():
        one = {**board, "families": {}, "tasks": {i: {"id": i, "task": task, "meta": {}, "baselines": [],
                                                     "submissions": [], "frontier": [], "cells": {},
                                                     "significance_frontier": []}}}
        assert site_pictures.figure(task) in site_pages.task_page(one, i), i
