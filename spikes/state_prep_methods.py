"""Methods for preparing structured states, compared under the check of `state_prep.py`. Not trusted code.

Targets: a Gaussian on n qubits, Dicke states, and the square roots of Pauli weights of a
hydrogen chain. Methods:

- `tree`: a tree of multiplexed Ry (Grover and Rudolph, arXiv:quant-ph/0208112), keeping only
  the largest Walsh coefficients of the angles;
- `matrix_product`: layers of two-qubit disentanglers from a matrix product state (Ran,
  arXiv:1908.07958), for real states;
- `fitted_tree`: the tree with all its angles fitted to the target together, then pruned;
- `fitted`: a circuit of Pauli rotations, grown one at a time by gradient (the idea of
  arXiv:1812.11173), with every angle fitted to the target;
- `dicke_chain`: Baertschi and Eidenbenz (arXiv:1904.07358), one weight at a time along a line;
- `dicke_split`: divide and conquer over halves (after arXiv:2112.12435), down to single qubits;
- `dicke_amplified`: a product state, whose weight-k part is amplified (arXiv:quant-ph/0005055),
  with equal rotations merged through their Hamming weight (Gidney, arXiv:1709.06648);
- `loaded_tree`: the tree with its angles loaded from a lookup (after Low, Kliuchnikov and
  Schaeffer, arXiv:1812.00954).

A circuit is a list of gates in which ("RY", q, angle) stands for a rotation. `tune` finds
the loosest shared rotation precision that passes.

    python spikes/state_prep_methods.py gaussian|dicke|weights|size|fit-gaussian|fit-dicke
"""

import argparse
import itertools
import math
import sys
import time

import numpy as np
import scipy.optimize

import state_prep as sp
import extsim
import oracles
import verify

EPS = 1e-3
_SYNTH = {}


def ry(q, theta):
    return ("RY", q, theta)


def words(ops, delta):
    """Replace each RY by a gridsynth word of precision delta."""
    if delta not in _SYNTH:
        _SYNTH[delta] = oracles.gridsynth_rz(delta)
    out = []
    for op in ops:
        if op[0] == "RY":
            word = _SYNTH[delta](op[2], op[1])
            if word:
                out += [("Sdg", op[1]), ("H", op[1]), *word, ("H", op[1]), ("S", op[1])]
        else:
            out.append(op)
    return out


def exact_error(n, ops, psi):
    """The error of a circuit without ancillas before its rotations are synthesised."""
    gates = []
    for op in ops:
        gates += ([("Sdg", (op[1],)), ("H", (op[1],)), (verify.Rz(op[2]), (op[1],)), ("H", (op[1],)), ("S", (op[1],))]
                  if op[0] == "RY" else [(op[0], tuple(op[1:]))])
    v = verify.simulate_isometry(n, 0, gates)[0].reshape(len(psi), -1)
    overlap = np.vdot(psi, v[:, 0])
    v[:, 0] -= overlap / abs(overlap) * psi
    return float(np.linalg.norm(v))


def undo(ops):
    """The adjoint, where AND and AND_UNC swap places."""
    swap = {"AND": "AND_UNC", "AND_UNC": "AND", **oracles.INV}
    return [("RY", op[1], -op[2]) if op[0] == "RY" else (swap.get(op[0], op[0]), *op[1:]) for op in reversed(ops)]


def rotations(ops):
    """Rotations that are not multiples of pi/4, which need no synthesis."""
    return sum(op[0] == "RY" and abs(math.remainder(op[2], math.pi / 4)) > 1e-12 for op in ops)


def tune(n, n_sys, ops, psi, *, measured=False, grid=None, **kw):
    """The cheapest passing circuit over a grid of precisions: (figures, receipt, flat gates), or None."""
    if grid is None:
        grid = 10.0 ** -np.arange(2.5, 6.01, 0.125)
    best, lo, hi = None, 0, len(grid)
    while lo < hi:  # bisection: the error, and the live amplitudes, are close to monotone in the precision
        mid = (lo + hi) // 2
        flat = sp.flatten(words(ops, float(grid[mid])), measured)
        r = sp.check(n_sys, n - n_sys, flat, psi, 0.98 * EPS, **kw)
        if r["passed"]:
            best, hi = (sp.figures(n, n_sys, flat), {**r, "delta": float(grid[mid])}, flat), mid
        else:
            lo = mid + 1
    return best


# --- rotation tree ---

