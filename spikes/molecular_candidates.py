"""Molecular candidates past 8 qubits (issue 200): tapered Hamiltonians, spectra, and what product formulas cost.

    python spikes/molecular_candidates.py                   every candidate and family, then one JSON file
    python spikes/molecular_candidates.py --only n2         candidates whose name contains "n2"
    python spikes/molecular_candidates.py --no-verify       skip the verifier runs, which synthesise every angle

The molecules need PySCF and OpenFermion, which are not in the locked environment:

    uv venv build/chem --python 3.12
    VIRTUAL_ENV=build/chem uv pip install pyscf==2.15.0 openfermion==1.8.1 numpy==2.4.6 scipy==1.17.1 \\
        pygridsynth==2.0.0 mpmath==1.3.0
    build/chem/bin/python spikes/molecular_candidates.py

Everything below the molecule builders needs only numpy, scipy and pygridsynth.

The symmetries used are all Z strings (the parity of each spin, and each generator of the Abelian point group),
so tapering is a change of computational basis by CNOTs, and a symmetry sector is a set of basis states. The
spectrum of a tapered Hamiltonian is checked against the untapered matrix restricted to that set.

Costs are those of untuned product formulas over greedy commuting groups. "grouped" writes each term as its own
Pauli gadget, as the baselines do. "diagonalised" rotates a whole group into the Z basis once. Trotter errors are
exact, steps take half of epsilon and rotations one shared gridsynth precision. Dense ops are exact. T-counts
are a sample of real words times the number of rotations, except where the circuit is built in full and checked
by the trusted verifier, which the second-order diagonalised circuits are, and the two N2 circuits built in a
searched group order (ORDERED). The second of those declares one ancilla and leaves it idle.
"""

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines")]
import baselines  # noqa: E402
import verify  # noqa: E402

EPSILON = 1e-3
TROTTER_BUDGET = 5e-4
TUNED_BUDGET = 9e-4  # about what a tuned baseline leaves to the formula
TRUNCATION = 1e-10
# The calibrated 10-qubit dense-op caps at 0, 1 and 2 ancillas.
DENSE_CAPS = (5800, 2300, 1100)


# --- Pauli strings. Character i acts on qubit i, and qubit 0 is the most significant bit. ---

def masks(pauli):
    n = len(pauli)
    x = sum(1 << (n - 1 - i) for i, c in enumerate(pauli) if c in "XY")
    z = sum(1 << (n - 1 - i) for i, c in enumerate(pauli) if c in "ZY")
    return x, z


def pauli_string(n, x, z):
    return "".join("IZXY"[2 * (x >> (n - 1 - i) & 1) + (z >> (n - 1 - i) & 1)] for i in range(n))


def parity(v):
    return np.bitwise_count(v).astype(np.int64) & 1


def matrix_on(n, terms, states):
    """The matrix of a Pauli sum between the given basis states, which the sum must keep among themselves."""
    states = np.asarray(states, dtype=np.int64)
    where = np.full(1 << n, -1, dtype=np.int64)
    where[states] = np.arange(len(states))
    H = np.zeros((len(states), len(states)), dtype=np.complex128)
    outside = {}
    columns = np.arange(len(states))
    for p, c in terms:
        x, z = masks(p)
        # P = i^{#Y} X^x Z^z
        values = c * (1j ** ((x & z).bit_count() % 4)) * (1 - 2 * parity(states & z))
        rows = where[states ^ x]
        inside = rows >= 0
        H[rows[inside], columns[inside]] += values[inside]
        for col in columns[~inside]:
            key = (int(states[col] ^ x), int(col))
            outside[key] = outside.get(key, 0) + values[col]
    if any(abs(v) > 1e-8 for v in outside.values()):
        raise ValueError("the sum does not keep these states among themselves")
    return H


# --- Tapering ---

def independent_generators(generators, n):
    """Reduced row echelon form over GF(2) of (mask, eigenvalue bit) pairs: [(mask, bit, pivot bit index)]."""
    rows = []
    for mask, bit in generators:
        for other, obit, pivot in rows:
            if mask >> pivot & 1:
                mask, bit = mask ^ other, bit ^ obit
        if not mask:
            if bit:
                raise ValueError("inconsistent sector")
            continue
        pivot = mask.bit_length() - 1
        rows = [(m ^ mask, b ^ bit, p) if m >> pivot & 1 else (m, b, p) for m, b, p in rows]
        rows.append((mask, bit, pivot))
    return rows


