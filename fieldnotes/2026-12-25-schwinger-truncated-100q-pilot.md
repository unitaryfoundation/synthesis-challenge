---
title: "Pilot: a 100-qubit Schwinger model with truncated electric interactions under the certified bound (draft)"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/310: does a 100-qubit staggered Schwinger model, with the electric interaction truncated beyond λ̄ = 1 spatial sites as in Farrell, Illa, Ciavarella et al. (arXiv:2401.08044), fit the bound of `verify/certified.py` within the caps of the existing 100-qubit tasks for a fourth-order formula, and does a baseline pass?

## Go/no-go criteria, fixed before any measurement

This section is committed on its own, before the paper's Hamiltonian is built and before anything is computed. Known by then: the text of issue 310, `fieldnotes/2026-12-24-relevance-and-scale.md` (the untruncated model at 100 qubits has 5,148 terms and is over the work cap), `fieldnotes/2026-12-24-patch-norm-bound-pilot.md` (expansion order 4 is much cheaper than 5 or 6) and the five committed entries of the two 100-qubit chains.

- **C1, the instance.** The Hamiltonian, m, g, the truncation and the boundary are taken from the paper, each with where it is stated. Whatever the paper leaves open, or whatever is changed to fit 100 qubits (the paper uses 112), is named. This is a condition on the build, not a go/no-go by itself.
- **C2, the bound fits.** For a fourth-order Suzuki formula over commuting groups of the truncated Hamiltonian on 100 qubits (50 spatial sites, Jordan-Wigner), with at least one grouping, the bound takes at most 30,000,000 units of work, half of the 60,000,000-unit cap, at some expansion order from 4 to 6, and the Hamiltonian has at most 20,000 terms.
- **C3, a baseline passes.** `baselines.tune_certified`, at an expansion order that meets C2, gives a formula that passes `certified.structure()` and `certified.certify()` with a certified error of at most 0.98 epsilon, every rotation a real gridsynth word.
- **The time.** By the convention of the two 100-qubit tasks, the evolution time of the 10-qubit member of the same family: t = pi / (lambda_max - lambda_min) of the truncated Hamiltonian on 10 qubits (5 spatial sites) with the same parameters, over the full space, rounded to two significant figures, as `spectral_rule_time` in `suite/generate/build_suite.py` does. epsilon = 0.001.

**Verdict rule.** Go if C2 and C3 hold with the instance of C1. No-go otherwise.

**Does it rank something the chains do not?** Judged separately, and it qualifies a go without reversing it. The levers an entry has under the formula format are the grouping, the order of the groups (which one is in the middle), the formula (Suzuki, BM4 or another splitting), the steps and the precision of each word. For each, the effect measured here is compared with the same measurement on the two 100-qubit chains, from their committed baselines or measured the same way:

- **M1, formula.** The T-count of the tuned BM4 baseline over that of the tuned fourth-order Suzuki baseline.
- **M2, grouping.** The T-count of the best tuned fourth-order Suzuki baseline over the worst, across the groupings that commute (for instance by Pauli letter, or even and odd hops with the diagonal part as one group).
- **M3, words.** The number of distinct rotation angles in one step of the Suzuki baseline, which decides whether a per-rotation choice of precision has anything to work on.

If none of M1 to M3 differs from both chains by more than 20%, the note says that the task ranks formula choice as the chains do, and its case rests on the physics it adds.

## Status

Draft: criteria only. Measurements follow in later commits.