def walsh(a):
    """Walsh coefficients c with a[j] = sum_g (-1)^(j.g) c[g]."""
    a, h = np.array(a, dtype=float), 1
    while h < len(a):
        v = a.reshape(-1, 2, h)
        a = np.stack([v[:, 0] + v[:, 1], v[:, 0] - v[:, 1]], axis=1).reshape(-1)
        h *= 2
    return a / len(a)


def tree_angles(psi):
    n = int(math.log2(len(psi)))
    out = []
    for lev in range(n):
        m = np.square(psi).reshape(1 << lev, 2, -1).sum(axis=2)
        out.append(2 * np.arctan2(np.sqrt(m[:, 1]), np.sqrt(m[:, 0])))
    return out


def tree_state(coeffs):
    v = np.ones(1)
    for c in coeffs:
        a = walsh(c) * len(c)
        v = np.stack([v * np.cos(a / 2), v * np.sin(a / 2)], axis=1).reshape(-1)
    return v


def tree(psi, budget):
    """The multiplexed-Ry tree with the fewest rotations, taken by size, that stays within `budget` of psi."""
    coeffs = [walsh(a) for a in tree_angles(psi)]
    flat = np.concatenate(coeffs)
    order = np.argsort(-np.abs(flat), kind="stable")
    cuts = np.cumsum([len(c) for c in coeffs])[:-1]

    def kept(m):
        x = np.zeros_like(flat)
        x[order[:m]] = flat[order[:m]]
        return np.split(x, cuts)
    lo, hi = 1, len(flat)
    while lo < hi:
        mid = (lo + hi) // 2
        if np.linalg.norm(tree_state(kept(mid)) - psi) <= budget:
            hi = mid
        else:
            lo = mid + 1
    ops = []
    for lev, c in enumerate(kept(lo)):
        parity = 0
        for i in range(len(c)):
            g = i ^ (i >> 1)  # Gray order, so neighbouring parities differ in few bits
            if abs(c[g]) < 1e-14:
                continue
            ops += [("CNOT", lev - 1 - b, lev) for b in range(lev) if (g ^ parity) >> b & 1]
            ops.append(ry(lev, float(c[g])))
            parity = g
        ops += [("CNOT", lev - 1 - b, lev) for b in range(lev) if parity >> b & 1]
    return ops


# --- real state vectors, for fitting ---

def apply_1q(v, q, U):
    v = v.reshape(1 << q, 2, -1)
    return np.stack([U[0, 0] * v[:, 0] + U[0, 1] * v[:, 1], U[1, 0] * v[:, 0] + U[1, 1] * v[:, 1]], axis=1).reshape(-1)


def rotation(t):
    return np.array([[math.cos(t / 2), -math.sin(t / 2)], [math.sin(t / 2), math.cos(t / 2)]])


# --- matrix product state ---

MAGIC = [("S", 0), ("S", 1), ("H", 1), ("CNOT", 1, 0)]  # turns SU(2) x SU(2) into SO(4)


def _gates_matrix(ops):
    return extsim.simulate(2, ops)


def two_qubit(G, a, b):
    """A real 4x4 rotation G as gates on (a, b): two CNOTs and at most six rotations."""
    M = _gates_matrix(MAGIC)
    K = M @ G @ M.conj().T  # a product A x B
    T = K.reshape(2, 2, 2, 2).transpose(0, 2, 1, 3).reshape(4, 4)
    u, s, vh = np.linalg.svd(T)
    if s[1] > 1e-9:
        raise ValueError("not a rotation")
    ops = [(g[0], *[(a, b)[q] for q in g[1:]]) for g in MAGIC]
    for q, A in ((a, u[:, 0].reshape(2, 2)), (b, vh[0].reshape(2, 2))):
        A = A / np.sqrt(np.linalg.det(A) + 0j)
        # A = Rz(x) Ry(t) Rz(y); each Rz is an RY between Cliffords, so only one kind is synthesised.
        t = 2 * math.atan2(abs(A[1, 0]), abs(A[0, 0]))
        total = 2 * np.angle(A[1, 1]) if abs(A[1, 1]) > 1e-12 else 0.0
        diff = 2 * np.angle(A[1, 0]) if abs(A[1, 0]) > 1e-12 else 0.0
        x, y = (total + diff) / 2, (total - diff) / 2
        for kind, ang in (("z", y), ("y", t), ("z", x)):
            if abs(ang) > 1e-12:
                ops += [ry(q, ang)] if kind == "y" else [("H", q), ("S", q), ry(q, ang), ("Sdg", q), ("H", q)]
    return ops + undo([(g[0], *[(a, b)[q] for q in g[1:]]) for g in MAGIC])


