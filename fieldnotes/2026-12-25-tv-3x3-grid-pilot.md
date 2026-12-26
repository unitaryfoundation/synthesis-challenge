---
title: "A 3 x 3 grid of spinless fermions meets its pilot criteria at t = 0.5 without ancillas, but ranks no new lever: Jordan-Wigner strings cost no T gates, and what wins is the free-fermion transform of the 2 x 2 Hubbard task"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

When this pilot was set up, at 39de4bc, the board had no task with Jordan-Wigner strings across a two-dimensional lattice. Suite 0.5.0 has since added one at 100 qubits, `lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3`, so the question here is that of a small simulated sibling for it. `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` built spinless fermions with hopping 1 and nearest-neighbour repulsion 2 (the t-V model) on an open 3 x 3 grid, Jordan-Wigner, row-major, 9 qubits and 36 terms, in `spikes/v03_candidates.py`. It found that the model fits the caps and recommended it as one task. It measured Suzuki formulas of orders 2 and 4 with one grouping only: at t = 0.21, the spectral rule's time, fourth order with 1 step, T-count 15,672 and T-depth 8,680 without ancillas, 11,190 and 4,188 with 2.

Two things decide whether such a task would rank anything new, and neither is known:

- **A new lever.** Does a technique specific to fermions on a 2D lattice change the cost by a wide margin against a row-major, term-by-term product formula at the same verified error?
- **A degenerate time.** At t = 0.21 the best formula takes one step, so rounding to whole steps may decide everything.

## Go/no-go criteria, fixed before any measurement

This section is committed on its own, before the script exists and before anything is computed.

**Known by then.** The figures above; the kit's fermionic swap network and its remark that swaps remove strings but not rotations (`research/kit/swaps.py`, `fieldnotes/2026-12-25-kit-absent-families.md`); that the frontier of the 2 x 2 Hubbard task is already held by an exact fermionic Fourier transform in Clifford+T (`notes/hubbard-2x2-8q-ffft-splitting-word-choice.md`); and the verdict of `fieldnotes/2026-12-24-v03-longer-time-pilot.md` that a longer time did not stop rounding from ranking formulas on the chains.

### What is measured

- **The task,** in memory only: the 36 terms of `tv_grid(3, 3)` in `spikes/v03_candidates.py`, uncontrolled, epsilon = 1e-3, the 400,000-gate cap of every current task, up to 3 ancillas.
- **The baseline,** row-major and term by term: a Suzuki formula of order 2 or 4 over the five groups of that builder (two colours of horizontal bonds, two of vertical bonds, the repulsion), every term its own Pauli gadget with one gridsynth word, no ancillas, as `build` with `mode="plain"` there. It is tuned as in the candidates note, by `tune_suzuki` in `baselines/baselines.py`: the fewest steps, then steps added while the T-count falls, one shared precision by bisection, a verified error of at most 0.98 epsilon.
- **The techniques.** Each is a circuit for the same row-major task, since an entry has to implement the task's own unitary, at the same formula order and without ancillas.
  - **Snake order:** a Clifford of fermionic swaps reverses the middle row, the formula runs term by term on the snake-ordered Hamiltonian over the same five groups, and the Clifford is undone.
  - **Swap network for the vertical hops:** inside each group of vertical bonds, fermionic swaps interleave the two rows so that every vertical pair sits on neighbouring qubits, the hops run without strings, term by term, and the swaps are undone. Horizontal hops and the repulsion are as in the baseline.
  - **Cancelled strings:** the same five groups, each rotated after one Clifford that turns its strings into Z on distinct qubits, so that the overlapping strings of a group of vertical hops no longer queue.
  - **Row-and-column free-fermion transform:** the hopping part is quadratic and the grid's hopping matrix is a sum of a row part and a column part, so one orbital rotation built from Givens rotations on rows and on columns diagonalises all 24 hopping terms. The formula then has two groups, hopping and repulsion.
