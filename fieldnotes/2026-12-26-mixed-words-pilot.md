---
title: "Issue 304, second round: mixtures of Clifford+T words per rotation are a go against the H4 frontier (20,887 T, 23.5% below it) and cut every 100-qubit baseline by 47 to 50%, a no-go there only on the wording of one exactness check"
date: 2026-12-26
author: "@MathysRennela"
task: "molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3, lattice-evolution.heisenberg-ring-100q-t100-eps1e-3, lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3, lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3, lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Questions

`fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md` closed both questions of https://github.com/unitaryfoundation/synthesis-challenge/issues/304 with a no-go. It also estimated that a channel check would pay most through mixtures of words for one rotation, which it did not build. The maintainer approved two pilots of that idea. Each gets a go or a no-go below.

- **Pilot A, against a frontier.** Does a mixture of words per rotation still pay against an entry whose words were chosen so that their coherent errors cancel the formula's?
- **Pilot B, the 100-qubit tasks checked by a bound.** There, word errors add linearly. How much T do mixtures save with each baseline's formula unchanged?

**Scope.** `README.md` ("Scope") excludes mixed-unitary (probabilistic) synthesis from the board today. Nothing here is an entry, and a go would open a separate issue for a rules decision by a maintainer. No trusted file changes.

**A mixture** for one rotation is a finite list of Clifford+T words U_j with probabilities p_j. One word is drawn afresh and independently each time the rotation runs. Every guarantee below is about the averaged channel under those draws. None covers one fixed draw or a draw reused.

Sources, each checked against the arXiv API on 2026-12-25:

- arXiv:2203.10064, "Shorter quantum circuits via single-qubit gate approximation", Kliuchnikov, Lauter, Minko, Paetznick and Petit. This is the reference for mixed-diagonal synthesis (its Problem 3.11). I opened the abstract and Table 1 of the HTML version. Its Clifford+T fits for random angles, with ε in "diamond distance", are 3.02 log₂(1/ε) + 1.77 (mean) for diagonal words and 1.52 log₂(1/ε) − 0.01 (mean) or 1.54 log₂(1/ε) + 6.85 (max) for mixed-diagonal ones.
- arXiv:2604.21333, "pygridsynth: A fast numerical tool for ancilla-free Clifford+T synthesis", Yamamoto and Yoshioka. pygridsynth 2.0.0 is in the shared environment and has a mixed-synthesis mode (`pygridsynth/mixed_synthesis.py`). That mode approximates randomly perturbed copies of a general unitary and mixes them by a linear program on the Pauli transfer matrix.
- arXiv:1612.02689, Campbell, and arXiv:1612.01011, Hastings, for the mixing lemma.
- arXiv:2605.31544, Bothe, Sünderhauf, Witham, Campbell and Blunt, for small angles, where the identity is a free element.

## Criteria, committed before any build or measurement

Known by then:

- the two notes named above;
- the research report behind this round, which estimates a 37% cut against plain-gridsynth entries, no figure against the frontier, and about 50% on the 100-qubit baselines;
- the entries and figures of the tasks below, from `cli/synth.py history`;
- `notes/h4-chain-8q-fitted-angles-word-choice.md`: 680 rotations, fitted angles that take the formula's exact-rotation error to 7.30e-4, and words chosen to reach 9.978e-4;
- the source of pygridsynth's mixed mode, read but not run.

Nothing had been built or run for this note.

### The certificate, shared by both pilots

For one rotation slot with ideal unitary W, a mixture (U_j, p_j) and any phase given to each U_j, write E_j = U_j − W and Ē = Σ_j p_j E_j. The proof of the earlier note gives

  ½‖Φ − 𝒲‖◇ ≤ δ := ‖Ē‖ + ½ Σ_j p_j ‖E_j‖²

for its averaged channel Φ. That note then bounded Σ_j p_j‖E_j‖² by a², the largest term; this note keeps the sum, which the same lines prove. Each U_j is given the phase that puts W†U_j in SU(2) with a non-negative trace.

- **Probabilities** are dyadic, p_j = n_j / 2^40 with integers n_j summing to 2^40. They are exact as doubles and sum to exactly 1.
- **Pilot A (simulated task).** W_k is the polar factor of the mean of slot k, and Ŵ is the circuit with every slot replaced by its W_k. The certificate is
  - B = d(Ŵ) + Σ_k δ_k, with d the board's phase-invariant distance to the target unitary;
  - the entry would pass when B plus the suite's `numerical_margin` (1e-10, plus 1e-14 per gate of the longest circuit the mixture can draw) is at most 0.98 ε = 9.8e-4.
