"""Mixtures of Clifford+T words, for the tasks that admit mixed-unitary synthesis ("mixtures": true).

A mixture stands for one single-qubit operation. Each time it runs, one of its words is drawn, word j with
probability n_j / N where N is the sum of the counts, afresh and independently of every other draw. What is checked
is the averaged channel under those draws, never one draw: a circuit or formula holding mixtures has no guarantee
for one fixed draw, or for a draw reused.

A mixture is written as one token, in a run of a circuit file or in place of the word of a formula term:

    {n1:word1,n2:word2,...}

with at least two and at most MAX_ELEMENTS elements. A count is a positive integer without leading zeros, and the
counts sum to at most 2^53, so that each is exact as a double. A word is a string over H S s X Y Z T t, first letter
applied first, as everywhere else, or "-" for the empty word. The words are distinct and in ascending ASCII order
(so "-" comes first), and the counts have no common factor. So one mixture has one spelling.

The bound for one mixture (the mixing lemma of Hastings, arXiv:1612.01011, and Campbell, arXiv:1612.02689; the proof
is in fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md). For any unitary W and elements U_j,
each times any phase, write E_j = U_j - W and E = sum_j p_j E_j. Then for every state rho of the qubit and a
reference, Phi(rho) - W rho W^dag = E rho W^dag + W rho E^dag + sum_j p_j E_j rho E_j^dag, and Hoelder's inequality
gives half the diamond distance between the averaged channel Phi and W at most

    delta = ||E|| + 1/2 sum_j p_j ||E_j||^2

in the spectral norm. delta computes it, each element given the phase that makes W^dag U_j special unitary with a
non-negative trace, which keeps it small; any phase would give a valid bound.

Rounding. delta is computed in doubles. The letters S s X Y Z multiply by 0, 1 and i, which is exact; H and T are
stored within U of the true gates, and each letter rounds the entries of the 2x2 product by at most 2 U times its
operands: within 8 U a letter of the exact word in all (the argument of certified.word_slack). The phase is
normalised to modulus 1 within a few U, so each computed E_j is within 8 U L + a few U of an exact E_j, with L the
element's length. The probabilities n_j / N round by U relative, and summing m terms of size at most 2 p_j rounds by
at most 2 U a term in each entry. The first term of delta can then be low by at most the largest element's error
plus 8 U m; the second, since ||E_j|| <= 2, by at most 2.05 times the largest element's error. slack adds
32 U L_max + 8 U m, above 3.05 (8 U L_max), plus WORD_SLACK for the remaining few tens of U (the phase, the norms, a
W itself rounded within an ulp of a unitary). Each norm is of a matrix of norm at most 2 and is computed within
16 U of it relative (see norm), so the norms of delta, the first and the squared ones weighted by p_j / 2, cost at
most 32 U + 64 U in all, about 1e-14, inside WORD_SLACK. It is an allowance argued as certified.word_slack argues its own, not a
machine-checked proof.

Stdlib only: the pre-commit hook imports it.
"""

import cmath
import math
import re

MAX_ELEMENTS = 64
MAX_TOTAL = 2 ** 53
WORD_SLACK = 1e-13  # as certified.WORD_SLACK: absolute, for the last few tens of U
U = 2.0 ** -53
LETTERS = "HSsXYZTt"
_ELEMENT_RE = re.compile(r"([1-9][0-9]{0,15}):([HSsXYZTt]+|-)")
# A token in a run of a circuit file, loosely: parse() decides whether it is well formed.
TOKEN_RE = re.compile(r"\{[0-9:,HSsXYZTt-]{1,1000000}\}")
RUN_TOKEN_RE = re.compile(r"[HSsXYZTt]|" + TOKEN_RE.pattern)

_R = math.sqrt(0.5)
_W8 = complex(_R, _R)
_GATE = {
    "H": ((_R, _R), (_R, -_R)), "S": ((1, 0), (0, 1j)), "s": ((1, 0), (0, -1j)),
    "X": ((0, 1), (1, 0)), "Y": ((0, -1j), (1j, 0)), "Z": ((1, 0), (0, -1)),
    "T": ((1, 0), (0, _W8)), "t": ((1, 0), (0, _W8.conjugate())),
}


def t_count(word):
    return word.count("T") + word.count("t")


class Mixture(tuple):
    """A parsed mixture: ((count, word), ...) in canonical order, with "" for the empty word."""

    __slots__ = ()

    @property
    def total(self):
        return sum(n for n, _ in self)

    @property
    def max_t(self):
        """The most T gates of any element: what a draw can cost at most."""
        return max(t_count(w) for _, w in self)

    @property
    def worst(self):
        """The element with the most T gates, the longest among those, the first in order among those."""
        return max((w for _, w in self), key=lambda w: (t_count(w), len(w)))

    @property
    def longest(self):
        return max(len(w) for _, w in self)

    @property
    def letters(self):
        """The letters of all elements: the work of checking the mixture."""
        return sum(len(w) for _, w in self)

    def mean_t(self):
        """The expected T-count of one draw, as a double. Reported, never ranked."""
        return math.fsum(n * t_count(w) for n, w in self) / self.total


