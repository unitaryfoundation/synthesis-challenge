"""Pinned Clifford+T baselines for the Synthesis Challenge.

Second-order (symmetric) Trotter with Ross-Selinger rotation synthesis
(gridsynth, via pygridsynth), in three variants:

  trotter2-gridsynth          term-ordered: terms in task-file order
  trotter2-gridsynth-grouped  commuting-group: terms partitioned greedily into
                              mutually commuting groups, groups in a fixed order,
                              and each group scheduled as qubit-disjoint layers
                              with balanced CNOT trees (lower T-depth)
  trotter2-gridsynth-fanout   controlled tasks only: the grouped variant with the
                              control fanned out onto clean ancillas so that
                              controlled gadgets in one layer run in parallel,
                              then uncomputed back to |0>

Each variant is tuned against the pinned verifier. For every Trotter step count
it finds the global per-rotation precision that gives the cheapest circuit with
eps_op + margin <= eps: a bisection on a fixed grid and a log-space refinement
find the loosest passing point, and a scan of looser precisions beyond it
keeps any cheaper point that also passes. Passing is not monotone in the
precision, because gridsynth's output is discrete, so a looser precision can
pass where a tighter one just failed. A point counts as passing only with
headroom: its verified error must be at most MAX_ERROR_OVER_EPSILON (0.98) of
eps, so floating-point differences across platforms cannot flip it. The tuner
keeps the passing (steps, precision) with the lowest T-count, then T-depth. Setting precision from an analytic
bound instead (eps / N per rotation) would leave most of the error budget
unused, and re-tuning the baseline's own precision would then be a significant record.

Each tuned baseline is written as an ordinary submission,
submissions/baseline-<task>-<variant>/, with circuit.txt and a submission.json
that sets "baseline": true and records the recipe (variant, Trotter steps,
rotation precision, pygridsynth version), the achieved eps_op / eps and the
fraction of Hamiltonian terms whose rotations all synthesize to the identity.
The circuit is committed like any submission; --rebuild checks
that the recipe still reproduces it byte for byte.

A family (families in suite.json) gets the Suzuki formulas of order 2 and 4, or on
request an optimised fourth-order formula, of Blanes and Moan ("bm4") or Ostmeyer
("o4"), with each grouping of FAMILY_GROUPINGS, tuned the same way for every member. Only the
number of steps and one shared precision per member depend on its error. The
grouping "bond-blocks" of the Heisenberg chain has a circuit of its own
(build_bond_block_circuit), with words from axis_words.py.

--layered is for one task with many Pauli terms, such as stretched N2 (build_layered_circuit, with the layout of
group_circuits.py): a second-order formula that applies small terms half as often as large ones, with each commuting
group diagonalised and its rotations in parallel layers. It writes a circuit for each ancilla count the task allows.

    python baselines/baselines.py [--task TASK_ID] [--variant NAME]   # tune and write
    python baselines/baselines.py --family FAMILY_ID [--order 4|bm4|o4] [--grouping NAME] [--ancillas N]
    python baselines/baselines.py --layered TASK_ID [--grouping layered|layered-pairs]
    python baselines/baselines.py --mixed TASK_ID [--workers N]       # a task that admits mixtures
    python baselines/baselines.py --rebuild [SUBMISSION_ID ...]       # rebuild and compare

--mixed is for a task with "mixtures": true (a mixed-unitary variant of another task). Its baseline keeps the
formula of the lowest-T baseline of the task it is a variant of, and puts a mixture of gridsynth words
(mixed_words.py) in place of each rotation's word.
"""

import argparse
import json
import math
import pathlib
import re
import time
from importlib.metadata import version

import sys

import mpmath
import numpy as np

HERE = pathlib.Path(__file__).parent.resolve()
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "verify"))
import certified  # noqa: E402
import group_circuits  # noqa: E402
import layout  # noqa: E402
import verify  # noqa: E402
import mixed_words  # noqa: E402
import mixtures  # noqa: E402
from axis_words import AxisWords  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

SUBMISSIONS = ROOT / "submissions"
BASELINE_AUTHOR = "@mathysrennela"
VARIANT_SLUG = {"trotter2-gridsynth": "term-ordered", "trotter2-gridsynth-grouped": "commuting-groups",
                "trotter2-gridsynth-multirate": "multirate", "trotter2-gridsynth-fanout": "ancilla-fanout",
                "trotter2-gridsynth-parity": "parity-ancillas"}
VARIANT_TAGS = {
    "trotter2-gridsynth": ["trotter-product"],
    "trotter2-gridsynth-grouped": ["commuting-groups"],
    "trotter2-gridsynth-multirate": ["commuting-groups", "multirate"],
    "trotter2-gridsynth-fanout": ["commuting-groups", "control-fanout"],
    "trotter2-gridsynth-parity": ["commuting-groups", "parity-ancillas"],
}

INV_1Q = {"H": "H", "X": "X", "Y": "Y", "Z": "Z", "S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T"}

# Global per-rotation precision grid, loosest first: 4 points per decade. The
# bisection on this grid is followed by REFINE_STEPS of log-space bisection
# between the loosest passing grid point and its failing neighbour, so the
# tuned precision is within about 0.2% of the loosest passing value. One grid
# step is worth about 5% of T-count, the size of the significance bar, so the grid
# alone would leave re-tuning headroom.
PRECISION_GRID = tuple(10.0 ** (-k / 4.0) for k in range(8, 37))  # 1e-2 .. 1e-9
REFINE_STEPS = 7
# Looser precisions tried beyond the refined one, as multiples of it. A point
# that passes and is cheaper replaces it.
LOOSER_SCAN = (1.1, 1.2, 1.3, 1.45, 1.6, 1.8, 2.0, 2.4, 3.0)
MAX_STEPS = 24
# A tuned baseline must pass with room to spare: its verified error is at most
# this fraction of epsilon, so the last digits of a platform's floating point
# cannot move it across the threshold. Recorded in every recipe.
MAX_ERROR_OVER_EPSILON = 0.98
VARIANTS = ("trotter2-gridsynth", "trotter2-gridsynth-grouped", "trotter2-gridsynth-multirate",
            "trotter2-gridsynth-fanout", "trotter2-gridsynth-parity")
# Multirate variant: terms with |c| <= theta * max|c| are applied once, at the
# centre of the symmetric sequence, instead of at every step. theta is tuned
# over this grid.
SMALL_TERM_GRID = (0.01, 0.03, 0.1)
# Tolerance for treating the single-qubit part of H as conserved.
COMMUTATOR_TOL = 1e-9


def applies_to(variant: str, task: dict) -> bool:
    """Whether a variant is built for a task: fan-out needs a control, parity ancillas an uncontrolled task."""
    if variant == "trotter2-gridsynth-fanout":
        return task["controlled"] and task["max_ancillas"] > 0
    if variant == "trotter2-gridsynth-parity":
        return not task["controlled"] and task["max_ancillas"] > 1
    return True


def simplify_1q(seq):
    """Exact local Clifford+T peephole cancellation on a single qubit."""
    out = []
    for g in seq:
        out.append(g)
        while len(out) >= 2:
            a, b = out[-2], out[-1]
            if INV_1Q.get(a) == b:
                out.pop(); out.pop()
            elif a == b and a in ("T", "Tdg"):
                out.pop(); out[-1] = "S" if a == "T" else "Sdg"
            elif a == b and a in ("S", "Sdg"):
                out.pop(); out[-1] = "Z"
            elif (a, b) in (("S", "Z"), ("Z", "S")):
                out.pop(); out[-1] = "Sdg"
            elif (a, b) in (("Sdg", "Z"), ("Z", "Sdg")):
                out.pop(); out[-1] = "S"
            else:
                break
    return tuple(out)


class GridSynth:
    """Rz(theta) = diag(e^{-i theta/2}, e^{i theta/2}) -> Clifford+T, up to global phase.

    Wraps pygridsynth (Ross-Selinger). Returns gate names in time order. Angles
    that are exact multiples of pi/4 use the exact table.
    """

    EXACT = {0: (), 1: ("T",), 2: ("S",), 3: ("S", "T"), 4: ("Z",), 5: ("Z", "T"), 6: ("Sdg",), 7: ("Tdg",)}

    def __init__(self):
        self._cache = {}
        self.calls = 0

    def synthesize_rz(self, theta: float, precision: float):
        th = (theta + math.pi) % (2.0 * math.pi) - math.pi
        key = (round(th, 13), precision)
        if key in self._cache:
            return self._cache[key]
        k = round(th / (math.pi / 4.0))
        if abs(th - k * math.pi / 4.0) < 1e-13:
            seq = self.EXACT[k % 8]
        else:
            from pygridsynth.gridsynth import gridsynth_gates
            self.calls += 1
            word = gridsynth_gates(theta=mpmath.mpf(th), epsilon=mpmath.mpf(precision))
            # The word is an operator product, leftmost gate applied last; W is a
            # global phase and is dropped.
            seq = simplify_1q(tuple(c for c in reversed(word) if c != "W"))
        self._cache[key] = seq
        return seq


class ExactRz:
    """The same interface over Clifford+Rz: an exact rotation, or a Clifford at a multiple of pi/2.

    A rotation is the pair ("RZ", angle); build_suzuki_circuit writes it as the
    gate ["RZ", q, angle]. The precision is ignored.
    """

    EXACT = {0: (), 1: ("S",), 2: ("Z",), 3: ("Sdg",)}

    def synthesize_rz(self, theta: float, precision=None):
        th = math.remainder(theta, 2.0 * math.pi)  # a shift by 2 pi is a global phase
        k = round(th / (math.pi / 2.0))
        if abs(math.remainder(th, math.pi / 2.0)) <= verify.CLIFFORD_ANGLE_TOL:
            return self.EXACT[k % 4]
        return (("RZ", th),)


# --- Pauli-gadget compilation ---

def _basis_in(pauli: str, q: int):
    if pauli == "X":
        return [["H", q]]
    if pauli == "Y":
        return [["Sdg", q], ["H", q]]
    return []


def _basis_out(pauli: str, q: int):
    if pauli == "X":
        return [["H", q]]
    if pauli == "Y":
        return [["H", q], ["S", q]]
    return []


def pauli_gadget(pstr: str, angle: float, synth, precision: float, *, offset: int = 0,
                 controlled: bool = False, ctrl_qubit: int = 0, balanced_tree: bool = False,
                 stats=None):
    """Compile exp(-i angle/2 P), or its controlled version on `ctrl_qubit`.

    `offset` shifts system qubit i to circuit qubit i + offset. `stats`, if
    given, counts rotations and identity rotations, and records in
    stats["terms_with_gates"] each Pauli string with a non-empty rotation.
    """
    support = [(i + offset, ch) for i, ch in enumerate(pstr) if ch != "I"]

    def rz(theta, q):
        seq = synth.synthesize_rz(theta, precision)
        if stats is not None:
            stats["rotations"] += 1
            stats["identity_rotations"] += int(len(seq) == 0)
            if seq:
                stats["terms_with_gates"].add(pstr)
        return [[g, q] for g in seq]

    if not support:
        return rz(angle, ctrl_qubit) if controlled and abs(angle) > 1e-15 else []

    gates = []
    for q, ch in support:
        gates.extend(_basis_in(ch, q))
    qs = [q for q, _ in support]
    cnots = []
    if balanced_tree and len(qs) >= 3:
        active = list(qs)
        while len(active) > 1:
            nxt = []
            for i in range(0, len(active) - 1, 2):
                cnots.append(["CNOT", active[i], active[i + 1]])
                nxt.append(active[i + 1])
            if len(active) % 2 == 1:
                nxt.append(active[-1])
            active = nxt
        pivot = active[0]
    else:
        for i in range(len(qs) - 1):
            cnots.append(["CNOT", qs[i], qs[i + 1]])
        pivot = qs[-1]
    gates.extend(cnots)
    if not controlled:
        gates.extend(rz(angle, pivot))
    else:
        gates.extend(rz(0.5 * angle, pivot))
        gates.append(["CNOT", ctrl_qubit, pivot])
        gates.extend(rz(-0.5 * angle, pivot))
        gates.append(["CNOT", ctrl_qubit, pivot])
    gates.extend(reversed(cnots))
    for q, ch in support:
        gates.extend(_basis_out(ch, q))
    return gates


def peephole_circuit(n_qubits: int, gates):
    """Cancel adjacent identical 2q gates and simplify 1q Clifford+T runs."""
    changed = True
    cur = list(gates)
    while changed:
        changed = False
        out = []
        buf = [[] for _ in range(n_qubits)]
        last = [None] * n_qubits  # index in `out` of the last gate on each qubit

        def flush(q):
            nonlocal changed
            if buf[q]:
                raw = tuple(buf[q])
                simp = simplify_1q(raw)
                if len(simp) < len(raw):
                    changed = True
                for g in simp:
                    out.append([g, q])
                    last[q] = len(out) - 1
                buf[q].clear()

        for g in cur:
            if len(g) == 2:
                buf[g[1]].append(g[0])
                continue
            q0, q1 = g[1], g[2]
            flush(q0); flush(q1)
            i0 = last[q0]
            if i0 is not None and i0 == last[q1] and out[i0] == g:
                # Nothing touched q0 or q1 since the same gate: CNOT and CZ are self-inverse.
                out[i0] = None
                changed = True
                last[q0] = last[q1] = None  # unknown; stay conservative until the next pass
            else:
                out.append(g)
                last[q0] = last[q1] = len(out) - 1
        for q in range(n_qubits):
            flush(q)
        cur = [x for x in out if x is not None]
    return cur


def _commute(p1: str, p2: str) -> bool:
    return sum(1 for a, b in zip(p1, p2) if a != "I" and b != "I" and a != b) % 2 == 0


def _disjoint(p1: str, p2: str) -> bool:
    return all(a == "I" or b == "I" for a, b in zip(p1, p2))


def commuting_groups(terms):
    """Greedy partition, in task-file order, into mutually commuting groups."""
    groups = []
    for term in terms:
        for g in groups:
            if all(_commute(term[0], o[0]) for o in g):
                g.append(term)
                break
        else:
            groups.append([term])
    return groups


def disjoint_layers(terms):
    """Partition terms into layers of mutually qubit-disjoint terms."""
    remaining, layers = list(terms), []
    while remaining:
        layer, nxt = [], []
        for term in remaining:
            (layer if all(_disjoint(term[0], o[0]) for o in layer) else nxt).append(term)
        layers.append(layer)
        remaining = nxt
    return layers


