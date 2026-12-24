---
title: "A longer evolution time up to 10 t0 does not stop rounding from ranking the formulas"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/241 asks for a scored task at a time long enough that the number of steps is a real choice and rounding to whole steps no longer decides the ranking. This pilot looked for one on the Heisenberg and Hubbard chains at 8 and 10 qubits. The script is `spikes/long_time.py`, with tests in `tests/test_long_time.py`.

**Verdict: no-go up to 10 t0.** No task was drafted. At none of the 12 times tried on each of the four chains did the ranking hold, and one step always cost more than half the gap to the next formula. A longer time on 8 qubits only looks better; see the last section.

## Where the board stands

Steps of the entries on the frontier of each scored task today:

- **Heisenberg family:** 3 at every scored member, with O4, for `submissions/heisenberg-chain-o4-paired-rotations/` and for the O4 baseline.
- **Hubbard family:** 3 at both scored sizes for `submissions/hubbard-chain-o4-paired-rotations/`. The BM4 entries take 2 at 8 qubits and 3 at 10.
- **100 qubits, ranked by a bound:** 6 on Heisenberg and 9 on Hubbard.
- **Stretched N2:** 2, second order.
- **H4:** 2, second order with fitted angles.
- **LiH, both small Hubbard tasks and the 10-qubit Heisenberg task:** one splitting over the whole time, mostly with fitted weights or angles.

So the first point of the issue, a leading higher-order method with at least 3 steps, already holds on both families. It does not help, because 3 is itself a rounding. On Heisenberg `8q-f1`, two O4 steps have an error of 1.00e-3 where the tuner allows 0.98e-3, and three have 1.9e-4.

## Criteria, committed before the sweep

Known by then: the earlier fieldnotes, and the fewest steps of O4 and BM4 at the open families' own times on four members.

**Candidates.** Heisenberg and Hubbard chains, 8 and 10 qubits, times from the family's own (0.4 and 0.97) to about 10 t0 of the 8-qubit member (1.35 and 3.22).

**Methods.** Orders 2 to 8: S2, S4, O4, BM4, S6, Y6, BM6 and M8 of `spikes/high_precision.py`. Each gets its best grouping, its best number of steps and paired rotations. The cost is the T-count: an estimate in the sweep, a verified circuit for the finalists.

**A candidate passes if all of these hold.**

- **C1, steps.** The cheapest formula of order 4 or more uses at least 3 steps in every condition.
- **C2, ranking.** Conditions are the times t / 1.1, t and 1.1 t, the pinned fields and fresh ones (Heisenberg), or U = 1, 2, 3 and 4 (Hubbard). The formula that leads at the reference condition is within 5% of the cheapest in all of them. No two formulas swap places with more than 5% between them on both sides.
- **C3, rounding.** One step more changes the leader's cost by at most half the gap to the next formula that is over 5% dearer. Formulas within 5% count as tied, as under the board's significance bar.
- **C4, caps.** The leader's circuits use at most 70% of the present gate cap and of the present dense-op cap for their width, with 0, 1 and 2 ancillas.
- **C5, tuning.** The order of the finalists holds for circuits that the same tuner tuned and the verifier passed, at the reference condition, at one other time and at one other field or coupling.

The candidate time was to be the shortest that meets C1 to C3, and the answer no if none passes everything.

## How it was measured

- **Errors are exact,** computed sector by sector, at 14 times per case, each 1.1 times the one before: 0.40 to 1.38 for Heisenberg and 0.97 to 3.35 for Hubbard. The first and last serve only as neighbours, which leaves 12 to judge.
- **Fields:** the three pinned ones and five fresh ones at 8 qubits, two fresh ones at 10.
- **T-counts are estimates** from the number of words, their usual length, and the error left for them. Two things were checked. The estimate is 3% above the committed 8-qubit circuit of `submissions/hubbard-chain-bm4-paired-rotations/` at the same precision. The constant that turns the error left into a precision was measured on 7 circuits of BM4 with 7 steps: 2.2 in the middle, from 1.5 to 4.2. The model uses 2.0, and with 1.5 every verdict is the same.
- **Groupings:** bond blocks beat grouping by Pauli type for every formula, field and time at 8 qubits, so only they were run at 10. On Hubbard, each choice of the middle group was tried; on 5 sites the even and odd bonds are mirror images, so two choices are one. Diagonalising all hopping terms at once was tried at 8 qubits, and was cheapest only for BM6 in 4 of 56 cases.

## Outcome

**C1, steps: passes at the longer times.** The cheapest formula needs at least 3 steps in every condition from t = 0.86 on Heisenberg, at both sizes, and from 1.42 and 1.29 on Hubbard at 8 and 10 qubits.

**C2, ranking: fails at all 48 points.**

- Heisenberg, both sizes: BM4 and BM6 take turns. At t = 1.14 on 8 qubits, BM4 leads in 16 of 24 conditions and BM6 in 8. At 10 qubits it is 7 and 8 of 15.
- Hubbard comes closest. On 8 qubits at t = 2.77, BM4 leads in all 12 conditions, with 7 steps at U = 2. But BM6 still swaps places with O4 and with Suzuki's formula by more than 5%. On 10 qubits at t = 2.77, BM4 leads in 7 conditions and BM6 in 5, and BM4 is never more than 4.4% behind.

