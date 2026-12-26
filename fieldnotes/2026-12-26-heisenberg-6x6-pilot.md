---
title: "Is a two-dimensional Heisenberg model on an open 6 x 6 lattice ready to be a task under the certified bound? Criteria, before any measurement"
date: 2026-12-26
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Question

Is a two-dimensional Heisenberg model on an open 6 x 6 lattice (36 qubits, disordered Z field, t = 0.4, epsilon = 1e-3), checked by the certified commutator bound of `verify/certified.py`, ready to be proposed as a scored task? `fieldnotes/2026-12-24-patch-norm-bound-pilot.md` judged only the 10 x 10 lattice and found it over the cap. It measured 6 x 6 as a trend point, and nobody discussed that size as a task.

## Go/no-go criteria, fixed before any measurement

This section was committed on its own, in the first commit of the branch, before the instance below was built or its field drawn, and before anything new was computed. Known by then, from `fieldnotes/2026-12-24-patch-norm-bound-pilot.md`, with another field draw and fourth-order Suzuki at expansion order 4: 38.3 million units and 44 steps at epsilon / 2 with four bond colours and the field, 31.6 million and 48 steps with three groups by Pauli letter. Also known: on two other lattices BM4 takes about 1.23 times the work of Suzuki 4 (`fieldnotes/2026-12-25-honeycomb-hubbard-100q-pilot.md`). So (a) and (b) are expected to hold, and it would be a surprise if they did not.

### The instance

- **Model:** H = sum over bonds <a, b> of (X_a X_b + Y_a Y_b + Z_a Z_b) + sum over sites of h_a Z_a, in Pauli operators, coupling 1 on every bond, as `heisenberg_1d` in `suite/generate/build_suite.py`.
- **Lattice:** open 6 x 6, site (r, c) on qubit 6 r + c: 60 bonds, 180 couplings and 36 fields, 216 terms.
- **Field:** h uniform in [-1, 1], one draw, `heisenberg_field([2018, 36, 1], 36)` of `suite/generate/build_suite.py`: numpy's `default_rng` seeded with that list, rounded to six decimals, values in qubit order. It is the suite's own convention, seed [2018, size, 1], as for the 100-qubit chain. It is not redrawn, whatever it gives.
- **Bond order:** `grid_bonds(6, 6)` of the same file: four colours of disjoint bonds, horizontal from an even column, horizontal from an odd column, vertical from an even row, vertical from an odd row. XX, YY and ZZ of a bond follow each other, and the fields come last.
- **Time and error:** t = 0.4 and epsilon = 0.001. The spectral rule needs the spectrum, so tasks checked by a bound borrow a time. This is the time of the Heisenberg chain and of the Ising lattice at 100 qubits, so that the lattice can be set beside the chain with the same couplings, field distribution, time and error.
- **Caps:** the present 60,000,000 units of work and 20,000 terms, no ancillas. **Expansion order 4.**

The instance and the time are not moved after measuring.

### Groupings

- **Letters:** three groups, every XX bond, every YY bond, every ZZ bond with the field. A quarter turn about Z swaps X and Y and leaves H as it is, so there are three distinct orders of the groups, by the place of the Z group.
- **Colours:** five groups, the four bond colours and the field. Reflecting the lattice in its diagonal swaps the horizontal and vertical colours, so at most 60 of the 120 orders differ in work. At least eight are measured: the five that `tune_certified` tries, the field outermost, the field third, and the vertical colours outermost.

### Criteria

- **S, sound and out of the exact verifier's reach.** The bound is at least the exact error on a 2 x 4 and a 3 x 3 lattice of the same model, for Suzuki 4 and BM4 in both groupings, by dense matrices, at several step counts. One violation is a no-go. And 36 qubits are above the 12-qubit limit of the exact check. What this does not claim is stated: H conserves the total Z, so a state on 36 qubits is not beyond every classical computer.
- **A, two baselines fit with room.** A Suzuki 4 and a BM4 baseline, tuned by `tune_certified` with real gridsynth words, pass `structure()` and `certify()` at no more than 0.98 epsilon and 60,000,000 units. Room is judged, not only reported: in at least one grouping, the cap must admit a formula with at least 1.25 times BM4's factors. The work per extra factor is taken from the difference between Suzuki 4 and BM4 in the same order of the groups, and checked by one measurement of a longer formula, because the work need not be proportional to the factors.
- **B, whole steps stay out of the ranking.** One step is at most a tenth of the T-count in both baselines, so at least 10 steps each. Because a gap between two formulas can be smaller than that, one step of either baseline must also be less than half the gap in T-count between the two.
- **C, real choices.** Both formulas fit the cap in both groupings, in at least one order each, so that the cap does not choose the grouping. And over the orders that fit, for one formula, the estimated T-count at the fewest steps for epsilon / 2 spreads by more than one step's share. The spread of work, steps and T is reported.
- **D, angles, for information.** Distinct angles a step, and whether words can be reused.
- **E, a source.** A published paper that costs or motivates the two-dimensional Heisenberg model, read at the source. If its instance is not this one, the task must say "class, not instance". No source at all is a no-go.

**Verdict rule.** Go if S, A, B, C and E hold. If only the second half of A, B or C fails, the verdict is go with a caution that names it; otherwise a failure is a no-go. D decides nothing.

"The baselines rank nothing new" is not a reason for a no-go, since what contributors will find cannot be predicted. If it turns out so, it is reported as information.

### Reported next to them, not criteria

- Whether 7 x 7 or 6 x 8 fits, only if each takes under about five minutes.
- The factor by which the bound exceeds the exact error on the two small lattices.

### Budget

A shared laptop: at most two heavy processes at once and no command over about ten minutes. Anything longer is listed, not run.
