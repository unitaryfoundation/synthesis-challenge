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
   bounded by commutators too (Childs et al., arXiv:1912.08854). Every norm is
   the sum of the absolute Pauli coefficients, which bounds the spectral norm
   and needs no matrix. A term missing from the formula stays in F(0) - H t/r,
   so a wrong formula simply gets a large bound.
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

Stdlib only.
"""

import math
import re

import mixtures

MAGIC = "synthesis-formula 1"
KIND = "formula"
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

_R = math.sqrt(0.5)
_W = complex(_R, _R)
_GATE = {
    "H": ((_R, _R), (_R, -_R)), "S": ((1, 0), (0, 1j)), "s": ((1, 0), (0, -1j)),
    "X": ((0, 1), (1, 0)), "Y": ((0, -1j), (1j, 0)), "Z": ((1, 0), (0, -1)),
    "T": ((1, 0), (0, _W)), "t": ((1, 0), (0, _W.conjugate())),
}


class Formula:
    """One parsed entry: steps, order, and factors of (x, z, coefficient, word)."""

    def __init__(self, steps, order, factors):
        self.steps, self.order, self.factors = steps, order, factors

    def terms(self):
        return sum(len(f) for f in self.factors)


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


def dumps(task_id, formula):
    lines = [MAGIC, f"task {task_id}", f"steps {formula.steps}", f"order {formula.order}"]
    for factor in formula.factors:
        lines.append("factor")
        lines += [f"{string_text(x, z)} {c!r} {word_text(word)}" for x, z, c, word in factor]
    return "\n".join(lines) + "\n"


def parse(text, what):
    """Parse the text of a formula file, accepting only its one spelling. Raises ValueError."""
    lines = text[:-1].split("\n")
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


def formula_bound(factors, H, order, work, H_error=0.0):
    """Upper bound on |e^{-iB_K} ... e^{-iB_1} - e^{-iH}| from operators {(x, z): coefficient}.

    H_error bounds the summed error of H's coefficients, when H is itself rounded.
    """
    rows, errors = _expansion(factors, H, order, work, H_error)
    return math.fsum((c + SAFETY * e) / (m + 1) for m, (c, e) in enumerate(zip(rows, errors))) * (1.0 + ROUNDING)


def formula_rows(factors, H, order, work):
    """The bound's terms c_0 .. c_order. With every factor and H scaled by s, term m scales as s^(m+1).

    They leave out the rounding allowance, which does not scale so, and are meant for tuning a formula; only
    formula_bound is a bound.
    """
    return _expansion(factors, H, order, work, 0.0)[0]


def _expansion(factors, H, order, work, H_error):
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
    return [_norm(x or {}) for x in X] + [math.fsum(rest)], E + [rest_error]


def hamiltonian(task):
    """The task's Hamiltonian times t, without its identity term, as {(x, z): coefficient}."""
    H = {}
    for pauli, c in task["terms"]:
        x = sum(1 << q for q, ch in enumerate(pauli) if ch in "XY")
        z = sum(1 << q for q, ch in enumerate(pauli) if ch in "ZY")
        if x | z:
            H[(x, z)] = H.get((x, z), 0.0) + c * task["t"]
    return H


def structure(formula, task):
    """Refuse what the task does not allow, before any work. Raises ValueError."""
    n = task["target_qubits"]
    if not task.get("mixtures") and has_mixtures(formula):
        raise ValueError(f"{task['id']} does not admit mixtures: a term holds one word, and mixtures are accepted only "
                         "on the tasks marked for them")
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


def resources(formula, n_qubits):
    """The ranked figures. They depend on the words and the layout only, never on the bound."""
    t_step = depth_step = 0
    mean_t = []
    for factor in formula.factors:
        last, layers = {}, []
        for x, z, _, word in factor:
            mixed = isinstance(word, mixtures.Mixture)
            t = word.max_t if mixed else word.count("T") + word.count("t")
            mean_t.append(word.mean_t() if mixed else t)
            t_step += t
            qubits = [q for q in range((x | z).bit_length()) if (x | z) >> q & 1]
            layer = 1 + max((last.get(q, -1) for q in qubits), default=-1)
            for q in qubits:
                last[q] = layer
            if layer == len(layers):
                layers.append(0)
            layers[layer] = max(layers[layer], t)
        depth_step += sum(layers)
    t_count = formula.steps * t_step
    out = {
        "t_count": t_count, "t_depth": formula.steps * depth_step, "ancillas": 0,
        "logical_qubits": n_qubits, "steps": formula.steps, "factors": len(formula.factors),
        "rotations": formula.steps * formula.terms(), "total_gates": formula.steps * formula.terms(),
        "toffoli_equivalents": t_count / 4, "logical_spacetime_volume": n_qubits * t_count / 4,
    }
    if has_mixtures(formula):
        # Reported, never ranked: the T-count of a draw on average, below the most any draw can have.
        out["mixture_terms"] = sum(isinstance(w, mixtures.Mixture) for f in formula.factors for _, _, _, w in f)
        out["mean_t_count"] = formula.steps * math.fsum(mean_t)
    return out


def hamiltonian_error(task, steps):
    """A bound on the summed error of the coefficients of {k: c / steps for k, c in hamiltonian(task).items()}.

    A coefficient is c t rounded, summed with any other term on the same string, and multiplied by the rounded
    1 / steps: at most len(terms) + 3 roundings, each relative to at most the sum of the |c t| / steps.
    """
    return (len(task["terms"]) + 3) * U * math.fsum(abs(c * task["t"]) for _, c in task["terms"]) / steps


def certify(formula, task):
    """{"formula_bound", "word_error", "certified_error", "work"} for a formula that passed structure()."""
    work = _Work(task["max_work"])
    scale = 1.0 / formula.steps
    H = {k: c * scale for k, c in hamiltonian(task).items()}
    factors = [{(x, z): c for x, z, c, _ in f} for f in formula.factors]
    words = math.fsum(term_error(word, c) for f in formula.factors for _, _, c, word in f)
    try:
        bound = formula_bound(factors, H, formula.order, work, hamiltonian_error(task, formula.steps))
    except OverflowError:  # fsum of coefficients so large that their sum overflows
        bound = math.inf
    certified_error = formula.steps * (bound + words)
    if not math.isfinite(certified_error):  # an overflow, possibly as inf - inf
        bound = certified_error = math.inf
    return {"formula_bound": formula.steps * bound, "word_error": formula.steps * words,
            "certified_error": certified_error, "work": work.done}
