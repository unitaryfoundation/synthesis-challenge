---
title: "A longer evolution time: criteria fixed before the sweep"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Criteria, written before any sweep

https://github.com/unitaryfoundation/synthesis-challenge/issues/241 asks for a scored task where the number of steps is a real choice. These rules were committed before the sweep. Known by then: the earlier fieldnotes, and the fewest steps of O4 and BM4 at the open families' own times on four members.

**Candidates.** Heisenberg and Hubbard chains, 8 and 10 qubits, times from the family's own (0.4 and 0.97) to about 10 t0 of the 8-qubit member (1.35 and 3.22).

**Methods.** Orders 2 to 8: S2, S4, O4, BM4, S6, Y6, BM6 and M8 of `spikes/high_precision.py`. Each gets its best grouping, its best number of steps and paired rotations. The cost is the T-count: an estimate in the sweep, a verified circuit for the finalists.

**A candidate passes if all of these hold.**

- **C1, steps.** The cheapest formula of order 4 or more uses at least 3 steps in every condition.
- **C2, ranking.** Conditions are the times t / 1.1, t and 1.1 t, the pinned fields and fresh ones (Heisenberg), or U = 1, 2, 3 and 4 (Hubbard). The formula that leads at the reference condition is within 5% of the cheapest in all of them. No two formulas swap places with more than 5% between them on both sides.
- **C3, rounding.** One step more changes the leader's cost by at most half the gap to the next formula that is over 5% dearer. Formulas within 5% count as tied, as under the board's significance bar.
- **C4, caps.** The leader's circuits use at most 70% of the present gate cap and of the present dense-op cap for their width, with 0, 1 and 2 ancillas.
- **C5, tuning.** The order of the finalists holds for circuits that the same tuner tuned and the verifier passed, at the reference condition, at one other time and at one other field or coupling.

The candidate time is the shortest that meets C1 to C3. If none passes everything, the answer is no.
