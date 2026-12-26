---
title: "A two-dimensional Heisenberg model on an open 6 x 6 lattice is ready to be proposed as a task under the certified bound: three formulas and two groupings fit the cap, and one step is at most 4% of a baseline's T-count"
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

The section above is unchanged since that commit. Everything below was written after the measurements.

## Verdict: go

| criterion | measured | holds |
|---|---|---|
| S, sound | no violation in 40 comparisons: the bound is 132 to 512 times the exact error at 8 and 9 qubits; 36 qubits against the exact check's 12 | yes |
| A, two baselines | Suzuki 4 at 52.7% of the cap, certified 9.731e-4; BM4 at 64.8%, certified 9.608e-4 (at most 9.8e-4) | yes |
| A, room | the cap admits 36 factors by letters, 1.44 times BM4's 25 | yes |
| B, whole steps | 42 and 26 steps, so one step is 2.4% and 3.8% of T; the gap between the two baselines is 1,262,516 T, and the larger step is 143,288 | yes |
| C, both groupings | both formulas fit in all 3 orders by letters and in all 60 by colours | yes |
| C, spread | estimated T spreads by 13% to 27% within a grouping, against a step of 2% to 4% | yes |
| D, angles | 77 distinct angles in 1,440 rotations (Suzuki 4), 155 in 1,716 (BM4) | information |
| E, source | two papers read at the source; class, not instance | yes |

The script is `spikes/heisenberg_2d.py`, tested in `tests/test_heisenberg_2d.py`. `spikes/heisenberg_2d_runs.txt` holds what every command below printed. Every command is `uv run --frozen --group dev python spikes/heisenberg_2d.py` followed by what is quoted. The bound and the tuning are those of `verify/certified.py` and `baselines/baselines.py` at 02e43d0, and nothing under `suite/`, `verify/` or `baselines/` changed.

`census` prints the instance: 216 terms, lambda_1 t = 80.4309, and the field, whose first values are 0.373022, -0.90782 and 0.635211.

## Baselines

Real gridsynth words, written out in the file format, parsed back, and checked by `structure()` and `certify()` under the 60,000,000 cap. An order lists the groups outermost first. h0 and h1 are the horizontal colours, v0 and v1 the vertical ones, f the field, and Z the ZZ bonds with the field.

| grouping | formula | order | steps | T-count | T-depth | certified error | work | of the cap | command |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| letters | Suzuki 4 | X, Y, Z | 42 | 4,988,004 | 309,120 | 9.731e-4 | 31,633,798 | 52.7% | `tune --grouping letters --order 4 --perm 012 021 201` |
| letters | BM4 | X, Y, Z | 26 | 3,725,488 | 231,400 | 9.608e-4 | 38,887,158 | 64.8% | `tune --grouping letters --order bm4 --perm 012 021 201` |
| letters | O4 | Z, X, Y | 33 | 4,124,868 | 253,176 | 9.617e-4 | 31,810,304 | 53.0% | `tune --grouping letters --order o4 --perm 012 021 201` |
| colours | Suzuki 4 | h0, v0, h1, v1, f | 38 | 5,719,608 | 366,928 | 9.777e-4 | 38,229,838 | 63.7% | `tune --grouping colours --order 4` |
| colours | BM4 | h0, f, h1, v0, v1 | 26 | 4,629,248 | 271,492 | 9.498e-4 | 43,580,414 | 72.6% | `tune --grouping colours --order bm4` |
| colours | BM4 | h0, v1, h1, f, v0 | 25 | 4,188,200 | 258,800 | 9.703e-4 | 42,081,446 | 70.1% | `tune --grouping colours --order bm4 --perm 03412 03142 04312 01432 01342` |

- **BM4 by letters leads on both T-count and T-depth.** It has 25% fewer T gates than Suzuki 4 in the same order and 11% fewer than the best colour order tuned.
- **The choice of order inside the colours matters.** The last row uses orders that `tune_certified` does not try by itself. They save 10% of the T gates of the row above it.
- **Rounding to whole steps matters less than on the chain.** The committed baselines of the 100-qubit Heisenberg chain have 12 and 7 steps (`submissions/baseline-heisenberg-chain-100q-suzuki4-certified/`, `submissions/baseline-heisenberg-chain-100q-bm4-certified/`), so one step there is 8% and 14% of the T-count.

## Room under the cap

`work --grouping letters --order 4 bm4 --perm all`, and the same with `--grouping colours`, one formula at a time. All at expansion order 4. "Steps" are the fewest for the formula bound to reach epsilon / 2, and T is the estimate of `spikes/relevance_scale.py`.