def conserved_single_qubit_terms(task: dict):
    """The task's single-qubit terms, if their sum commutes with the rest of H; else [].

    Such a sum is a conserved quantity (for Hubbard, the number operator), so
    e^{-iHt} = e^{-iSt} e^{-i(H-S)t} exactly and S is applied once, not every step.
    The terms are applied one after another, which equals e^{-iSt} only if they
    also commute with each other, so they must act on distinct qubits or carry
    the same Pauli letter on a shared one.
    """
    terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}]
    singles = [(p, c) for p, c in terms if sum(ch != "I" for ch in p) == 1]
    rest = [(p, c) for p, c in terms if sum(ch != "I" for ch in p) != 1]
    if not singles or not rest:
        return []
    if not all(_commute(a, b) for i, (a, _) in enumerate(singles) for b, _ in singles[i + 1:]):
        return []
    n = task["system_qubits"]
    S, R = hamiltonian_matrix(n, singles), hamiltonian_matrix(n, rest)
    return singles if np.linalg.norm(S @ R - R @ S, ord=2) < COMMUTATOR_TOL else []


def _qubitwise_commute(p1: str, p2: str) -> bool:
    return all(a == "I" or b == "I" or a == b for a, b in zip(p1, p2))


def parity_chunks(terms, k: int):
    """Greedy partition of commuting terms into qubit-wise-commuting chunks of at most k terms."""
    chunks = []
    for term in terms:
        for ch in chunks:
            if len(ch) < k and all(_qubitwise_commute(term[0], o[0]) for o in ch):
                ch.append(term)
                break
        else:
            chunks.append([term])
    return chunks


def parity_chunk_gadget(chunk, mult, synth, precision, ancillas, *, offset=0, stats=None):
    """Rotate qubit-wise-commuting terms in parallel: each term's parity goes to its own ancilla.

    Each ancilla starts and ends in |0>. With one basis change per qubit shared
    by the whole chunk, exp(-i c mult/2 P_j) for every j costs one rotation
    depth instead of one per term.
    """
    if len(chunk) == 1:
        p, c = chunk[0]
        return pauli_gadget(p, c * mult, synth, precision, offset=offset, balanced_tree=True, stats=stats)
    letters = {}
    for p, _ in chunk:
        for i, ch in enumerate(p):
            if ch != "I":
                letters[i + offset] = ch
    gates = []
    for q, ch in sorted(letters.items()):
        gates.extend(_basis_in(ch, q))
    cnots = []
    for (p, _), a in zip(chunk, ancillas):
        cnots.extend(["CNOT", i + offset, a] for i, ch in enumerate(p) if ch != "I")
    gates.extend(cnots)
    for (p, c), a in zip(chunk, ancillas):
        seq = synth.synthesize_rz(c * mult, precision)
        if stats is not None:
            stats["rotations"] += 1
            stats["identity_rotations"] += int(len(seq) == 0)
            if seq:
                stats["terms_with_gates"].add(p)
        gates.extend([g, a] for g in seq)
    gates.extend(reversed(cnots))
    for q, ch in sorted(letters.items()):
        gates.extend(_basis_out(ch, q))
    return gates


def build_trotter_circuit(task: dict, synth, *, steps: int, precision: float, variant: str,
                          small_term_threshold=None, submission_id: str = "baseline", stats=None):
    """Second-order Trotter circuit for one baseline variant.

    Every variant applies conserved single-qubit terms once (see
    conserved_single_qubit_terms). The multirate variant applies the terms with
    |c| <= small_term_threshold * max|c| once, at the centre of the symmetric
    sequence; the parity variant rotates qubit-wise-commuting terms of a group
    in parallel through parity ancillas.
    """
    if (variant == "trotter2-gridsynth-multirate") != (small_term_threshold is not None):
        raise ValueError("small_term_threshold is set for the multirate variant and only for it")
    terms = [(p, float(c)) for p, c in task["terms"]]
    id_coeff = sum(c for p, c in terms if set(p) == {"I"})
    conserved = conserved_single_qubit_terms(task)
    conserved_set = {p for p, _ in conserved}
    non_id = [(p, c) for p, c in terms if set(p) != {"I"} and p not in conserved_set]
    small = []
    if small_term_threshold is not None:
        cut = small_term_threshold * max(abs(c) for _, c in non_id)
        small = [(p, c) for p, c in non_id if abs(c) <= cut]
        non_id = [(p, c) for p, c in non_id if abs(c) > cut]
    controlled = task["controlled"]
    offset = 1 if controlled else 0
    n_tgt = task["target_qubits"]
    fanout = min(3, task["max_ancillas"]) if variant == "trotter2-gridsynth-fanout" else 0
    parity = task["max_ancillas"] if variant == "trotter2-gridsynth-parity" else 0
    if parity and controlled:
        raise ValueError("the parity variant is for uncontrolled tasks")
    n_qubits = n_tgt + fanout + parity
    grouped = variant != "trotter2-gridsynth"
    gates = []
    kw = dict(offset=offset, controlled=controlled, balanced_tree=grouped, stats=stats)

    # Identity term: on a controlled task it is a relative phase on the control,
    # ctrl-e^{-i c t} = Rz(-c t) up to global phase. Uncontrolled, it is global.
    if controlled and abs(id_coeff) > 0:
        gates.extend(pauli_gadget("I" * task["system_qubits"], -id_coeff * task["t"], synth,
                                  precision, **kw))

    # Conserved single-qubit terms, once and exactly: e^{-i c t P} is angle 2 c t.
    for p, c in conserved:
        gates.extend(pauli_gadget(p, 2.0 * c * float(task["t"]), synth, precision, ctrl_qubit=0, **kw))

    ctrl_pool = [0] + list(range(n_tgt, n_tgt + fanout))
    gates.extend(["CNOT", 0, a] for a in range(n_tgt, n_tgt + fanout))
    parity_ancillas = list(range(n_tgt, n_tgt + parity))

    dt = float(task["t"]) / steps
    if grouped:
        groups = commuting_groups(non_id)
        if parity:
            layers = [parity_chunks(g, parity) for g in groups]
        else:
            layers = [disjoint_layers(g) for g in groups]
        # Each step sweeps the groups forward then back. The last group's two
        # halves meet inside a step and the first group's meet across steps;
        # every term of a group commutes with the rest of it, so two adjacent
        # halves are exactly that group at twice the angle, as in the
        # term-ordered branch below.
        sweep = list(range(len(groups))) + list(reversed(range(len(groups))))
        order = [gi for _ in range(steps) for gi in sweep]
        if small:
            # The centre of the symmetric sequence: small terms go there once,
            # forward then back, so the whole sequence stays symmetric.
            mid = len(order) // 2
            order = order[:mid] + ["small"] + order[mid:]
        seq = []
        for gi in order:
            if seq and seq[-1][0] == gi and gi != "small":
                seq[-1][1] += dt
            else:
                seq.append([gi, dt])
        for gi, mult in seq:
            if gi == "small":
                half = float(task["t"])
                for p, c in small + list(reversed(small)):
                    gates.extend(pauli_gadget(p, c * half, synth, precision, ctrl_qubit=0, **kw))
                continue
            for layer in layers[gi]:
                if parity:
                    gates.extend(parity_chunk_gadget(layer, mult, synth, precision, parity_ancillas,
                                                     offset=offset, stats=stats))
                    continue
                for k, (p, c) in enumerate(layer):
                    gates.extend(pauli_gadget(p, c * mult, synth, precision,
                                              ctrl_qubit=ctrl_pool[k % len(ctrl_pool)], **kw))
    else:
        seq = []
        for _ in range(steps):
            seq.extend((p, c * dt) for p, c in non_id)
            seq.extend((p, c * dt) for p, c in reversed(non_id))
        merged = []
        for p, ang in seq:  # merge the adjacent halves at step boundaries
            if merged and merged[-1][0] == p:
                merged[-1] = (p, merged[-1][1] + ang)
            else:
                merged.append((p, ang))
        for p, ang in merged:
            gates.extend(pauli_gadget(p, ang, synth, precision, ctrl_qubit=0, **kw))

    gates.extend(["CNOT", 0, a] for a in reversed(range(n_tgt, n_tgt + fanout)))
    gates = peephole_circuit(n_qubits, gates)
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n_qubits, "gates": gates}


# --- product formulas for the families ---

# Suzuki's fourth-order step is five second-order steps of lengths p, p, 1 - 4p, p, p.
SUZUKI_P = 1.0 / (4.0 - 4.0 ** (1.0 / 3.0))

# Names that stand for an optimised fourth-order formula wherever a formula is given by its order: BM4 of Blanes and
# Moan (J. Comput. Appl. Math. 142, 313, 2002) and O4 of Ostmeyer (arXiv:2211.02691). Each is a symmetric splitting
# a_1 b_1 a_2 b_2 ... a_(q+1) of two groups in q cycles, given as (first a, first b, q) with the coefficients
# printed in arXiv:2211.02691. The rest follow from the symmetry, and from a and b each adding up to 1.
BM4, O4 = "bm4", "o4"
# OMF2 is a second-order splitting of two stages, A B A B A with shares a, 1/2, 1 - 2a, 1/2, a of the step, where
# a = 0.1932 is the constant 0.1931833275037836 of Omelyan, Mryglod and Folk (Comput. Phys. Commun. 146, 188, 2002)
# rounded as issue 464 measured it. It is the formula of the honeycomb Hubbard task under an error per site (issue 504).
OMF2 = "omf2"
SPLITTINGS = {
    BM4: ((0.07920369643119569, 0.353172906049774, -0.0420650803577195), (0.209515106613362, -0.143851773179818), 6),
    O4: ((0.09257547473195787, 0.4627160310210738), (0.2540996315529392, -0.1676517240119692), 5),
    OMF2: ((0.1932,), (), 2),
}
SECOND_ORDER_SPLITTINGS = {OMF2}  # the rest are of order 4


def _ramps(formula):
    """An optimised formula as 2 q passes over the groups, forwards and backwards in turn, each for a share of the step.

    Neighbouring passes meet at the same group, so with two groups these are the factors of the splitting.
    With more groups the same passes still give a formula of order 4 (arXiv:2211.02691).
    """
    def complete(x, count):
        if count % 2:
            return [*x, 1.0 - 2.0 * math.fsum(x), *reversed(x)]
        x = [*x, 0.5 - math.fsum(x)]
        return x + x[::-1]
    a, b, cycles = SPLITTINGS[formula]
    ramps, back = [], 0.0
    for x, y in zip(complete(a, cycles + 1), complete(b, cycles)):
        forth = x - back
        back = y - forth
        ramps += [forth, back]
    return ramps


# The six types of disjoint bonds of a kagome lattice of L x L cells (i, j) with sites k = 0, 1, 2, as (k of one end,
# (di, dj) to the cell of the other end, k of the other end), indices mod L: the three bonds of the up triangle in a
# cell, then the down triangles (i, j, 1)-(i + 1, j, 0), (i, j, 2)-(i, j + 1, 0) and (i, j, 1)-(i + 1, j - 1, 2). As in
# suite/generate/build_suite.py (hubbard_kagome), where the open lattice drops the bonds that cross an edge.
KAGOME_BOND_TYPES = ((0, (0, 0), 1), (1, (0, 0), 2), (0, (0, 0), 2), (1, (1, 0), 0), (2, (0, 1), 0), (1, (1, -1), 2))


