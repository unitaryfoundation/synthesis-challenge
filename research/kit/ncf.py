"""Non-Clifford Fusion (Li, Tang, Hovland and Liu, arXiv:2510.13573): rotations merged onto one qubit, then synthesised.

Two anticommuting Pauli strings, and their product if it is a term too, are conjugated by one Clifford onto Z and X
(and Y) of a single qubit. Their rotations then make one single-qubit unitary, which one word approximates. Strings
left over commute with each other and form a commuting group, whose rotations run in parallel. This module builds the
paper's single-qubit grouping (window w = 4) on the kit's terms, puts the groups in a symmetric product formula, and
synthesises each merged unitary with a synthesiser given as a function from a 2 x 2 unitary and a precision to a word.

The paper's own synthesiser is Trasyn (arXiv:2503.15843). `rz_axis` is a stand-in from this repository's own tools:
a merged unitary U is Rz(alpha) V, with V an axis word for the axis U^dag Z U, so about 3 + 2 = 5 log2(1/eps) T gates
where two gridsynth rotations cost 6 log2(1/eps) and a direct synthesis about 3 log2(1/eps).
"""

import math

import numpy as np

import baselines as b
import high_precision

from . import formulas, rotations
from . import groups as grouping

_R2 = math.sqrt(0.5)
MATRIX = {"I": np.eye(2) + 0j, "X": np.array([[0, 1], [1, 0]]) + 0j, "Y": np.array([[0, -1j], [1j, 0]]),
          "Z": np.diag([1, -1]) + 0j, "H": np.array([[1, 1], [1, -1]]) * _R2 + 0j, "S": np.diag([1, 1j]),
          "Sdg": np.diag([1, -1j]), "T": np.diag([1, np.exp(0.25j * math.pi)]),
          "Tdg": np.diag([1, np.exp(-0.25j * math.pi)])}


# --- Pauli strings as bits ---

def bits(p):
    return tuple(ch in "XY" for ch in p), tuple(ch in "YZ" for ch in p)


def letters(x, z):
    return "".join("IXZY"[a + 2 * c] for a, c in zip(x, z))


def product(p, q):
    """The string of p q, up to its phase."""
    (x1, z1), (x2, z2) = bits(p), bits(q)
    return letters([a ^ c for a, c in zip(x1, x2)], [a ^ c for a, c in zip(z1, z2)])


def anticommute(p, q):
    return not b._commute(p, q)


def independent(strings):
    """The indices of the strings independent of those before them, by Gaussian elimination over GF(2)."""
    basis, out = [], []
    for i, p in enumerate(strings):
        x, z = bits(p)
        v = int("".join("1" if c else "0" for c in x + z), 2)
        for r in basis:
            v = min(v, v ^ r)
        if v:
            basis.append(v)
            basis.sort(reverse=True)
            out.append(i)
    return out


# --- grouping ---

def group(terms, window=4):
    """(groups, kinds): the paper's single-qubit grouping of [(string, coefficient)], in the order given.

    Each pass takes the first anticommuting pair among the strings not yet grouped and fills a window of `window`
    strings with the first other ungrouped strings. Of the anticommuting pairs of independent strings in the window,
    the first whose product is also in the window becomes a group of three; if none, the first pair is a group of two.
    When no two strings left anticommute, they form one commuting group. kinds[i] is "fused" or "commuting".
    """
    left, groups, kinds = list(terms), [], []
    while True:
        pair = next(((i, j) for i in range(len(left)) for j in range(i + 1, len(left))
                     if anticommute(left[i][0], left[j][0])), None)
        if pair is None:
            break
        i, j = pair
        win = [i, j] + [k for k in range(len(left)) if k not in (i, j)][: window - 2]
        strings = [left[k][0] for k in win]
        gens = independent(strings)
        chosen = [i, j]
        for a in range(len(gens)):
            for c in range(a + 1, len(gens)):
                pa, pc = strings[gens[a]], strings[gens[c]]
                if anticommute(pa, pc):
                    third = product(pa, pc)
                    if third in strings:
                        chosen = [win[gens[a]], win[gens[c]], win[strings.index(third)]]
                        break
            else:
                continue
            break
        groups.append([left[k] for k in sorted(chosen)])
        kinds.append("fused")
        left = [term for k, term in enumerate(left) if k not in chosen]
    if left:
        groups.append(left)
        kinds.append("commuting")
    return groups, kinds


