"""Certified entries: a product formula and one Clifford+T word per rotation, checked by a provable bound.

A task whose "check" is "bound" is too large for its unitary to be built, so an
entry is not judged by simulation. It declares one step of a product formula,

    S = e^{-i B_K} ... e^{-i B_1},   B_k = sum_j c_j P_j   (commuting Pauli strings),

the number of steps r, and for every term a word over H S s X Y Z T t that
stands for the rotation e^{-i c_j Z}. The circuit meant is r copies of the
step, each term compiled as its word between the Clifford that maps Z on one
qubit to P_j. Nothing else is trusted, and three things are computed:

1. The terms of a factor commute, so the factor is the product of its rotations.
2. The formula's error. With F(s) defined by S'(s) = -i F(s) S(s) for the
   factors scaled by s, |S - e^{-iH t/r}| <= integral over [0, 1] of |F(s) - H t/r|.
   F is expanded to the declared order P in nested commutators, and the rest is
   bounded by commutators too (Childs et al., arXiv:1912.08854). A norm is the
   sum of the absolute Pauli coefficients, which bounds the spectral norm and
   needs no matrix. On a task with "patch_windows" (the 100-qubit chains and
   the ring), the norm of each row of the expansion is instead the patch norm:
   the row's strings are shared out over windows of a few consecutive qubits,
   and the spectral norms of the window operators, each proven from a dense
   eigendecomposition, are summed (see patch_norm). The remainder pieces keep
   the Pauli norm. A term missing from the formula stays in F(0) - H t/r, so a
   wrong formula simply gets a large bound.
3. The error of each word, as the distance of its 2x2 matrix from the rotation
   up to a phase.

The entry passes when r (formula bound + sum of word errors) <= epsilon. That
bounds the phase-invariant spectral distance of the whole circuit from
e^{-iHt}. It is a bound, not the error: a circuit can be far better than its
certificate says.

On a task with "mixtures": true, a term may hold a mixture of words in place of
its word (verify/mixtures.py), one of them drawn afresh on every use of the
term. Its error is then the mixture's delta + slack against e^{-i c Z}, which
bounds half the diamond distance of its averaged channel to the rotation. The
Clifford that maps Z to P_j around it changes no distance. Half the diamond
distance is subadditive under composition, every channel has diamond norm 1,
and for two unitaries it is at most their phase-invariant spectral distance, so
the same sum r (formula bound + sum of term errors) bounds half the diamond
distance of the averaged channel of the whole formula from e^{-iHt}, given
independent draws on every use. A word's error is a term error too, so words
and mixtures can sit side by side. A mixture's T-count is its largest element's,
and the layout below takes that for its layer, so T-count and T-depth are the
most any draw can have.

T-count is r times the T gates of all words. T-depth follows a fixed layout:
within a factor, in file order, a term goes one layer after the last term that
shares a qubit with it, a layer costs the most T gates of any of its words, and
factors and steps follow one another.

Operators are sums of Pauli strings. A string is a pair of bit masks (x, z) for
i^|x&z| X^x Z^z. Only strings that share a qubit can fail to commute, so the
work grows with the number of qubits, not with 2^n. It is counted and capped
by the task, since the order and the number of factors are the entrant's. One
unit is one string read, copied, summed or multiplied, so the count also
bounds the memory.

Arithmetic is in doubles with nothing dropped, and rounding is bounded, not
estimated (IEEE round to nearest; Higham, Accuracy and Stability of Numerical
Algorithms, 2nd ed., section 2.2). A rounded sum or product v differs from the
exact result of its rounded operands by at most U |v|, plus TINY for a product
that underflows. Every operator carries a bound on the summed error of its
coefficients: a commutator with a factor B multiplies the error it is given by
at most 2 w k, where k is the most qubits of a string it acts on and w the most
that B's absolute coefficients (which are exact) on one qubit add up to, and
adds U times the magnitudes of what it computes. So the allowance grows with the
magnitudes summed, not with the bound: coefficients that cancel get a large
allowance even when the bound they leave is small. Each row of the bound is
inflated by twice its operator's error bound, the factor 2 covering the
rounding of the allowance's own arithmetic, and the few roundings that follow
(the norms, the divisions and the final sums, each relative and at most U) are
covered by ROUNDING. A word's 2x2 product has its own bound, word_slack.

Local blocks ("synthesis-formula 2", issue 340). A factor may also hold
placements of blocks. A block has n system qubits and m local ancillas, at
most MAX_BLOCK_QUBITS in all, a declared Hamiltonian H_b (Pauli strings on its
n system qubits with real coefficients, which need not commute) and a list of
Clifford+T gates on its n + m qubits. A placement maps its system qubits to
distinct qubits of the task and its ancillas to distinct qubits from the task's
width up to its ancilla cap; the placed H_b joins B_k. The proof above never
uses that the strings of B_k commute, only that the factor is exactly
e^{-i B_k}. Within a factor, two strings of different terms or placements that
share a qubit must commute, so e^{-i B_k} is the product of the terms'
rotations and the placements' e^{-i H_b}, in any order. A block's error is
the phase-invariant spectral distance of its clean-ancilla isometry U_b P_b
from e^{-i H_b} tensor |0^m> (verify/local_blocks.py, a dense computation with
a proven rounding allowance). Write P for the projector of every ancilla onto
|0> and V_j for each ideal factor piece; every V_j keeps P's range, so the
telescoping sum U_N ... U_1 P - V_N ... V_1 P = sum_j U_N ... U_{j+1} (U_j - V_j)
P V_{j-1} ... V_1 P bounds the whole circuit's error by the sum of its pieces'
errors: r (formula bound + word errors + block errors) bounds the distance of
the circuit, ancillas starting and ending in |0>, from e^{-iHt}, the metric of
every task with ancillas. Ancillas start in |0> once; a block may assume them
clean and must leave them so, to within its error, which measures the leak. Two
placements may share an ancilla; they then run one after the other. A block's
T-count and T-depth (the per-qubit rule of verify.count_resources) stand in the
layout for a term's word, and a placement shares its ancillas' qubits too.

Segments ("synthesis-formula 3", issue 651). An entry may split t into M >= 2
segments, applied in file order, the first one first. Segment j has a share s_j
of t, an exact fraction, its own steps r_j, order and factors (with placements
of the blocks, which are declared once for all segments), and stands for
U_j = S_j^{r_j}, S_j its step with its target step e^{-i H t s_j / r_j}. The
shares must add up to exactly 1 in rational arithmetic, so the targets multiply
to e^{-i H t s_1} ... e^{-i H t s_M} = e^{-iHt}: the factors of one H commute.
Each segment is bounded as a formula of its own, by the machinery above with
H t s_j / r_j in place of H t / r, and the entry passes when the sum over j of
r_j (formula bound_j + term errors_j + block errors_j) <= epsilon.

Proof, for a unitary task. Write V_j = e^{-i H t s_j} and d for the
phase-invariant spectral distance. With phases a_j, telescoping gives
U_M ... U_1 - e^{i(a_1 + ... + a_M)} V_M ... V_1 =
sum_j U_M ... U_{j+1} (U_j - e^{i a_j} V_j) e^{i(a_1 + ... + a_{j-1})} V_{j-1} ... V_1,
and every factor outside the brackets is unitary, so
d(U_M ... U_1, e^{-iHt}) <= sum_j d(U_j, V_j), and each term is at most segment
j's figure, by the argument for one formula. With blocks, the telescoping sum
above over the pieces of every step of every segment, P V_{j-1} ... V_1 P on
the right, is the same proof with more pieces: every placement leaves its
ancillas clean to within its error, in whichever segment it sits, so the one
range of ancillas serves all segments.

Proof, for a -mixed task. Let D(A, B) be half the diamond norm of A - B, the
distance of verify/mixtures.py. For channels A_j, B_j,
A_2 A_1 - B_2 B_1 = A_2 (A_1 - B_1) + (A_2 - B_2) B_1, the diamond norm is
submultiplicative and a channel has diamond norm 1, so
D(A_2 A_1, B_2 B_1) <= D(A_1, B_1) + D(A_2, B_2), and by induction
D(A_M ... A_1, B_M ... B_1) <= sum_j D(A_j, B_j). With every mixture drawn
afresh and independently on every use, the averaged channel of the circuit is
the composition of the averaged channels A_j of its segments, and B_j, the
channel of V_j, composes to that of e^{-iHt}. Segment j's figure bounds
D(A_j, B_j) by the argument for one formula (for two unitaries D is at most
their phase-invariant spectral distance), so the sum bounds D of the whole.

The figures are those of the segments one after another: T-count is the sum of
r_j times the T gates of segment j's step, and since the layout sets every
factor after the one before, the T-depth of the unrolled circuit is the sum of
r_j times segment j's T-depth of one step. max_terms caps one step of each
segment, max_work the work of all segments (each block checked once), the steps
of all segments add up to at most MAX_STEPS, and the ancillas keep the task's
one range. One spelling: shares in lowest terms, blocks numbered in the order
they are first placed across the file, and no two adjacent segments with one
step size s_j / r_j, order and step, which are one segment written twice; a
formula of one segment is written as "synthesis-formula 1" or 2.

Stdlib only, but for the patch norm and the blocks, which import numpy (a
dependency of the verifier already) when an entry needs them, and hold every
OpenBLAS to one thread while they run (verify/blas_threads.py). Their
eigenvalues come from LAPACK in floating point and are turned into proven upper bounds by an a posteriori check
(_window_norm, local_blocks), so the bound still assumes nothing of LAPACK's
accuracy, only round-to-nearest arithmetic in the products that check it.
"""