- **Equal or lower error.** A technique is tuned by the same tuner with the verified error of the baseline of the same order and time as its limit, when that is below 0.98 epsilon, so its verified error is equal or lower.
- **Times.** t = 0.21, the spectral rule's, and **t = 1.0**, the time proposed here for a task. The reason for 1.0, stated before measuring: it is one hopping time, t times the hopping amplitude equal to 1, next to the 0.97 of the Hubbard chain family at the same amplitude, and 4.8 times the spectral rule's time. A fourth-order formula's step count grows like t to the power 5/4, so from one step at 0.21 it should take about 4 to 7 steps, unless the one-step error at 0.21 is far below epsilon.
- **A fallback time,** used only if the baseline at t = 1.0 breaks a cap of the fit criterion: t = 0.5. The three criteria are then judged at 0.5.
- **Orders.** Order 4 at both times for the baseline and every technique. Order 2 at t = 0.21 for all of them. Order 2 at t = 1.0 only for circuits that stay under the gate cap; a formula that cannot is reported as not fitting.
- **Every figure** (T-count, T-depth, error, dense ops, gates) is from the receipt of `verify/verify.py` on the circuit. Anything else is labelled an estimate.

### Criteria

- **Lever.** At the proposed time, at equal or lower verified error, at least one of the four techniques lowers T-count or T-depth by at least 20% against the row-major term-by-term baseline of the same formula order, without ancillas. It is judged at the order of the baseline with the lower T-count. The other order and the other time are reported next to it.
- **Time.** At the proposed time the baseline with the lowest T-count, of order 2 or 4, takes at least 3 steps. Failing that, the criterion still holds if the ranking does not flip by one step: each technique and the baseline are also tuned at one step more than their tuned count, and no pair whose tuned T-counts differ by more than 5%, the board's significance bar, changes order when the cheaper of the two takes one step more. The same for T-depth.
- **Fit.** Every circuit reported verifies with `verify/verify.py` under the 400,000-gate cap, and its dense ops are within the caps of the 10-qubit family members that the candidates note compares with: 5,800 without ancillas, 2,300 with 1 and 1,100 with 2. Nothing is calibrated at 9 qubits.

**Verdict rule.** A go needs all three at one same time. If the lever criterion fails and the other two hold, it is a clear no-go for this model as a task that ranks a new lever.

### Is the lever new to the board?

Judged separately. It qualifies a go without reversing it.

- **Against a general recipe.** The fixed recipe of the baseline stress test in `fieldnotes/2026-12-24-baseline-headroom.md` is run next to the tuned baseline: `research/kit/` as it stands, greedy commuting groups in task-file order, each diagonalised by one Clifford, Ostmeyer's O4 formula, the fewest steps that pass, one shared precision scanned over two to four values. If it reaches within 10% of the best technique on the figure that met the lever criterion, the gain is what any diagonalised grouping gives, and the note says that the lever is not specific to the lattice.
- **Against the 2 x 2 Hubbard task.** If the technique that meets the lever criterion is the free-fermion transform, the note says that the task would rank the lever that already leads `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3`, and what, if anything, the 3 x 3 grid adds to it.

Ancillas are not part of the criteria. A comparison with 2 ancillas is reported if the compute budget allows it, and named as not run otherwise.

## Verdict in brief

The criteria above are unchanged since the commit that holds them alone, 035b2dd on the pilot branch. The script is `spikes/tv_grid.py`, tested in `tests/test_tv_grid.py`, and every figure below is stored with the command that made it in `spikes/tv_grid_results.json`. Nothing under `suite/`, `verify/` or `baselines/` changed.

