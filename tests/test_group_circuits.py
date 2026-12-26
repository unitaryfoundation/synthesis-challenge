"""Layouts of commuting groups (baselines/group_circuits.py), the two-rate formula, and the N2 baselines and spike."""

import json
import math

import numpy as np
import pytest
from scipy.linalg import expm

import verify
from hamiltonian import hamiltonian_matrix

import sys

sys.path[:0] = [str(verify.ROOT / "baselines"), str(verify.ROOT / "spikes")]
import baselines  # noqa: E402
import group_circuits as gc  # noqa: E402
import n2_task  # noqa: E402

N2 = "molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
BEH2 = "molecular-evolution.beh2-stretched-10q-uncontrolled-t0.48-eps1e-3"
EXACT = baselines.ExactRz()


def random_group(rng, n, size, coefficients):
    group = {}
    while len(group) < size:
        p = "".join(rng.choice(list("IXYZ"), n))
        if set(p) != {"I"} and p not in group and all(baselines._commute(p, q) for q in group):
            group[p] = float(rng.choice(coefficients))
    return list(group.items())


def distance(n, total, gates, U):
    """The verifier's error of a circuit that may hold exact RZ gates."""
    parsed = [(verify.Rz(g[0][1]), (g[1],)) if isinstance(g[0], tuple) else (g[0], tuple(g[1:])) for g in gates]
    V, idx, _ = verify.simulate_isometry(total, n, parsed)
    return verify.phase_invariant_isometry_error(V, idx, U)["achieved_error"]


def exact_single(angle, q, multiple=1):
    return [[g, q] for g in EXACT.synthesize_rz(multiple * angle)]


def exact_pair(turns):
    return gc.parity_controlled(turns, lambda axis: baselines._axis_word(axis, EXACT, None), baselines._inverse_word)


@pytest.mark.parametrize("ancillas", [0, 1, 2])
@pytest.mark.parametrize("pairing", [False, True])
def test_a_layout_is_the_groups_exponential(pairing, ancillas):
    rng = np.random.default_rng(3)
    for _ in range(4):
        group = random_group(rng, 4, 9, [0.3, -0.3, 0.7])
        layout = gc.Group(group, 4, pairing=pairing, ancillas=ancillas)
        placed = [q for _, _, slots in layout.layers for _, members in slots for q, _ in members]
        assert len(placed) == len(group) and max(placed) < 4 + ancillas
        gates = layout.gates(0.4, exact_single, exact_pair)
        assert distance(4, 4 + ancillas, gates, expm(-0.4j * hamiltonian_matrix(4, group))) < 1e-7


def test_every_wire_of_a_layer_turns_once_and_ancillas_never_add_layers():
    group = random_group(np.random.default_rng(5), 5, 20, [0.2, 0.5])
    counts = []
    for ancillas in (0, 1, 2):
        layout = gc.Group(group, 5, ancillas=ancillas)
        for _, _, slots in layout.layers:
            wires = [q for _, members in slots for q, _ in members]
            assert len(set(wires)) == len(wires)
        counts.append(len(layout.layers))
    assert counts[0] >= math.ceil(len(group) / 5) and counts == sorted(counts, reverse=True) and counts[2] < counts[0]


@pytest.mark.parametrize("kind", [n2_task.TRIPLE, n2_task.QUAD])
def test_hamming_weight_phasing_returns_its_ancilla(kind):
    group = [("ZIIII", 0.3), ("IZIII", -0.3), ("IIZII", 0.3), ("IIIZI", 0.3), ("ZZIII", 0.1)]
    layout = n2_task.SharedGroup(group, 5, kind)
    assert any(k == kind for _, _, slots in layout.layers for k, _ in slots)
    gates = layout.gates(0.4, exact_single, exact_pair, [5])
    assert distance(5, 6, gates, expm(-0.4j * hamiltonian_matrix(5, group))) < 1e-7


def test_strings_that_do_not_commute_are_refused():
    with pytest.raises(ValueError, match="do not commute"):
        gc.diagonalise(["XI", "ZI"])


def test_the_two_rate_formula_is_symmetric_and_applies_every_group_for_the_whole_time():
    _, t, terms = n2_task.hamiltonian("n2")
    groups, schedule = gc.two_rate_schedule(terms, t, 2)
    assert sorted(x for g in groups for x in g) == sorted(terms)
    for g in groups:
        assert all(baselines._commute(a, b) for a, _ in g for b, _ in g)
    assert [g for g, _ in schedule] == [g for g, _ in schedule[::-1]]
    assert np.allclose([x for _, x in schedule], [x for _, x in schedule[::-1]])
    for k in range(len(groups)):
        assert math.fsum(x for g, x in schedule if g == k) == pytest.approx(t)
    large = max(abs(c) for _, c in terms) * gc.SMALL_TERMS
    applied = [sum(g == k for g, _ in schedule) for k in range(len(groups))]
    assert [min(abs(c) for _, c in g) > large for g in groups] == [True] * 2 + [False] * (len(groups) - 2)
    assert applied[1] == 4 and max(applied[2:]) <= 4 and applied[1] == min(applied[:2])


def test_a_layered_circuit_needs_an_uncontrolled_task():
    task = {"controlled": True}
    with pytest.raises(ValueError, match="uncontrolled"):
        baselines.build_layered_circuit(task, EXACT, grouping=baselines.LAYERED, steps=1)


@pytest.mark.parametrize("task_id, name, regime", [(N2, "-n2-stretched-", "general"), (BEH2, "-beh2-stretched-", "instance_specific")])
def test_the_committed_layered_baselines_name_their_recipes(task_id, name, regime):
    """The two-rate rule was chosen on molecules that include BeH2 but not N2, so only N2's baselines are general."""
    suite = verify.load_suite()
    task, _ = verify.load_task(task_id)
    found = [json.loads((d / verify.ENVELOPE_FILE).read_text()) for d in baselines.baseline_dirs() if name in d.name]
    assert {e["submission_id"] for e in found} == {i for i in suite["baselines"] if name in i} and found
    for env in found:
        recipe = env["recipe"]
        assert env["submission_id"] == baselines.layered_baseline_id(task, recipe["grouping"], recipe["ancillas"])
        assert env["training_regime"] == regime
        # Ancillas change the layout only, so every ancilla count of a grouping has the same formula and words.
        same = next(e["recipe"] for e in found if e["recipe"]["grouping"] == recipe["grouping"])
        assert (recipe["steps"], recipe["rotation_precision"]) == (same["steps"], same["rotation_precision"])
