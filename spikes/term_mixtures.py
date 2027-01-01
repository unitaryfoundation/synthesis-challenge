"""Prototype helpers for sub-circuit/term mixtures (issue #465).

Moved out of `verify/mixtures.py` until a pilot task format admits term mixtures and `verify/verify.py` parses them.
Not trusted verifier code.
"""

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "verify") not in sys.path:
    sys.path.insert(0, str(ROOT / "verify"))

from mixtures import MAX_ELEMENTS, MAX_TOTAL, norm  # noqa: E402


class TermMixture(tuple):
    """A finite mixture of arbitrary unitaries / sub-circuits: ((count, item), ...) with canonical integer weights.

    Extends the single-qubit word `Mixture` to term / sub-circuit slots (e.g. partially randomized product formulas
    and qDRIFT tails, issue #465). Counts are positive integers reduced by their gcd, summing to at most MAX_TOTAL.
    """

    __slots__ = ()

    @property
    def total(self):
        return sum(n for n, _ in self)

    @property
    def probabilities(self):
        tot = self.total
        return tuple(n / tot for n, _ in self)

    @classmethod
    def from_pairs(cls, pairs):
        if not isinstance(pairs, (list, tuple)) or not 2 <= len(pairs) <= MAX_ELEMENTS:
            raise ValueError(f"a term mixture is a list of 2 to {MAX_ELEMENTS} [count, item] pairs")
        out = []
        for p in pairs:
            if not isinstance(p, (list, tuple)) or len(p) != 2:
                raise ValueError("each element of a term mixture is a [count, item] pair")
            n, item = p
            if not isinstance(n, int) or isinstance(n, bool) or n < 1:
                raise ValueError("a term mixture's counts are positive integers")
            out.append((n, item))
        g = 0
        for n, _ in out:
            g = math.gcd(g, n)
        out = tuple((n // g, item) for n, item in out)
        if sum(n for n, _ in out) > MAX_TOTAL:
            raise ValueError("a term mixture's counts sum to at most 2^53")
        return cls(out)


def term_mixture_components(target_error_fn, mixture, norm_fn=None):
    """Compute (bias, second_moment, bound) for a TermMixture against a target unitary.

    For each element (n_j, item_j) with probability p_j = n_j / N, `target_error_fn(item_j)` returns the
    error matrix E_j = U_j - W (as a flat/nested sequence of complex numbers or an array supporting + and *).
    `norm_fn(M)` returns the spectral norm ||M||_2 (defaults to `norm(*M)` for 2x2 flat 4-tuples).

    By the Hastings/Campbell mixing lemma + Hoelder's inequality:
        0.5 * ||Phi - W||_diamond <= ||sum_j p_j E_j||_2 + 0.5 * sum_j p_j ||E_j||_2^2.
    """
    if norm_fn is None:
        norm_fn = lambda m: norm(*m)
    tot = mixture.total
    mean = None
    squares = []
    for n, item in mixture:
        p = n / tot
        e = target_error_fn(item)
        if mean is None:
            mean = [p * x for x in e] if isinstance(e, (list, tuple)) else p * e
        else:
            if isinstance(e, (list, tuple)):
                mean = [m + p * x for m, x in zip(mean, e)]
            else:
                mean = mean + p * e
        en = float(norm_fn(e))
        squares.append(p * en * en)
    bias = float(norm_fn(mean))
    second = math.fsum(squares)
    return bias, second, bias + 0.5 * second


def sequence_diamond_bound(base_error, slot_bounds):
    """Subadditivity bound for a sequence of independent mixture slots atop a base error `base_error`.

    Returns d + sum_m delta_m, where each delta_m = b_m + 0.5 * a_{2,m} is the slot bound from
    `term_mixture_components` or `delta`.
    """
    if base_error < 0:
        raise ValueError("base_error must be non-negative")
    return float(base_error) + math.fsum(float(x) for x in slot_bounds)