- **The fallback time applies.** At t = 1.0 the order-2 baseline verifies, 396,588 gates of 400,000, but with 7,359 dense ops against 5,800. By the rule fixed above the criteria are judged at t = 0.5.
- **At t = 0.5 and without ancillas, all three criteria hold.** Lever: the free-fermion transform takes 14,728 T gates and T-depth 4,024 against the baseline's 45,336 and 25,120, at a lower verified error, 67.5% and 84.0% less. Time: the cheaper baseline, order 4, takes 3 steps. Fit: every circuit verifies, with at most 3,459 dense ops of 5,800 and 196,326 gates.
- **With 2 ancillas the fit fails at t = 0.5.** The two circuits tried verify but have 1,593 and 2,003 dense ops against the 1,100 of the 10-qubit members. Ancillas were kept out of the criteria, so this qualifies the result and does not reverse it. It would leave the two-ancilla cell empty unless a 9-qubit cap is calibrated higher.
- **No new lever.** This is the answer to the question the task was proposed for, and it is no.
  - **Strings cost no T gates.** The snake order, the swap network and the cancelled strings keep every rotation of the baseline: their T-counts are within 2% of it at t = 0.5, and within the noise of the tuner everywhere.
  - **Their T-depth gain is not specific to the lattice.** The swap network lowers T-depth by 39% and one Clifford per group by 60%. The kit's fixed general recipe, which knows nothing of the lattice, reaches a lower T-depth than either at all three times.
  - **What wins is the lever of the 2 x 2 Hubbard task.** The free-fermion transform is the exact Clifford+T basis change that already holds that task's frontier. Here it costs 24 T gates, because a chain of three sites is diagonalised by two Givens rotations of pi/4.
- **t = 0.21 is degenerate,** as suspected. The cheaper baseline takes one step, and one step more reverses the T-depth order of four pairs of circuits.

My reading: by the letter of the rule this is a go at t = 0.5 without ancillas. As the task that tests Jordan-Wigner strings across a two-dimensional lattice it is a no-go: it would be a second, larger instance of what `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3` already ranks, at a time with several steps.

## The model

- **36 terms on 9 qubits:** 12 bonds, each an XX and a YY hop with coefficient -0.5 and a ZZ with 0.5. The six vertical bonds carry a string of two Z in row-major order. No single-qubit term is conserved.
- **Spectrum:** the spread is 14.7694, so the spectral rule gives 0.21. The eigenphases span 0.99 pi there, 2.35 pi at t = 0.5 and 4.70 pi at t = 1.0.
- **A family-style time.** The chain families take about 3 times the unrounded spectral time of their 8-qubit member. The 8-qubit grid of this model is 2 x 4, with a spread of 12.6710, which gives 0.74. The 3 x 3 grid's own spread gives 0.64. Neither was tuned. With exact rotations the order-4 baseline has an error of 1.46 epsilon with 3 steps and 0.447 epsilon with 4 at t = 0.74, and 0.702 epsilon with 3 steps at 0.64 (`formula rowmajor --time 0.74 --order 4 --steps 3 --max-steps 5`, and the same at 0.64).
- **Rotations.** One order-4 step of the five groups has 276 rotations of 5 distinct sizes. With the transform it has 96 rotations and 288 T gates. So few sizes matter below.

## What each technique is

- **Snake.** Three fermionic swaps reverse the middle row. Checked in the tests: the Clifford maps the row-major Hamiltonian to the snake-ordered one exactly.
- **Swap network.** Three fermionic swaps interleave two rows, which leaves their three vertical hops on three disjoint pairs of neighbours, without strings.
- **Cancelled strings.** `exponential` of `research/kit/formulas.py` on each of the five groups.
- **Free-fermion transform.** The hopping matrix of the grid is the sum of a chain of three sites along the rows and one along the columns. A Givens rotation of pi/4 between the ends of a chain, then one between their sum and the middle site, diagonalises it. Twelve such rotations, two per row and two per column, diagonalise all 24 hopping terms, and each is two T gates. The transform has 24 T gates and T-depth 4. The mode energies are 2 sqrt(2) and -2 sqrt(2) once, sqrt(2) and -sqrt(2) twice, and 0 three times, so the hopping part becomes six rotations on six qubits. The tests check the transform against the dense matrices.
- **The same error from five groups or two.** With exact rotations the five-group formula and the transform's two-group formula have the same error to three digits at every step count tried: 0.876 epsilon and 0.877 at t = 0.21 with one order-4 step, 0.723 and 0.722 at t = 1.0 with five. The error comes from the commutator of the hopping with the repulsion, not from the hops among themselves. So the transform saves rotations, 96 against 276 a step, and no steps.

## Measurements

