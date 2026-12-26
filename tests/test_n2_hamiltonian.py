"""The committed N2 Hamiltonian, rebuilt from the geometry by a second route.

suite/generate/make_hamiltonians.py uses PySCF, OpenFermion and Pauli algebra. This file uses none of them: Gaussian
integrals in closed form, its own self-consistent field, and electrons moved between determinants with their signs. It
builds the 1,024 by 1,024 matrix straight from the integrals and compares every element with the task's Pauli terms.
"""

import itertools
import json
import math
import pathlib

import numpy as np
import pytest
from scipy.linalg import eigh
from scipy.special import gamma, gammainc

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "n2_stretched_sto3g_6e6o_jw_tapered"
DATA = json.loads((ROOT / "suite" / "hamiltonians" / f"{MODEL}.json").read_text())
BOHR = 0.529177210903  # Angstrom
CHARGE = 7

# STO-3G nitrogen (Hehre, Stewart and Pople): exponents, then contraction coefficients of normalised primitives.
CORE = (99.106169, 18.052312, 4.8856602), (0.15432897, 0.53532814, 0.44463454)
VALENCE = (3.7804559, 0.8784966, 0.2857144)
S2, P2 = (-0.09996723, 0.39951283, 0.70011547), (0.15591627, 0.60768372, 0.39195739)
SHELLS = [(*CORE, (0, 0, 0)), (VALENCE, S2, (0, 0, 0)), (VALENCE, P2, (1, 0, 0)), (VALENCE, P2, (0, 1, 0)),
          (VALENCE, P2, (0, 0, 1))]  # 1s 2s 2px 2py 2pz


def boys(m, x):
    small = x < 1e-11
    y = np.where(small, 1.0, x)
    return np.where(small, 1 / (2 * m + 1), 0.5 * gamma(m + 0.5) * gammainc(m + 0.5, y) / y ** (m + 0.5))


def hermite(i, j, a, b, distance):
    """Coefficients of x_A^i x_B^j exp(-a x_A^2 - b x_B^2) in Hermite Gaussians (McMurchie and Davidson)."""
    p, table = a + b, {(0, 0, 0): math.exp(-a * b / (a + b) * distance ** 2)}
    def E(i, j, t):
        if t < 0 or t > i + j or i < 0 or j < 0:
            return 0.0
        if (i, j, t) not in table:
            if i:
                table[i, j, t] = (E(i - 1, j, t - 1) / (2 * p) - b / p * distance * E(i - 1, j, t)
                                  + (t + 1) * E(i - 1, j, t + 1))
            else:
                table[i, j, t] = (E(i, j - 1, t - 1) / (2 * p) + a / p * distance * E(i, j - 1, t)
                                  + (t + 1) * E(i, j - 1, t + 1))
        return table[i, j, t]
    return [E(i, j, t) for t in range(i + j + 1)]


def coulomb(order, alpha, z):
    """The derivatives R_tuv of the Boys function along the axis, for every t + u + v <= order."""
    F = [(-2 * alpha) ** m * boys(m, alpha * z * z) for m in range(order + 1)]
    known = {}

    def R(t, u, v, m):
        if min(t, u, v) < 0:
            return 0.0
        if (t, u, v, m) not in known:
            if t:
                known[t, u, v, m] = (t - 1) * R(t - 2, u, v, m + 1)  # both charges lie on the axis, so x = y = 0
            elif u:
                known[t, u, v, m] = (u - 1) * R(t, u - 2, v, m + 1)
            elif v:
                known[t, u, v, m] = (v - 1) * R(t, u, v - 2, m + 1) + z * R(t, u, v - 1, m + 1)
            else:
                known[t, u, v, m] = F[m]
        return known[t, u, v, m]
    return {k: R(*k, 0) for k in itertools.product(range(order + 1), repeat=3) if sum(k) <= order}