def support(g):
    return {q for p, _ in g for q, ch in enumerate(p) if ch != "I"}


def reorder(groups, kinds):
    """The paper's reordering for parallelism: after each group, pull up later groups on qubits disjoint from it.

    A group pulled past one it does not commute with changes the product, as any reordering of a product formula
    does; the formula's error is measured, not assumed.
    """
    todo, out = list(zip(groups, kinds)), []
    while todo:
        layer = [todo.pop(0)]
        used = set(support(layer[0][0]))
        for item in list(todo):
            s = support(item[0])
            if not s & used:
                layer.append(item)
                used |= s
                todo.remove(item)
        out += layer
    return [g for g, _ in out], [k for _, k in out]


# --- one fused group on one qubit ---

def conjugate(rows, name, *qs):
    """Apply one Clifford gate to rows [x bits, z bits, sign], in place, with the update rules of groups.diagonalise."""
    for row in rows:
        x, z, _ = row
        q = qs[-1]
        if name == "H":
            flip = x[q] and z[q]
            x[q], z[q] = z[q], x[q]
        elif name == "S":
            flip = x[q] and z[q]
            z[q] ^= x[q]
        else:
            c = qs[0]
            flip = x[c] and z[q] and x[q] == z[c]
            x[q] ^= x[c]
            z[c] ^= z[q]
        row[2] *= -1 if flip else 1


def frame(strings):
    """(C, q, images): Clifford gates C, a qubit q, and per string (sign, letter) with C P C^dag = sign letter_q.

    The strings must pairwise anticommute (two or three of them, the third the product of the first two).
    """
    n = len(strings[0])
    rows = [[[ch in "XY" for ch in p], [ch in "YZ" for ch in p], 1] for p in strings]
    gates = []

    def apply(name, *qs):
        gates.append([name, *qs])
        conjugate(rows, name, *qs)

    first, _ = grouping.diagonalise([strings[0]])
    for g in first:
        apply(*g)
    q = next(k for k in range(n) if rows[0][1][k])
    x, z, _ = rows[1]
    for k in range(n):
        if k == q or not (x[k] or z[k]):
            continue
        if x[k] and z[k]:  # Y -> X
            apply("S", k)
        elif z[k]:  # Z -> X
            apply("H", k)
        apply("CNOT", q, k)
    images = []
    for x, z, sign in rows:
        others = [k for k in range(n) if k != q and (x[k] or z[k])]
        if others:
            raise ValueError("the strings of a fused group do not all reach one qubit")
        images.append((sign, "IXZY"[x[q] + 2 * z[q]]))
    return gates, q, images


def fused_unitary(images, pieces, members):
    """The 2 x 2 unitary of the pieces [(forwards, time)], each the members' rotations in order or reversed."""
    U = np.eye(2, dtype=complex)
    for forwards, dt in pieces:
        order = range(len(members)) if forwards else reversed(range(len(members)))
        for m in order:
            (sign, letter), c = images[m], members[m][1]
            a = sign * c * dt
            U = (math.cos(a) * np.eye(2) - 1j * math.sin(a) * MATRIX[letter]) @ U
    return U


# --- synthesis of a 2 x 2 unitary ---

def word_matrix(word):
    U = np.eye(2, dtype=complex)
    for g in word:  # time order
        U = MATRIX[g] @ U
    return U


def distance(U, V):
    """min over phases of the spectral norm of U - e^(i phi) V, for 2 x 2 unitaries."""
    W = U.conj().T @ V
    w = np.linalg.eigvals(W / np.sqrt(np.linalg.det(W)))
    a = abs(float(np.angle(w[0])))
    a = min(a, abs(math.pi - a))  # the two lifts to SU(2) differ by -1, a phase
    return 2 * math.sin(a / 2)


def exact(U, precision):
    """A stand-in that returns the unitary itself, for the formula's own error."""
    return ("U2", U)


def rz_axis(synth=None):
    """A synthesiser of U as Rz(alpha) V: an axis word V for U^dag Z U, then gridsynth for the rest."""
    synth = synth or rotations.GridSynth()

    def make(U, precision):
        n = U.conj().T @ MATRIX["Z"] @ U
        axis = (n[0, 1].real, -n[0, 1].imag, n[0, 0].real)  # n = ax X + ay Y + az Z
        V = tuple(rotations.axis_word(tuple(float(round(a, 15)) for a in axis), precision / 2))
        D = U @ word_matrix(V).conj().T  # diagonal up to the axis error
        alpha = float(np.angle(D[1, 1]) - np.angle(D[0, 0]))
        return V + tuple(synth.synthesize_rz(alpha, precision / 2))
    return make