| grouping | formula | orders | factors | work | of the cap | rotations a step | steps | T estimate |
|---|---|---:|---:|---|---|---|---|---|
| letters | Suzuki 4 | 3 | 21 | 31,633,798 to 34,443,474 | 52.7% to 57.4% | 1,440 to 1,620 | 47 to 48 | 5.88 to 6.66 million |
| letters | BM4 | 3 | 25 | 38,887,158 to 42,301,506 | 64.8% to 70.5% | 1,716 to 1,932 | 29 to 31 | 4.26 to 5.06 million |
| colours | Suzuki 4 | 60 | 41 | 34,303,086 to 39,544,896 | 57.2% to 65.9% | 1,674 to 1,836 | 44 to 46 | 6.29 to 7.26 million |
| colours | BM4 | 60 | 49 | 42,070,086 to 48,423,856 | 70.1% to 80.7% | 1,998 to 2,196 | 29 to 33 | 4.89 to 6.18 million |

The 60 orders are all of them up to the reflection that swaps rows and columns, so nothing was sampled. The three by letters are all of them up to swapping X and Y.

- **The work is linear in the number of factors, not proportional to it.** By letters in the order X, Y, Z, each factor past Suzuki's 21 costs 1,813,340 units. That predicts 67,900,598 for two Suzuki steps written as one step of 41 factors, and 82,407,318 for two BM4 steps (49 factors). `work --grouping letters --order 4x2 bm4x2 --perm 012` measured exactly those figures.
- **How many factors fit.** 36 by letters. One forward and backward pass over the groups adds four factors, so a symmetric formula has room for 8 passes (33 factors, 89% of the cap), where Suzuki 4 has 5 and BM4 has 6. A ninth pass is over by 1.1%. By colours, 61 factors fit in the order h0, h1, v0, v1, f and 67 in the cheapest order, which is 7 and 8 passes. `work --grouping colours --order 4x2 bm4x2 --perm 01234` confirms the same linear rule there.
- **What does not fit.** Merging the joins of two whole steps (113% of the cap by letters), and expansion order 5: `work --grouping letters --order 4 --perm 012 --expansion 5` stopped above 240,000,000 units. So entries here are held to expansion order 4.

## The bound against the exact error

`exact`, on 2 x 4 and 3 x 3 lattices with fields drawn by the same rule (seeds [2018, 8, 1] and [2018, 9, 1]), at 1, 2, 4, 8 and 16 steps. The bound was above the exact error every time. At 16 steps the ratios are:

| lattice | letters, Suzuki 4 | letters, BM4 | colours, Suzuki 4 | colours, BM4 |
|---|---:|---:|---:|---:|
| 2 x 4 | 344 | 263 | 297 | 337 |
| 3 x 3 | 417 | 382 | 477 | 511 |

**The bound is loose here.** For a fourth-order formula a ratio of 263 to 511 costs a factor of 4.0 to 4.8 in steps. `fieldnotes/2026-12-24-relevance-and-scale.md` found a ratio of 24 on the 12-qubit chain at expansion order 6, a factor of 2.2. So the task ranks certified cost, and the circuits it ranks are probably much more accurate than they need to be. The ratios differ between methods by up to 1.3 times, or 8% in steps. A lead smaller than that between two groupings may come from the bound and not from the circuit.

## Angles and words

- **By letters:** a Suzuki 4 step has 77 distinct angles in 1,440 rotations and a BM4 step 155 in 1,716, spelled with 77 and 120 distinct words. All bonds of a factor share one angle. The distinct ones are the 36 fields, which make up 180 and 216 of the rotations, 13% of a step.
- **So words can be reused.** A better word for one bond angle counts 60 times in a factor. The fields are where rotations differ, and the only place where precision per rotation has something to work on. On the Ising lattice there is no such place.
- **Sharing equal rotations through ancillas is not possible,** since tasks checked by a bound allow none.

## The source: class, not instance

Both papers were read in their LaTeX source on arXiv on 2026-12-26.

- **It motivates the model:** Decker, Kennes and Karrasch, "Many-body localization and the area law in two dimensions" (arXiv:2106.12861v3). Its Hamiltonian is J times the sum of S_i . S_j over nearest neighbours of a square lattice, plus h_i S^z_i with h_i uniform in [-W, W], with open or cylindrical boundaries. That is this model in spin operators: coupling 1 and fields in [-1, 1] in Pauli operators are J = 4 and W = 2, so W / J = 0.5. The paper studies eigenstates by tensor networks, not dynamics, and costs no circuit. It estimates the transition out of the localized regime at W about 20 with J = 1, so this instance sits deep on the ergodic side. The task must not be described as a localization problem.
- **It costs a neighbour at the same size:** Yoshioka, Okubo, Suzuki, Koizumi and Mizukami, "Hunting for quantum-classical crossover in condensed matter problems" (arXiv:2210.14109v3). Its T-count table has a 6 x 6 column for the two-dimensional J1-J2 Heisenberg model: 3.64 x 10^9 T for second-order random Trotter and 9.38 x 10^7 for its best qubitization. That is phase estimation of the ground-state energy to 0.01, with a next-nearest-neighbour coupling J2 = 0.5, a cylinder, and no field. **No figure here compares with those.**
- **No published fault-tolerant count was found for the disordered model in two dimensions.** Two web searches were made, not a literature review.