- **Pilot B (bound tasks).** W is the term's exact rotation e^{-icZ}, and the formula is the baseline's. The certificate is
  - steps × (formula_bound + Σ_terms (δ_term + slack_term)), with formula_bound from `verify/certified.py` unchanged;
  - slack_term = WORD_SLACK + 24 U × (length of the longest word of the mixture), three times the per-letter allowance of `word_slack`, for the 2×2 products, the sum and the square.
- **Exact check of δ (Pilot B).** On 1,000 random mixtures from the generator below (random angles, random budgets), the exact half diamond distance of the single-qubit channel must lie between a lower bound and δ. The lower bound is half the trace distance between the Choi states. The exact value is the maximum, over input states with reduced state ρ, of half the trace norm of (√ρ ⊗ I) J (√ρ ⊗ I), where J is the Choi matrix of the difference. This function is concave in ρ, so a local maximum over the Bloch ball is the maximum. It is cross-checked against the SCS diamond-norm SDP of pygridsynth on 50 of the 1,000.
- **Soundness of B (Pilot A).** On at least 50 random 3- and 4-qubit circuits whose slots are replaced by mixtures from the same generator, B must never be below the Choi lower bound of the exact averaged superoperator.

**Ranked figures of a mixture.**

- T-count: the most over the circuits the mixture can draw, which is the sum over slots of each slot's largest T-count.
- T-depth: the T-depth of the circuit in which every slot holds its element with the most T gates. A run's T-depth is its T-count, and the layered T-depth does not decrease when a run gains T gates, so this circuit has the largest T-depth of any draw.
- Ancillas: those of the original circuit.

### The generator, shared by both pilots

For a target W close to Rz(φ), the candidates are:

- gridsynth words (pygridsynth 2.0.0 through `baselines/baselines.py`) for Rz(φ + o), over a fixed set of offsets o and precisions η;
- the words for Rz(φ ∓ π/4) followed by T or T†;
- the words for −φ conjugated by X;
- each of these conjugated by S, Z and S†, which turns its error about the z axis at no T cost;
- for |φ| below the loosest precision, the identity and the Cliffords.

A linear program then chooses the probabilities. It makes the mean's non-identity part, relative to W, exactly zero, so that the polar factor of the mean is W. Under that constraint it minimises δ, using only candidates of at most a given T-count. The T-count cap is raised until δ meets the slot's budget. pygridsynth's own mixed mode is run on 20 random angles as a comparison; it does not decide.

### Pilot A: against the H4 frontier

**Task and entry.** `molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3` and its frontier, `submissions/h4-chain-8q-fitted-angles-word-choice/` (27,298 T, T-depth 5,247, no ancilla, error 9.978e-4).

**Slots.** Every maximal single-qubit run of its `circuit.txt` that holds a T gate is a slot, written as C₁ G C₂, with C₁ and C₂ single-qubit Cliffords and G the unitary closest to a Z rotation. Everything outside the slots is kept gate for gate.

**Tuned means.**

- Each slot's target W_k is G_k's Z rotation, times a small X and Y rotation, under the same Cliffords: three free parameters per slot.
- They are fitted to minimise d(Ŵ), starting from the frontier's own words. The fit uses a linearised minimax of the eigenphases of V†Ŵ, with a trust region, and keeps each slot's X and Y part at most half its loosest candidate precision.

**Budget.** Each slot gets a cost curve, its least T-count for each δ_k. One Lagrange multiplier allocates Σ_k δ_k ≤ 9.8e-4 − d(Ŵ) − margin across slots, at the least total T-count.

**Go for A if all of these hold:**

- **A1, sound:** the soundness check above holds.
- **A2, certified:** B plus the margin is at most 9.8e-4.
- **A3, the cut:** the T-count (largest over draws) is at most 21,838, at least 20% below 27,298.
- **A4, the depth:** the T-depth is at most 5,509, within 5% above 5,247.

**No-go otherwise,** with the failing part and by how much.

**Also reported, not deciding:**