def taper(n, terms, generators):
    """Fix the eigenvalue (-1)^bit of each Z string `mask` and drop one qubit for each independent one.

    The basis change |b> -> |A b> replaces bit `pivot` of b by parity(b & mask) and keeps the others, so
    U (i^{x.z} X^x Z^z) U^dag = i^{x.z - x'.z'} P(x', z') with x' = A x and z' = A^{-T} z. Returns the
    tapered terms on n - k qubits, and the basis states of the sector in the order of the tapered basis.
    """
    rows = independent_generators(generators, n)
    pivots = {p for _, _, p in rows}
    keep = [b for b in range(n - 1, -1, -1) if b not in pivots]  # most significant first
    m = len(keep)
    out = {}
    for pauli, c in terms:
        x, z = masks(pauli)
        xp, zp = x, z
        for mask, _, pivot in rows:
            if (x & mask).bit_count() & 1:
                raise ValueError(f"{pauli} does not commute with a symmetry")
            xp &= ~(1 << pivot)
            if z >> pivot & 1:  # z' = A^{-T} z
                zp ^= mask & ~(1 << pivot)
        sign = 1j ** (((x & z).bit_count() - (xp & zp).bit_count()) % 4)
        for _, bit, pivot in rows:
            if zp >> pivot & 1 and bit:
                sign = -sign
        small_x = sum(1 << (m - 1 - i) for i, b in enumerate(keep) if xp >> b & 1)
        small_z = sum(1 << (m - 1 - i) for i, b in enumerate(keep) if zp >> b & 1)
        if abs(sign.imag) > 1e-12:
            raise AssertionError("imaginary sign")
        key = pauli_string(m, small_x, small_z)
        out[key] = out.get(key, 0.0) + sign.real * c
    states = []
    for r in range(1 << m):
        b = sum(1 << keep[i] for i in range(m) if r >> (m - 1 - i) & 1)
        for mask, bit, pivot in rows:  # no mask holds another's pivot, so the order does not matter
            if (b & mask).bit_count() & 1 != bit:
                b ^= 1 << pivot
        states.append(b)
    return sorted((p, c) for p, c in out.items() if abs(c) >= TRUNCATION), states


def symmetries(n_orbitals, orbital_irreps, n_electrons, point_group=True):
    """The Z-string symmetries of an interleaved Jordan-Wigner Hamiltonian, with their eigenvalues in the
    closed-shell reference that fills the lowest n_electrons / 2 active orbitals."""
    n = 2 * n_orbitals
    qubit = lambda q: 1 << (n - 1 - q)  # noqa: E731
    reference = sum(qubit(q) for q in range(n_electrons))
    out = [sum(qubit(2 * p + s) for p in range(n_orbitals)) for s in (0, 1)]
    if point_group:
        for bit in range(3):  # PySCF's irrep ids of D2h and its subgroups multiply by XOR
            out.append(sum(qubit(2 * p) | qubit(2 * p + 1) for p, ir in enumerate(orbital_irreps) if ir >> bit & 1))
    return [(g, (g & reference).bit_count() & 1) for g in out if g], reference


