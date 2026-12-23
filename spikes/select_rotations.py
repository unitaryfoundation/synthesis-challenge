"""A checked error bound for block encodings whose SELECT applies basis rotations, at any width.

Prototype, not trusted code. `certify(circuit, terms, alpha)` bounds ||alpha B - A||
for the whole file, where B is the block with every block and work qubit in 0 and
A is given as Pauli terms. The entrant declares no angle, no ideal and no
factorization: the operator is derived from the gates and compared with A.

A circuit is a dict: n, block, system, pg (lists of qubits; every other qubit is a
work qubit, and so is pg), and ops. On top of the operations of `erasure.py`:

  ("BEGIN",) ... ("END",)              a rotation block on one system qubit
  ("SCOPE", (q, ...)) ... ("ENDSCOPE",) the part that touches the system, read off these qubits

Both are hints. What a block or a scope does is recomputed from its gates, so a
wrong hint can only cause a refusal or a looser bound.

THEOREM. Let the file be: H on the m block qubits, a middle part M, H on the block
qubits. Suppose that for every label j in {0,1}^m and system state s, with the work
qubits in 0, M gives |pi(j)> V_j|s> |0> on every measurement branch. Then
B = 2^-m sum_j V_j. If ||V_j - G_j|| <= d_j then

  ||alpha B - A|| <= || alpha 2^-m sum_j G_j - A || + alpha 2^-m sum_j d_j.

Proof: <0|H^m |pi(j)> = 2^(-m/2) for every j; then the triangle inequality. No split
into PREPARE, SELECT and an adjoint enters, so no 2 d_P + d_S.

How each hypothesis is checked:

1. Every qubit that is neither system nor pg holds a bit that is a function of the
   label. All 2^m values are tracked as one integer, exactly. Work qubits must end
   at 0. A measured qubit adds a phase per outcome, which must cancel for every
   label; a constant left over is refused too, since B has no free phase.
2. Clifford gates on the system are a frame C. A block on qubit q then acts as a
   function of the Pauli P = C^dag Z_q C. The frame must close to the identity, and
   its phase is computed.
3. A block is one of two kinds.
   - Word: Clifford+T on q, with controls from label bits. Its 2x2 matrix is built
     for every control value that occurs. The nearest diag(e^ia, e^ib) is the
     rotation it is taken to be; the distance is added to d_j.
   - Adder: a classical circuit on pg, control bits and clean carries, with q as a
     control only. Its whole truth table is checked to be x -> x + s mod 2^b. On
     the phase gradient state that is exactly the phase e^(2 pi i s / 2^b), so d_j
     does not grow.
4. P must be a product of two Majorana operators. Rotations about such P act on the
   2n Majorana operators by a 2n x 2n rotation matrix (Jozsa and Miyake,
   arXiv:0804.4050, theorem 3), so the product over a whole basis rotation is
   computed there, with no error added per block.
5. The matrix fixes the operator only up to sign: a turn by 2 pi is -1. So the
   rotations left at the end are cancelled in pairs as angles modulo 4 pi, never
   judged by the matrix. What does not cancel adds |angle| / 2 to d_j.
6. The controlled Paulis between basis rotations become polynomials in the Majorana
   operators, of degree 4 for a pair of number operators. Their weighted sum is
   compared with A coefficient by coefficient.
7. The phase gradient state is prepared by one-qubit words. With s_in and s_out the
   sines between it and what the words prepare and unprepare, the block moves by at
   most |1 - overlap| + s_in s_out and the leakage by s_in + s_out: M keeps the ideal
   state and its complement apart.

Steps 1, 2, 5 (adders) and the truth tables are exact integers. The rest is in
doubles, with the allowance of `rounding`.
"""

import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

SQ = math.sqrt(0.5)
MAT = {"H": np.array([[SQ, SQ], [SQ, -SQ]]), "X": np.array([[0, 1], [1, 0]]), "Z": np.diag([1, -1]),
       "Y": np.array([[0, -1j], [1j, 0]]), "S": np.diag([1, 1j]), "Sdg": np.diag([1, -1j]),
       "T": np.diag([1, SQ + SQ * 1j]), "Tdg": np.diag([1, SQ - SQ * 1j])}
CLASSICAL = {"X", "CNOT", "Z", "CZ", "AND", "AND_UNC", "MX", "Z_IF", "CZ_IF"}
MARKS = {"BEGIN", "END", "SCOPE", "ENDSCOPE"}
MAX_LABELS = 28
MAX_DEGREE = 4
RESIDUE = 1e-5  # a leftover word angle below this is dropped and added to the error


