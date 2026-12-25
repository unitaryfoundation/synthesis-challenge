---
title: "Splitting weights fitted once for a chain family, at the present times"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/285 asks whether the weights of one product formula, fitted once for a whole chain family and then frozen, can lower the T-count at both scored sizes at the present times. On these families the leaders use whole steps of a textbook formula, and rounding to whole steps decides much of the ranking (`fieldnotes/2026-12-24-v03-longer-time-pilot.md`).

## Criteria, committed before any fit or measurement

Known by then: the issue, the family frontiers, and the ramps of O4 and BM4 in `spikes/high_precision.py`. No error of a fitted formula had been computed.

**Shape.** A symmetric formula given by a palindromic list of R ramps, R even, run as one step over the member's whole time, on the groups the leaders use: bond blocks on Heisenberg, and on Hubbard the even hopping, odd hopping and on-site groups with the smallest in the middle (`spikes/paired_rotations.py`). Every weight is free apart from the ramps adding up to 1; no order condition is imposed. Fits start from whole steps of O4, BM4, Y6 and BM6 with at most R ramps, padded in the middle with passes of length zero. R runs over 16 to 30.

**Training sets, never a scored member.**

- Heisenberg: 16 fields at 8 qubits and 8 at 10, drawn uniform in [-1, 1] as the family's are, from seeds that are not the suite's.
- Hubbard: U = 1, 1.5, 2.5 and 3 at 8 and 10 qubits. The scored U = 2 is left out.

A held-out set, used for neither the fit nor any choice, checks transfer: 16 more fields at 8 qubits and 8 at 10 for Heisenberg, U = 1.75 and 2.25 for Hubbard.

**Fit.** Minimise the largest exact error over the training set, at the family's time, with the verifier's phase-invariant spectral norm. A 10-qubit Heisenberg error costs about 40 times an 8-qubit one, so the Heisenberg fits that include 10-qubit draws start only from the best 8-qubit fit of the same R and from the textbook start with the lowest 10-qubit training error.

**Choice of R, on training data alone.** For each R, the T-count of the worst training member is estimated with the model of `spikes/long_time.py`, from that member's exact error. The fit with the lowest estimate wins, provided its worst training error is at most 0.9 of the 0.98e-3 the tuner allows. Two variants are fixed now:

- **A, one formula for the family:** one R and one set of weights, fitted on both sizes at once and used by every member. This is what the issue asks. Its R is the one with the lowest sum of the two sizes' estimates.
- **B, one formula per scored size:** fitted on the training draws of that size alone. The 8-qubit formula also serves the unscored 4- and 6-qubit members. It is still not fitted per member.

The weights are then written to a file and committed before any scored member is evaluated.

**Build.** The circuits of `spikes/paired_rotations.py` with the frozen formula in place of O4 or BM4, tuned by the same tuner the leaders used (`baselines.tune_suzuki`): only the number of steps and one precision per member come from that member's own error. Every figure below is from the verifier's receipt (`cli/synth.py new ... --dry-run`).

**The result is a go if A or B meets all of these.** The note says which.

- **G1, valid:** every member of the family, unscored ones included, passes the verifier within its caps.
- **G2, T-count:** at both scored sizes, the family figure (the worst member of that size) is at most 95% of the lowest T-count on the family frontier at that size today, the significance bar of `suite/suite.json`. That is at most 9,380 at 8 qubits and 12,154 at 10 on Heisenberg, and 6,437 and 12,405 on Hubbard.
- **G3, T-depth:** at each scored size, the T-depth is at most 5% above that of the entry that leads the T-count there.

A gain under 5% at both sizes, or a gain at one size only, is a no-go for this question. It is still recorded, since a record that is not significant is still a record. The errors on the held-out set are reported, but do not decide.

**Training regime.** `SUBMIT.md` lists fitted splitting coefficients under `instance_specific`, and weights fitted only on instances that are not scored are a case it does not address. An entry built this way would declare `instance_specific` until a maintainer decides.

## What changed after the criteria, and why

Every change below was made on training data alone, before the fit it affects was frozen. Each frozen fit is in `spikes/family_fit_weights.json`, committed before any scored member was evaluated with it; the commit history of this pull request shows the order.

- **Optimiser.** The criteria name none. The fit minimises s subject to log(error / limit) ≤ s for every draw, with SLSQP and exact gradients: an eigenphase θ of e^{iHt} E_S ... E_1, with E_j = exp(-i x_j H_j), moves by -⟨w|H_j|w⟩ dx_j, where w = E_(j-1) ... E_1 v and v is its eigenvector. The gradient matches finite differences to 1e-6. SLSQP runs inside a box around the current point, since without one it can leave for a region where every error is near 2 and the gradient vanishes. The box was made adaptive (doubling after a gain, shrinking fourfold after a round without one) after the Heisenberg 8-qubit fit was frozen. The Hubbard 8-qubit fit was then run again from scratch; the Heisenberg one was not.
- **One more start:** the best fit with two ramps fewer, padded with two passes of length zero, so a larger R never does worse. It was added when the Heisenberg 8-qubit fit at R = 18 came out worse than at R = 16. It gave the chosen Hubbard fits.
- **Pruning.** An R whose estimate at no formula error at all exceeds the estimate of a fit already eligible is not fitted. The estimate grows with the error, so this cannot change the choice.
- **Fewer fits with 10-qubit draws.** On a shared machine each locked job waited up to an hour, and a 10-qubit Heisenberg error takes about a second. So a fit with 10-qubit draws skips an R where the 8-qubit fit fails, over the limit itself, starts only from the textbook start with the lowest 10-qubit training error, the fit with two ramps fewer and, on Heisenberg, the 8-qubit fit, and stops after 150 evaluations (Heisenberg) or 400 (Hubbard) instead of 600. The criteria had set the first two rules for Heisenberg only. The skip assumed that 10-qubit errors are the larger. That held on Hubbard (2.49 against 0.93 of the limit at R = 20) but not on Heisenberg, where the 10-qubit training draws came out slightly below the 8-qubit ones (0.42 against 0.50 at R = 20). So on Heisenberg, R = 16 and 18 were never fitted at 10 qubits. A pass there could only lower the 10-qubit figures below those reported here.

## Correcting the suggestion of unequal steps

`fieldnotes/2026-12-24-v03-longer-time-pilot.md` ends by suggesting "steps of unequal length, or fitted weights" as a finer choice than whole steps. The first half of that does not hold, and the second is what this note measured.

- **Unequal steps of one formula never help.** For k steps of one symmetric formula of order p, with lengths s_i t that add up to t, the leading error is the same operator times the sum of (s_i t)^(p+1). That sum is smallest when the steps are equal, and the number of exponentials does not change. The quick test reported in issue 285 found the same with exact errors: unequal steps of S4, O4, BM4 or BM6, in symmetric sequences of 3 to 5 steps, never beat equal ones on the three scored 8-qubit Heisenberg fields or on 8-qubit Hubbard.
- **Mixing two formulas falls between whole steps, but gains little.** The same test found about 1% on Heisenberg, less than the T-count estimate resolves, and nothing on Hubbard.
- **Fitting the weights is what falls between whole steps and gains.** A symmetric sequence of steps, equal or not, of one formula or two, is one point of the space fitted here: a palindromic list of ramps. The fit is local, so it is not sure to find a better point, but on these families it found much better ones: see the next section.
