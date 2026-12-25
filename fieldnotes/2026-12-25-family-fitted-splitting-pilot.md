---
title: "Splitting weights fitted once for a chain family, at the present times"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/285 asks whether the weights of one product formula, fitted once for a whole chain family and then frozen, can lower the T-count at both scored sizes at the present times. On these families the leaders use whole steps of a textbook formula, and rounding to whole steps decides much of the ranking (`fieldnotes/2026-12-24-v03-longer-time-pilot.md`).

The script is `spikes/family_fit.py`, with tests in `tests/test_family_fit.py`, and the frozen weights are in `spikes/family_fit_weights.json`. The criteria below were committed on 2026-12-24, before any fit; the measurements ran on 2026-12-25.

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

Every change below uses training draws alone, and was made before the fit it affects was frozen. Each frozen fit is in `spikes/family_fit_weights.json`, committed before any scored member was evaluated with it; the commit history of this pull request shows the order. The changes after the first bullet were made once the Heisenberg 8-qubit members had been evaluated with their fit, so that result was known; it is not an input to any rule.

- **Optimiser.** The criteria name none. The fit minimises s subject to log(error / limit) ≤ s for every draw, with SLSQP and exact gradients: an eigenphase θ of e^{iHt} E_S ... E_1, with E_j = exp(-i x_j H_j), moves by -⟨w|H_j|w⟩ dx_j, where w = E_(j-1) ... E_1 v and v is its eigenvector. The gradient matches finite differences to 1e-6. SLSQP runs inside a box around the current point, since without one it can leave for a region where every error is near 2 and the gradient vanishes. The box was made adaptive (doubling after a gain, shrinking fourfold after a round without one) after the Heisenberg 8-qubit fit was frozen. The Hubbard 8-qubit fit was then run again from scratch; the Heisenberg one was not.
- **One more start:** the best fit with two ramps fewer, padded with two passes of length zero, so a larger R never does worse. It was added when the Heisenberg 8-qubit fit at R = 18 came out worse than at R = 16. It gave the chosen Hubbard fits.
- **Pruning.** An R whose estimate at no formula error at all exceeds the estimate of a fit already eligible is not fitted. The estimate grows with the error, so this cannot change the choice.
- **Fewer fits with 10-qubit draws.** On a shared machine each locked job waited up to an hour, and a 10-qubit Heisenberg error takes about a second. So a fit with 10-qubit draws skips an R where the 8-qubit fit fails, over the limit itself, starts only from the textbook start with the lowest 10-qubit training error, the fit with two ramps fewer and, on Heisenberg, the 8-qubit fit, and stops after 150 evaluations (Heisenberg) or 400 (Hubbard) instead of 600. The criteria had set the first two rules for Heisenberg only. The skip assumed that 10-qubit errors are the larger. That held on Hubbard (2.49 against 0.93 of the limit at R = 20) but not on Heisenberg, where the 10-qubit training draws came out slightly below the 8-qubit ones (0.42 against 0.50 at R = 20). So on Heisenberg, R = 16 and 18 were never fitted at 10 qubits. Had one of them passed, the rule would have chosen it, at a lower estimated cost than the fits reported here.

## Correcting the suggestion of unequal steps

`fieldnotes/2026-12-24-v03-longer-time-pilot.md` ends by suggesting "steps of unequal length, or fitted weights" as a finer choice than whole steps. The first half of that does not hold, and the second is what this note measured.

- **Unequal steps of one formula never help.** For k steps of one symmetric formula of order p, with lengths s_i t that add up to t, the leading error is the same operator times the sum of (s_i t)^(p+1). That sum is smallest when the steps are equal, and the number of exponentials does not change. The quick test reported in issue 285 found the same with exact errors: unequal steps of S4, O4, BM4 or BM6, in symmetric sequences of 3 to 5 steps, never beat equal ones on the three scored 8-qubit Heisenberg fields or on 8-qubit Hubbard.
- **Mixing two formulas falls between whole steps, but gains little.** The same test found about 1% on Heisenberg, less than the T-count estimate resolves, and nothing on Hubbard.
- **Fitting the weights is what falls between whole steps and gains.** A symmetric sequence of steps, equal or not, of one formula or two, is one point of the space fitted here: a palindromic list of ramps. The fit is local, so it is not sure to find a better point, but on these families it found much better ones: see the next section.

## Measurements

**The fits.** Errors are exact, as fractions of epsilon = 1e-3: the worst training draw, the worst held-out draw, and each scored member, all with the frozen weights and no synthesis.

