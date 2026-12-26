---
title: "Issue 304, second round: mixtures of Clifford+T words per rotation, against the H4 frontier and on the 100-qubit tasks checked by a bound"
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
