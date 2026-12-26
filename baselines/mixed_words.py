"""Mixtures of gridsynth words for one Z rotation, the construction of fieldnotes/2026-12-26-mixed-words-pilot.md.

For a target W = Rz(phi) and a budget, the candidates are gridsynth words (pygridsynth, through baselines.GridSynth)
for Rz(phi + o eta) at a few precisions eta and offsets o in {-1, 0, 1}, the words for phi -+ pi/4 completed by T or
T^dag, the same words conjugated by S, Z and S^dag (which turns a word's error about the z axis at no T cost), and,
for a small angle, the identity and Z, S, S^dag. A linear program chooses the probabilities: the mean's traceless
part relative to W is zero, so the polar factor of the mean is W itself, and delta (verify/mixtures.py) is the least
among words of at most a given T-count. The T-count cap rises until delta + slack meets the budget. Probabilities
are rounded to counts over 2^40 and reduced (mixtures.from_pairs), and delta is then computed on the rounded counts
by the verifier's own code, so the budget is met as the verifier will check it.

Words come from pygridsynth and the linear program from scipy's HiGHS, both deterministic, so a recipe rebuilds the
same mixture byte for byte on the same versions.
"""

import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(HERE.parent / "verify"))
import mixtures  # noqa: E402

DEN = 2 ** 40  # counts before reduction: probabilities n / 2^40, exact as doubles
ETA_FACTORS = (2.0, 1.4, 1.0, 0.7)  # candidate precisions, times sqrt(budget)
MORE_FACTORS = (0.5, 0.35)  # added when the first set finds no mixture within the budget
LETTER = {"H": "H", "S": "S", "Sdg": "s", "X": "X", "Y": "Y", "Z": "Z", "T": "T", "Tdg": "t"}
GENERATOR = {"den": DEN, "eta_factors": list(ETA_FACTORS), "more_factors": list(MORE_FACTORS), "offsets": [-1, 0, 1]}


def rz(phi):
    """Rz(phi) = diag(e^{-i phi / 2}, e^{i phi / 2}) as four complex numbers."""
    return (complex(math.cos(phi / 2), -math.sin(phi / 2)), 0j, 0j, complex(math.cos(phi / 2), math.sin(phi / 2)))


def _word(synth, phi, eta):
    return "".join(LETTER[g] for g in synth.synthesize_rz(phi, eta))


def conjugates(word):
    """The word conjugated by I, S, Z and S^dag, in time order: the same rotation, its error turned about z."""
    return [word, "s" + word + "S", "Z" + word + "Z", "S" + word + "s"]


def candidates(synth, phi, etas):
    out = set()
    for eta in etas:
        for o in (-1.0, 0.0, 1.0):
            out.update(conjugates(_word(synth, phi + o * eta, eta)))
        out.update(conjugates(_word(synth, phi - math.pi / 4, eta) + "T"))
        out.update(conjugates(_word(synth, phi + math.pi / 4, eta) + "t"))
    if abs(math.remainder(phi, 2 * math.pi)) < 4 * max(etas):
        out.update(["", "Z", "S", "s"])
    return sorted(out, key=lambda w: (mixtures.t_count(w), len(w), w))


def _su2(W, word):
    """(1 - c, s) with W^dag M = e^{ia} (c I - i s . sigma), c >= 0, from the aligned word."""
    w0, w1, w2, w3 = W
    a, b, c, d = mixtures.aligned(W, mixtures.matrix(word))
    # A = W^dag M
    A00 = w0.conjugate() * a + w2.conjugate() * c
    A01 = w0.conjugate() * b + w2.conjugate() * d
    A10 = w1.conjugate() * a + w3.conjugate() * c
    A11 = w1.conjugate() * b + w3.conjugate() * d
    s = np.array([-0.5 * (A01 + A10).imag, 0.5 * (A10 - A01).real, 0.5 * (A11 - A00).imag])
    q = float(s @ s)
    return q / (1 + math.sqrt(max(0.0, 1 - q))), s


def _solve(W, words, rows, cap):
    from scipy.optimize import linprog
    use = [i for i, w in enumerate(words) if mixtures.t_count(w) <= cap]
    if len(use) < 2:
        return None
    S = np.array([rows[i][1] for i in use]).T
    cost = np.array([2 * rows[i][0] for i in use])
    scale = 1.0 / max(1e-300, float(np.max(np.abs(S))))
    A = np.vstack([S * scale, np.ones(len(use))])
    r = linprog(cost / max(float(cost.max()), 1e-300), A_eq=A, b_eq=np.array([0.0, 0.0, 0.0, 1.0]), bounds=(0, None),
                method="highs")
    if r.status != 0:
        return None
    p = np.maximum(r.x, 0)
    keep = [k for k in range(len(use)) if p[k] > 1e-12]
    if len(keep) < 2:
        return None
    n = [int(round(p[k] / p[keep].sum() * DEN)) for k in keep]
    n[int(np.argmax(n))] += DEN - sum(n)
    pairs = [(x, words[use[k]]) for x, k in zip(n, keep) if x > 0]
    if len(pairs) < 2:
        return None
    return mixtures.from_pairs(pairs)


def _cheapest(W, words, budget):
    rows = [_su2(W, w) for w in words]
    for cap in sorted({mixtures.t_count(w) for w in words}):
        mix = _solve(W, words, rows, cap)
        if mix is not None and mixtures.delta(W, mix) + mixtures.slack(mix) <= budget:
            return mix
    return None


def rotation_mixture(synth, phi, budget):
    """The cheapest mixture found for Rz(phi) with delta + slack <= budget, or None."""
    W, root = rz(phi), math.sqrt(budget)
    words = candidates(synth, phi, [root * f for f in ETA_FACTORS])
    mix = _cheapest(W, words, budget)
    if mix is None:
        more = candidates(synth, phi, [root * f for f in MORE_FACTORS])
        mix = _cheapest(W, sorted(set(words) | set(more), key=lambda w: (mixtures.t_count(w), len(w), w)), budget)
    return mix
