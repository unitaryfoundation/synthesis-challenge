---
title: "Issue 304: a rotation-count molecular task, and a channel check for partially randomized formulas"
date: 2026-12-25
author: "@MathysRennela"
task: "molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3, molecular-evolution.lih-8q-controlled-t0.63-eps1e-3, molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Questions

https://github.com/unitaryfoundation/synthesis-challenge/issues/304 asks two questions, and this note answers each with a go or a no-go. It also covers the randomised step of https://github.com/unitaryfoundation/synthesis-challenge/issues/317 (its fourth item: one fixed sample of a partially randomised formula).

- **(a) A rotation-count molecular task.** Would a small molecular task scored by non-Clifford rotation count, or by T-count with each rotation costed by a fixed rule, rank the methods differently from the three scored molecular tasks, which rank synthesized T gates?
- **(b) Partially randomized formulas.** Could the verifier soundly check a product formula whose large terms are deterministic and whose small terms are sampled, qDRIFT-style? What could a static verifier certify about it, and could such a formula beat the frontier at ε = 1e-3?

Papers, each checked against the arXiv API on 2026-12-25 (id, title, authors):

- arXiv:2603.22778, "Enabling Chemically Accurate Quantum Phase Estimation in the Early Fault-Tolerant Regime via Unitary Weight Concentration", Kanasugi, Toshio, Maruyama and Oshima: the source of issue 304's motivation.
- arXiv:2503.05647, "Phase estimation with partially randomized time evolution", Günther, Witteveen, Schmidhuber, Miller, Christandl and Harrow.
- arXiv:1811.08017, "A random compiler for fast Hamiltonian simulation", Campbell (qDRIFT).
- arXiv:1612.02689, "Shorter gate sequences for quantum computing by mixing unitaries", Campbell, and arXiv:1612.01011, "Turning Gate Synthesis Errors into Incoherent Errors", Hastings: the mixing lemma used below.

## Criteria, committed before any build or measurement

Known by then: the two issues, the entries of the three molecular tasks and their figures from `cli/synth.py history`, `fieldnotes/2026-12-23-high-precision-clifford-rz.md` (on the lattice families the two counts rank formulas alike, and differ on grouping), `fieldnotes/2026-12-25-kit-absent-families.md` (one seeded sample of a sparsified S2 formula passes on H4 at 73,092 T, a looser one does not, and pure qDRIFT cannot pass), and the papers above. No entry had been re-read as a Clifford+Rz circuit and no randomized circuit had been built for this note.

### (a) A rotation-count molecular task

**What is measured.** Every entry of the three scored molecular tasks (H4, LiH controlled, stretched N₂; 22 entries with the baselines) is re-read as a Clifford+Rz circuit with the same error, without re-tuning:

- Each maximal single-qubit run of its `circuit.txt` is written as its exact 2×2 unitary U = C · Rz(a) H Rz(b) H Rz(c), with C one of the 24 single-qubit Cliffords chosen to need the fewest non-Clifford angles. An angle within τ of a multiple of π/2 is snapped to it (a Clifford). An angle that is then an odd multiple of π/4 is a T. Every other angle is an arbitrary rotation and keeps its exact value.
- τ is the first of 1e-3, 1e-4, 1e-5 and 0 for which the snapped circuit passes `cli/check_rz.py` (the trusted verifier on the task with its gate set changed to Clifford+Rz). At τ = 0 the circuit is the original unitary, so every entry passes at some τ.
- Each entry then has, from its passing Clifford+Rz circuit:
  - **R_up**, its rotation count: the number of non-Clifford angles, a T counting as one rotation, as the Clifford+Rz path of `README.md` counts it;
  - **R_low**, the number of runs with at least one non-Clifford angle, which no rewriting of those runs alone can go below;
  - **F_up** and **F_low**, the fixed-rule T-count: each arbitrary rotation costs 54 T (3 log2(10⁵) + 4, a gridsynth word at 1e-5) and each T costs 1. F_up sums every angle; F_low costs a run 54 if it holds an arbitrary angle and its number of T otherwise.
  - **T**, the T-count of the entry's receipt, from the verifier's count on `circuit.txt`.