import math
import re
from fractions import Fraction

import blas_threads
import mixtures

MAGIC = "synthesis-formula 1"
MAGIC_BLOCKS = "synthesis-formula 2"  # a formula whose factors may also hold placements of local blocks
MAGIC_SEGMENTS = "synthesis-formula 3"  # segments in file order, each a formula for its own share of t
MAGICS = (MAGIC, MAGIC_BLOCKS, MAGIC_SEGMENTS)
MAX_SEGMENTS = 256
KIND = "formula"
MAX_BLOCK_QUBITS = 10  # system qubits and ancillas of one block
MAX_BLOCKS = 1024  # distinct blocks of one entry
MAX_BLOCK_GATES = 100_000  # gates of one block
MAX_BLOCK_NORM = 64.0  # the sum of a block's absolute declared coefficients; far above any that passes
BLOCK_GATES_1Q = ("H", "S", "Sdg", "X", "Y", "Z", "T", "Tdg")
BLOCK_GATES_2Q = ("CNOT", "CZ")
MAX_ORDER = 8
MAX_STEPS = 1_000_000
ROUNDING = 1e-9  # relative, for the last few roundings of the bound (each at most U), with a wide margin
WORD_SLACK = 1e-13  # absolute, on each word's error, for its rotation and distance; word_slack adds its letters
U = 2.0 ** -53  # unit roundoff of a double
TINY = 2.0 ** -1074  # bounds the absolute error of a product that underflows
SAFETY = 2.0  # on the error bounds, for the rounding of their own arithmetic

_INDEX = r"(?:0|[1-9][0-9]{0,3})"
TASK_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}")
_STRING_RE = re.compile(r"(?:[XYZ]" + _INDEX + r")+")
_FACTOR_RE = re.compile(r"[XYZ](" + _INDEX + r")")
_TERM_RE = re.compile(r"(" + _STRING_RE.pattern + r") (\S{1,32}) ([HSsXYZTt]+|-|\{[^{}\s]+\})")
_COUNT_RE = re.compile(r"[1-9][0-9]{0,6}")
_SMALL = r"(?:0|[1-9][0-9]?)"
_BLOCK_RE = re.compile(r"block ([1-9][0-9]?) (" + _SMALL + r")")
_BLOCK_TERM_RE = re.compile(r"term (" + _STRING_RE.pattern + r") (\S{1,32})")
_GATE_TOKEN_RE = re.compile(r"(H|S|Sdg|X|Y|Z|T|Tdg):(" + _SMALL + r")|(CNOT|CZ):(" + _SMALL + r"):(" + _SMALL + r")")
_QUBIT_LIST = _INDEX + r"(?:," + _INDEX + r")*"
_PLACE_RE = re.compile(r"place (" + _INDEX + r") (" + _QUBIT_LIST + r") (-|" + _QUBIT_LIST + r")")
_SHARE_RE = re.compile(r"segment (1|[1-9][0-9]{0,29}/[1-9][0-9]{0,29})")

_R = math.sqrt(0.5)
_W = complex(_R, _R)
_GATE = {
    "H": ((_R, _R), (_R, -_R)), "S": ((1, 0), (0, 1j)), "s": ((1, 0), (0, -1j)),
    "X": ((0, 1), (1, 0)), "Y": ((0, -1j), (1j, 0)), "Z": ((1, 0), (0, -1)),
    "T": ((1, 0), (0, _W)), "t": ((1, 0), (0, _W.conjugate())),
}


class Block:
    """A local block: n system qubits, m ancillas, declared terms ((x, z, c), ...) on its system qubits 0 .. n - 1
    as bit masks, and gates ((name, q) or (name, q0, q1), ...) on its qubits 0 .. n + m - 1, system qubits first."""

    def __init__(self, n, m, terms, gates):
        self.n, self.m = n, m
        self.terms = tuple((x, z, c) for x, z, c in terms)
        self.gates = tuple(tuple(g) for g in gates)

    def key(self):
        return (self.n, self.m, self.terms, self.gates)

    def __eq__(self, other):
        return isinstance(other, Block) and self.key() == other.key()

    def __hash__(self):
        return hash(self.key())


class Formula:
    """One parsed entry: steps, order, and factors of (x, z, coefficient, word).

    A "synthesis-formula 2" entry also has blocks, a list of Block, and placements: for each factor a list of
    (block index, system qubits, ancilla qubits), which run after the factor's terms. A formula without blocks is
    written as "synthesis-formula 1".
    """

    def __init__(self, steps, order, factors, blocks=(), placements=None):
        self.steps, self.order, self.factors = steps, order, factors
        self.blocks = list(blocks)
        self.placements = placements if placements is not None else [[] for _ in factors]

    def terms(self):
        return sum(len(f) for f in self.factors)

    def has_blocks(self):
        return bool(self.blocks)

    def declared_terms(self):
        """The Pauli strings of one step: the terms and every placed block's declared terms."""
        return self.terms() + sum(len(self.blocks[k].terms) for p in self.placements for k, _, _ in p)


class Segmented(Formula):
    """A "synthesis-formula 3" entry: segments ((share, Formula), ...) applied in file order, the first one first.

    Segment j is an ordinary formula for e^{-i H t share_j}: its own steps, order, factors and placements. The blocks
    are declared once and shared by every segment, whose Formula holds the same list. A Segmented has no steps or
    order of its own, so code written for one uniform step fails on it rather than read the wrong numbers; factors
    and placements list those of every segment, one step each, for what only looks at the words and placements.
    """

    def __init__(self, segments, blocks=()):
        self.blocks = list(blocks)
        self.segments = [(Fraction(share), Formula(f.steps, f.order, f.factors, self.blocks, f.placements))
                         for share, f in segments]
        self.factors = [factor for _, f in self.segments for factor in f.factors]
        self.placements = [placed for _, f in self.segments for placed in f.placements]

    def total_steps(self):
        return sum(f.steps for _, f in self.segments)


class WorkCap(ValueError):
    pass


def _coefficient(text):
    """A finite nonzero double, written as its shortest decimal."""
    try:
        c = float(text)
    except ValueError:
        raise ValueError(f"not a number: {text[:20]!r}") from None
    if not math.isfinite(c) or c == 0.0:
        raise ValueError("a coefficient must be finite and nonzero")
    if repr(c) != text:
        raise ValueError(f"a coefficient must be written as {repr(c)!r}")
    return c


def string_text(x, z):
    out, q = [], 0
    while (x | z) >> q:
        bit = ((x >> q) & 1, (z >> q) & 1)
        if bit != (0, 0):
            out.append({(1, 0): "X", (1, 1): "Y", (0, 1): "Z"}[bit] + str(q))
        q += 1
    return "".join(out)


def word_text(word):
    """A term's word as the file writes it: its letters, "-" for the empty word, or a mixture's token."""
    return mixtures.dumps(word) if isinstance(word, mixtures.Mixture) else word or "-"


def gate_text(g):
    return ":".join([g[0], *map(str, g[1:])])


def share_text(share):
    """A segment's share of t as the file writes it: "1", or p/q in lowest terms."""
    return "1" if share == 1 else f"{share.numerator}/{share.denominator}"