A description could say: "The disordered Heisenberg model on a square lattice, the class studied by Decker et al. (arXiv:2106.12861), and not their instance: they study eigenstates at stronger disorder. Yoshioka et al. (arXiv:2210.14109) cost a frustrated relative without a field on 6 x 6 sites, for a ground-state energy, so no figure here compares with theirs."

**What the size does not mean.** The chain task's text says that no classical computer simulates it exactly. That sentence must not be copied here. H conserves the total Z, whose largest sector on 36 qubits has 9.1 x 10^9 amplitudes, about 145 GB in double precision. A state can be evolved in it on a large machine. What is out of reach is the exact verifier's test, which needs the whole unitary.

## For information

- **What the task would rank that the chain does not.** `chain` runs both groupings on the 100-qubit chain: letters against even and odd bonds change the estimated T by 4% for Suzuki 4 and 1% for BM4, in opposite directions. On the 6 x 6 lattice, letters beat the best colour order by 6% and 13% in the same estimate, and by 11% between the tuned BM4 baselines. The expansion orders differ, 6 on the chain and 4 here. BM4 over Suzuki 4 in T is 0.747 here and 0.647 on the chain's committed baselines. These differences are under the 20% that `fieldnotes/2026-12-25-task-admission-test.md` proposes as a sign of a new lever, so by that test the case rests on geometry and on the finer steps. That is not one of the criteria.
- **Larger lattices** (`work --size 7 7` and `work --size 6 8`, with `--grouping letters --order 4 bm4 --perm 012` and `--grouping colours --order 4 bm4 --perm 01234`), about half a minute each:

| lattice | qubits | letters, Suzuki 4 | letters, BM4 | colours, Suzuki 4 | colours, BM4 |
|---|---:|---:|---:|---:|---:|
| 6 x 6 | 36 | 52.7% | 64.8% | 63.9% | 78.3% |
| 6 x 8 | 48 | 79.4% | 97.6% | 96.3% | 117.9% |
| 7 x 7 | 49 | 82.7% | 101.6% | 101.5% | 124.3% |

  Only one order each was measured. 6 x 6 is the largest of the three where both formulas fit in both groupings.

## What a suite change needs

In a maintainer's pull request, as for the 10 x 5 Hubbard lattice:

- **`suite/generate/build_suite.py`:** a builder on `grid_bonds` in the term order fixed above, and its entry in `BOUND_BUILDERS`. `task()` in the spike gives the terms to match.
- **`suite/suite.json`:** the task `lattice-evolution.heisenberg-6x6-36q-t0.4-eps1e-3` with the field committed as data and seed [2018, 36, 1], its caps, the baseline ids and a minor version bump. Then the generated file under `suite/tasks/` and `suite/tasks/MANIFEST.json`.
- **`baselines/baselines.py`:** the new model in `CERTIFIED_GROUPING` as `pauli-type` and in `CERTIFIED_EXPANSION_BY_MODEL` as 4. No new grouping rule is needed. With `pauli-type`, `tune_certified` reaches X, Y, Z and X, Z, Y but not Z outermost, which costs nothing for Suzuki 4 and BM4. A baseline by colours would need a colour rule for one qubit a site.
- **Baselines:** Suzuki 4 and BM4 at least. O4 would sit between them.
- **The cap:** a run of `calibration/calibrate_caps.py` on the pinned runner, or the 60,000,000 of the other tasks with the same `caps_status` text.
- **Text and pages:** `README.md`, `TRACKS.md`, `SUBMIT.md`, `FAQ.md`, `refs.bib`, `site/site_pages.py` and `site/site_problems.py`, with the two caveats above. Tests in `tests/test_certified.py` and `tests/test_site_problems.py`, and a re-pinned `verify/validator_manifest.json`.

## What was not run, and what this does not show

- **Not run, too long for this laptop's budget:** the full work of expansion order 5. For nipogi: `uv run --frozen --group dev python spikes/heisenberg_2d.py work --grouping letters --order 4 --perm 012 --expansion 5 --cap 2000000000`. The verdict does not need it.
- No cap was calibrated on the pinned runner. The slowest bound within the cap took 35 s here, with another job running.
- Tuning considered all 3 orders by letters, but only 10 colour orders for BM4 and 5 for Suzuki 4, and `tune_certified` builds words for the two most promising of each run. The other orders have work, steps and an estimate of T only.
- One field draw. Whether another draw changes the ranking was not measured. The work does not depend on the values.
- The exact error was computed at 8 and 9 qubits only. That the bound is as loose at 36 is an assumption.
- No formula with 8 passes was tuned. That one would beat BM4 is not claimed.
- T-depth follows the order of the terms in the file and was not optimised.