def kagome_bond_type(a, b, sites):
    """The type, an index into KAGOME_BOND_TYPES, of the bond between sites a and b of a kagome lattice of `sites` sites."""
    size = math.isqrt(sites // 3)
    if 3 * size * size != sites:
        raise ValueError(f"kagome-bond-types grouping needs 3 L^2 sites, not {sites}")

    def cell(s):
        return s // (3 * size), s % (3 * size) // 3, s % 3
    for x, y in ((a, b), (b, a)):
        (i, j, k), (i2, j2, k2) = cell(x), cell(y)
        for t, (ka, (di, dj), kb) in enumerate(KAGOME_BOND_TYPES):
            if (k, k2) == (ka, kb) and ((i2 - i) % size, (j2 - j) % size) == (di % size, dj % size):
                return t
    raise ValueError(f"kagome-bond-types grouping needs the bonds of a kagome lattice, not sites {a} and {b}")


def split_terms(terms, grouping):
    """The terms in mutually commuting groups, by a rule that looks only at the Pauli strings.

    "pauli-type": one group per letter X, Y, Z, single-qubit Z terms with the ZZ
    couplings. "even-odd": the bonds of a spin chain that start on an even site,
    those that start on an odd site, then the single-qubit terms.
    "even-odd-hopping": the same split of the hopping terms of a Hubbard chain
    with two qubits per site, then the on-site terms. "even-odd-ring": "even-odd"
    for a ring of an even number of sites, with the closing bond between the last
    site and site 0 among the odd bonds, since it shares site 0 with bond (0, 1).
    "even-odd-diagonal": the hops of a Jordan-Wigner chain with one qubit per
    site that start on an even qubit, those that start on an odd one, then every
    term made of Z only (the staggered Schwinger model). "hopping-colours": the
    hops of a Hubbard grid with two qubits per site in the four colours of
    disjoint bonds (between columns c and c + 1 for even c, for odd c, then
    between rows r and r + 1 for even r, for odd r), then the on-site terms.
    Its width is the shortest distance in sites of a hop between rows.
    "honeycomb-colours": the hops of a Hubbard model on a brick wall, with the
    same qubits, in its three colours (between columns c and c + 1 of row r for
    even r + c, for odd r + c, then between rows), then the on-site terms.
    "kagome-bond-types": the hops of a Hubbard model on an L x L kagome lattice
    with two qubits per site, sites (i, j, k) numbered row by row as 3 L i + 3 j + k,
    in its six types of disjoint bonds (KAGOME_BOND_TYPES), then the on-site terms.
    """
    hop_sites = [(s[0] // 2, s[-1] // 2) for s in ([q for q, ch in enumerate(p) if ch != "I"] for p, _ in terms)
                 if s and s[0] // 2 != s[-1] // 2] if grouping in ("hopping-colours", "honeycomb-colours") else []
    width = min((j - i for i, j in hop_sites if j - i > 1), default=None)

    def key(p):
        support = [q for q, ch in enumerate(p) if ch != "I"]
        if grouping == "pauli-type":
            letters = {ch for ch in p if ch != "I"}
            if len(letters) != 1:
                raise ValueError(f"pauli-type grouping needs one kind of letter per term, not {p}")
            return "XYZ".index(letters.pop())
        if grouping == "even-odd":
            return 2 if len(support) == 1 else support[0] % 2
        if grouping == "even-odd-ring":
            if len(p) % 2:
                raise ValueError("even-odd-ring grouping needs an even number of sites")
            return 2 if len(support) == 1 else 1 if support == [0, len(p) - 1] else support[0] % 2
        if grouping == "even-odd-hopping":
            return 2 if support[0] // 2 == support[-1] // 2 else (support[0] // 2) % 2
        if grouping == "even-odd-diagonal":
            return 2 if set(p) <= {"I", "Z"} else support[0] % 2
        if grouping == "hopping-colours":
            i, j = support[0] // 2, support[-1] // 2
            if i == j:
                return 4
            if j - i == 1:  # within a row; with no hop between rows, the chain is one row
                return (i % width if width else i) % 2
            if j - i != width:
                raise ValueError(f"hopping-colours grouping needs nearest-neighbour hops on a grid, not {p}")
            return 2 + (i // width) % 2
        if grouping == "kagome-bond-types":
            i, j = support[0] // 2, support[-1] // 2
            return 6 if i == j else kagome_bond_type(i, j, len(p) // 2)
        if grouping == "honeycomb-colours":
            i, j = support[0] // 2, support[-1] // 2
            if i == j:
                return 3
            if width is None or j - i not in (1, width) or (j - i == width and sum(divmod(i, width)) % 2):
                raise ValueError(f"honeycomb-colours grouping needs the hops of a brick wall, not {p}")
            return 2 if j - i == width else sum(divmod(i, width)) % 2
        raise ValueError(f"unknown grouping {grouping!r}")
    groups = [[t for t in terms if key(t[0]) == k] for k in range(7)]
    groups = [g for g in groups if g]
    for g in groups:
        if not all(_commute(a, b) for i, (a, _) in enumerate(g) for b, _ in g[i + 1:]):
            raise ValueError(f"grouping {grouping!r} puts terms that do not commute in one group")
    return groups


def suzuki_schedule(n_groups, t, steps, order):
    """[group, time] for a Suzuki formula of order 2 or 4, or for BM4 or O4, with neighbouring factors of one group merged."""
    dt = t / steps
    if order in SPLITTINGS:
        seq = []
        for j, share in enumerate(_ramps(order) * steps):
            for k in range(n_groups) if j % 2 == 0 else reversed(range(n_groups)):
                if seq and seq[-1][0] == k:
                    seq[-1][1] += share * dt
                else:
                    seq.append([k, share * dt])
        return seq
    if order == 2:
        blocks = [dt]
    elif order == 4:
        blocks = [SUZUKI_P * dt] * 2 + [(1.0 - 4.0 * SUZUKI_P) * dt] + [SUZUKI_P * dt] * 2
    else:
        raise ValueError(f"order must be 2, 4, {BM4!r}, {O4!r} or {OMF2!r}")
    seq = []
    for s in blocks * steps:
        for k in [*range(n_groups), *reversed(range(n_groups))]:
            if seq and seq[-1][0] == k:
                seq[-1][1] += s / 2.0
            else:
                seq.append([k, s / 2.0])
    return seq


def build_suzuki_circuit(task: dict, synth, *, order: int, grouping: str, steps: int, precision=None,
                         submission_id: str = "baseline"):
    """A product formula of order 2 or 4 for an uncontrolled task, over Clifford+T or, with ExactRz, Clifford+Rz.

    Conserved single-qubit terms are applied once, and each group is laid out in
    qubit-disjoint layers. No ancillas are used.
    """
    if task["controlled"]:
        raise ValueError("build_suzuki_circuit is for uncontrolled tasks")
    terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}]
    once = conserved_single_qubit_terms(task)
    done = {p for p, _ in once}
    groups = split_terms([x for x in terms if x[0] not in done], grouping)
    layers = [disjoint_layers(g) for g in groups]
    gates = []
    for p, c in once:
        gates.extend(pauli_gadget(p, 2.0 * c * float(task["t"]), synth, precision))
    for k, dt in suzuki_schedule(len(groups), float(task["t"]), steps, order):
        for layer in layers[k]:
            for p, c in layer:
                gates.extend(pauli_gadget(p, 2.0 * c * dt, synth, precision, balanced_tree=True))
    gates = peephole_circuit(task["target_qubits"], gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": task["target_qubits"], "gates": gates}


def _inverse(gates):
    inv = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T"}
    return [[inv.get(g[0], g[0]), *g[1:]] for g in reversed(gates)]


def _logical_and(a, b, k):
    """|a, b, 0> -> |a, b, a AND b> with 4 T gates (Gidney, arXiv:1709.06648)."""
    return [["H", k], ["T", k], ["CNOT", a, k], ["CNOT", b, k], ["CNOT", k, a], ["CNOT", k, b],
            ["Tdg", a], ["Tdg", b], ["T", k], ["CNOT", k, a], ["CNOT", k, b], ["H", k], ["S", k]]


def _full_adder(a, b, c, k):
    """|a, b, c, 0> -> |a^c, b^c, a^b^c, majority> with 4 T gates."""
    return [["CNOT", c, a], ["CNOT", c, b], *_logical_and(a, b, k), ["CNOT", c, k], ["CNOT", a, c], ["CNOT", b, c]]


def _equal_rotations(rotations, rz, ancillas):
    """Rz by the same angle, up to sign, on distinct qubits, given as (qubit, angle).

    With ancillas, three of them become two: one on the sum bit of a full adder
    and one by twice the angle on its carry (Hamming-weight phasing, arXiv:1902.10673).
    """
    gates = []
    shared = len(rotations) // 3 if ancillas else 0
    for i in range(shared):
        three, k = rotations[3 * i:3 * i + 3], ancillas[i % len(ancillas)]
        x = three[0][1]
        add = [["X", q] for q, angle in three if angle * x < 0] + _full_adder(*(q for q, _ in three), k)
        gates += add + rz(x, three[2][0]) + rz(2.0 * x, k) + _inverse(add)
    for q, angle in rotations[3 * shared:]:
        gates += rz(angle, q)
    return gates


def _bond_layer(group, dt, rz, ancillas):
    """The exchange terms c (XX + YY + ZZ) of disjoint bonds.

    After CNOT and H the three terms are Z_a, Z_b and -Z_a Z_b, which add up to
    1 - 4 |11><11|. So a bond takes three rotations, or one on the AND of a and b.
    """
    gates = []
    bonds = {}
    for p, c in group:
        bonds.setdefault(tuple(q for q, ch in enumerate(p) if ch != "I"), []).append(c)
    for i, ((a, b), cs) in enumerate(sorted(bonds.items())):
        if len(cs) != 3 or len(set(cs)) != 1:
            raise ValueError("a bond needs XX, YY and ZZ with one coefficient")
        x, frame = 2.0 * cs[0] * dt, [["CNOT", a, b], ["H", a]]
        if ancillas:
            k = ancillas[i % len(ancillas)]
            both = _logical_and(a, b, k)
            core = both + rz(2.0 * x, k) + _inverse(both)
        else:
            core = rz(x, a) + rz(x, b) + [["CNOT", a, b]] + rz(-x, b) + [["CNOT", a, b]]
        gates += frame + core + _inverse(frame)
    return gates


def _hopping_layer(group, dt, rz, ancillas):
    """The hopping terms c (XZX + YZY) of both spins on disjoint bonds of a Hubbard chain, two qubits per site.

    One CZ removes the Z of both spins, so their rotations run in parallel.
    """
    frame, rotations = [], []
    coefficient = {(p.index(next(ch for ch in p if ch != "I")), c) for p, c in group}
    first = dict(coefficient)
    if len(first) != len(coefficient) or len(group) != 2 * len(first):
        raise ValueError("a hopping term needs XZX and YZY with one coefficient")
    for a in sorted(q for q in first if q % 2 == 0):
        frame += [["CZ", a + 1, a + 2]]
        for q in (a, a + 1):
            x = 2.0 * first[q] * dt
            frame += [["CNOT", q, q + 2], ["H", q], ["CNOT", q, q + 2]]
            rotations += [(q, x), (q + 2, -x)]
    rotations.sort()
    equal = len({abs(x) for _, x in rotations}) == 1
    return frame + _equal_rotations(rotations, rz, ancillas if equal else ()) + _inverse(frame)


def _diagonal_layer(group, dt, rz, ancillas):
    """Z terms and nearest-neighbour ZZ terms on disjoint supports; equal ones share rotations."""
    frame, rotations = [], []
    for p, c in group:
        support = [q for q, ch in enumerate(p) if ch != "I"]
        if len(support) == 2:
            frame.append(["CNOT", *support])
        rotations.append((support[-1], 2.0 * c * dt))
    equal = len({abs(x) for _, x in rotations}) == 1
    return frame + _equal_rotations(rotations, rz, ancillas if equal else ()) + _inverse(frame)


def build_shared_suzuki_circuit(task: dict, synth, *, order: int, grouping: str, steps: int, ancillas: int,
                                precision=None, submission_id: str = "baseline"):
    """build_suzuki_circuit for the two chain families, with each group's rotations in parallel and shared through ancillas.

    An ancilla holds a logical AND, which costs 8 T gates with its uncomputation and saves
    one or two rotations. With `ancillas` 0 only the layout differs from build_suzuki_circuit. The formula
    applies its second group twice as often as the others, so the group with the
    fewest rotations goes there.
    """
    if ancillas and isinstance(synth, ExactRz):
        raise ValueError("sharing rotations through ancillas costs T gates, so it is for Clifford+T only")
    return _shared_suzuki_circuit(task, synth, order=order, grouping=grouping, steps=steps, ancillas=ancillas,
                                  precision=precision, submission_id=submission_id)


def _shared_suzuki_circuit(task, synth, *, order, grouping, steps, ancillas, precision, submission_id):
    """build_shared_suzuki_circuit without its check, so the tuner can take the formula's own error with exact rotations."""
    n, layer = task["target_qubits"], {"even-odd": _bond_layer, "even-odd-hopping": _hopping_layer}.get(grouping)
    if task["controlled"] or layer is None:
        raise ValueError(f"no shared circuit for grouping {grouping!r}, or for a controlled task")
    clean = list(range(n, n + ancillas))

    def rz(angle, q):
        return [[g, q] for g in synth.synthesize_rz(angle, precision)]

    def gates_of(group, dt, rz):
        diagonal = all(set(p) <= {"I", "Z"} for p, _ in group)
        return (_diagonal_layer if diagonal else layer)(group, dt, rz, clean)

    once = conserved_single_qubit_terms(task)
    done = {p for p, _ in once}
    groups = split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done], grouping)
    if len(groups) == 3:
        count = [sum(g[0] == "ROTATION" for g in gates_of(g, 1.0, lambda _, q: [["ROTATION", q]])) for g in groups]
        groups.insert(1, groups.pop(count.index(min(count))))
    gates = _diagonal_layer(once, float(task["t"]), rz, clean) if once else []
    for k, dt in suzuki_schedule(len(groups), float(task["t"]), steps, order):
        gates += gates_of(groups[k], dt, rz)
    gates = peephole_circuit(n + ancillas, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n + ancillas, "gates": gates}


# --- bond blocks: the Heisenberg chain with the field inside the bonds ---

BOND_BLOCKS = "bond-blocks"
_AXIS_WORDS = AxisWords()


def heisenberg_chain_terms(task):
    """(XX + YY couplings, ZZ couplings, fields) of an open chain, or ValueError if the task is not one."""
    n = task["target_qubits"]
    c = {p: float(x) for p, x in task["terms"] if set(p) != {"I"}}

    def take(letters, q):
        return c.pop("I" * q + letters + "I" * (n - q - len(letters)), 0.0)
    xx, yy, zz = ([take(g + g, q) for q in range(n - 1)] for g in "XYZ")
    h = [take("Z", q) for q in range(n)]
    if task["controlled"] or c or xx != yy:
        raise ValueError(f"{BOND_BLOCKS} needs an uncontrolled open chain with equal XX and YY couplings and Z fields")
    return xx, zz, h


def _axis_word(axis, synth, precision):
    """V, in time order, with V^dag Z V = axis.sigma: a Clifford+T word, or two exact rotations."""
    if not isinstance(synth, ExactRz):
        return simplify_1q(_AXIS_WORDS.synthesize(axis, precision))
    turn = synth.synthesize_rz(-math.atan2(axis[1], axis[0]))
    tilt = synth.synthesize_rz(-math.acos(max(-1.0, min(1.0, axis[2]))))
    return (*turn, "Sdg", "H", *tilt, "H", "S")


def _inverse_word(word):
    return tuple(("RZ", -g[1]) if isinstance(g, tuple) else INV_1Q[g] for g in reversed(word))


def _bond_block(q, exchange, zz, difference, word, rz):
    """exp(-i [exchange (XX + YY) + zz ZZ + difference (Z_q - Z_q+1)]) on qubits q and q + 1.

    After CNOT(q, q+1), qubit q+1 holds the parity of the bond. ZZ is a Z on it. XX + YY
    and Z_q - Z_q+1 vanish on even parity and are 2X and 2Z of qubit q on odd parity, so
    they make one parity-controlled gate W = exp(-2i (exchange X + difference Z)). With
    W = Y (n.sigma) and n.sigma = V^dag Z V, that is V, CZ, V^dag and a controlled Y.
    """
    a, d = 2.0 * exchange, 2.0 * difference
    r = math.hypot(a, d)
    s = math.sin(r) / r if r else 1.0
    v = word((d * s, math.cos(r), -a * s))
    p = q + 1
    return [["CNOT", q, p], *rz(2.0 * zz, p), *([g, q] for g in v), ["CZ", p, q], *([g, q] for g in _inverse_word(v)),
            ["Sdg", q], ["CNOT", p, q], ["S", q], ["CNOT", q, p]]


def build_bond_block_circuit(task: dict, synth, *, order: int, steps: int, precision=None, submission_id: str = "baseline"):
    """A Suzuki formula over the even and odd bonds of a Heisenberg chain, with the field inside the bonds.

    The mean field commutes with the rest and is applied once. The other fields are
    a sum of differences D_q (Z_q - Z_q+1), with D_q the running sum of the fields
    minus their mean, so each goes into the block of its bond at no extra cost.
    This leaves two groups instead of three. The formula applies the odd bonds,
    of which there are fewer, once more than the even ones.
    """
    xy, zz, h = heisenberg_chain_terms(task)
    n, t = task["target_qubits"], float(task["t"])
    mean = math.fsum(h) / n
    diff = [math.fsum(h[:q + 1]) - (q + 1) * mean for q in range(n - 1)]
    words = {}

    def rz(angle, q):
        return [[g, q] for g in synth.synthesize_rz(angle, precision)]

    def word(axis):
        if axis not in words:
            words[axis] = _axis_word(axis, synth, precision)
        return words[axis]

    gates = [g for q in range(n) for g in rz(2.0 * mean * t, q)]
    for k, dt in suzuki_schedule(2, t, steps, order):
        for q in range(1 - k, n - 1, 2):
            gates += _bond_block(q, xy[q] * dt, zz[q] * dt, diff[q] * dt, word, rz)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in peephole_circuit(n, gates)]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n, "gates": gates}