def _layer(v, n):
    """Two-qubit gates (q, G) whose staircase prepares the bond-2 truncation of v."""
    tensors, rest = [], v.reshape(1, -1)
    for _ in range(n - 1):
        u, s, vh = np.linalg.svd(rest.reshape(len(rest) * 2, -1), full_matrices=False)
        k = min(2, len(s))
        tensors.append(u[:, :k].reshape(-1, 2, k))
        rest = s[:k, None] * vh[:k]
    tensors.append((rest / np.linalg.norm(rest)).reshape(-1, 2, 1))
    # Canonical from the right, so that qubit q hands the bond to q + 1.
    for i in range(n - 1, 0, -1):
        l, p, r = tensors[i].shape
        u, s, vh = np.linalg.svd(tensors[i].reshape(l, p * r), full_matrices=False)
        tensors[i] = vh.reshape(-1, p, r)
        tensors[i - 1] = np.einsum("lpk,kj,j->lpj", tensors[i - 1], u, s)
    tensors[0] /= np.linalg.norm(tensors[0])
    gates = []
    for q in range(n - 1):
        t = tensors[q]
        if q == n - 2:
            t = np.einsum("lpk,krj->lprj", t, tensors[n - 1]).reshape(len(t), 2, 2)
        iso = np.zeros((4, t.shape[0]))  # bond on qubit q in, (q, bond on q + 1) out
        for l in range(t.shape[0]):
            iso[:, l] = np.pad(t[l], ((0, 0), (0, 2 - t.shape[2]))).reshape(-1)
        full = np.linalg.qr(np.hstack([iso, np.eye(4)]))[0]
        full[:, :iso.shape[1]] = iso
        G = np.zeros((4, 4))
        G[:, [0, 2][:iso.shape[1]]] = iso  # the input |bond, 0>
        G[:, [c for c in range(4) if c not in [0, 2][:iso.shape[1]]]] = full[:, iso.shape[1]:]
        if np.linalg.det(G) < 0:
            G[:, 3] *= -1
        gates.append((q, G))
    return gates


def matrix_product(psi, layers):
    """Layers of disentanglers: each prepares the bond-2 truncation of what the later ones leave."""
    n, v = int(math.log2(len(psi))), np.array(psi, dtype=float)
    stack = []
    for _ in range(layers):
        gates = _layer(v, n)
        stack.append(gates)
        for q, G in reversed(gates):
            v = (G.T @ v.reshape(1 << q, 4, -1).transpose(1, 0, 2).reshape(4, -1)).reshape(4, 1 << q, -1)
            v = v.transpose(1, 0, 2).reshape(-1)
    return [g for gates in reversed(stack) for q, G in gates for g in two_qubit(G, q, q + 1)]


# --- fitted circuits ---

class Generator:
    """exp(-i t P / 2) for a Pauli string P with an odd number of Ys: real, and one rotation."""

    def __init__(self, n, pauli):  # pauli: {qubit: letter}
        self.pauli, idx = pauli, np.arange(1 << n)
        flip = sum(1 << (n - 1 - q) for q, c in pauli.items() if c in "XY")
        sign = np.ones(1 << n)
        for q, c in pauli.items():
            if c in "YZ":
                sign *= 1 - 2.0 * (idx >> (n - 1 - q) & 1)
        ys = sum(c == "Y" for c in pauli.values())
        # -i P |x> = -i (i)^ys (-1)^(x on Y, Z) |x ^ flip>
        self.src, self.sign = idx ^ flip, sign[idx ^ flip] * ((-1j) * 1j ** ys).real

    def act(self, v):
        return self.sign * v[self.src]

    def rotate(self, v, t):
        return math.cos(t / 2) * v + math.sin(t / 2) * self.act(v)

    def gates(self, t):
        """One qubit with a Y carries the rotation, the others are folded onto it."""
        q = next(q for q, c in self.pauli.items() if c == "Y")
        fold = []
        for p, c in self.pauli.items():
            if p != q:
                fold += {"Z": [("CNOT", p, q)], "X": [("H", p), ("CNOT", p, q)],
                         "Y": [("Sdg", p), ("H", p), ("CNOT", p, q)]}[c]
        # CNOT(p, q) takes Y_q to Z_p Y_q.
        return fold + [ry(q, t)] + undo(fold)


def overlap_and_gradient(thetas, gens, start, psi):
    states = [start]
    for g, t in zip(gens, thetas):
        states.append(g.rotate(states[-1], t))
    lam, grad = psi, np.zeros(len(gens))
    f = float(psi @ states[-1])
    for i in range(len(gens) - 1, -1, -1):
        grad[i] = 0.5 * float(lam @ gens[i].act(states[i + 1]))
        lam = gens[i].rotate(lam, -thetas[i])
    return f, grad