# --- the circuit ---

def schedule(n_groups, t, steps, formula):
    """[[group, [(forwards, time), ...]], ...] in time order, with neighbouring factors of one group merged."""
    ramps = list(formulas.FORMULAS[formula][1] if isinstance(formula, str) else formula)
    if len(ramps) % 2:
        ramps.append(0.0)
    out = []
    for j, c in enumerate(ramps * steps):
        order = range(n_groups) if j % 2 == 0 else reversed(range(n_groups))
        for k in order:
            dt = c * t / steps
            if abs(dt) < 1e-14 * abs(t):
                continue
            if out and out[-1][0] == k:
                out[-1][1].append((j % 2 == 0, dt))
            else:
                out.append([k, [(j % 2 == 0, dt)]])
    return out


def sweep(task, window=4, reorder_groups=True):
    """(once, groups, kinds) for a task: the terms applied once as in groups.partition, then the paper's grouping."""
    once = high_precision.conserved(task)
    done = {p for p, _ in once}
    rest = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done]
    gs, kinds = group(rest, window)
    if reorder_groups:
        gs, kinds = reorder(gs, kinds)
    return once, gs, kinds


def circuit(task, fuse, synth, *, formula, steps, precision=None, window=4, reorder_groups=True, plan=None):
    """The circuit of `steps` steps of `formula` over NCF groups, for an uncontrolled task.

    `fuse(U, precision)` turns a 2 x 2 unitary into a word (or `exact`), `synth` makes the Rz words of the commuting
    groups. A gate ["U2", q, U] is an exact single-qubit unitary, for `errors`-style checks of the formula alone.
    """
    if task["controlled"]:
        raise ValueError("the pilot builds NCF for uncontrolled tasks")
    t, n = float(task["t"]), task["target_qubits"]
    once, gs, kinds = plan or sweep(task, window, reorder_groups)
    frames = [frame([p for p, _ in g]) if kind == "fused" else None for g, kind in zip(gs, kinds)]
    gates = formulas.exponential(once, t, synth, precision) if once else []
    for k, pieces in schedule(len(gs), t, steps, formula):
        if kinds[k] == "commuting":
            gates += formulas.exponential(gs[k], math.fsum(dt for _, dt in pieces), synth, precision)
            continue
        C, q, images = frames[k]
        U = fused_unitary(images, pieces, gs[k])
        word = fuse(U, precision)
        core = [["U2", q, word[1]]] if word and word[0] == "U2" else [[g, q] for g in word]
        gates += C + core + grouping.inverse(C)
    if not any(g[0] == "U2" for g in gates):
        gates = b.peephole_circuit(n, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"task_id": task["id"], "n_qubits": n, "gates": gates}


def error(task, circuit):
    """The verifier's phase-invariant error of a circuit without ancillas that may hold exact ["U2", q, U] gates."""
    import verify

    V = unitary(circuit["n_qubits"], circuit["gates"])
    ph = np.sort(np.angle(np.linalg.eigvals(verify.target_unitary(task).conj().T @ V)))
    w = 2.0 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2.0 * math.pi]]))))
    return 2.0 * math.sin(w / 4.0)


def unitary(n, gates):
    """The 2^n unitary of gates that may hold ["U2", q, U] and ["RZ", q, angle], qubit 0 the most significant."""
    psi = np.eye(2 ** n, dtype=complex).reshape([2] * n + [2 ** n])
    for g in gates:
        if g[0] == "CNOT" or g[0] == "CZ":
            c, tq = g[1], g[2]
            psi = np.moveaxis(psi, (c, tq), (0, 1)).copy()
            if g[0] == "CNOT":
                psi[1] = psi[1][::-1].copy()
            else:
                psi[1, 1] *= -1
            psi = np.moveaxis(psi, (0, 1), (c, tq))
            continue
        q = g[1]
        if g[0] == "U2":
            M = g[2]
        elif g[0] == "RZ":
            M = np.diag([np.exp(-0.5j * g[2]), np.exp(0.5j * g[2])])
        else:
            M = MATRIX[g[0]]
        psi = np.moveaxis(np.tensordot(M, psi, axes=([1], [q])), 0, q)
    return psi.reshape(2 ** n, 2 ** n)