def _block_lines(blocks):
    lines = []
    for blk in blocks:
        lines.append(f"block {blk.n} {blk.m}")
        lines += [f"term {string_text(x, z)} {c!r}" for x, z, c in blk.terms]
        lines.append(" ".join(["gates", *map(gate_text, blk.gates)]))
    return lines


def _factor_lines(formula):
    lines = []
    for k, factor in enumerate(formula.factors):
        lines.append("factor")
        lines += [f"{string_text(x, z)} {c!r} {word_text(word)}" for x, z, c, word in factor]
        lines += [f"place {b} {','.join(map(str, s))} {','.join(map(str, a)) or '-'}"
                  for b, s, a in formula.placements[k]]
    return lines


def dumps(task_id, formula):
    if isinstance(formula, Segmented):
        lines = [MAGIC_SEGMENTS, f"task {task_id}", *_block_lines(formula.blocks)]
        for share, seg in formula.segments:
            lines += [f"segment {share_text(share)}", f"steps {seg.steps}", f"order {seg.order}", *_factor_lines(seg)]
        return "\n".join(lines) + "\n"
    blocks = formula.has_blocks()
    lines = [MAGIC_BLOCKS if blocks else MAGIC, f"task {task_id}", f"steps {formula.steps}", f"order {formula.order}"]
    lines += _block_lines(formula.blocks) + _factor_lines(formula)
    return "\n".join(lines) + "\n"


def _masks(spec, i):
    """(x, z) of a Pauli string such as X0Z3, whose qubits must rise."""
    x = z = 0
    last = -1
    for letter, q in ((f.group(0)[0], int(f.group(1))) for f in _FACTOR_RE.finditer(spec)):
        if q <= last:
            raise ValueError(f"line {i}: the qubits of a Pauli string must rise")
        last = q
        x |= (letter in "XY") << q
        z |= (letter in "ZY") << q
    return x, z


def _parse_head(lines, what, magic):
    if lines[0] != magic:
        raise ValueError(f"{what} needs the lines {magic!r}, task, steps, order, and at least one factor")
    if not lines[1].startswith("task ") or not TASK_ID_RE.fullmatch(lines[1][5:]):
        raise ValueError("line 2: expected 'task <task id>'")
    head = {}
    for i, name in ((2, "steps"), (3, "order")):
        if not lines[i].startswith(name + " ") or not _COUNT_RE.fullmatch(lines[i][len(name) + 1:]):
            raise ValueError(f"line {i + 1}: expected '{name} <count>'")
        head[name] = int(lines[i][len(name) + 1:])
    if head["steps"] > MAX_STEPS or head["order"] > MAX_ORDER:
        raise ValueError(f"steps may be at most {MAX_STEPS} and order at most {MAX_ORDER}")
    return head


def _parse_term(line, i):
    m = _TERM_RE.fullmatch(line)
    if not m:
        return None
    x, z = _masks(m.group(1), i)
    try:
        word = m.group(3)
        word = "" if word == "-" else mixtures.parse(word) if word.startswith("{") else word
        return (x, z, _coefficient(m.group(2)), word)
    except ValueError as e:
        raise ValueError(f"line {i}: {e}") from None


def _read_blocks(lines, i, then):
    """The blocks declared from line index i up to the first line `then` accepts: (blocks, the index of that line)."""
    blocks = []
    while i < len(lines) and not then(lines[i]):
        m = _BLOCK_RE.fullmatch(lines[i])
        if not m:
            raise ValueError(f"line {i + 1}: expected 'block <system qubits> <ancillas>' or "
                             f"{'factor' if then('factor') else 'segment <share>'!r}: {lines[i][:40]!r}")
        n, a = int(m.group(1)), int(m.group(2))
        if n + a > MAX_BLOCK_QUBITS:
            raise ValueError(f"line {i + 1}: a block has at most {MAX_BLOCK_QUBITS} qubits, system and ancillas")
        if len(blocks) == MAX_BLOCKS:
            raise ValueError(f"line {i + 1}: an entry has at most {MAX_BLOCKS} blocks")
        i += 1
        terms = []
        while i < len(lines) and lines[i].startswith("term "):
            t = _BLOCK_TERM_RE.fullmatch(lines[i])
            if not t:
                raise ValueError(f"line {i + 1}: expected 'term <Pauli string> <coefficient>': {lines[i][:40]!r}")
            x, z = _masks(t.group(1), i + 1)
            if (x | z) >> n:
                raise ValueError(f"line {i + 1}: a declared term acts on a qubit that is not one of the block's {n} "
                                 "system qubits")
            if terms and (x, z) <= terms[-1][:2]:
                raise ValueError(f"line {i + 1}: a block's terms must rise by (x, z) bit masks, each once")
            try:
                terms.append((x, z, _coefficient(t.group(2))))
            except ValueError as e:
                raise ValueError(f"line {i + 1}: {e}") from None
            i += 1
        if not terms:
            raise ValueError(f"line {i + 1}: a block declares at least one term")
        if i == len(lines) or not lines[i].startswith("gates "):
            raise ValueError(f"line {i + 1}: expected 'gates <gate> ...' after a block's terms")
        tokens = lines[i][6:].split(" ")
        if len(tokens) > MAX_BLOCK_GATES:
            raise ValueError(f"line {i + 1}: a block has at most {MAX_BLOCK_GATES} gates")
        gates = []
        for tok in tokens:
            g = _GATE_TOKEN_RE.fullmatch(tok)
            if not g:
                raise ValueError(f"line {i + 1}: {tok[:20]!r} is not a gate such as H:0 or CNOT:0:1")
            gate = (g.group(1), int(g.group(2))) if g.group(1) else (g.group(3), int(g.group(4)), int(g.group(5)))
            if any(q >= n + a for q in gate[1:]) or (len(gate) == 3 and gate[1] == gate[2]):
                raise ValueError(f"line {i + 1}: the gate {tok} is not on {n + a} distinct qubits of its block")
            gates.append(gate)
        blocks.append(Block(n, a, terms, gates))
        i += 1
    return blocks, i


def _read_factors(lines, i, blocks, seen, what, end=None):
    """The factors, with their terms and placements, from line index i up to the end or to the line index `end`.

    `seen` lists the blocks placed so far, in the order of their first placement, and grows as new ones are placed.
    """
    factors, placements = [], []
    for i, line in enumerate(lines[i:end], start=i + 1):
        if line == "factor":
            if factors and not (factors[-1] or placements[-1]):
                raise ValueError(f"line {i}: the factor before this one is empty")
            factors.append([])
            placements.append([])
            continue
        if not factors:
            raise ValueError(f"line {i}: expected 'factor'")
        m = _PLACE_RE.fullmatch(line)
        if m:
            b = int(m.group(1))
            if b > len(seen) or b >= len(blocks):
                raise ValueError(f"line {i}: block {b} is not defined, or not placed in the order of its definition")
            if b == len(seen):
                seen.append(b)
            sys_q = tuple(int(q) for q in m.group(2).split(","))
            anc_q = () if m.group(3) == "-" else tuple(int(q) for q in m.group(3).split(","))
            placements[-1].append((b, sys_q, anc_q))
            continue
        if placements[-1]:
            raise ValueError(f"line {i}: a factor lists its terms before its placements: {line[:40]!r}")
        term = _parse_term(line, i)
        if term is None:
            raise ValueError(f"line {i}: expected 'factor', '<Pauli string> <coefficient> <word>' or "
                             f"'place <block> <qubits> <ancillas>': {line[:40]!r}")
        factors[-1].append(term)
    if not factors or not (factors[-1] or placements[-1]):
        raise ValueError(f"{what}: the last factor is empty")
    return factors, placements