def from_pairs(pairs):
    """The canonical Mixture of [(count, word), ...] in any order, or ValueError. Counts are reduced by their gcd."""
    if not isinstance(pairs, (list, tuple)) or not 2 <= len(pairs) <= MAX_ELEMENTS:
        raise ValueError(f"a mixture is a list of 2 to {MAX_ELEMENTS} [count, word] pairs")
    out = []
    for p in pairs:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError("each element of a mixture is a [count, word] pair")
        n, w = p
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise ValueError("a mixture's counts are positive integers")
        if not isinstance(w, str) or (w != "-" and any(ch not in LETTERS for ch in w)):
            raise ValueError(f"a mixture's words are over {LETTERS}, or \"-\" (or \"\") for the empty word")
        out.append((n, "" if w == "-" else w))
    g = 0
    for n, _ in out:
        g = math.gcd(g, n)
    out = sorted(((n // g, w) for n, w in out), key=lambda e: e[1])
    words = [w for _, w in out]
    if len(set(words)) != len(words):
        raise ValueError("a mixture lists each word once")
    if sum(n for n, _ in out) > MAX_TOTAL:
        raise ValueError("a mixture's counts sum to at most 2^53")
    return Mixture(out)


def dumps(mixture):
    return "{" + ",".join(f"{n}:{w or '-'}" for n, w in mixture) + "}"


def parse(token):
    """The Mixture a token spells, accepting only its one canonical spelling. Raises ValueError."""
    if not (token.startswith("{") and token.endswith("}")):
        raise ValueError(f"a mixture is written {{count:word,count:word,...}}: {token[:40]!r}")
    pairs = []
    for part in token[1:-1].split(","):
        m = _ELEMENT_RE.fullmatch(part)
        if not m:
            raise ValueError(f"a mixture's element is <count>:<word>, with a word over {LETTERS} or \"-\": "
                             f"{part[:40]!r}")
        pairs.append((int(m.group(1)), m.group(2)))
    mixture = from_pairs(pairs)
    if dumps(mixture) != token:
        raise ValueError(f"a mixture must be written {dumps(mixture)[:60]!r}: words once each, in ASCII order, "
                         "with counts that have no common factor")
    return mixture


def matrix(word):
    """The word's 2x2 matrix (a, b, c, d), row by row, the first letter applied first, as certified.word_error."""
    a, b, cc, d = 1, 0, 0, 1
    for letter in word:
        (p, q), (r, s) = _GATE[letter]
        a, b, cc, d = p * a + q * cc, p * b + q * d, r * a + s * cc, r * b + s * d
    return complex(a), complex(b), complex(cc), complex(d)


def rotation(c):
    """e^{-i c Z}, the rotation a formula term stands for."""
    return complex(math.cos(c), -math.sin(c)), 0j, 0j, complex(math.cos(c), math.sin(c))


def norm(a, b, c, d):
    """The spectral norm of the 2x2 matrix M = [[a, b], [c, d]], within 16 U of it relative, for any entries.

    M^dag M = [[p, r], [conj(r), q]] with p, q the squared norms of M's columns and r their inner product, so
    ||M||^2 = (p + q) / 2 + sqrt(((p - q) / 2)^2 + |r|^2). Every term is a sum of non-negative numbers, so nothing
    cancels: p, q and |r| are each within a few U of (p + q) / 2 <= ||M||^2 relative, and the result is within
    16 U of ||M|| relative even when the two singular values nearly coincide. (The form through the determinant,
    (f + sqrt(f^2 - 4 |det M|^2)) / 2, loses about half the digits there, which an allowance in U does not cover.)
    """
    p = abs(a) ** 2 + abs(c) ** 2
    q = abs(b) ** 2 + abs(d) ** 2
    r = abs(a.conjugate() * b + c.conjugate() * d)
    return math.sqrt(0.5 * (p + q) + math.hypot(0.5 * (p - q), r))


def aligned(W, M):
    """M times the phase of modulus 1 that makes W^dag M special unitary with a non-negative trace."""
    w0, w1, w2, w3 = W
    a, b, c, d = M
    z = cmath.sqrt((a * d - b * c) / (w0 * w3 - w1 * w2))
    z /= abs(z)
    a, b, c, d = a / z, b / z, c / z, d / z
    if (w0.conjugate() * a + w2.conjugate() * c + w1.conjugate() * b + w3.conjugate() * d).real < 0:
        a, b, c, d = -a, -b, -c, -d
    return a, b, c, d


def delta(W, mixture):
    """||sum_j p_j E_j|| + 1/2 sum_j p_j ||E_j||^2, E_j = U_j - W: half the diamond distance of the mixture to W, at most."""
    total = mixture.total
    mean = [0j, 0j, 0j, 0j]
    squares = []
    for n, word in mixture:
        e = [x - w for x, w in zip(aligned(W, matrix(word)), W)]
        p = n / total
        for i in range(4):
            mean[i] += p * e[i]
        squares.append(p * norm(*e) ** 2)
    return norm(*mean) + 0.5 * math.fsum(squares)


def slack(mixture):
    """How far delta can be below its exact value, from rounding (see the module's docstring)."""
    return WORD_SLACK + 32 * U * mixture.longest + 8 * U * len(mixture)

