"""The exact check of a block-encoding entry, at any width: the track `block-encoding` (issue 381).

Trusted code. An entry is a circuit U and a declared normalisation alpha. This module proves a
bound on ||alpha B - A|| over the whole 2^n-dimensional system space, where B = <0|U|0> is the
block with every block and work qubit in 0, and A is the task's Hamiltonian plus the entry's
declared electron-number shift (12. below). The entry passes when that bound and the leakage are
both at most the task's pinned encoding error delta.

The entry is the gate list of `circuit.txt` in the grammar of `parse` below: Clifford+T gates, the
logical AND and its unitary inverse as gadgets with a fixed Clifford+T expansion (`AND_GATES`), and
marks that say where to look. Nothing the entrant declares is taken on trust:

- **Gates.** Every figure is counted on the Clifford+T circuit that the file expands to: each
  gadget replaced by `AND_GATES` or its inverse, 4 T gates each way. There is no measurement and no
  feed-forward, so every uncomputation is unitary and every Toffoli pays 4 + 4 T.
- **Gadgets.** An AND is exact on every basis state whose target is 0, and its inverse on every basis
  state whose target holds the AND of the controls. The check below proves that precondition for
  every label and every value of the register it acts on, so the expansion and the gadget act alike
  on every state the block can reach. `self_test` proves the expansion itself by simulation.
- **Marks** (BEGIN, SCOPE, COMPARE, REFLECT and their ends) are hints. What a marked part does is
  recomputed from its gates, so a wrong mark can only cause a refusal or a looser bound.
- **The declaration** (alpha, the family and its parameters, the shift) is read from the file, so it
  is covered by the file's SHA-256. alpha and the shift enter the bound, so a wrong one fails the
  check; the family and its parameters are descriptive and never enter a verdict or a figure.

- **A recipe** (`verify/be_recipe.py`) is turned into such a gate list by the verifier itself, and then
  judged exactly as one.

ROUNDING. The bound is proven for the doubles the check computes in, given IEEE binary64 arithmetic with
round to nearest (unit u = 2^-53), a correctly rounded sqrt, and libm's cos and sin within one ulp.
Every other function's accuracy, LAPACK's SVD included, is not assumed. Three parts:

- The derivation. Each derived operator carries a bound on its norm, on the l1 norm of its stored
  coefficients and on the norm of its error (`Poly`, `Fermion`): a basis rotation's Frobenius error
  (`Rotations.matrix`), what that error does to a rotated monomial, and the roundings of each tensor
  contraction, product and sum, counted as Higham's gamma_k against the l1 norm of what is summed
  (`MajoranaForm.rotated`, `FermionForm.rotated`, `_added`, `_product_bounds`). The weights add gamma_Kw
  of the block's norm (`certify`). Every monomial is an operator of norm at most 1, so an l1 error of
  the coefficients bounds an error in norm.
- The comparison. Every norm is bounded a posteriori from the stored numbers: a factorization from
  LAPACK is used as it comes, and what it leaves out, the residual, is computed with its own rounding
  bound and added (`trace_norm_ub`, `spectral_ub`, `product_ub`). Sums of nonnegative numbers are taken
  with math.fsum, exactly rounded, and raised by a few u (`FloatSums`). The rounding of the target and of
  the differences is added (`_final`, `fermion_distance`).
- The words: their 2x2 products, with the error of each gate (`word_block`). The words of the
  gradient state are exact instead, with their overlaps enclosed in integer interval arithmetic
  (`gradient_words`, step 7 below).

A SECOND SAFEGUARD. When the bound in doubles passes, every reduction of the final comparison is done
again from the same stored numbers in mpmath at 128 bits (`MpSums`), and the entry passes only if that
bound is within delta too.

The rest of this docstring is the proof the check follows, as developed in
`spikes/select_rotations.py` (`fieldnotes/2026-12-23-v03-select-basis-rotations.md` and
`fieldnotes/2026-12-26-block-encoding-check-at-femoco-size.md`), with measurement removed: the
track admits none.

THEOREM. Let the file be: H on the m block qubits, a middle part M, H on the block
qubits. Suppose that for every label j in {0,1}^m and system state s, with the work
qubits in 0, M gives |pi(j)> V_j|s> |0>. Then
B = 2^-m sum_j V_j. If ||V_j - G_j|| <= d_j then

  ||alpha B - A|| <= || alpha 2^-m sum_j G_j - A || + alpha 2^-m sum_j d_j.

Proof: <0|H^m |pi(j)> = 2^(-m/2) for every j; then the triangle inequality. No split
into PREPARE, SELECT and an adjoint enters, so no 2 d_P + d_S.

How each hypothesis is checked:

1. Every qubit that is neither system nor pg holds a bit that is a function of the
   label. All 2^m values are tracked as one integer, exactly. Work qubits must end
   at 0. A phase left over is computed for every label; B has no free phase.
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
   state and its complement apart. The three numbers are bounded without doubles
   (`gradient_words`):
   a. Each word is a product of H, S, Sdg, T, Tdg, X, Y and Z, whose entries lie in
      Z[omega] / sqrt(2)^k, omega = e^(i pi / 4). Its matrix is computed exactly: an
      entry is four integers (the coefficients of 1, omega, omega^2, omega^3) and a
      shared k, and dividing by sqrt(2) = omega - omega^3 is done only when it is exact.
   b. The ideal state of pg[i] needs cos and sin of pi / 2^i: -1 and 0, 0 and 1,
      1 / sqrt 2 twice, then the half-angle formulas, as square roots.
   c. Those, the inner products, their product over the register, 1 - |c|^2 and the
      square roots are evaluated in interval arithmetic on integers scaled by 2^-256:
      sums are exact, and every product and square root is rounded outward (floor of
      the lower end, ceiling of the upper end, `math.isqrt`). By inclusion isotony each
      interval holds the exact value, so its upper end, raised to the next double, is a
      proven upper bound. The allowance this leaves is about 2^-250, where the 2x2
      products in doubles cost 8 u per entry and gate: with thousands of gates, the
      sqrt(2 e) of that allowance, about 3e-6, outweighed the words' own error.

Steps 1, 2, 5 (adders), 7 and the truth tables are exact integers. The rest is in
doubles, with the allowance of `rounding`.

EXTENSIONS for issue 381 (a block-encoding track at FeMoco size), each also a hint:

  ("COMPARE", coin, limit, flag) ... ("ENDCOMPARE",)   an inequality test; the second one on the same coin undoes it
  ("REFLECT", (q, ...)) ... ("ENDREFLECT",)            H on q..., a diagonal D, H on q...: the reflection of a square

8. Structured labels. Coin bits are not enumerated. A COMPARE block is a classical
   circuit, run once on binary decision diagrams over the coin and limit bits, which
   proves that flag ends as [coin < limit] or its negation for every coin and every
   limit. Its coin and work qubits are then locked: no gate outside may read or write
   them, the flag and an unchanged limit may only be read, and the second block on the
   coin must be the gate-by-gate inverse. So the flag is the only function of the coin
   that reaches the rest, and a label is (enumerated bits, flags) with an exact integer
   count of coin values: l or 2^mu - l per flag, and min / max formulas for two flags on
   the same coin. Without the hints the same circuit is checked by enumeration.
9. Adders by structure. The same diagrams prove, once per gate pattern, that a block
   maps the pg register x to x + d(q, controls) for every x and every control value,
   with d read off the diagram. The truth table of step 3 stays for small widths.
10. The reflection. With D = s(1 - 2 |0><0|) on the m' reflected qubits, checked on
   diagrams, and every other qubit a function of the outer label o alone, the block is
       s (E_(o,a)[V2(o,a) V1(o,a)] - 2 E_o[E_b[V2(o,b)] E_a[V1(o,a)]]).
   Each half is a whole block encoding of its own, with the reflected labels restored.
   Word errors enter at most three times each.
11. Large systems. Pauli tables per input are multi-word, so the system is not bounded
   by 31 qubits. Past the Majorana tensors' size, or on request, the operator is
   derived as normal-ordered fermion operators: a rotation that is a real orbital
   rotation per spin (checked on its 2n x 2n matrix) takes n_i to sum_ab R_ia R_ib
   a_a^dag a_b exactly, and the comparison with the target is on the antisymmetrised
   coefficients, a basis of operators of norm at most 1.
12. The shift. A declared f(N) = f0 + f1 N + f2 N^2, N the electron number, is added to
   the target before the comparison, and f(N0) must equal the declared value. On the
   sector of N0 electrons the block then encodes H + f(N0) within the bound.
"""

import json
import math
import re

import numpy as np

SQ = math.sqrt(0.5)
MAT = {"H": np.array([[SQ, SQ], [SQ, -SQ]]), "X": np.array([[0, 1], [1, 0]]), "Z": np.diag([1, -1]),
       "Y": np.array([[0, -1j], [1j, 0]]), "S": np.diag([1, 1j]), "Sdg": np.diag([1, -1j]),
       "T": np.diag([1, SQ + SQ * 1j]), "Tdg": np.diag([1, SQ - SQ * 1j])}
MARKS = {"BEGIN", "END", "SCOPE", "ENDSCOPE", "COMPARE", "ENDCOMPARE", "REFLECT", "ENDREFLECT"}
MAX_LABELS = 28      # enumerated label bits, flags included
MAX_DEGREE = 4
MAX_TENSOR = 1 << 26  # entries of one Majorana tensor in `rotate`; past it, the fermion form is needed
BDD_LIMIT = 4_000_000
RESIDUE = 1e-5  # a leftover word angle below this is dropped and added to the error