# --- layered groups: any Hamiltonian of many Pauli terms ---

LAYERED, PAIRED = "layered", "layered-pairs"
# The same layouts under a plain second-order Suzuki formula: one rate for every term, the greedy groups from the largest
# term down (group_circuits.sorted_groups), in that order. The two-rate rule's constants were chosen on other molecules.
LAYERED_ONE_RATE, PAIRED_ONE_RATE = "layered-one-rate", "layered-pairs-one-rate"
LAYERED_GROUPINGS = (LAYERED, PAIRED, LAYERED_ONE_RATE, PAIRED_ONE_RATE)


def build_layered_circuit(task: dict, synth, *, grouping: str, steps: int, ancillas: int = 0, precision=None,
                          order: int = 2, submission_id: str = "baseline"):
    """A two-rate second-order formula whose groups are diagonalised, with independent rotations in parallel.

    The layout is that of group_circuits.py. PAIRED turns two rotations of equal size into one parity-controlled gate.
    Ancillas hold parities, so that a layer can take more rotations than there are qubits. They change
    T-depth and not T-count.
    """
    if task["controlled"] or order != 2 or grouping not in LAYERED_GROUPINGS:
        raise ValueError("a layered circuit is a second-order formula for an uncontrolled task")
    n, exact = task["target_qubits"], isinstance(synth, ExactRz)
    terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}]
    if grouping in (LAYERED_ONE_RATE, PAIRED_ONE_RATE):
        groups = group_circuits.sorted_groups(terms)
        schedule = suzuki_schedule(len(groups), float(task["t"]), steps, 2)
    else:
        groups, schedule = group_circuits.two_rate_schedule(terms, float(task["t"]), steps)
    layouts = [group_circuits.Group(g, n, pairing=grouping in (PAIRED, PAIRED_ONE_RATE), ancillas=ancillas) for g in groups]
    words = {}

    def single(angle, q):
        return [[g, q] for g in synth.synthesize_rz(angle, precision)]

    def axis_word(axis):
        if axis not in words:
            words[axis] = _axis_word(axis, synth, precision)
        return words[axis]

    def pair(turns):
        if exact:  # the formula's own error: pairing changes no operator
            return [g for q, angle in turns for g in single(angle, q)]
        return group_circuits.parity_controlled(turns, axis_word, _inverse_word)

    gates = [g for k, dt in schedule for g in layouts[k].gates(dt, single, pair)]
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in peephole_circuit(n + ancillas, gates)]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n + ancillas, "gates": gates}


def suzuki_circuit(task, synth, *, ancillas=None, **kw):
    """The plain circuit, the one with bond blocks, or with a number of ancillas (0 included) the shared one."""
    if kw["grouping"] in LAYERED_GROUPINGS:
        return build_layered_circuit(task, synth, ancillas=ancillas or 0, **kw)
    if ancillas is None and kw["grouping"] == BOND_BLOCKS:
        return build_bond_block_circuit(task, synth, **{k: v for k, v in kw.items() if k != "grouping"})
    if ancillas is None:
        return build_suzuki_circuit(task, synth, **kw)
    return build_shared_suzuki_circuit(task, synth, ancillas=ancillas, **kw)


def _attempt_at(task, U_tgt, msha, synth, variant, steps, precision, small_term_threshold=None):
    stats = {"rotations": 0, "identity_rotations": 0, "terms_with_gates": set()}
    circ = build_trotter_circuit(task, synth, steps=steps, precision=precision, variant=variant,
                                 small_term_threshold=small_term_threshold, submission_id=variant, stats=stats)
    if len(circ["gates"]) > task["max_gates"]:
        return circ, None, stats
    return circ, verify.verify_circuit(circ, task=task, U_tgt=U_tgt, manifest_sha256=msha), stats


def _tunes(res, task):
    """A tuning attempt counts only if it passes with the headroom MAX_ERROR_OVER_EPSILON."""
    return (res is not None and res["passed"]
            and res["error"]["achieved_error"] <= MAX_ERROR_OVER_EPSILON * task["epsilon"])


def _identity_fraction(task, stats):
    """Fraction of non-identity Hamiltonian terms whose every rotation is the identity."""
    non_id = {p for p, _ in task["terms"] if set(p) != {"I"}}
    return len(non_id - stats["terms_with_gates"]) / len(non_id) if non_id else 0.0


def tune(task, U_tgt, msha, synth, variant, log=print, small_term_threshold=None):
    """Cheapest passing (steps, precision) for one variant, by T-count then T-depth."""
    best = None
    worse_in_a_row = 0
    for steps in range(1, MAX_STEPS + 1):
        lo, hi, found = 0, len(PRECISION_GRID) - 1, None
        # Bisection for the loosest passing grid point, then a refinement towards
        # its failing neighbour. Passing is not monotone in precision, so the scan
        # after them still looks further out.
        while lo <= hi:
            mid = (lo + hi) // 2
            circ, res, stats = _attempt_at(task, U_tgt, msha, synth, variant, steps, PRECISION_GRID[mid], small_term_threshold)
            if _tunes(res, task):
                found = (mid, circ, res, stats)
                hi = mid - 1
            else:
                lo = mid + 1
        if found is None:
            log(f"    steps={steps:2d}: no passing precision on the grid")
            continue
        mid, circ, res, stats = found
        precision = PRECISION_GRID[mid]
        if mid > 0:
            lo_ok, hi_bad = math.log10(PRECISION_GRID[mid]), math.log10(PRECISION_GRID[mid - 1])
            for _ in range(REFINE_STEPS):
                trial = 0.5 * (lo_ok + hi_bad)
                c2, r2, s2 = _attempt_at(task, U_tgt, msha, synth, variant, steps, 10.0 ** trial, small_term_threshold)
                if _tunes(r2, task):
                    lo_ok, circ, res, stats, precision = trial, c2, r2, s2, 10.0 ** trial
                else:
                    hi_bad = trial
        cost = lambda r: (r["resources"]["t_count"], r["resources"]["t_depth"])  # noqa: E731
        base_precision = precision
        for factor in LOOSER_SCAN:
            c2, r2, s2 = _attempt_at(task, U_tgt, msha, synth, variant, steps, base_precision * factor, small_term_threshold)
            if _tunes(r2, task) and cost(r2) < cost(res):
                circ, res, stats, precision = c2, r2, s2, base_precision * factor
        t = res["resources"]["t_count"]
        log(f"    steps={steps:2d}: precision={precision:.3e} T={t} "
            f"eps_op/eps={res['error']['achieved_error'] / task['epsilon']:.3f}")
        if best is None or cost(res) < cost(best[1]):
            best = (circ, res, steps, precision, stats)
            worse_in_a_row = 0
        else:
            worse_in_a_row += 1
            if worse_in_a_row >= 2:
                break
    return best


def task_slug(task_id: str) -> str:
    """molecular-evolution.lih-8q-controlled-t0.63-eps1e-3 -> lih-8q."""
    name = task_id.split(".", 1)[1]
    for marker in ("-uncontrolled-", "-controlled-"):
        if marker in name:
            return name.split(marker)[0]
    raise ValueError(f"cannot shorten task id {task_id!r}")


def baseline_id(task_id: str, variant: str) -> str:
    return f"baseline-{task_slug(task_id)}-{VARIANT_SLUG[variant]}"


def envelope(task, suite, sid, variant, circuit_text, params, *, source_repository, source_revision):
    return {
        "schema_version": "0.1.0",
        "challenge_id": verify.CHALLENGE_ID,
        "challenge_version": suite["version"],
        "track_id": task["track"],
        "task_ids": [f"{task['id']}@{suite['version']}"],
        "submission_id": sid,
        "authors": [BASELINE_AUTHOR],
        "baseline": True,
        "method": {"name": "second-order Trotter + gridsynth (Ross-Selinger)", "tags": list(VARIANT_TAGS[variant])},
        "recipe": {"script": "baselines/baselines.py", "variant": variant, "steps": params["steps"],
                   "rotation_precision": params["rotation_precision"],
                   **({"small_term_threshold": params["small_term_threshold"]}
                      if params.get("small_term_threshold") is not None else {}),
                   "conserved_terms_once": params["conserved_terms_once"],
                   "pygridsynth": params["pygridsynth"], "max_error_over_epsilon": MAX_ERROR_OVER_EPSILON},
        # Machine-dependent figures such as tuning time stay out, so a retune
        # reproduces the envelope byte for byte.
        "self_reported": {k: params[k] for k in ("rotations", "identity_rotations", "identity_term_fraction",
                                                 "achieved_over_epsilon") if k in params},
        "artifact": {"kind": "synthesis-circuit", "path": verify.CIRCUIT_FILE,
                     "sha256": verify.sha256_bytes(circuit_text.encode("ascii"))},
        "provenance": {"source_repository": source_repository, "source_revision": source_revision,
                       **({"references": TASK_REFERENCES[task["model"]]} if task["model"] in TASK_REFERENCES else {})},
        # Only the steps and one precision are chosen on the task's error.
        **({"training_regime": "general"} if task["model"] in TASK_REFERENCES else {}),
    }


def write_submission(task, suite, variant, circ, params, *, source_repository, source_revision):
    sid = baseline_id(task["id"], variant)
    text = verify.dumps_circuit(task["id"], circ["n_qubits"], circ["gates"])
    out = SUBMISSIONS / sid
    out.mkdir(parents=True, exist_ok=True)
    (out / verify.CIRCUIT_FILE).write_text(text)
    env = envelope(task, suite, sid, variant, text, params,
                   source_repository=source_repository, source_revision=source_revision)
    (out / verify.ENVELOPE_FILE).write_text(json.dumps(env, indent=1, ensure_ascii=False) + "\n")
    return out


def run(task_ids=None, variants=None, source_revision="unrecorded"):
    suite = verify.load_suite()
    synth = GridSynth()
    for tmeta in suite["tasks"]:
        tid = tmeta["id"]
        if (task_ids and tid not in task_ids) or tmeta.get("mixtures"):  # a task with mixtures has --mixed
            continue
        task, msha = verify.load_task(tid)
        U_tgt = verify.target_unitary(task)
        kinds = [v for v in VARIANTS if applies_to(v, task)]
        if variants:
            kinds = [k for k in kinds if k in variants]
        print(f"\n=== {tid} ===", flush=True)
        tuned = []
        for kind in kinds:
            t0 = time.perf_counter()
            print(f"  {kind}", flush=True)
            best, theta = None, None
            for th in (SMALL_TERM_GRID if kind == "trotter2-gridsynth-multirate" else (None,)):
                if th is not None:
                    print(f"   small_term_threshold={th}", flush=True)
                b = tune(task, U_tgt, msha, synth, kind, log=lambda m: print(m, flush=True),
                         small_term_threshold=th)
                if b is not None and (best is None or (b[1]["resources"]["t_count"], b[1]["resources"]["t_depth"])
                                      < (best[1]["resources"]["t_count"], best[1]["resources"]["t_depth"])):
                    best, theta = b, th
            if best is None:
                print(f"  {kind}: no passing configuration within {MAX_STEPS} steps and the gate cap")
                continue
            circ, res, steps, precision, stats = best
            params = {"steps": steps, "rotation_precision": precision, "pygridsynth": version("pygridsynth"),
                      "small_term_threshold": theta, "conserved_terms_once": bool(conserved_single_qubit_terms(task)),
                      "achieved_over_epsilon": res["error"]["achieved_error"] / task["epsilon"],
                      "rotations": stats["rotations"], "identity_rotations": stats["identity_rotations"],
                      "identity_term_fraction": _identity_fraction(task, stats),
                      "tuning_seconds": round(time.perf_counter() - t0, 1)}
            tuned.append((kind, circ, res, params))
        # A variant that another variant of the task matches or beats on every
        # ranked axis adds nothing to the board, so it is not published.
        vec = {k: tuple(r["resources"][a] for a in ("t_count", "t_depth", "ancillas")) for k, _, r, _ in tuned}
        for i, (kind, circ, res, params) in enumerate(tuned):
            beaten_by = [o for j, (o, *_rest) in enumerate(tuned) if j != i and
                         all(x <= y for x, y in zip(vec[o], vec[kind])) and (vec[o] != vec[kind] or j < i)]
            if beaten_by:
                print(f"  {kind}: not published, matched or beaten by {beaten_by[0]} {vec[beaten_by[0]]}", flush=True)
                continue
            out = write_submission(task, suite, kind, circ, params,
                                   source_repository="https://github.com/unitaryfoundation/synthesis-challenge",
                                   source_revision=source_revision)
            r = res["resources"]
            print(f"  -> {out.name}: steps={params['steps']} precision={params['rotation_precision']:.2e} "
                  f"T={r['t_count']} T-depth={r['t_depth']} anc={r['ancillas']} gates={r['total_gates']} "
                  f"eps_op/eps={params['achieved_over_epsilon']:.3f}", flush=True)


# --- families ---

FAMILY_GROUPINGS = {"heisenberg_chain": ("pauli-type", "even-odd", BOND_BLOCKS), "hubbard_chain": ("even-odd-hopping",),
                    "hubbard_chain_couplings": ("even-odd-hopping",)}