def _parse_blocks(text, lines, what):
    """A "synthesis-formula 2" file: the header, the blocks, then the factors with their terms and placements."""
    if len(lines) < 8:
        raise ValueError(f"{what} needs the lines {MAGIC_BLOCKS!r}, task, steps, order, a block (its size, terms and "
                         "gates) and at least one factor")
    head = _parse_head(lines, what, MAGIC_BLOCKS)
    blocks, i = _read_blocks(lines, 4, lambda line: line == "factor")
    if not blocks:
        raise ValueError(f"line 5: a {MAGIC_BLOCKS!r} file starts with its blocks; without any, use {MAGIC!r}")
    if len(set(blocks)) != len(blocks):
        raise ValueError(f"{what}: two blocks are the same; place one of them twice")
    seen = []
    factors, placements = _read_factors(lines, i, blocks, seen, what)
    if len(seen) != len(blocks):
        raise ValueError(f"{what}: block {len(seen)} is never placed")
    formula = Formula(head["steps"], head["order"], factors, blocks, placements)
    if dumps(lines[1][5:], formula) != text:
        raise ValueError(f"{what} is not in canonical form")
    return {"task_id": lines[1][5:], "kind": KIND, "formula": formula}


def _mergeable(a, b):
    """Whether two adjacent segments (share, Formula) are one segment written twice: one step size, order and step."""
    (s, f), (u, g) = a, b
    return (s / f.steps == u / g.steps and f.order == g.order and f.factors == g.factors
            and f.placements == g.placements)


def _parse_segments(text, lines, what):
    """A "synthesis-formula 3" file: the task, any blocks, then segments of a share, steps, order and factors."""
    if len(lines) < 3 or not lines[1].startswith("task ") or not TASK_ID_RE.fullmatch(lines[1][5:]):
        raise ValueError("line 2: expected 'task <task id>'")
    blocks, i = _read_blocks(lines, 2, lambda line: line.startswith("segment"))
    if len(set(blocks)) != len(blocks):
        raise ValueError(f"{what}: two blocks are the same; place one of them twice")
    starts = [k for k in range(i, len(lines)) if lines[k].startswith("segment")]
    if not starts or starts[0] != i:
        raise ValueError(f"line {i + 1}: expected 'segment <share>'")
    if not 2 <= len(starts) <= MAX_SEGMENTS:
        raise ValueError(f"{what} has {len(starts)} segments; {MAGIC_SEGMENTS!r} takes 2 to {MAX_SEGMENTS} segments (one "
                         f"segment is {MAGIC!r}, or {MAGIC_BLOCKS!r} with blocks)")
    seen, segments = [], []
    for j, (k, end) in enumerate(zip(starts, starts[1:] + [len(lines)]), start=1):
        m = _SHARE_RE.fullmatch(lines[k])
        if not m:
            raise ValueError(f"line {k + 1}: expected 'segment <share of t>', the share 1 or p/q with 0 < p < q")
        share = Fraction(m.group(1))
        if share_text(share) != m.group(1) or not 0 < share <= 1:
            raise ValueError(f"line {k + 1}: a share is 1 or p/q in lowest terms with 0 < p < q: {m.group(1)[:40]!r}")
        head = {}
        for i, name in ((k + 1, "steps"), (k + 2, "order")):
            if (i >= end or not lines[i].startswith(name + " ")
                    or not _COUNT_RE.fullmatch(lines[i][len(name) + 1:])):
                raise ValueError(f"line {i + 1}: expected '{name} <count>'")
            head[name] = int(lines[i][len(name) + 1:])
        if head["order"] > MAX_ORDER:
            raise ValueError(f"line {k + 3}: order may be at most {MAX_ORDER}")
        factors, placements = _read_factors(lines, k + 3, blocks, seen, f"{what}, segment {j}", end)
        segments.append((share, Formula(head["steps"], head["order"], factors, blocks, placements)))
        if len(segments) > 1 and _mergeable(segments[-2], segments[-1]):
            raise ValueError(f"line {k + 1}: segments {j - 1} and {j} have one step size, order and step: write "
                             "them as one segment")
    if len(seen) != len(blocks):
        raise ValueError(f"{what}: block {len(seen)} is never placed")
    if sum(s for s, _ in segments) != 1:
        raise ValueError(f"{what}: the shares of t add up to {share_text(sum(s for s, _ in segments))[:60]}, not "
                         "exactly 1")
    if sum(f.steps for _, f in segments) > MAX_STEPS:
        raise ValueError(f"the steps of all segments may add up to at most {MAX_STEPS}")
    formula = Segmented(segments, blocks)
    if dumps(lines[1][5:], formula) != text:
        raise ValueError(f"{what} is not in canonical form")
    return {"task_id": lines[1][5:], "kind": KIND, "formula": formula}


def parse(text, what):
    """Parse the text of a formula file, accepting only its one spelling. Raises ValueError."""
    lines = text[:-1].split("\n")
    if lines[0] == MAGIC_BLOCKS:
        return _parse_blocks(text, lines, what)
    if lines[0] == MAGIC_SEGMENTS:
        return _parse_segments(text, lines, what)
    if len(lines) < 6 or lines[0] != MAGIC:
        raise ValueError(f"{what} needs the lines {MAGIC!r}, task, steps, order, and at least one factor with a term")
    if not lines[1].startswith("task ") or not TASK_ID_RE.fullmatch(lines[1][5:]):
        raise ValueError("line 2: expected 'task <task id>'")
    head = {}
    for i, name in ((2, "steps"), (3, "order")):
        if not lines[i].startswith(name + " ") or not _COUNT_RE.fullmatch(lines[i][len(name) + 1:]):
            raise ValueError(f"line {i + 1}: expected '{name} <count>'")
        head[name] = int(lines[i][len(name) + 1:])
    if head["steps"] > MAX_STEPS or head["order"] > MAX_ORDER:
        raise ValueError(f"steps may be at most {MAX_STEPS} and order at most {MAX_ORDER}")
    factors = []
    for i, line in enumerate(lines[4:], start=5):
        if line == "factor":
            if factors and not factors[-1]:
                raise ValueError(f"line {i}: the factor before this one has no term")
            factors.append([])
            continue
        m = _TERM_RE.fullmatch(line)
        if not m or not factors:
            raise ValueError(f"line {i}: expected 'factor' or '<Pauli string> <coefficient> <word>': {line[:40]!r}")
        x = z = 0
        last = -1
        for letter, q in ((f.group(0)[0], int(f.group(1))) for f in _FACTOR_RE.finditer(m.group(1))):
            if q <= last:
                raise ValueError(f"line {i}: the qubits of a Pauli string must rise")
            last = q
            x |= (letter in "XY") << q
            z |= (letter in "ZY") << q
        try:
            word = m.group(3)
            word = "" if word == "-" else mixtures.parse(word) if word.startswith("{") else word
            factors[-1].append((x, z, _coefficient(m.group(2)), word))
        except ValueError as e:
            raise ValueError(f"line {i}: {e}") from None
    if not factors or not factors[-1]:
        raise ValueError(f"{what}: the last factor has no term")
    formula = Formula(head["steps"], head["order"], factors)
    if dumps(lines[1][5:], formula) != text:
        raise ValueError(f"{what} is not in canonical form")
    return {"task_id": lines[1][5:], "kind": KIND, "formula": formula}


def word_error(word, c):
    """Distance, up to a phase, of the word's matrix from e^{-i c Z}. The first letter is applied first."""
    a, b, cc, d = 1, 0, 0, 1
    for letter in word:
        (p, q), (r, s) = _GATE[letter]
        a, b, cc, d = p * a + q * cc, p * b + q * d, r * a + s * cc, r * b + s * d
    # V = M e^{+i c Z}; its distance from a phase comes from its traceless part, which keeps digits near zero.
    e0, e1 = complex(math.cos(c), math.sin(c)), complex(math.cos(c), -math.sin(c))
    a, b, cc, d = a * e0, b * e1, cc * e0, d * e1
    half = (a + d) / 2
    s = min(1.0, math.sqrt((abs(a - half) ** 2 + abs(b) ** 2 + abs(cc) ** 2 + abs(d - half) ** 2) / 2))
    return s * math.sqrt(2 / (1 + math.sqrt(1 - s * s)))


def term_error(word, c):
    """A term's error and its rounding allowance: word_error + word_slack, or a mixture's delta + slack."""
    if isinstance(word, mixtures.Mixture):
        return mixtures.delta(mixtures.rotation(c), word) + mixtures.slack(word)
    return word_error(word, c) + word_slack(word)


def has_mixtures(formula):
    return any(isinstance(w, mixtures.Mixture) for f in formula.factors for _, _, _, w in f)