- **A plain entry.** The same construction around `submissions/h4-chain-8q-diagonalised-groups/` (65,812 T, T-depth 13,620): its slots, with means equal to each slot's own Z rotation and no fit. Its cut is measured against its own T-count and against the 37% estimate.
- **The fit alone.** B with exact rotations at the fitted means, d(Ŵ), which bounds what any word choice could reach.
- **The Heisenberg 10-qubit chain.** This is optional, and run only if time allows.

### Pilot B: the 100-qubit tasks checked by a bound

**Tasks.** The five named in the brief: `lattice-evolution.heisenberg-ring-100q-t100-eps1e-3`, `lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3`, `lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3`, `lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3` and `lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3`. A sixth task is checked by a bound, `lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3`, which the brief did not count. It is measured the same way and does not decide.

**Construction.**

- For every committed baseline of each task, the formula stays exactly as filed: factors, coefficients, order and steps.
- Each term's word is replaced by a mixture for the same rotation. Its δ_term + slack_term must be at most that word's `word_error` + `word_slack`, the same per-rotation budget, so the certificate cannot exceed the baseline's.
- A task's figure is the cut on its lowest-T committed baseline; every baseline is reported.

**Go for B if all of these hold:**

- **B1, the cut:** the T-count falls by at least 40% on at least 3 of the five tasks, each with its certificate at most 0.98 ε.
- **B2, exact δ:** the exact check of δ above holds on all 1,000 mixtures.
- **B3, time:** the whole check takes at most 1.2 times the time of `verify/certified.py`'s `certify` on the same baseline, run back to back on the same machine. The whole check means parsing, every mixture's δ, and the unchanged formula bound.

**No-go otherwise,** with the failing part and by how much.

**Also reported, not deciding:** for each task's lowest-T baseline, what the freed word budget buys when it goes into the formula instead. The step count is lowered to the fewest that still certify, with mixtures resynthesised for the rescaled angles at one budget per word, and the T-count is reported.

## Setup

- **Code.** `spikes/issue304_mixed.py` runs every measurement below. `tests/test_issue304_mixed.py` checks the following:
  - the Clifford split of a run keeps its unitary;
  - mixtures are dyadic, meet their budget and have the target as the polar factor of their mean;
  - δ is never below a word's own error;
  - the exact distance is right on full dephasing, full depolarising and a single T;
  - the Choi bound, the exact distance and δ come in that order;
  - the certificate is never below the exact channel on small circuits;
  - the dense simulator agrees with the earlier pilot's;
  - with every word kept, the mixed check equals `verify/certified.py`'s `certify`.
- **Read at** `main` commit 56dde0e on 2026-12-26. Words come from pygridsynth 2.0.0 through `baselines/baselines.py`, the shared environment's version.
- **Machine.** A shared machine of 8 cores, with a load average of 20 to 50 during these runs. Light runs were capped at 3 GB. The timing runs went under the shared heavy-work lock, capped at 6 GB, and peaked near 150 MB. Times are wall times under that load.
- **Simulator check.** The spike's dense simulator gives `submissions/h4-chain-8q-fitted-angles-word-choice/` an error of 9.978e-4 with its own words, the verifier's figure.

## The generator, measured

The 1,000 mixtures of the exact check had random angles and budgets log-uniform in 1e-12 to 1e-4. Against them, one gridsynth word was taken at the same budget (precision = budget, so its half diamond distance is within budget too).

- **T-count.** A least-squares fit of the largest T-count in each mixture's support gives 1.57 log₂(1/budget) − 1.2. One word gives 3.04 log₂(1/budget) + 2.1. Mixtures took 37% to 57% of the single word's T, 48.6% on average.
  - The cut is 50.5% at budgets of 1e-12 to 1e-10 (56.2 against 113.7 T) and 52.6% at 1e-6 to 1e-4 (24.9 against 52.6).
  - Against the δ actually reached, the fit is 1.53 log₂(1/δ) − 2.4. Kliuchnikov et al.'s Table 1 has 1.54 log₂(1/ε) + 6.85 for the largest T of their mixed-diagonal words. I did not establish whether their ε is the full diamond norm or half of it, so the constants do not compare; the slopes agree.