FAMILY_METHOD = {2: "second-order Suzuki + gridsynth (Ross-Selinger)", 4: "fourth-order Suzuki + gridsynth (Ross-Selinger)",
                 BM4: "fourth-order Blanes-Moan + gridsynth (Ross-Selinger)",
                 O4: "fourth-order Ostmeyer + gridsynth (Ross-Selinger)",
                 OMF2: "two-stage second-order Omelyan-Mryglod-Folk splitting + gridsynth (Ross-Selinger)"}
PRECISION_ROUNDS = 5


def _least_steps(ok):
    """The smallest step count that passes, assuming passing is monotone in the steps, or None up to 256."""
    hi = 1
    while not ok(hi):
        hi *= 2
        if hi > 256:
            return None
    lo = hi // 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return hi


def _circuit_error(n_qubits, gates, U):
    """The verifier's error, by the fast route when there are no ancillas."""
    n = U.shape[0].bit_length() - 1
    if n_qubits == n:
        return _unitary_error(n, gates, U)
    V, idx, _ = verify.simulate_isometry(n_qubits, n, gates)
    return verify.phase_invariant_isometry_error(V, idx, U)["achieved_error"]


def _unitary_error(n, gates, U):
    """The verifier's error for a circuit without ancillas, from the eigenphases of U^dag V.

    Both are unitary, so the phase-invariant distance is 2 sin(w / 4), with w the
    shortest arc that holds every eigenphase. This is several times faster than
    the verifier, which checks the chosen circuit in the end.
    """
    V, _, _ = verify.simulate_isometry(n, n, gates)
    ph = np.sort(np.angle(np.linalg.eigvals(U.conj().T @ V)))
    w = 2.0 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2.0 * math.pi]]))))
    return 2.0 * math.sin(w / 4.0)


def tune_suzuki(task, synth, order, grouping, log=print, ancillas=None):
    """The cheapest passing (circuit, receipt, steps, precision) of one formula on one member, or None.

    Starts at the fewest steps whose error with exact rotations passes, and adds
    steps until the T-count has risen by over 10%, or has not fallen twice in a row. For each, a log-space
    bisection looks for the loosest precision that passes with the usual headroom.
    """
    suite, U, n = verify.load_suite(), verify.target_unitary(task), task["target_qubits"]
    limit = MAX_ERROR_OVER_EPSILON * task["epsilon"]
    trotter = {}
    formula = {"order": order, "grouping": grouping, "ancillas": ancillas}
    n_qubits = n + (ancillas or 0)

    def exact(steps):
        if steps not in trotter:
            # The same circuit with exact rotations: its group order and its rotation count, ancillas included.
            if ancillas:
                c = _shared_suzuki_circuit(task, ExactRz(), **formula, steps=steps, precision=None, submission_id="exact")
            else:
                c = suzuki_circuit(task, ExactRz(), **formula, steps=steps)
            gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in c["gates"]]
            trotter[steps] = _circuit_error(n_qubits, gates, U), sum(isinstance(g[0], verify.Rz) for g in gates)
        return trotter[steps][0] <= limit

    if verify.task_gate_set(task) == verify.CLIFFORD_RZ:
        steps = _least_steps(exact)
        if steps is None:
            return None
        c = suzuki_circuit(task, ExactRz(), **formula, steps=steps)
        try:
            verify.validate_circuit_structure(c, task, suite)
        except ValueError as e:
            log(f"    steps={steps}: {e}")
            return None
        r = verify.verify_circuit(c, task=task, U_tgt=U)
        if not _tunes(r, task):
            raise RuntimeError(f"{task['id']}: the verifier disagrees with the tuner: {r['reason']}")
        res = r["resources"]
        log(f"    steps={steps}: R={res['rotation_count']} D={res['rotation_depth']} "
            f"trotter/eps={trotter[steps][0] / task['epsilon']:.3f}")
        return c, r, steps, None

    best, worse, steps = None, 0, _least_steps(exact)
    while steps is not None and worse < 2:
        exact(steps)
        err, rotations = trotter[steps]
        # Independent rotation errors add up like a random walk; the bisection corrects the guess.
        guess = math.log10(math.sqrt(max(limit ** 2 - err ** 2, 0.01 * limit ** 2)) / math.sqrt(rotations))
        lo, hi, found, capped = guess - 0.8, guess + 0.4, None, False
        for _ in range(PRECISION_ROUNDS):
            mid = 0.5 * (lo + hi)
            c = suzuki_circuit(task, synth, **formula, steps=steps, precision=10.0 ** mid)
            try:
                _, _, gates = verify.validate_circuit_structure(c, task, suite)
            except ValueError as e:
                log(f"    steps={steps}: {e}")
                capped = True
                break
            if _circuit_error(n_qubits, gates, U) <= limit:
                lo = mid
                r = verify.count_resources(n_qubits, n_qubits - n, gates)
                cost = (r["t_count"], r["t_depth"])
                if found is None or cost < found[0]:
                    found = (cost, c, steps, 10.0 ** mid)
            else:
                hi = mid
        if found is None:
            if capped or best is not None:
                break
            # The formula's own error can take nearly all of the limit at the fewest steps, so try one more.
            log(f"    steps={steps}: no precision passes, trotter/eps={err / task['epsilon']:.3f}")
            worse, steps = worse + 0.5, steps + 1
            continue
        log(f"    steps={steps}: precision={found[3]:.3e} T={found[0][0]} D={found[0][1]} trotter/eps="
            f"{err / task['epsilon']:.3f}")
        if best is None or found[0] < best[0]:
            best, worse = found, 0
        else:  # a rise of over 10% is not noise in the gridsynth word lengths: more steps only add rotations
            worse += 1 if found[0][0] < 1.1 * best[0][0] else 2
        steps += 1
    if best is None:
        return None
    _, c, steps, precision = best
    r = verify.verify_circuit(c, task=task, U_tgt=U)
    if not _tunes(r, task):
        raise RuntimeError(f"{task['id']}: the verifier disagrees with the tuner: {r['reason']}")
    return c, r, steps, precision


# --- layered baselines of a single task ---

LAYERED_METHOD = {LAYERED: "two-rate second-order Trotter, diagonalised groups in parallel layers + gridsynth (Ross-Selinger)",
                  PAIRED: "two-rate second-order Trotter, diagonalised groups with equal rotations paired by parity",
                  LAYERED_ONE_RATE: "second-order Suzuki, groups by size, diagonalised in parallel layers + gridsynth (Ross-Selinger)",
                  PAIRED_ONE_RATE: "second-order Suzuki, groups by size, diagonalised with equal rotations paired by parity"}


# The two-rate rule's order of the groups, threshold and rate were chosen on LiH, H4 and stretched BeH2
# (fieldnotes/2026-12-24-v03-stretched-n2-task.md), this BeH2 task's own Hamiltonian among them. So its layered baselines
# use the task's own error for more than the steps and one precision, and are not "general".
LAYERED_RULE_CHOSEN_ON = {"beh2_stretched_sto3g_fc_4e5o_jw"}

# provenance.references of a single task's baselines: the task's source, the second-order formula and the rotation
# synthesis. Only the tasks listed here carry them; envelopes written before this list carry none.
TASK_REFERENCES = {"nmr_difluoroheptane_10spin_1t": ["burov2026onestep", "suzuki1991general", "ross2016optimal"]}


def layered_baseline_id(task, grouping, ancillas):
    return f"baseline-{task_slug(task['id'])}-{grouping}" + {0: "", 1: "-1-ancilla"}.get(ancillas, f"-{ancillas}-ancillas")


def layered_submission(task, suite, recipe, circuit, *, source_repository, source_revision):
    """(id, {file name: text}) of a layered baseline."""
    ancillas = recipe["ancillas"]
    sid = layered_baseline_id(task, recipe["grouping"], ancillas)
    text = verify.dumps_circuit(task["id"], circuit["n_qubits"], circuit["gates"])
    env = {
        "schema_version": "0.1.0", "challenge_id": verify.CHALLENGE_ID, "challenge_version": suite["version"],
        "track_id": task["track"], "task_ids": [f"{task['id']}@{suite['version']}"], "submission_id": sid,
        "authors": [BASELINE_AUTHOR], "baseline": True,
        "method": {"name": LAYERED_METHOD[recipe["grouping"]] + (", parities copied to ancillas" if ancillas else ""),
                   "tags": ["commuting-groups"] + (["multirate"] if recipe["grouping"] in (LAYERED, PAIRED) else [])
                   + (["phase-gadget-optimization"] if recipe["grouping"] in (PAIRED, PAIRED_ONE_RATE) else [])
                   + (["parity-ancillas"] if ancillas else [])},
        "recipe": recipe,
        "artifact": {"kind": "synthesis-circuit", "path": verify.CIRCUIT_FILE,
                     "sha256": verify.sha256_bytes(text.encode("ascii"))},
        "provenance": {"source_repository": source_repository, "source_revision": source_revision,
                       **({"references": TASK_REFERENCES[task["model"]]} if task["model"] in TASK_REFERENCES else {})},
        # Only the steps and one precision depend on the task's error; the rest is a rule on the terms, whose
        # constants were chosen on other molecules, unless the task is listed above.
        "training_regime": "instance_specific" if task["model"] in LAYERED_RULE_CHOSEN_ON else "general",
    }
    return sid, {verify.CIRCUIT_FILE: text, verify.ENVELOPE_FILE: json.dumps(env, indent=1, ensure_ascii=False) + "\n"}


def _layered_from_recipe(task, recipe):
    return build_layered_circuit(task, GridSynth(), grouping=recipe["grouping"], steps=recipe["steps"],
                                 ancillas=recipe["ancillas"], precision=recipe["rotation_precision"])


def run_layered(task_id, groupings, source_revision, out=SUBMISSIONS):
    """Tune and write the layered baselines of one task, for every ancilla count it allows.

    Ancillas change the layout and not the operator, so the steps and precision found without them are used throughout.
    A circuit over a cap, or without less T-depth than the one with fewer ancillas, is reported and not written.
    """
    suite, (task, _) = verify.load_suite(), verify.load_task(task_id)
    for grouping in groupings:
        print(f"{task_id}: {grouping}", flush=True)
        best = tune_suzuki(task, GridSynth(), 2, grouping, log=lambda m: print(m, flush=True))
        if best is None:
            print("  no passing configuration within the caps", flush=True)
            continue
        depth = None
        for ancillas in range(task["max_ancillas"] + 1):
            recipe = {"script": "baselines/baselines.py", "grouping": grouping, "ancillas": ancillas, "steps": best[2],
                      "rotation_precision": best[3], "pygridsynth": version("pygridsynth"),
                      "max_error_over_epsilon": MAX_ERROR_OVER_EPSILON}
            circuit = _layered_from_recipe(task, recipe)
            sid, files = layered_submission(task, suite, recipe, circuit, source_revision=source_revision,
                                            source_repository="https://github.com/unitaryfoundation/synthesis-challenge")
            r = verify.verify_circuit(circuit, task=task)
            if not _tunes(r, task):
                print(f"  {sid}: not written: {r['reason']}", flush=True)
                continue
            res = r["resources"]
            if depth is not None and res["t_depth"] >= depth:
                print(f"  {sid}: not written, T-depth {res['t_depth']} is no lower than with fewer ancillas", flush=True)
                continue
            depth = res["t_depth"]
            (out / sid).mkdir(parents=True, exist_ok=True)
            for name, text in files.items():
                (out / sid / name).write_text(text)
            print(f"  -> {sid}: T={res['t_count']} T-depth={depth} anc={ancillas} gates={res['total_gates']} dense="
                  f"{r['dense_ops']} eps_op/eps={r['error']['achieved_error'] / task['epsilon']:.3f}", flush=True)


# --- tasks checked by a bound ---

CERTIFIED_GROUPING = {"heisenberg_chain": "even-odd", "hubbard_chain": "even-odd-hopping", "heisenberg_ring": "even-odd-ring",
                      "tfim_grid": "pauli-type", "hubbard_grid": "hopping-colours", "schwinger_truncated": "even-odd-diagonal",
                      "schwinger_truncated_t14": "even-odd-diagonal", "hubbard_honeycomb": "honeycomb-colours",
                      "heisenberg_grid": "pauli-type", "heisenberg_grid_10x10": "pauli-type",
                      "ising_mixed_chain": "pauli-type", "hubbard_kagome_open": "kagome-bond-types",
                      "hubbard_honeycomb_error_per_site": "honeycomb-colours"}
CERTIFIED_EXPANSION = 6  # the order the bound is expanded to; one above the formula's own order is the least useful
# Models whose bound fits the work cap only at a lower expansion order. At the formula's own order 4 the rows X_1 to X_3
# vanish and the whole bound is in the remainder pieces: looser, but much cheaper. See
# fieldnotes/2026-12-24-patch-norm-bound-pilot.md, fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md,
# fieldnotes/2026-12-25-honeycomb-hubbard-100q-pilot.md, fieldnotes/2026-12-26-heisenberg-6x6-pilot.md and, for the open
# kagome lattice, fieldnotes/2026-12-27-kagome-hubbard-96q-pilot.md.
# Every other model keeps CERTIFIED_EXPANSION.
CERTIFIED_EXPANSION_BY_MODEL = {"hubbard_grid": 4, "schwinger_truncated": 4, "schwinger_truncated_t14": 5,
                                "hubbard_honeycomb": 4, "heisenberg_grid": 4, "heisenberg_grid_10x10": 4,
                                "hubbard_kagome_open": 4, "hubbard_honeycomb_error_per_site": 4}
# Optional per-task and per-(task, formula_order) overrides for new tasks sharing a model with existing ones.
CERTIFIED_EXPANSION_BY_TASK = {}
CERTIFIED_EXPANSION_BY_TASK_FORMULA = {}


def certified_expansion(task, formula_order=None):
    """The order a baseline's bound is expanded to on this task (and optionally for a formula order)."""
    tid = task["id"]
    if formula_order is not None and (tid, formula_order) in CERTIFIED_EXPANSION_BY_TASK_FORMULA:
        return CERTIFIED_EXPANSION_BY_TASK_FORMULA[(tid, formula_order)]
    if tid in CERTIFIED_EXPANSION_BY_TASK:
        return CERTIFIED_EXPANSION_BY_TASK[tid]
    return CERTIFIED_EXPANSION_BY_MODEL.get(task["model"], CERTIFIED_EXPANSION)