def word_slack(word):
    """A bound on how far word_error(word, c) can be below the exact distance, from rounding.

    The letters S s X Y Z multiply by 0, 1 and i, which is exact. H and T are stored within U of the true gates,
    in the spectral norm, and their products and sums round each entry of the 2x2 matrix by at most 2 U times its
    operands: at most 5 U a letter in all, taken as 8 U. What follows (the rotation, from cos and sin within an
    ulp, and the distance) rounds by a few tens of U at most, far below WORD_SLACK.
    """
    return WORD_SLACK + 8 * U * len(word)


class _Work:
    def __init__(self, cap):
        self.done, self.cap = 0, cap

    def add(self, n):
        self.done += n
        if self.done > self.cap:
            raise WorkCap(f"the bound takes more than the task's {self.cap} units of work; lower the order "
                          "or use fewer factors")


def _by_qubit(keys):
    at = {}
    for key in keys:
        m, q = key[0] | key[1], 0
        while m:
            if m & 1:
                at.setdefault(q, []).append(key)
            m >>= 1
            q += 1
    return at


def _touching(at, x, z):
    m, q, seen = x | z, 0, set()
    while m:
        if m & 1:
            seen.update(at.get(q, ()))
        m >>= 1
        q += 1
    return seen


def _anticommute(x1, z1, x2, z2):
    return ((x1 & z2).bit_count() + (z1 & x2).bit_count()) & 1


def _weight(B):
    """The most that the absolute coefficients of B's strings on one qubit add up to."""
    at = {}
    for (x, z), c in B.items():
        m, q = x | z, 0
        while m:
            if m & 1:
                at[q] = at.get(q, 0.0) + abs(c)
            m >>= 1
            q += 1
    return max(at.values(), default=0.0)


def _commutator(B, X, work, weight):
    """-i [B, X] for Hermitian sums of Pauli strings, as {(x, z): real coefficient}, its rounding, and its growth.

    The rounding bounds the summed error that this call adds to the coefficients, taking X as exact. The growth
    bounds the factor by which it multiplies the summed error of X's coefficients: a coefficient of X goes into the
    products with B's strings on its qubits, and so is multiplied by at most 2 times its number of qubits times
    weight, which is _weight(B).
    """
    work.add(len(X))  # the index below reads every string once
    at, out = _by_qubit(X), {}
    grow = 2.0 * weight * max((x | z).bit_count() for x, z in X)
    magnitude, products = 0.0, 0
    for (x1, z1), cb in B.items():
        seen = _touching(at, x1, z1)
        work.add(len(seen) + 1)
        products += len(seen)
        for x2, z2 in seen:
            if not _anticommute(x1, z1, x2, z2):
                continue
            x3, z3 = x1 ^ x2, z1 ^ z2
            e = ((x1 & z1).bit_count() + (x2 & z2).bit_count() - (x3 & z3).bit_count()
                 + 2 * (z1 & x2).bit_count()) % 4
            # B X - X B = 2 B X for strings that anticommute, and -2i i^e is real there. Only the last product
            # rounds: -2i i^e is +-2 and its product with cb is exact.
            c = (-2j * (1j ** e) * cb * X[(x2, z2)]).real
            v = out.get((x3, z3), 0.0) + c
            out[(x3, z3)] = v
            magnitude += abs(c) + abs(v)
    return out, U * magnitude + TINY * products, grow


def _add(a, b, scale=1.0):
    """a + scale b in place, and the rounding of its scaled terms and sums.

    |scale c| counts twice: for the rounding of the product, and for that of scale, when it is the double nearest
    to a fraction such as 1/6.
    """
    magnitude = 0.0
    for k, c in b.items():
        p = scale * c
        v = a.get(k, 0.0) + p
        a[k] = v
        magnitude += 2 * abs(p) + abs(v)
    return a, U * magnitude + TINY * len(b)


def _norm(op):
    return math.fsum(abs(c) for c in op.values())


def formula_bound(factors, H, order, work, H_error=0.0, windows=None):
    """Upper bound on |e^{-iB_K} ... e^{-iB_1} - e^{-iH}| from operators {(x, z): coefficient}.

    H_error bounds the summed error of H's coefficients, when H is itself rounded. With windows (from
    patch_windows), the rows take the patch norm where it pays; see _patch_rows.
    """
    rows, errors = _expansion(factors, H, order, work, H_error, windows)
    return math.fsum((c + SAFETY * e) / (m + 1) for m, (c, e) in enumerate(zip(rows, errors))) * (1.0 + ROUNDING)


def formula_rows(factors, H, order, work, windows=None):
    """The bound's terms c_0 .. c_order. With every factor and H scaled by s, term m scales as s^(m+1).

    They leave out the rounding allowance, which does not scale so, and are meant for tuning a formula; only
    formula_bound is a bound.
    """
    return _expansion(factors, H, order, work, 0.0, windows)[0]


# --- patch norms ---
#
# A row X_m is a sum of Pauli strings on 100 qubits, and the bound needs an upper bound on its spectral norm. The sum
# of the absolute coefficients is one. The patch norm is a tighter one for a local operator: given a fixed family of
# windows (runs of w consecutive qubits), every string is shared equally among the windows that contain its support,
# so that X_m = sum_k A_k + (the strings no window contains), and by the triangle inequality
#
#     |X_m| <= sum_k |A_k| + sum of |c| over the strings no window contains,
#
# where each A_k acts on at most w qubits and its spectral norm comes from a 2^w x 2^w matrix. Each |A_k| is at most
# A_k's own absolute coefficients, so the patch norm is never above the Pauli norm by more than its rounding. It
# replaces the Pauli norm of a row only; the remainder pieces keep the Pauli norm (there are too many of them).
#
# The rounding allowance of the rows carries over unchanged: E_m bounds the Pauli norm of the difference between
# the computed and the exact row, and the spectral norm of a difference is at most its Pauli norm, so
# |X_m exact| <= |X_m computed| + E_m whatever upper bound is taken on the computed row's norm.

PATCH_SHAPES = ("chain", "ring")
MAX_PATCH_WIDTH = 10
# A row takes the patch norm only when its Pauli norm, over m + 1, is at least this share of the Pauli bound: the
# rows that a formula cancels hold only rounding residue, and their windows would cost time for nothing.
PATCH_SHARE = 1e-6
# Units of work a window charges, N = 2^width: one per PATCH_PLACE of the strings times N entries it fills, and one per
# PATCH_FLOPS of the N^3 its eigenvalue problem and its three checking products take. Set so that a unit of a window
# takes less time than a unit of the expansion: on one shared machine with one BLAS thread, a unit of the expansion
# took 2.6 us, a string times N entries 0.057 us and N^3 at N = 256 0.0047 us each (calibration/calibrate_caps.py
# measures both rates on the pinned runner).
PATCH_PLACE = 32
PATCH_FLOPS = 256
PATCH_GRID_BITS = 20  # each row's patch norm is rounded up to this many significant bits; see _round_up


def patch_windows(task):
    """The windows of the task's "patch_windows" as qubit masks, or None when the task takes the Pauli norm only.

    {"shape": "chain", "width": w}: every run of w consecutive qubits, 0 to w - 1 through n - w to n - 1.
    {"shape": "ring", "width": w}: the same, closed into a ring, so that n windows also cross from n - 1 to 0.
    A malformed field is a fault in trusted data and raises RuntimeError.
    """
    spec = task.get("patch_windows")
    if spec is None:
        return None
    n = task["target_qubits"]
    if (not isinstance(spec, dict) or set(spec) != {"shape", "width"} or spec["shape"] not in PATCH_SHAPES
            or type(spec["width"]) is not int or not 2 <= spec["width"] <= min(MAX_PATCH_WIDTH, n)):
        raise RuntimeError(f"{task.get('id')}: patch_windows must be {{\"shape\": one of {PATCH_SHAPES}, \"width\": "
                           f"2 to {min(MAX_PATCH_WIDTH, n)}}}")
    w, full = spec["width"], (1 << n) - 1
    run = (1 << w) - 1
    if spec["shape"] == "chain":
        return [run << i for i in range(n - w + 1)]
    return sorted({((run << i) | (run >> (n - i))) & full for i in range(n)}) if w < n else [full]


def _gamma(k):
    """gamma_k = k U / (1 - k U), which bounds the relative error of k roundings (Higham, section 3.1)."""
    return k * U / (1 - k * U)