| family, fit | R | chosen from | worst training | worst held-out | scored members |
|---|---:|---|---:|---:|---|
| Heisenberg, B at 8 qubits | 20 | 2 steps of O4 | 0.50 | 0.54 | 0.26, 0.27, 0.36 |
| Heisenberg, B at 10 qubits | 20 | the 8-qubit fit | 0.42 | 0.73 | 0.37, 0.26, 0.69 |
| Heisenberg, A | 20 | the 8-qubit fit | 0.48 and 0.43 | 0.46 and 0.65 | 0.25, 0.25, 0.35; 0.40, 0.29, 0.62 |
| Hubbard, B at 8 qubits | 22 | 1 step of BM4 at R = 18, carried to 22 | 0.42 | 0.40 | 0.39 |
| Hubbard, B at 10 qubits | 26 | 2 steps of BM4, carried to 26 | 0.66 | 0.42 | 0.35 |
| Hubbard, A | 26 | 2 steps of BM4 | 0.79 and 0.79 | 0.46 and 0.48 | 0.39; 0.38 |

Where two sizes share a cell, 8 qubits come first. For scale: the Heisenberg leader's formula, 3 steps of O4 or 30 ramps, has errors of 0.19 to 0.70 on the scored members (issue 285). The fits reach the same with 20 ramps.

- **Transfer on Heisenberg is good at 8 qubits and weaker at 10.** The scored 8-qubit fields come out below the worst training draw. At 10 qubits, `10q-f3` comes out at 0.69 for B and 0.62 for A, above every training draw (0.42 and 0.43), and so does one held-out field (0.73 and 0.65). Eight draws did not reach the tail of the distribution there. Both still leave room for the rotations.
- **On Hubbard, the held-out U = 1.75 and 2.25 are close to the scored U = 2,** so they test interpolation rather than transfer.
- **Starting points matter.** At R = 20 on 8-qubit Heisenberg, the start from 2 steps of O4 reached 0.50; one step of O4 padded to R = 20 reached 1.48, and the start from R = 18 1.36. The other textbook starts did worse. The fit is local.

**The circuits.** Every figure but those of Heisenberg A is from the verifier's receipt (`cli/synth.py new ... --dry-run --json` on the local checkout at 2cf7d48; on main at 429a4ff the verifier of simulated tasks and the two family frontiers are unchanged), with no ancilla. Every member of Heisenberg B, Hubbard B and Hubbard A passes, the unscored ones included, under its caps (at most 292 dense ops at 10 qubits against 5,800). The family figure at a size is its worst member.

| family, variant | 8 qubits: T-count, T-depth | 10 qubits: T-count, T-depth |
|---|---|---|
| Heisenberg, leader (`heisenberg-chain-o4-paired-rotations`) | 9,874, 2,769 | 12,794, 2,841 |
| Heisenberg, A (tuner, no receipt) | 6,198, 1,762 (-37.2%, -36.4%) | 8,262, 1,845 (-35.4%, -35.1%) |
| Heisenberg, B | 6,270, 1,788 (-36.5%, -35.4%) | 8,422, 1,884 (-34.2%, -33.7%) |
| Hubbard, leader at 8 qubits (`hubbard-chain-bm4-paired-rotations`) | 6,776, 2,638 | 15,698, 4,508 |
| Hubbard, leader at 10 qubits (`hubbard-chain-o4-paired-rotations`) | 9,120, 3,576 | 13,058, 3,764 |
| Hubbard, B | 6,300, 2,454 (-7.0%, -7.0%) | 10,312, 2,978 (-21.0%, -20.9%) |
| Hubbard, A | 7,876, 3,066 (+16.2%, +16.2%) | 10,736, 3,098 (-17.8%, -17.7%) |

Percentages are against the entry that leads the T-count at that size.

- **Heisenberg, A, by member:** `8q-f1` 6,152, `8q-f2` 6,198, `8q-f3` 6,124; `10q-f1` 8,220, `10q-f2` 7,910, `10q-f3` 8,262. These are the tuner's figures, not a receipt: the shared machine did not run the 6-qubit member or the dry run of this variant in time. The tuner checks each circuit's error against 0.98 epsilon with the same simulation, and the T-count and T-depth with the verifier's own count. Unscored: 2,502 at 4 qubits, against 2,626 for the leader.
- **Heisenberg, B, by member:** `8q-f1` 6,096, `8q-f2` 6,270, `8q-f3` 6,266; `10q-f1` 8,090, `10q-f2` 8,352, `10q-f3` 8,422. Receipt errors 0.80 to 0.98 of epsilon. The tuner chose 1 step everywhere. Unscored: 2,588 at 4 qubits and 4,318 at 6, against 2,626 and 4,450 for the leader.
- **Hubbard, B:** receipt errors 7.46e-4 at 8 qubits and 9.02e-4 at 10. Unscored: 1,850 at 4 qubits, behind the 1,712 of `hubbard-chain-o4-paired-rotations`, and 4,700 at 6, ahead of the 5,236 of the BM4 entry.
- **Hubbard, A** passes the verifier on every member, but at 8 qubits it is 16% behind BM4. One formula has to serve both sizes, and the 10-qubit chain needs R = 26 where 8 qubits need 22.

## Verdict

**Go on both families.**