class Refused(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise Refused(why)


def qubits_of(op):
    if op[0] in MARKS:
        return ()
    return op[1:-1] if op[0] in ("Z_IF", "CZ_IF") else op[1:]


def t_count(ops):
    """Over the whole list, whatever the hints say. An AND is 4 T gates (arXiv:1709.06648)."""
    return sum(4 if op[0] == "AND" else op[0] in ("T", "Tdg") for op in ops)


# --- 1. bits as functions of the label ---

def _expand(v, p):
    size, bits = v
    while size < p:
        bits |= bits << (1 << size)
        size += 1
    return bits


def _pair(a, b):
    p = max(a[0], b[0])
    return p, _expand(a, p), _expand(b, p)


def xor(a, b):
    p, x, y = _pair(a, b)
    return p, x ^ y


def and_(a, b):
    p, x, y = _pair(a, b)
    return p, x & y


def same(a, b):
    _, x, y = _pair(a, b)
    return x == y


def to_array(v, k):
    """The 2^k values as a uint8 array."""
    p, bits = v
    raw = np.frombuffer(bits.to_bytes(max(1, (1 << p) // 8), "little"), dtype=np.uint8)
    return np.resize(np.unpackbits(raw, bitorder="little", count=1 << p), 1 << k)


ZERO, ONE = (0, 0), (0, 1)


class Bits:
    """Each qubit's bit over all inputs. A value (p, v) repeats its 2^p bits, so index-only values stay small."""

    def __init__(self, values, outcomes=0):
        self.v = dict(values)
        self.sign = ZERO                    # the phase (-1)^sign
        self.first, self.out = outcomes, []  # the phase of each outcome measured here

    @staticmethod
    def counter(qubits):
        """qubits[i] holds bit i of the input number."""
        return {q: (i + 1, ((1 << (1 << i)) - 1) << (1 << i)) for i, q in enumerate(qubits)}

    def get(self, q):
        return self.v.get(q, ZERO)

    def step(self, op, where):
        name, qs = op[0], qubits_of(op)
        need(len(set(qs)) == len(qs), f"{where}: repeated qubit")
        if name == "X":
            self.v[qs[0]] = xor(self.get(qs[0]), ONE)
        elif name == "CNOT":
            self.v[qs[1]] = xor(self.get(qs[1]), self.get(qs[0]))
        elif name == "Z":
            self.sign = xor(self.sign, self.get(qs[0]))
        elif name == "CZ":
            self.sign = xor(self.sign, and_(self.get(qs[0]), self.get(qs[1])))
        elif name == "AND":
            need(self.get(qs[2])[1] == 0, f"{where}: AND target {qs[2]} is not clean")
            self.v[qs[2]] = and_(self.get(qs[0]), self.get(qs[1]))
        elif name == "AND_UNC":
            need(same(self.get(qs[2]), and_(self.get(qs[0]), self.get(qs[1]))),
                 f"{where}: qubit {qs[2]} is not {qs[0]} AND {qs[1]}")
            self.v[qs[2]] = ZERO
        elif name == "MX":
            self.out.append(self.get(qs[0]))
            self.v[qs[0]] = ZERO
        elif name in ("Z_IF", "CZ_IF"):
            mask = op[-1]
            need(mask >= 0 and mask % (1 << self.first) == 0, f"{where}: uses an outcome from outside its scope")
            mask >>= self.first
            need(mask >> len(self.out) == 0, f"{where}: uses an outcome before it is measured")
            v = self.get(qs[0]) if name == "Z_IF" else and_(self.get(qs[0]), self.get(qs[1]))
            while v[1] and mask:
                i = (mask & -mask).bit_length() - 1
                self.out[i] = xor(self.out[i], v)
                mask &= mask - 1
        else:
            raise Refused(f"{where}: {name} is not allowed on a label or work qubit")

    def close(self, where):
        for i, v in enumerate(self.out):
            need(v[1] == 0, f"{where}: outcome {self.first + i} leaves a phase")


# --- 2. Pauli algebra: (x, z, k) is i^k X^x Z^z, bit q of x and z for system qubit q ---

def pmul(a, b):
    return a[0] ^ b[0], a[1] ^ b[1], (a[2] + b[2] + 2 * (a[1] & b[0]).bit_count()) % 4


def majorana(a):
    """g_2q = Z..Z X_q and g_2q+1 = Z..Z Y_q."""
    q = a >> 1
    below = (1 << q) - 1
    return (1 << q, below | (1 << q if a & 1 else 0), a & 1)


def majorana_mask(x, z, n):
    """The set of Majorana operators whose product is X^x Z^z up to a phase."""
    mask, parity = 0, 0
    for q in reversed(range(n)):
        m1 = (z >> q & 1) ^ parity
        m0 = (x >> q & 1) ^ m1
        mask |= (m0 | m1 << 1) << 2 * q
        parity ^= m0 ^ m1
    return mask


def mask_pauli(mask):
    """The ordered product of the operators in `mask`, as (x, z, k)."""
    p = (0, 0, 0)
    while mask:
        a = (mask & -mask).bit_length() - 1
        p = pmul(p, majorana(a))
        mask &= mask - 1
    return p


class Frame:
    """The Clifford C applied to the system so far: C^dag X_q C and C^dag Z_q C."""

    def __init__(self, n):
        self.n = n
        self.x = [(1 << q, 0, 0) for q in range(n)]
        self.z = [(0, 1 << q, 0) for q in range(n)]
        self.gates = []

    def apply(self, name, qs):
        x, z = self.x, self.z
        q = qs[0]
        if name == "H":
            x[q], z[q] = z[q], x[q]
        elif name in ("S", "Sdg"):  # S^dag X S = -Y = -i X Z
            y = pmul(x[q], z[q])
            x[q] = (y[0], y[1], (y[2] + (3 if name == "S" else 1)) % 4)
        elif name in ("X", "Y", "Z"):
            if name != "X":
                x[q] = (*x[q][:2], (x[q][2] + 2) % 4)
            if name != "Z":
                z[q] = (*z[q][:2], (z[q][2] + 2) % 4)
        elif name == "CNOT":
            x[q], z[qs[1]] = pmul(x[q], x[qs[1]]), pmul(z[q], z[qs[1]])
        elif name == "CZ":
            x[q], x[qs[1]] = pmul(x[q], z[qs[1]]), pmul(x[qs[1]], z[q])
        else:
            raise Refused(f"{name} on the system outside a rotation block")
        inv = {"S": "Sdg", "Sdg": "S"}.get(name, name)
        # Cancel against an earlier inverse when only gates on other qubits lie between.
        for i in range(len(self.gates) - 1, -1, -1):
            if self.gates[i] == (inv, qs):
                del self.gates[i]
                return
            if set(self.gates[i][1]) & set(qs):
                break
        self.gates.append((name, qs))

    def phase(self):
        """The phase of C, which must be a multiple of the identity."""
        need(all(self.x[q] == (1 << q, 0, 0) and self.z[q] == (0, 1 << q, 0) for q in range(self.n)),
             "the Cliffords on the system do not undo each other")
        used = sorted({q for _, qs in self.gates for q in qs})
        need(len(used) <= 12, "the phase of the leftover Cliffords is not computed on more than 12 qubits")
        state = np.zeros((2,) * len(used), dtype=complex)
        state[(0,) * len(used)] = 1
        at = {q: i for i, q in enumerate(used)}
        for name, qs in self.gates:
            if len(qs) == 1:
                state = np.moveaxis(np.tensordot(MAT[name], state, (1, at[qs[0]])), 0, at[qs[0]])
            else:
                s = np.moveaxis(state, (at[qs[0]], at[qs[1]]), (0, 1)).copy()
                s[1] = s[1, ::-1].copy() if name == "CNOT" else np.stack([s[1, 0], -s[1, 1]])
                state = np.moveaxis(s, (0, 1), (at[qs[0]], at[qs[1]]))
        return complex(state[(0,) * len(used)])


# --- 3. rotation blocks ---

def _groups(controls, k):
    """(one value of every control per group, the group of each of the 2^k inputs)."""
    need(len(controls) <= 62, "a rotation block reads more than 62 qubits")
    key = np.zeros(1 << k, dtype=np.int64)
    for i, v in enumerate(controls):
        key |= to_array(v, k).astype(np.int64) << i
    values, group = np.unique(key, return_inverse=True)
    return [[int(v) >> i & 1 for i in range(len(controls))] for v in values], group


def word_block(gates, q, bits, k, where):
    """Returns (angles, phases, distances) per input: the block is e^(i phase) exp(-i angle Z / 2) + error."""
    controls = sorted({c for g in gates for c in g[1:] if c != q})
    values, group = _groups([bits.get(c) for c in controls], k)
    out = []
    for value in values:
        on = dict(zip(controls, value))
        V = np.eye(2, dtype=complex)
        for name, *qs in gates:
            if qs == [q] and name in MAT:
                V = MAT[name] @ V
            elif len(qs) == 2 and qs[0] != q and (name == "CNOT" and qs[1] == q or name == "CZ" and qs[1] == q):
                if on[qs[0]]:
                    V = MAT["X" if name == "CNOT" else "Z"] @ V
            else:
                raise Refused(f"{where}: {name} on {qs} does not belong in a word on qubit {q}")
        a, b = np.angle(V[0, 0]), np.angle(V[1, 1])
        dist = np.linalg.norm(V - np.diag(np.exp([1j * a, 1j * b])), 2)
        out.append((b - a, (a + b) / 2, float(dist)))
    return tuple(np.array(c)[group] for c in zip(*out))


def adder_block(gates, q, pg, bits, k, where):
    """Returns integers (r, g) per input, in units of pi / 2^b: the block is e^(i g) exp(i r Z).

    Every pg value, both values of qubit q and every control value that occurs is run.
    """
    b = len(pg)
    touched = {c for g in gates for c in qubits_of(g)}
    others = sorted(touched - set(pg) - {q})
    controls = [c for c in others if bits.get(c)[1]]
    values, group = _groups([bits.get(c) for c in controls], k)
    # Input number: pg value (pg[0] is the top bit), then q, then the control group.
    ext = max(1, len(values) - 1).bit_length()
    need(b + 1 + ext <= MAX_LABELS, f"{where}: truth table too large")
    start = Bits.counter([*reversed(pg), q])
    for i, c in enumerate(controls):
        v = sum(value[i] << (j << (b + 1)) for j, value in enumerate(values)) * ((1 << (1 << (b + 1))) - 1)
        start[c] = (b + 1 + ext, v)
    now = Bits(start)
    for g in gates:
        need(g[0] in ("X", "CNOT", "AND", "AND_UNC", "Z", "CZ"), f"{where}: {g[0]} is not allowed in an adder block")
        now.step(g, where)
    need(now.sign[1] == 0, f"{where}: an adder block leaves a phase")
    for c in [*others, q]:
        need(same(now.get(c), start.get(c, ZERO)), f"{where}: qubit {c} is not restored by its block")
    size = b + 1 + ext
    x = sum(to_array(now.get(p), size).astype(np.int64) << (b - 1 - i) for i, p in enumerate(pg))
    x = x.reshape(-1, 2, 1 << b)[:len(values)]
    shift = x[:, :, :1]
    need(((x - shift - np.arange(1 << b)) % (1 << b) == 0).all(), f"{where}: the block does not add to the pg register")
    s = shift[:, :, 0]
    return (s[:, 0] - s[:, 1])[group], (s[:, 0] + s[:, 1])[group]


# --- 4 to 6. from rotations and Paulis to an operator ---

class Rotations:
    """The basis rotation in force, as a list of plane rotations whose neighbours have been cancelled."""

    def __init__(self, n, k, b):
        self.n, self.k, self.unit = n, k, 1 << b  # integer angles count pi / unit; exp(i r Z pi / unit)
        self.stack = []                           # (a, b, integer angles, float angles)
        self.phase_int = np.zeros(1 << k, dtype=np.int64)
        self.phase = np.zeros(1 << k)
        self.dist = np.zeros(1 << k)
        self.count = 0

    def push(self, pauli, r, theta, where):
        """exp(i pi r P / unit) exp(-i theta P / 2)."""
        tiny = np.abs(theta) < RESIDUE  # an inactive word leaves rounding, which must not block a cancellation
        self.dist = self.dist + np.abs(theta) / 2 * tiny
        theta = np.where(tiny, 0.0, theta)
        if not r.any() and not theta.any():
            return
        self.count += 1
        mask = majorana_mask(pauli[0], pauli[1], self.n)
        need(mask.bit_count() == 2, f"{where}: the rotation axis is not a pair of Majorana operators")
        a, b = (mask & -mask).bit_length() - 1, mask.bit_length() - 1
        # P = i s g_a g_b.
        s = {1: 1, 3: -1}[(pauli[2] - mask_pauli(mask)[2]) % 4]
        r, theta = s * r, s * theta
        # Merge with an earlier rotation of the same plane if, for each input, all between them commute with this one.
        moves, at = (r != 0) | (theta != 0), len(self.stack)
        for i in range(len(self.stack) - 1, -1, -1):
            c, d, r0, theta0 = self.stack[i]
            if not {a, b} & {c, d} or not (moves & ((r0 != 0) | (theta0 != 0))).any():
                continue
            if (a, b) == (c, d):
                r, theta, at = r + r0, theta + theta0, i
            break
        # A full turn is -1, exactly for the integers and up to the residue for the floats.
        r = r % (2 * self.unit)
        turn = r >= self.unit
        r = np.where(turn, r - self.unit, r)
        self.phase_int += self.unit * turn
        turns = np.round(theta / (2 * math.pi))
        rest = theta - 2 * math.pi * turns
        drop = (r == 0) & (np.abs(rest) < RESIDUE)
        self.phase = self.phase + math.pi * turns * drop
        self.dist = self.dist + np.abs(rest) / 2 * drop
        theta = np.where(drop, 0.0, theta)
        keep = [(a, b, r, theta)] if r.any() or theta.any() else []
        self.stack[at:at + 1] = keep

    def angles(self):
        """Angles t with the rotation exp(t g_a g_b / 2), one row per input."""
        if not self.stack:
            return np.zeros((1 << self.k, 0))
        return np.stack([theta - 2 * math.pi * r / self.unit for _, _, r, theta in self.stack], axis=1)

    def matrix(self, angles):
        """O with F^dag g_a F = sum_b O[a, b] g_b for F the product so far."""
        O = np.eye(2 * self.n)
        for (a, b, _, _), t in zip(self.stack, angles):
            c, s = math.cos(t), math.sin(t)
            O[[a, b]] = np.array([[c, s], [-s, c]]) @ O[[a, b]]
        return O


def rotate(poly, O):
    """{mask: coefficient} with every g_a replaced by sum_b O[a, b] g_b. Degree at most MAX_DEGREE.

    The rows of O are orthonormal, so products with a repeated operator cancel and only
    the antisymmetric part is left.
    """
    if (O == np.eye(len(O))).all():
        return poly
    size, out = len(O), {}
    by_degree = {}
    for mask, c in poly.items():
        by_degree.setdefault(mask.bit_count(), []).append((mask, c))
    for d, items in by_degree.items():
        need(d <= MAX_DEGREE, f"a Pauli of {d} Majorana operators sits inside a basis rotation")
        if d == 0:
            out[0] = out.get(0, 0) + items[0][1]
            continue
        T = np.zeros((size,) * d, dtype=complex)
        for mask, c in items:
            T[tuple(a for a in range(size) if mask >> a & 1)] = c
        for axis in range(d):
            T = np.moveaxis(np.tensordot(T, O, (0, 0)), -1, d - 1)
        # Antisymmetrise the first m axes, given that the first m - 1 already are.
        for m in range(2, d + 1):
            T = sum((-1) ** (m - 1 - i) * np.moveaxis(T, m - 1, i) for i in range(m))
        idx = np.nonzero(T)
        keep = np.all([idx[i] < idx[i + 1] for i in range(d - 1)], axis=0) if d > 1 else slice(None)
        idx = [i[keep] for i in idx]
        masks = sum(np.left_shift(np.int64(1), i.astype(np.int64)) for i in idx)
        for mask, c in zip(masks.tolist(), T[tuple(idx)].tolist()):
            out[mask] = out.get(mask, 0) + c
    return out


def multiply(p, q):
    """Product of two polynomials in the Majorana operators."""
    out = {}
    for m1, c1 in p.items():
        for m2, c2 in q.items():
            swaps, m = 0, m1 >> 1
            while m:
                swaps += (m & m2).bit_count()
                m >>= 1
            out[m1 ^ m2] = out.get(m1 ^ m2, 0) + (-c1 * c2 if swaps & 1 else c1 * c2)
    return out


class Scope:
    """Runs the part that touches the system, for every value of its input qubits."""

    def __init__(self, circuit, inputs, outcomes):
        self.sys = {q: i for i, q in enumerate(circuit["system"])}
        self.pg, self.inputs = list(circuit["pg"]), list(inputs)
        self.k = len(self.inputs)
        need(self.k <= 20, "a scope reads more than 20 qubits")
        self.bits = Bits(Bits.counter(self.inputs), outcomes)
        self.start = dict(self.bits.v)
        self.frame = Frame(len(self.sys))
        self.rot = Rotations(len(self.sys), self.k, len(self.pg))
        self.places = []  # [stack snapshot, angles, (x, z, k) per input], one per place in the rotations with Paulis
        self.block = None
        self.blocks = 0
        self.touched = set()
        self.known = {}

    def step(self, op, where):
        name, qs = op[0], qubits_of(op)
        if name == "BEGIN":
            need(self.block is None, f"{where}: blocks do not nest")
            self.block = []
            return
        if name == "END":
            need(self.block, f"{where}: END without a block, or an empty block")
            self.finish(self.block, where)
            self.block = None
            return
        self.touched.update(qs)
        if self.block is not None:
            self.block.append(op)
            return
        need(not set(qs) & set(self.pg), f"{where}: the pg register is used outside an adder block")
        on = [q for q in qs if q in self.sys]
        if not on:
            self.bits.step(op, where)
        elif len(on) == len(qs):
            need(len(set(qs)) == len(qs), f"{where}: repeated qubit")
            self.frame.apply(name, tuple(self.sys[q] for q in qs))
        elif name == "CNOT" and on == [qs[1]]:
            self.pauli(self.frame.x[self.sys[qs[1]]], self.bits.get(qs[0]))
        elif name == "CZ":
            c = qs[1] if qs[0] in self.sys else qs[0]
            self.pauli(self.frame.z[self.sys[on[0]]], self.bits.get(c))
        else:
            raise Refused(f"{where}: {name} on {qs} lets the system change a label or work qubit")

    def finish(self, gates, where):
        touched = {q for g in gates for q in qubits_of(g)}
        on = [q for q in touched if q in self.sys]
        need(len(on) == 1, f"{where}: a block must act on one system qubit, not {len(on)}")
        axis = self.frame.z[self.sys[on[0]]]
        self.blocks += 1
        zero = np.zeros(1 << self.k)
        if touched & set(self.pg):
            # The same gates on the same control values, on another system qubit, need no second truth table.
            others = sorted(touched - {on[0]})
            key = (tuple(tuple(-1 if q == on[0] else q for q in g) for g in gates),
                   tuple(self.bits.get(q) for q in others))
            if key not in self.known:
                self.known[key] = adder_block(gates, on[0], self.pg, self.bits, self.k, where)
            r, g = self.known[key]
            self.rot.phase_int += g
            self.rot.push(axis, r, zero, where)
        else:
            theta, phase, dist = word_block(gates, on[0], self.bits, self.k, where)
            self.rot.phase = self.rot.phase + phase
            self.rot.dist = self.rot.dist + dist
            self.rot.push(axis, zero.astype(np.int64), theta, where)

    def pauli(self, p, control):
        if control[1] == 0:
            return
        c = to_array(control, self.k).astype(np.int64)
        stack = list(self.rot.stack)
        same_place = self.places and len(stack) == len(self.places[-1][0]) and all(
            a[:2] == b[:2] and (a[2] == b[2]).all() and (a[3] == b[3]).all() for a, b in zip(stack, self.places[-1][0]))
        if not same_place:
            self.places.append([stack, self.rot.angles(), [np.zeros(1 << self.k, dtype=np.int64) for _ in range(3)]])
        x, z, k = self.places[-1][2]
        # The new Pauli multiplies from the left.
        k += c * (p[2] + 2 * np.bitwise_count(x & p[1]).astype(np.int64))
        x ^= c * p[0]
        z ^= c * p[1]

    def close(self):
        need(self.block is None, "a block is not closed")
        self.bits.close("end of scope")
        for q in set(self.bits.v) | set(self.start):
            need(same(self.bits.get(q), self.start.get(q, ZERO)), f"end of scope: qubit {q} is not restored")
        for _, _, r, theta in self.rot.stack:  # what did not cancel
            self.rot.dist = self.rot.dist + np.abs(theta - 2 * math.pi * r / self.rot.unit) / 2
        unit = self.rot.unit
        phase = np.exp(1j * (self.rot.phase + math.pi * (self.rot.phase_int % (2 * unit)) / unit))
        return phase * self.frame.phase() * (1 - 2.0 * to_array(self.bits.sign, self.k))

    def operator(self, weights):
        """sum over inputs of weights * G as {mask: coefficient}. weights already carry the phases."""
        used = np.flatnonzero(weights)
        n, total = len(self.sys), {}

        def add(poly, scale=1.0):
            for m, c in poly.items():
                total[m] = total.get(m, 0) + scale * c

        def pauli_poly(items):
            out = {}
            for (x, z, k), w in items.items():
                m = majorana_mask(x, z, n)
                out[m] = out.get(m, 0) + w * 1j ** ((k - mask_pauli(m)[2]) % 4)
            return out

        def matrix(place, angles):
            keep, self.rot.stack = self.rot.stack, place[0]
            O = self.rot.matrix(angles)
            self.rot.stack = keep
            return O

        if not self.places:
            return {0: complex(weights[used].sum())}
        if len(self.places) == 1:  # one place: sum the Paulis of each basis first
            place = self.places[0]
            rows, group = np.unique(place[1][used], axis=0, return_inverse=True)
            group = group.ravel()
            x, z, k = (a[used].tolist() for a in place[2])
            items = [{} for _ in rows]
            for g, *p, w in zip(group.tolist(), x, z, [v % 4 for v in k], weights[used].tolist()):
                items[g][tuple(p)] = items[g].get(tuple(p), 0) + w
            for angles, it in zip(rows, items):
                add(rotate(pauli_poly(it), matrix(place, angles)))
            return total
        for j in used.tolist():
            poly = {0: 1.0}
            for place in self.places:
                p = tuple(int(a[j]) for a in place[2])
                if p[:2] != (0, 0) or p[2] % 4:
                    poly = multiply(rotate(pauli_poly({p: 1.0}), matrix(place, place[1][j])), poly)
            add(poly, complex(weights[j]))
        return total


# --- 7. the phase gradient register ---

def gradient_words(ops, pg, n_place):
    """Split off the one-qubit gates on pg before and after its blocks. Returns (s_in, s_out, overlap, rest)."""
    pgs, before, after, rest = set(pg), {q: np.eye(2) for q in pg}, {q: np.eye(2) for q in pg}, []
    in_block, seen = False, set()
    for i, op in enumerate(ops):
        in_block = op[0] == "BEGIN" or (in_block and op[0] != "END")
        hit = pgs & set(qubits_of(op))
        if in_block or not hit:
            seen |= hit
            need(not any((after[q] != np.eye(2)).any() for q in hit),
                 f"op {i}: the pg register is used after it is unprepared")
            rest.append((i, op))
            continue
        need(len(op) == 2 and op[0] in MAT, f"op {i}: the pg register is used outside an adder block")
        # A qubit's words split at the first block of the whole register.
        side = after if seen else before
        side[op[1]] = MAT[op[0]] @ side[op[1]]
    into = out = 1.0
    b = len(pg)
    for i, q in enumerate(pg):  # pg[i] has place value 2^(b-1-i)
        ideal = np.array([1, np.exp(-2j * math.pi / (1 << (i + 1)))]) * SQ
        into *= np.vdot(ideal, before[q][:, 0])
        out *= after[q][0] @ ideal
    s = [math.sqrt(max(0.0, 1 - abs(c) ** 2) + 1e-14) for c in (into, out)] if b else [0.0, 0.0]
    return s[0], s[1], into * out, rest


# --- the whole circuit ---

def pauli_terms(poly):
    """{mask: c} as {(x, z): coefficient of the Hermitian string i^|x&z| X^x Z^z}."""
    out = {}
    for mask, c in poly.items():
        x, z, k = mask_pauli(mask)
        out[(x, z)] = out.get((x, z), 0) + c * 1j ** ((k - (x & z).bit_count()) % 4)
    return out


def string_terms(terms):
    """[(string, c)] as {(x, z): c}; character i acts on system qubit i."""
    out = {}
    for p, c in terms:
        x = sum(1 << i for i, ch in enumerate(p) if ch in "XY")
        z = sum(1 << i for i, ch in enumerate(p) if ch in "ZY")
        out[(x, z)] = out.get((x, z), 0) + c
    return out


def dense(paulis, n):
    """Matrix of {(x, z): c}, with system qubit i as bit i of the row number (any fixed order gives the same norm)."""
    M, col = np.zeros((1 << n, 1 << n), dtype=complex), np.arange(1 << n)
    for (x, z), c in paulis.items():
        sign = 1 - 2.0 * (np.bitwise_count(col & z) & 1)
        M[col ^ x, col] += c * 1j ** (x & z).bit_count() * sign
    return M


def rounding(alpha, rotations, n, a_norm, strings):
    """Allowance for doubles, in the units of A. A generous count of operations, not a machine-checked proof.

    A product of R plane rotations of size 2n is off by at most about 8 R u in each row's
    norm, with u = 2^-53, and an operator of degree 4 by four times that. The sums and the norm
    add a few u per string and per dimension.
    """
    u = 2.0 ** -53
    return 64 * u * ((rotations + 8 * n) * 4 * alpha + (strings + (1 << min(n, 10))) * (alpha + a_norm))


def certify(circuit, terms, alpha, eps=None, dense_up_to=10):
    """Bounds for the whole file. Raises Refused when the structure cannot be checked."""
    n, block, system, pg = circuit["n"], list(circuit["block"]), list(circuit["system"]), list(circuit["pg"])
    roles = [*block, *system, *pg]
    need(len(set(roles)) == len(roles) and all(0 <= q < n for q in roles), "a qubit has two roles or is out of range")
    need(alpha > 0 and len(block) <= MAX_LABELS and len(system) <= 31, "alpha, labels or system out of range")
    for i, op in enumerate(circuit["ops"]):
        need(all(0 <= q < n for q in qubits_of(op)), f"op {i}: qubit out of range")
    s_in, s_out, overlap, ops = gradient_words(circuit["ops"], pg, n)

    m, counter = len(block), Bits.counter(block)
    state = {q: "closed" for q in block}  # closed, open, done
    bits, scope, result, outcomes = Bits({}), None, None, 0
    explicit = any(op[0] == "SCOPE" for _, op in ops)
    # Without a scope hint, everything between the Hadamards is one scope that reads the labels.
    if not explicit:
        ops = [(i, op) for i, op in ops if not (op[0] == "H" and op[1] in state)]
        hs = [op[1] for op in circuit["ops"] if op[0] == "H" and op[1] in state]
        first = {}
        for i, op in enumerate(circuit["ops"]):
            for q in qubits_of(op):
                if q in state:
                    first.setdefault(q, [op[0]]).append(op[0])
        need(sorted(hs) == sorted(block * 2) and all(v[0] == v[-1] == "H" for v in first.values()),
             "every block qubit needs exactly one H before and one after its other gates")
        state = {q: "done" for q in block}
        scope = Scope(circuit, block, 0)
        for i, op in ops:
            scope.step(op, f"op {i}")
        weights = scope.close() / (1 << m)
        prob = np.full(1 << m, 1.0 / (1 << m))
        result = scope
    else:
        for i, op in ops:
            where, name, qs = f"op {i}", op[0], qubits_of(op)
            if name == "SCOPE":
                need(scope is None and result is None, f"{where}: more than one scope")
                need(len(set(op[1])) == len(op[1]) and not set(op[1]) & {*system, *pg}, f"{where}: bad scope qubits")
                need(all(state.get(q) in (None, "open") for q in op[1]), f"{where}: a scope reads a block qubit in H")
                scope = Scope(circuit, op[1], bits.first + len(bits.out))
                sel = np.zeros(1 << m, dtype=np.int32)
                for b, q in enumerate(op[1]):
                    sel |= to_array(bits.get(q), m).astype(np.int32) << b
            elif name == "ENDSCOPE":
                need(scope is not None, f"{where}: no scope is open")
                inner = scope.close()
                # A qubit used inside that is not an input was taken to be 0 there.
                for q in scope.touched - {*system, *pg}:
                    need(q in scope.inputs or bits.get(q)[1] == 0, f"{where}: qubit {q} enters the scope dirty")
                    need(state.get(q) in (None, "open"), f"{where}: the scope uses block qubit {q} in H")
                bits.out += [ZERO] * len(scope.bits.out)
                result, scope = scope, None
            elif scope is not None:
                scope.step(op, where)
            elif name == "H" and qs[0] in state:
                q = qs[0]
                need(state[q] != "done", f"{where}: a third H on block qubit {q}")
                if state[q] == "closed":
                    bits.v[q], state[q] = counter[q], "open"
                else:
                    state[q] = "done"
            else:
                need(not set(qs) & set(system), f"{where}: the system is used outside the scope")
                need(all(state.get(q) in (None, "open") for q in qs), f"{where}: a block qubit is used outside its Hs")
                bits.step(op, where)
        need(scope is None and result is not None, "the scope is not closed")
        need(all(v == "done" for v in state.values()), "a block qubit lacks its two Hadamards")
        bits.close("end of circuit")
        for q, v in bits.v.items():
            need(q in counter or v[1] == 0, f"end of circuit: work qubit {q} is not 0")
        sign = 1 - 2.0 * to_array(bits.sign, m)
        size = 1 << result.k
        weights = np.bincount(sel, sign, size) / (1 << m) * inner
        prob = np.bincount(sel, minlength=size) / (1 << m)

    got = pauli_terms(result.operator(weights))
    want = string_terms(terms)
    diff = {p: alpha * got.get(p, 0) - want.get(p, 0) for p in got.keys() | want.keys()}
    pauli_norm = math.fsum(abs(c) for c in diff.values())
    a_norm = math.fsum(abs(c) for c in want.values())
    ns = len(system)
    spectral = float(np.linalg.norm(dense(diff, ns), 2)) if ns <= dense_up_to else None
    slack = rounding(alpha, result.rot.count, ns, a_norm, len(diff))
    dist = float(prob @ result.rot.dist)
    pg_error = abs(1 - overlap) + s_in * s_out if pg else 0.0
    operator = pauli_norm if spectral is None else min(spectral, pauli_norm)
    bound = operator + alpha * (dist + pg_error) + slack
    leak = alpha * (s_in + s_out)
    return {"bound": bound, "operator_error": operator, "operator_pauli_norm": pauli_norm,
            "word_error": alpha * dist, "word_error_worst_label": alpha * float(result.rot.dist[prob > 0].max()),
            "pg_error": alpha * pg_error, "leakage": leak, "rounding": slack, "blocks": result.blocks,
            "rotations": result.rot.count, "t_count": t_count(circuit["ops"]), "qubits": n, "labels": m,
            "passed": None if eps is None else bound <= eps and leak <= eps}


def verdict(circuit, terms, alpha, eps):
    """'pass', or the reason for the refusal."""
    try:
        r = certify(circuit, terms, alpha, eps)
    except Refused as e:
        return str(e)
    return "pass" if r["passed"] else f"bound {r['bound']:.2e}, leakage {r['leakage']:.2e}, above {eps:g}"


# --- an independent check: sparse simulation with none of the structure above ---

def simulate_block(circuit, rng=None, cap=1 << 20):
    """(B, leakage) by following every amplitude, with random measurement outcomes. Exponential, for small circuits.

    Rows and columns number the system with system[i] as bit i. Shares no code with certify
    beyond the 2x2 matrices. Leakage is the largest norm over the inputs' span that ends with
    a work qubit not in 0.
    """
    rng = rng or np.random.default_rng(0)
    n, system = circuit["n"], circuit["system"]
    ns = len(system)
    # Row = amplitude: bits of every qubit, plus the input column number.
    keys = np.zeros((1 << ns, n + ns), dtype=np.uint8)
    for i, q in enumerate(system):
        keys[:, q] = keys[:, n + i] = np.arange(1 << ns) >> i & 1
    amp, outcomes = np.ones(1 << ns, dtype=complex), []

    def split(q, U):
        nonlocal keys, amp
        two = np.concatenate([keys, keys])
        old = keys[:, q].copy()
        two[:len(keys), q], two[len(keys):, q] = 0, 1
        a = np.concatenate([U[0][old] * amp, U[1][old] * amp])
        packed = np.packbits(two, axis=1)
        view = np.ascontiguousarray(packed).view([("", packed.dtype)] * packed.shape[1]).ravel()
        _, first, inv = np.unique(view, return_index=True, return_inverse=True)
        total = np.bincount(inv, a.real) + 1j * np.bincount(inv, a.imag)
        keep = np.abs(total) > 1e-14
        keys, amp = two[first][keep], total[keep]
        assert len(amp) <= cap, "too many amplitudes"

    for op in circuit["ops"]:
        name, qs = op[0], qubits_of(op)
        if name in MARKS:
            continue
        if name == "H":
            split(qs[0], MAT["H"])
        elif name == "X":
            keys[:, qs[0]] ^= 1
        elif name in MAT:
            U = MAT[name]
            if name == "Y":
                split(qs[0], U)
            else:
                amp = amp * np.diag(U)[keys[:, qs[0]]]
        elif name == "CNOT":
            keys[:, qs[1]] ^= keys[:, qs[0]]
        elif name == "CZ":
            amp = amp * (1 - 2.0 * (keys[:, qs[0]] & keys[:, qs[1]]))
        elif name == "AND":
            if keys[:, qs[2]].any():
                raise ValueError("AND on a dirty target")
            keys[:, qs[2]] = keys[:, qs[0]] & keys[:, qs[1]]
        elif name in ("AND_UNC", "MX"):
            q = qs[-1]
            split(q, MAT["H"])
            m = int(rng.integers(2))
            keep = keys[:, q] == m
            keys, amp = keys[keep], amp[keep] * math.sqrt(2)
            keys[:, q] = 0
            if name == "MX":
                outcomes.append(m)
            elif m:
                amp = amp * (1 - 2.0 * (keys[:, qs[0]] & keys[:, qs[1]]))
        elif name in ("Z_IF", "CZ_IF"):
            if sum(o for i, o in enumerate(outcomes) if op[-1] >> i & 1) & 1:
                amp = amp * (1 - 2.0 * np.prod([keys[:, q] for q in qs], axis=0))
        else:
            raise ValueError(name)
    place = 1 << np.arange(ns)
    row, col = keys[:, system] @ place, keys[:, n:] @ place
    work = [q for q in range(n) if q not in {*circuit["block"], *system}]
    dirty = keys[:, work].any(axis=1)
    clean = ~dirty & ~keys[:, circuit["block"]].any(axis=1)
    B = np.zeros((1 << ns, 1 << ns), dtype=complex)
    B[row[clean], col[clean]] = amp[clean]
    if not dirty.any():
        return B, 0.0
    packed = np.packbits(keys[dirty][:, :n], axis=1)
    _, inv = np.unique(packed, axis=0, return_inverse=True)
    L = np.zeros((inv.max() + 1, 1 << ns), dtype=complex)
    L[inv.ravel(), col[dirty]] = amp[dirty]
    return B, float(np.linalg.norm(L, 2))
