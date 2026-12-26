---
title: "A small truncated Schwinger family at 6, 8 and 10 qubits repeats the chains: one fourth-order step is enough at t = 0.38 and two at t = 1.4, and ancillas pay less than on either chain"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

`fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md` found that the staggered Schwinger model of Farrell, Illa, Ciavarella and Savage (arXiv:2401.08044), its electric interaction truncated beyond one spatial site, fits the certified bound at 100 qubits and ranks formula choice much as the two 100-qubit chains do. The same builder, `spikes/schwinger_truncated.py`, gives 6, 8 and 10 qubits. Would a simulated family at those sizes rank anything that the two chain families of `TRACKS.md` (Heisenberg at t = 0.4, Hubbard at t = 0.97) do not? At these sizes an entry may use up to 2 ancillas and methods that work on the whole circuit, which the 100-qubit format forbids, so the answer can differ from the 100-qubit one.

The script is `spikes/schwinger_family.py`, tested in `tests/test_schwinger_family.py`. It imports the builder of `spikes/schwinger_truncated.py`, the circuits and the tuning of `spikes/v03_candidates.py` and `baselines/baselines.py`, and `verify/verify.py`. The task dicts exist only in memory. Nothing under `suite/`, `verify/` or `baselines/` changes.

## Criteria, fixed before any measurement

This section was committed on its own, before the script existed and before anything was computed for this note. Known by then: the 100-qubit note above with its three times by the spectral rule (0.65, 0.48 and 0.38 at 6, 8 and 10 qubits), `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` (the untruncated model at its full-space time needs one or two second-order steps, and sharing through ancillas saves 13% to 22% of its T gates), and the chain families' figures in `TRACKS.md` and `fieldnotes/2026-12-24-first-wave-size-families.md`. No circuit of the truncated model at 6, 8 or 10 qubits had been built.

### The family as measured

- **Members:** 6, 8 and 10 qubits (3, 4 and 5 spatial sites), m = 0.5, g = 0.3, the interaction truncated beyond one spatial site, identity dropped, as `terms()` of `spikes/schwinger_truncated.py` builds them. 8 and 10 qubits are scored and 6 is shown, as 4 and 6 are in the chain families.
- **Shared time: t = 0.38.** It is the spectral rule on the 10-qubit member (pi / 8.2833 = 0.3793, from the 100-qubit note), which is how a 100-qubit task of this model would take its time, so the family and that task would share one t as the chains do. Every smaller member then spreads its eigenphases over less than half a circle. epsilon = 0.001.
- **Caps, those of the chain families:** at most 2 ancillas, 400,000 gates, and dense ops of 20,000 at 6 qubits, 8,000 at 8 qubits, and 5,800, 2,300 and 1,100 at 10 qubits with 0, 1 and 2 ancillas. The task dicts carry these caps, so the verifier enforces them.

### Baselines