def _mask(pauli):
    return (sum(1 << q for q, ch in enumerate(pauli) if ch in "XY"),
            sum(1 << q for q, ch in enumerate(pauli) if ch in "ZY"))


def certified_groups(task, grouping, middle):
    """The task's commuting groups, with group `middle` in the middle of the symmetric formula."""
    groups = split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}], grouping)
    groups.insert(1, groups.pop(middle))
    return groups


# A whole order of the groups, outermost first, as indices into the task's groups, for a (task, formula) whose best
# order moves more than one group and so is not among those certified_groups reaches by its middle group. Issue 464
# measured the honeycomb Hubbard lattice under an error per site in the best of the 24 orders of its four groups.
CERTIFIED_GROUP_ORDER = {("lattice-evolution.hubbard-honeycomb-100q-t2.91-eps0.742", BM4): (3, 0, 1, 2),
                         ("lattice-evolution.hubbard-honeycomb-100q-t2.91-eps0.742", OMF2): (2, 0, 1, 3)}


def certified_group_order(task, order):
    """The fixed order of the groups of this task and formula, or None where the tuner chooses the middle group."""
    return CERTIFIED_GROUP_ORDER.get((task["id"], order))


def certified_formula(task, synth, *, order, grouping, middle, steps, precision):
    """One step of a product formula as a certified.Formula, each rotation e^{-i c Z} as a gridsynth word.

    Where certified_group_order fixes the order of the groups, `middle` must be None and that order is taken.
    """
    fixed = certified_group_order(task, order)
    if (fixed is None) == (middle is None):
        raise ValueError("a formula takes a middle group, or the fixed order of its task and formula, not both")
    if fixed is None:
        groups = certified_groups(task, grouping, middle)
    else:
        groups = split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}], grouping)
        if sorted(fixed) != list(range(len(groups))):
            raise ValueError(f"{fixed} is not an order of the {len(groups)} groups")
        groups = [groups[k] for k in fixed]
    factors = []
    for k, time in suzuki_schedule(len(groups), task["t"] / steps, 1, order):
        factors.append([(*_mask(p), c * time,
                         "" if precision is None else
                         "".join(verify.GATE_LETTER[g] for g in synth.synthesize_rz(2.0 * c * time, precision)))
                        for p, c in groups[k]])
    return certified.Formula(steps, certified_expansion(task), factors)


def certified_row_ops(task, factors, H, order, work):
    """The rows as operators, their Pauli norms and the remainder's, for a task whose file gives patch_windows.

    `certified.formula_rows` takes the patch norm of the rows that qualify at the scale it is handed, and
    `_patch_rows`'s threshold is not scale invariant: a row that holds a share of the bound at thousands of steps
    need not hold it at one. A tuner that scans step counts therefore cannot expand once and rescale. This expands
    once, keeping each row as an operator as spikes/patch_norm.py does, so that `certified_patched_rows` can apply
    the verifier's own rule at any step count, taking each qualifying row's patch norm the first time it is asked
    for. Returns None when the task takes the Pauli norm only.
    """
    windows = certified.patch_windows(task)
    if windows is None:
        return None
    X = [{}] + [None] * (order - 1)
    rest = []
    for B in factors:
        weight = certified._weight(B)
        work.add(sum(len(x) for x in X if x))  # the copies
        new = [None if x is None else dict(x) for x in X]
        for m, x in enumerate(X):
            if not x:
                continue
            ad = x
            for q in range(1, order - m + 1):
                ad, _, _ = certified._commutator(B, ad, work, weight)
                if not ad:
                    break
                work.add(len(ad))
                if m + q == order:
                    rest.append(certified._norm(ad) / math.factorial(q))
                else:
                    new[m + q], _ = certified._add(new[m + q] or {}, ad, 1.0 / math.factorial(q))
        new[0], _ = certified._add(new[0], B)
        X = new
    X[0], _ = certified._add(X[0], H, -1.0)
    return X, [certified._norm(x or {}) for x in X], math.fsum(rest), windows


def certified_patched_rows(rows, patch, steps, order, work):
    """The verifier's rows at `steps` steps, from the rows `certified_row_ops` expanded at one step.

    Row m of the one-step expansion is scaled by `steps^-(m+1)`, the remainder by `steps^-(order+1)`, and a row
    whose share of that sum reaches `certified.PATCH_SHARE` takes the lesser of its Pauli norm and its patch norm,
    as `_patch_rows` takes it. `patch` caches each row's (patch norm, units of work) by index, computed on first use,
    so that a scan of step counts computes a row only once and only when the verifier's rule would have it.

    `work` holds the expansion's work and the task's cap, and is not charged here. At `steps` steps the verifier
    takes the expansion's work plus that of the rows it patches at that step count, and raises WorkCap when the sum
    is over the cap, rejecting the formula: it never falls back to the Pauli norm. So this returns None, and the
    step count is infeasible, exactly when that sum is over the cap. A row whose patch norm alone takes more than
    the cap leaves is not computed, and makes every step count that patches it infeasible. Otherwise the result is
    the rows `formula_bound` sums, each still divided by m + 1 by the caller.
    """
    X, pauli, rest, windows = rows
    scaled = [pauli[m] / steps ** (m + 1) for m in range(order)]
    total = math.fsum(c / (m + 1) for m, c in enumerate(scaled)) + rest / steps ** (order + 1)
    out, spent = [], work.done
    for m, c in enumerate(scaled):
        if c and c / (m + 1) >= certified.PATCH_SHARE * total:
            if patch[m] is None:
                own = certified._Work(work.cap - work.done)
                try:
                    patch[m] = (certified.patch_norm(X[m], windows, own), own.done)
                except certified.WorkCap:
                    patch[m] = (math.inf, math.inf)
            norm, cost = patch[m]
            spent += cost
            if spent > work.cap:  # the verifier raises WorkCap here
                return None
            out.append(min(c, norm / steps ** (m + 1)))
        else:
            out.append(c)
    return out + [rest / steps ** (order + 1)]


def tune_certified(task, order, grouping, log=print):
    """The cheapest (formula, parameters) of one product formula whose certified error is within the usual headroom.

    The formula's bound is expanded once for each choice of the middle group. On a task with patch_windows each
    row's two norms are taken once, and the verifier's patch rule is applied at every step count the scan judges;
    on any other task the rows are the verifier's own, a polynomial in 1 / steps. An estimate of 3 log2(1 /
    precision) T gates a rotation picks the two most promising (middle group, steps); for each, a bisection looks
    for the loosest rotation precision whose words fit what the bound leaves.
    """
    synth, limit, candidates = GridSynth(), MAX_ERROR_OVER_EPSILON * task["epsilon"], []
    H = certified.hamiltonian(task)
    fixed = certified_group_order(task, order)
    for middle in [None] if fixed else range(len(certified_groups(task, grouping, 0))):
        unit = certified_formula(task, synth, order=order, grouping=grouping, middle=middle, steps=1, precision=None)
        factors = [{(x, z): c for x, z, c, _ in f} for f in unit.factors]
        work = certified._Work(task["max_work"])
        try:
            windowed = certified_row_ops(task, factors, H, unit.order, work)
            rows = None if windowed is not None else certified.formula_rows(factors, H, unit.order,
                                                                            certified._Work(task["max_work"]))
        except certified.WorkCap:  # this order of the groups takes more work than the task allows: no entry could use it
            log(f"    middle={middle}: over the work cap of {task['max_work']}")
            continue
        patch = [None] * unit.order  # each row's patch norm and work, taken once, when a judged step count needs it
        first = None
        for steps in range(1, 100000):
            if windowed is None:
                bound = math.fsum(c / (m + 1) / steps ** (m + 1) for m, c in enumerate(rows))
            else:
                patched = certified_patched_rows(windowed, patch, steps, unit.order, work)
                if patched is None:  # the verifier's patch norms at this step count are over the work cap
                    continue
                bound = math.fsum(c / (m + 1) for m, c in enumerate(patched))
            bound *= 1.0 + certified.ROUNDING
            room = limit / steps - bound
            if room <= 0.05 * limit / steps:
                continue
            first = first or steps
            estimate = steps * unit.terms() * (3.0 * math.log2(unit.terms() / room) + 4.0)
            candidates.append((estimate, middle, steps, room, unit.terms()))
            # The window grows with the step count: at thousands of steps, 8 more leave the words almost no more
            # room. Below 225 steps it is first + 8, as it has always been.
            if steps >= first + max(8, first // 25):
                break
        log(f"    middle={middle}: fewest steps {first}")
    best = None
    # A fixed order of the groups has the middle None, which only ever meets itself: -1 keeps the tuples comparable.
    ranked = sorted(candidates, key=lambda c: (c[0], -1 if c[1] is None else c[1], *c[2:]))
    for _, middle, steps, room, terms in ranked[:2]:
        def fits(exponent):
            f = certified_formula(task, synth, order=order, grouping=grouping, middle=middle, steps=steps,
                                  precision=10.0 ** exponent)
            words = math.fsum(certified.word_error(w, c) + certified.word_slack(w) for fac in f.factors
                              for _, _, c, w in fac)
            return f if words <= room else None

        # Every word is within its precision, so room / terms fits but for the verifier's allowance on each word,
        # certified.word_slack, which grows with the word. Where that allowance matters (many steps, precise words),
        # step down until a precision fits, then bisect above it.
        lo, found = math.log10(room / terms), None
        for _ in range(PRECISION_ROUNDS * 4):
            if (f := fits(lo)) is not None:
                found = (f, 10.0 ** lo)
                break
            lo -= 0.02
        hi = lo + 0.6
        for _ in range(PRECISION_ROUNDS - 2 if found else 0):
            mid = 0.5 * (lo + hi)
            if (f := fits(mid)) is not None:
                lo, found = mid, (f, 10.0 ** mid)
            else:
                hi = mid
        if found is None:
            continue
        res = certified.resources(found[0], task["target_qubits"])
        cost = (res["t_count"], res["t_depth"])
        log(f"    middle={middle} steps={steps}: precision={found[1]:.3e} T={cost[0]} D={cost[1]}")
        if best is None or cost < best[0]:
            where = {"middle": middle} if fixed is None else {"group_order": list(fixed)}
            best = (cost, found[0], {"order": order, "grouping": grouping, **where, "steps": steps,
                                     "rotation_precision": found[1]})
    return best and best[1:]


def _formula_slug(order):
    return order if order in SPLITTINGS else f"suzuki{order}"


# Merged entries are immutable, so a certified baseline that a later tuner beats keeps its id and its recipe, and the
# better one becomes a baseline of its own, with its step count in its id. Each id here maps to the steps it was
# committed with. The ring's was tuned before PR 327 widened the step window.
SUPERSEDED_CERTIFIED = {"baseline-heisenberg-ring-100q-suzuki4-certified": 10996}


TIMED_CERTIFIED_MODELS = {"schwinger_truncated_t14"}
# Existing bound task IDs whose committed baselines predate keeping -t<...>-eps<...> in every new baseline ID.
LEGACY_CERTIFIED_TASK_IDS = frozenset({
    "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3",
    "lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3",
    "lattice-evolution.heisenberg-ring-100q-t100-eps1e-3",
    "lattice-evolution.ising-mixed-chain-100q-t50-eps1e-3",
    "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3",
    "lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3",
    "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3",
    "lattice-evolution.schwinger-truncated-100q-t14-eps1e-3",
    "lattice-evolution.hubbard-honeycomb-100q-t0.97-eps1e-3",
    "lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3",
    "lattice-evolution.heisenberg-6x6-36q-t0.4-eps1e-3",
    "lattice-evolution.heisenberg-10x10-100q-t0.4-eps1e-3",
})


def certified_baseline_id(task, order, steps=None):
    """The baseline's id; given its steps, a baseline that supersedes a committed one gets its own id.

    New tasks keep their full time and epsilon slugs so two tasks sharing a model (for example at different epsilon or
    evolution time) never collide. Existing committed tasks listed in LEGACY_CERTIFIED_TASK_IDS keep their exact IDs.
    """
    slug = task["id"].split(".", 1)[1]
    if task["id"] in LEGACY_CERTIFIED_TASK_IDS:
        # The task's name without its time and epsilon: "-t" and a digit, so that a name such as "schwinger-truncated" stays.
        if task.get("model") in TIMED_CERTIFIED_MODELS:
            name = re.sub(r"-eps.*$", "", slug)
        else:
            name = re.sub(r"-t[0-9][0-9.]*-eps.*$", "", slug)
    else:
        name = slug
    sid = f"baseline-{name}-{_formula_slug(order)}-certified"
    if steps is None or SUPERSEDED_CERTIFIED.get(sid, steps) == steps:
        return sid
    return f"{sid.removesuffix('-certified')}-{steps}-steps-certified"


# provenance.references of a certified baseline (SUBMIT.md, section 3): the task's source where one is cited, the
# formula's own source for the optimised fourth-order formulas, and the rotation synthesis. Envelopes written before
# these lists carry none; the rebuild compares only the circuit.
CERTIFIED_TASK_REFERENCES = {"schwinger_truncated_t14": ["farrell2024quantum"], "hubbard_kagome_open": ["erickson2026quantum"]}
CERTIFIED_FORMULA_REFERENCES = {4: ["suzuki1991general"], O4: ["arXiv:2211.02691"],
                                BM4: ["doi:10.1016/S0377-0427(01)00492-7"], OMF2: ["doi:10.1016/S0010-4655(02)00451-4"]}


def certified_references(task, order):
    return CERTIFIED_TASK_REFERENCES.get(task["model"], []) + CERTIFIED_FORMULA_REFERENCES.get(order, []) + ["ross2016optimal"]


def certified_submission(task, suite, formula, recipe, *, source_repository, source_revision):
    """(id, {file name: text}) of a baseline for a task that is checked by a bound."""
    sid = certified_baseline_id(task, recipe["order"], recipe.get("steps"))
    text = certified.dumps(task["id"], formula)
    env = {
        "schema_version": "0.1.0", "challenge_id": verify.CHALLENGE_ID, "challenge_version": suite["version"],
        "track_id": task["track"], "task_ids": [f"{task['id']}@{suite['version']}"], "submission_id": sid,
        "authors": [BASELINE_AUTHOR], "baseline": True,
        "method": {"name": FAMILY_METHOD[recipe["order"]] + ", certified by a commutator bound",
                   "tags": ["commuting-groups"] + (["higher-order-product"]
                                                    if recipe["order"] not in (2, *SECOND_ORDER_SPLITTINGS) else [])},
        "recipe": {"script": "baselines/baselines.py", "check": "bound", **recipe,
                   "pygridsynth": version("pygridsynth"), "max_error_over_epsilon": MAX_ERROR_OVER_EPSILON},
        "artifact": {"kind": "synthesis-circuit", "path": verify.CIRCUIT_FILE,
                     "sha256": verify.sha256_bytes(text.encode("ascii"))},
        "provenance": {"source_repository": source_repository, "source_revision": source_revision,
                       "references": certified_references(task, recipe["order"])},
    }
    return sid, {verify.CIRCUIT_FILE: text, verify.ENVELOPE_FILE: json.dumps(env, indent=1, ensure_ascii=False) + "\n"}


def _certified_from_recipe(task, recipe):
    return certified_formula(task, GridSynth(), order=recipe["order"], grouping=recipe["grouping"],
                             middle=recipe.get("middle"), steps=recipe["steps"], precision=recipe["rotation_precision"])


def run_certified(task_id, orders, source_revision, out=SUBMISSIONS):
    """Tune and write the baselines of one task that is checked by a bound."""
    suite, (task, _) = verify.load_suite(), verify.load_task(task_id)
    for order in orders:
        print(f"{task_id}: order {order}", flush=True)
        best = tune_certified(task, order, CERTIFIED_GROUPING[task["model"]])
        if best is None:
            print(f"  order {order}: no formula within the task's caps, not written", flush=True)
            continue
        formula, recipe = best
        sid, files = certified_submission(task, suite, formula, recipe, source_repository="https://github.com/unitaryfoundation/synthesis-challenge",
                                          source_revision=source_revision)
        (out / sid).mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (out / sid / name).write_text(text)
        r = verify.verify_submission_dir(out / sid)
        print(f"  {sid}: {'passed' if r['passed'] else 'FAILED: ' + str(r['reason'])}"
              + (f", {verify.figures(r)}" if r["passed"] else ""), flush=True)


def family_baseline_id(family, order, grouping, ancillas=None):
    shared = {None: "", 0: "-parallel", 1: "-1-ancilla"}.get(ancillas, f"-{ancillas}-ancillas")
    return f"baseline-{family['id'].split('.', 1)[1].split('-t')[0]}-{_formula_slug(order)}-{grouping}{shared}"


def _family_recipe(gate_set, order, grouping, ancillas, members):
    return {"script": "baselines/baselines.py", "order": order, "grouping": grouping,
            **({} if ancillas is None else {"ancillas": ancillas}), "members": members,
            **({"pygridsynth": version("pygridsynth")} if gate_set == verify.CLIFFORD_T else {}),
            "max_error_over_epsilon": MAX_ERROR_OVER_EPSILON}


def _family_synth(family):
    gate_set = verify.task_gate_set(family["members"][0]["task"])
    return (ExactRz() if gate_set == verify.CLIFFORD_RZ else GridSynth()), gate_set


def _family_circuit(task, synth, recipe, label):
    m = recipe["members"][label]
    return suzuki_circuit(task, synth, order=recipe["order"], grouping=recipe["grouping"], steps=m["steps"],
                          ancillas=recipe.get("ancillas"), precision=m.get("rotation_precision"))


def family_submission(family, suite, recipe, circuits, *, source_repository, source_revision):
    """{file name: text} of a family baseline."""
    ancillas = recipe.get("ancillas")
    blocks = recipe["grouping"] == BOND_BLOCKS
    sid = family_baseline_id(family, recipe["order"], recipe["grouping"], ancillas)
    texts = {layout.member_file(m["label"]): verify.dumps_circuit(
        m["task_id"], circuits[m["label"]]["n_qubits"], circuits[m["label"]]["gates"],
        verify.task_gate_set(m["task"])) for m in family["members"]}
    env = {
        "schema_version": "0.1.0", "challenge_id": verify.CHALLENGE_ID, "challenge_version": suite["version"],
        "track_id": family["track"], "family_id": family["id"],
        "task_ids": [f"{m['task_id']}@{suite['version']}" for m in family["members"]],
        "submission_id": sid, "authors": [BASELINE_AUTHOR], "baseline": True,
        "method": {"name": FAMILY_METHOD[recipe["order"]] + (", rotations shared through ancillas" if ancillas else "")
                   + (", exchange and field of a bond in one parity-controlled gate" if blocks else ""),
                   "tags": ["commuting-groups"] + (["higher-order-product"] if recipe["order"] != 2 else [])
                   + (["hamming-weight-phasing"] if ancillas else [])
                   + (["symmetry-reduction", "unitary-synthesis"] if blocks else [])},
        "recipe": recipe,
        "artifact": verify.family_artifact({n: verify.sha256_bytes(t.encode("ascii")) for n, t in texts.items()}),
        "provenance": {"source_repository": source_repository, "source_revision": source_revision},
    }
    return sid, {**texts, verify.ENVELOPE_FILE: json.dumps(env, indent=1, ensure_ascii=False) + "\n"}


def _write_family(family, suite, recipe, circuits, source_revision, out):
    sid, files = family_submission(family, suite, recipe, circuits, source_revision=source_revision,
                                   source_repository="https://github.com/unitaryfoundation/synthesis-challenge")
    (out / sid).mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / sid / name).write_text(text)
    print(f"  -> {sid}", flush=True)


