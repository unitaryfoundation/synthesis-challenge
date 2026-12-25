---
title: "Pilot: would a 3 x 3 grid of spinless fermions rank a lever the board does not have? Criteria only, nothing measured yet"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

The board has no task with Jordan-Wigner strings across a two-dimensional lattice. `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` built spinless fermions with hopping 1 and nearest-neighbour repulsion 2 (the t-V model) on an open 3 x 3 grid, Jordan-Wigner, row-major, 9 qubits and 36 terms, in `spikes/v03_candidates.py`. It found that the model fits the caps and recommended it as one task. It measured Suzuki formulas of orders 2 and 4 with one grouping only: at t = 0.21, the spectral rule's time, fourth order with 1 step, T-count 15,672 and T-depth 8,680 without ancillas, 11,190 and 4,188 with 2.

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