**C3, rounding: fails at all 48 points.** Where C1 holds, one step more costs the leader 5 to 33%. The gap to the next formula is too small for that. Without rounding, if steps could be fractional, the reference case would give:

- **BM4 and BM6:** within 4% of each other on 8-qubit Heisenberg, and BM6 2 to 10% behind at 10 qubits. On Hubbard, BM6 is 8 to 14% behind at 8 qubits, apart from two times where it takes only 2 steps and this estimate is poor, and between 2% ahead and 11% behind at 10.
- **O4:** 3 to 12% behind the best.
- **Fourth-order Suzuki:** 20 to 40% behind.
- **Second order:** 2.4 to 3.8 times the leader's cost, with whole steps.

So these tasks already separate second order from fourth, and Suzuki's formula from the optimised ones. What rounding decides is the order among the optimised ones, which are nearly tied. More time makes the rounding finer, but does not widen that gap.

**C4, caps: 8 qubits fit, 10 qubits do not once ancillas are used.** Dense ops, which do not depend on the precision, against the present caps:

- Hubbard, 8 qubits, t = 2.77, BM4 with 7 steps: 1,536, 1,752 and 1,754 of 8,000 with 0, 1 and 2 ancillas. About 77,000 to 91,000 gates of 400,000.
- Hubbard, 10 qubits, the same: 1,748 of 5,800, 2,007 of 2,300 and 2,009 of 1,100. Even 3 steps with 2 ancillas use 881 of 1,100, over the 70% allowed here.
- Heisenberg, 10 qubits, t = 1.14, BM4 with 6 steps: 994, 1,781 and 1,783 of the same caps.

A 10-qubit member at a longer time would therefore lose its second ancilla, or need a cheaper verifier.

**C5, tuning: not reached.** It was to confirm a candidate that passed the rest. As a check of the estimates, the three best formulas were synthesized at the point that came closest, 8-qubit Hubbard at U = 2 and t = 2.77. The same tuner was used for each, over two step counts, and the verifier passed all three:

- BM4, 7 steps: T-count 26,480, T-depth 10,554, against an estimate of 25,802.
- O4, 9 steps: 28,492 and 11,254, against 27,930.
- BM6, 5 steps: 29,984 and 11,906, against 30,464.

So the order and the gaps are close to those of the sweep: O4 is 8% behind BM4 and BM6 13%, while one more step of BM4 costs about 13%.

## What this does not show

- That the ranking of real entries behaves the same way. The leading entries on the older tasks fit their angles, and `fieldnotes/2026-12-23-high-precision-clifford-rz.md` found fits that drop part of a step. That blurs whole steps in a way no textbook formula does. It was not tested at longer times.
- Rankings by T-depth, or among circuits with ancillas.
- The T-count of any formula to better than several percent, outside those three circuits. Two formulas closer than that cannot be told apart here, but the size of one step does not depend on the model.
- Molecules, controlled evolution, or methods other than product formulas.

## What would make a retry worthwhile

**A time near 20 t0, on 8 qubits only.** After the sweep, times up to about 30 t0 were tried at 8 qubits. This was not part of the criteria.

- **Heisenberg, t = 2.45 and 2.69** (18 and 20 t0): BM6 leads in all 12 conditions, with at least 7 steps, and no two formulas swap places by more than 5%. This was noticed on fields 1 to 3 and one fresh one, and held on the four other fresh fields at the same times. C1 and C2 pass and C3 still fails: one step costs 10 to 12%, while BM4 is 7 to 8% behind on field 1 and under 5% behind on a fresh field.
- **Cost there:** about 55,000 T gates by the estimate at t = 2.45, and 1,697, 2,958 and 2,960 dense ops of 8,000 with 0, 1 and 2 ancillas. On 10 qubits BM6 with 9 steps needs 4,391 of 2,300 with 1 ancilla.
- **Hubbard, 8 qubits:** BM4 is never more than about 1% behind from t = 2.5 to 5.4, but formulas further down keep swapping places at every time tried, so C2 fails.

If a stable leader is enough, and the half-gap rule of C3 is dropped, that Heisenberg time meets both points of the issue. It would be a family with one scored size and several fields, since a single task has to follow the spectral rule for t. Before drafting it:

- decide whether C3 matters, before looking at more data;
- tune BM4, BM6 and O4 there as real circuits, without which the lead is only an estimate;
- fit angles at that time, to see whether steps still mean anything for the entries that would lead.

**A finer choice than whole steps.** The other way to remove rounding is in the methods: steps of unequal length, or fitted weights, at the present times. That needs no new task.

## Reproducing

`python spikes/long_time.py sweep heisenberg-8q-f1 --out rows.jsonl` computes the errors of one case and can be stopped and resumed. `python spikes/long_time.py report rows.jsonl` prints C1 to C3 at every time for the cases in the file. A case takes one to a few minutes at 8 qubits, and ten or more at 10.