def family_from_recipes(family_id, paths, source_revision, out=SUBMISSIONS):
    """Write family baselines from the RECIPE lines that `--member` runs printed, one run per member.

    Members tune independently and take minutes each, so they can run at the
    same time. A formula with a member missing is reported and not written.
    """
    suite = verify.load_suite()
    family = verify.load_family(suite, family_id)
    synth, gate_set = _family_synth(family)
    tuned = {}
    for path in paths:
        for line in pathlib.Path(path).read_text().splitlines():
            if line.startswith("RECIPE "):
                rec = json.loads(line[len("RECIPE "):])
                if rec.pop("family") == family_id:
                    tuned.setdefault((rec.pop("order"), rec.pop("grouping"), rec.pop("ancillas", None)), {}).update(rec)
    for (order, grouping, ancillas), members in tuned.items():
        missing = [m["label"] for m in family["members"] if m["label"] not in members]
        if missing:
            print(f"  order {order} {grouping}: no recipe for {', '.join(missing)}, not written")
            continue
        recipe = _family_recipe(gate_set, order, grouping, ancillas,
                                {m["label"]: members[m["label"]] for m in family["members"]})
        circuits = {m["label"]: _family_circuit(m["task"], synth, recipe, m["label"]) for m in family["members"]}
        _write_family(family, suite, recipe, circuits, source_revision, out)


def run_family(family_id, orders, groupings, source_revision, members=None, out=SUBMISSIONS, ancillas=None):
    """Tune one family. With `members`, only those are tuned and nothing is written, to try a member on its own."""
    suite = verify.load_suite()
    family = verify.load_family(suite, family_id)
    synth, gate_set = _family_synth(family)
    for order in orders:
        for grouping in groupings or FAMILY_GROUPINGS[family["model"]]:
            recipe = _family_recipe(gate_set, order, grouping, ancillas, {})
            circuits = {}
            for m in family["members"]:
                if members and m["label"] not in members:
                    continue
                print(f"  {family_id} order {order} {grouping} {m['label']}", flush=True)
                best = tune_suzuki(m["task"], synth, order, grouping, log=lambda s: print(s, flush=True), ancillas=ancillas)
                if best is None:
                    print(f"  {m['label']}: no passing configuration within the caps, so no baseline of this kind")
                    break
                circuits[m["label"]] = best[0]
                recipe["members"][m["label"]] = {"steps": best[2],
                                                 **({"rotation_precision": best[3]} if best[3] is not None else {})}
            if members:
                print("RECIPE", json.dumps({"family": family_id, "order": order, "grouping": grouping,
                                            **({} if ancillas is None else {"ancillas": ancillas}), **recipe["members"]}), flush=True)
            elif len(circuits) == len(family["members"]):
                _write_family(family, suite, recipe, circuits, source_revision, out)


# --- tasks that admit mixtures ---

# For each task with mixtures, the baseline of the task it is a variant of whose formula it keeps: the lowest-T one.
MIXED_SOURCE = {
    "molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3": "baseline-h4-chain-8q-multirate",
    "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3": "baseline-heisenberg-chain-100q-bm4-certified",
    "lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3": "baseline-hubbard-chain-100q-bm4-certified",
    "lattice-evolution.heisenberg-ring-100q-t100-eps1e-3": "baseline-heisenberg-ring-100q-suzuki4-11216-steps-certified",
    "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3": "baseline-tfim-10x10-100q-suzuki4-certified",
    "lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3": "baseline-hubbard-10x5-100q-suzuki4-certified",
    "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3": "baseline-schwinger-truncated-100q-bm4-certified",
}
MIXED_TAGS = ["mixed-unitary"]
# The share of what is left of epsilon after the exact-rotation circuit's own error that the mixtures of a simulated
# baseline may take, all at one budget: the rest is room for the margin and the polar factors' rounding.
MIXED_ROOM = 0.999


def mixed_baseline_id(source_id):
    return f"{source_id}-mixed"


def _versions():
    return {"pygridsynth": version("pygridsynth"), "scipy": version("scipy")}


def _mixture_table(jobs, workers):
    """{key: mixture or None} for jobs [(key, phi, budget)], in parallel when workers > 1."""
    if workers > 1:
        import multiprocessing
        with multiprocessing.get_context("fork").Pool(workers) as pool:
            done = pool.map(_mixture_job, jobs, chunksize=1)
    else:
        done = [_mixture_job(j) for j in jobs]
    return dict(done)


_MIX_SYNTH = None


def _mixture_job(job):
    global _MIX_SYNTH
    _MIX_SYNTH = _MIX_SYNTH or GridSynth()
    key, phi, budget = job
    return key, mixed_words.rotation_mixture(_MIX_SYNTH, phi, budget)


def mixed_formula(source, workers=1):
    """The source formula with each word replaced by a mixture at that word's own budget, its word_error + word_slack.

    A term keeps its word when no mixture with fewer T gates meets the budget. Each term's error can then only fall,
    so the certificate is at most the source's.
    """
    jobs = sorted({(c, w) for f in source.factors for _, _, c, w in f if mixtures.t_count(w)})
    table = _mixture_table([((c, w), 2.0 * c, certified.word_error(w, c) + certified.word_slack(w)) for c, w in jobs],
                           workers)

    def pick(c, w):
        mix = table.get((c, w))
        return mix if mix is not None and mix.max_t < mixtures.t_count(w) else w
    return certified.Formula(source.steps, source.order, [[(x, z, c, pick(c, w)) for x, z, c, w in f]
                                                         for f in source.factors])


class _SlotSynth:
    """A synth that records each rotation's angle and returns a placeholder gate for it, one per distinct angle."""

    def __init__(self):
        self.angles = {}

    def synthesize_rz(self, theta, precision=None):
        th = math.remainder(theta, 2.0 * math.pi)
        k = round(th / (math.pi / 4.0))
        if abs(th - k * math.pi / 4.0) < 1e-13:
            return GridSynth.EXACT[k % 8]
        name = self.angles.setdefault(round(th, 13), f"@{len(self.angles)}")
        return (name,)


def _slot_circuit(task, source_recipe):
    """The source's circuit with each rotation a placeholder: (circuit, {placeholder: angle})."""
    synth = _SlotSynth()
    circ = build_trotter_circuit(task, synth, steps=source_recipe["steps"], precision=None,
                                 variant=source_recipe["variant"],
                                 small_term_threshold=source_recipe.get("small_term_threshold"))
    return circ, {name: th for th, name in synth.angles.items()}


def _exact_slot_error(task, circ, angles):
    """d of the circuit with every placeholder an exact rotation, and the number of rotations."""
    def rz_matrix(th):
        return np.diag(np.exp([-0.5j * th, 0.5j * th]))
    gates = [(verify.Polar(rz_matrix(angles[g[0]])), (g[1],)) if str(g[0]).startswith("@") else (g[0], tuple(g[1:]))
             for g in circ["gates"]]
    V, idx, _ = verify.simulate_isometry(circ["n_qubits"], task["target_qubits"], gates)
    err = verify.phase_invariant_isometry_error(V, idx, verify.target_unitary(task))
    return err["achieved_error"], sum(1 for g in circ["gates"] if str(g[0]).startswith("@"))


def mixed_circuit(task, source_recipe, budget, workers=1):
    """The source's circuit with each rotation a mixture at `budget`: {"task_id", "n_qubits", "gates"}."""
    circ, angles = _slot_circuit(task, source_recipe)
    table = _mixture_table([(name, th, budget) for name, th in sorted(angles.items())], workers)
    missing = [n for n, m in table.items() if m is None]
    if missing:
        raise RuntimeError(f"no mixture within {budget:.3e} for {len(missing)} rotations")
    gates = [["MIX", g[1], table[g[0]]] if str(g[0]).startswith("@") else g for g in circ["gates"]]
    return {"submission_id": "baseline", "task_id": task["id"], "n_qubits": circ["n_qubits"], "gates": gates}


def _mixed_envelope(task, suite, sid, source_env, recipe, text, method):
    return {
        "schema_version": "0.1.0", "challenge_id": verify.CHALLENGE_ID, "challenge_version": suite["version"],
        "track_id": task["track"], "task_ids": [f"{task['id']}@{suite['version']}"], "submission_id": sid,
        "authors": [BASELINE_AUTHOR], "baseline": True,
        "method": {"name": method, "tags": sorted(set(source_env["method"]["tags"]) | set(MIXED_TAGS))},
        "recipe": recipe,
        "artifact": {"kind": "synthesis-circuit", "path": verify.CIRCUIT_FILE,
                     "sha256": verify.sha256_bytes(text.encode("ascii"))},
        "provenance": {"source_repository": "https://github.com/unitaryfoundation/synthesis-challenge",
                       "source_revision": recipe.pop("_source_revision")},
    }