- **Heisenberg: go.** B meets G1 to G3 at both scored sizes by a wide margin, on receipts: 36.5% and 34.2% below the leader's T-count, with a third less T-depth. A, one formula for the whole family as the issue asks, does slightly better still by the tuner, at both scored sizes; its full receipt, and so G1 for it, is still to run.
- **Hubbard: go with B,** one formula per scored size. G1 to G3 hold: 7.0% below BM4 at 8 qubits, just over the bar, and 21% below O4 at 10. A fails G2 at 8 qubits, so on Hubbard the go needs one formula per size.

The gain is not rounding alone. With 20 ramps in place of 30, the Heisenberg fit has the error that 3 steps of O4 have. So the ranking among the textbook formulas, which rounding decided, matters less than how far all of them are from a formula fitted to the family. Fitted to these chains, R ramps buy a much smaller error than the textbook coefficients give.

No submission was opened. Whether to file one, and under which regime, is for a maintainer; the next section gives the case.

## Training regime

Under the present text of `SUBMIT.md`, an entry built this way is `instance_specific`: it lists fitted splitting coefficients there, without a word on what they are fitted to. The case for `general` is that nothing was chosen with a scored member's own unitary or error, apart from the steps and one precision, which `general` allows:

- the weights saw only draws from the family's own generator (Heisenberg), or other values of U (Hubbard), and were frozen before any scored member was evaluated;
- R and the start were chosen by a fixed rule on the same draws;
- the grouping and the pairing are those of `heisenberg-chain-o4-paired-rotations` and `hubbard-chain-o4-paired-rotations`, which declare `general`.

One choice did see the scored members: on Hubbard, B is the variant that passes, and A was evaluated too. An entry with B would be a variant kept because it scored better, which `SUBMIT.md` counts as `instance_specific` however short the list. On Heisenberg the entry would be A, the variant the criteria named first.

The case against: the training distribution is the family's own, so the weights are tuned to the family, if not to the member. On Hubbard each size has a single member, and U = 1.5 and 2.5 bracket the scored U = 2 closely; there the line between fitting to the family and fitting to the member is thin. A formula for Hubbard fitted over a wide range of U, or the Heisenberg formula used on another chain, would make the case for `general` stronger.

## What this does not show

- **Whether the fits are near the best possible.** The fit is local, and starts decided much. A wider search could do better still.
- **That R = 16 or 18 would not pass at 10 qubits on Heisenberg.** They were skipped for time; see above.
- **Rankings with ancillas,** or at other times. All circuits here use none, and the weights are fitted at the family's own time; they are not a formula for other times.
- **A proven error.** The errors are the verifier's, as for every simulated task.

## What would make a retry worthwhile, and what to do next

- **A submission, if a maintainer wants one.** The circuits above can be rebuilt from the frozen weights and the steps and precisions below, and filed as two family entries: Heisenberg A, once its receipt is in (or B, which has one), and Hubbard B. On the receipts above, Heisenberg B and Hubbard B would each be a significant record at both scored sizes against the present board.
- **A wider check of transfer.** More 10-qubit Heisenberg draws, to find how far the tail goes; Hubbard over a wide range of U; the frozen Heisenberg weights on a chain with another field distribution.
- **The same idea elsewhere.** Any family whose members share a structure can be fitted this way, at the price of a fit per family. The 100-qubit chains are ranked by a bound, not by the exact error this fit minimises, so they would need a fit of the bound itself.

## Reproducing

From the repository root, with each command under a memory cap on a shared machine:

```sh
python spikes/family_fit.py fit heisenberg B8 --out heisenberg-B8.jsonl
python spikes/family_fit.py fit heisenberg A --out heisenberg-A.jsonl --seed heisenberg-B8.jsonl
python spikes/family_fit.py choose heisenberg-A.jsonl
python spikes/family_fit.py check heisenberg-A --scored
python spikes/family_fit.py tune heisenberg-A heisenberg 8q-f1 > recipes.txt
python spikes/family_fit.py build heisenberg-A heisenberg circuits recipes.txt
```

`fit` can be stopped and resumed, `choose` prints the rule's choice (with `--freeze` it writes it to the weights file, and refuses a key already there), and `tune` prints one RECIPE line per member. `build` takes several keys, comma-separated, for a variant B. The steps and precisions of the two entries that would be filed:

```
heisenberg-A, R = 20, 1 step (6q not tuned yet):
4q: precision 0.0001256939759785712
8q-f1: precision 6.182386841838762e-05
8q-f2: precision 6.170017517891109e-05
8q-f3: precision 5.481816659241442e-05
10q-f1: precision 4.3260645115964774e-05
10q-f2: precision 5.856447867496276e-05
10q-f3: precision 3.988474741362905e-05
hubbard-B8, R = 22, and hubbard-B10, R = 26, 1 step:
4q: precision 0.00014703601081600122
6q: precision 8.435964202248335e-05
8q: precision 7.370932180561337e-05
10q: precision 5.603076719363455e-05
```