def _round_up(v):
    """The least number of PATCH_GRID_BITS significant bits at least v (v >= 0 and finite).

    The bits below that differ between BLAS builds and processors; rounding up on a coarse grid keeps the bound the
    same on every machine unless a value lies within those last bits of a grid point, at a cost of at most 1e-6.
    """
    if v == 0.0:
        return 0.0
    m, e = math.frexp(v)
    return math.ldexp(math.ceil(m * 2.0 ** PATCH_GRID_BITS), e - PATCH_GRID_BITS)


_OneThread = blas_threads.OneThread  # every OpenBLAS held to one thread while it runs (verify/blas_threads.py)


def _window_matrix(np, strings, qubits):
    """The dense matrix of sum c i^|x&z| X^x Z^z on the given qubits (strings as (x, z, c)), built by rows of strings.

    X^x Z^z |j> = (-1)^|z & j| |j ^ x>, so a string puts c i^|x&z| (-1)^|z & j| at (j ^ x, j) for every j. The phase
    and the sign are exact; each entry is a sum of such products, rounded once per string it holds.
    """
    w = len(qubits)
    N = 1 << w
    j = np.arange(N, dtype=np.int64)
    parity = np.zeros(N, dtype=np.int64)
    for b in range(w):
        parity ^= (j >> b) & 1
    position = {q: i for i, q in enumerate(qubits)}

    def local(m):
        out, q = 0, 0
        while m:
            if m & 1:
                out |= 1 << position[q]
            m >>= 1
            q += 1
        return out
    xs = np.array([local(x) for x, _, _ in strings], dtype=np.int64)
    zs = np.array([local(z) for _, z, _ in strings], dtype=np.int64)
    phase = (1.0, 1j, -1.0, -1j)
    coef = np.array([c * phase[(x & z).bit_count() % 4] for (x, z, c) in strings], dtype=complex)
    re, im = np.zeros(N * N), np.zeros(N * N)
    chunk = max(1, (1 << 20) // N)
    for s in range(0, len(strings), chunk):
        cx, cz, cc = xs[s:s + chunk], zs[s:s + chunk], coef[s:s + chunk]
        vals = cc[:, None] * (1 - 2 * parity[np.bitwise_and.outer(cz, j)])
        idx = (np.bitwise_xor.outer(cx, j) * N + j).ravel()
        re += np.bincount(idx, weights=vals.real.ravel(), minlength=N * N)
        im += np.bincount(idx, weights=vals.imag.ravel(), minlength=N * N)
    return (re + 1j * im).reshape(N, N)


def _window_norm(np, strings, qubits):
    """A proven upper bound on the spectral norm of the exact operator sum c P over the window's strings.

    The strings carry exact shares c (the bound below covers the rounding of c / k by the caller too), and
    l1 = sum |c|, which is itself an upper bound on the spectral norm and the answer when the check below fails.

    1. Building. Each entry of the computed matrix M is a sum of at most `terms` products, each exact but for the
       share's rounding, so |A - M| <= gamma_{terms+2} (the |c| it holds), entrywise. Each string puts one entry in
       every row and every column, so the error matrix has row and column sums at most gamma_{terms+2} l1, and
       |A - M|_2 <= sqrt(|.|_1 |.|_inf) <= gamma_{terms+2} l1, taken as 2 gamma_{terms+4} l1.
    2. The eigensolver. LAPACK returns Q and Lambda, whatever their accuracy. With R = M Q - Q Lambda and
       G = Q* Q - I, M Q = Q Lambda + R; if |G| < 1, Q is invertible with |Q^{-1}| <= 1 / sqrt(1 - |G|) and
       |Q| <= sqrt(1 + |G|), so |M| <= (sqrt(1 + |G|) mu + |R|) / sqrt(1 - |G|), mu = max |lambda_i|, the
       stored doubles. This needs nothing of M, not even that it be Hermitian.
    3. R and G as computed. A complex dot product of length N, in any order of summation and with or without fused
       multiply-adds, is within sqrt(2) gamma_{N+2} of exact, relative to the dot product of the absolute values;
       2 gamma_{N+4} is taken, which also covers the subtraction that follows. Those absolute products are computed
       too, and inflated by 1 + gamma_{N+4}. |R| and |G| are bounded by Frobenius norms: of the computed matrix
       plus of the bound on its error, each sum of squares inflated by gamma_{size+4}.
    4. The few roundings that combine these (square roots, products, a quotient, sums) are covered by 1 + 16 U.
    """
    terms = len(strings)
    l1 = math.fsum(abs(c) for _, _, c in strings) * (1 + 4 * U)
    M = _window_matrix(np, strings, qubits)
    N = M.shape[0]
    try:
        lam, Q = np.linalg.eigh(M)
    except np.linalg.LinAlgError:
        return l1
    mu = float(np.max(np.abs(lam)))
    g = 2 * _gamma(N + 4) * (1 + _gamma(N + 4))
    aQ = np.abs(Q)

    def fro(A):
        return float(np.sqrt(np.sum(np.abs(A) ** 2))) * (1 + _gamma(A.size + 4))
    r = fro(M @ Q - Q * lam) + fro(g * (np.abs(M) @ aQ + aQ * np.abs(lam)))
    o = fro(Q.conj().T @ Q - np.eye(N)) + fro(g * (aQ.T @ aQ) + U * np.eye(N))
    if not (math.isfinite(mu) and math.isfinite(r) and o < 0.5):
        return l1
    bound = ((math.sqrt(1 + o) * mu + r) / math.sqrt(1 - o) + 2 * _gamma(terms + 4) * l1) * (1 + 16 * U)
    return min(bound, l1)


def window_cost(strings, width):
    """The units of work of one window with this many strings."""
    N = 1 << width
    return strings * N // PATCH_PLACE + N ** 3 // PATCH_FLOPS + 1


def patch_norm(op, windows, work):
    """An upper bound on the spectral norm of op, {(x, z): coefficient}: the patch norm over the windows.

    Every string goes in equal shares to the windows that contain it, and those that no window holds keep their
    absolute coefficient. The work of every window is counted before any is computed.
    """
    at = {}
    for k, m in enumerate(windows):
        q = 0
        while m >> q:
            if m >> q & 1:
                at.setdefault(q, []).append(k)
            q += 1
    parts, loose = {}, []
    work.add(len(op))
    for (x, z), c in op.items():
        s = x | z
        low = (s & -s).bit_length() - 1
        ks = [k for k in at.get(low, ()) if s & ~windows[k] == 0]
        if not ks:
            loose.append(abs(c))
            continue
        share = c / len(ks)  # rounded; _window_norm's allowance covers it
        for k in ks:
            parts.setdefault(k, []).append((x, z, share))
    width = max(m.bit_count() for m in windows)
    for strings in parts.values():
        work.add(window_cost(len(strings), width))
    import numpy as np
    norms = []
    with _OneThread():
        for k in sorted(parts):
            m = windows[k]
            qubits = [q for q in range(m.bit_length()) if m >> q & 1]
            norms.append(_window_norm(np, parts[k], qubits))
    # fsum of nonnegative doubles is correctly rounded, so one ulp up makes it an upper bound on their exact sum.
    return _round_up(math.nextafter(math.fsum(norms + loose), math.inf))


def _patch_rows(X, rows, rest, windows, work):
    """The rows' norms with the patch norm in place of the Pauli norm wherever a row carries PATCH_SHARE of the
    bound, and the lesser of the two there. Both are upper bounds on the spectral norm of the computed row."""
    total = math.fsum(c / (m + 1) for m, c in enumerate(rows)) + math.fsum(rest)
    out = list(rows)
    for m, x in enumerate(X):
        if x and rows[m] / (m + 1) >= PATCH_SHARE * total:
            out[m] = min(rows[m], patch_norm(x, windows, work))
    return out


def _expansion(factors, H, order, work, H_error, windows=None):
    """The rows c_0 .. c_order, and a bound on how far each could be above its computed value from rounding."""
    X = [{}] + [None] * (order - 1)
    E = [0.0] * order  # E[m] bounds the summed error of the coefficients of X[m]
    rest, rest_error = [], 0.0
    for B in factors:
        weight = _weight(B)
        work.add(sum(len(x) for x in X if x))  # the copies
        new = [None if x is None else dict(x) for x in X]
        new_E = list(E)
        for m, x in enumerate(X):
            if not x:
                continue
            ad, error = x, E[m]
            for q in range(1, order - m + 1):
                ad, rounding, grow = _commutator(B, ad, work, weight)
                error = grow * error + rounding
                if not ad:
                    break
                work.add(len(ad))  # its norm, or its sum into the next row
                if m + q == order:
                    rest.append(_norm(ad) / math.factorial(q))
                    rest_error += error / math.factorial(q)
                else:
                    scale = 1.0 / math.factorial(q)
                    new[m + q], rounding = _add(new[m + q] or {}, ad, scale)
                    new_E[m + q] += scale * (1.0 + U) * error + rounding
        new[0], rounding = _add(new[0], B)
        new_E[0] += rounding
        X, E = new, new_E
    X[0], rounding = _add(X[0], H, -1.0)
    E[0] += H_error + rounding
    rows = [_norm(x or {}) for x in X]
    if windows:
        rows = _patch_rows(X, rows, rest, windows, work)
    return rows + [math.fsum(rest)], E + [rest_error]


def hamiltonian(task):
    """The task's Hamiltonian times t, without its identity term, as {(x, z): coefficient}."""
    H = {}
    for pauli, c in task["terms"]:
        x = sum(1 << q for q, ch in enumerate(pauli) if ch in "XY")
        z = sum(1 << q for q, ch in enumerate(pauli) if ch in "ZY")
        if x | z:
            H[(x, z)] = H.get((x, z), 0.0) + c * task["t"]
    return H


def placed_strings(block, sys_q):
    """The declared terms of a placed block as ((x, z), c) on the task's qubits."""
    out = []
    for x, z, c in block.terms:
        gx = gz = 0
        for i, q in enumerate(sys_q):
            gx |= (x >> i & 1) << q
            gz |= (z >> i & 1) << q
        out.append(((gx, gz), c))
    return out


def _block_structure(formula, task):
    """The rules of local blocks; see the module's docstring. Raises ValueError."""
    n, cap = task["target_qubits"], task["max_ancillas"]
    for b, blk in enumerate(formula.blocks):
        if not (1 <= blk.n and 0 <= blk.m and blk.n + blk.m <= MAX_BLOCK_QUBITS):
            raise ValueError(f"block {b}: at most {MAX_BLOCK_QUBITS} qubits, system and ancillas")
        if blk.m > cap:
            raise ValueError(f"block {b} has {blk.m} ancillas, and {task['id']} allows {cap}")
        if math.fsum(abs(c) for _, _, c in blk.terms) > MAX_BLOCK_NORM:
            raise ValueError(f"block {b}: its declared coefficients add up to more than {MAX_BLOCK_NORM:g} in "
                             "absolute value")
    for k, (factor, placed) in enumerate(zip(formula.factors, formula.placements), start=1):
        owner = {(x, z): -1 for x, z, _, _ in factor}  # -1 for the terms, which commute by the rule above
        for p, (b, sys_q, anc_q) in enumerate(placed):
            blk = formula.blocks[b]
            if len(sys_q) != blk.n or len(anc_q) != blk.m:
                raise ValueError(f"factor {k}: a placement of block {b} maps {len(sys_q)} system qubits and "
                                 f"{len(anc_q)} ancillas; the block has {blk.n} and {blk.m}")
            if len(set(sys_q)) != len(sys_q) or len(set(anc_q)) != len(anc_q):
                raise ValueError(f"factor {k}: a placement of block {b} maps two of its qubits to one")
            if any(q >= n for q in sys_q):
                raise ValueError(f"factor {k}: a placement of block {b} puts a system qubit at or above {n}")
            if any(not n <= q < n + cap for q in anc_q):
                raise ValueError(f"factor {k}: a placement of block {b} puts an ancilla outside {n} to {n + cap - 1}, "
                                 "the qubits above the task's for its ancilla cap" if cap else
                                 f"factor {k}: {task['id']} allows no ancillas")
            for key, _ in placed_strings(blk, sys_q):
                if key in owner:
                    raise ValueError(f"factor {k}: the string {string_text(*key)} appears twice")
                owner[key] = p
        at = _by_qubit(owner)
        for key, p in owner.items():
            for other in _touching(at, *key):
                q = owner[other]
                if (p != q or p == -1) and _anticommute(*key, *other):
                    raise ValueError(f"factor {k}: {string_text(*key)} does not commute with {string_text(*other)}, "
                                     "which shares a qubit with it in another term or placement")


def structure(formula, task):
    """Refuse what the task does not allow, before any work. Raises ValueError.

    Each segment of a "synthesis-formula 3" entry is checked as a formula of its own: max_terms caps the declared
    terms of one step of each segment, and the ancillas keep the one range of the task.
    """
    if isinstance(formula, Segmented):
        for j, (_, seg) in enumerate(formula.segments, start=1):
            try:
                structure(seg, task)
            except ValueError as e:
                raise ValueError(f"segment {j}: {e}") from None
        return
    n = task["target_qubits"]
    if not task.get("mixtures") and has_mixtures(formula):
        raise ValueError(f"{task['id']} does not admit mixtures: a term holds one word, and mixtures are accepted only "
                         "on the tasks marked for them")
    if formula.has_blocks():
        if formula.declared_terms() > task["max_terms"]:
            raise ValueError(f"{formula.declared_terms()} declared terms, those of the placed blocks included, exceed "
                             f"the task's cap of {task['max_terms']}")
        _block_structure(formula, task)
    if formula.terms() > task["max_terms"]:
        raise ValueError(f"{formula.terms()} terms exceed the task's cap of {task['max_terms']}")
    for k, factor in enumerate(formula.factors, start=1):
        seen = set()
        for x, z, _, _ in factor:
            if (x | z) >> n:
                raise ValueError(f"factor {k}: a term acts on a qubit that is not below {n}")
            if (x, z) in seen:
                raise ValueError(f"factor {k}: the string {string_text(x, z)} appears twice")
            seen.add((x, z))
        at = _by_qubit(seen)
        for x, z in seen:
            if any(_anticommute(x, z, *other) for other in _touching(at, x, z)):
                raise ValueError(f"factor {k}: {string_text(x, z)} does not commute with another of its terms")


def block_figures(block):
    """(T-count, T-depth) of a block's gates, by the per-qubit rule of verify.count_resources: a T or Tdg adds one
    to its qubit, and a two-qubit gate takes both qubits to the larger of their two counts."""
    t, depth = 0, [0] * (block.n + block.m)
    for g in block.gates:
        if len(g) == 2:
            if g[0] in ("T", "Tdg"):
                t += 1
                depth[g[1]] += 1
        else:
            depth[g[1]] = depth[g[2]] = max(depth[g[1]], depth[g[2]])
    return t, max(depth)


def _step_layout(formula, figures):
    """(T-count, T-depth, the mean T-count of each item) of one step, by the layout of the module's docstring."""
    t_step = depth_step = 0
    mean_t = []
    for factor, placed in zip(formula.factors, formula.placements):
        last, layers = {}, []
        items = [([q for q in range((x | z).bit_length()) if (x | z) >> q & 1], word, None) for x, z, _, word in factor]
        items += [([*sys_q, *anc_q], None, b) for b, sys_q, anc_q in placed]
        for qubits, word, b in items:
            if b is not None:
                t, depth = figures[b]
                mean_t.append(t)
            else:
                mixed = isinstance(word, mixtures.Mixture)
                t = depth = word.max_t if mixed else word.count("T") + word.count("t")
                mean_t.append(word.mean_t() if mixed else t)
            t_step += t
            layer = 1 + max((last.get(q, -1) for q in qubits), default=-1)
            for q in qubits:
                last[q] = layer
            if layer == len(layers):
                layers.append(0)
            layers[layer] = max(layers[layer], depth)
        depth_step += sum(layers)
    return t_step, depth_step, mean_t


def resources(formula, n_qubits):
    """The ranked figures. They depend on the words and the layout only, never on the bound."""
    if isinstance(formula, Segmented):
        return _segment_resources(formula, n_qubits)
    t_step, depth_step, mean_t = _step_layout(formula, [block_figures(blk) for blk in formula.blocks])
    t_count = formula.steps * t_step
    ancillas = max((q + 1 - n_qubits for p in formula.placements for _, _, anc_q in p for q in anc_q), default=0)
    qubits = n_qubits + ancillas
    out = {
        "t_count": t_count, "t_depth": formula.steps * depth_step, "ancillas": ancillas,
        "logical_qubits": qubits, "steps": formula.steps, "factors": len(formula.factors),
        "terms": formula.declared_terms() if formula.has_blocks() else formula.terms(),
        "rotations": formula.steps * formula.terms(), "total_gates": formula.steps * formula.terms(),
        "toffoli_equivalents": t_count / 4, "logical_spacetime_volume": qubits * t_count / 4,
    }
    if formula.has_blocks():
        # A placement counts as one item in total_gates, as a term's word does; block_gates counts its gates.
        placements = sum(len(p) for p in formula.placements)
        out["placements"] = formula.steps * placements
        out["blocks"] = len(formula.blocks)
        out["total_gates"] = formula.steps * (formula.terms() + placements)
        out["block_gates"] = formula.steps * sum(len(formula.blocks[b].gates) for p in formula.placements
                                                 for b, _, _ in p)
    if has_mixtures(formula):
        # Reported, never ranked: the T-count of a draw on average, below the most any draw can have.
        out["mixture_terms"] = sum(isinstance(w, mixtures.Mixture) for f in formula.factors for _, _, _, w in f)
        out["mean_t_count"] = formula.steps * math.fsum(mean_t)
    return out


def _segment_resources(formula, n_qubits):
    """The figures of a "synthesis-formula 3" entry: those of its segments, one after another.

    The layout sets every factor after the one before, so the T-depth of the circuit, every step of every segment
    unrolled in file order, is the sum over the segments of steps times the T-depth of one step, and the T-count the
    same sum of T-counts. "terms" and "factors" are the most of one step of any segment (max_terms caps each);
    "steps", "rotations", "total_gates", "placements" and "block_gates" count every step of every segment.
    """
    figures = [block_figures(blk) for blk in formula.blocks]
    t_count = t_depth = rotations = placements = block_gates = mixture_terms = 0
    mean = []
    for _, seg in formula.segments:
        t_step, depth_step, mean_t = _step_layout(seg, figures)
        t_count += seg.steps * t_step
        t_depth += seg.steps * depth_step
        rotations += seg.steps * seg.terms()
        placements += seg.steps * sum(len(p) for p in seg.placements)
        block_gates += seg.steps * sum(len(formula.blocks[b].gates) for p in seg.placements for b, _, _ in p)
        mixture_terms += sum(isinstance(w, mixtures.Mixture) for f in seg.factors for _, _, _, w in f)
        mean.append(seg.steps * math.fsum(mean_t))
    ancillas = max((q + 1 - n_qubits for p in formula.placements for _, _, anc_q in p for q in anc_q), default=0)
    qubits = n_qubits + ancillas
    blocks = formula.has_blocks()
    out = {
        "t_count": t_count, "t_depth": t_depth, "ancillas": ancillas,
        "logical_qubits": qubits, "steps": formula.total_steps(),
        "factors": max(len(seg.factors) for _, seg in formula.segments),
        "terms": max(seg.declared_terms() if blocks else seg.terms() for _, seg in formula.segments),
        "rotations": rotations, "total_gates": rotations + placements,
        "toffoli_equivalents": t_count / 4, "logical_spacetime_volume": qubits * t_count / 4,
        "segments": len(formula.segments),
    }
    if blocks:
        out["placements"] = placements
        out["blocks"] = len(formula.blocks)
        out["block_gates"] = block_gates
    if mixture_terms:
        out["mixture_terms"] = mixture_terms
        out["mean_t_count"] = math.fsum(mean)
    return out


def hamiltonian_error(task, steps, share=1.0):
    """A bound on the summed error of the coefficients of {k: c * scale for k, c in hamiltonian(task).items()}, with
    scale the double nearest to share / steps (1 / steps for a formula of one segment).

    A coefficient is c t rounded, summed with any other term on the same string, and multiplied by the rounded
    scale: at most len(terms) + 3 roundings, each relative to at most the sum of the |c t| share / steps.
    """
    return (len(task["terms"]) + 3) * U * math.fsum(abs(c * task["t"]) for _, c in task["terms"]) * share / steps


def _segment_bound(formula, task, H, scale, share, work, windows):
    """(formula bound, word error) of one step of a formula whose target step is e^{-i H t scale}, H t = H."""
    H = {k: c * scale for k, c in H.items()}
    factors = [{(x, z): c for x, z, c, _ in f} for f in formula.factors]
    for B, placed in zip(factors, formula.placements):
        for b, sys_q, _ in placed:
            B.update(placed_strings(formula.blocks[b], sys_q))  # structure() refused a string twice in a factor
    words = math.fsum(term_error(word, c) for f in formula.factors for _, _, c, word in f)
    try:
        bound = formula_bound(factors, H, formula.order, work, hamiltonian_error(task, formula.steps, share), windows)
    except OverflowError:  # fsum of coefficients so large that their sum overflows
        bound = math.inf
    return bound, words


def _placed_error(formula, each):
    # fsum of nonnegative doubles is correctly rounded, to within U; 8 U also covers the rounding of this sum's
    # share in the two operations below, each at most U of it (that of the bound and the words is covered as in
    # a formula without blocks, by ROUNDING and word_slack).
    return math.fsum(each[b] for p in formula.placements for b, _, _ in p) * (1 + 8 * U)


def certify(formula, task):
    """{"formula_bound", "word_error", "certified_error", "work"} for a formula that passed structure()."""
    if isinstance(formula, Segmented):
        return _certify_segments(formula, task)
    work = _Work(task["max_work"])
    if formula.has_blocks():
        import local_blocks
        for blk in formula.blocks:  # all counted before any is computed, and before the bound
            work.add(local_blocks.block_cost(blk))
    bound, words = _segment_bound(formula, task, hamiltonian(task), 1.0 / formula.steps, 1.0, work,
                                  patch_windows(task))
    blocks = 0.0
    if formula.has_blocks():
        each = local_blocks.block_errors(formula.blocks)
        blocks = _placed_error(formula, each)
    certified_error = formula.steps * (bound + words + blocks)
    if not math.isfinite(certified_error):  # an overflow, possibly as inf - inf
        bound = certified_error = math.inf
    out = {"formula_bound": formula.steps * bound, "word_error": formula.steps * words,
           "certified_error": certified_error, "work": work.done}
    if formula.has_blocks():
        out["block_error"] = formula.steps * blocks
        out["largest_block_error"] = max(each)
    return out


def _certify_segments(formula, task):
    """certify() for a "synthesis-formula 3" entry: the sum over its segments of what certify() gives each.

    Segment j, with share s_j and r_j steps, is bounded as a formula of its own for e^{-i H t s_j}: its step's
    target is H t s_j / r_j, the double nearest to s_j / r_j (Fraction division is exact and its float correctly
    rounded) scaling H t as 1 / r does for one segment, so one segment of share 1 gives what certify() gives the
    same formula. The work of every segment counts against the one max_work of the task, and each block's dense
    check counts once. The sum of the segments' figures, each an upper bound, is a correctly rounded fsum of
    non-negative doubles, so one ulp up bounds their exact sum; the module's docstring has the proof.
    """
    work = _Work(task["max_work"])
    if formula.has_blocks():
        import local_blocks
        for blk in formula.blocks:  # all counted before any is computed, and before the bound
            work.add(local_blocks.block_cost(blk))
    H, windows = hamiltonian(task), patch_windows(task)
    parts = [(seg, *_segment_bound(seg, task, H, float(share / seg.steps), float(share), work, windows))
             for share, seg in formula.segments]
    each = local_blocks.block_errors(formula.blocks) if formula.has_blocks() else None
    rows = [(seg.steps * (bound + words + blocks), seg.steps * bound, seg.steps * words, seg.steps * blocks)
            for seg, bound, words, blocks in ((seg, b, w, 0.0 if each is None else _placed_error(seg, each))
                                              for seg, b, w in parts)]

    def total(k):
        try:
            v = math.fsum(r[k] for r in rows)
        except (OverflowError, ValueError):  # an intermediate overflow, or inf - inf
            return math.inf
        return math.nextafter(v, math.inf) if len(rows) > 1 and math.isfinite(v) else v
    certified_error, bound = total(0), total(1)
    if not math.isfinite(certified_error):  # an overflow, possibly as inf - inf
        bound = certified_error = math.inf
    out = {"formula_bound": bound, "word_error": total(2), "certified_error": certified_error, "work": work.done}
    if formula.has_blocks():
        out["block_error"] = total(3)
        out["largest_block_error"] = max(each)
    return out