def refit(thetas, gens, start, psi):
    def loss(t):
        f, g = overlap_and_gradient(t, gens, start, psi)
        return 1e4 * (1 - f), -1e4 * g
    r = scipy.optimize.minimize(loss, thetas, jac=True, method="L-BFGS-B",
                                options={"maxiter": 400, "ftol": 1e-13, "gtol": 1e-7, "maxcor": 40})
    return r.x, math.sqrt(max(0.0, 2 * r.fun / 1e4))


def pool(n, most):
    out = [{q: "Y"} for q in range(n)]
    for m in range(2, most + 1):
        for qs in itertools.combinations(range(n), m):
            out += [dict(zip(qs, s)) for s in itertools.product("XYZ", repeat=m) if s.count("Y") % 2]
    return [Generator(n, p) for p in out]


def staircase(psi, layers, kinds, seconds):
    """Layers of nearest-neighbour rotations fitted from random starts: (rotations, starts, best error)."""
    n, rng, stop = int(math.log2(len(psi))), np.random.default_rng(0), time.time() + seconds
    gens = [Generator(n, {x: c for x, c in ((q, k[0]), (q + 1, k[1])) if c != "I"})
            for _ in range(layers) for q in range(n - 1) for k in kinds] + [Generator(n, {n - 1: "Y"})]
    start, errs = np.full(1 << n, 2.0 ** (-n / 2)), []
    while not errs or time.time() < stop:
        errs.append(refit(rng.normal(size=len(gens)) * 0.2, gens, start, psi)[1])
    return len(gens), len(errs), min(errs)


def fitted(psi, budget, max_rotations=60, seconds=60, log=None, plus=False):
    """Grow a circuit from |0> or |+> until its error is below `budget`. Returns (gates, error)."""
    n = int(math.log2(len(psi)))
    generators, start = pool(n, 2), np.full(1 << n, 2.0 ** (-n / 2)) if plus else np.eye(1, 1 << n)[0]
    gens, thetas, err, stop = [], np.zeros(0), 2.0, time.time() + seconds
    while err > budget and len(gens) < max_rotations and time.time() < stop:
        v = start
        for g, t in zip(gens, thetas):
            v = g.rotate(v, t)
        # The best single rotation after v reaches overlap hypot(<psi|v>, <psi|A v>).
        gain = [abs(float(psi @ g.act(v))) for g in generators]
        # Of the best three, keep the one that refits best.
        fits = [(*refit(np.append(thetas, 0.0), [*gens, generators[i]], start, psi), generators[i])
                for i in np.argsort(gain)[::-1][:3]]
        thetas, err, new = min(fits, key=lambda x: x[1])
        gens.append(new)
        if log is not None:
            log.append((len(gens), err))
    return [("H", q) for q in range(n) if plus] + [o for g, t in zip(gens, thetas) for o in g.gates(float(t))], err