def electron_states(n, states, n_electrons):
    """Positions in `states` of those with n_electrons electrons, half of each spin."""
    up = sum(1 << (n - 1 - q) for q in range(0, n, 2))
    return [i for i, b in enumerate(states)
            if (b & up).bit_count() == n_electrons // 2 and (b & ~up).bit_count() == n_electrons // 2]


# --- Molecules (PySCF and OpenFermion) ---

def linear(*atoms):
    return [(name, (0.0, 0.0, z)) for name, z in atoms]


def water(r, angle=104.52):
    a = math.radians(angle / 2)
    return [("O", (0.0, 0.0, 0.0)), ("H", (0.0, r * math.sin(a), r * math.cos(a))),
            ("H", (0.0, -r * math.sin(a), r * math.cos(a)))]


# Stretched N2 has more than one RHF solution. PySCF's default run fills the pi_x and pi_y bonding orbitals and is
# a saddle point of the energy. Filling pi_x and pi_x* is 179 mHa lower and keeps D2h; it is stable among the
# solutions that keep D2h. The lowest solution found, 17 mHa below that, breaks D2h and is not used.
N2_OCCUPATION = {"Ag": 6, "B1u": 4, "B3u": 2, "B2g": 2, "B2u": 0, "B3g": 0}

# name: (atoms, point group, active orbitals, active electrons[, RHF electrons for each irrep])
MOLECULES = {
    "n2-2.0A-6e6o": (linear(("N", 0.0), ("N", 2.0)), "D2h", [4, 5, 6, 7, 8, 9], 6, N2_OCCUPATION),
    "h2o-1.9A-8e6o": (water(1.9), "C2v", [1, 2, 3, 4, 5, 6], 8),
    "beh2-2.0A-4e5o": (linear(("H", -2.0), ("Be", 0.0), ("H", 2.0)), "D2h", [1, 2, 3, 4, 5], 4),
}
LIH = linear(("Li", 0.0), ("H", 1.595))
BEH2 = MOLECULES["beh2-2.0A-4e5o"][0]
# Growing active spaces of one molecule. A degenerate pi pair (orbitals 3 and 4 of LiH, 4 and 5 of BeH2) is taken
# whole or left out. So LiH's sets are not all nested, and BeH2's are. A member past 10 qubits is taken with its
# spin parities removed.
FAMILIES = {
    "lih-2e": [(LIH, "C2v", [1, 2], 2), (LIH, "C2v", [1, 2, 5], 2), (LIH, "C2v", [1, 2, 3, 4], 2),
               (LIH, "C2v", [1, 2, 3, 4, 5], 2)],
    "beh2-4e": [(BEH2, "D2h", [1, 2, 3], 4), (BEH2, "D2h", [1, 2, 3, 6], 4), (BEH2, "D2h", [1, 2, 3, 4, 5, 6], 4)],
}


def molecular_terms(atoms, group, active, n_electrons, occupation=None):
    """(Jordan-Wigner terms, irrep id of each active orbital, CASCI energy). As make_hamiltonians.py."""
    import openfermion as of
    from pyscf import ao2mo, gto, mcscf, scf

    mol = gto.M(atom=atoms, basis="sto-3g", symmetry=group, verbose=0)
    mf = scf.RHF(mol)
    mf.conv_tol = 1e-12
    if occupation:
        mf.irrep_nelec = occupation
    mf.kernel()
    if not mf.converged:
        raise RuntimeError("RHF did not converge")
    C = mf.mo_coeff
    irreps = [int(i) for i in scf.hf_symm.get_orbsym(mol, C)]
    n_core = mol.nelectron // 2 - n_electrons // 2
    core = list(range(n_core))
    if set(core) & set(active):
        raise RuntimeError("an active orbital is in the core")
    hcore = C.T @ mf.get_hcore() @ C
    eri = ao2mo.restore(1, ao2mo.kernel(mol, C), C.shape[1])
    e_core = mol.energy_nuc() + sum(2 * hcore[c, c] for c in core)
    e_core += sum(2 * eri[c, c, d, d] - eri[c, d, d, c] for c in core for d in core)
    h1 = hcore.copy()
    for c in core:
        h1 += 2.0 * eri[:, :, c, c] - eri[:, c, c, :]
    h1 = h1[np.ix_(active, active)]
    g = eri[np.ix_(active, active, active, active)]
    one, two = of.chem.molecular_data.spinorb_from_spatial(h1, np.asarray(g.transpose(0, 2, 3, 1), order="C"))
    op = of.jordan_wigner(of.InteractionOperator(e_core, one, 0.5 * two))
    n = 2 * len(active)
    terms = {}
    for term, coeff in op.terms.items():
        if abs(coeff.imag) > 1e-10:
            raise RuntimeError(f"complex coefficient on {term}")
        chars = ["I"] * n
        for q, p in term:
            chars[q] = p
        key = "".join(chars)
        terms[key] = terms.get(key, 0.0) + float(coeff.real)
    cas = mcscf.CASCI(mf, len(active), n_electrons)
    cas.fcisolver.conv_tol = 1e-12
    cas.fix_spin_(ss=0)
    energy = float(cas.kernel(cas.sort_mo([i + 1 for i in active], base=1))[0])
    return (sorted((p, c) for p, c in terms.items() if abs(c) >= TRUNCATION),
            [irreps[i] for i in active], energy)


# --- Diagonalising a commuting set with a Clifford ---

def _conjugate(rows, gate):
    """Apply one Clifford to Paulis [x, z, sign bit], as P -> G P G^dag, with qubits as bit indices."""
    name, *qs = gate
    if name == "CZ":
        for g in (["H", qs[1]], ["CNOT", qs[0], qs[1]], ["H", qs[1]]):
            _conjugate(rows, g)
        return
    for r in rows:
        x, z = r[0], r[1]
        a = qs[0]
        xa, za = x >> a & 1, z >> a & 1
        if name == "H":
            r[2] ^= xa & za
            if xa != za:
                r[0], r[1] = x ^ (1 << a), z ^ (1 << a)
        elif name == "S":
            r[2] ^= xa & za
            r[1] ^= xa << a
        else:  # CNOT a b
            b = qs[1]
            xb, zb = x >> b & 1, z >> b & 1
            r[2] ^= xa & zb & (xb ^ za ^ 1)
            r[0] ^= xa << b
            r[1] ^= zb << a


def diagonaliser(paulis):
    """(circuit C, [(Z string, sign)]) with C P C^dag = sign * Z string for every P of a commuting set.

    At most one H for each qubit: each pass clears the X part of one Pauli onto a single pivot.
    """
    n = len(paulis[0])
    rows = [[*masks(p), 0] for p in paulis]
    circuit = []

    def apply(name, *bits):
        _conjugate(rows, [name, *bits])
        circuit.append([name, *(n - 1 - b for b in bits)])

    for row in rows:
        if not row[0]:
            continue
        pivot = row[0].bit_length() - 1
        for q in range(n):
            if q != pivot and row[0] >> q & 1:
                apply("CNOT", pivot, q)
        if row[1] >> pivot & 1:
            apply("S", pivot)
        for q in range(n):
            if q != pivot and row[1] >> q & 1:
                apply("CZ", pivot, q)
        apply("H", pivot)
    if any(r[0] for r in rows):
        raise ValueError("the Paulis do not commute")
    return circuit, [(pauli_string(n, 0, z), -1 if s else 1) for _, z, s in rows]


# --- Product formulas ---

def invariant_blocks(n, terms):
    """The basis states split into the sets a Pauli sum's terms keep among themselves: the cosets of the span of
    their X masks. Each term commutes with every Z-string symmetry, so a product formula has the same blocks."""
    span = independent_generators([(masks(p)[0], 0) for p, _ in terms], n)
    states = np.arange(1 << n)
    representative = states.copy()
    for mask, _, pivot in span:
        representative ^= mask * (representative >> pivot & 1)
    return [states[representative == r] for r in np.unique(representative)]


class Formula:
    """Symmetric formulas of order 2 and 4 over greedy commuting groups, with exact errors, block by block."""

    def __init__(self, n, terms, t, group_order=None):
        self.n, self.t = n, t
        self.terms = [(p, c) for p, c in terms if set(p) != {"I"}]
        self.groups = baselines.commuting_groups(self.terms)
        if group_order is not None:
            if sorted(group_order) != list(range(len(self.groups))):
                raise ValueError("the group order is not a permutation of the groups")
            self.groups = [self.groups[k] for k in group_order]
        self.blocks = []  # for each block: (target, group eigenvectors, eigenvalues, changes of basis)
        for states in invariant_blocks(n, self.terms):
            w, V = np.linalg.eigh(matrix_on(n, self.terms, states))
            eig = [np.linalg.eigh(matrix_on(n, g, states)) for g in self.groups]
            hops = {(a, b): eig[a][1].conj().T @ eig[b][1]
                    for k in range(len(eig) - 1) for a, b in ((k, k + 1), (k + 1, k))}
            self.blocks.append(((V * np.exp(-1j * w * t)) @ V.conj().T, [v for _, v in eig], [e for e, _ in eig], hops))

    @staticmethod
    def _second_order(block, dt):
        """S2(dt), moving between the groups' eigenbases so that each factor costs one product."""
        _, vectors, values, hops = block
        m = len(vectors)
        order = [*range(m), *reversed(range(m - 1))]
        A = vectors[order[0]].conj().T
        previous = order[0]
        for i, k in enumerate(order):
            if k != previous:
                A = hops[k, previous] @ A
            A *= np.exp(-1j * values[k] * (dt if k == m - 1 else dt / 2))[:, None]
            previous = k
        return vectors[previous] @ A

    def error(self, steps, order):
        """The exact phase-invariant error of `steps` steps."""
        dt, p = self.t / steps, baselines.SUZUKI_P
        phases = []
        for block in self.blocks:
            if order == 2:
                step = self._second_order(block, dt)
            else:
                a, b = self._second_order(block, p * dt), self._second_order(block, (1 - 4 * p) * dt)
                aa = a @ a
                step = aa @ b @ aa
            product = block[0].conj().T @ np.linalg.matrix_power(step, steps)
            phases.extend(np.angle(np.linalg.eigvals(product)))
        th = np.sort(phases)
        arc = 2 * math.pi - np.diff(np.r_[th, th[0] + 2 * math.pi]).max()
        return 2 * math.sin(arc / 4)

    def steps(self, order, budgets=(TROTTER_BUDGET, TUNED_BUDGET)):
        """Fewest steps within each budget, assuming the error falls as the steps grow."""
        known = {}

        def err(r):
            if r not in known:
                known[r] = self.error(r, order)
            return known[r]

        out = []
        for budget in budgets:
            lo, hi = 0, 1
            while err(hi) > budget:
                lo = hi
                hi = max(hi + 1, min(4 * hi, math.ceil(hi * (err(hi) / budget) ** (1 / order))))
            while hi - lo > 1:
                mid = (lo + hi) // 2
                lo, hi = (lo, mid) if err(mid) <= budget else (mid, hi)
            out.append(hi)
        return out

    def rotations(self, steps, order):
        return sum(len(self.groups[k]) for k, _ in baselines.suzuki_schedule(len(self.groups), self.t, steps, order))

    def circuit(self, steps, order, style, synth, precision, t=None):
        frames = [diagonaliser([p for p, _ in g]) for g in self.groups] if style == "diagonalised" else None
        layers = [baselines.disjoint_layers(g) for g in self.groups]
        inverse = {"S": "Sdg", "Sdg": "S"}
        gates = []
        for k, dt in baselines.suzuki_schedule(len(self.groups), self.t if t is None else t, steps, order):
            if frames:
                frame, diagonal = frames[k]
                gates.extend(frame)
                for (_, c), (z, sign) in zip(self.groups[k], diagonal):
                    gates.extend(baselines.pauli_gadget(z, 2.0 * sign * c * dt, synth, precision,
                                                        balanced_tree=True))
                gates.extend([inverse.get(g[0], g[0]), *g[1:]] for g in reversed(frame))
            else:
                for layer in layers[k]:
                    for p, c in layer:
                        gates.extend(baselines.pauli_gadget(p, 2.0 * c * dt, synth, precision, balanced_tree=True))
        return baselines.peephole_circuit(self.n, gates)

    def equal_triples(self):
        """For each group, how many disjoint triples of equal |coefficient| it holds: what one full adder
        can share by Hamming-weight phasing. An upper bound, since the three must also be laid on three qubits."""
        out = []
        for g in self.groups:
            sizes = {}
            for _, c in g:
                key = round(abs(c), 9)
                sizes[key] = sizes.get(key, 0) + 1
            out.append(sum(v // 3 for v in sizes.values()))
        return out


def search_order(n, terms, t, steps, *, order=2, rounds=4, seed=0):
    """A group order with a small error at `steps` steps, as (permutation, error): from the greedy order and its
    reverse, move one group or reverse a run while the error falls, then restart from a perturbed best."""
    f = Formula(n, terms, t)
    m = len(f.groups)
    rng = np.random.default_rng(seed)
    base = f.groups
    # The hops between every ordered pair of groups, so that a permutation needs no new eigendecomposition.
    hops = [{(a, b): vectors[a].conj().T @ vectors[b] for a in range(m) for b in range(m) if a != b}
            for _, vectors, _, _ in f.blocks]
    blocks = f.blocks
    known = {}

    def err(perm):
        key = tuple(perm)
        if key not in known:
            f.blocks = [(target, [vectors[k] for k in perm], [values[k] for k in perm],
                         {(i, j): h[perm[i], perm[j]] for i in range(m) for j in (i - 1, i + 1) if 0 <= j < m})
                        for (target, vectors, values, _), h in zip(blocks, hops)]
            f.groups = [base[k] for k in perm]
            known[key] = f.error(steps, order)
        return known[key]

    def moves(perm):
        for i in range(m):
            for j in range(m):
                if i != j:
                    moved = perm[:i] + perm[i + 1:]
                    yield moved[:j] + [perm[i]] + moved[j:]
                if j > i + 1:
                    yield perm[:i] + perm[i:j + 1][::-1] + perm[j + 1:]

    def descend(perm):
        best = err(perm)
        improved = True
        while improved:
            improved = False
            for other in moves(perm):
                if err(other) < best * (1 - 1e-3):
                    perm, best, improved = other, err(other), True
                    break
        return perm, best

    best_perm, best = min((descend(p) for p in (list(range(m)), list(range(m))[::-1])), key=lambda x: x[1])
    for _ in range(rounds):
        perm = list(best_perm)
        for _ in range(3):
            i, j = rng.choice(m, 2, replace=False)
            perm[i], perm[j] = perm[j], perm[i]
        perm, value = descend(perm)
        if value < best:
            best_perm, best = perm, value
    return [int(k) for k in best_perm], best


def check(n, terms, t, gates, ancillas=0):
    """The trusted verifier's receipt for the circuit, with caps that do not bind."""
    task = {"id": "spike", "track": "molecular-evolution", "system_qubits": n, "target_qubits": n,
            "controlled": False, "t": t, "epsilon": EPSILON, "terms": [[p, c] for p, c in terms],
            "max_ancillas": ancillas, "max_gates": 10 ** 9, "max_dense_ops": 10 ** 9}
    circuit = {"submission_id": "spike", "task_id": "spike", "n_qubits": n + ancillas, "gates": gates}
    start = time.perf_counter()
    receipt = verify.verify_circuit(circuit, task=task)
    return receipt, time.perf_counter() - start


class Synth(baselines.GridSynth):
    """GridSynth that reuses a word for the opposite angle, reversed and daggered."""

    def synthesize_rz(self, theta, precision):
        if math.remainder(theta, 2 * math.pi) >= 0:
            return super().synthesize_rz(theta, precision)
        dagger = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T"}
        return tuple(dagger.get(g, g) for g in reversed(super().synthesize_rz(-theta, precision)))


class Placeholder:
    """Stands for a synthesised rotation when only the circuit's shape is counted: an H between two T. Like a
    real word it keeps an H in its run, so it makes the same dense op, and a basis-change H next to it does not
    cancel. Keeps the angles, to count the words and to sample real ones from."""

    def __init__(self):
        self.angles = []

    def synthesize_rz(self, theta, precision):
        k = round(theta / (math.pi / 4))
        if abs(theta - k * math.pi / 4) < 1e-13:
            return baselines.GridSynth.EXACT[k % 8]
        self.angles.append(abs(theta))
        return ("T", "H", "T")


def circuit_counts(f, steps, order, style, synth, precision, samples=6):
    """T-count, gates and dense ops at `steps` steps.

    Every step after the first adds the same gates, so three short circuits give the counts of any number
    of them. Dense ops are exact; T-count and gates take the mean of `samples` real words for every rotation.
    """
    shape = Placeholder()
    measured = {}
    for r in sorted({min(steps, k) for k in (1, 2, 3)}):
        # A formula of r steps at time t r / steps has this one's angles.
        before = len(shape.angles)
        part = f.circuit(r, order, style, shape, precision, t=f.t * r / steps)
        parsed = [(g[0], tuple(g[1:])) for g in part]
        measured[r] = {"rotation_words": len(shape.angles) - before, "gates": len(part),
                       "dense_ops": verify.count_dense_ops(f.n, parsed)}
    if steps <= 3:
        counts = measured[steps]
    else:
        counts = {k: measured[3][k] + (steps - 3) * (measured[3][k] - measured[2][k]) for k in measured[1]}
    angles = sorted(set(shape.angles))
    words = [synth.synthesize_rz(a, precision) for a in angles[::max(1, len(angles) // samples)][:samples]]
    per_word = sum(sum(g in ("T", "Tdg") for g in w) for w in words) / len(words)
    length = sum(len(w) for w in words) / len(words)
    n_words = counts.pop("rotation_words")
    return {"t_count": round(n_words * per_word), "gates": round(counts["gates"] + n_words * (length - 3)),
            "dense_ops": counts["dense_ops"]}


def cost(n, terms, t, style, order, *, run_verifier=True, max_verified_gates=400_000, formula=None):
    """Steps, rotations, T-count, dense ops and, if asked, the verifier's verdict for one formula."""
    f = formula or Formula(n, terms, t)
    steps, tuned_steps = f.steps(order)
    rotations = f.rotations(steps, order)
    precision = TROTTER_BUDGET / (1.7 * math.sqrt(rotations))  # the rule fitted in rotation_track.py
    synth = Synth()
    counts = circuit_counts(f, steps, order, style, synth, precision)
    row = {"style": style, "order": order, "groups": len(f.groups), "steps": steps, "steps_at_9e-4": tuned_steps,
           "rotations": rotations, **counts}
    row["dense_ops_at_9e-4"] = round(row["dense_ops"] * tuned_steps / steps)
    triples = f.equal_triples()
    shared = sum(triples[k] for k, _ in baselines.suzuki_schedule(len(f.groups), t, steps, order))
    per_rotation = row["t_count"] / max(rotations, 1)
    row["triples_per_formula"] = shared
    row["hw_t_saving_bound"] = round(shared * max(per_rotation - 8, 0))  # a full adder and its undoing cost 8 T
    row["hw_dense_ops_bound"] = row["dense_ops"] + 4 * shared  # two H on the ancilla each way
    if run_verifier and row["gates"] <= max_verified_gates:
        gates = f.circuit(steps, order, style, synth, precision)
        if verify.count_dense_ops(n, [(g[0], tuple(g[1:])) for g in gates]) != row["dense_ops"]:
            raise AssertionError("the extrapolated dense ops differ from the circuit's")
        receipt, seconds = check(n, terms, t, gates)
        if "error" not in receipt:
            raise RuntimeError(receipt["reason"])
        row.update(t_count=receipt["resources"]["t_count"], gates=len(gates),
                   achieved_error=receipt["error"]["achieved_error"], passed=receipt["passed"],
                   t_depth=receipt["resources"]["t_depth"], verify_seconds=round(seconds, 2))
    return row


# --- Candidates ---

def spectrum(n, terms, sectors):
    """All eigenvalues, one symmetry sector (a list of basis states) at a time."""
    return np.sort(np.concatenate([np.linalg.eigvalsh(matrix_on(n, terms, s)) for s in sectors]))


def describe(atoms, group, active, n_electrons, occupation=None):
    """The Hamiltonian before and after tapering, with its energies. Returns (record, {label: (n, terms)})."""
    terms, irreps, casci = molecular_terms(atoms, group, active, n_electrons, occupation)
    n = 2 * len(active)
    everything, reference = symmetries(len(active), irreps, n_electrons)
    variants = {"untapered": (n, terms, list(range(1 << n)))}
    for label, generators in (("spin-tapered", symmetries(len(active), irreps, n_electrons, False)[0]),
                              ("fully-tapered", everything)):
        tapered, states = taper(n, terms, generators)
        variants[label] = (n - len(independent_generators(generators, n)), tapered, states)

    sector = variants["fully-tapered"][2]
    fci_states = [sector[i] for i in electron_states(n, sector, n_electrons)]
    e_fci = float(np.linalg.eigvalsh(matrix_on(n, terms, fci_states))[0])
    e_hf = sum(c * (-1) ** (masks(p)[1] & reference).bit_count() for p, c in terms if not masks(p)[0])

    record = {"qubits": n, "active": active, "active_electrons": n_electrons, "irreps": irreps,
              "casci_singlet": casci, "hf": e_hf, "fci_in_sector": e_fci,
              "correlation_mHa": round(1000 * (e_fci - e_hf), 3), "variants": {}}
    if abs(e_fci - casci) > 1e-6:
        record["warning"] = f"the reference's sector does not hold the singlet ground state ({e_fci} != {casci})"
    for label, (m, v_terms, states) in variants.items():
        if label == "untapered":
            # Block diagonal over the joint sectors of all the symmetries.
            blocks = {}
            for b in states:
                blocks.setdefault(tuple((b & g).bit_count() & 1 for g, _ in everything), []).append(b)
            ev = spectrum(n, terms, blocks.values())
        else:
            ev = np.linalg.eigvalsh(matrix_on(m, v_terms, np.arange(1 << m)))
            restricted = np.linalg.eigvalsh(matrix_on(n, terms, states))
            if np.abs(ev - restricted).max() > 1e-8:
                raise RuntimeError(f"{label}: tapered spectrum differs from the untapered sector")
        spread = float(ev[-1] - ev[0])
        record["variants"][label] = {"qubits": m, "terms": len(v_terms), "spread": spread,
                                     "t": float(f"{math.pi / spread:.2g}"),
                                     "lambda1": sum(abs(c) for p, c in v_terms if set(p) != {"I"})}
    return record, {k: (v[0], v[1]) for k, v in variants.items()}


def survey(name, spec, *, run_verifier):
    record, variants = describe(*spec)
    print(f"\n{name}: irreps {record['irreps']}, correlation {record['correlation_mHa']} mHa"
          + (f"  WARNING {record['warning']}" if "warning" in record else ""), flush=True)
    for label, v in record["variants"].items():
        print(f"  {label:14s} {v['qubits']:2d} qubits, {v['terms']:4d} terms, spread {v['spread']:.3f} Ha, "
              f"t = {v['t']}", flush=True)
    seen = set()
    for label, (n, terms) in variants.items():
        if not 8 <= n <= 10 and not (label == "fully-tapered" and n < 8):
            continue
        if (n, len(terms)) in seen:
            continue
        seen.add((n, len(terms)))
        t = record["variants"][label]["t"]
        formula = Formula(n, terms, t)
        rows = record["variants"][label]["formulas"] = []
        for style in ("grouped", "diagonalised"):
            for order in (2, 4):
                rows.append(cost(n, terms, t, style, order, formula=formula,
                                 run_verifier=run_verifier and style == "diagonalised" and order == 2))
                print(f"    {label} {json.dumps(rows[-1])}", flush=True)
    for style, steps, ancillas in ORDERED.get(name, ()):
        v = record["variants"]["spin-tapered"]
        n, terms = variants["spin-tapered"]
        v.setdefault("ordered", []).append(ordered(n, terms, v["t"], style, steps, ancillas,
                                                   run_verifier=run_verifier))
        print(f"    ordered {json.dumps(v['ordered'][-1])}", flush=True)
    return record


def ordered(n, terms, t, style, steps, ancillas, *, run_verifier=True):
    """One second-order circuit of `steps` steps with a searched group order, and the verifier's verdict.
    The ancillas are declared and left idle: they buy the task's smaller dense-op cap, nothing else."""
    group_order, trotter = search_order(n, terms, t, steps)
    f = Formula(n, terms, t, group_order)
    rotations = f.rotations(steps, 2)
    # What the formula leaves of epsilon, shared by the rotations (rotation_track.py's rule). The rule can fall
    # short when little is left, so the precision is tightened until the circuit passes.
    precision = max(EPSILON - trotter, 1e-4) / (1.7 * math.sqrt(rotations))
    synth = Synth()
    row = {"style": style, "order": 2, "steps": steps, "ancillas": ancillas, "group_order": group_order,
           "trotter_error": trotter, "rotations": rotations,
           **circuit_counts(f, steps, 2, style, synth, precision)}
    if run_verifier and trotter < EPSILON:
        for _ in range(3):
            gates = f.circuit(steps, 2, style, synth, precision)
            receipt, seconds = check(n, terms, t, gates, ancillas)
            if "error" not in receipt:
                raise RuntimeError(receipt["reason"])
            row.update(t_count=receipt["resources"]["t_count"], gates=len(gates),
                       dense_ops=verify.count_dense_ops(n + ancillas, [(g[0], tuple(g[1:])) for g in gates]),
                       achieved_error=receipt["error"]["achieved_error"], passed=receipt["passed"],
                       t_depth=receipt["resources"]["t_depth"], precision=precision,
                       verify_seconds=round(seconds, 2))
            if receipt["passed"]:
                break
            precision /= 4
    return row


# name: (style, steps, declared ancillas) of the circuits built with a searched group order.
ORDERED = {"n2-2.0A-6e6o": (("grouped", 4, 0), ("diagonalised", 3, 1))}


def survey_family(name, members):
    """Every member at the one t of the largest: untapered, or with spin parities removed past 10 qubits."""
    described = [describe(*m) for m in members]
    label_of = lambda record: "untapered" if record["qubits"] <= 10 else "spin-tapered"  # noqa: E731
    out = {"t": described[-1][0]["variants"][label_of(described[-1][0])]["t"], "members": []}
    print(f"\nfamily {name} at t = {out['t']}", flush=True)
    for record, variants in described:
        label = label_of(record)
        n, terms = variants[label]
        if n <= 10:
            own = record["variants"][label]
            print(f"  {n:2d}q {label} {len(terms):4d} terms, correlation {record['correlation_mHa']} mHa, spread "
                  f"{own['spread']:.3f}, own t {own['t']}", flush=True)
            formula = Formula(n, terms, out["t"])
            own["at_family_t"] = []
            for order in (2, 4):
                own["at_family_t"].append(cost(n, terms, out["t"], "diagonalised", order, run_verifier=False,
                                               formula=formula))
                print(f"      {json.dumps(own['at_family_t'][-1])}", flush=True)
        out["members"].append(record)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", default="", help="only candidates and families whose name contains this text")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "build" / "molecular_candidates.json"))
    args = ap.parse_args(argv)
    results = {"candidates": {}, "families": {}}
    path = pathlib.Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    for name, spec in MOLECULES.items():
        if args.only in name:
            results["candidates"][name] = survey(name, spec, run_verifier=not args.no_verify)
            path.write_text(json.dumps(results, indent=1) + "\n")
    for name, members in FAMILIES.items():
        if args.only in f"family-{name}":
            results["families"][name] = survey_family(name, members)
            path.write_text(json.dumps(results, indent=1) + "\n")


if __name__ == "__main__":
    main()