Each row is one verified circuit: `uv run --frozen --group dev python spikes/tv_grid.py tune <technique> --time <t> --order <n>`, with `--under rowmajor` where the limit is the baseline's error and `--steps <s>` where the step count was fixed. "Limit" is the largest error the tuner allowed: 0.98 epsilon, or the verified error of the baseline of the same order and time. Errors are in units of 1e-4, and every figure is from the receipt.

### t = 0.5, the time the criteria are judged at

| Technique | Order, steps | Ancillas | T-count | T-depth | Error | Dense ops | Gates | Limit |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Row-major baseline | 4, 3 | 0 | 45,336 | 25,120 | 8.702 | 2,367 | 121,608 | 0.98 epsilon |
| Row-major baseline | 2, 22 | 0 | 72,468 | 40,524 | 8.560 | 3,459 | 196,326 | 0.98 epsilon |
| Snake | 4, 3 | 0 | 46,152 | 24,684 | 6.725 | 2,367 | 122,340 | baseline |
| Swap network | 4, 3 | 0 | 45,720 | 15,240 | 8.636 | 2,502 | 121,896 | baseline |
| Cancelled strings | 4, 3 | 0 | 45,336 | 10,040 | 8.025 | 1,980 | 118,902 | baseline |
| Free-fermion transform | 4, 3 | 0 | 14,728 | 4,024 | 7.254 | 1,876 | 40,744 | baseline |
| Kit general recipe | O4, 2 | 0 | 29,604 | 6,216 | 6.921 | 1,188 | 76,926 | 0.98 epsilon |
| Row-major baseline, one step more | 4, 4 | 0 | 60,720 | 33,680 | 9.670 | 3,147 | 163,116 | 0.98 epsilon |
| Free-fermion transform, one step more | 4, 4 | 0 | 20,344 | 5,552 | 8.992 | 2,466 | 57,893 | 0.98 epsilon |
| Baseline with shared angles | 4, 3 | 2 | 36,552 | 13,774 | 9.295 | 1,593 | 97,595 | 0.98 epsilon |
| Transform with shared angles | 4, 3 | 2 | 11,202 | 3,874 | 7.898 | 2,003 | 33,514 | 0.98 epsilon |

### t = 1.0, the time proposed before measuring

| Technique | Order, steps | T-count | T-depth | Error | Dense ops | Gates | Limit |
|---|---|---:|---:|---:|---:|---:|---|
| Row-major baseline | 4, 5 | 78,888 | 43,816 | 7.235 | 3,927 | 210,324 | 0.98 epsilon |
| Row-major baseline | 2, 47 | 150,960 | 84,160 | 8.854 | 7,359 | 396,588 | 0.98 epsilon |
| Snake | 4, 5 | 87,672 | 46,904 | 7.016 | 3,927 | 234,292 | baseline |
| Swap network | 4, 5 | 87,672 | 29,224 | 7.021 | 4,152 | 234,468 | baseline |
| Cancelled strings | 4, 5 | 87,672 | 19,532 | 7.042 | 3,280 | 228,424 | baseline |
| Cancelled strings | 4, 6 | 95,772 | 21,074 | 5.908 | 3,930 | 249,963 | baseline |
| Cancelled strings | 4, 5 | 78,888 | 17,468 | 7.851 | 3,280 | 208,642 | 0.98 epsilon |
| Free-fermion transform | 4, 6 | 31,504 | 8,604 | 6.865 | 3,646 | 87,112 | baseline |
| Free-fermion transform | 4, 5 | 25,832 | 7,012 | 8.456 | 3,056 | 72,712 | 0.98 epsilon |
| Free-fermion transform | 4, 6 | 29,212 | 7,990 | 8.971 | 3,646 | 81,157 | 0.98 epsilon |
| Free-fermion transform | 2, 47 | 51,888 | 14,164 | 9.122 | 5,652 | 144,000 | 0.98 epsilon |
| Kit general recipe | O4, 4 | 58,992 | 12,432 | 7.593 | 2,338 | 153,830 | 0.98 epsilon |
| Row-major baseline, one step more | 4, 6 | 96,924 | 53,908 | 7.145 | 4,707 | 257,028 | 0.98 epsilon |