def fitted_tree(psi, budget, seconds=60):
    """The truncated tree with all its angles refitted together, then the smallest dropped while the error allows.

    Returns (gates, error). The start is |+>, so only the deviation of each angle from pi/2 costs a rotation.
    """
    n = int(math.log2(len(psi)))
    items = []
    for lev, a in enumerate(tree_angles(psi)):
        c = walsh(a - math.pi / 2)
        for g in np.flatnonzero(np.abs(c) > 1e-4):
            items.append((abs(c[g]), lev, int(g), c[g]))
    items = sorted(sorted(items, reverse=True)[:150], key=lambda x: x[1:3])
    gens = [Generator(n, {lev: "Y", **{lev - 1 - b: "Z" for b in range(lev) if g >> b & 1}}) for _, lev, g, _ in items]
    start, stop = np.full(1 << n, 2.0 ** (-n / 2)), time.time() + seconds
    thetas, best = np.array([x[3] for x in items]), None
    drop = 0
    while time.time() < stop:
        keep = np.sort(np.argsort(-np.abs(thetas), kind="stable")[:len(thetas) - drop])
        trial = [gens[i] for i in keep]
        t, err = refit(thetas[keep], trial, start, psi)
        if err <= budget:
            gens, thetas, best = trial, t, err
            drop = max(1, len(gens) // 8)
        elif drop <= 1:
            break
        else:
            drop //= 2
    gates = [("H", q) for q in range(n)] + [o for g, t in zip(gens, thetas) for o in g.gates(float(t))]
    return gates, best if best is not None else err


def fitted_gaussian(psi, budget, **kw):
    """The mirror symmetry of the Gaussian is a Hadamard and CNOTs; the half on the other qubits is fitted."""
    n = int(math.log2(len(psi)))
    gates, err = fitted_tree(psi[1 << (n - 1):] * math.sqrt(2), budget, **kw)
    shifted = [("RY", g[1] + 1, g[2]) if g[0] == "RY" else (g[0], *[q + 1 for q in g[1:]]) for g in gates]
    # x below the middle is the mirror image: complement the other qubits where qubit 0 reads 0.
    return shifted + [("H", 0), ("X", 0), *[("CNOT", 0, q) for q in range(1, n)], ("X", 0)], err


# --- Dicke states ---

class Moves:
    """Exchange rotations on basis strings, each with the fewest controls that single out one string.

    `reach` holds every basis string that can occur, over all inputs of the block.
    """

    def __init__(self, wires, inputs, spare, ladder):
        """`spare` is the first ancilla. With `ladder`, ANDs reduce the controls to one; without, to two."""
        self.w, self.reach, self.ops = list(wires), set(inputs), []
        self.spare, self.ladder, self.used, self.cost = spare, ladder, 0, 0

    def move(self, s, t, stay, go):
        """|s> -> (stay |s> + go |t>) / norm, for strings that differ by one 1 moved from wire p to wire q."""
        m = len(self.w)
        p = next(i for i in range(m) if s[i] > t[i])
        q = next(i for i in range(m) if t[i] > s[i])
        if s not in self.reach or t in self.reach or sum(a != b for a, b in zip(s, t)) != 2:
            raise ValueError("a move needs a reachable source and a fresh target")
        others = [x for x in self.reach if x != s]
        # After CNOT(p, q), wire q reads the parity: a literal ("parity") is one more possible control.
        lits = [(i, s[i]) for i in range(m) if i not in (p, q)] + [(q, 1)]

        def holds(x, lit):
            return (x[p] ^ x[q] if lit[0] == q else x[lit[0]]) == lit[1]
        ctrl = next(c for k in range(len(lits) + 1) for c in itertools.combinations(lits, k)
                    if not any(all(holds(x, lit) for lit in c) for x in others))
        a, b = self.w[p], self.w[q]
        neg = [("X", self.w[i]) for i, v in ctrl if v == 0]
        theta = 2 * math.atan2(go, stay)
        self.ops += [("CNOT", a, b), *neg, *self._rotate(a, theta, [self.w[i] for i, _ in ctrl]), *neg,
                     ("CNOT", a, b)]
        self.reach.add(t)

    def _rotate(self, a, theta, ctrl):
        """|1> on a -> cos |1> + sin |0> where every control is 1, and nothing elsewhere."""
        if not ctrl:
            return [ry(a, -theta)]
        ops, ctrl = [], list(ctrl)
        self.cost += 100 * len(ctrl)
        while len(ctrl) > (1 if self.ladder else 2):
            x, y, t = ctrl.pop(0), ctrl.pop(0), self.spare + len(ops)
            self.used = max(self.used, len(ops) + 1)
            ops.append(("AND", x, y, t))
            ctrl.append(t)
        # Ry(-h) Z Ry(h) = Z Ry(2h), which takes |1> to -(sin |0> + cos |1>). The sign is undone on the controls.
        flip, sign = ([("CZ", ctrl[0], a)], [("Z", ctrl[0])]) if len(ctrl) == 1 else (ccz(*ctrl, a), [("CZ", *ctrl)])
        core = [ry(a, theta / 2), *flip, ry(a, -theta / 2), *sign]
        return ops + core + undo(ops)


def ccz(a, b, c):
    """Seven T gates, no ancilla."""
    return [("CNOT", b, c), ("Tdg", c), ("CNOT", a, c), ("T", c), ("CNOT", b, c), ("Tdg", c), ("CNOT", a, c),
            ("T", b), ("T", c), ("CNOT", a, b), ("T", a), ("Tdg", b), ("CNOT", a, b)]


def cheapest(wires, inputs, spare, ladder, plans):
    """The block with the fewest controls over all orders of its weights. A plan is a list of moves for one weight."""
    best = None
    for order in itertools.permutations(plans):
        b = Moves(wires, inputs, spare, ladder)
        for mv in itertools.chain(*order):
            b.move(*mv)
        if best is None or b.cost < best.cost:
            best = b
    return best


def dicke_chain(n, k, ladder=False):
    """Weights are peeled off one qubit at a time. Returns (total qubits, gates)."""
    ops, used = [("X", q) for q in range(n - k, n)], 0
    for m in range(n, 1, -1):  # the block on qubits 0..m-1 holds 0^(m-l) 1^l
        c = min(k, m - 1)
        wires = list(range(m - c - 1, m))
        size = c + 1
        weights = [k] if m == n else range(0, min(k, m) + 1)
        plans = [[((0,) * (size - l) + (1,) * l, (0,) * (size - l - 1) + (1,) * l + (0,),
                   math.sqrt(l / m), math.sqrt((m - l) / m))] for l in weights if 1 <= l < m]
        b = cheapest(wires, [(0,) * (size - l) + (1,) * l for l in weights if l <= size], n, ladder, plans)
        ops, used = ops + b.ops, max(used, b.used)
    return n + used, ops


def dicke_split(n, k, ladder=False, own=False):
    """The weight of a block, in unary on its first qubits, is divided over its two halves."""
    ops, used = [("X", q) for q in range(k)], [0]

    def split(first, m, weights, spare):
        if m == 1:
            return
        l = m // 2
        wires = list(range(first, first + m))

        def unary(w):
            return (1,) * w + (0,) * (m - w)

        def pair(a, b):
            return (1,) * a + (0,) * (l - a) + (1,) * b + (0,) * (m - l - b)
        left, right, plans = set(), set(), []
        for w in sorted(weights, reverse=True):
            a = min(w, l)
            split_at = [(x, w - x) for x in range(a, -1, -1) if w - x <= m - l]
            left |= {x for x, _ in split_at}
            right |= {y for _, y in split_at}
            size = [math.sqrt(math.comb(l, x) * math.comb(m - l, y)) for x, y in split_at]
            plans.append([(pair(*split_at[i]), pair(*split_at[i + 1]), size[i],
                           math.sqrt(sum(s * s for s in size[i + 1:]))) for i in range(len(split_at) - 1)])
        b = cheapest(wires, [unary(w) for w in weights], spare, ladder, [p for p in plans if p])
        ops.extend(b.ops)
        used[0] = max(used[0], spare - n + b.used)
        half = max(1, len(wires) // 2) if own else 0  # own ancillas let the two halves run at the same time
        split(first, l, left, spare)
        split(first + l, m - l, right, spare + half)
    split(0, n, {k}, n)
    return n + used[0], ops


def popcount(qubits, fresh):
    """Weight bits of `qubits`, lowest first: (gates, qubits that hold them). One AND per adder."""
    ops, out, col = [], [], list(qubits)
    while col:
        carry = []
        while len(col) > 1:
            if len(col) > 2:
                a, b, c = col.pop(0), col.pop(0), col.pop(0)
                t = next(fresh)
                ops += [("CNOT", c, a), ("CNOT", c, b), ("AND", a, b, t), ("CNOT", c, t), ("CNOT", a, c),
                        ("CNOT", b, c)]
                col.append(c)
            else:
                a, b = col.pop(0), col.pop(0)
                t = next(fresh)
                ops += [("AND", a, b, t), ("CNOT", a, b)]
                col.append(b)
            carry.append(t)
        out.append(col[0])
        col = carry
    return ops, out


def all_ones(qubits, fresh):
    """Flip the sign where every qubit reads 1, with a balanced tree of ANDs."""
    ops, q = [], list(qubits)
    while len(q) > 2:
        a, b, t = q.pop(0), q.pop(0), next(fresh)
        ops.append(("AND", a, b, t))
        q.append(t)
    return ops + [("CZ", *q)] + undo(ops)


def dicke_amplified(n, k, merge=True):
    """Equal rotations on every qubit, tuned so that a whole number of rounds lands on weight k."""
    def mass(p):
        return math.comb(n, k) * p ** k * (1 - p) ** (n - k)
    rounds = next(r for r in range(1, 50) if math.sin(math.pi / (4 * r + 2)) ** 2 <= mass(k / n))
    p = scipy.optimize.brentq(lambda p: mass(p) - math.sin(math.pi / (4 * rounds + 2)) ** 2, 1e-9, k / n, xtol=1e-15)
    theta, top = 2 * math.asin(math.sqrt(p)), n

    def scratch():
        nonlocal top
        for q in itertools.count(n):
            top = max(top, q + 1)
            yield q

    def product(sign):
        if not merge:
            return [ry(q, sign * theta) for q in range(n)]
        # Ry = S H Rz H Sdg on every qubit; equal Rz become one Rz per bit of the Hamming weight.
        turn = [g for q in range(n) for g in (("Sdg", q), ("H", q))]
        count, bits = popcount(range(n), scratch())
        phase = [g for i, b in enumerate(bits) for g in
                 (("H", b), ("S", b), ry(b, sign * theta * 2 ** i), ("Sdg", b), ("H", b))]
        return turn + count + phase + undo(count) + undo(turn)

    def mark():
        fresh = scratch()
        count, bits = popcount(range(n), fresh)
        neg = [("X", b) for i, b in enumerate(bits) if not k >> i & 1]
        return count + neg + all_ones(bits, fresh) + neg + undo(count)
    neg = [("X", q) for q in range(n)]
    A, B = product(1), product(-1)
    ops = list(A)
    for _ in range(rounds):
        ops += mark() + B + neg + all_ones(range(n), scratch()) + neg + A
    return top, ops


# --- loaded angles ---

def loaded_tree(psi, bits, direct, swap):
    """Levels below `direct` as multiplexed rotations; above, each angle is looked up to `bits` bits.

    With `swap`, two angles are loaded at once and the wanted one is swapped into
    place, which halves the lookups for `bits` more ancillas. Returns (total qubits, gates).
    """
    n, angles = int(math.log2(len(psi))), tree_angles(psi)
    ops = tree(tree_state([walsh(a) for a in angles[:direct]]), 1e-9)
    reg = [list(range(n + i * bits, n + (i + 1) * bits)) for i in range(1 + swap)]
    base = n + (1 + swap) * bits
    top = base
    for lev in range(direct, n):
        data = np.minimum(np.round(angles[lev] / math.pi * 2 ** bits), 2 ** bits - 1).astype(int)
        hi = list(range(lev - swap))
        work = list(range(base, base + len(hi) - 1))
        used = np.flatnonzero(data)[-1] + 1 if data.any() else 1  # later entries are zero and are not loaded

        def leaf(c, j):
            return [("CNOT", c, r[i]) for x, r in enumerate(reg) for i in range(bits)
                    if data[(j << swap) + x] >> (bits - 1 - i) & 1]
        load = oracles.unary_iteration(hi, work, math.ceil(used / (1 + swap)), leaf)
        tmp = base  # free again after the load
        if swap:
            for p, q in zip(*reg):
                load += [("CNOT", p, q), ("AND", lev - 1, q, tmp), ("CNOT", tmp, p), ("AND_UNC", lev - 1, q, tmp)]
        top = max(top, base + max(len(work), swap))
        turn = [ry(lev, math.pi * (1 - 2.0 ** -bits) / 2)]
        for i, b in enumerate(reg[0]):
            turn += [("CNOT", b, lev), ry(lev, -math.pi * 2.0 ** -(i + 2)), ("CNOT", b, lev)]
        ops += load + turn + undo(load)
    return top, ops


# --- comparisons ---

def report(name, n, n_sys, ops, psi, *, unitary=True, measured=False, **kw):
    out = []
    for m in [False] * unitary + [True] * measured:
        t = time.time()
        got = tune(n, n_sys, ops, psi, measured=m, **kw)
        if got is None:
            print(f"{name}: no precision passes", flush=True)
            continue
        f, r, flat = got
        t0 = time.time()
        sp.check(n_sys, n - n_sys, flat, psi, EPS, **{k: v for k, v in kw.items() if k != "grid"})
        print(f"{name}{' (measured)' if m else ''}: T-count {f['t_count']:,}, T-depth {f['t_depth']:,}, ancillas "
              f"{f['ancillas']}, gates {f['gates']:,}, rotations {rotations(ops)}, error {r['error']:.2e}, "
              f"work {r.get('work', 0):.2e}, check {time.time() - t0:.1f} s, tuning {t0 - t:.0f} s", flush=True)
        out.append((name, m, f, r, flat))
    return out


def gaussian_methods(n, seconds=60):
    psi = sp.gaussian(n)
    for b in (3e-4, 6e-4, 8e-4):
        report(f"tree, truncated to {b:g}", n, n, tree(psi, b), psi, method="dense")
    half = tree(psi[1 << (n - 1):] * math.sqrt(2), 6e-4)
    mirrored = ([("RY", g[1] + 1, g[2]) if g[0] == "RY" else (g[0], *[q + 1 for q in g[1:]]) for g in half]
                + [("H", 0), ("X", 0), *[("CNOT", 0, q) for q in range(1, n)], ("X", 0)])
    report("tree of one half, mirrored, truncated to 6e-4", n, n, mirrored, psi, method="dense")
    for layers in range(1, 7):
        ops = matrix_product(psi, layers)
        err = exact_error(n, ops, psi)
        print(f"matrix product, {layers} layers: {rotations(ops)} rotations, error {err:.2e} before synthesis")
        if err < 0.9 * EPS:
            report(f"matrix product, {layers} layers", n, n, ops, psi, method="dense")
            break
    for b in (3e-4, 6e-4, 8e-4):
        ops, err = fitted_gaussian(psi, b, seconds=seconds)
        if err > b:
            print(f"fitted to {b:g}: stopped at {rotations(ops)} rotations, error {err:.2e}")
        else:
            report(f"fitted to {b:g}", n, n, ops, psi, method="dense")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("part", choices=["gaussian", "dicke", "weights", "size", "fit-gaussian", "fit-dicke"])
    ap.add_argument("--qubits", type=int, default=16)
    ap.add_argument("--weight", type=int, default=4)
    ap.add_argument("--atoms", type=int, default=8)
    ap.add_argument("--seconds", type=float, default=60, help="time limit of one fit")
    a = ap.parse_args()
    if a.part == "gaussian":
        gaussian_methods(a.qubits, a.seconds)
    elif a.part == "size":
        for n in (10, 12, 14, 16, 18):
            psi = sp.gaussian(n)
            print(f"{n} qubits: {rotations(tree(psi, 5e-4))} rotations of {2 ** n - 1} within 5e-4")
    elif a.part == "dicke":
        n, k = a.qubits, a.weight
        psi = sp.dicke(n, k)
        for name, (m, ops) in {"chain": dicke_chain(n, k), "split": dicke_split(n, k),
                               "chain, ANDs": dicke_chain(n, k, True), "split, ANDs": dicke_split(n, k, True),
                               "split, ANDs, own ancillas": dicke_split(n, k, True, True),
                               "amplified": dicke_amplified(n, k),
                               "amplified, separate rotations": dicke_amplified(n, k, False)}.items():
            report(f"Dicke({n},{k}) {name}", m, n, ops, psi, measured=m > n)
    elif a.part == "fit-gaussian":
        n = a.qubits
        half = sp.gaussian(n)[1 << (n - 1):] * math.sqrt(2)
        print(f"one half of the Gaussian on {n} qubits; tree within 6e-4: {rotations(tree(half, 6e-4))} rotations")
        for layers, kinds in ((1, ("ZY", "YZ", "YI")), (1, ("ZY", "YZ", "YI", "XY")), (2, ("ZY", "YZ", "YI")),
                              (2, ("ZY", "YZ", "YI", "XY"))):
            m, starts, err = staircase(half, layers, kinds, a.seconds / 4)
            print(f"{layers} layers of {', '.join(kinds)}: {m} rotations, best of {starts} starts {err:.1e}", flush=True)
        log = []
        fitted(half, 5e-4, max_rotations=80, seconds=a.seconds, log=log, plus=True)
        print("grown:", " ".join(f"{m}:{e:.1e}" for m, e in log[9::10]))
    elif a.part == "fit-dicke":
        n, k, log = a.qubits, a.weight, []
        fitted(sp.dicke(n, k), 5e-4, max_rotations=200, seconds=a.seconds, log=log)
        print(f"Dicke({n},{k}): grown to {log[-1][0]} rotations, error {log[-1][1]:.2e}; split has "
              f"{rotations(dicke_split(n, k)[1])}, chain {rotations(dicke_chain(n, k)[1])}")
        print(" ".join(f"{m}:{e:.3f}" for m, e in log[4::5]))
    else:
        psi = sp.lcu_weights(a.atoms)
        n = int(math.log2(len(psi)))
        name, grid = f"weights of H{a.atoms} on {n} qubits", list(2.4e-4 * 2.0 ** -np.arange(0, 5.1, 0.5))
        for swap in (0, 1):
            m, ops = loaded_tree(psi, 12, 4, swap)
            report(f"{name}, loaded, swap {swap}", m, n, ops, psi, measured=True, grid=grid)
        ops = tree(psi, 3e-4)
        count = rotations(ops)
        if count <= 2500:
            report(f"{name}, tree", n, n, ops, psi, method="dense", grid=grid)
        else:  # over any gate cap considered: price it from a sample, without a check
            sample = [op for op in ops if op[0] == "RY"][-200:]
            f = sp.figures(n, n, words(sample, 1.5e-5))
            print(f"{name}, tree: {count} rotations, about {f['t_count'] * count / 200:,.0f} T gates and "
                  f"{len(ops) - count + f['gates'] * count / 200:,.0f} gates at precision 1.5e-5; not built")


if __name__ == "__main__":
    sys.exit(main())
