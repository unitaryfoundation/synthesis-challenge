"""BeH2 (4e, 5o) for fieldnotes/2026-12-26-beh2-10q-pilot.md: the Hamiltonian by a second route, and the saved figures.

The matrix is rebuilt with the closed-form integrals of test_n2_hamiltonian.py, a self-consistent field of its own and
determinants, without PySCF, OpenFermion or Pauli algebra, and compared with the committed file of the task. The other
tests build circuits from the terms read back from that matrix.
"""

import json
import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.linalg import eigh
from test_n2_hamiltonian import BOHR, P2, S2, atomic_integrals, move

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import beh2_task as bt  # noqa: E402

# STO-3G hydrogen and beryllium (Hehre, Stewart and Pople), with the contraction coefficients shared by all atoms.
S1 = (0.15432897, 0.53532814, 0.44463454)
HYDROGEN = [((3.42525091, 0.62391373, 0.16885540), S1, (0, 0, 0))]
OUTER = (1.3148331, 0.3055389, 0.0993707)
BERYLLIUM = [((30.167871, 5.4951153, 1.4871927), S1, (0, 0, 0)), (OUTER, S2, (0, 0, 0)), (OUTER, P2, (1, 0, 0)),
             (OUTER, P2, (0, 1, 0)), (OUTER, P2, (0, 0, 1))]


def scf(S, h, g):
    """RHF for 6 electrons, with the x and y functions kept apart so that the pi pair cannot mix. Orbitals: H, five of Be, H."""
    kinds, D, focks, errors = ([0, 1, 2, 5, 6], [3], [4]), np.zeros_like(h), [], []
    for _ in range(100):
        F = h + np.einsum("pqrs,rs->pq", g, D) - 0.5 * np.einsum("prqs,rs->pq", g, D)
        energy, e = 0.5 * np.vdot(D, h + F), F @ D @ S - S @ D @ F
        focks, errors = [*focks, F][-8:], [*errors, e][-8:]
        m = len(focks)
        if m > 2 and np.abs(e).max() < 1e-12:
            break
        if m > 2:  # DIIS
            B = -np.ones((m + 1, m + 1))
            B[m, m] = 0
            B[:m, :m] = [[np.vdot(a, b) for b in errors] for a in errors]
            B[:m, :m] /= np.abs(B[:m, :m]).max()
            F = sum(c * f for c, f in zip(np.linalg.lstsq(B, np.r_[np.zeros(m), -1.0], rcond=None)[0], focks))
        orbitals = []
        for k, kind in enumerate(kinds):
            w, U = eigh(F[np.ix_(kind, kind)], S[np.ix_(kind, kind)])
            for i in range(len(w)):
                c = np.zeros(7)
                c[kind] = U[:, i]
                orbitals.append((round(w[i], 6), k, c))
        orbitals.sort(key=lambda o: o[:2])
        D = 2 * sum(np.outer(o[2], o[2]) for o in orbitals[:3])
    else:
        raise RuntimeError("no convergence")
    return energy, orbitals


@pytest.fixture(scope="module")
def rebuilt():
    r = 2.0 / BOHR
    S, h, g = atomic_integrals([(-r, 1, HYDROGEN), (0.0, 4, BERYLLIUM), (r, 1, HYDROGEN)])
    electronic, orbitals = scf(S, h, g)
    nuclear = 2 * 4 / r + 1 / (2 * r)
    C = np.array([o[2] for o in orbitals]).T
    for k, ao in zip(bt.ACTIVE, (2, 5, 2, 3, 4)):  # Be 2s, 2pz, 2s, 2px, 2py
        C[:, k] *= np.sign(C[ao, k])
    h, g = C.T @ h @ C, np.einsum("pi,qj,rk,sl,pqrs->ijkl", C, C, C, C, g, optimize=True)
    constant, a = nuclear + 2 * h[0, 0] + g[0, 0, 0, 0], slice(1, 6)
    h, g = (h + 2 * g[:, :, 0, 0] - g[:, 0, 0, :])[a, a], g[a, a, a, a]
    H, n = constant * np.eye(1024), 10
    one = [(2 * p + s, 2 * q + s, h[p, q]) for p, q in np.ndindex(h.shape) for s in (0, 1) if abs(h[p, q]) > 1e-12]
    two = [(2 * p + s, 2 * r + t, 2 * u + t, 2 * q + s, 0.5 * g[p, q, r, u]) for p, q, r, u in np.ndindex(g.shape)
           if abs(g[p, q, r, u]) > 1e-12 for s in (0, 1) for t in (0, 1)]
    for state in range(1024):
        for p, q, value in one:
            if hit := move(state, [q], [p], n):
                H[hit[1], state] += hit[0] * value
        for p, r_, u, q, value in two:
            if p != r_ and q != u and (hit := move(state, [q, u], [r_, p], n)):
                H[hit[1], state] += hit[0] * value
    return {"hf": electronic + nuclear, "orbitals": orbitals, "H": H}