- **The baseline's error here is the formula's own,** 0.723 epsilon: at the precision the tuner found, the words add almost nothing. A technique with the same rotations then has to be as lucky to stay under that limit. The three string techniques pass with five steps only at a precision of 8.05e-7, which costs 11% more T gates than the baseline, and the transform needs a sixth step. The rows at 0.98 epsilon are the like-for-like tuning.
- **To keep each run under ten minutes,** the three string techniques were tuned at 5 and 6 steps separately, not by the free search. The snake order and the swap network had no passing precision at 6 steps in the tuner's window, and neither had the baseline, whose 6-step row is a single circuit built at a precision of 2.512e-6.

### t = 0.21, the spectral rule's time

| Technique | Order, steps | Ancillas | T-count | T-depth | Error | Dense ops | Gates | Limit |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Row-major baseline | 4, 1 | 0 | 15,672 | 8,680 | 9.245 | 807 | 40,440 | 0.98 epsilon |
| Snake | 4, 1 | 0 | 15,096 | 8,076 | 9.044 | 807 | 40,412 | baseline |
| Swap network | 4, 1 | 0 | 15,096 | 5,032 | 8.952 | 852 | 40,428 | baseline |
| Cancelled strings | 4, 1 | 0 | 15,480 | 3,384 | 8.861 | 680 | 40,322 | baseline |
| Free-fermion transform | 4, 1 | 0 | 5,328 | 1,428 | 9.229 | 696 | 14,918 | baseline |
| Kit general recipe | O4, 1 | 0 | 14,886 | 3,100 | 5.828 | 613 | 38,748 | 0.98 epsilon |
| Row-major baseline | 2, 8 | 0 | 25,680 | 14,128 | 7.942 | 1,275 | 68,688 | 0.98 epsilon |
| Snake | 2, 8 | 0 | 25,680 | 13,648 | 7.525 | 1,275 | 67,784 | baseline |
| Swap network | 2, 8 | 0 | 25,680 | 8,560 | 7.530 | 1,347 | 67,824 | baseline |
| Cancelled strings | 2, 8 | 0 | 26,556 | 5,914 | 7.408 | 1,070 | 69,452 | baseline |
| Free-fermion transform | 2, 9 | 0 | 9,232 | 2,476 | 6.775 | 1,168 | 25,832 | baseline |
| Row-major baseline, one step more | 4, 2 | 0 | 29,688 | 16,376 | 6.450 | 1,587 | 79,998 | 0.98 epsilon |
| Snake, one step more | 4, 2 | 0 | 29,688 | 15,820 | 6.424 | 1,587 | 79,942 | 0.98 epsilon |
| Swap network, one step more | 4, 2 | 0 | 29,688 | 9,896 | 6.450 | 1,677 | 79,998 | 0.98 epsilon |
| Cancelled strings, one step more | 4, 2 | 0 | 28,536 | 6,316 | 9.670 | 1,330 | 75,994 | 0.98 epsilon |
| Free-fermion transform, one step more | 4, 2 | 0 | 9,100 | 2,464 | 8.907 | 1,286 | 26,187 | 0.98 epsilon |
| Baseline with shared angles | 4, 1 | 2 | 11,190 | 4,188 | 9.767 | 543 | 30,362 | 0.98 epsilon |
| Transform with shared angles | 4, 1 | 2 | 3,968 | 1,338 | 9.635 | 743 | 12,159 | shared baseline |

The first row and the shared baseline reproduce the candidates note exactly: 15,672 and 8,680, 11,190 and 4,188, 807 dense ops.

### The tuner is noisy on this model

A step has two to seven distinct angles, each repeated up to hundreds of times, and gridsynth gives equal angles the same word. The errors of the words therefore add up coherently, and the error is not monotone in the precision. `scan rowmajor --time 1.0 --order 4 --steps 5` gives, by the tuner's fast route and not from receipts: 1.543 epsilon at a precision of 1e-5, 1.524 at 6.3e-6, 1.145 at 4.0e-6 and 0.861 at 2.5e-6, while the tuned circuit at 3.38e-6 has 0.7235, the formula's own error.