- **Support.** 986 mixtures have four words and 14 have three.
- **pygridsynth's own mixed mode** was run on 20 random angles, at ε = 1e-3 and 16 perturbations. Its mixtures have 16 words each, with a largest T-count of 97.7 on average and δ from 4.9e-7 to 6.1e-7. At each of those δ, this generator needs 31.2 T, and one gridsynth word needs 65.0.
  - The mode approximates every perturbed copy as a general unitary, through an Euler decomposition into two gridsynth rotations and a third rotation (`approximate_one_qubit_unitary`). That makes it a poor fit for a Z rotation.
  - Its linear program also matches the Pauli transfer matrix, not the mean, so its mixtures are not mean-exact.

## Pilot A: against the H4 frontier

**The means.** Each of the frontier's 680 slots was refitted, starting from the frontier's own words. The fit took the error of Ŵ, the circuit with exact means, through these values:

| Means | d(Ŵ) |
|---|---:|
| the frontier's words themselves | 9.978e-4 |
| their Z rotations alone, x = y = 0 | 8.894e-4 |
| fitted, 2p-norm with p = 4, 8, 16 | 5.707e-4, 5.341e-4, 5.189e-4 |

- **How far the means moved.** No angle moved by more than 1.1e-4 rad, and no X–Y part exceeded 1.6e-4, against the bound of 3e-4 per component. The frontier's note gives 7.30e-4 for its own fitted angles with exact rotations, so the fit's X and Y parts and the start from the chosen words buy about a further 30%.
- **Budget.** That left 9.8e-4 − 5.189e-4 = 4.61e-4 for the mixtures. The Lagrange allocation spent 4.604e-4 of it, 6.8e-7 per slot on average.

| Circuit | T-count (largest over draws) | T-depth (largest over draws) | Certificate or error | Ancillas |
|---|---:|---:|---|---:|
| frontier, `submissions/h4-chain-8q-fitted-angles-word-choice/` | 27,298 | 5,247 | error 9.978e-4 | 0 |
| mixtures at the fitted means | **20,887** | **3,928** | B = 9.7932e-4, + margin 7.2e-10 | 0 |
| mixtures at the words' Z rotations, no fit | 22,484 | 4,325 | B = 9.7989e-4 | 0 |
| one seeded draw of the first, as one circuit | 18,651 | 3,836 | error 4.35e-2, fails | 0 |

- **The fitted mixtures.** Every slot mixes four words, with largest T-counts of 23 to 39 per slot and 30.7 on average, against the frontier's 40.1. Its B is d = 5.189e-4 plus Σδ = 4.604e-4. The longest drawable circuit has 61,617 gates, which sets the margin.
- **Where the cut comes from.** Of the 6,411 T saved, mixing alone accounts for 4,814 (17.6%), at the frontier's own Z rotations. Re-fitting the means accounts for the other 1,597.
  - A fitted mean with X and Y parts is a unitary that no single word reaches exactly, but a mixture's mean does.
  - Whether a deterministic search would also gain from these means was not measured.
- **One draw fails.** The single draw has 43 times ε, as the earlier note found for a random formula. The certificate covers the averaged channel with fresh draws, never one fixed circuit.

**A1, soundness, measured.** There were 60 random circuits: 30 at 3 qubits and 30 at 4, with 2 to 8 slots, mixtures at budgets of 1e-5 to 3e-3, and targets offset so that d > 0. B was never below the Choi lower bound of the exact averaged superoperator. B was 1.04 to 1.97 times that bound, median 1.43.

**The plain entry, not deciding.** `submissions/h4-chain-8q-diagonalised-groups/` has 1,252 slots, and its words' Z rotations give d = 7.069e-4. Mixtures around them, with no fit, take it from 65,812 T to **42,280 T (−35.8%)**, at 33.8 T per slot, and from 13,620 to 8,719 T-depth, with B = 9.787e-4. The earlier note estimated 37% for this case. Against the frontier, the same construction gives 17.6% without the fit and 23.5% with it.

**Verdict on A: go.**

- **A1 holds:** B is never below the exact channel's lower bound, on 60 instances.
- **A2 holds:** B plus the margin is 9.7932e-4, at most 9.8e-4.
- **A3 holds:** 20,887 T is 23.5% below 27,298, past the 20% bar (at most 21,838).
- **A4 holds:** a T-depth of 3,928 is 25% below 5,247, inside the +5% allowed (at most 5,509).

So mixtures still pay against an entry whose words cancel the formula's error, by less than against plain words (23.5% against 35.8%). Without the re-fitted means it would be a no-go (17.6%).