@pytest.fixture(scope="module")
def terms(rebuilt):
    """The Pauli terms of the rebuilt matrix, by a Walsh transform of each of its diagonals H[s ^ x, s]."""
    out, s = [], np.arange(1024)
    signs = 1 - 2 * (np.bitwise_count(s[:, None] & s[None, :]) % 2).astype(int)
    for x in range(1024):
        line = rebuilt["H"][s ^ x, s]
        if np.abs(line).max() > 1e-10:
            c = signs @ line / 1024
            out += [(bt.mc.pauli_string(10, x, int(z)), float((c[z] / 1j ** ((x & int(z)).bit_count() % 4)).real))
                    for z in np.flatnonzero(np.abs(c) > 1e-9)]
    return sorted(out)


def test_figures_by_the_second_route(rebuilt, terms):
    assert rebuilt["hf"] == pytest.approx(-15.35441733, abs=1e-7)
    neutral = bt.mc.electron_states(10, range(1024), 4)
    fci = np.linalg.eigvalsh(rebuilt["H"][np.ix_(neutral, neutral)])[0]
    assert fci == pytest.approx(-15.38905694, abs=1e-7)
    e = [o[0] for o in rebuilt["orbitals"]]
    assert e[4] == e[5] and min(e[4] - e[3], e[6] - e[5]) > 1e-3  # the pi pair is whole and not mixed with the rest
    w = np.linalg.eigvalsh(rebuilt["H"])
    assert float(f"{math.pi / (w[-1] - w[0]):.2g}") == bt.T
    assert len(terms) == 156


def test_the_pinned_terms_are_the_rebuilt_matrix(rebuilt):
    if not bt.DATA.exists():
        pytest.skip("needs the output of `spikes/beh2_task.py molecule`")
    H = bt.mc.matrix_on(10, bt.load(), np.arange(1024))
    assert np.abs(H - rebuilt["H"]).max() < 1e-7


def test_the_task_has_the_pinned_terms_and_they_are_the_rebuilt_matrix(rebuilt):
    task, _ = bt.verify.load_task("molecular-evolution.beh2-stretched-10q-uncontrolled-t0.48-eps1e-3")
    terms = [(p, c) for p, c in task["terms"]]
    assert bt.terms_sha256(terms) == bt.TERMS_SHA256 and task["t"] == bt.T
    assert np.abs(bt.mc.matrix_on(10, terms, np.arange(1024)) - rebuilt["H"]).max() < 1e-7


def test_one_step_passes_and_another_formula_needs_two(terms, monkeypatch):
    monkeypatch.setattr(bt, "load", lambda: terms)
    exact = {}
    for name in ("size-2", "size-2+", "rate2"):
        base = name.removesuffix("+")
        groups, schedule = bt.formula(base, 1, bt.ORDERS[base] if name.endswith("+") else None)
        exact[name] = bt.n2_task.Exact(10, bt.T, terms, groups).error(schedule)
    assert exact["size-2"] == pytest.approx(1.150e-3, rel=1e-3)
    assert exact["size-2+"] == pytest.approx(6.633e-4, rel=1e-3)
    assert exact["rate2"] == pytest.approx(9.057e-4, rel=1e-3)


def test_a_saved_circuit_is_rebuilt_and_passes_in_one_step(terms, monkeypatch):
    """The cheapest one. The rebuilt coefficients differ from the pinned ones by up to about 1e-9, so words may differ a little."""
    monkeypatch.setattr(bt, "load", lambda: terms)
    rows = [json.loads(x) for x in bt.RESULTS.read_text().splitlines()]
    assert all(r["passed"] and r["error"] < bt.EPSILON for r in rows)
    best = min(rows, key=lambda r: (r["t_count"], r["t_depth"]))
    assert best["steps"] == 1  # criterion (c) of the note fails
    circuit = bt.build(best["formula"], best["layout"], 1, best["ancillas"], 2e-5)
    receipt = bt.verify.verify_circuit(circuit, task=bt.task())
    assert receipt["passed"] and receipt["dense_ops"] < 400