- **Equal rotations, different T-counts.** The snake order has the baseline's rotations, yet tunes to 3.7% fewer T gates at t = 0.21 and 1.8% more at t = 0.5. Differences of that size between rows are noise.
- **The tuner's window is too high.** `tune_suzuki` searches around a random-walk guess. Here every passing precision sits near the bottom of that window, and at 6 steps and t = 1.0 the baseline has none inside it. Its baseline figures are therefore not the best that one shared precision can do.
- **A lever for an entrant.** Words chosen so that their errors cancel, as on the 2 x 2 Hubbard frontier, would have much to gain here. It is not specific to the lattice either.

## The criteria

- **Lever: holds** at t = 0.5, order 4, without ancillas, each at a verified error no higher than the baseline's 8.702e-4.
  - Free-fermion transform: T-count -67.5%, T-depth -84.0%.
  - Cancelled strings: T-count 0.0%, T-depth -60.0%.
  - Swap network: T-count +0.8%, T-depth -39.3%.
  - Snake: T-count +1.8%, T-depth -1.7%. It does not meet the criterion.
  - At t = 1.0 under the baseline's error: the transform -60.1% and -80.4% with one step more than the baseline, cancelled strings +11.1% and -55.4%, the swap network +11.1% and -33.3%, the snake +11.1% and +7.0%. At 0.98 epsilon the transform gives -67.3% and -84.0%.
  - At t = 0.21, order 4: the transform -66.0% and -83.5%, cancelled strings -1.2% and -61.0%, the swap network -3.7% and -42.0%, the snake -3.7% and -7.0%. Order 2 gives the same picture.
- **Time: holds at t = 0.5 and at t = 1.0, fails at t = 0.21.**
  - At t = 0.5 the order-4 baseline is the cheaper one and takes 3 steps; with exact rotations 3 steps have an error of 0.309 epsilon. At t = 1.0 it takes 5.
  - At t = 0.21 it takes one step. One step more does not change any order by T-count, since the transform with 2 steps, 9,100, is still below every other circuit with 1. It does reverse four orders by T-depth: cancelled strings with 2 steps, 6,316, are above the swap network with 1, 5,032; the swap network with 2, 9,896, is above the snake and the baseline with 1, 8,076 and 8,680; and the snake with 2, 15,820, is above the baseline with 1.
  - Three steps are still a rounding: at t = 0.5 a fourth step costs the baseline 34% and the transform 38%. The gaps that matter here, 60% and more, are wider than that.
- **Fit: holds without ancillas at t = 0.5 and t = 0.21; fails at t = 1.0 on one circuit, and with 2 ancillas at t = 0.5.**
  - Every circuit in the tables verifies under the gate cap.
  - Without ancillas, dense ops reach 3,459 of 5,800 at t = 0.5 and 1,677 at t = 0.21. At t = 1.0 the order-2 baseline has 7,359; every other circuit is within the cap, the transform at order 2 with 5,652.
  - With 2 ancillas, 543 and 743 of 1,100 at t = 0.21, and 1,593 and 2,003 at t = 0.5.
  - Nothing is calibrated at 9 qubits. Nine qubits and 2 ancillas are 11 qubits in all, as many as a 10-qubit member with one ancilla, whose cap is 2,300; both circuits would fit under that. This is a guess at a cap, not a measurement.
  - The transform has more dense ops per rotation than the baseline: 64 in each transform, from the Hadamards of the kit's generic Clifford. A Clifford written for the Givens rotations would have fewer.

## Is the lever new to the board?

