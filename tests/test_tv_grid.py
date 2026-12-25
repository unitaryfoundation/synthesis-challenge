"""The t-V 3 x 3 grid pilot: its reorderings, its free-fermion transform and its circuits."""

import math
import pathlib
import sys
from unittest import mock

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import tv_grid as pilot  # noqa: E402
import baselines  # noqa: E402
import v03_candidates as cand  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

N = pilot.N


def flat(groups):
    return [term for g in groups for term in g]


def unitary(gates):
    """The matrix of a gate list that may hold exact rotations, on the nine qubits."""
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    tuples = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in gates]
    V, _, _ = verify.simulate_isometry(N, N, tuples)
    return V


def test_the_row_major_groups_are_those_of_the_candidates_script():
    assert pilot.jw_groups(pilot.ROW_MAJOR) == cand.tv_grid(3, 3)
    task, groups = pilot.task_at(0.21)
    assert groups == cand.tv_grid(3, 3) and task["system_qubits"] == N and len(task["terms"]) == 36
    assert not baselines.conserved_single_qubit_terms(task)


@pytest.mark.parametrize("order", [pilot.SNAKE, pilot.interleaved(0), pilot.interleaved(1)])
def test_fermionic_swaps_turn_the_row_major_hamiltonian_into_the_reordered_one(order):
    W = unitary(pilot.reorder(pilot.ROW_MAJOR, order))
    H = hamiltonian_matrix(N, flat(pilot.jw_groups(pilot.ROW_MAJOR)))
    assert np.allclose(W @ H @ W.conj().T, hamiltonian_matrix(N, flat(pilot.jw_groups(order))))


@pytest.mark.parametrize("r", [0, 1])
def test_interleaving_two_rows_leaves_their_vertical_hops_without_strings(r):
    hops = pilot.jw_groups(pilot.interleaved(r))[2 + r]
    assert len(hops) == 6
    for string, _ in hops:
        at = [q for q, ch in enumerate(string) if ch != "I"]
        assert "Z" not in string and at[1] == at[0] + 1
    assert len({q for string, _ in hops for q, ch in enumerate(string) if ch != "I"}) == 6  # three disjoint pairs


def test_the_transform_diagonalises_the_whole_hopping_part_with_24_t_gates():
    energies = pilot.mode_energies()
    assert sorted(round(e / math.sqrt(2), 9) for e in energies) == [-2, -1, -1, 0, 0, 0, 1, 1, 2]
    u = pilot.transform_gates(baselines.GridSynth(), 1e-3)
    assert sum(g[0] in ("T", "Tdg") for g in u) == 24
    assert verify.count_resources(N, 0, [(g[0], tuple(g[1:])) for g in u])["t_depth"] == 4
    U = unitary(u)
    K = hamiltonian_matrix(N, flat(pilot.jw_groups(pilot.ROW_MAJOR)[:4]))
    assert np.allclose(U @ K @ U.conj().T, hamiltonian_matrix(N, pilot.number_terms()))
    assert np.allclose(unitary(u + pilot.inverse(u)), np.eye(1 << N))


def test_the_baseline_is_the_plain_circuit_of_the_candidates_script():
    task, groups = pilot.task_at(0.21)
    for order, steps in ((2, 2), (4, 1)):
        mine = pilot.build(task, baselines.ExactRz(), "rowmajor", order=order, steps=steps)
        theirs = cand.build(task, baselines.ExactRz(), groups=groups, order=order, steps=steps)
        assert mine["gates"] == theirs["gates"]


def test_every_technique_is_a_formula_for_the_row_major_task():
    task, _ = pilot.task_at(0.05)
    errors = {name: pilot.exact_error(task, name, 2, 1) for name in pilot.TECHNIQUES[:5]}
    # The first four are the same formula over the same five groups, so they have the same error.
    for name in ("snake", "swapnet", "cancel"):
        assert errors[name] == pytest.approx(errors["rowmajor"], rel=1e-6)
    assert all(1e-6 < e < 1e-3 for e in errors.values())
    # With ancillas and exact rotations the shared layers are the plain ones.
    assert pilot.exact_error(task, "ffft-share", 2, 1, ancillas=2) == pytest.approx(errors["ffft"], rel=1e-6)


def test_removing_strings_changes_the_layout_and_not_the_rotations():
    task, _ = pilot.task_at(0.21)
    figures = {}
    for name in pilot.TECHNIQUES[:5]:
        c = pilot.build(task, baselines.ExactRz(), name, order=2, steps=1)
        gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in c["gates"]]
        r = verify.count_resources(N, 0, gates, verify.CLIFFORD_RZ)
        figures[name] = (r["rotation_count"], r["rotation_depth"])
    assert figures["rowmajor"] == (60, 32) and figures["snake"] == (60, 31)
    assert figures["swapnet"] == (60, 20) and figures["cancel"] == (60, 13)
    # 12 repulsion rotations and 2 x 6 mode rotations at arbitrary angles; the other 96 are the T gates of the transform.
    assert figures["ffft"] == (120, 22)


def test_a_tuned_circuit_passes_the_verifier_under_a_limit():
    task, _ = pilot.task_at(0.02)
    with mock.patch.object(baselines, "PRECISION_ROUNDS", 1):  # one precision, to keep the test short
        out = pilot.tune_at(task, "ffft", 2, 1, limit=5e-4, log=lambda line: None)
    assert out is not None
    circuit, receipt, steps, _ = out
    assert receipt["passed"] and receipt["error"]["achieved_error"] <= 5e-4 and steps == 1
    row = pilot.row_of(receipt, technique="ffft", ancillas=0)
    assert row["t_count"] == receipt["resources"]["t_count"] and row["dense_op_cap"] == 5800
    assert pilot.key_of("ffft", 0.21, 4) == "ffft t=0.21 order=4 ancillas=0 tuned"
    assert pilot.key_of("ffft", 1.0, 4, 2, 3, "rowmajor") == "ffft t=1 order=4 ancillas=2 steps=3 under=rowmajor"