def atomic_integrals(atoms):
    """(overlap, one-electron Hamiltonian, repulsion (ab|cd)) of atoms (z, charge, shells) on the z axis."""
    orbitals = [(z, *shell) for z, _, shells in atoms for shell in shells]
    prims = []  # (orbital, centre, exponent, powers, weight)
    for k, (z, exps, cs, (l, m, n)) in enumerate(orbitals):
        for a, c in zip(exps, cs):
            prims.append((k, z, a, (l, m, n), c * (2 * a / math.pi) ** 0.75 * (4 * a) ** ((l + m + n) / 2)))
    size, S, T, V = len(orbitals), *(np.zeros((len(orbitals),) * 2) for _ in range(3))
    pairs = []  # (orbitals, exponent, centre, weighted Hermite coefficients)
    for ka, za, a, la, ca in prims:
        for kb, zb, b, lb, cb in prims:
            p, w, distance = a + b, ca * cb, (0.0, 0.0, za - zb)
            root = math.sqrt(math.pi / p)

            def overlap(d, i, j):
                return hermite(i, j, a, b, distance[d])[0] * root if j >= 0 else 0.0
            s = [overlap(d, la[d], lb[d]) for d in range(3)]
            k = [4 * b * b * overlap(d, la[d], lb[d] + 2) - 2 * b * (2 * lb[d] + 1) * overlap(d, la[d], lb[d])
                 + lb[d] * (lb[d] - 1) * overlap(d, la[d], lb[d] - 2) for d in range(3)]
            S[ka, kb] += w * s[0] * s[1] * s[2]
            T[ka, kb] -= 0.5 * w * (k[0] * s[1] * s[2] + s[0] * k[1] * s[2] + s[0] * s[1] * k[2])
            E = [hermite(la[d], lb[d], a, b, distance[d]) for d in range(3)]
            pairs.append((ka, kb, p, (a * za + b * zb) / p,
                          {(t, u, v): w * E[0][t] * E[1][u] * E[2][v] for t, u, v in
                           itertools.product(*(range(len(e)) for e in E)) if E[0][t] * E[1][u] * E[2][v]}))
    ka, kb = (np.array([q[i] for q in pairs]) for i in (0, 1))
    p, z = (np.array([q[i] for q in pairs]) for i in (2, 3))
    keys = sorted({k for q in pairs for k in q[4]})
    coefficient = {k: np.array([q[4].get(k, 0.0) for q in pairs]) for k in keys}
    index = ka * size + kb
    for centre, charge, _ in atoms:
        R = coulomb(2, p, z - centre)
        np.add.at(V, (ka, kb), -charge * 2 * math.pi / p * sum(coefficient[k] * R[k] for k in keys))
    # Contract the primitive pairs onto the orbital pairs, one Hermite component of each side at a time.
    alpha = p[:, None] * p[None, :] / (p[:, None] + p[None, :])
    R = coulomb(4, alpha, z[:, None] - z[None, :])
    front = 2 * math.pi ** 2.5 / (p[:, None] * p[None, :] * np.sqrt(p[:, None] + p[None, :]))
    total = np.zeros_like(front)
    for k in keys:
        for m in keys:
            r = R[tuple(i + j for i, j in zip(k, m))]
            total += (-1) ** sum(m) * coefficient[k][:, None] * coefficient[m][None, :] * r
    total *= front
    gather = np.zeros((size * size, len(pairs)))
    gather[index, np.arange(len(pairs))] = 1.0
    return S, T + V, (gather @ total @ gather.T).reshape((size,) * 4)


def symmetry(c):
    """An orbital's D2h irrep, read off its atomic coefficients: direction, then sign under exchange of the atoms."""
    weight = [abs(c[i]) + abs(c[i + 5]) for i in range(5)]
    axis = "x" if weight[2] > 1e-6 else "y" if weight[3] > 1e-6 else "z"
    if axis == "z":
        return "Ag" if c[1] * c[6] > 0 or c[0] * c[5] > 0 and abs(c[0]) > 0.5 else "B1u"
    bonding = c[2 if axis == "x" else 3] * c[7 if axis == "x" else 8] > 0
    return {"x": ("B3u", "B2g"), "y": ("B2u", "B3g")}[axis][0 if bonding else 1]