def mixed_submission(task, suite, recipe, source_revision, workers=1):
    """(id, {file name: text}) of the baseline of a task with mixtures, from its recipe."""
    source = recipe["mixed_from"]
    source_env = json.loads((SUBMISSIONS / source / verify.ENVELOPE_FILE).read_text())
    parent, _ = verify.load_task(task["mixed_variant_of"])
    sid = mixed_baseline_id(source)
    if task.get("check") == "bound":
        formula = mixed_formula(_certified_from_recipe(parent, recipe["source_recipe"]), workers)
        text = certified.dumps(task["id"], formula)
        method = source_env["method"]["name"] + "; each rotation a mixture of gridsynth words, drawn afresh on every use"
    else:
        circ = mixed_circuit(task, recipe["source_recipe"], recipe["rotation_budget"], workers)
        text = verify.dumps_circuit(task["id"], circ["n_qubits"], circ["gates"])
        method = source_env["method"]["name"] + "; each rotation a mixture of gridsynth words, drawn afresh on every use"
    env = _mixed_envelope(task, suite, sid, source_env, {**recipe, "_source_revision": source_revision}, text, method)
    return sid, {verify.CIRCUIT_FILE: text, verify.ENVELOPE_FILE: json.dumps(env, indent=1, ensure_ascii=False) + "\n"}


def mixed_recipe(task, workers=1):
    """The recipe of the baseline of a task with mixtures: its source, and for a simulated task the one budget."""
    parent_id = task["mixed_variant_of"]
    source = MIXED_SOURCE[parent_id]
    source_env = json.loads((SUBMISSIONS / source / verify.ENVELOPE_FILE).read_text())
    rec = {"script": "baselines/baselines.py", "mixed_from": source,
           "source_recipe": {k: v for k, v in source_env["recipe"].items() if k != "script"},
           "generator": "baselines/mixed_words.py", "generator_settings": mixed_words.GENERATOR, **_versions(),
           "max_error_over_epsilon": MAX_ERROR_OVER_EPSILON}
    if task.get("check") == "bound":
        rec["mixture_budget"] = "word_error + word_slack of the word it replaces"
        return rec
    circ, angles = _slot_circuit(task, rec["source_recipe"])
    d, rotations = _exact_slot_error(task, circ, angles)
    room = MAX_ERROR_OVER_EPSILON * task["epsilon"] - d
    if room <= 0:
        raise RuntimeError(f"{task['id']}: the source's formula alone has error {d:.3e}")
    # One budget for every rotation, rounded down to four significant figures so that the recipe reads plainly.
    budget = float(f"{MIXED_ROOM * room / rotations:.4g}")
    while budget * rotations > MIXED_ROOM * room:
        budget = float(f"{budget * 0.9999:.4g}")
    print(f"  exact-rotation error {d:.4e}, {rotations} rotations, budget {budget:.4e} each", flush=True)
    rec["rotation_budget"] = budget
    return rec


def run_mixed(task_id, source_revision, workers=1, out=SUBMISSIONS):
    suite, (task, _) = verify.load_suite(), verify.load_task(task_id)
    if not task.get("mixtures"):
        raise SystemExit(f"{task_id} does not admit mixtures")
    recipe = mixed_recipe(task, workers)
    sid, files = mixed_submission(task, suite, recipe, source_revision, workers)
    (out / sid).mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / sid / name).write_text(text)
    r = verify.verify_submission_dir(out / sid)
    print(f"  {sid}: {'passed' if r['passed'] else 'FAILED: ' + str(r['reason'])}"
          + (f", {verify.figures(r)}" if r["passed"] else ""), flush=True)


def baseline_dirs():
    for d in sorted(SUBMISSIONS.glob("*/")):
        env_path = d / verify.ENVELOPE_FILE
        if env_path.is_file() and json.loads(env_path.read_text()).get("baseline") is True:
            yield d


def rebuild(ids=None, write=False, workers=1, skip_mixed=False):
    """Rebuild each baseline circuit from its recorded recipe and compare it byte for byte.

    With write=True, rewrite circuit.txt and the envelope's artifact.sha256
    instead of comparing: for a change of the circuit format, where the
    circuit is the same and only its text changes.

    A baseline of a task with mixtures synthesises a mixture for each of its
    distinct rotations, which takes minutes; skip_mixed leaves those out.
    """
    synth = GridSynth()
    bad = []
    for d in baseline_dirs():
        if ids and d.name not in ids:
            continue
        env = json.loads((d / verify.ENVELOPE_FILE).read_text())
        rec = env["recipe"]
        suite = verify.load_suite()
        accepted_versions = verify.accepted_suite_versions(suite)
        if rec.get("check") == "arithmetic":  # the arithmetic track's own builders, from the pilots' recipes
            import arith_baselines
            if rec.get("numpy") != version("numpy"):  # recorded at creation; the entry is immutable, the rebuild decides
                print(f"{d.name}: recorded with numpy {rec.get('numpy')!r}, rebuilding with {version('numpy')}",
                      flush=True)
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            got = arith_baselines.reproduces(task, rec, (d / verify.CIRCUIT_FILE).read_text())
            print(f"{d.name}: {got or 'DIFFERS'}", flush=True)
            bad += [] if got else [d.name]
            continue
        if rec.get("check") == "block-encoding":  # the block-encoding track's own builders
            import be_baselines
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            if task["system_qubits"] > be_baselines.HEAVY_QUBITS and not ids:  # minutes to write: rebuild it by id
                print(f"{d.name}: skipped, {task['system_qubits']} system qubits", flush=True)
                continue
            raw = verify.read_entry_circuit(d, (d / verify.ENVELOPE_FILE).read_bytes())  # or the artifact by hash
            if isinstance(raw, str):
                raise SystemExit(f"{d.name}: {raw}")
            got = be_baselines.reproduces(task, rec, raw.decode("ascii"))
            print(f"{d.name}: {got or 'DIFFERS'}", flush=True)
            bad += [] if got else [d.name]
            continue
        if "mixed_from" in rec and skip_mixed:
            continue
        if "mixed_from" in rec:
            # pygridsynth decides the gate words, so it must match; scipy is recorded at creation and the entry is
            # immutable, so a later scipy is reported and the byte-for-byte rebuild decides.
            if rec.get("pygridsynth") != version("pygridsynth"):
                raise SystemExit(f"{d.name}: recorded pygridsynth {rec.get('pygridsynth')!r} is not installed")
            if rec.get("scipy") != version("scipy"):
                print(f"{d.name}: recorded with scipy {rec.get('scipy')!r}, rebuilding with {version('scipy')}",
                      flush=True)
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            _, files = mixed_submission(task, {**suite, "version": env["challenge_version"]},
                                        {k: v for k, v in rec.items()}, env["provenance"]["source_revision"],
                                        workers=workers)
            same = all((d / name).read_bytes() == text.encode() for name, text in files.items())
            print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
            bad += [] if same else [d.name]
            continue
        if rec.get("check") == "bound":
            if rec.get("pygridsynth") != version("pygridsynth"):
                raise SystemExit(f"{d.name}: recorded pygridsynth {rec.get('pygridsynth')!r} is not installed")
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            text = certified.dumps(task["id"], _certified_from_recipe(task, rec))
            same = (d / verify.CIRCUIT_FILE).read_bytes() == text.encode()
            print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
            bad += [] if same else [d.name]
            continue
        if "family_id" in env:
            family = verify.load_family(suite, env["family_id"])
            fam_synth, gate_set = _family_synth(family)
            if gate_set == verify.CLIFFORD_T and rec.get("pygridsynth") != version("pygridsynth"):
                raise SystemExit(f"{d.name}: recorded pygridsynth {rec.get('pygridsynth')!r} is not installed")
            _, files = family_submission(
                family, {**suite, "version": env["challenge_version"]}, rec,
                {m["label"]: _family_circuit(m["task"], fam_synth, rec, m["label"]) for m in family["members"]},
                **env["provenance"])
            same = all((d / name).read_bytes() == text.encode() for name, text in files.items())
            print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
            bad += [] if same else [d.name]
            continue
        if rec.get("grouping") in LAYERED_GROUPINGS:
            if rec["pygridsynth"] != version("pygridsynth"):
                raise SystemExit(f"{d.name}: recorded pygridsynth {rec['pygridsynth']!r} is not installed")
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            _, files = layered_submission(task, {**suite, "version": env["challenge_version"]}, rec,
                                          _layered_from_recipe(task, rec),
                                          source_repository=env["provenance"]["source_repository"],
                                          source_revision=env["provenance"]["source_revision"])
            same = all((d / name).read_bytes() == text.encode() for name, text in files.items())
            print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
            bad += [] if same else [d.name]
            continue
        if rec.get("script") == "baselines/driven.py":  # a driven task's time-dependent Suzuki baselines
            import driven
            if rec["pygridsynth"] != version("pygridsynth"):
                raise SystemExit(f"{d.name}: recorded pygridsynth {rec['pygridsynth']!r} is not installed")
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            order = next(o for o, v in driven.VARIANTS.items() if v == rec["variant"])
            circ = driven.circuit(task, order, rec["steps"], synth, rec["rotation_precision"])
            same = verify.dumps_circuit(task["id"], circ["n_qubits"], circ["gates"]).encode() == (
                d / verify.CIRCUIT_FILE).read_bytes()
            print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
            bad += [] if same else [d.name]
            continue
        if rec.get("script") == "baselines/bosonic.py":  # split-operator baseline for lattice phi^4
            import bosonic
            if rec["pygridsynth"] != version("pygridsynth"):
                raise SystemExit(f"{d.name}: recorded pygridsynth {rec['pygridsynth']!r} is not installed")
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            circ = bosonic.circuit(task, rec["steps"], synth, rec["rotation_precision"],
                                   order=rec.get("order", 2), merge=rec.get("merge", True))
            same = verify.dumps_circuit(task["id"], circ["n_qubits"], circ["gates"]).encode() == (
                d / verify.CIRCUIT_FILE).read_bytes()
            print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
            bad += [] if same else [d.name]
            continue
        task_id, _, task_version = env["task_ids"][0].partition("@")
        # A rebuild only means something in the environment and a compatible suite version.
        if rec.get("pygridsynth") != version("pygridsynth"):
            raise SystemExit(f"{d.name}: recorded pygridsynth {rec.get('pygridsynth')!r} does not match "
                             f"{version('pygridsynth')!r}; a rebuild here would not test the recipe")
        env_version = env.get("challenge_version")
        if env_version not in accepted_versions or task_version != env_version:
            raise SystemExit(f"{d.name}: recorded version {env_version!r} / task version {task_version!r} "
                             f"does not match accepted suite versions {list(accepted_versions)!r}; "
                             "a rebuild here would not test the recipe")
        task, _ = verify.load_task(task_id)
        if rec.get("conserved_terms_once") is not None and \
                rec["conserved_terms_once"] != bool(conserved_single_qubit_terms(task)):
            raise SystemExit(f"{d.name}: recipe says conserved_terms_once={rec['conserved_terms_once']}, "
                             "but the task disagrees")
        circ = build_trotter_circuit(task, synth, steps=rec["steps"], precision=rec["rotation_precision"],
                                     variant=rec["variant"], small_term_threshold=rec.get("small_term_threshold"))
        text = verify.dumps_circuit(task["id"], circ["n_qubits"], circ["gates"])
        if write:
            (d / verify.CIRCUIT_FILE).write_text(text)
            env["artifact"]["sha256"] = verify.sha256_bytes(text.encode("ascii"))
            (d / verify.ENVELOPE_FILE).write_text(json.dumps(env, indent=1, ensure_ascii=False) + "\n")
            print(f"{d.name}: rewritten", flush=True)
            continue
        same = text.encode("ascii") == (d / verify.CIRCUIT_FILE).read_bytes()
        print(f"{d.name}: {'reproduced' if same else 'DIFFERS'}", flush=True)
        if not same:
            bad.append(d.name)
    if bad:
        raise SystemExit(f"{len(bad)} baseline(s) no longer reproduce from their recipe: {', '.join(bad)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", action="append", help="task id (repeatable); default all")
    ap.add_argument("--variant", action="append", choices=VARIANTS)
    ap.add_argument("--family", help="family id: tune its Suzuki baselines instead")
    ap.add_argument("--certified", metavar="TASK_ID", help="a task checked by a bound: tune its Suzuki baselines")
    ap.add_argument("--layered", metavar="TASK_ID", help="tune the baselines with diagonalised groups in parallel layers for this task")
    ap.add_argument("--order", type=lambda x: x if x in SPLITTINGS else int(x), action="append",
                    choices=(2, 4, *SPLITTINGS),
                    help="with --family or --certified: Suzuki formula of order 2 or 4, or the optimised fourth-order "
                         f"formula {BM4} (Blanes-Moan) or {O4} (Ostmeyer); default 2 and 4")
    ap.add_argument("--grouping", action="append")
    ap.add_argument("--ancillas", type=int, choices=(0, 1, 2),
                    help="with --family: run each group's rotations in parallel and share equal ones through this many ancillas")
    ap.add_argument("--member", action="append", help="with --family: tune only this member, and write nothing")
    ap.add_argument("--recipes", nargs="+", metavar="FILE",
                    help="with --family: write baselines from the RECIPE lines in these outputs of --member runs")
    ap.add_argument("--source-revision", default="unrecorded",
                    help="commit of this repository the tuning ran at, recorded in each submission.json")
    ap.add_argument("--mixed", metavar="TASK_ID", help="a task that admits mixtures: write its baseline")
    ap.add_argument("--workers", type=int, default=1, help="with --mixed or --rebuild: processes for the mixtures")
    ap.add_argument("--rebuild", nargs="*", metavar="SUBMISSION_ID",
                    help="rebuild baselines from their recipes and compare; default all")
    ap.add_argument("--write", action="store_true",
                    help="with --rebuild: rewrite circuit.txt and its hash instead of comparing (format changes)")
    args = ap.parse_args()
    if args.order and not (args.family or args.certified):
        ap.error("--order needs --family or --certified")
    if args.rebuild is not None:
        rebuild(args.rebuild, write=args.write, workers=args.workers)
    elif args.mixed:
        run_mixed(args.mixed, args.source_revision, args.workers)
    elif args.layered:
        run_layered(args.layered, args.grouping or (LAYERED, PAIRED), args.source_revision)
    elif args.certified:
        run_certified(args.certified, args.order or (2, 4), args.source_revision)
    elif args.family and args.recipes:
        family_from_recipes(args.family, args.recipes, args.source_revision)
    elif args.family:
        run_family(args.family, args.order or (2, 4), args.grouping, args.source_revision, args.member,
                   ancillas=args.ancillas)
    else:
        run(args.task, args.variant, args.source_revision)


if __name__ == "__main__":
    main()