**Ranking.** On each task, a pair of entries (A, B) is significant on T-count when T(A) ≤ 0.95 T(B), the significance bar of `suite/suite.json`. The pair is **robustly reversed** under the rotation count when R_up(B) ≤ 0.95 R_low(A): B wins even with the count least favourable to it. The same with F_up and F_low for the fixed rule. The T-count leader is the entry with the lowest T on the task.

**Go for (a) if, on at least one of the three tasks, under R or under F:**

- **A1, the leader changes:** some entry B has R_up(B) ≤ 0.95 R_low(leader) (or the same with F); or
- **A2, the order changes:** at least a quarter of the significant pairs are robustly reversed.

**No-go otherwise.** The note reports every entry's T, R_low, R_up, F_low, F_up and τ, and for each task the leader under each count.

### (b) Partially randomized formulas

**What would be checked.** An entry would be a circuit whose factors are either fixed Clifford+T circuits D_m or **mixture factors** Φ_m: a finite list of Clifford+T circuits U_{m,j} with probabilities p_{m,j}, one of which is drawn afresh each time the block runs. The averaged channel is Φ = D_M ∘ Φ_M ∘ ... ∘ Φ_1 ∘ D_0. The prototype certifies ½‖Φ − 𝒱‖◇ ≤ ε, with 𝒱 the target unitary channel, by this bound:

- for each mixture factor, W_m is the unitary polar factor of the mean Ū_m = Σ_j p_{m,j} U_{m,j}, with each U_{m,j} given the global phase closest to the ideal exponential of its sampled term; b_m = ‖Ū_m − W_m‖ and a_m = max_j ‖U_{m,j} − W_m‖;
- Ŵ = D_M W_M ... W_1 D_0, a unitary, and d = min_φ ‖Ŵ − e^{iφ}V‖, the board's own metric;
- the certificate is B = d + Σ_m (b_m + a_m² / 2), and the entry passes when B ≤ 0.98 ε.

The note proves the bound. For a circuit with no mixture factor B = d, the present check.

**What is built.** On H₄ (`molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3`, 184 terms), after Günther et al.: the terms with |c| ≥ θ max |c| are deterministic, in the kit's greedy commuting groups; the rest, H_R with one-norm λ_R, form one more group of the formula. S2 and S4 are both tried. Each factor exp(-i s H_R) becomes n samples, each a mixture factor over the strings of H_R with p_j = |c_j| / λ_R, applying exp(-i sign(c_j) τ P_j) with τ = λ_R s / n, every sample with the same word. The rotations are gridsynth words, one precision for the deterministic words and one for the sampled word. θ, the steps, the samples per unit time and the two precisions are scanned; the cheapest circuit with B ≤ 0.98 ε is kept. That choice uses the task's error, so such an entry would be `instance_specific`.

**Ranked figures of a mixture.** T-count: the largest over the circuits the mixture can draw (every sample has the same word, so here it is one number). T-depth: an upper bound over the support, the T-depth of the fixed part plus the T-count of every sampled word. Ancillas: 0.

**Go for (b) if all of these hold:**

- **B1, sound:** the bound is proved in this note, and on at least 50 random small instances (3 and 4 qubits, with synthesized words and exact ones), B is never below a lower bound on ½‖Φ − 𝒱‖◇ computed from the exact superoperator: half the trace distance between the Choi states of Φ and 𝒱.
- **B2, affordable:** on H₄ the whole check of the kept circuit takes at most 10 times the wall time of `verify/verify.py` on the task's frontier entry on the same machine, and under 3 GB.
- **B3, frontier:** no entry on the board matches or beats the kept circuit on all three of T-count, the T-depth bound, and ancillas.
- **B4, the randomness pays:** its T-count is at most 95% of that of the same construction with θ = 0 (every term deterministic, no mixture factor), tuned the same way and checked by the verifier.

**No-go otherwise.** The note then says which failed and by how much.

**Also reported, not deciding:**

- **One seeded sample checked as one unitary,** the present rule: whether one draw of the kept formula passes `cli/synth.py new ... --dry-run`, and its figures. This answers whether a seeded sample is a sound and simpler first step.
- **Mixing the words.** A channel check also admits mixtures of words for one rotation (arXiv:1612.02689, arXiv:1612.01011), which affect every task, randomized or not. The note estimates their effect from word T-counts; it builds none.