- **Formulas:** Suzuki of order 2 and 4, BM4 and O4, as `suzuki_schedule` of `baselines/baselines.py` gives them.
- **Groupings:** even hops, odd hops and the diagonal part ("even-odd-diagonal"), and XX hops, YY hops and the diagonal part ("pauli-type").
- **Layouts:** without ancillas, the plain layout of `build` in `spikes/v03_candidates.py` and its sharing layout run with no ancilla ("parallel", as the chain families' parallel baselines are); with 1 and 2 ancillas, the sharing layout.
- **Order of the three groups:** chosen for each grouping, formula and size by an estimate, the fewest rotations in all at the least step count whose error with exact rotations is within 0.98 epsilon. Only the chosen order is tuned and verified. The estimates are reported as estimates.
- **Tuning:** steps and one shared rotation precision, by `tune_suzuki` of `baselines/baselines.py` or the same search. Every T-count, T-depth, error and dense-op count reported for a circuit comes from the receipt of `verify.verify_circuit` on that circuit.

### The four comparisons

Each is taken at 8 and at 10 qubits. Where a family has several members at a size, its figure at that size is the worst member's, as on the board. "Differs by more than 20%" means that the ratio of the Schwinger figure to the chain's is above 1.2 or below 1 / 1.2.

- **M1, formula.** The T-count of the better of the tuned BM4 and O4 baselines over that of the tuned Suzuki 4 baseline, each the best without ancillas. Chains: the committed baselines under `submissions/`, bond blocks for Heisenberg (Suzuki 4, BM4, O4) and even-odd hopping in the parallel layout for Hubbard (Suzuki 4 and BM4; no O4 baseline is committed there, so its figure is BM4 over Suzuki 4, and the Schwinger BM4 over Suzuki 4 is given next to it).
- **M2, grouping.** The T-count of the best tuned Suzuki 4 baseline without ancillas over the worst, across groupings. Schwinger: even-odd-diagonal against pauli-type. Heisenberg: the committed Suzuki 4 baselines by Pauli type and by even and odd bonds; the ratio with bond blocks included is given too, as context. Hubbard has one grouping in `baselines/baselines.py`, so its M2 is taken as 1.
- **M3, words.** The number of distinct rotation angles in one step of the Suzuki 4 formula over the baseline grouping (even-odd-diagonal here, even-odd for Heisenberg, even-odd hopping for Hubbard), computed for all three families by the same function from the task's terms and the schedule. Next to it, as context and not as a criterion, how many of a step's rotations have a partner of equal size, which is what pairing and sharing work on.
- **M4, ancilla sharing.** For Suzuki 4 over the grouping with hops by bond parity, in the sharing layout: the T-count of the better of the 1- and 2-ancilla baselines over the T-count with no ancilla (M4-T), and the T-depth with 2 ancillas over the T-depth with none (M4-D). Chains: the committed baselines, parallel against 1 and 2 ancillas. The same two ratios for BM4 are given as context.

### Criteria

- **A different lever.** At least one of M1, M2, M3, M4-T and M4-D, at 8 or at 10 qubits, differs by more than 20% from the same figure on both chain families.
- **Time.** At t = 0.38, the baseline with the lowest T-count among those without ancillas takes at least 3 steps at 8 qubits and at least 3 steps at 10 qubits.
- **Fit.** Every circuit reported passes `verify.verify_circuit` within the caps above.
- **Instance.** The 6-, 8- and 10-qubit Hamiltonians pass a check that is independent of the builder's odd-L branch and goes beyond the untruncated limit, or the note states exactly what remains unchecked. Planned: the truncated operator built a second way, from the untruncated CP-symmetric form written in spatial charges and dipoles with the products between sites further apart than the truncation dropped; the CP symmetry the paper states; and the paper's appendix, if it can be read. A check counts only if it could have failed.

**Verdict rule.** A go needs the first three. If the lever criterion fails, the verdict is that the family repeats the chains, and the note says so plainly. The lever criterion is read by its letter, whichever the direction of the difference; the note then says for each difference whether it is something an entry could use that the chains do not offer, a lever that is weaker here than on both chains, or a figure that lies between the two chains. A go that rests only on the last two kinds is reported as such.

**Compute.** The machine is shared: no command over about ten minutes and at most two heavy processes at once. A measurement that does not fit is not run, and its exact command is listed as still to run.

## A second time, fixed after the first step counts and before anything was computed at it

This section was committed on its own, after the criteria above and before any error, circuit or estimate at the second time.

**What had been seen by then, all at t = 0.38.** With exact rotations, every fourth-order formula is within 0.98 epsilon after one step at 6, 8 and 10 qubits, in every order of the groups, with a formula error of 0.3% to 6% of epsilon; second order takes 4 or 5 steps. One circuit had been tuned and verified: Suzuki 4 at 8 qubits in the plain layout, 1 step, T = 10,096. So at 0.38 the time criterion can only hold if a second-order baseline is the cheapest.

**Why.** The chain families do not sit at the spectral rule of their 10-qubit member, as the 100-qubit note took them to. Their task files give the spread of the eigenphases at the family's time (`spectral_spread_t`): 9.09 to 9.39 at 8 qubits and 10.95 to 11.97 at 10 for Heisenberg, 10.82 and 13.96 for Hubbard, where the spectral rule gives pi. That is 2.9 to 3.4 times the rule's time of the 8-qubit member. At t = 0.38 this family spreads over 2.50 at 8 qubits and 3.15 at 10: one times the rule at 10 qubits, about a third of where the chains sit.

**The second time: t = 1.4.** Three times the spectral-rule time of the 8-qubit member, 3 x 0.4778 = 1.43, to two significant figures. It puts the 8-qubit member at a spread of 9.2, where the Heisenberg family's 8-qubit members are. It also lies in the range the paper evolves over, t = 1 to 14. It was not chosen by trying times: nothing had been computed at any time but 0.38.

**What is measured at t = 1.4.** The same baselines and the same four comparisons, at 8 and 10 qubits, and at 6 qubits if the compute budget allows, with the fourth-order formulas only: second order is not tuned there, and an estimate of its steps and rotations is given in its place. The same criteria are then read a second time. The verdict at t = 0.38 stands as the answer to the question as first put; the reading at t = 1.4 is reported next to it, marked as added after the first step counts were seen.

## Verdict in brief

- **No go at t = 0.38, the time fixed first.** The time criterion fails: every fourth-order formula passes in one step, and the cheapest baseline without ancillas is O4 at one step at both scored sizes (T = 9,304 at 8 qubits and 12,432 at 10). The lever criterion fails too: none of M1, M2, M3, M4-T and M4-D differs by more than 20% from both chain families, at 8 or at 10 qubits. Fit and instance hold.
- **No go at t = 1.4 either, the time added afterwards.** The cheapest baseline without ancillas is O4 at two steps at both sizes (T = 19,776 and 25,868), so the time criterion fails again. By its letter the lever criterion holds, through one figure: sharing through ancillas saves 9% of the T gates of Suzuki 4 at 8 qubits and 11% at 10, against 24% to 26% on Hubbard and 51% on Heisenberg. That is a lever weaker here than on both chains, not one the chains lack.
- **So the family repeats the chains,** with a smaller gain from ancillas. O4 is the cheapest formula at every size and both times, as it is on Heisenberg; the two groupings are within 7% of each other; and a step has nearly as many distinct angles as on Heisenberg.
- **The odd-L form passes an independent check.** The 6- and 10-qubit Hamiltonians equal the untruncated CP-symmetric form with every product of charges between spatial sites more than one apart dropped, a rule that reproduces the paper's printed Pauli form where the paper prints one.
- **Two findings on the way.** The chain families sit at about three times the spectral-rule time of their 8-qubit member, not at the rule's time of the 10-qubit member, so t = 0.38 is a third of the convention the 100-qubit note meant to follow. And with 2 ancillas at 10 qubits one step of Suzuki 4 or O4 costs 434 to 452 dense ops of the 1,100 allowed, so two steps fit and three do not: a time long enough for three steps leaves no 2-ancilla baseline at 10 qubits.

| criterion | t = 0.38 | t = 1.4, added afterwards |
|---|---|---|
| a different lever | fails | holds by its letter: M4-T, a weaker lever |
| time | fails: 1 step at 8 and at 10 qubits | fails: 2 steps at 8 and at 10 qubits |
| fit | holds: 48 circuits | holds: 41 circuits |
| instance | holds | holds |
| verdict | no go | no go |

## The instance

`check`, exact in rationals, under two seconds.

- **The appendix was read.** In the LaTeX source of arXiv:2401.08044v2, the appendix "Truncated Electric Interactions for Odd L" gives one equation of four sums: the on-site terms of the two halves, the central site's own term, the products within each half up to the truncation, and the products of the central site with its neighbours. The odd-L branch of `electric_truncated` in `spikes/schwinger_truncated.py` has the same four sums with the same coefficients and limits. The paper prints no Pauli form and no number for odd L.
- **A second construction, which shares no code with that branch.** The paper's Eq. 2 is a quadratic form in the staggered charges Q_j. `block_truncated` builds its matrix, drops every product Q_j Q_k whose two staggered sites lie in spatial sites more than lambda apart, and expands the rest in Z operators. The four products between two spatial sites in charges and dipoles are an invertible recombination of the four products Q_j Q_k, so this is the paper's truncation stated without the appendix's sums.
- **It equals the builder,** identity included, at L = 3 to 9 and every lambda from 1 to L: the odd-L form at 6 and 10 qubits (L = 3 and 5) and the even-L form at 8 (L = 4). At lambda = L this also shows that Eq. 5 untruncated equals Eq. 2 on the full space, not only on the zero-charge states the 100-qubit note compared.
- **It equals the paper's printed Pauli form,** Eq. 6, at L = 4, 6, 8 and 12. So the rule is the paper's where the paper can be compared, and the builder follows the rule where it cannot.
- **The check can fail.** With the appendix's last sum left out of the builder's form at L = 5, the comparison fails.
- **CP.** The mass and truncated electric terms at L = 3, 4 and 5 are unchanged by the reflection of the chain together with the flip of every spin, the symmetry the paper builds the truncation to keep.

**What remains unchecked:** the authors' own odd-L operator, since none is printed; and whether the truncated operator is a good approximation at these sizes, which the task would not depend on. As in the 100-qubit note, the operator is used on the full space although it was derived for zero charge.

**The members.** 22, 34 and 44 terms at 6, 8 and 10 qubits. At 10 qubits: 18 hops of coefficient 1/4, 10 Z terms of size 0.2275 to 0.295, and 16 ZZ terms of size 0.01125 to 0.07875, 8 of range 1, 6 of range 2 and 2 of range 3. The spectral rule gives t = 0.6463, 0.4778 and 0.3793.

## At t = 0.38

`orders`, then `tune` for each row; the receipts are in `spikes/schwinger_family_results.json`. Layouts: "plain" is the gadget layout of `spikes/v03_candidates.py`, "parallel" its sharing layout with no ancilla, "share" the same with ancillas. The order column lists the groups from the outermost to the centre by initial: even hops, odd hops, diagonal, or XX, YY, diagonal. Errors are the verifier's, against epsilon = 1e-3. The search is `tune_suzuki` of `baselines/baselines.py`, except for the 10-qubit rows with ancillas other than Suzuki 4 with 2, whose precision search ran at one step only (`--steps 1`): the full search took 13 minutes on the one row it was used for.

| qubits | formula | order | layout | ancillas | steps | T-count | T-depth | error | dense ops |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 6 | Suzuki 2 | e o d | plain | 0 | 4 | 5,240 | 2,000 | 9.701e-04 | 240 |
| 6 | Suzuki 2 | e o d | parallel | 0 | 4 | 5,176 | 1,364 | 9.753e-04 | 172 |
| 6 | Suzuki 4 | e o d | plain | 0 | 1 | 6,448 | 2,470 | 9.272e-04 | 294 |
| 6 | Suzuki 4 | e o d | parallel | 0 | 1 | 6,448 | 1,710 | 8.484e-04 | 212 |
| 6 | Suzuki 4 | e o d | share | 1 | 1 | 5,282 | 1,988 | 8.986e-04 | 236 |
| 6 | Suzuki 4 | e o d | share | 2 | 1 | 5,284 | 1,696 | 8.948e-04 | 238 |
| 6 | BM4 | e o d | plain | 0 | 1 | 7,320 | 2,808 | 8.320e-04 | 348 |
| 6 | BM4 | e o d | parallel | 0 | 1 | 7,224 | 1,932 | 9.322e-04 | 252 |
| 6 | BM4 | e o d | share | 1 | 1 | 6,046 | 2,242 | 9.775e-04 | 280 |
| 6 | BM4 | e o d | share | 2 | 1 | 6,048 | 1,924 | 9.792e-04 | 282 |
| 6 | O4 | e o d | plain | 0 | 1 | 6,028 | 2,302 | 8.595e-04 | 294 |
| 6 | O4 | e o d | parallel | 0 | 1 | 6,028 | 1,590 | 8.568e-04 | 212 |
| 6 | O4 | e o d | share | 1 | 1 | 4,962 | 1,846 | 9.739e-04 | 236 |
| 6 | O4 | e o d | share | 2 | 1 | 4,964 | 1,570 | 9.729e-04 | 238 |
| 6 | Suzuki 4 | x y d | plain | 0 | 1 | 6,652 | 2,472 | 9.421e-04 | 242 |
| 6 | Suzuki 4 | x y d | parallel | 0 | 1 | 6,652 | 2,472 | 9.419e-04 | 242 |
| 8 | Suzuki 2 | e o d | plain | 0 | 5 | 10,340 | 2,600 | 8.271e-04 | 432 |
| 8 | Suzuki 2 | e o d | parallel | 0 | 5 | 10,340 | 2,300 | 9.314e-04 | 316 |
| 8 | Suzuki 4 | e o d | plain | 0 | 1 | 10,096 | 2,530 | 8.327e-04 | 432 |
| 8 | Suzuki 4 | e o d | parallel | 0 | 1 | 10,096 | 2,230 | 8.157e-04 | 316 |
| 8 | Suzuki 4 | e o d | share | 1 | 1 | 8,358 | 2,974 | 9.115e-04 | 350 |
| 8 | Suzuki 4 | e o d | share | 2 | 1 | 8,360 | 2,200 | 8.928e-04 | 352 |
| 8 | BM4 | e o d | plain | 0 | 1 | 11,536 | 2,904 | 8.506e-04 | 512 |
| 8 | BM4 | e o d | parallel | 0 | 1 | 11,536 | 2,548 | 9.092e-04 | 376 |
| 8 | BM4 | e o d | share | 1 | 1 | 9,790 | 3,486 | 8.984e-04 | 416 |
| 8 | BM4 | e o d | share | 2 | 1 | 9,792 | 2,572 | 8.989e-04 | 418 |
| 8 | O4 | e o d | plain | 0 | 1 | 9,304 | 2,338 | 9.640e-04 | 432 |
| 8 | O4 | e o d | parallel | 0 | 1 | 9,368 | 2,068 | 9.510e-04 | 316 |
| 8 | O4 | e o d | share | 1 | 1 | 8,058 | 2,860 | 8.813e-04 | 350 |
| 8 | O4 | e o d | share | 2 | 1 | 8,060 | 2,104 | 8.803e-04 | 352 |
| 8 | Suzuki 4 | x y d | plain | 0 | 1 | 10,280 | 2,530 | 7.228e-04 | 348 |
| 8 | Suzuki 4 | x y d | parallel | 0 | 1 | 10,280 | 3,006 | 7.228e-04 | 348 |
| 10 | Suzuki 2 | e o d | plain | 0 | 5 | 13,920 | 3,210 | 9.332e-04 | 560 |
| 10 | Suzuki 2 | e o d | parallel | 0 | 5 | 14,300 | 2,914 | 8.058e-04 | 410 |
| 10 | Suzuki 4 | e o d | plain | 0 | 1 | 13,148 | 3,032 | 9.241e-04 | 560 |
| 10 | Suzuki 4 | e o d | parallel | 0 | 1 | 13,148 | 2,760 | 8.891e-04 | 410 |
| 10 | Suzuki 4 | e o d | share | 1 | 1 | 11,338 | 3,832 | 9.650e-04 | 450 |
| 10 | Suzuki 4 | e o d | share | 2 | 1 | 11,340 | 3,064 | 9.629e-04 | 452 |
| 10 | BM4 | e o d | plain | 0 | 1 | 14,992 | 3,460 | 9.094e-04 | 664 |
| 10 | BM4 | e o d | parallel | 0 | 1 | 14,992 | 3,116 | 9.177e-04 | 488 |
| 10 | BM4 | e o d | share | 1 | 1 | 13,110 | 4,438 | 8.561e-04 | 535 |
| 10 | BM4 | e o d | share | 2 | 1 | 12,976 | 3,486 | 9.684e-04 | 537 |
| 10 | O4 | e o d | plain | 0 | 1 | 12,520 | 2,900 | 9.436e-04 | 560 |
| 10 | O4 | e o d | parallel | 0 | 1 | 12,432 | 2,616 | 9.493e-04 | 410 |
| 10 | O4 | e o d | share | 1 | 1 | 10,814 | 3,670 | 9.260e-04 | 450 |
| 10 | O4 | e o d | share | 2 | 1 | 10,816 | 2,904 | 9.252e-04 | 452 |
| 10 | Suzuki 4 | x y d | plain | 0 | 1 | 13,288 | 3,020 | 8.927e-04 | 444 |
| 10 | Suzuki 4 | x y d | parallel | 0 | 1 | 13,288 | 3,514 | 8.926e-04 | 444 |

All 48 circuits pass within the caps. The largest share of a dense-op cap is 49%, BM4 with 2 ancillas at 10 qubits (537 of 1,100).

**Steps.** The cheapest baseline without ancillas is O4 at one step: T = 9,304 at 8 qubits and 12,432 at 10. With exact rotations, one fourth-order step has an error of 0.5% to 6% of epsilon at these sizes, so nearly the whole budget goes to the words. Second order needs 5 steps and costs 2% to 6% more T gates than Suzuki 4, because five second-order steps have exactly the rotations of one Suzuki 4 step; at 6 qubits, which is not scored, second order at 4 steps is the cheapest of all (T = 5,176). lambda_1 t is 2.24 and 2.94 here, against 9.6 to 10.2 and 11.8 to 13.6 on Heisenberg and 11.6 and 15.0 on Hubbard.

**The four comparisons.** Chain figures are counted by `verify.structural_family_entry` on the committed circuits under `submissions/` (`chains`), without simulating them again; M3 is recomputed for all three families by one function, here with the groups in the order even, odd, diagonal.

| figure | size | Schwinger | Heisenberg | Hubbard | more than 20% from both |
|---|---:|---:|---:|---:|---|
| M1, best of BM4 and O4 over Suzuki 4 | 8 | 0.922 | 0.989 | 0.571 | no |
| | 10 | 0.946 | 0.714 | 0.835 | no |
| M2, best grouping over worst | 8 | 0.982 | 0.986 | 1 | no |
| | 10 | 0.989 | 0.805 | 1 | no |
| M3, distinct angles in a step | 8 | 17 | 20 | 5 | no |
| | 10 | 22 | 24 | 5 | no |
| M4-T, T-count with ancillas over without | 8 | 0.828 | 0.485 | 0.755 | no |
| | 10 | 0.862 | 0.489 | 0.737 | no |
| M4-D, T-depth with 2 ancillas over without | 8 | 0.987 | 0.979 | 1.027 | no |
| | 10 | 1.110 | 1.155 | 1.000 | no |

Context, not criteria: BM4 alone over Suzuki 4 is 1.143 and 1.140 here, since at one step BM4 only adds rotations, against 1.133 and 0.839 on Heisenberg and 0.571 and 0.835 on Hubbard. With bond blocks counted as a grouping, Heisenberg's M2 is 0.409 and 0.433; this model has no such construction in the repository. For BM4, M4-T is 0.849 and 0.866 here against 0.777 and 0.773 on Hubbard.

**The lever criterion fails at t = 0.38.** The closest is M4-T at 10 qubits, 17% above Hubbard's.

## At t = 1.4

Same commands with `--time 1.4`. Second order was not tuned: by the estimate it needs 26 steps and 1,048 rotations at 8 qubits, against 408 for O4. The 6-qubit member was measured too.

| qubits | formula | order | layout | ancillas | steps | T-count | T-depth | error | dense ops |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 6 | Suzuki 4 | e o d | plain | 0 | 2 | 14,088 | 5,416 | 8.965e-04 | 564 |
| 6 | Suzuki 4 | e o d | parallel | 0 | 2 | 14,088 | 3,756 | 9.474e-04 | 412 |
| 6 | Suzuki 4 | e o d | share | 1 | 2 | 12,046 | 4,442 | 9.646e-04 | 456 |
| 6 | Suzuki 4 | e o d | share | 2 | 2 | 12,048 | 3,820 | 9.650e-04 | 458 |
| 6 | BM4 | e o d | plain | 0 | 2 | 14,916 | 5,684 | 8.812e-04 | 672 |
| 6 | BM4 | e o d | parallel | 0 | 2 | 15,172 | 4,022 | 9.535e-04 | 492 |
| 6 | BM4 | e o d | share | 1 | 2 | 12,714 | 4,626 | 9.520e-04 | 544 |
| 6 | BM4 | e o d | share | 2 | 2 | 12,716 | 3,994 | 9.538e-04 | 546 |
| 6 | O4 | e o d | plain | 0 | 2 | 12,552 | 4,816 | 8.603e-04 | 564 |
| 6 | O4 | e o d | parallel | 0 | 2 | 12,220 | 3,258 | 8.721e-04 | 412 |
| 6 | O4 | e o d | share | 1 | 2 | 10,386 | 3,834 | 8.502e-04 | 456 |
| 6 | O4 | e o d | share | 2 | 2 | 10,388 | 3,298 | 8.551e-04 | 458 |
| 6 | Suzuki 4 | x y d | plain | 0 | 2 | 14,348 | 5,328 | 9.678e-04 | 467 |
| 6 | Suzuki 4 | x y d | parallel | 0 | 2 | 14,348 | 5,308 | 9.678e-04 | 467 |
| 8 | Suzuki 4 | o d e | plain | 0 | 2 | 30,016 | 6,768 | 9.435e-04 | 844 |
| 8 | Suzuki 4 | o d e | parallel | 0 | 2 | 30,336 | 7,974 | 8.896e-04 | 692 |
| 8 | Suzuki 4 | o d e | share | 1 | 2 | 27,678 | 9,022 | 9.726e-04 | 736 |
| 8 | Suzuki 4 | o d e | share | 2 | 2 | 27,680 | 7,844 | 9.727e-04 | 738 |
| 8 | BM4 | e o d | plain | 0 | 2 | 23,696 | 6,028 | 8.430e-04 | 992 |
| 8 | BM4 | e o d | parallel | 0 | 2 | 23,696 | 5,322 | 8.625e-04 | 736 |
| 8 | BM4 | e o d | share | 1 | 2 | 20,274 | 7,170 | 9.318e-04 | 812 |
| 8 | BM4 | e o d | share | 2 | 2 | 20,276 | 5,374 | 9.327e-04 | 814 |
| 8 | O4 | e o d | plain | 0 | 2 | 19,776 | 5,016 | 7.162e-04 | 832 |
| 8 | O4 | e o d | parallel | 0 | 2 | 19,776 | 4,404 | 6.930e-04 | 616 |
| 8 | O4 | e o d | share | 1 | 2 | 16,766 | 5,966 | 8.098e-04 | 680 |
| 8 | O4 | e o d | share | 2 | 2 | 16,768 | 4,416 | 8.134e-04 | 682 |
| 8 | Suzuki 4 | x d y | plain | 0 | 2 | 28,676 | 6,472 | 9.026e-04 | 723 |
| 8 | Suzuki 4 | x d y | parallel | 0 | 2 | 28,676 | 8,568 | 9.024e-04 | 723 |
| 10 | Suzuki 4 | e o d | plain | 0 | 3 | 41,624 | 9,592 | 9.702e-04 | 1,600 |
| 10 | Suzuki 4 | e o d | parallel | 0 | 3 | 40,144 | 8,590 | 8.721e-04 | 1,190 |
| 10 | Suzuki 4 | e o d | share | 1 | 3 | 35,634 | 12,308 | 9.402e-04 | 1,300 |
| 10 | BM4 | e o d | plain | 0 | 2 | 32,436 | 7,500 | 9.442e-04 | 1,288 |
| 10 | BM4 | e o d | parallel | 0 | 2 | 32,100 | 6,754 | 8.910e-04 | 956 |
| 10 | BM4 | e o d | share | 1 | 2 | 27,652 | 9,376 | 8.206e-04 | 1,045 |
| 10 | BM4 | e o d | share | 2 | 2 | 27,654 | 7,446 | 8.248e-04 | 1,047 |
| 10 | O4 | e o d | plain | 0 | 2 | 25,868 | 5,980 | 9.691e-04 | 1,080 |
| 10 | O4 | e o d | parallel | 0 | 2 | 25,868 | 5,402 | 8.626e-04 | 800 |
| 10 | O4 | e o d | share | 1 | 2 | 22,564 | 7,668 | 9.324e-04 | 875 |
| 10 | O4 | e o d | share | 2 | 2 | 22,566 | 6,058 | 9.340e-04 | 877 |
| 10 | Suzuki 4 | x d y | plain | 0 | 2 | 42,840 | 9,880 | 9.747e-04 | 929 |
| 10 | Suzuki 4 | x d y | parallel | 0 | 2 | 42,840 | 12,288 | 9.747e-04 | 929 |

All 41 circuits pass within the caps. One baseline does not exist: Suzuki 4 with 2 ancillas at 10 qubits needs 3 steps, which come to 1,302 dense ops against a cap of 1,100, so M4-D has no Suzuki 4 figure at 10 qubits (for BM4 it is 1.102 and for O4 1.121, against 1.155 on Heisenberg and 1.000 on Hubbard for Suzuki 4). The closest to a cap among the circuits that pass is BM4 with 2 ancillas at 10 qubits, 1,047 of 1,100. The 10-qubit rows with ancillas were searched at the fewest passing step count only (`--steps`).

**Steps.** The cheapest baseline without ancillas is O4 at two steps: T = 19,776 at 8 qubits and 25,868 at 10. Suzuki 4 takes 2 steps at 8 qubits and 3 at 10, BM4 2 at both. For comparison, the cheapest committed baseline without ancillas takes 3 steps on Heisenberg at both sizes, and on Hubbard 2 steps at 8 qubits and 3 at 10 (`chains`), so the criterion of 3 steps at both sizes is one the Hubbard family does not meet either.

| figure | size | Schwinger | Heisenberg | Hubbard | more than 20% from both |
|---|---:|---:|---:|---:|---|
| M1, best of BM4 and O4 over Suzuki 4 | 8 | 0.659 | 0.989 | 0.571 | no |
| | 10 | 0.644 | 0.714 | 0.835 | no |
| M2, best grouping over worst | 8 | 0.955 | 0.986 | 1 | no |
| | 10 | 0.937 | 0.805 | 1 | no |
| M3, distinct angles in a step | 8 | 17 | 20 | 5 | no |
| | 10 | 22 | 24 | 5 | no |
| M4-T, T-count with ancillas over without | 8 | 0.912 | 0.485 | 0.755 | yes, weaker |
| | 10 | 0.888 | 0.489 | 0.737 | yes, weaker |
| M4-D, T-depth with 2 ancillas over without | 8 | 0.984 | 0.979 | 1.027 | no |
| | 10 | none | 1.155 | 1.000 |  |

Context: for BM4, M4-T is 0.856 at 8 qubits and 0.861 at 10, against Hubbard's 0.777 and 0.773; for O4 it is 0.848 and 0.872.

**The lever criterion holds by its letter at t = 1.4, through M4-T alone,** and the difference is a weaker lever. At 8 qubits the estimate put the diagonal group second in Suzuki 4, where it is applied twice as often as the others, and the diagonal group shares least; BM4 and O4, with the diagonal at the centre, save 14% and 15% there. At 10 qubits the figure is 0.888 against a threshold of 1.2 x 0.737 = 0.884, a margin below the tuner's own granularity, about 1% from five rounds of bisection on the precision. Read by direction, as the rule above requires: ancillas pay here, but less than on either chain.

## What an entry would find here

Read from the Hamiltonian and the rows above; only the last point is an estimate.

- **Pairing has everything to work on, as on Hubbard.** CP symmetry gives every diagonal coefficient a partner of the same size, and the hops are all equal, so every rotation of a step has an equal partner in its factor (208 of 208 at 8 qubits, against 162 of 202 on Heisenberg and 148 of 148 on Hubbard).
- **Sharing has less.** It needs three equal rotations. A Suzuki 4 step has 141 of 208 rotations in such triples at 8 qubits and 174 of 270 at 10, against 162 of 202 and 210 of 260 on Heisenberg and 126 of 148 and 171 of 203 on Hubbard. Most diagonal coefficients come in pairs only.
- **The ZZ terms are small and many.** At 10 qubits they are 16 of the 44 terms and 80 of the 270 rotations of a Suzuki 4 step, and carry 8% of lambda_1 (5% at 8 qubits). Neither chain has terms of two scales.
- **An estimate, outside the criteria (`two-rate`):** applying the ZZ terms once a step, in second order, around a fourth-order formula for the rest. With exact rotations, at t = 0.38 one step still passes, with 172 rotations in place of 208 at 8 qubits (17% fewer) and a formula error of 0.66 epsilon; at 6 qubits 118 in place of 136; at 10 qubits it needs 2 steps and 428 rotations against 270, and loses. At t = 1.4 it needs 6 steps and 972 rotations at 8 qubits, against 408 for O4. So this pays only where the fourth-order formula is far more accurate than it needs to be, which is the degenerate case.

## Since these measurements: suite 0.5.0

Suite 0.5.0 was merged while this pilot ran. It adds `lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3`, the task this note calls the 100-qubit proposal, and its time is now frozen. `README.md` and `TRACKS.md` say that it is the spectral rule on the 10-qubit member and that the size families do not follow that rule, so nothing there is wrong. What this note adds is the scale: 0.38 is about a third of where the chains sit. The 100-qubit task is not degenerate for that: its committed Suzuki 4 baseline takes 9 steps under the bound. No figure above depends on the suite version.

## What was not run or not verified

- **Not built:** a Suzuki 4 baseline with 2 ancillas at 10 qubits at t = 1.4 (over the dense-op cap, above), and any second-order baseline at t = 1.4.
- **Searched at given step counts only:** the 10-qubit rows with ancillas, except Suzuki 4 with 2 at t = 0.38. Each is the fewest steps whose error with exact rotations passes; one more step was not tried there.
- **Only the chosen order of the groups was tuned.** The choice is an estimate (`orders`), stored with the five orders it was preferred to.
- **Estimates, with exact rotations and no circuit:** the step counts at t = 1, 2 and 3, at 6 and 8 qubits only, and the two-rate schedule. Still to run at 10 qubits, half an hour or more, so on a machine that is not shared: `uv run --frozen --group dev python spikes/schwinger_family.py steps --size 10 --time 2 3 --formula 4 bm4 o4`.
- **No baseline at t = 3,** and no cap calibrated on the pinned runner.
- **The chains' figures** are counted from their committed circuits, not simulated again, and Hubbard has no O4 baseline, so its M1 is BM4 over Suzuki 4.
- **Not tried on this model:** pairing, a construction like bond blocks, fitted angles or any other method that works on the whole circuit. The note compares baselines, so it can say that the repository's levers are no stronger here, not that no entry could find one.
- **One instance:** m = 0.5, g = 0.3, one truncation, no disorder, so one member a size.

## What would make a retry worthwhile

- **Settle the time first.** `TRACKS.md` says a family's time is chosen for the family and not by the spectral rule, without saying how. Writing down that the chains sit at about three times the spectral-rule time of the 8-qubit member would have avoided t = 0.38 here, and it bears on the 100-qubit proposal, whose t = 0.38 rests on the same reading.
- **A time of about 3.** Of the times tried in the estimate (`steps`: 1, 1.4, 2 and 3, at 6 and 8 qubits), t = 3 is the first at which every fourth-order formula needs at least 3 steps at 8 qubits (Suzuki 4: 5, BM4: 3, O4: 4); at t = 2 BM4 still passes in 2. It is inside the paper's range of 1 to 14. By the step counts, the cheapest formula there has about 1.8 times the rotations of t = 1.4.
- **But then the 2-ancilla axis goes at 10 qubits** unless the cap moves or the layout improves: one step with 2 ancillas costs 434 to 452 dense ops of 1,100 (Suzuki 4 and O4) or 524 to 537 (BM4), against about 244 for Hubbard's Suzuki 4 (975 at 4 steps, `fieldnotes/2026-12-24-first-wave-size-families.md`). The diagonal part is laid out one class of equal coefficients at a time; a layout that puts its ZZ terms of different sizes in the same layers would cost fewer dense ops and less T-depth.
- **The lever to look for is in the diagonal part,** which is half of a step's rotations and where this model differs from the chains: terms of two scales and of range up to 3. Nothing measured here shows a method that uses it at a time where the formula is not already too accurate.