## Pilot B: the 100-qubit tasks checked by a bound

Every rotation of every committed baseline got a mixture at its own word's budget, and every one of them was cheaper than the word it replaces. The formulas are unchanged.

| Task | Baseline | T-count | Mixed | Cut | T-depth | Mixed |
|---|---|---:|---:|---:|---:|---:|
| Heisenberg ring | `baseline-heisenberg-ring-100q-suzuki4-11216-steps-certified` (lowest T) | 3,333,350,336 | 1,714,724,512 | 48.6% | 54,689,216 | 28,668,096 |
| Heisenberg ring | `baseline-heisenberg-ring-100q-suzuki4-certified` | 3,464,707,648 | 1,773,896,712 | 48.8% | 56,673,384 | 29,348,324 |
| Heisenberg chain | `baseline-heisenberg-chain-100q-bm4-certified` (lowest T) | 1,654,072 | 858,102 | 48.1% | 27,230 | 14,518 |
| Heisenberg chain | `baseline-heisenberg-chain-100q-suzuki4-certified` | 2,558,232 | 1,359,612 | 46.9% | 42,264 | 23,340 |
| TFIM 10×10 | `baseline-tfim-10x10-100q-suzuki4-certified` | 2,025,040 | 1,064,200 | 47.4% | 35,360 | 18,496 |
| Hubbard 10×5 | `baseline-hubbard-10x5-100q-suzuki4-certified` | 18,419,620 | 9,306,800 | 49.5% | 2,271,580 | 1,146,814 |
| Schwinger | `baseline-schwinger-truncated-100q-bm4-certified` (lowest T) | 1,776,816 | 918,888 | 48.3% | 33,960 | 18,312 |
| Schwinger | `baseline-schwinger-truncated-100q-suzuki4-certified` | 2,337,192 | 1,211,130 | 48.2% | 44,964 | 24,183 |
| Hubbard chain, not deciding | `baseline-hubbard-chain-100q-bm4-certified` (lowest T) | 2,041,632 | 1,045,368 | 48.8% | 65,376 | 33,498 |
| Hubbard chain, not deciding | `baseline-hubbard-chain-100q-suzuki4-certified` | 3,018,176 | 1,525,472 | 49.5% | 96,576 | 48,496 |

**Certificates of the lowest-T baselines.** Each is the formula bound computed by `verify/certified.py`, plus the mixtures' δ and slack, run in full:

| Baseline | Present certificate | Mixed certificate | Time, present / mixed (s) |
|---|---:|---:|---|
| TFIM | 9.799e-4 | 8.641e-4 | 37.9 / 37.5, 37.1 / 35.9 |
| Hubbard 10×5 | 9.464e-4 | 9.165e-4 | 368.6 / 327.7, 269.3 / 203.0 |
| Heisenberg ring (11,216 steps) | 9.760e-4 | 9.271e-4 | 109.0 / 116.1, 94.0 / 93.8 |
| Schwinger (BM4) | 9.580e-4 | 6.845e-4 | 41.5 / 33.0, 40.0 / 51.3 |
| Heisenberg chain (BM4) | 9.474e-4 | 7.717e-4 | 57.9 / 64.1, 59.6 / 76.0; again 53.8 / 44.4, 43.7 / 45.6, 44.1 / 51.8 |
| Hubbard chain (BM4), not deciding | 9.648e-4 | 9.063e-4 | 115.2 / 95.4, 97.7 / 99.8 |

- **Every certificate falls.** Each term's δ + slack is at most its word's error + slack, so no certificate can rise. Most fall, because a mixture's T-count moves in whole steps and the cheapest one meeting the budget often undershoots it.
- **The other baselines.** Their certificates were not run in full. The same argument puts each at or below the baseline's own.
- **Timing noise.** Under the machine's load, the times of the same check vary by up to 30% between runs. So the part that mixtures change was also timed alone, in a separate run: every term's δ + slack against every word's error + slack.
  - That part costs 0.9 to 2.4 s per file, 0.5 to 1.4 s more than the words it replaces.
  - Against present checks of 37 to 370 s, the overhead is 1.4% (TFIM) to 1.8% (Schwinger), and below 1% on Hubbard 10×5.

**B2, the exact check of δ, measured.** On all 1,000 mixtures, the Choi lower bound never exceeded the exact value; the exact value was at most 1.0009 times the bound. On 977 of them the exact value was at most δ. On the other 23, it came out above δ:

- by at most 2.6e-16 in absolute terms, and at most 6.5e-4 relative, at δ as small as 1.7e-13;
- each time three orders of magnitude below that mixture's slack term, which is at least 3.6e-13;
- at 40 digits (mpmath, `recheck`), δ was above the objective at the maximiser in all 23.

Across all 1,000, δ was at most 1.011 times the exact value, with a median of 1.0000006: the bound is close to tight. The SCS SDP agreed with the exact value to within 7.0e-4 relative on the 50 cross-checked.

**Verdict on B: no-go as pre-registered, and only through B2's wording.**

- **B1 holds:** the cut is 48.6%, 48.1%, 47.4%, 49.5% and 48.3% on the five tasks, against a bar of 40% on three. Each mixed certificate is at most 0.98 ε.
- **B2 fails as written,** on 23 of 1,000 mixtures by at most 2.6e-16. The criterion compared the exact value with δ alone. It should have compared it with δ + slack_term, the quantity the certificate adds, which the 23 clear by 1,000 times their excess. Both values are computed in doubles from the same word matrices, and the earlier note's B1 test allowed a relative 1e-9 for the same reason. The criterion is left as committed, so the verdict follows its letter.
- **B3 holds:** the mixed check took 0.83 to 1.19 times the present one, as the median of back-to-back repeats. The 1.19 is the Heisenberg chain's first timing, and its second gave 1.03. Single pairs reached 1.28 under load, but the terms the mixtures change cost under 2% of the check.

**Freed budget in the formula, not deciding.** For each lowest-T baseline, the step count was lowered to the fewest that still certify, with one budget for every word:

| Baseline | Steps | T-count, mixed at the same steps | Fewest steps that certify | T-count there | Certificate |
|---|---:|---:|---:|---:|---:|
| TFIM | 17 | 1,064,200 | 17 | 1,061,140 | 8.807e-4 |
| Hubbard 10×5 | 53 | 9,306,800 | 52 | 9,286,160 | 9.481e-4 |
| Schwinger (BM4) | 6 | 918,888 | 5 | 870,080 | 9.612e-4 |
| Hubbard chain (BM4) | 9 | 1,045,368 | 9 | 1,032,084 | 9.207e-4 |
| Heisenberg ring (11,216 steps) | 11,216 | 1,714,724,512 | 11,216 | 1,720,601,696 | 9.224e-4 |
| Heisenberg chain (BM4) | 7 | 858,102 | 7 | 855,288 | 7.821e-4 |

The freed budget buys at most 5.3% more (Schwinger, one step fewer). These formulas already sit just above the step count where their bound alone passes, so the words' share of ε is what mixing shrinks, and that share was 11% (Hubbard chain) to 50% (Schwinger) of ε on these baselines to begin with. Mixing cuts every baseline almost uniformly, by 47% to 50%, so it reorders none of the baselines on any task. The entry `submissions/heisenberg-chain-100q-fitted-splitting/` was not measured.

## What a go means here

Pilot A is a go, and Pilot B clears its two measures of size and cost, so the question passes to a maintainer: should the board admit mixed-unitary synthesis? `README.md` ("Scope") excludes it today. Admitting it would take these changes:

- **A verifier path for channels.**
  - On simulated tasks: B = d(Ŵ) + Σ δ, which needs one dense run with each mixture replaced by the polar factor of its mean.
  - On bound tasks: δ + slack in place of each word error, under 2% of the check's time here.
  - A grammar for a mixture: its words and their dyadic probabilities.
- **Separate task ids.** Mixtures cut every unitary entry tried here by 18% to 50%: 23.5% on the H4 frontier, 35.8% on a plain H4 entry, 47% to 50% on every 100-qubit baseline. On one frontier, they would rank the rules rather than the methods. So they belong on mixed-unitary variants of existing tasks, with their own history. That is why the proposal is a new set of tasks, filed as https://github.com/unitaryfoundation/synthesis-challenge/issues/366.

## What changed after the criteria, and why

