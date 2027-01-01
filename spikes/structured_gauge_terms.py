"""Prototype helpers for structured diagonal-controlled X-string terms (issue #468).

Moved out of `verify/certified.py` until an SU(2) gauge-theory pilot task is wired into the verifier.
Not trusted verifier code.
"""

import math


class DiagonalControlledX:
    """A projector/diagonal-controlled Pauli X-string: c * D(Z_ctrl) * X_loop (issue #468).

    In j_max = 1/2 3+1D SU(2) hyperhoneycomb gauge theory, a 10- or 12-link plaquette operator is a single
    operator of this form that would otherwise expand into 2^9 to 2^11 raw Pauli strings. Keeping it structured
    lets commutator bounds run in O(1) per operator pair instead of O(4^k).
    """

    __slots__ = ("coeff", "x_mask", "ctrl_mask", "diag_fn", "max_abs_diag")

    def __init__(self, coeff, x_mask, ctrl_mask, diag_fn=None, max_abs_diag=1.0):
        if x_mask & ctrl_mask:
            raise ValueError("x_mask and ctrl_mask must be disjoint for a Hermitian DiagonalControlledX term")
        if max_abs_diag < 0:
            raise ValueError("max_abs_diag must be non-negative")
        self.coeff = float(coeff)
        self.x_mask = int(x_mask)
        self.ctrl_mask = int(ctrl_mask)
        self.diag_fn = diag_fn
        self.max_abs_diag = float(max_abs_diag)

    @property
    def support(self):
        return self.x_mask | self.ctrl_mask

    def commutes_structurally(self, other):
        """True when neither X-string flips any control qubit of the other (guarantees [self, other] == 0)."""
        return (self.x_mask & other.ctrl_mask) == 0 and (other.x_mask & self.ctrl_mask) == 0

    def norm_bound(self):
        """Proven upper bound on ||self||_2 = |c| * max |D|."""
        return abs(self.coeff) * self.max_abs_diag


def structured_commutator_bound(a, b, work=None):
    """Proven upper bound on ||[a, b]||_2 for two DiagonalControlledX operators.

    Returns 0.0 identically when neither X-string touches the other's control support.
    Otherwise returns the O(1) submultiplicative bound 2 * ||a||_2 * ||b||_2 (avoiding the 2^(2k) Pauli expansion).
    If `work` is provided, charges 1 unit of work for the structured pair check.
    """
    if work is not None:
        work.add(1)
    if a.commutes_structurally(b):
        return 0.0
    return 2.0 * a.norm_bound() * b.norm_bound()


def structured_first_order_bound(terms, work=None):
    """Upper bound on sum_{i < j} ||[terms[i], terms[j]]||_2 for a list of DiagonalControlledX terms."""
    total = []
    n = len(terms)
    for i in range(n):
        ti = terms[i]
        for j in range(i + 1, n):
            val = structured_commutator_bound(ti, terms[j], work=work)
            if val:
                total.append(val)
    return math.fsum(total)