def self_consistent_field(S, h, g, occupation):
    """RHF orbitals with a fixed number of electrons in each irrep, each irrep's lowest orbitals filled (DIIS)."""
    # Symmetry-adapted basis: 2px, 2py of the two atoms, and s and pz functions, each as a sum or a difference.
    basis = {k: [] for k in occupation}
    for i in range(5):
        for sign in (1, -1):
            v = np.zeros(10)
            v[i], v[i + 5] = 1.0, sign
            if i == 2:
                key = "B3u" if sign > 0 else "B2g"
            elif i == 3:
                key = "B2u" if sign > 0 else "B3g"
            else:  # 2pz changes sign when the atoms are exchanged
                key = "Ag" if (sign > 0) != (i == 4) else "B1u"
            basis[key].append(v)
    D, focks, errors = np.zeros((10, 10)), [], []
    for _ in range(200):
        F = h + np.einsum("pqrs,rs->pq", g, D) - 0.5 * np.einsum("prqs,rs->pq", g, D)
        e = F @ D @ S - S @ D @ F
        focks, errors = [*focks, F][-8:], [*errors, e][-8:]
        if np.abs(e).max() < 1e-13 and len(focks) > 2:
            break
        if len(focks) > 2:
            m = len(focks)
            B = np.zeros((m + 1, m + 1))
            B[:m, :m] = [[np.vdot(a, b) for b in errors] for a in errors]
            B[:m, :m] /= np.abs(B[:m, :m]).max()
            B[m, :m] = B[:m, m] = -1
            F = sum(c * f for c, f in zip(np.linalg.lstsq(B, np.r_[np.zeros(m), -1.0], rcond=None)[0], focks))
        orbitals = []
        for key, vs in basis.items():
            X = np.array(vs).T
            w, U = eigh(X.T @ F @ X, X.T @ S @ X)
            orbitals += [(k < occupation[key] // 2, w[k], key, X @ U[:, k]) for k in range(len(w))]
        D = 2 * sum(np.outer(c, c) for full, _, _, c in orbitals if full)
    else:
        raise RuntimeError("no convergence")
    orbitals.sort(key=lambda o: (not o[0], o[1]))  # filled orbitals first, then by energy
    return 0.5 * np.vdot(D, h + F), orbitals


def move(state, annihilate, create, n):
    """Apply a sequence of annihilators, then creators, to an occupation string. (sign, state) or None."""
    sign = 1
    for q, there in [*((q, 1) for q in annihilate), *((q, 0) for q in create)]:
        bit = 1 << (n - 1 - q)
        if bool(state & bit) != bool(there):
            return None
        sign *= -1 if (state >> (n - q)).bit_count() % 2 else 1  # electrons on the spin orbitals before q
        state ^= bit
    return sign, state


def determinant_matrix(h, g, constant):
    """H between all determinants with an odd number of electrons of each spin, in order of their occupation string."""
    n = 2 * len(h)
    up = sum(1 << (n - 1 - q) for q in range(0, n, 2))
    states = [s for s in range(1 << n) if (s & up).bit_count() % 2 and (s & ~up).bit_count() % 2]
    where = {s: k for k, s in enumerate(states)}
    H = constant * np.eye(len(states))
    one = [(2 * p + s, 2 * q + s, h[p, q]) for p, q in np.ndindex(h.shape) for s in (0, 1) if abs(h[p, q]) > 1e-12]
    two = [(2 * p + s, 2 * r + t, 2 * u + t, 2 * q + s, 0.5 * g[p, q, r, u]) for p, q, r, u in np.ndindex(g.shape)
           if abs(g[p, q, r, u]) > 1e-12 for s in (0, 1) for t in (0, 1)]
    for column, s in enumerate(states):
        for p, q, value in one:  # a_p^dag a_q
            if hit := move(s, [q], [p], n):
                H[where[hit[1]], column] += hit[0] * value
        for p, r, u, q, value in two:  # a_p^dag a_r^dag a_u a_q
            if p != r and q != u and (hit := move(s, [q, u], [r, p], n)):
                H[where[hit[1]], column] += hit[0] * value
    return H, states


def pauli_matrix_of(terms, n):
    """The dense matrix of the committed terms, from bit masks."""
    H, columns = np.zeros((1 << n, 1 << n), dtype=complex), np.arange(1 << n)
    for pauli, c in terms:
        flips = sum(1 << (n - 1 - q) for q, ch in enumerate(pauli) if ch in "XY")
        signs = sum(1 << (n - 1 - q) for q, ch in enumerate(pauli) if ch in "ZY")
        H[columns ^ flips, columns] += c * 1j ** pauli.count("Y") * (1 - 2.0 * (np.bitwise_count(columns & signs) % 2))
    return H


@pytest.fixture(scope="module")
def rebuilt():
    length = DATA["geometry"]["atoms"][1][1][2] / BOHR
    S, h, g = atomic_integrals([(z, CHARGE, SHELLS) for z in (0.0, length)])
    electronic, orbitals = self_consistent_field(S, h, g, DATA["reference_occupation"])
    repulsion = CHARGE ** 2 / length
    C = np.array([o[3] for o in orbitals]).T
    # Phases: the first atom's 2p coefficient of each active orbital is positive.
    for k in range(4, 10):
        C[:, k] *= np.sign(C[2 + int(np.argmax(np.abs(C[2:5, k]))), k])
    h, g = C.T @ h @ C, np.einsum("pi,qj,rk,sl,pqrs->ijkl", C, C, C, C, g, optimize=True)
    core, active = range(4), slice(4, 10)
    constant = repulsion + sum(2 * h[c, c] for c in core) + sum(2 * g[c, c, d, d] - g[c, d, d, c] for c in core for d in core)
    effective = h + sum(2 * g[:, :, c, c] - g[:, c, c, :] for c in core)
    H, states = determinant_matrix(effective[active, active], g[active, active, active, active], constant)
    return {"hf": electronic + repulsion, "orbitals": orbitals, "H": H, "states": states}


@pytest.fixture(scope="module")
def committed():
    return pauli_matrix_of(DATA["terms"], DATA["num_qubits"])


def test_the_orbitals_are_the_pinned_ones(rebuilt):
    active = rebuilt["orbitals"][4:]
    assert [symmetry(o[3]) for o in active] == [o[2] for o in active] == DATA["active_orbital_irreps"]
    assert np.allclose([o[1] for o in active], DATA["active_orbital_energies"], atol=1e-7)
    assert np.diff([o[1] for o in active]).min() > 1e-3  # no two are degenerate, so none can be mixed with another
    assert rebuilt["hf"] == pytest.approx(DATA["hf_energy"], abs=1e-7)


def test_every_matrix_element_agrees(rebuilt, committed):
    # The tapered qubits are the last two, so the sector's determinants in order are the ten-qubit basis states in order.
    assert [s >> 2 for s in rebuilt["states"]] == list(range(1024))
    assert np.abs(rebuilt["H"] - committed).max() < 1e-7


def test_figures(rebuilt, committed):
    terms = [(p, c) for p, c in DATA["terms"] if set(p) != {"I"}]
    assert len(DATA["terms"]) == 247 and len({p for p, _ in DATA["terms"]}) == 247
    assert all(isinstance(c, float) and round(c, DATA["coefficient_decimals"]) == c for _, c in terms)
    assert np.abs(committed - committed.conj().T).max() < 1e-12
    evals = np.linalg.eigvalsh(rebuilt["H"])
    assert evals[-1] - evals[0] == pytest.approx(DATA["full_spectrum_max"] - DATA["full_spectrum_min"], abs=1e-6)
    neutral = [k for k, s in enumerate(rebuilt["states"]) if s.bit_count() == 6 and (s & 0xAAA).bit_count() == 3]
    fci = np.linalg.eigvalsh(rebuilt["H"][np.ix_(neutral, neutral)])[0]
    assert fci == pytest.approx(DATA["casci_energy"], abs=1e-7)
    assert 1000 * (fci - rebuilt["hf"]) == pytest.approx(-388.291, abs=1e-3)