class Refused(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise Refused(why)


# --- rounding: IEEE binary64, round to nearest ---

UNIT = 2.0 ** -53  # the unit roundoff u


def gamma(k):
    """Higham's gamma_k = k u / (1 - k u): the relative error of k roundings in a row (Higham, 2nd ed., 3.1)."""
    need(k * UNIT < 0.01, "too many roundings for the error analysis")
    return k * UNIT / (1 - k * UNIT)


def up(x, k=4):
    """x, a computed sum or product of at most k nonnegative roundings, raised to bound the exact value."""
    return float(x) * (1 + gamma(k + 2))


class Basis:
    """A computed rotation matrix m and a bound err on the Frobenius norm of its error."""
    __slots__ = ("m", "err")

    def __init__(self, m, err):
        self.m, self.err = m, err


class Poly(dict):
    """A polynomial {mask: coefficient} in the Majorana operators, with the bounds of `Fermion`."""

    def __init__(self, *a, nrm=0.0, L=0.0, err=0.0):
        super().__init__(*a)
        self.nrm, self.L, self.err = nrm, L, err


def qubits_of(op):
    if op[0] in MARKS:
        return ()
    return op[1:]


def t_count(ops):
    """Over the whole list, whatever the hints say. An AND and its unitary inverse are 4 T gates each."""
    return sum(4 if op[0] in ("AND", "AND_UNC") else op[0] in ("T", "Tdg") for op in ops)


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

    def __init__(self, values):
        self.v = dict(values)
        self.sign = ZERO  # the phase (-1)^sign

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
        else:
            raise Refused(f"{where}: {name} is not allowed on a label or work qubit")


def variable(i):
    """The value of label bit i."""
    return i + 1, ((1 << (1 << i)) - 1) << (1 << i)


def depends(v, i):
    """Whether the value v changes with label bit i."""
    p, bits = v
    if i >= p:
        return False
    low = _expand((i + 1, (1 << (1 << i)) - 1), p)  # the positions where bit i is 0
    return (bits & low) != ((bits >> (1 << i)) & low)


# --- 1b. binary decision diagrams, for what is checked by structure instead of by enumeration ---

class BDD:
    """Reduced ordered binary decision diagrams. Nodes 0 and 1 are false and true; a lower variable is nearer the root."""

    def __init__(self, limit=BDD_LIMIT):
        self.node = [(1 << 30, 0, 0), (1 << 30, 1, 1)]
        self.unique, self.memo, self.limit = {}, {}, limit

    def mk(self, v, lo, hi):
        if lo == hi:
            return lo
        key = (v, lo, hi)
        got = self.unique.get(key)
        if got is None:
            need(len(self.node) < self.limit, "the structural check needs too many diagram nodes")
            got = self.unique[key] = len(self.node)
            self.node.append(key)
        return got

    def var(self, v):
        return self.mk(v, 0, 1)

    def ite(self, f, g, h):
        if f == 1:
            return g
        if f == 0:
            return h
        if g == h:
            return g
        if g == 1 and h == 0:
            return f
        key = (f, g, h)
        got = self.memo.get(key)
        if got is not None:
            return got
        v = min(self.node[f][0], self.node[g][0], self.node[h][0])

        def cof(x, b):
            n = self.node[x]
            return (n[2] if b else n[1]) if n[0] == v else x
        got = self.mk(v, self.ite(cof(f, 0), cof(g, 0), cof(h, 0)), self.ite(cof(f, 1), cof(g, 1), cof(h, 1)))
        self.memo[key] = got
        return got

    def not_(self, f):
        return self.ite(f, 0, 1)

    def and_(self, f, g):
        return self.ite(f, g, 0)

    def or_(self, f, g):
        return self.ite(f, 1, g)

    def xor(self, f, g):
        return self.ite(f, self.not_(g), g)

    def restrict(self, f, values):
        """f with the variables in `values` (a dict) fixed."""
        memo = {}

        def go(x):
            if x < 2:
                return x
            if x in memo:
                return memo[x]
            v, lo, hi = self.node[x]
            r = go(hi if values[v] else lo) if v in values else self.mk(v, go(lo), go(hi))
            memo[x] = r
            return r
        return go(f)

    def evaluate(self, f, values):
        while f > 1:
            v, lo, hi = self.node[f]
            f = hi if values[v] else lo
        return f

    def less(self, a, b):
        """[a < b] for two numbers given as diagrams, lowest bit first."""
        lt = 0
        for x, y in zip(a, b):
            lt = self.or_(self.and_(self.not_(x), y), self.and_(self.not_(self.xor(x, y)), lt))
        return lt

    def add(self, a, b):
        """a + b mod 2^len, lowest bit first."""
        out, carry = [], 0
        for x, y in zip(a, b):
            out.append(self.xor(self.xor(x, y), carry))
            carry = self.or_(self.and_(x, y), self.and_(carry, self.xor(x, y)))
        return out

    def run(self, ops, value, where, allowed=("X", "CNOT", "AND", "AND_UNC", "Z", "CZ")):
        """Runs classical gates on {qubit: diagram} in place. Returns the diagram of the phase (-1)^sign."""
        sign = 0
        for op in ops:
            name, qs = op[0], qubits_of(op)
            need(name in allowed, f"{where}: {name} is not allowed here")
            need(len(set(qs)) == len(qs), f"{where}: repeated qubit")
            get = [value.get(q, 0) for q in qs]
            if name == "X":
                value[qs[0]] = self.not_(get[0])
            elif name == "CNOT":
                value[qs[1]] = self.xor(get[1], get[0])
            elif name == "Z":
                sign = self.xor(sign, get[0])
            elif name == "CZ":
                sign = self.xor(sign, self.and_(get[0], get[1]))
            elif name == "AND":
                need(get[2] == 0, f"{where}: AND target {qs[2]} is not clean")
                value[qs[2]] = self.and_(get[0], get[1])
            elif name == "AND_UNC":
                need(get[2] == self.and_(get[0], get[1]), f"{where}: qubit {qs[2]} is not {qs[0]} AND {qs[1]}")
                value[qs[2]] = 0
        return sign


def inverse_ops(ops):
    """The gate-by-gate inverse of a classical block."""
    return [(("AND_UNC" if op[0] == "AND" else "AND" if op[0] == "AND_UNC" else op[0]), *op[1:]) for op in reversed(ops)]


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
        # The 2x2 product is off by at most 8 u per entry and per gate (unitary factors), the diagonal by 8 u,
        # and the norm is raised from the Frobenius norm of the difference, which bounds it.
        D = V - np.diag(np.exp([1j * a, 1j * b]))
        dist = up(math.sqrt(math.fsum((np.abs(D) ** 2).ravel().tolist())), 8) + 16 * UNIT * (len(gates) + 2)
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


def adder_pattern(gates, q, pg, bits, where):
    """Proves on diagrams, for every pg value, q and control value, that the block adds d(q, controls) to pg.

    Returns (key, proof): the key names the gate pattern with its qubits replaced by their
    roles, so one proof serves every block of the same shape; the proof is (manager, d as
    diagrams lowest bit first, the variable of each control in key order).
    """
    b = len(pg)
    touched = {c for g in gates for c in qubits_of(g)}
    others = sorted(touched - set(pg) - {q})
    controls = [c for c in others if bits.get(c)[1]]
    for g in gates:
        need(g[0] in ("X", "CNOT", "AND", "AND_UNC", "Z", "CZ"), f"{where}: {g[0]} is not allowed in an adder block")
    # Roles: q, pg place i, control by first appearance, clean qubit by first appearance.
    role, seen = {q: ("q",), **{p: ("pg", b - 1 - i) for i, p in enumerate(pg)}}, []
    for g in gates:
        for c in qubits_of(g):
            if c not in role:
                role[c] = ("c" if c in controls else "w", sum(r[0] == ("c" if c in controls else "w") for r in role.values()))
    key = tuple((g[0], *(role[c] for c in g[1:])) for g in gates)
    # Variable order: q, then for each place from the lowest, the pg bit and the controls first seen with it.
    place = {}
    for g in gates:
        qs = qubits_of(g)
        at = [role[c][1] for c in qs if role[c][0] == "pg"]
        for c in qs:
            if role[c][0] == "c" and c not in place and at:
                place[c] = min(at)
    by_index = sorted(controls, key=lambda c: role[c][1])  # depends on the pattern only, not on qubit numbers
    order = [("q",)]
    for i in range(b):
        order.append(("pg", i))
        order += [role[c] for c in by_index if place.get(c) == i]
    order += [role[c] for c in by_index if role[c] not in order]
    var = {r: i for i, r in enumerate(order)}
    return key, (var, controls, role)


def adder_proof(key, var, where):
    """The diagram proof for one gate pattern: d(q, controls) as diagrams."""
    dd = BDD()
    value = {r: dd.var(i) for r, i in var.items()}
    by_role = {}
    for g in key:
        for r in g[1:]:
            by_role[r] = r
    ops = [(g[0], *g[1:]) for g in key]
    start = dict(value)
    sign = dd.run(ops, value, where, ("X", "CNOT", "AND", "AND_UNC", "Z", "CZ"))
    need(sign == 0, f"{where}: an adder block leaves a phase")
    for r in by_role:
        if r[0] != "pg":
            need(value.get(r, 0) == start.get(r, 0), f"{where}: qubit {r} is not restored by its block")
    pgs = sorted((r for r in var if r[0] == "pg"), key=lambda r: r[1])
    x = [start[r] for r in pgs]
    out = [value.get(r, start[r]) for r in pgs]
    zero = {var[r]: 0 for r in pgs}
    d = [dd.restrict(o, zero) for o in out]
    need(all(o == s for o, s in zip(out, dd.add(x, d))), f"{where}: the block does not add to the pg register")
    return dd, d


def adder_block_structural(gates, q, pg, bits, k, where, cache):
    """What `adder_block` returns, with the addition proved once per pattern instead of by truth table."""
    key, (var, controls, role) = adder_pattern(gates, q, pg, bits, where)
    if key not in cache:
        cache[key] = adder_proof(key, var, where)
    dd, d = cache[key]
    values, group = _groups([bits.get(c) for c in controls], k)
    b = len(pg)
    cols = np.array(values, dtype=np.uint8).reshape(len(values), len(controls))
    s = np.zeros((len(values), 2), dtype=np.int64)
    for qv in (0, 1):
        at = {var[role[c]]: cols[:, i] for i, c in enumerate(controls)}
        at[var[("q",)]] = np.full(len(values), qv, dtype=np.uint8)
        s[:, qv] = sum(evaluate_many(dd, bit, at, len(values)).astype(np.int64) << i for i, bit in enumerate(d)) % (1 << b)
    return (s[:, 0] - s[:, 1])[group], (s[:, 0] + s[:, 1])[group]


def evaluate_many(dd, f, at, size):
    """dd.evaluate(f, .) on many assignments at once: `at` maps each variable to an array of 0/1 values."""
    memo = {0: np.zeros(size, dtype=bool), 1: np.ones(size, dtype=bool)}

    def go(x):
        got = memo.get(x)
        if got is None:
            v, lo, hi = dd.node[x]
            need(v in at, "a diagram reads a variable with no value")
            got = memo[x] = np.where(at[v].astype(bool), go(hi), go(lo))
        return got
    return go(f)


# --- 4 to 6. from rotations and Paulis to an operator ---

def step_error(t, merges):
    """The Frobenius error one plane rotation by the computed angle t adds (`Rotations.matrix`). t may be an array."""
    dt = 4 * UNIT * (2 * np.abs(t) + 4 * math.pi) * (1 + merges)
    return 2 * (dt + 2 * UNIT) + 2 * gamma(2)


_ZEROS = {}


def zeros(size):
    """A shared, read-only array of `size` zeros: a stack entry with no float angle holds this one."""
    got = _ZEROS.get(size)
    if got is None:
        got = _ZEROS[size] = np.zeros(size)
        got.flags.writeable = False
    return got


class Rotations:
    """The basis rotation in force, as a list of plane rotations whose neighbours have been cancelled."""

    def __init__(self, n, k, b):
        self.n, self.k, self.unit = n, k, 1 << b  # integer angles count pi / unit; exp(i r Z pi / unit)
        self.stack = []                           # (a, b, integer angles, float angles)
        self.phase_int = np.zeros(1 << k, dtype=np.int64)
        self.phase = np.zeros(1 << k)
        self.dist = np.zeros(1 << k)
        self.count = 0
        self.float_merges = 0  # sums of float angles, each a rounding of its own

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
                self.float_merges += bool(theta.any() and theta0.any())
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
        if not theta.any():
            theta = zeros(len(theta))
        keep = [(a, b, r, theta)] if r.any() or theta.any() else []
        self.stack[at:at + 1] = keep

    def angles(self):
        """Angles t with the rotation exp(t g_a g_b / 2), one row per input."""
        if not self.stack:
            return np.zeros((1 << self.k, 0))
        return np.stack([theta - 2 * math.pi * r / self.unit for _, _, r, theta in self.stack], axis=1)

    def matrix(self, angles):
        """O with F^dag g_a F = sum_b O[a, b] g_b for F the product so far, as a `Basis`.

        Its error: each angle t = theta - 2 pi r / unit is off by at most 4 u (2 |t| + 4 pi) (1 + m), as
        |theta| <= |t| + 4 pi, a word's angle from np.angle is within 8 pi u, and each of the m sums of
        float angles in this scope rounds once more; cos and sin are within |dt| + 2 u of the exact values
        (libm within one ulp). The computed 2x2 step differs from the exact one by [[dc, ds], [-ds, dc]], of
        spectral norm sqrt(dc^2 + ds^2) <= sqrt(2) (|dt| + 2 u), and acts on two rows of Frobenius norm
        sqrt(2); its products round by gamma_2 against |G| |X|, again at most 2 gamma_2 in Frobenius norm. So a
        step adds at most 2 (|dt| + 2 u) + 2 gamma_2, since the exact steps are orthogonal and keep earlier
        errors as they are. The sum, raised by 2% for the second-order terms, bounds ||O - O_exact||_F while
        it stays below 0.01. Any one row of O, computed by the same steps in any order, is within the same bound.
        """
        O = np.eye(2 * self.n)
        err = 0.0
        for (a, b, _, _), t in zip(self.stack, angles):
            c, s = math.cos(t), math.sin(t)
            O[[a, b]] = np.array([[c, s], [-s, c]]) @ O[[a, b]]
            err += step_error(t, self.float_merges)
        err *= 1.02
        need(err < 0.01, "a basis rotation too long for the error analysis")
        return Basis(O, err)


def rotate(poly, basis):
    """{mask: coefficient} with every g_a replaced by sum_b O[a, b] g_b. Degree at most MAX_DEGREE.

    The rows of O are orthonormal, so products with a repeated operator cancel and only
    the antisymmetric part is left. The bounds are set by `MajoranaForm.rotated`.
    """
    O = basis.m
    if (O == np.eye(len(O))).all():
        return Poly(poly)
    size, out = len(O), Poly()
    by_degree = {}
    for mask, c in poly.items():
        by_degree.setdefault(mask.bit_count(), []).append((mask, c))
    for d, items in by_degree.items():
        need(d <= MAX_DEGREE, f"a Pauli of {d} Majorana operators sits inside a basis rotation")
        if d == 0:
            out[0] = out.get(0, 0) + items[0][1]
            continue
        need(size ** d <= MAX_TENSOR, f"a rotated operator of degree {d} on {size} Majorana operators is too large "
                                      "for this form; give the target as integrals for the fermion form")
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
        # Python integers: 2n may exceed 63.
        for *at, c in zip(*(i.tolist() for i in idx), T[tuple(idx)].tolist()):
            mask = sum(1 << a for a in at)
            out[mask] = out.get(mask, 0) + c
    return out


def multiply(p, q):
    """Product of two polynomials in the Majorana operators."""
    out = Poly()
    for m1, c1 in p.items():
        for m2, c2 in q.items():
            swaps, m = 0, m1 >> 1
            while m:
                swaps += (m & m2).bit_count()
                m >>= 1
            out[m1 ^ m2] = out.get(m1 ^ m2, 0) + (-c1 * c2 if swaps & 1 else c1 * c2)
    return out


WORD = (1 << 64) - 1


def _words(v, w):
    return [(v >> (64 * i)) & WORD for i in range(w)]


def _ints(a, used):
    """Rows of a (words, inputs) uint64 table as Python integers."""
    parts = [a[w][used].tolist() for w in range(len(a))]
    if len(parts) == 1:
        return parts[0]
    return [sum(p << (64 * w) for w, p in enumerate(ps)) for ps in zip(*parts)]


def pauli_poly(items, n):
    """{(x, z, k): w} as a polynomial {mask: coefficient} in the Majorana operators."""
    out = {}
    for (x, z, k), w in items.items():
        m = majorana_mask(x, z, n)
        out[m] = out.get(m, 0) + w * 1j ** ((k - mask_pauli(m)[2]) % 4)
    return out


class Scope:
    """Runs the part that touches the system, for every value of its input qubits."""

    def __init__(self, circuit, inputs, adders="auto", proofs=None):
        self.sys = {q: i for i, q in enumerate(circuit["system"])}
        self.pg, self.inputs = list(circuit["pg"]), list(inputs)
        self.k = len(self.inputs)
        need(self.k <= 20, "a scope reads more than 20 qubits")
        self.bits = Bits(Bits.counter(self.inputs))
        self.start = dict(self.bits.v)
        self.n = len(self.sys)
        self.words = max(1, -(-self.n // 64))  # Pauli tables are multi-word, so the system has no fixed bound
        self.frame = Frame(self.n)
        self.rot = Rotations(self.n, self.k, len(self.pg))
        self.places = []  # [stack snapshot, angles, (x words, z words, k) per input], one per place with Paulis
        self.block = None
        self.blocks = 0
        self.touched = set()
        self.known = {}
        self.adders = adders
        self.proofs = {} if proofs is None else proofs
        self.matrices = {}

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
        need(name not in MARKS, f"{where}: {name} inside a scope")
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

    def adder(self, gates, q, where):
        mode = self.adders
        if mode == "auto":  # the truth table while it is small, as before; the diagrams past it
            mode = "table" if len(self.pg) + 1 + self.k <= 22 else "structure"
        if mode == "table":
            return adder_block(gates, q, self.pg, self.bits, self.k, where)
        return adder_block_structural(gates, q, self.pg, self.bits, self.k, where, self.proofs)

    def finish(self, gates, where):
        touched = {q for g in gates for q in qubits_of(g)}
        on = [q for q in touched if q in self.sys]
        need(len(on) == 1, f"{where}: a block must act on one system qubit, not {len(on)}")
        axis = self.frame.z[self.sys[on[0]]]
        self.blocks += 1
        zero = np.zeros(1 << self.k)
        if touched & set(self.pg):
            # The same gates on the same control values, on another system qubit, need no second check.
            others = sorted(touched - {on[0]})
            key = (tuple(tuple(-1 if q == on[0] else q for q in g) for g in gates),
                   tuple(self.bits.get(q) for q in others))
            if key not in self.known:
                self.known[key] = self.adder(gates, on[0], where)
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
        c = to_array(control, self.k).astype(np.uint64)
        stack = list(self.rot.stack)
        same_place = self.places and len(stack) == len(self.places[-1][0]) and all(
            a[:2] == b[:2] and (a[2] == b[2]).all() and (a[3] == b[3]).all() for a, b in zip(stack, self.places[-1][0]))
        if not same_place:
            size = 1 << self.k
            self.places.append([stack, self.rot.angles(), [np.zeros((self.words, size), dtype=np.uint64),
                                                            np.zeros((self.words, size), dtype=np.uint64),
                                                            np.zeros(size, dtype=np.int64)]])
        x, z, k = self.places[-1][2]
        px, pz = _words(p[0], self.words), _words(p[1], self.words)
        # The new Pauli multiplies from the left.
        count = np.zeros(1 << self.k, dtype=np.int64)
        for w in range(self.words):
            if pz[w]:
                count += np.bitwise_count(x[w] & np.uint64(pz[w])).astype(np.int64)
        k += c.astype(np.int64) * (p[2] + 2 * count)
        for w in range(self.words):
            if px[w]:
                x[w] ^= c * np.uint64(px[w])
            if pz[w]:
                z[w] ^= c * np.uint64(pz[w])

    def close(self):
        need(self.block is None, "a block is not closed")
        for q in set(self.bits.v) | set(self.start):
            need(same(self.bits.get(q), self.start.get(q, ZERO)), f"end of scope: qubit {q} is not restored")
        for _, _, r, theta in self.rot.stack:  # what did not cancel
            self.rot.dist = self.rot.dist + np.abs(theta - 2 * math.pi * r / self.rot.unit) / 2
        unit = self.rot.unit
        q = self.rot.phase_int % (2 * unit)
        phase = np.exp(1j * (self.rot.phase + math.pi * q / unit))
        # Multiples of pi / 2 exactly, so that a real operator stays real.
        exact = (self.rot.phase == 0) & ((2 * q) % unit == 0)
        phase[exact] = np.array([1, 1j, -1, -1j])[(2 * q[exact]) // unit % 4]
        return phase * self.frame.phase() * (1 - 2.0 * to_array(self.bits.sign, self.k))

    def matrix(self, place, angles):
        key = (id(place), np.asarray(angles).tobytes())
        if key not in self.matrices:
            keep, self.rot.stack = self.rot.stack, place[0]
            self.matrices[key] = self.rot.matrix(angles)
            self.rot.stack = keep
        return self.matrices[key]

    def describe(self):
        """For one place at most: (row of each input, [(planes, angles, matrix getter)], x, z, k per input)."""
        size = 1 << self.k
        need(len(self.places) <= 1, "a half of a reflection puts Paulis at more than one place")
        if not self.places:
            return np.zeros(size, dtype=np.int64), [((), (), None)], [0] * size, [0] * size, [0] * size
        place = self.places[0]
        planes = tuple((a, b) for a, b, _, _ in place[0])
        rows, row = np.unique(place[1], axis=0, return_inverse=True)
        keys = [(planes, tuple(r.tolist()), (lambda r=r: self.matrix(place, r))) for r in rows]
        all_ = np.arange(size)
        return (row.ravel(), keys, _ints(place[2][0], all_), _ints(place[2][1], all_),
                (place[2][2] % 4).tolist())

    def operator(self, weights, form):
        """sum over inputs of weights * G, in `form`. weights already carry the phases."""
        used = np.flatnonzero(weights)
        if not self.places or not len(used):
            return form.scalar(complex(weights[used].sum()))
        if len(self.places) == 1:  # one place: sum the Paulis of each basis first
            place = self.places[0]
            rows, group = np.unique(place[1][used], axis=0, return_inverse=True)
            group = group.ravel()
            x, z = _ints(place[2][0], used), _ints(place[2][1], used)
            k = (place[2][2][used] % 4).tolist()
            items = [{} for _ in rows]
            for g, *p, w in zip(group.tolist(), x, z, k, weights[used].tolist()):
                items[g][tuple(p)] = items[g].get(tuple(p), 0) + w
            total = form.zero()
            for angles, it in zip(rows, items):
                form.add_into(total, form.rotated(it, self.matrix(place, angles)))
            return total
        need(form.majorana, "Paulis at more than one place need the Majorana form")
        total = form.zero()
        for j in used.tolist():
            poly = form.scalar(1.0)
            for place in self.places:
                p = (_ints(place[2][0], [j])[0], _ints(place[2][1], [j])[0], int(place[2][2][j]))
                if p[:2] != (0, 0) or p[2] % 4:
                    poly = form.product(form.rotated({p: 1.0}, self.matrix(place, place[1][j])), poly)
            form.add_into(total, poly, complex(weights[j]))
        return total


# --- 6b. the two forms an operator is derived in ---

class MajoranaForm:
    """Polynomials {mask: coefficient} in the 2n Majorana operators: any operator, for small n."""
    majorana = True

    def __init__(self, n):
        self.n = n

    def zero(self):
        return Poly()

    def scalar(self, c):
        return Poly({0: c}, nrm=abs(c), L=abs(c), err=UNIT * abs(c))

    def add_into(self, total, part, scale=1.0):
        for m, c in part.items():
            total[m] = total.get(m, 0) + scale * c
        return _added(total, part, scale)

    def rotated(self, items, basis):
        """sum w F^dag P F. Bounds, with S = sum |w| and rho = sqrt(2n) (1 + e) the largest l1 norm of a row:

        each g_a goes to a row of O, of l1 norm at most sqrt(2n) exactly and rho computed, so a monomial
        of degree d has l1 norm at most rho^d after antisymmetrising; an error e in O changes it by at
        most d sqrt(2n) e rho^(d-1); its tensor contractions and antisymmetrising sum at most
        2 n d + d! + 4 roundings. Each monomial is a Pauli operator, of norm 1.
        """
        poly = Poly(pauli_poly(items, self.n))
        S = math.fsum(abs(w) for w in items.values()) * (1 + gamma(len(items) + 2))
        size = 2 * self.n
        if basis is None or (basis.m == np.eye(size)).all():
            # `rotate` is a no-op when O == I (zero tensor contractions, so L stays S). If a sequence
            # of rotations returned numerically to I with Frobenius residual e = basis.err, every
            # factor in F^dag (g_{a1}...g_{ad}) F - g_{a1}...g_{ad} is unitary, giving linear error
            # at most d * sqrt(2n) * e by telescoping instead of rho^d.
            d = max((m.bit_count() for m in poly), default=0)
            e = 0.0 if basis is None else up(d * math.sqrt(size) * basis.err, 4)
            poly.nrm, poly.L, poly.err = S, up(S, 4), up(S * (e + gamma(4)), 2)
            return poly
        d = max((m.bit_count() for m in poly), default=0)
        rho = math.sqrt(size) * (1 + basis.err)
        out = rotate(poly, basis)
        out.nrm, out.L = S, S * rho ** d
        out.err = S * (d * math.sqrt(size) * basis.err * rho ** max(d - 1, 0) + gamma(size * d + 32) * rho ** d)
        return out

    def product(self, a, b):
        out = multiply(a, b)
        return _product_bounds(out, a, b, gamma(len(a) * len(b) + 4))


def _added(total, part, scale):
    """The bounds of total += scale part: each coefficient add rounds once, by at most u times the new l1 norm."""
    if not hasattr(total, "err"):  # a plain polynomial, such as a target's: no bounds are kept
        return total
    s = abs(scale)
    total.nrm += s * getattr(part, "nrm", 0.0)
    total.L += s * getattr(part, "L", 0.0) * (1 + 2 * UNIT)
    total.err += s * getattr(part, "err", 0.0) + 2 * UNIT * total.L
    return total


def _product_bounds(out, a, b, g, c=1.0):
    """||AB - A'B'|| <= e_a (|B| + e_b) + |A| e_b, plus the rounding of the product's coefficients."""
    out.nrm = a.nrm * b.nrm
    out.L = c * a.L * b.L * (1 + g)
    out.err = a.err * (b.nrm + b.err) + a.nrm * b.err + g * c * a.L * b.L
    return out


class Fermion:
    """c + sum_ij h[i, j] a_i^dag a_j + sum over spins (s, t) of X[s, t][a, b, c, d] a_(a s)^dag a_(c t)^dag a_(d t) a_(b s).

    Spin-orbital i is system qubit i: spatial orbital i // 2, spin i % 2 (Jordan-Wigner, interleaved),
    with a_i = (g_2i + i g_2i+1) / 2 for the Majorana operators of `majorana`.
    """

    def __init__(self, N, c=0.0, h=None, X=None):
        self.N, self.n = N, N // 2
        self.c = c
        self.h = np.zeros((N, N), dtype=complex) if h is None else h
        self.X = {} if X is None else X
        # For a derived operator: a bound on its norm, on the l1 norm of its coefficients, and on the
        # norm of the difference between the operator its coefficients give and the exact one.
        self.nrm = self.L = self.err = 0.0

    def trace(self):
        """tr(op) / 2^N."""
        t = self.c + np.trace(self.h) / 2
        for (s, u), X in self.X.items():
            t += (np.einsum("aacc->", X) - (np.einsum("acca->", X) if s == u else 0)) / 4
        return t


def _spin_blocks(M, where):
    need(not M[0::2, 1::2].any() and not M[1::2, 0::2].any(), f"{where} mixes the two spins")
    return M[0::2, 0::2], M[1::2, 1::2]


class FermionForm:
    """Normal-ordered fermion operators of at most two bodies, for rotations that are orbital rotations per spin."""
    majorana = False

    def __init__(self, N):
        need(N % 2 == 0, "the fermion form needs both spins of every orbital")
        self.N = N

    def zero(self):
        return Fermion(self.N)

    def scalar(self, c):
        out = Fermion(self.N, c)
        out.nrm = out.L = abs(c)
        out.err = UNIT * abs(c)
        return out

    def add_into(self, total, part, scale=1.0):
        total.c += scale * part.c
        total.h += scale * part.h
        for key, X in part.X.items():
            if key in total.X:
                if np.iscomplexobj(X) and not np.iscomplexobj(total.X[key]):
                    total.X[key] = total.X[key].astype(complex)
                total.X[key] += scale * X
            else:
                total.X[key] = scale * X
        return _added(total, part, scale)

    def orbital_rotation(self, basis):
        """R with F^dag a_i F = sum_j R[i, j] a_j, from O with F^dag g_a F = sum_b O[a, b] g_b."""
        if basis is None:
            return np.eye(self.N)
        O = basis.m
        R = O[0::2, 0::2]
        need((O[1::2, 1::2] == R).all() and not O[0::2, 1::2].any() and not O[1::2, 0::2].any(),
             "a rotation does not conserve the number of electrons, which the fermion form needs")
        _spin_blocks(R, "a rotation")
        return R

    def rotated(self, items, basis):
        """F^dag (sum of Z strings) F for an orbital rotation F.

        Bounds, with S = sum |w| and rho = sqrt(n) (1 + e): a row of R has n entries, one spin, so its l1
        norm is at most sqrt(n) exactly and rho computed. The constant takes at most S, the one-body part
        4 S rho^2 and the two-body part 4 S rho^4. An error e in R changes them by at most 2 sqrt(n) e rho
        and 4 sqrt(n) e rho^3 per unit, and their products and sums take at most 2 n + 8 roundings. Each
        monomial a^dag a or a^dag a^dag a a has norm at most 1, and each item, a rotated Z string, norm 1.
        """
        N, n = self.N, self.N // 2
        R = self.orbital_rotation(basis)
        c0, lin, quad = 0, np.zeros(N, dtype=complex), np.zeros((N, N), dtype=complex)
        for (x, z, k), w in items.items():
            need(x == 0, "the fermion form takes only Z strings at a rotated place")
            coef = w * 1j ** k
            on = []
            while z:
                on.append((z & -z).bit_length() - 1)
                z &= z - 1
            need(len(on) <= 2, "a Z string on more than two qubits sits inside a basis rotation")
            c0 += coef  # Z_i = 1 - 2 n_i, so Z_i Z_j = 1 - 2 n_i - 2 n_j + 4 n_i n_j
            for i in on:
                lin[i] -= 2 * coef
            if len(on) == 2:
                quad[on[0], on[1]] += 4 * coef
        out = Fermion(N, c0, (R.T * lin) @ R)
        if quad.any():
            Rs = _spin_blocks(R, "a rotation")
            real = not quad.imag.any()
            M = [(B[:, :, None] * B[:, None, :]).reshape(n, n * n) for B in Rs]
            for s in (0, 1):
                for t in (0, 1):
                    C = quad[s::2, t::2]
                    if C.any():
                        C = C.real if real else C
                        # n_i n_j, i != j, rotated: sum R_ia R_ib R_jc R_jd a_a^dag a_c^dag a_d a_b, exactly.
                        out.X[s, t] = (M[s].T @ C @ M[t]).reshape(n, n, n, n)
        S = math.fsum(abs(w) for w in items.values()) * (1 + gamma(len(items) + 2))
        e = 0.0 if basis is None else basis.err
        rho = math.sqrt(n) * (1 + e)
        out.nrm, out.L = S, S * (1 + 4 * rho ** 2 + 4 * rho ** 4)
        out.err = S * (8 * math.sqrt(n) * e * rho + 16 * math.sqrt(n) * e * rho ** 3
                       + gamma(2 * N + 8) * (1 + 4 * rho ** 2 + 4 * rho ** 4))
        return out

    def product(self, a, b):
        """a b for two operators of at most one body each."""
        need(not a.X and not b.X, "a product of two-body operators is not formed")
        out = Fermion(self.N, a.c * b.c, a.c * b.h + b.c * a.h + a.h @ b.h)
        A, B = _spin_blocks(a.h, "an averaged operator"), _spin_blocks(b.h, "an averaged operator")
        for s in (0, 1):
            for t in (0, 1):
                X = np.multiply.outer(A[s], B[t])
                out.X[s, t] = X.real if not X.imag.any() else X
        # The coefficients: c c', c h' + c' h, h h' (N terms each) and four outer products, of l1 norm
        # at most 6 L L' in all.
        return _product_bounds(out, a, b, gamma(self.N + 4), 6.0)


class FloatSums:
    """Reductions in doubles, each raised so that it bounds the exact value of the stored numbers."""
    name = "doubles"

    @staticmethod
    def lift(x):
        return float(x)

    @staticmethod
    def abs_sum(a):
        a = np.asarray(a).ravel()
        return up(math.fsum(np.abs(a).tolist()), 4) if a.size else 0.0  # |complex| within 2 u; fsum exact-rounded

    @staticmethod
    def fro(a):
        a = np.asarray(a).ravel()
        return up(math.sqrt(math.fsum((np.abs(a) ** 2).tolist())), 8) if a.size else 0.0

    @staticmethod
    def sum(xs):
        xs = list(xs)
        return up(math.fsum(xs), 4) if xs else 0.0

    @staticmethod
    def raise_(x, k):
        if isinstance(x, np.ndarray):
            return x * (1 + gamma(k + 2))
        return up(x, k)

    sqrt = staticmethod(math.sqrt)

    # Batched: one bound per row of a 2-D array, by numpy sums in any order: a sum of m nonnegative
    # roundings is within gamma_m of the exact sum (Higham, 4.2), squares and moduli add a few u.
    @staticmethod
    def abs_sums(a):
        a = np.asarray(a)
        return np.abs(a).sum(axis=1) * (1 + gamma(a.shape[1] + 4))

    @staticmethod
    def fros(a):
        a = np.asarray(a)
        return np.sqrt((np.abs(a) ** 2).sum(axis=1)) * (1 + gamma(a.shape[1] + 8))

    @staticmethod
    def dots(s, x, y):
        """sum_i s_i x_i y_i per row, of nonnegative numbers."""
        return (s * x * y).sum(axis=1) * (1 + gamma(s.shape[1] + 6))

    @classmethod
    def factored(cls, s, us, vs):
        """sum_i s_ki |u_ki| |v_ki| per k, for s (K, r) nonnegative and the vectors as rows of us and vs (K r, .)."""
        K, r = s.shape
        return cls.dots(s, cls.fros(us).reshape(K, r), cls.fros(vs).reshape(K, r))


def exact_sum(a, squared=False):
    """The exact sum of the doubles in a, or of their squares, as (integer M, exponent E): the sum is M 2^E.

    Each double is m 2^e with m an integer of at most 53 bits (np.frexp). The m are split into 14-bit limbs
    so that numpy's int64 sums cannot overflow, summed per exponent, and the per-exponent sums joined as
    Python integers: no rounding anywhere.
    """
    a = np.asarray(a, dtype=float).ravel()
    a = a[a != 0]
    if not a.size:
        return 0, 0
    need(np.isfinite(a).all(), "a sum of numbers that are not finite")
    m, e = np.frexp(np.abs(a))
    M = (m * 2.0 ** 53).astype(np.int64)
    e = e.astype(np.int64) - 53
    sign = np.where(a < 0, -1, 1)
    limbs = [(M >> (14 * i)) & ((1 << 14) - 1) for i in range(4)]
    if squared:
        terms = [(i + j, (1 if i == j else 2) * limbs[i] * limbs[j]) for i in range(4) for j in range(i, 4)]
        e = 2 * e
    else:
        terms = [(i, sign * limbs[i]) for i in range(4)]
    order = np.argsort(e, kind="stable")
    es = e[order]
    starts = np.flatnonzero(np.r_[True, es[1:] != es[:-1]])
    exps = es[starts].tolist()
    total, low = 0, exps[0]
    sums = [(shift, np.add.reduceat(v[order], starts).tolist()) for shift, v in terms]
    for g, ex in enumerate(exps):
        part = sum(int(vals[g]) << (14 * shift) for shift, vals in sums)
        total += part << (ex - low)
    return total, low


def _two_sum(a, b):
    """Knuth's TwoSum: s + e == a + b exactly, s = fl(a + b), for arrays of doubles (IEEE operations only)."""
    s = a + b
    bb = s - a
    return s, (a - (s - bb)) + (b - bb)


def _two_square(a):
    """p + q == a * a exactly (Dekker's product with Veltkamp's split), for arrays of doubles below 2^500."""
    p = a * a
    c = 134217729.0 * a
    hi = c - (c - a)
    lo = a - hi
    return p, ((hi * hi - p) + 2 * hi * lo) + lo * lo


def sums_rows(x):
    """Per row of x (K, m): (hi, lo, depth) with |hi + lo - exact row sum| <= 2 depth^2 u^2 sum |x| (depth = levels).

    A pairwise cascade of TwoSums: the hi parts are transformed without error, and only the errors e,
    with sum |e| <= depth u sum |x|, are summed in plain doubles, within gamma_(2 depth) of their sum.
    """
    hi = np.asarray(x, dtype=float)
    lo = np.zeros_like(hi)
    depth = 0
    while hi.shape[1] > 1:
        if hi.shape[1] % 2:
            hi = np.concatenate([hi, np.zeros((len(hi), 1))], axis=1)
            lo = np.concatenate([lo, np.zeros((len(lo), 1))], axis=1)
        s, e = _two_sum(hi[:, 0::2], hi[:, 1::2])
        hi, lo = s, (lo[:, 0::2] + lo[:, 1::2]) + e
        depth += 1
    return hi[:, 0], lo[:, 0], max(depth, 1)


class MpSums:
    """The same reductions in mpmath at 128 bits, from the same stored doubles: the second safeguard."""
    name = "mpmath"

    def __init__(self):
        from mpmath.ctx_mp import MPContext
        self.m = MPContext()
        self.m.prec = 128

    def lift(self, x):
        return self.m.mpf(float(x))

    def exact(self, a, squared=False):
        """The exact sum (`exact_sum`) as an mpf at 128 bits."""
        M, E = exact_sum(a, squared)
        return self.m.ldexp(self.m.mpf(M), E)

    def abs_sum(self, a):
        a = np.asarray(a).ravel()
        if np.iscomplexobj(a):  # |z| in doubles is within 2 u of the exact modulus, so raise it by 4 u
            return self.exact(np.abs(a)) * (1 + self.m.mpf(2) ** -50)
        return self.exact(np.abs(a))

    def fro(self, a):
        a = np.asarray(a).ravel()
        if np.iscomplexobj(a):
            return self.m.sqrt(self.exact(a.real, True) + self.exact(a.imag, True))
        return self.m.sqrt(self.exact(a, True))

    # Batched, as for FloatSums: object arrays of mpf, one per row, from `sums_rows`: hi + lo is within
    # 2 depth^2 u^2 (1 + 2 u) of the exact sum of nonnegative terms (the q of a square is at most u p).
    def _rows(self, terms):
        hi, lo, depth = sums_rows(terms)
        lift = 1 + self.m.mpf(2 * depth * depth + 1) * self.m.mpf(2) ** -104
        return np.array([(self.m.mpf(h) + self.m.mpf(l)) * lift for h, l in zip(hi.tolist(), lo.tolist())] + [None],
                        dtype=object)[:-1]

    def abs_sums(self, a):
        a = np.asarray(a)
        out = self._rows(np.abs(a))
        return out * (1 + self.m.mpf(2) ** -50) if np.iscomplexobj(a) else out

    def fros(self, a):
        a = np.asarray(a)
        parts = [a.real, a.imag] if np.iscomplexobj(a) else [a]
        terms = np.concatenate([t for x in parts for t in _two_square(np.abs(x))], axis=1)
        tiny = self.m.mpf(terms.shape[1]) * self.m.mpf(2) ** -1000  # squares that underflow
        return np.array([self.m.sqrt(v + tiny) for v in self._rows(terms)] + [None], dtype=object)[:-1]

    def dots(self, s, x, y):
        return np.array([self.m.fsum(self.lift(si) * xi * yi for si, xi, yi in zip(sr.tolist(), xr, yr))
                         for sr, xr, yr in zip(np.asarray(s), x, y)] + [None], dtype=object)[:-1]

    def max_fro(self, a):
        """One mpf at least the Frobenius norm of every row of a: each row's sum of squares is at most its
        (hi + lo) lift from `sums_rows`, so at most (max hi + max lo) lift."""
        a = np.asarray(a)
        parts = [a.real, a.imag] if np.iscomplexobj(a) else [a]
        terms = np.concatenate([t for x in parts for t in _two_square(np.abs(x))], axis=1)
        hi, lo, depth = sums_rows(terms)
        lift = 1 + self.m.mpf(2 * depth * depth + 1) * self.m.mpf(2) ** -104
        tiny = self.m.mpf(terms.shape[1]) * self.m.mpf(2) ** -1000  # squares that underflow
        return self.m.sqrt((self.m.mpf(float(hi.max())) + self.m.mpf(float(lo.max()))) * lift + tiny)

    def factored(self, s, us, vs):
        """As FloatSums.factored, with every |u| and |v| bounded by the largest (`max_fro`): sum_i s_ki times
        max |u| max |v|. Singular vectors have norm 1 to within a few u, so this is looser by about 1e-15
        relative, and it takes one mpf per k instead of one per vector, the bulk of the recheck at FeMoco size."""
        return self.abs_sums(s) * (self.max_fro(us) * self.max_fro(vs))

    def sum(self, xs):
        return self.m.fsum(xs)

    def raise_(self, x, k):
        return x * (1 + self.m.mpf(2) ** -120)

    def sqrt(self, x):
        return self.m.sqrt(x)


def _residual(Mx, U, s, Vh):
    """R = Mx - U diag(s) Vh in doubles, and the shadow |Mx| + |U| diag(s) |Vh|: |R_exact - R| <= gamma_(k+2) shadow."""
    return Mx - (U * s) @ Vh, np.abs(Mx) + (np.abs(U) * s) @ np.abs(Vh)


def trace_norm_ub(Mx, R=FloatSums):
    """An upper bound on the trace norm of the stored matrix Mx, valid whatever the accuracy of its SVD.

    With the computed U, s, Vh: Mx = sum_i s_i u_i v_i^H + Res exactly, so ||Mx||_* <= sum_i s_i |u_i| |v_i|
    + ||Res||_* and ||Res||_* <= sqrt(r) ||Res||_F; Res is computed with the error of `_residual`.
    """
    Mx = np.asarray(Mx)
    if not Mx.any():
        return R.lift(0)
    U, s, Vh = np.linalg.svd(Mx)
    k = len(s)
    res, shadow = _residual(Mx, U[:, :k], s, Vh[:k])
    factored = R.sum(R.lift(x) * R.fro(U[:, i]) * R.fro(Vh[i]) for i, x in enumerate(s.tolist()))
    rest = R.fro(res) + R.lift(gamma(k + 2)) * R.fro(shadow) * R.lift(1 + gamma(k + 2))
    return R.raise_(factored + R.sqrt(R.lift(min(Mx.shape))) * rest, 8)


def spectral_ub(Mx, R=FloatSums):
    """An upper bound on the spectral norm of the stored matrix Mx, valid whatever the accuracy of its SVD.

    ||U diag(s) Vh|| <= s_max ||U|| ||Vh||, ||U||^2 <= 1 + ||U^H U - I||_F, and the residual by its Frobenius norm.
    """
    Mx = np.asarray(Mx)
    if not Mx.any():
        return R.lift(0)
    U, s, Vh = np.linalg.svd(Mx)
    k = len(s)
    U, Vh = U[:, :k], Vh[:k]
    res, shadow = _residual(Mx, U, s, Vh)

    def defect(Q):
        G = Q.conj().T @ Q
        return R.fro(G - np.eye(len(G))) + R.lift(gamma(len(Q) + 2)) * R.fro(np.abs(Q).T @ np.abs(Q)) + R.lift(UNIT)
    top = R.lift(s[0]) * R.sqrt((1 + defect(U)) * (1 + defect(Vh.conj().T)))
    rest = R.fro(res) + R.lift(gamma(k + 2)) * R.fro(shadow) * R.lift(1 + gamma(k + 2))
    return R.raise_(top + rest, 8)


def centred_ub(u, R=FloatSums):
    """A bound on ||sum u_ab (a_a^dag a_b - delta_ab / 2)||: half the trace norms of its Hermitian parts.

    For Hermitian h it is sum_k eps_k (n_k - 1/2), of norm sum |eps_k| / 2 = ||h||_* / 2. Forming h = (u + u^H) / 2
    and k = (u - u^H) / 2i rounds once per entry, by at most u (|u| + |u^H|) / 2, which the trace norm sees as at
    most sqrt(n) times its Frobenius norm.
    """
    h, k = (u + u.conj().T) / 2, (u - u.conj().T) / 2j
    form = R.lift(UNIT) * R.sqrt(R.lift(len(u))) * R.fro(np.abs(u) + np.abs(u.conj().T))
    return R.raise_((trace_norm_ub(h, R) + trace_norm_ub(k, R)) / 2 + form, 4)


def trace_norm_ubs(Ms, R=FloatSums):
    """`trace_norm_ub` of every matrix of a stack (K, a, b) at once: an array of K bounds, by the same argument."""
    Ms = np.asarray(Ms)
    K, a, b = Ms.shape
    U, s, Vh = np.linalg.svd(Ms)
    k = s.shape[1]
    U, Vh = U[:, :, :k], Vh[:, :k, :]
    res = Ms - (U * s[:, None, :]) @ Vh
    shadow = np.abs(Ms) + (np.abs(U) * s[:, None, :]) @ np.abs(Vh)
    factored = R.factored(s, np.swapaxes(U, 1, 2).reshape(K * k, a), Vh.reshape(K * k, b))
    g = R.lift(gamma(k + 2))
    rest = R.fros(res.reshape(K, -1)) + g * R.fros(shadow.reshape(K, -1)) * R.lift(1 + gamma(k + 2))
    return R.raise_(factored + R.sqrt(R.lift(min(a, b))) * rest, 8)


def centred_ubs(us, R=FloatSums):
    """`centred_ub` of every matrix of a stack (K, n, n) at once."""
    us = np.asarray(us)
    K, n, _ = us.shape
    uh = np.conj(np.swapaxes(us, 1, 2))
    h, k = (us + uh) / 2, (us - uh) / 2j
    form = R.lift(UNIT) * R.sqrt(R.lift(n)) * R.fros((np.abs(us) + np.abs(uh)).reshape(K, -1))
    return R.raise_((trace_norm_ubs(h, R) + trace_norm_ubs(k, R)) / 2 + form, 4)


_SVD = {}


def _svd(Mx):
    """np.linalg.svd(Mx), kept for the mpmath recheck, which bounds from the same factors (`release_svds`)."""
    import hashlib
    key = (Mx.shape, Mx.dtype.str, hashlib.sha256(np.ascontiguousarray(Mx).tobytes()).hexdigest())
    got = _SVD.get(key)
    if got is None:
        got = _SVD[key] = np.linalg.svd(Mx)
    return got


def release_svds():
    _SVD.clear()


def product_ub(Mx, n, R=FloatSums, chunk=512):
    """A bound on ||sum M[(a, b), (c, d)] A_ab B_cd|| for centred one-body A and B, whatever the SVD's accuracy.

    With the computed singular triples of the large singular values, M = sum_k s_k u_k v_k^T + Res exactly. Each
    term is bounded by s_k `centred_ub`(u_k) `centred_ub`(v_k); each A_ab B_cd has norm at most 1, so the
    residual adds at most sum |Res|, computed with the error of `_residual`. The singular vectors are bounded
    `chunk` at a time (`centred_ubs`).
    """
    if not Mx.any():
        return R.lift(0)
    U, sv, Vt = _svd(Mx)
    big = np.flatnonzero(sv > sv[0] * 1e-13)
    Ub, sb, Vb = U[:, big], sv[big], Vt[big]
    res, shadow = _residual(Mx, Ub, sb, Vb)
    terms = []
    for i in range(0, len(big), chunk):
        cu = centred_ubs(Ub[:, i:i + chunk].T.reshape(-1, n, n), R)
        cv = centred_ubs(Vb[i:i + chunk].reshape(-1, n, n), R)
        terms += list(sb[i:i + chunk] * cu * cv if R is FloatSums else
                      [R.lift(s) * x * y for s, x, y in zip(sb[i:i + chunk].tolist(), cu, cv)])
    factored = R.sum(terms)
    rest = R.abs_sum(res) + R.lift(gamma(len(big) + 2)) * R.abs_sum(shadow) * R.lift(1 + gamma(len(big) + 2))
    return R.raise_(factored + rest, 4)


def l1(op, R=FloatSums):
    """The l1 norm of a fermion operator's stored coefficients, an upper bound on its norm."""
    return R.raise_(abs(R.lift(abs(op.c))) + R.abs_sum(op.h) + R.sum(R.abs_sum(X) for X in op.X.values()), 4)


def _blocks(a, b):
    n = a.n
    zero = np.zeros((n,) * 4)
    return {key: a.X.get(key, zero) - b.X.get(key, zero) for key in {(s, t) for s in (0, 1) for t in (0, 1)}}


def _antisymmetrised(X):
    return X - X.transpose(2, 1, 0, 3) - X.transpose(0, 3, 2, 1) + X.transpose(2, 3, 0, 1)


def centred_parts(op):
    """op as c + sum h_ij A_ij + sum over spins s of sum Q_s[a, b, c, d] A^s_ab A^s_cd + sum M[a, b, c, d] A^up_ab A^dn_cd.

    A_ij = a_i^dag a_j - delta_ij / 2 on spin-orbitals, A^s_ab the same on orbitals of spin s. Exact,
    from a_(a up)^dag a_(c dn)^dag a_(d dn) a_(b up) = E^up_ab E^dn_cd, a_a^dag a_c^dag a_d a_b = E_ab E_cd -
    delta_bc E_ad for one spin, and E = A + delta / 2.
    """
    d = _blocks(op, Fermion(op.N))
    c, h, Q = op.c + np.trace(op.h) / 2, op.h.astype(complex).copy(), {}
    for s in (0, 1):
        q = _antisymmetrised(d[s, s]) / 4  # the same operator with symmetric coefficients
        if not q.any():
            continue
        h[s::2, s::2] += (np.einsum("aacd->cd", q) + np.einsum("abcc->ab", q)) / 2 - np.einsum("abbd->ad", q)
        c += np.einsum("aacc->", q) / 4 - np.einsum("abba->", q) / 2
        Q[s] = q
    M = d[0, 1] + d[1, 0].transpose(2, 3, 0, 1)
    if M.any():
        h[0::2, 0::2] += np.einsum("abcc->ab", M) / 2
        h[1::2, 1::2] += np.einsum("aacd->cd", M) / 2
        c += np.einsum("aacc->", M) / 4
    return c, h, Q, M


def fermion_distance(a, b, R=FloatSums):
    """An upper bound on ||a - b|| for the stored coefficients of a and b, from coefficients made unique.

    The smaller of two valid bounds: the sum of |coefficient| over normal-ordered monomials
    (two-body ones antisymmetrised), each of norm at most 1; and the form of `centred_parts`, with
    products bounded by `product_ub` and one-body parts by `centred_ub`. A Z string is a product of
    centred operators, so the second fits the errors of these circuits. The rounding of the difference,
    of the antisymmetrising and of `centred_parts` is added: at most gamma_(n^2 + 8) times 8 l1(a - b), plus
    u (l1(a) + l1(b)) for the difference itself (`centred_parts` sums at most n^2 + 4 coefficients into each of
    its outputs, with factors of at most 1, and each input enters outputs of total weight at most 8).
    """
    n = a.n
    dh, dc = a.h - b.h, a.c - b.c
    d = _blocks(a, b)
    diff = Fermion(a.N, dc, dh, d)
    i = np.arange(n)
    below = (i[:, None, None, None] < i[None, None, :, None]) & (i[None, :, None, None] < i[None, None, None, :])
    size = R.lift(2 * UNIT) * (l1(a, R) + l1(b, R))
    exact = R.lift(gamma(n * n + 8) * 8) * l1(diff, R)
    plain = R.lift(abs(dc))
    one = R.abs_sum(dh)
    tn = trace_norm_ub(dh, R)
    plain = plain + (one if one < tn else tn)
    for s in (0, 1):
        plain = plain + R.abs_sum(_antisymmetrised(d[s, s])[below])
    plain = plain + R.abs_sum(d[0, 1] + d[1, 0].transpose(2, 3, 0, 1))
    c, h, Q, M = centred_parts(diff)
    centred = R.lift(abs(c)) + centred_ub(h, R) + R.sum(product_ub(q.reshape(n * n, n * n), n, R) for q in Q.values())
    if M.any():
        centred = centred + product_ub(M.reshape(n * n, n * n), n, R)
    best = plain if plain < centred else centred
    return R.raise_(best + size + exact, 4), {"plain": plain, "centred": centred}


def fermion_to_pauli(op):
    """The Pauli strings {(x, z): c} of a fermion operator, through the Majorana operators. For small N."""
    def ladder(i, dagger):
        i = int(i)
        return {1 << 2 * i: 0.5, 1 << 2 * i + 1: -0.5j if dagger else 0.5j}
    N, n, poly = op.N, op.n, {0: op.c}
    for i, j in zip(*np.nonzero(op.h)):
        MajoranaForm(N).add_into(poly, multiply(ladder(i, True), ladder(j, False)), op.h[i, j])
    for (s, t), X in op.X.items():
        for a, b, c, d in zip(*np.nonzero(X)):
            term = multiply(multiply(ladder(2 * a + s, True), ladder(2 * c + t, True)),
                            multiply(ladder(2 * d + t, False), ladder(2 * b + s, False)))
            MajoranaForm(N).add_into(poly, term, X[a, b, c, d])
    return pauli_terms(poly)


class Integrals:
    """A target given by integrals: c + sum h_pq E_pq + 1/2 sum g_pqrs sum_st a_(p s)^dag a_(r t)^dag a_(t s) a_(q s).

    E_pq = sum_s a_(p s)^dag a_(q s); spin-orbital 2p + s is system qubit 2p + s. traceless=True
    removes the identity part, as the committed Pauli strings do.
    """

    def __init__(self, h, g, constant=0.0, traceless=False):
        self.h, self.g, self.constant, self.traceless = np.asarray(h), np.asarray(g), constant, traceless

    def fermion(self):
        n = len(self.h)
        op = Fermion(2 * n, self.constant, np.kron(self.h, np.eye(2)).astype(complex),
                     {(s, t): self.g / 2 for s in (0, 1) for t in (0, 1)})
        if self.traceless:
            op.c -= op.trace()
        return op


def number_shift(f, N, form):
    """f0 + f1 N + f2 N^2, N the number of electrons, in `form` (Pauli strings for the Majorana form)."""
    f0, f1, f2 = f
    if not form.majorana:
        n = N // 2
        X = np.zeros((n,) * 4)
        X[np.arange(n)[:, None], np.arange(n)[:, None], np.arange(n)[None, :], np.arange(n)[None, :]] = f2
        # N^2 = N + sum_(i != j) a_i^dag a_j^dag a_j a_i; the term i = j is 0 after antisymmetrising.
        return Fermion(N, f0, (f1 + f2) * np.eye(N, dtype=complex), {(s, t): X.copy() for s in (0, 1) for t in (0, 1)})
    # N = N/2 - 1/2 sum Z_i; N^2 = (N/2 + N(N-1)/4) - N/2 sum Z_i + 1/2 sum_(i<j) Z_i Z_j.
    out = {(0, 0): f0 + f1 * N / 2 + f2 * (N / 2 + N * (N - 1) / 4)}
    for i in range(N):
        out[0, 1 << i] = -f1 / 2 - f2 * N / 2
        for j in range(i):
            out[0, 1 << i | 1 << j] = f2 / 2
    return out


def shift_operator(o, N, N0):
    """O (N - N0) for O = sum_pq xi_pq E_pq + kappa, E_pq = sum_s a_(p s)^dag a_(q s): the BLISS form.

    O commutes with N, so O (N - N0) is Hermitian for real symmetric xi and vanishes on the sector of N0
    electrons. Exactly, E_pq N = E_pq + sum_(s, t, r) a_(p s)^dag a_(r t)^dag a_(r t) a_(q s), so

        O (N - N0) = sum xi_pq [two-body (p, q, r, r)] + (1 - N0) sum xi_pq E_pq + kappa N - kappa N0.
    """
    xi, kappa = o
    xi = np.asarray(xi, dtype=float)
    n = N // 2
    need(xi.shape == (n, n) and (xi == xi.T).all(), "the shift's one-body part must be a real symmetric orbital matrix")
    X = np.einsum("pq,rs->pqrs", xi, np.eye(n))
    h = (1 - N0) * np.kron(xi, np.eye(2)) + kappa * np.eye(N)
    return Fermion(N, -kappa * N0, h.astype(complex), {(s, t): X.copy() for s in (0, 1) for t in (0, 1)})


# --- 7. the phase gradient register ---
#
# The words that prepare and unprepare the phase gradient state are judged in exact arithmetic, not in doubles.
# A word is a product of one-qubit Clifford+T gates, so its matrix has entries in Z[omega] / sqrt(2)^k, omega =
# e^(i pi / 4) (`ExactWord`), and is computed with no rounding at all. Only the final overlaps with the ideal state,
# whose phases pi / 2^i are not in that ring for i >= 3, are evaluated, in outward-rounded fixed-point interval
# arithmetic at GRADIENT_BITS bits on Python integers (`Box`), so every number is enclosed by a proven interval.
# In doubles the 2x2 products cost 8 u per entry and gate, and with thousands of gates the term sqrt(2 e) that
# rounding added to each sine, about 3e-6, outweighed the words' own error; here the allowance is about 2^-250.

GRADIENT_BITS = 256


class Box:
    """A real interval [lo, hi] 2^-GRADIENT_BITS, lo and hi integers. Every operation rounds outward, so its result
    contains the exact result of the operation on every pair of points of its operands (inclusion isotony)."""
    __slots__ = ("lo", "hi")
    P = GRADIENT_BITS

    def __init__(self, lo, hi):
        need(lo <= hi, "an empty interval")
        self.lo, self.hi = lo, hi

    @classmethod
    def exact(cls, n):
        """The integer n, exactly."""
        return cls(n << cls.P, n << cls.P)

    def __add__(self, o):
        return Box(self.lo + o.lo, self.hi + o.hi)

    def __neg__(self):
        return Box(-self.hi, -self.lo)

    def __sub__(self, o):
        return self + -o

    def __mul__(self, o):
        p = (self.lo * o.lo, self.lo * o.hi, self.hi * o.lo, self.hi * o.hi)
        return Box(min(p) >> self.P, -(-max(p) >> self.P))  # floor and ceiling of the products' extremes

    def half(self, k=1):
        """self / 2^k, k >= 0."""
        return Box(self.lo >> k, -(-self.hi >> k))

    def sqrt(self):
        """The square root of the interval clamped to [0, inf): [floor sqrt(lo), ceil sqrt(hi)] (math.isqrt)."""
        lo, hi = max(self.lo, 0), max(self.hi, 0)
        r = math.isqrt(hi << self.P)
        return Box(math.isqrt(lo << self.P), r if r * r == hi << self.P else r + 1)

    def upper(self):
        """A double at least hi 2^-P: the nearest double, raised one ulp (float of an int ratio rounds correctly)."""
        return math.nextafter(self.hi / (1 << self.P), math.inf)


SQRT_HALF = Box.exact(1).half().sqrt()  # encloses 1 / sqrt(2)


def _times_omega(x, k):
    """x omega^k for x = (a, b, c, d), meaning a + b omega + c omega^2 + d omega^3, exactly (omega^4 = -1)."""
    for _ in range(k % 8):
        x = (-x[3], x[0], x[1], x[2])
    return x


class ExactWord:
    """The exact 2x2 matrix of a product of one-qubit Clifford+T gates, applied from the left as `MAT` is:
    entries e / sqrt(2)^k with e in Z[omega], stored as 4 integers each, k shared and kept minimal."""
    DIAG = {"Z": 4, "S": 2, "Sdg": 6, "T": 1, "Tdg": 7}  # diag(1, omega^k)

    def __init__(self):
        one, zero = (1, 0, 0, 0), (0, 0, 0, 0)
        self.cols, self.k = [[one, zero], [zero, one]], 0

    def apply(self, name):
        """M <- G M for the gate G = MAT[name]: G acts on each column (x, y)."""
        for col in self.cols:
            x, y = col
            if name == "H":  # (x + y, x - y) / sqrt 2
                col[:] = [tuple(p + q for p, q in zip(x, y)), tuple(p - q for p, q in zip(x, y))]
            elif name == "X":
                col[:] = [y, x]
            elif name == "Y":  # (-i y, i x), i = omega^2
                col[:] = [_times_omega(y, 6), _times_omega(x, 2)]
            else:
                col[:] = [x, _times_omega(y, self.DIAG[name])]
        if name == "H":
            self.k += 1
            self._reduce()

    def _reduce(self):
        # e / sqrt(2) = e (omega - omega^3) / 2, since sqrt(2) = omega - omega^3; divide while every entry allows it.
        while self.k > 0:
            halves = []
            for col in self.cols:
                for e in col:
                    a, b = _times_omega(e, 1), _times_omega(e, 3)
                    t = tuple(p - q for p, q in zip(a, b))
                    if any(v % 2 for v in t):
                        return
                    halves.append(tuple(v // 2 for v in t))
            self.cols = [halves[:2], halves[2:]]
            self.k -= 1

    def identity(self):
        """Whether the matrix is exactly the identity (the representation is unique once k is minimal)."""
        one, zero = (1, 0, 0, 0), (0, 0, 0, 0)
        return self.k == 0 and self.cols == [[one, zero], [zero, one]]

    def entry(self, row, col):
        """(re, im) of the entry, enclosed: a + b omega + c omega^2 + d omega^3 = a + (b - d) / sqrt 2 + i (c + (b + d) / sqrt 2)."""
        a, b, c, d = self.cols[col][row]
        scale = (lambda z: z.half(self.k // 2) * SQRT_HALF) if self.k % 2 else (lambda z: z.half(self.k // 2))
        return (scale(Box.exact(a) + Box.exact(b - d) * SQRT_HALF), scale(Box.exact(c) + Box.exact(b + d) * SQRT_HALF))


def _cmul(x, y):
    return (x[0] * y[0] - x[1] * y[1], x[0] * y[1] + x[1] * y[0])


def gradient_phases(b):
    """(cos, sin) of pi / 2^i for i < b, enclosed: exact for i <= 1, then 1 / sqrt 2 and the half-angle formulas
    cos(t / 2) = sqrt((1 + cos t) / 2), sin(t / 2) = sqrt((1 - cos t) / 2), both nonnegative for 0 < t <= pi / 2."""
    out, zero, one = [], Box.exact(0), Box.exact(1)
    for i in range(b):
        if i == 0:
            c = (-one, zero)
        elif i == 1:
            c = (zero, one)
        elif i == 2:
            c = (SQRT_HALF, SQRT_HALF)
        else:
            prev = out[-1][0]
            c = ((one + prev).half().sqrt(), (one - prev).half().sqrt())
        out.append(c)
    return out


def gradient_words(ops, pg, n_place):
    """Split off the one-qubit gates on pg before and after its blocks. Returns (s_in, s_out, d_overlap, rest).

    The ideal state is the product over pg[i], whose place value is 2^(b-1-i), of (|0> + e^(-i pi / 2^i) |1>) / sqrt 2.
    The words before and after are W_q and A_q, exactly (`ExactWord`). With into = prod_q <ideal_q| W_q |0> and out =
    prod_q <0| A_q |ideal_q>, s_in = sqrt(1 - |into|^2) and s_out = sqrt(1 - |out|^2) are the sines between the ideal
    state and what the words prepare and unprepare, and d_overlap bounds |1 - into out|. Each is the upper end of an
    interval that encloses the exact value (`Box`), raised to the next double, so each is a proven upper bound;
    step 7 of the module docstring turns them into the block's error and the leakage.
    """
    pgs, rest = set(pg), []
    before, after = {q: ExactWord() for q in pg}, {q: ExactWord() for q in pg}
    in_block, seen = False, set()
    for i, op in enumerate(ops):
        in_block = op[0] == "BEGIN" or (in_block and op[0] != "END")
        hit = pgs & set(qubits_of(op))
        if in_block or not hit:
            seen |= hit
            need(all(after[q].identity() for q in hit), f"op {i}: the pg register is used after it is unprepared")
            rest.append((i, op))
            continue
        need(len(op) == 2 and op[0] in MAT, f"op {i}: the pg register is used outside an adder block")
        # A qubit's words split at the first block of the whole register.
        (after if seen else before)[op[1]].apply(op[0])
    b = len(pg)
    if not b:
        return 0.0, 0.0, 0.0, rest
    one, zero = Box.exact(1), Box.exact(0)
    into, out = (one, zero), (one, zero)
    for (cos, sin), q in zip(gradient_phases(b), pg):
        # <ideal|W|0> = (W00 + e^(i t) W10) / sqrt 2 and <0|A|ideal> = (A00 + A01 e^(-i t)) / sqrt 2
        w0, w1 = before[q].entry(0, 0), before[q].entry(1, 0)
        a0, a1 = after[q].entry(0, 0), after[q].entry(0, 1)
        f_in = _cmul((cos, sin), w1)
        f_out = _cmul((cos, -sin), a1)
        into = _cmul(into, ((w0[0] + f_in[0]) * SQRT_HALF, (w0[1] + f_in[1]) * SQRT_HALF))
        out = _cmul(out, ((a0[0] + f_out[0]) * SQRT_HALF, (a0[1] + f_out[1]) * SQRT_HALF))
    s_in, s_out = ((one - (c[0] * c[0] + c[1] * c[1])).sqrt().upper() for c in (into, out))
    ov = _cmul(into, out)
    d = one - ov[0]
    d_overlap = (d * d + ov[1] * ov[1]).sqrt().upper()
    return s_in, s_out, d_overlap, rest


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


def written(op):
    """The qubits whose value a classical gate changes."""
    name = op[0]
    if name == "X":
        return {op[1]}
    if name == "CNOT":
        return {op[2]}
    if name in ("AND", "AND_UNC"):
        return {op[3]}
    return set()


class Walk:
    """The explicit path: label bits, comparisons, scopes and the reflection, in circuit order.

    Label bits are numbered: the block qubits that are not coins, in block order, then one
    bit per flag. Coins are never enumerated.
    """

    def __init__(self, circuit, ops, adders, proofs):
        self.c, self.ops = circuit, ops
        self.block, self.system, self.pg = list(circuit["block"]), set(circuit["system"]), set(circuit["pg"])
        self.adders, self.proofs = adders, proofs
        compares = [op for _, op in ops if op[0] == "COMPARE"]
        self.coins = {q for op in compares for q in op[1]}
        need(self.coins <= set(self.block), "a COMPARE coin is not a block qubit")
        enum = [q for q in self.block if q not in self.coins]
        self.var = {q: i for i, q in enumerate(enum)}
        self.K = len(enum)
        self.R = (len(compares) + 1) // 2
        self.V = self.K + self.R
        need(self.V <= MAX_LABELS, f"{self.V} enumerated label bits, more than {MAX_LABELS}")
        self.state = {q: "closed" for q in self.block}
        self.bits = Bits({})
        self.locked = {}   # qubit: "read" (may be read, not written) or "hidden"
        self.open = {}     # coin tuple: its COMPARE, until the inverse
        self.atoms = []    # one per flag
        self.epoch = 0     # 1 after the reflection
        self.used = {}     # coin qubit: epoch of its comparison, until a reflection draws it again
        self.halves = []   # [scope, sel, phases, sign] per half
        self.scope = None
        self.reflect = None
        self.region = None

    def run(self):
        for i, op in self.ops:
            where, name = f"op {i}", op[0]
            if self.region is not None:
                kind, args, body, at = self.region
                if name == "END" + kind:
                    self.region = None
                    (self.comparison if kind == "COMPARE" else self.reflection)(args, body, at)
                else:
                    need(name not in MARKS, f"{where}: {name} inside a {kind} block")
                    body.append(op)
                continue
            if name in ("COMPARE", "REFLECT"):
                need(self.scope is None, f"{where}: a {name} block inside the scope")
                self.region = (name, op[1:], [], where)
            elif name in ("ENDCOMPARE", "ENDREFLECT"):
                raise Refused(f"{where}: {name} without its block")
            elif name == "SCOPE":
                self.open_scope(op[1], where)
            elif name == "ENDSCOPE":
                self.close_scope(where)
            elif self.scope is not None:
                self.scope.step(op, where)
            elif name == "H" and op[1] in self.state:
                self.hadamard(op[1], where)
            else:
                self.classical(op, where)
        need(self.region is None, "a COMPARE or REFLECT block is not closed")
        need(self.scope is None and len(self.halves) == self.epoch + 1, "the scope is not closed, or a half has none")
        need(not self.open, "a comparison is not undone")
        need(all(v == "done" for v in self.state.values()), "a block qubit lacks its two Hadamards")
        for q, v in self.bits.v.items():
            need(q in self.var or v[1] == 0, f"end of circuit: work qubit {q} is not 0")
        self.halves[-1][3] = self.bits.sign
        return self

    # --- the parts of the walk ---

    def open_scope(self, qs, where):
        need(self.scope is None and len(self.halves) == self.epoch, f"{where}: more than one scope")
        need(len(set(qs)) == len(qs) and not set(qs) & (self.system | self.pg), f"{where}: bad scope qubits")
        need(all(self.state.get(q) in (None, "open") for q in qs), f"{where}: a scope reads a block qubit in H")
        need(not set(qs) & self.coins and all(self.locked.get(q, "read") == "read" for q in qs),
             f"{where}: a scope reads a coin or a hidden qubit")
        self.scope = Scope(self.c, qs, self.adders, self.proofs)
        self.sel = np.zeros(1 << self.V, dtype=np.int64)
        for b, q in enumerate(qs):
            self.sel |= to_array(self.bits.get(q), self.V).astype(np.int64) << b

    def close_scope(self, where):
        need(self.scope is not None, f"{where}: no scope is open")
        sc = self.scope
        phases = sc.close()
        # A qubit used inside that is not an input was taken to be 0 there.
        for q in sc.touched - self.system - self.pg:
            need(q not in self.coins and (q not in self.locked or q in sc.inputs), f"{where}: the scope uses locked qubit {q}")
            need(q in sc.inputs or self.bits.get(q)[1] == 0, f"{where}: qubit {q} enters the scope dirty")
            need(self.state.get(q) in (None, "open"), f"{where}: the scope uses block qubit {q} in H")
        self.halves.append([sc, self.sel, phases, None])
        self.scope = None

    def hadamard(self, q, where):
        st = self.state[q]
        need(st != "done", f"{where}: a third H on block qubit {q}")
        if st == "closed":
            self.state[q] = "open"
            if q in self.var:
                self.bits.v[q] = variable(self.var[q])
        else:
            need(q not in self.locked, f"{where}: block qubit {q} is closed while its comparison is open")
            self.state[q] = "done"

    def classical(self, op, where):
        qs = qubits_of(op)
        need(not set(qs) & self.system, f"{where}: the system is used outside the scope")
        need(all(self.state.get(q) in (None, "open") for q in qs), f"{where}: a block qubit is used outside its Hs")
        need(not set(qs) & self.coins, f"{where}: a coin is used outside its comparison")
        for q in set(qs) & set(self.locked):
            need(q not in written(op) and self.locked[q] == "read", f"{where}: qubit {q} is locked by an open comparison")
        self.bits.step(op, where)

    def comparison(self, args, body, where):
        need(len(args) == 3, f"{where}: COMPARE takes a coin, a limit and a flag")
        coin, limit, flag = tuple(args[0]), tuple(args[1]), args[2]
        if coin in self.open:
            return self.undo_comparison(coin, limit, flag, body, where)
        mu = len(coin)
        need(mu >= 1 and len(limit) == mu, f"{where}: the coin and the limit need the same width")
        need(all(self.state[q] == "open" and q not in self.used and q not in self.locked for q in coin),
             f"{where}: a coin must be a block qubit between its Hs, compared once (or once again after its reflection)")
        region = {q for op in body for q in qubits_of(op)} | {flag}
        need(not region & (self.system | self.pg) and flag not in self.block and not set(limit) & self.coins,
             f"{where}: a COMPARE block touches the system, the pg register or a block qubit")
        need(not region & set(self.locked), f"{where}: a COMPARE block touches a locked qubit")
        need(all(self.state.get(q) in (None, "open") for q in region), f"{where}: a block qubit in H")
        need(not (region - set(coin)) & self.coins, f"{where}: a COMPARE block touches another coin")
        for q in region - set(coin) - set(limit):
            need(self.bits.get(q)[1] == 0, f"{where}: work qubit {q} of a COMPARE is not clean")
        dd = BDD()
        value = {}
        for i, (c, l) in enumerate(zip(coin[::-1], limit[::-1])):  # lowest bit first, interleaved
            value[c], value[l] = dd.var(2 * i), dd.var(2 * i + 1)
        start = dict(value)
        dd.run(body, value, where, ("X", "CNOT", "AND", "AND_UNC"))
        lt = dd.less([start[c] for c in coin[::-1]], [start[l] for l in limit[::-1]])
        got = value.get(flag, 0)
        need(got in (lt, dd.not_(lt)), f"{where}: the flag is not the comparison of the coin with the limit")
        atom = len(self.atoms)
        need(atom < self.R, f"{where}: more comparisons than inverses")
        self.atoms.append({"coin": coin, "limit": [self.bits.get(l) for l in limit], "mu": mu, "lt": got == lt,
                           "epoch": self.epoch})
        for q in region:  # nothing outside writes them until the inverse; only unchanged ones may be read
            self.locked[q] = "read" if q not in coin and value.get(q, 0) == start.get(q, 0) else "hidden"
        self.locked[flag] = "read"
        self.bits.v[flag] = variable(self.K + atom)
        for q in coin:
            self.used[q] = self.epoch
        self.open[coin] = {"limit": limit, "flag": flag, "ops": list(body), "region": region, "atom": atom}

    def undo_comparison(self, coin, limit, flag, body, where):
        rec = self.open.pop(coin)
        need(limit == rec["limit"] and flag == rec["flag"], f"{where}: the inverse COMPARE names other qubits")
        need(list(body) == inverse_ops(rec["ops"]), f"{where}: the second COMPARE on a coin is not the inverse of the first")
        for q in rec["region"]:
            del self.locked[q]
        self.bits.v.pop(flag, None)  # 0 before the first block, so 0 again

    def reflection(self, args, body, where):
        inner = tuple(args[0])
        m = len(inner)
        need(self.reflect is None and len(self.halves) == 1 and self.scope is None, f"{where}: one REFLECT, after the first scope")
        need(m >= 1 and set(inner) <= set(self.block) and all(self.state[q] == "open" for q in inner),
             f"{where}: a REFLECT block reflects block qubits between their Hs")
        need(sorted(op for op in body[:m]) == sorted(("H", q) for q in inner) and
             sorted(op for op in body[len(body) - m:]) == sorted(("H", q) for q in inner) and len(body) >= 2 * m,
             f"{where}: a REFLECT block starts and ends with H on each of its qubits")
        need(not set(inner) & set(self.locked), f"{where}: a reflected qubit is locked by an open comparison")
        middle = body[m:len(body) - m]
        touched = {q for op in middle for q in qubits_of(op)}
        for q in touched - set(inner):
            need(q not in self.block and q not in self.system | self.pg and q not in self.locked and
                 self.bits.get(q)[1] == 0, f"{where}: qubit {q} in the reflection is not clean work")
        for a in self.atoms:
            need(set(a["coin"]) <= set(inner) or not set(a["coin"]) & set(inner), f"{where}: a coin is half reflected")
        reflected = self.reflected(inner)
        for q in inner:
            need(q not in self.var or same(self.bits.get(q), variable(self.var[q])),
                 f"{where}: reflected qubit {q} does not hold its label")
        for q, v in self.bits.v.items():
            need(q in inner or not any(depends(v, i) for i in reflected), f"{where}: qubit {q} still depends on the reflected labels")
        for rec in self.open.values():
            need(not any(depends(v, i) for v in self.atoms[rec["atom"]]["limit"] for i in reflected),
                 f"{where}: an open comparison depends on the reflected labels")
        dd = BDD()
        value = {q: dd.var(i) for i, q in enumerate(inner)}
        start = dict(value)
        sign = dd.run(middle, value, where)
        for q in touched | set(inner):
            need(value.get(q, 0) == start.get(q, 0), f"{where}: the reflection does not restore qubit {q}")
        zero = 1
        for q in inner:
            zero = dd.and_(zero, dd.not_(start[q]))
        need(sign in (zero, dd.not_(zero)), f"{where}: the reflection is not 1 - 2|0><0| up to a sign")
        self.halves[0][3] = self.bits.sign
        self.bits.sign = ZERO
        self.epoch = 1
        for q in inner:  # a reflected coin is drawn again, so it may be compared once more
            self.used.pop(q, None)
        self.reflect = {"s": 1 if sign == zero else -1, "inner": inner, "m": m}

    def reflected(self, inner):
        """The label bits a reflection on `inner` draws again: its enumerated qubits and the flags of its coins."""
        return [self.var[q] for q in inner if q in self.var] + [
            self.K + i for i, a in enumerate(self.atoms) if set(a["coin"]) <= set(inner)]

    # --- the law of the labels ---

    def counts(self):
        """Per flag: (its bit, the count of coin values that give flag 1) over all labels."""
        L = np.arange(1 << self.V)
        out = []
        for i, a in enumerate(self.atoms):
            l = sum(to_array(v, self.V).astype(np.int64) << (a["mu"] - 1 - j) for j, v in enumerate(a["limit"]))
            out.append(((L >> (self.K + i)) & 1, l))
        return out

    def weights(self):
        """The joint law W of the labels, and for a reflection the law of each half."""
        m = len(self.block)
        counts = self.counts()
        reflected = set(self.reflected(self.reflect["inner"])) if self.reflect else set()
        side = [i for i, a in enumerate(self.atoms) if self.K + i in reflected]  # flags of one half only

        def one(i):
            bit, l = counts[i]
            top = 1 << self.atoms[i]["mu"]
            ones = l if self.atoms[i]["lt"] else top - l
            return np.where(bit == 1, ones, top - ones).astype(float)
        base = np.full(1 << self.V, 2.0 ** -m)
        for i in range(len(self.atoms)):
            if i not in side:
                base = base * one(i)
        if not self.reflect:
            return base, None, None
        W, halves = base.copy(), [base.copy(), base.copy()]
        pairs = {}
        for i in side:
            pairs.setdefault(self.atoms[i]["coin"], []).append(i)
        for coin, ids in pairs.items():
            need(len(ids) <= 2 and len({self.atoms[i]["epoch"] for i in ids}) == len(ids), "a coin is compared twice in a half")
            for i in ids:
                h = self.atoms[i]["epoch"]
                halves[h] = halves[h] * one(i)
                halves[1 - h] = halves[1 - h] * (counts[i][0] == 0)
            if len(ids) == 1:
                W = W * one(ids[0])
                continue
            # The same coin in both halves: count the coin values that give both flags.
            (b1, l1), (b2, l2) = counts[ids[0]], counts[ids[1]]
            top = 1 << self.atoms[ids[0]]["mu"]
            in1 = b1 if self.atoms[ids[0]]["lt"] else 1 - b1  # whether coin < l1
            in2 = b2 if self.atoms[ids[1]]["lt"] else 1 - b2
            joint = np.where(in1 == 1, np.where(in2 == 1, np.minimum(l1, l2), np.maximum(l1 - l2, 0)),
                             np.where(in2 == 1, np.maximum(l2 - l1, 0), top - np.maximum(l1, l2)))
            W = W * joint
        return W, halves[0], halves[1]


def _half_weights(half, W, V):
    scope, sel, phases, sign = half
    s = 1 - 2.0 * to_array(sign, V)
    size = 1 << scope.k
    return np.bincount(sel, W * s, size) * phases, np.bincount(sel, W, size)


def reflected_operator(walk, form):
    """s (E[V2 V1] - 2 E_o[E[V2] E[V1]]) in `form`, from the two halves of the walk."""
    (sc1, sel1, ph1, sg1), (sc2, sel2, ph2, sg2) = walk.halves
    V, s = walk.V, walk.reflect["s"]
    W, W1, W2 = walk.weights()
    s1, s2 = 1 - 2.0 * to_array(sg1, V), 1 - 2.0 * to_array(sg2, V)
    # The labels of both halves are the same bits, so V2 V1 is taken on the same label.
    nz = np.flatnonzero(W)
    k2 = sc2.k
    key = sel1[nz] << k2 | sel2[nz]
    pairs, inv = np.unique(key, return_inverse=True)
    w = np.bincount(inv.ravel(), (W * s1 * s2)[nz]) * ph1[pairs >> k2] * ph2[pairs & ((1 << k2) - 1)]
    row1, keys1, x1, z1, k1 = sc1.describe()
    row2, keys2, x2, z2, k2_ = sc2.describe()
    groups, delta = {}, form.zero()
    for pair, wt in zip(pairs.tolist(), w.tolist()):
        i1, i2 = pair >> k2, pair & ((1 << k2) - 1)
        P1, P2 = (x1[i1], z1[i1], k1[i1]), (x2[i2], z2[i2], k2_[i2])
        r1, r2 = keys1[row1[i1]], keys2[row2[i2]]
        if P2[:2] == (0, 0):
            at, item, wt = r1, P1, wt * 1j ** P2[2]
        elif P1[:2] == (0, 0):
            at, item, wt = r2, P2, wt * 1j ** P1[2]
        elif r1[:2] == r2[:2]:  # the same rotation: F^dag P2 F F^dag P1 F = F^dag P2 P1 F
            at, item = r1, pmul(P2, P1)
        else:
            need(form.majorana, "the two halves rotate one label differently, which needs the Majorana form")
            A = form.rotated({P1: 1.0}, r1[2]() if r1[2] else None)
            B = form.rotated({P2: 1.0}, r2[2]() if r2[2] else None)
            form.add_into(delta, form.product(B, A), wt)
            continue
        g = groups.setdefault(at[:2], [at, {}])[1]
        g[item] = g.get(item, 0) + wt
    for at, items in groups.values():
        form.add_into(delta, form.rotated(items, at[2]() if at[2] else None))
    # The product of the two averages, for each outer label.
    outer, reflected = 0, set(walk.reflected(walk.reflect["inner"]))
    for i in range(V):
        if i not in reflected:
            outer |= 1 << i
    L = np.arange(1 << V)
    cls = L & outer
    prod = form.zero()
    order = np.argsort(cls, kind="stable")
    bounds = np.flatnonzero(np.diff(cls[order])) + 1
    for idx in np.split(order, bounds):
        p1, p2 = W1[idx].sum(), W2[idx].sum()
        if p1 == 0:
            continue
        need(abs(p1 - p2) <= 1e-12 * p1, "the two halves see different laws of the outer label")
        w1 = np.bincount(sel1[idx], (W1 * s1)[idx], 1 << sc1.k) * ph1
        w2 = np.bincount(sel2[idx], (W2 * s2)[idx], 1 << sc2.k) * ph2
        form.add_into(prod, form.product(sc2.operator(w2, form), sc1.operator(w1, form)), 1 / p1)
    total = form.zero()
    form.add_into(total, delta, s)
    form.add_into(total, prod, -2 * s)
    return total


def certify(circuit, terms, alpha, eps=None, dense_up_to=10, *, shift=None, labels="hints",
            adders="auto", form="auto", keep=False):
    """Bounds for the whole file. Raises Refused when the structure cannot be checked.

    terms: Pauli strings [(string, c)], or `Integrals`. shift: {"f": (f0, f1, f2), "electrons": N0,
    "value": f(N0), "o": optional (xi, kappa)}, for an encoding of H + f(N) + O (N - N0), O = sum xi_pq E_pq
    + kappa (see `shift_operator`). AND_UNC is the unitary inverse of AND. labels="enumerate" ignores the COMPARE hints and enumerates every
    label bit. adders: "auto", "table" or "structure". form: "auto" (fermion for integrals), "majorana"
    or "fermion". keep=True adds the derived operator B, in its form, as "derived".
    """
    n, block, system, pg = circuit["n"], list(circuit["block"]), list(circuit["system"]), list(circuit["pg"])
    roles = [*block, *system, *pg]
    need(len(set(roles)) == len(roles) and all(0 <= q < n for q in roles), "a qubit has two roles or is out of range")
    need(alpha > 0, "alpha out of range")
    for i, op in enumerate(circuit["ops"]):
        need(all(0 <= q < n for q in qubits_of(op)), f"op {i}: qubit out of range")
        need(op[0] in GATES or op[0] in MARKS, f"op {i}: {op[0]} is not in the gate set")
    ns = len(system)
    if form == "auto":
        form = "fermion" if isinstance(terms, Integrals) else "majorana"
    F = FermionForm(ns) if form == "fermion" else MajoranaForm(ns)
    need(form == "majorana" or isinstance(terms, Integrals), "the fermion form needs the target as integrals")
    raw = circuit["ops"]
    if labels == "enumerate":
        raw = [op for op in raw if op[0] not in ("COMPARE", "ENDCOMPARE")]
    s_in, s_out, d_overlap, ops = gradient_words(raw, pg, n)
    proofs, reflect = {}, None

    m = len(block)
    explicit = any(op[0] == "SCOPE" for _, op in ops)
    # Without a scope hint, everything between the Hadamards is one scope that reads the labels.
    if not explicit:
        need(not any(op[0] in ("COMPARE", "REFLECT") for _, op in ops), "COMPARE and REFLECT need a SCOPE")
        need(m <= MAX_LABELS, "too many labels")
        state = {q: "closed" for q in block}
        ops = [(i, op) for i, op in ops if not (op[0] == "H" and op[1] in state)]
        hs = [op[1] for op in raw if op[0] == "H" and op[1] in state]
        first = {}
        for i, op in enumerate(raw):
            for q in qubits_of(op):
                if q in state:
                    first.setdefault(q, [op[0]]).append(op[0])
        need(sorted(hs) == sorted(block * 2) and all(v[0] == v[-1] == "H" for v in first.values()),
             "every block qubit needs exactly one H before and one after its other gates")
        scope = Scope(circuit, block, adders, proofs)
        for i, op in ops:
            scope.step(op, f"op {i}")
        weights = scope.close() / (1 << m)
        prob = np.full(1 << m, 1.0 / (1 << m))
        halves, V, R = [(scope, weights, prob)], m, 0
    else:
        walk = Walk(circuit, ops, adders, proofs).run()
        V, R, reflect = walk.V, walk.R, walk.reflect
        if reflect is None:
            W, _, _ = walk.weights()
            halves = [(walk.halves[0][0], *_half_weights(walk.halves[0], W, V))]
        else:
            W, W1, W2 = walk.weights()
            halves = [(walk.halves[h][0], *_half_weights(walk.halves[h], Wh, V)) for h, Wh in ((0, W1), (1, W2))]

    if reflect is None:
        scope, weights, prob = halves[0]
        got = scope.operator(weights, F)
    else:
        got = reflected_operator(walk, F)
    # Word errors: once per half without a reflection; with one, at most three times per half (see 10.).
    dist = sum(float(p @ sc.rot.dist) for sc, _, p in halves) * (3 if reflect else 1)
    worst = max(float(sc.rot.dist[p > 0].max()) for sc, _, p in halves)
    rotations = sum(sc.rot.count for sc, _, _ in halves)

    shift_value = None
    if shift is not None:
        f, N0 = tuple(shift["f"]), shift["electrons"]
        need(len(f) == 3 and all(math.isfinite(x) for x in f), "the shift's f needs three finite coefficients")
        shift_value = f[0] + f[1] * N0 + f[2] * N0 ** 2
        need(abs(shift_value - shift["value"]) <= 1e-9 * (1 + abs(shift_value)), "the declared value is not f(N0)")
    derived = got
    # Every weight is a product of at most `flags` + 2 exact integers and powers of 2, a phase and a sign,
    # summed over at most 2^V labels: a relative error of at most gamma_Kw, with the phases' own error
    # (at most 4 u per block and radian of phase). Each item is an operator of norm 1, so the weights move
    # the block by at most gamma_Kw times its norm, three times over for the products of a reflection.
    phase = max(float(np.abs(sc.rot.phase).max(initial=0.0)) for sc, _, _ in halves)
    blocks = sum(sc.blocks for sc, _, _ in halves)
    Kw = (1 << V) + 4 * R + 64 + int((blocks + 8) * (phase + 4))
    E_w = 3 * gamma(Kw) * derived.nrm
    E_D = derived.err
    dist_ub = up(dist, (1 << V) + 8)
    pg_error = d_overlap + s_in * s_out if pg else 0.0
    ctx = {"alpha": alpha, "eps": eps, "terms": terms, "shift": shift, "ns": ns, "F": F, "got": got,
           "dense_up_to": dense_up_to, "N0": shift["electrons"] if shift is not None else None}
    parts = _final(FloatSums, ctx)
    allowance = alpha * (E_D + E_w)
    bound = up(parts["operator"] + allowance + alpha * (dist_ub + pg_error), 8)
    leak = up(alpha * (s_in + s_out), 4)
    passed = None if eps is None else bound <= eps and leak <= eps
    recheck = None
    if passed:
        # The second safeguard: every reduction of the final comparison again, in mpmath at 128 bits.
        mp = MpSums()
        mparts = _final(mp, ctx)
        a_ = mp.lift(alpha)
        mbound = mparts["operator"] + a_ * (mp.lift(E_D) + mp.lift(E_w)) + a_ * (mp.lift(dist_ub) + mp.lift(pg_error))
        recheck = {"bound": float(mbound), "passed": bool(mbound <= mp.lift(eps))}
        passed = recheck["passed"]
    release_svds()
    return {"bound": bound, "operator_error": parts["operator"], "operator_plain": parts["plain"],
            "word_error": alpha * dist_ub, "word_error_worst_label": alpha * worst,
            "pg_error": alpha * pg_error, "leakage": leak, "rounding": allowance + parts["rounding"],
            "mpmath_recheck": recheck,
            "blocks": blocks, "rotations": rotations,
            "t_count": t_count(circuit["ops"]), "qubits": n, "labels": m,
            "label_bits": V, "flags": R, "form": form, "reflection": None if reflect is None else reflect["s"],
            "shift_value": shift_value, "passed": passed,
            **({"derived": derived} if keep else {})}


def _final(S, ctx):
    """The final comparison ||alpha B - A||, reduced by S (`FloatSums`, or `MpSums` for the recheck).

    Returns the operator bound (the comparison plus the rounding of A and of alpha B as stored), its plain
    part, and that rounding. Rounding of the target: it is built from the task's numbers by sums of at most
    K products of exact factors (powers of 2, 1j^k, signs), so its stored coefficients are within gamma_K of
    its l1 norm: K = 64 N^4 + 64 through the Pauli strings of integrals, n^2 + 16 for the fermion form
    (the trace and the shift), 16 for Pauli strings given as such.
    """
    alpha, terms, shift, ns, F, got = (ctx[k] for k in ("alpha", "terms", "shift", "ns", "F", "got"))
    N0 = ctx["N0"]
    a = S.lift(alpha)
    if F.majorana:
        E_t = S.lift(0)
        if isinstance(terms, Integrals):
            op = terms.fermion()
            want = fermion_to_pauli(op)
            E_t = S.lift(gamma(64 * ns ** 4 + 64)) * l1(op, S)
        else:
            want = string_terms(terms)
        if shift is not None:
            for p, c in number_shift(shift["f"], ns, F).items():
                want[p] = want.get(p, 0) + c
            if shift.get("o") is not None:
                op = shift_operator(shift["o"], ns, N0)
                E_t = E_t + S.lift(gamma(64 * ns ** 4 + 64)) * l1(op, S)
                for p, c in fermion_to_pauli(op).items():
                    want[p] = want.get(p, 0) + c
        g = pauli_terms(got)
        keys = list(g.keys() | want.keys())
        gv = np.array([g.get(k, 0) for k in keys], dtype=complex)
        wv = np.array([want.get(k, 0) for k in keys], dtype=complex)
        diff = alpha * gv - wv
        # alpha g - w rounds twice per coefficient; the Pauli strings of the target are summed once more.
        E_t = E_t + S.lift(gamma(16)) * S.abs_sum(wv)
        E_c = S.lift(gamma(2)) * (a * S.abs_sum(gv) + S.abs_sum(wv))
        plain = S.abs_sum(diff)
        best = plain
        if ns <= ctx["dense_up_to"]:
            # Each string puts one entry in each row, so building the matrix moves its norm by at most gamma_m sum |c|.
            spec = spectral_ub(dense(dict(zip(keys, diff)), ns), S) + S.lift(gamma(len(keys) + 4)) * plain
            best = spec if spec < plain else plain
        rounding = E_t + E_c
        return {"operator": S.raise_(best + rounding, 4), "plain": plain, "rounding": float(rounding)}
    want = terms.fermion()
    if shift is not None:
        F.add_into(want, number_shift(shift["f"], ns, F))
        if shift.get("o") is not None:
            F.add_into(want, shift_operator(shift["o"], ns, N0))
    scaled = F.zero()
    F.add_into(scaled, got, alpha)
    n = ns // 2
    E_t = S.lift(gamma(n * n + 16) * 4) * l1(want, S)
    E_s = S.lift(UNIT) * l1(scaled, S)
    dist, kinds = fermion_distance(scaled, want, S)
    rounding = E_t + E_s
    return {"operator": S.raise_(dist + rounding, 4), "plain": kinds["plain"], "rounding": float(rounding)}


def verdict(circuit, terms, alpha, eps, **kw):
    """'pass', or the reason for the refusal."""
    try:
        r = certify(circuit, terms, alpha, eps, **kw)
    except Refused as e:
        return str(e)
    return "pass" if r["passed"] else f"bound {r['bound']:.2e}, leakage {r['leakage']:.2e}, above {eps:g}"


# --- the entry: its file, its gadgets and its figures ---

MAGIC = "synthesis-block-encoding 1"
KIND = "block-encoding"
ONE_QUBIT = ("H", "S", "Sdg", "X", "Y", "Z", "T", "Tdg")
GATES = {*ONE_QUBIT, "CNOT", "CZ", "AND", "AND_UNC"}
INVERSE = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T"}
# Logical AND of a and b onto a clean target t, with 4 T gates and no measurement (Gidney, arXiv:1709.06648,
# figure 3, written out as in Cirq's `And`). On |a, b, 0> it gives |a, b, a AND b> exactly, with no phase.
AND_GATES = (("H", 2), ("T", 2), ("CNOT", 0, 2), ("CNOT", 1, 2), ("CNOT", 2, 0), ("CNOT", 2, 1),
             ("Tdg", 0), ("Tdg", 1), ("T", 2), ("CNOT", 2, 0), ("CNOT", 2, 1), ("H", 2), ("S", 2))
ANDDG_GATES = tuple((INVERSE.get(g[0], g[0]), *g[1:]) for g in reversed(AND_GATES))
# In the file: ANDDG is the unitary inverse of AND, the check's AND_UNC.
FILE_NAMES = {"ANDDG": "AND_UNC"}
NAME_IN_FILE = {v: k for k, v in FILE_NAMES.items()}
INDEX = r"(?:0|[1-9][0-9]{0,6})"
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_LINES = 1_000_000
MAX_DECLARATION_BYTES = 256 * 1024
MAX_FAMILY = 64  # characters of the family label; the schema gives its pattern


def self_test():
    """Proves AND_GATES and ANDDG_GATES on all four inputs by simulation, to 1e-12. Raises if either is wrong."""
    def run(ops, state):
        s = state.reshape(2, 2, 2)
        for op in ops:
            if op[0] == "CNOT":
                c, t = op[1], op[2]
                s = s.copy()
                at = [slice(None)] * 3
                at[c] = 1
                s[tuple(at)] = np.flip(s[tuple(at)], axis=t if t < c else t - 1)
            else:
                s = np.moveaxis(np.tensordot(MAT[op[0]], s, (1, op[1])), 0, op[1])
        return s.reshape(8)
    for a in (0, 1):
        for b in (0, 1):
            zero, done = np.zeros(8, dtype=complex), np.zeros(8, dtype=complex)
            zero[4 * a + 2 * b], done[4 * a + 2 * b + (a & b)] = 1, 1
            if not (np.allclose(run(AND_GATES, zero), done, atol=1e-12, rtol=0)
                    and np.allclose(run(ANDDG_GATES, done), zero, atol=1e-12, rtol=0)):
                raise AssertionError(f"the AND expansion is wrong on a = {a}, b = {b}")


def expand(ops):
    """The Clifford+T gate list the file stands for, as (name, qubits): marks dropped, gadgets expanded.

    A generator, so a large file is never held twice.
    """
    for op in ops:
        name = op[0]
        if name in MARKS:
            continue
        if name in ("AND", "AND_UNC"):
            qs = op[1:]
            for g in (AND_GATES if name == "AND" else ANDDG_GATES):
                yield g[0], tuple(qs[i] for i in g[1:])
        else:
            yield name, tuple(op[1:])


def _strict_json(text, what):
    def pairs(items):
        out = {}
        for k, v in items:
            need(k not in out, f"{what}: duplicate key {k!r}")
            out[k] = v
        return out

    def constant(name):
        raise Refused(f"{what}: {name} is not a number")
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, RecursionError) as e:
        if isinstance(e, Refused):
            raise
        raise Refused(f"{what}: not valid JSON ({e})") from None


def check_declaration(dec):
    """Refuses a declaration that the schema (schemas/block_encoding_declaration.schema.json) or its rules refuse."""
    import envelope_schema
    problems = envelope_schema.errors(dec, envelope_schema.load("block_encoding_declaration.schema.json"))
    need(not problems, "declaration: " + "; ".join(problems))
    need(math.isfinite(dec["alpha"]) and dec["alpha"] > 0, "declaration: alpha must be a positive number")
    need(len(dec["family"]) <= MAX_FAMILY, f"declaration: a family label has at most {MAX_FAMILY} characters")
    shift = dec.get("shift")
    if shift is not None:
        need(len(shift["f"]) == 3, "declaration: shift.f holds three coefficients, f0, f1 and f2")
        values = [*shift["f"], shift["f_at_electrons"]]
        o = shift.get("o")
        if o is not None:
            xi = o["one_body"]
            need(all(len(row) == len(xi) for row in xi), "declaration: shift.o.one_body must be square")
            values += [o["constant"], *(x for row in xi for x in row)]
        need(all(math.isfinite(x) for x in values), "declaration: the shift's numbers must be finite")
    return dec


def _qubits(fields, what):
    need(all(re.fullmatch(INDEX, f) for f in fields), f"{what}: a qubit is not a plain index")
    return tuple(int(f) for f in fields)


def parse(text):
    """{"task", "n", "declaration", "block", "system", "pg", "ops"} from the text of a circuit.txt. Raises Refused.

    The grammar, one item per line, fields separated by one space, ASCII and LF only:

        synthesis-block-encoding 1
        task <task id>
        qubits <n>
        declare <the declaration, as JSON on one line>
        block <q> ...        the qubits whose |0> defines the block
        system <q> ...       system qubit i of the target is the i-th listed
        pg <q> ...           the phase gradient register, top bit first (may be empty)
        then one operation per line:
        H|S|Sdg|X|Y|Z|T|Tdg <q>      CNOT|CZ <a> <b>      AND|ANDDG <a> <b> <target>
        BEGIN | END | SCOPE <q> ... | ENDSCOPE | REFLECT <q> ... | ENDREFLECT | ENDCOMPARE
        COMPARE <coin> ... / <limit> ... / <flag>
    """
    need(isinstance(text, str), "the file must be text")
    need(len(text.encode()) <= MAX_FILE_BYTES, f"the file is over {MAX_FILE_BYTES} bytes")
    need(text.isascii() and "\r" not in text and text.endswith("\n"), "the file must be ASCII with LF line endings")
    lines = text[:-1].split("\n")
    need(len(lines) <= MAX_LINES + 7, f"more than {MAX_LINES} operations")
    head = ("synthesis-block-encoding", "task", "qubits", "declare", "block", "system", "pg")
    need(len(lines) >= len(head), "the header is incomplete")
    need(lines[0] == MAGIC, f"the first line must be {MAGIC!r}")
    fields = [line.split(" ") for line in lines[1:7]]
    for f, key in zip(fields, head[1:]):
        need(f[0] == key, f"line {head.index(key) + 1} must start with {key!r}")
    need(len(fields[0]) == 2 and re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,127}", fields[0][1]), "line 2: a task id")
    need(len(fields[1]) == 2 and re.fullmatch(INDEX, fields[1][1]) and int(fields[1][1]) > 0, "line 3: a qubit count")
    raw = lines[3][len("declare "):]
    need(len(raw) <= MAX_DECLARATION_BYTES, "line 4: the declaration is too long")
    dec = check_declaration(_strict_json(raw, "line 4"))
    n = int(fields[1][1])
    block, system, pg = (_qubits(f[1:], f"line {i + 5}") for i, f in enumerate(fields[3:6]))
    ops = []
    for i, line in enumerate(lines[7:], start=8):
        f = line.split(" ")
        name = FILE_NAMES.get(f[0], f[0])
        need(f[0] not in ("AND_UNC",), f"line {i}: the inverse of AND is written ANDDG")
        if name in ONE_QUBIT:
            need(len(f) == 2, f"line {i}: {f[0]} takes one qubit")
            op = (name, *_qubits(f[1:], f"line {i}"))
        elif name in ("CNOT", "CZ"):
            need(len(f) == 3, f"line {i}: {f[0]} takes two qubits")
            op = (name, *_qubits(f[1:], f"line {i}"))
        elif name in ("AND", "AND_UNC"):
            need(len(f) == 4, f"line {i}: {f[0]} takes two controls and a target")
            op = (name, *_qubits(f[1:], f"line {i}"))
        elif name in ("BEGIN", "END", "ENDSCOPE", "ENDCOMPARE", "ENDREFLECT"):
            need(len(f) == 1, f"line {i}: {name} takes nothing")
            op = (name,)
        elif name in ("SCOPE", "REFLECT"):
            need(len(f) >= 2, f"line {i}: {name} names its qubits")
            op = (name, _qubits(f[1:], f"line {i}"))
        elif name == "COMPARE":
            parts = " ".join(f[1:]).split(" / ")
            need(len(parts) == 3, f"line {i}: COMPARE <coin> ... / <limit> ... / <flag>")
            coin, limit, flag = (_qubits(p.split(" "), f"line {i}") for p in parts)
            need(len(flag) == 1, f"line {i}: COMPARE has one flag")
            op = (name, coin, limit, flag[0])
        else:
            raise Refused(f"line {i}: {f[0]!r} is not an operation of this grammar")
        named = [q for a in op[1:] for q in (a if isinstance(a, tuple) else (a,))]
        need(all(q < n for q in named), f"line {i}: qubit out of range")
        need(len(set(qubits_of(op))) == len(qubits_of(op)) or name in MARKS, f"line {i}: repeated qubit")
        ops.append(op)
    return {"task": fields[0][1], "n": n, "declaration": dec, "block": block, "system": system, "pg": pg,
            "ops": ops}


def op_line(op):
    """The line of one operation in the grammar of `parse`."""
    name = NAME_IN_FILE.get(op[0], op[0])
    if op[0] == "COMPARE":
        return f"COMPARE {' '.join(map(str, op[1]))} / {' '.join(map(str, op[2]))} / {op[3]}"
    if op[0] in ("SCOPE", "REFLECT"):
        return " ".join([name, *map(str, op[1])])
    return " ".join([name, *map(str, op[1:])])


def lines(task_id, circuit, declaration):
    """The lines of the canonical text, one at a time."""
    yield MAGIC
    yield f"task {task_id}"
    yield f"qubits {circuit['n']}"
    yield "declare " + json.dumps(declaration, sort_keys=True, separators=(",", ":"), allow_nan=False)
    for key in ("block", "system", "pg"):
        yield " ".join([key, *map(str, circuit[key])])
    for op in circuit["ops"]:
        yield op_line(op)


def dumps(task_id, circuit, declaration):
    """The canonical text of a circuit (a dict of n, block, system, pg and ops) with its declaration."""
    return "\n".join(lines(task_id, circuit, declaration)) + "\n"


def built_sha256(task_id, circuit, declaration):
    """The SHA-256 of the canonical gate-list text of a circuit, without holding the text."""
    import hashlib
    h = hashlib.sha256()
    for line in lines(task_id, circuit, declaration):
        h.update(line.encode() + b"\n")
    return h.hexdigest()


class Figures:
    """The figures of one use of U, counted one operation at a time on the expanded Clifford+T circuit.

    The phase gradient state is prepared once and serves every use, so its words (the one-qubit gates
    on pg outside adder blocks, which `gradient_words` separates) are counted apart and left out of
    T per use and of T-depth. T-depth is the pinned rule of verify.count_resources: a T gate adds a layer
    on its qubit, a two-qubit gate aligns its two qubits.
    """

    def __init__(self, pg):
        self.pg, self.depth, self.in_block = set(pg), {}, False
        self.t_use = self.t_grad = self.gates = self.ands = self.and_uncs = self.ops = 0

    def add(self, op):
        self.ops += 1
        self.in_block = op[0] == "BEGIN" or (self.in_block and op[0] != "END")
        if op[0] in MARKS:
            return
        word = op[0] in ONE_QUBIT and op[1] in self.pg and not self.in_block
        self.ands += op[0] in ("AND", "AND_UNC")
        self.and_uncs += op[0] == "AND_UNC"
        depth = self.depth
        for name, qs in expand([op]):
            self.gates += 1
            is_t = name in ("T", "Tdg")
            if word:
                self.t_grad += is_t
            elif len(qs) == 1:
                self.t_use += is_t
                if is_t:
                    depth[qs[0]] = depth.get(qs[0], 0) + 1
            else:
                d = max(depth.get(qs[0], 0), depth.get(qs[1], 0))
                depth[qs[0]] = depth[qs[1]] = d

    def result(self, n):
        return {"t_per_use": self.t_use, "t_depth": max(self.depth.values(), default=0), "logical_qubits": n,
                "gradient_t_count": self.t_grad, "t_count": self.t_use + self.t_grad, "and_gadgets": self.ands,
                "and_unc_gadgets": self.and_uncs, "expanded_gates": self.gates, "operations": self.ops}


def resources(circuit):
    """`Figures` of a whole circuit."""
    f = Figures(circuit["pg"])
    for op in circuit["ops"]:
        f.add(op)
    return f.result(circuit["n"])


def task_shift(dec, task):
    """The declared shift as `certify` takes it, refused where the task does not allow its kind of term."""
    s = dec.get("shift")
    if s is None:
        return None
    allow = task.get("shift", {"polynomial": True, "one_body": True})
    need(allow is not False and "electrons" in task,
         "the task does not allow electron-number shifts")
    need(allow.get("polynomial", True) or not any(s["f"][1:]), "the task allows no f1 N + f2 N^2 shift")
    o = s.get("o")
    need(o is None or allow.get("one_body", True), "the task allows no O (N - N0) shift")
    if o is not None:
        need(len(o["one_body"]) == task["system_qubits"] // 2, "shift.o.one_body must have one row per orbital")
    return {"f": tuple(s["f"]), "electrons": task["electrons"], "value": s["f_at_electrons"],
            "o": None if o is None else (o["one_body"], o["constant"])}


def qpe_uses(alpha, task):
    """About pi alpha / (2 eps_QPE) uses of U for phase estimation to the task's target accuracy (Babbush et
    al., arXiv:1805.03662): shown next to alpha x T, never ranked. None if the task states no accuracy."""
    eps = (task.get("qpe") or {}).get("target_accuracy")
    return None if not eps else math.ceil(math.pi * alpha / (2 * eps))


def check_entry(text, task, target, *, staged=True, log=None, **kw):
    """The verdict on one entry's circuit.txt for a block-encoding task, as a dict. Never raises Refused.

    The file is a gate list (`parse`) or a recipe (`be_recipe`). A recipe is built and checked by the staged
    check (`verify/be_staged.py`), or with staged=False built into a gate list and checked by `certify` as one.
    A gate list is checked in the Majorana form where its tensors fit and in the fermion form where the target
    is integrals and its rotations allow it; both bounds are proven, and the smaller is the verdict's.
    task: {"id", "system_qubits", "max_qubits", "electrons", "delta"}, and optionally "max_operations",
    "max_label_bits", "shift" and "qpe"; target: the task's Hamiltonian as `Integrals` or Pauli strings.
    Every ranked figure comes from the circuit, never from the envelope.
    """
    import be_recipe
    forms = kw.pop("forms", ("majorana", "fermion"))

    def _certify_best_form(c, alpha):
        res = None
        last = None
        for form in forms:
            if form == "fermion" and not isinstance(target, Integrals):
                continue
            try:
                r = certify(c, target, alpha, task["delta"], shift=shift, form=form, **kw)
            except Refused as e:
                if res is None and form == "fermion":
                    raise
                last = e
                continue
            if res is None or (r["passed"], -r["bound"]) > (res["passed"], -res["bound"]):
                res = r
        if res is None:
            raise last
        return res

    try:
        if isinstance(text, str) and text.startswith(be_recipe.MAGIC + "\n"):
            kind = "recipe"
            recipe = be_recipe.parse(text)
            tid, dec = recipe["task"], recipe["declaration"]
            need(tid == task["id"], f"the file is for {tid}, not {task['id']}")
            layout, data = be_recipe.read_data(recipe, task["system_qubits"])
            shift = task_shift(dec, task)
            if staged and isinstance(target, Integrals) and layout["builder"] == be_recipe.BUILDER:  # Pauli strings and other builders take the walk
                import be_staged
                res, fig, sha, roles = be_staged.certify_recipe(
                    layout, data, target, dec["alpha"], task["delta"], task_id=tid, declaration=dec, shift=shift,
                    log=log, max_operations=task.get("max_operations"), max_label_bits=task.get("max_label_bits"))
                n = roles["n"]
            else:
                max_ops = task.get("max_operations")
                ops = []

                def _append(op):
                    if max_ops is not None and len(ops) >= max_ops:
                        raise Refused("more operations than the task's cap")
                    ops.append(op)

                roles = be_recipe.build(layout, data, _append)
                c = {**roles, "ops": ops}
                res = _certify_best_form(c, dec["alpha"])
                fig, sha, n = resources(c), built_sha256(tid, c, dec), c["n"]
        else:
            kind = "gates"
            c = parse(text)
            tid, dec = c["task"], c["declaration"]
            need(tid == task["id"], f"the file is for {tid}, not {task['id']}")
            need(len(c["system"]) == task["system_qubits"], f"{len(c['system'])} system qubits, not {task['system_qubits']}")
            need(len(c["ops"]) <= task.get("max_operations", len(c["ops"])), "more operations than the task's cap")
            shift = task_shift(dec, task)
            res = _certify_best_form(c, dec["alpha"])
            fig, sha, n = resources(c), built_sha256(tid, c, dec), c["n"]
        need(n <= task["max_qubits"], f"{n} qubits, more than the task's {task['max_qubits']}")
        need(res["label_bits"] <= task.get("max_label_bits", MAX_LABELS), "more label bits than the task's cap")
    except Refused as e:
        return {"passed": False, "reason": str(e)}
    alpha = dec["alpha"]
    passed = bool(res["passed"])
    recheck = res["mpmath_recheck"]
    reason = None
    if not passed:
        reason = (f"bound {res['bound']:.6e} or leakage {res['leakage']:.6e} is above delta {task['delta']:.6e}"
                  if recheck is None else f"the mpmath recheck gives a bound of {recheck['bound']:.6e}, above delta")
    return {
        "passed": passed,
        "reason": reason,
        "entry_form": kind,
        "check": res.get("check", "walk"),
        "built_sha256": sha,
        "error": {"delta_target": task["delta"], "bound": res["bound"], "leakage": res["leakage"],
                  "operator_error": res["operator_error"], "word_error": res["word_error"],
                  "pg_error": res["pg_error"], "rounding": res["rounding"], "form": res["form"],
                  "mpmath_recheck": recheck, "certified": True},
        "declared": {"alpha": alpha, "family": dec["family"], "shift_at_electrons": res["shift_value"]},
        "resources": {**fig, "alpha": alpha, "alpha_x_t": alpha * fig["t_per_use"], "qpe_uses": qpe_uses(alpha, task)},
        "structure": {k: res[k] for k in ("blocks", "rotations", "labels", "label_bits", "flags", "reflection")},
    }