- **Against the general recipe.** `general --time <t>` runs `research/kit/` as it stands: greedy commuting groups in task-file order, O4, the fewest steps that pass, four precisions.
  - It reaches 29,604 T gates and T-depth 6,216 at t = 0.5, 35% and 75% below the tuned baseline. At t = 1.0, 58,992 and 12,432, 25% and 72% below. At t = 0.21, 14,886 and 3,100, 5% and 64% below.
  - By the letter of the rule, it is not within 10% of the best technique, the transform, which has half its T-count and two thirds of its T-depth at t = 0.5. So the transform's gain is not what any diagonalised grouping gives.
  - Against the three techniques that deal with strings, it is ahead on both figures at every time: T-depth 6,216 against 10,040 for cancelled strings at t = 0.5, 12,432 against 17,468 at t = 1.0, 3,100 against 3,384 at t = 0.21. Removing strings is not a lever that this task would rank.
- **Against the 2 x 2 Hubbard task.** The technique that meets the criterion on T-count is the free-fermion transform, so the task would rank the lever that already leads the 2 x 2 Hubbard task, whose frontier is an exact 8-T Fourier transform (`notes/hubbard-2x2-8q-ffft-splitting-word-choice.md`). What the 3 x 3 grid adds:
  - a time at which the formula takes 3 to 5 steps, where the 2 x 2 frontier is one fitted splitting over the whole time;
  - a transform on rows and columns, with strings in its Clifford part;
  - 12 equal repulsion angles and equal mode energies in pairs, which sharing through ancillas turns into a further 24% of T-count at t = 0.5.
- **The exact transform is an accident of the size.** Two Givens rotations of pi/4 diagonalise a chain of three sites. A chain of four needs other angles, so a 3 x 4 or 4 x 4 grid would pay synthesized rotations for its transform. The 3 x 3 grid is in that sense as special as the 2 x 2 ring.

## Recommendation

- **Do not add this model as the task that tests strings across a two-dimensional lattice.** It does not test them: they cost Clifford gates only, and the T-depth they cost is recovered by a recipe that ignores the lattice.
- **If a second free-fermion task is wanted,** this one is sound without ancillas at t = 0.5. Its baselines should be order 4 only at any longer time, since order 2 breaks the dense-op cap at t = 1.0, and a 9-qubit cap would have to be calibrated before ancillas are allowed.
- **Two things to fix first, whatever is decided.** The tuner's precision window does not suit a model with so few distinct angles. And the kit's general recipe is 25% to 35% below the tuned baseline in T-count at the longer times, so the first general entry would take the lead at once.

## What this does not show

- No cap was calibrated. The dense-op caps are those of the 10-qubit family members, and the tuner ran without one.
- One grouping of the five-group formula, Suzuki orders 2 and 4 only for the techniques, and one shared precision. No BM4, no fitted weights, no word choice.
- The comparison at equal or lower error depends on which precision the baseline happened to pass at, most of all at t = 1.0.
- With ancillas: two pairs of circuits, at t = 0.21 and t = 0.5, 2 ancillas, order 4. Nothing with 1 or 3 ancillas, and nothing at t = 1.0.
- The swap network and the snake order were not combined with the transform, and no other fermion encoding was tried.
- No circuit was tuned at the family-style times 0.64 and 0.74.
- Timings are from a laptop shared with other jobs. A tuning took from under a minute to 6.5 minutes.

## What is still to run

- `uv run --frozen --group dev python spikes/tv_grid.py tune rowmajor --time 0.74 --order 4`, then `tune ffft --time 0.74 --order 4 --under rowmajor` and `general --time 0.74`, a few minutes each, if the family-style time is preferred to 0.5.
- `uv run --frozen --group dev python spikes/tv_grid.py tune rowmajor-share --time 0.5 --order 4 --ancillas 1 --steps 3` and the same for `ffft-share`, to see what one ancilla gives under the 2,300 cap.
- `calibration/calibrate_caps.py` at 9 qubits on the pinned runner, before any ancilla cap is set.

## What would make a retry worthwhile

- **A lattice whose hopping part has no exact transform:** a grid 4 sites wide, or disordered hopping. Then the strings and the cost of the basis change would be what an entry has to weigh. A 3 x 4 grid is 12 qubits, with no room for ancillas, and a 4 x 4 grid is over the 12 qubits the verifier simulates.
- **A fermion encoding as the lever,** if the suite ever allows a task's unitary to be given up to an encoding with ancillas, which the present check of the whole unitary does not.
