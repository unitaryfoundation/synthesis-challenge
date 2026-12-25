"""One fixed sample of a randomised product formula: qDRIFT, or a stochastically sparsified formula.

A random compiler's guarantee is for the average over its samples, a channel. The verifier checks one unitary, so an
entry is one sample, and only that sample's own error counts: it is larger than the average's, and falls more slowly
with the number of samples. Record the seed, with the other arguments, in the entry's notes, so the sample can be drawn
again. Every draw is one call of `random.Random(seed).random()`, whose sequence for a seed Python promises to keep
across versions; the library's other samplers carry no such promise.

    qdrift       Campbell, "A random compiler for fast Hamiltonian simulation", arXiv:1811.08017
    sparsified   after Ouyang, White and Campbell, "Compilation by stochastic Hamiltonian sparsification",
                 arXiv:1910.06255: each step drops small terms at random and rescales the kept ones, so the sampled
                 Hamiltonian is H on average; large terms are always kept, so the formula is only partly random

Both return the factors of formulas.product. The conserved single-qubit terms are left out of the sample, since
formulas.opening applies them once and exactly. A sample of one string at a time is packed into commuting runs, so that
neighbouring samples share a diagonalising Clifford and run in parallel; packing changes no operator.
"""

import bisect
import itertools
import math
import random

import baselines as b

from . import formulas
from . import groups as grouping


def sampled_terms(task):
    """The terms a sample draws from: every term but the identity and the conserved single-qubit terms."""
    once, _ = grouping.partition(task)
    done = {p for p, _ in once}
    return [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done]


def pack(samples):
    """Runs of neighbouring samples that commute, in order: [[(string, coefficient), ...], ...].

    A sample joins the current run when it commutes with every string in it; equal strings are added up. The product of
    a run is then exp(-i sum), exactly the product of its samples in their order.
    """
    runs = []
    for p, c in samples:
        if runs and all(b._commute(p, q) for q, _ in runs[-1]):
            run = runs[-1]
            for k, (q, x) in enumerate(run):
                if q == p:
                    run[k] = (q, x + c)
                    break
            else:
                run.append((p, c))
        else:
            runs.append([(p, c)])
    return runs


def qdrift(task, samples, seed):
    """The factors of one qDRIFT sample: `samples` strings, string j drawn with probability |c_j| / lambda.

    Each is applied for the same time, sign(c_j) lambda t / samples, so every rotation has the same size, which suits the
    paired and Hamming-weight layers and lets a synthesizer reuse one word. lambda is the sum of |c_j| over sampled_terms.
    t is the task's: formulas.opening applies the conserved terms, and a controlled task's identity phase, for task["t"],
    so for another time change the task.
    """
    terms = sampled_terms(task)
    t = float(task["t"])
    lam = math.fsum(abs(c) for _, c in terms)
    tau = lam * t / samples
    rng, edges = random.Random(seed), list(itertools.accumulate(abs(c) for _, c in terms))
    drawn = [min(bisect.bisect_right(edges, rng.random() * edges[-1]), len(terms) - 1) for _ in range(samples)]
    return [(run, 1.0) for run in pack([(terms[j][0], math.copysign(tau, terms[j][1])) for j in drawn])]


def sparsify(terms, threshold, rng):
    """One sample of H: a term with |c| >= threshold is kept; a smaller one with probability |c| / threshold, then with
    coefficient sign(c) threshold. Each term's expected coefficient is c, so the sample is H on average."""
    kept = []
    for p, c in terms:
        if abs(c) >= threshold:
            kept.append((p, c))
        elif rng.random() < abs(c) / threshold:
            kept.append((p, math.copysign(threshold, c)))
    return kept


def sparsified(task, *, formula, steps, threshold, seed):
    """The factors of `steps` steps of `formula`, each over its own sparsified sample of H, in greedy groups.

    `threshold` = 0 keeps every term in every step: the deterministic formula. A threshold above the largest |c| makes
    every step a random sample of the whole Hamiltonian. t is the task's, as in qdrift.
    """
    terms, rng, t = sampled_terms(task), random.Random(seed), float(task["t"])
    factors = []
    for _ in range(steps):
        groups = grouping.commuting_groups(sparsify(terms, threshold, rng))
        for k, dt in formulas.schedule(len(groups), t / steps, 1, formula) if groups else []:
            if factors and factors[-1][0] == groups[k]:  # the same group ends one step and starts the next
                factors[-1] = (groups[k], factors[-1][1] + dt)
            else:
                factors.append((groups[k], dt))
    return factors