- **The fit's method.** The criteria named a linearised minimax of the eigenphases with a trust region. The fit used L-BFGS-B on the 2p-norm of the centred eigenphases of V†Ŵ, raising p through 4, 8 and 16 towards their spread, with box bounds instead of a trust region.
  - The bounds were 3e-4 on each of x and y, and 0.05 rad on the angle shift.
  - 3e-4 is stricter than the committed limit, half the loosest precision (2.4e-3), which is 1.2e-3.
  - The start is the frontier's own words, as committed. The gradient is exact for the angle, and first-order for the X and Y parts.
  - A first run was stopped after the dense simulator was made faster (matrix products and merged CNOT stretches). The fitted means come from the second run.
- **The generator's constants.**
  - Pilot A used one fixed set of precisions for every slot, 2.4e-3 down to 3e-4. Pilot B used 2, 1.4, 1 and 0.7 times √budget, adding 0.5 and 0.35 times √budget when those found nothing.
  - The offsets were −η, 0 and +η.
  - The identity and the Cliffords join the candidates when |φ| is below 4 times the loosest precision, not below the loosest precision itself.
  - In Pilot B a word is kept as it is when no mixture is cheaper. That happened for none of the 2,169 distinct rotations of the ten baselines.
- **δ in plain Python.** After the mixtures of Pilot B were chosen, δ was rewritten to multiply four complex numbers per letter, as `word_error` does, instead of numpy matrices, so that the timing is fair. The two agree to 4e-16 absolute. Every certificate and time in the tables uses the plain-Python δ.
- **Measured besides the criteria:**
  - the 40-digit recheck of the 23 mixtures;
  - the timing of the changed terms alone (`cost`);
  - the frontier's mixtures without the fit;
  - one seeded draw;
  - a second timing of the Heisenberg chain BM4, on a quieter machine: its median ratio was 1.03, against 1.19 in the first timing.
- **The plain entry's words run** was stopped once for the machine's load and rerun from the start.

## What this does not show

- **Not an entry.** Nothing here is a submission. One drawn circuit of the H4 mixture fails at 43 times ε. The rules admit no channel.
- **The fit's share.** Of Pilot A's cut, 1,597 T come from re-fitting the means and 4,814 from mixing. A deterministic word search at the fitted means was not tried, and could recover part of the fit's share for a unitary entry.
- **One frontier.** Pilot A was run on H4 alone; the optional Heisenberg 10-qubit member was not tried. Its frontier, like H4's, chooses words for cancellation, so a smaller cut than on plain entries is the expectation, not a measurement.
- **Floating point.**
  - For the simulated task, the certificate's floating-point allowance is the suite's `numerical_margin`, not a rounding analysis of the spike's simulator.
  - For the bound tasks, slack_term follows the argument of `word_slack`, tripled. It is not separately proved.
- **T-count is the largest over draws.** A mixture's expected T-count is lower, and resource estimates usually quote that one; it is not reported here.
- **Timings were taken on a loaded machine.** The back-to-back ratios vary by up to 30% between repeats. The changed terms alone cost under 2% of the check.

## Reproducing

From the repository root, each command under a memory cap; `--workers` runs that many processes:

```sh
python spikes/issue304_mixed.py exact --mixtures 1000 --workers 2 --out exact.json
python spikes/issue304_mixed.py recheck exact.json
python spikes/issue304_mixed.py pygs --angles 20 --eps 1e-3 --M 16
python spikes/issue304_mixed.py bound baseline-heisenberg-chain-100q-bm4-certified --workers 3 --out mix.json
python spikes/issue304_mixed.py time baseline-heisenberg-chain-100q-bm4-certified mix.json --repeat 2
python spikes/issue304_mixed.py cost baseline-heisenberg-chain-100q-bm4-certified mix.json
python spikes/issue304_mixed.py steps baseline-heisenberg-chain-100q-bm4-certified --table mix.json --workers 2
python spikes/issue304_mixed.py slots h4-chain-8q-fitted-angles-word-choice --out slots.json
python spikes/issue304_mixed.py fit slots.json --rho 3e-4 --iterations 40 --out fit.json
python spikes/issue304_mixed.py words fit.json --workers 3 --out words.json
python spikes/issue304_mixed.py allocate fit.json words.json --out alloc.json
python spikes/issue304_mixed.py draw fit.json alloc.json --seed 1
python spikes/issue304_mixed.py soundness --instances 60
```

`fit --plain` gives the means without the fit, as used for the plain entry, `submissions/h4-chain-8q-diagonalised-groups/`. The same `bound`, `time`, `cost` and `steps` commands run on each baseline in the tables.
