---
title: "Issue 304: no-go on a rotation-count molecular task, which keeps the T leaders first, and on a channel check for partially randomized formulas, which is sound and cheap but saves 8.5% on H4"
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

## Setup

- **Code.** `spikes/issue304_pilot.py` runs every measurement below; `tests/test_issue304_pilot.py` checks that the re-reading keeps each run's unitary, that a re-read at τ = 0 has the verifier's error, that the certificate of a circuit with no mixture is the board's error, and that the certificate is never below the exact channel's Choi distance on small systems.
- **Read at** `main` commit 7f3bb5f on 2026-12-25. The entries and their T-counts are those of `cli/synth.py history` that day.
- **Machine.** Every run under a 3 GB cap, on a shared machine of 8 cores with a load average near 20. Times are wall times under that load.

## (a) A rotation-count molecular task

Every entry passed `cli/check_rz.py` after re-reading, at the τ in the table: 1e-4 for every LiH and N₂ entry and for three on H₄, 1e-5 for the three public-compiler entries on H₄, and 0 for `submissions/h4-chain-8q-fitted-angles-word-choice/`. That entry sits at 9.98e-4, and its words were chosen so that their errors cancel the formula's, so any snapping raises its error past ε (2.30e-3 at τ = 1e-3, 1.42e-3 at 1e-4, 1.006e-3 at 1e-5). At τ = 0 each of its runs is written with all three Euler angles.

| Task | Entry | T | R_low | R_up | F_low | F_up |
|---|---|---:|---:|---:|---:|---:|
| H₄ | `h4-chain-8q-fitted-angles-word-choice` | 27,298 | 680 | 2,040 | 36,720 | 110,160 |
| H₄ | `h4-chain-8q-diagonalised-groups` | 65,812 | 1,252 | 1,252 | 67,608 | 67,608 |
| H₄ | `h4-chain-8q-multirate-error-budget` | 66,024 | 1,252 | 1,252 | 67,608 | 67,608 |
| H₄ | `baseline-h4-chain-8q-multirate` | 66,864 | 1,267 | 1,267 | 68,418 | 68,418 |
| H₄ | `h4-chain-8q-qiskit-default` | 94,281 | 1,898 | 2,041 | 91,950 | 99,402 |
| H₄ | `h4-chain-8q-tket-default` | 95,998 | 1,779 | 1,779 | 96,066 | 96,066 |
| H₄ | `h4-chain-8q-pyzx-default` | 99,666 | 1,818 | 1,818 | 98,172 | 98,172 |
| LiH | `lih-8q-orbrot-duhamel-mitm` | 7,082 | 253 | 515 | 13,662 | 27,810 |
| LiH | `lih-8q-diagonalised-groups` | 17,156 | 345 | 345 | 18,630 | 18,630 |
| LiH | `lih-8q-diagonal-center-error-budget` (and its `-fanout`, `-fanout1`) | 17,516 | 345 | 345 | 18,630 | 18,630 |
| LiH | `lih-8q-qiskit-default` | 19,274 | 443 | 451 | 21,802 | 22,234 |
| LiH | `lih-8q-tket-default` | 19,654 | 406 | 406 | 21,924 | 21,924 |
| LiH | `baseline-lih-8q-commuting-groups` (and `-ancilla-fanout`) | 19,688 | 409 | 409 | 22,086 | 22,086 |
| LiH | `lih-8q-pyzx-default` | 20,934 | 411 | 411 | 22,194 | 22,194 |
| N₂ | `n2-stretched-10q-fitted-multirate-pairs` | 17,384 | 552 | 1,118 | 29,808 | 60,372 |
| N₂ | `baseline-n2-stretched-10q-layered-pairs` (and `-1-ancilla`) | 35,264 | 1,148 | 2,324 | 61,992 | 125,496 |
| N₂ | `baseline-n2-stretched-10q-layered` (and `-1-ancilla`) | 58,936 | 1,132 | 1,132 | 61,128 | 61,128 |

Entries in one row have the same counts; they differ in ancillas and T-depth, which these counts leave out. Only the Qiskit entries have runs whose angles are exact T gates (204 on H₄, 40 on LiH).

**Verdict on (a): no-go, under both counts.**

- **A1 fails on all three tasks.** The T-count leader keeps the lead: no entry has R_up at most 0.95 of the leader's R_low (646 on H₄, 240 on LiH, 524 on N₂; the nearest are 1,252, 345 and 1,132), nor F_up at most 0.95 of its F_low.
- **A2 fails on all three tasks.** Of 16, 33 and 8 significant pairs, the rotation count robustly reverses 0, 1 and 0, and the fixed rule none. The one reversal is between two public compilers on LiH: Qiskit has 8% fewer T gates than PyZX but 443 rotations against 411.

**What the two counts do see.**

- **The leaders lead on rotations first.** At R_low the T leader of each task needs 680 against 1,252, 253 against 345, and 552 against 1,132 for the runner-up method. Fitted angles, an orbital rotation and fitted rates cut rotations, and that is most of their T lead. The rest is word choice: F_low, which prices every rotation at a gridsynth word, is 1.35 times the T-count of the H₄ leader, 1.93 times on LiH and 1.71 times on N₂, against 0.98 to 1.13 for the entries whose words are plain gridsynth rotations.
- **The upper count reorders the top, through the words alone.** Counted at R_up, the H₄ and LiH leaders fall behind entries with plain rotations (2,040 against 1,252; 515 against 345), because each of their meet-in-the-middle words is a general single-qubit unitary, three angles as written. That says how this re-reading counts their words, not what a rotation entry of the same method would cost, which is why the criteria ask for both bounds.
- **Parity pairs lose their gain.** The pairs baselines on N₂ have 40% fewer T gates than the layered ones, but the same rotations at R_low (1,148 against 1,132) and twice as many at R_up. A paired rotation is one parity-controlled gate from axis words: it saves T gates and no rotations, as `fieldnotes/2026-12-23-high-precision-clifford-rz.md` found for bond blocks on the lattice families. On H₄, LiH and N₂, 1, 3 and 4 significant pairs become ties at R_low. A rotation board would hide these gains; it would not rank a new method first.

So a molecular task scored by rotations, or by T-count with a fixed price per rotation, would rank the same leaders first on these three molecules, and would mostly erase distinctions the T board draws. It would not reward a method the T board misses.

## (b) Partially randomized formulas

### What a static verifier can certify

Three objects can be checked, and each certifies something different.

- **One seeded sample, checked as one unitary.** This is the present rule (`FAQ.md`: one fixed circuit), and it needs no change. It certifies that circuit's own worst-case error, which is sound. But a sample's error is that of one draw, not of the method: the guarantees of qDRIFT and of Günther et al. are for the average over draws. Below, the seed-1 draw of the kept formula has an error of 1.66e-2, 17 times ε, while its averaged channel is certified within 9.8e-4.
- **A mixture, checked as a channel.** The certificate B bounds half the diamond distance between the averaged channel and the target. Operationally: for every input state, entangled with any reference system, and every measurement, the outcome probabilities differ from the ideal ones by at most B, provided each run of the block draws its samples afresh and independently of everything else. The errors of k independent uses add up to at most kB, as unitary errors do. It certifies nothing about any one circuit of the support, which can be far from the target (17 ε above), and nothing when one draw is reused: k repetitions of one sample are not k independent uses.
- **The exact diamond distance** would need a semidefinite program on a 2^16-dimensional Choi matrix at 8 qubits. The bound makes it unnecessary.

### The bound, and why it holds

Take one mixture factor, elements U_j with probabilities p_j, and any unitary W. Write E_j = U_j − W and Ē = Σ_j p_j E_j. For a state ρ of the system and a reference, with every operator acting as X ⊗ I,

- Φ(ρ) − WρW† = ĒρW† + WρĒ† + Σ_j p_j E_j ρ E_j†, so by Hölder's inequality ‖Φ(ρ) − WρW†‖₁ ≤ 2‖Ē‖ + Σ_j p_j ‖E_j‖² ≤ 2b + a². Half of that is b + a²/2. This is the mixing lemma of Hastings (arXiv:1612.01011) and Campbell (arXiv:1612.02689).
- Channels compose subadditively: ‖Φ₂Φ₁ − Ψ₂Ψ₁‖◇ ≤ ‖Φ₂ − Ψ₂‖◇ + ‖Φ₁ − Ψ₁‖◇, since every channel has diamond norm 1. The fixed factors D_m are the same on both sides, so the mixture factors add their b_m + a_m²/2.
- For two unitaries, ŴρŴ† − V′ρV′† = (Ŵ − V′)ρŴ† + V′ρ(Ŵ − V′)† with V′ = e^{iφ}V, so half their diamond distance is at most ‖Ŵ − V′‖ for every φ, and so at most d.

So B ≥ ½‖Φ − 𝒱‖◇. Any W_m and any phases of the elements give a valid bound; the polar factor and the phase alignment only make it small. With no mixture factor B = d, the present error. For a unitary circuit half the diamond distance is never above d, so a channel check in this metric admits every circuit the present check admits, and no more.

**B1, measured.** On 60 random instances (30 at 3 qubits and 30 at 4, 5 to 9 terms, S2 or S4, 1 to 44 samples; 45 with gridsynth words at 3e-3 to 9e-2 and 15 with exact rotations), B was never below the Choi lower bound. B was 1.25 to 2.99 times that bound, median 1.83. The Choi distance is itself a lower bound on the diamond distance, so the bound is within a factor of 3 of the true error on these instances, or closer.

**B2, measured.** On H₄, checking the kept circuit (simulating the 20 elements of its one distinct mixture, the polar factor and the norms, then the fixed part with its 32 slots) took 39.6 s in one run and 34.6 s in another. `verify/verify.py` on the frontier entry, `submissions/h4-chain-8q-fitted-angles-word-choice/`, took 117 s and 33.8 s in runs at about the same times. The ratios are 0.34 and 1.02, against the bound of 10. The whole spike run, synthesis included, peaked at 235 MB, the verifier at 113 MB. A mixture that repeats is computed once (S2 gives every sample here the same τ), so the cost is one dense simulation per distinct element and one SVD per distinct mixture, on top of the present simulation. This prototype is a plain dense simulator; the verifier's own would carry Clifford layers faster.

### The partially randomized formula on H₄

Only 20 of H₄'s 184 terms are below 3% of the largest coefficient, with λ_R t = 0.028. Raising θ to 5% makes 60 terms random but takes λ_R t to 0.31, and to 1.31 at 10%. The averaged channel's noise grows as λ_R² t² / N for N samples, so beyond 3% the samples cost more than the deterministic rotations they replace. With exact rotations, at S2 and 4 steps and τ ≤ 1e-3:

| θ | random terms | λ_R t | samples | deterministic rotations | formula error d | sampling noise | B |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 | 1,348 | 5.73e-4 | 0 | 5.73e-4 |
| 0.01 | 16 | 0.015 | 16 | 1,236 | 5.73e-4 | 2.2e-5 | 5.95e-4 |
| 0.03 | 20 | 0.028 | 32 | 1,204 | 5.72e-4 | 4.6e-5 | 6.18e-4 |
| 0.05 | 60 | 0.312 | 316 | 884 | 5.71e-4 | 4.2e-4 | 9.94e-4 |

Removing the small terms leaves the formula error almost unchanged: they add little Trotter error, but each costs a rotation in every factor of its group. S2 needs 4 steps at every θ (3 steps give 1.02e-3 with exact rotations). S4 at one step needs 1,676 rotations at θ = 0 and 1,536 at θ = 0.01.

Synthesized, every circuit then took the loosest of 3e-5, 2e-5, 1.5e-5, 1e-5, 7e-6, 5e-6, 3e-6 and 2e-6 for which B ≤ 0.98 ε:

| Circuit | Precision | Check | Error or B | T-count | T-depth | Ancillas |
|---|---:|---|---:|---:|---:|---:|
| partially randomized, θ = 0.03, S2, 4 steps, 32 samples | 1e-5 | certificate | 9.76e-4 | 65,000 | at most 21,242 | 0 |
| the same with θ = 0, every term deterministic | 1e-5 | receipt, passed | 9.45e-4 | 71,064 | 27,706 | 0 |
| the seed-1 draw of the first, as one circuit | 1e-5 | receipt, failed | 1.66e-2 | 65,000 | 21,192 | 0 |
| frontier, `submissions/h4-chain-8q-fitted-angles-word-choice/` | | | | 27,298 | 5,247 | 0 |
| `submissions/h4-chain-8q-diagonalised-groups/` | | | | 65,812 | 13,620 | 0 |
| baseline, `submissions/baseline-h4-chain-8q-multirate/` | | | | 66,864 | 55,946 | 0 |
| best `general`, `submissions/h4-chain-8q-qiskit-default/` | | | | 94,281 | 59,751 | 0 |

The certificate's B is d = 9.30e-4 plus 4.6e-5 of sampling noise. Every sample is the same word, so the T-count is the same for every draw. S4 at one step was stopped at its loosest precision: 81,384 T at θ = 0 and 75,678 at θ = 0.03 already, and a tighter precision only adds T gates.

**Verdict on (b): no-go.**

- **B1 holds:** the bound is proved above, and never fell below the exact channel's lower bound.
- **B2 holds:** the check costs about as much as the present one.
- **B3 fails:** the frontier entry has 58% fewer T gates and 75% less T-depth, with no ancilla. The kept circuit has fewer T gates than every other H₄ entry, but `submissions/h4-chain-8q-diagonalised-groups/` has less T-depth, so it would join the board's set of undominated points only if the frontier entry were not there.
- **B4 holds:** 65,000 is 91.5% of 71,064, so the random part pays, by 8.5%.

So the randomness works on H₄, as the papers say it should, but it moves no ranking: the small terms carry too little of the cost at 8 qubits.

**Issue 317's randomized step.** Its fourth item asks for one fixed sample of a partially randomized formula, checked in the worst-case norm. The seed-1 draw above fails at 17 ε. `fieldnotes/2026-12-25-kit-absent-families.md` found that a sparsified S2 formula passes as one sample only when 4 of the 184 terms are random, at 73,092 T. Neither moves the frontier, so neither is an entry. Stochastic Zassenhaus expansions (arXiv:2501.13922, Peetz and Narang) were not tried.

### Mixing the words: what else a channel check admits

The same check admits a mixture of several words for one rotation, which turns a word's coherent error δ into an error of order δ² (arXiv:1612.02689). That needs no randomized formula and applies to every entry of every simulated task. An estimate, not a build: the deterministic circuit above has 1,348 words at 1e-5, 52.7 T each, inside the 4.1e-4 that its formula error leaves. Spread as δ'²/2 per rotation, that budget allows δ' ≈ 7.8e-4, where gridsynth words cost 33.2 T on average over 40 random angles, against 53.1 at 1e-5. That is about 44,500 T, a cut of some 37%, four times what the random terms give. A channel check would therefore change the ranking of every task through the words, before any randomized formula. Restricting mixtures to samples of Hamiltonian terms with one fixed word would exclude this, but only by a rule about the circuit's form.

## Reproducing

From the repository root, each command under a memory cap on a shared machine:

```sh
python spikes/issue304_pilot.py reread --out rows.json
python spikes/issue304_pilot.py rank rows.json
python spikes/issue304_pilot.py soundness --instances 60
python spikes/issue304_pilot.py scan --thetas 0 0.01 --max-steps 6 --taus 1e-3 3e-3 1e-2
python spikes/issue304_pilot.py tune --theta 0.03 --formula S2 --steps 4 --tau-max 1e-3
python spikes/issue304_pilot.py build --theta 0.03 --formula S2 --steps 4 --tau-max 1e-3 --precision 1e-5 --seed 1 --out sample.json
python spikes/issue304_pilot.py deterministic --formula S2 --steps 4 --precision 1e-5 --out deterministic.json
```

The two gate lists then go to `cli/synth.py new ... --gates ... --dry-run --json` for the receipts in the table.

## What changed after the criteria, and why

- **A faster exact path.** The scan with exact rotations computes each deterministic factor from matrix exponentials and each element from cos τ I − i sin τ P, instead of simulating gates. `tests/test_issue304_pilot.py` checks that both give the same B to 1e-10. The first scan, through gates, was stopped after 8 rows for time; its rows agree with the second.
- **A narrower scan.** The scan was cut to S2 at 1 to 5 steps and S4 at one step for θ ≥ 0.03, after S4 at 2 to 6 steps gave formula errors below 6e-6 with 3,036 to 9,876 rotations, against 1,204 to 1,348 for S2 at 4 steps. θ = 0.05 and 0.1 were not synthesized. At 0.1 the sampling noise alone is 1.66e-3 at τ ≤ 1e-3. At 0.05 the best exact row, S2 at 5 steps and 315 samples, has B = 7.90e-4 with 1,411 rotations, so its words would need about half the error of those at θ = 0.03 on 15% more rotations.
- **Groups.** With every term deterministic, the spike's groups now follow the kit's rule for three groups (`research/kit/groups.py`), so that θ = 0 is `formulas.circuit` exactly. H₄ has 13 to 16 groups at every θ used, so no H₄ figure changed.
- **The seeded draw.** The first version drew a fresh random number for each comparison in one draw; it now makes one call per draw, as `research/kit/randomised.py` does. The fix came before the seeded sample above was drawn.
- **The time of the check** counts the simulation of the mixture's elements as well as the certificate; the first timing counted the certificate alone.

## What this does not show

- **(a) re-reads circuits tuned for T gates; it does not re-tune them for rotations.** With exact rotations the whole of ε goes to the formula, so an entrant on a rotation task would take fewer steps or other angles. The re-read counts are what the present methods give as they stand, an upper bound on what they would give after tuning. The fitted entries in particular would be refitted with exact rotations.
- **R_up overcounts axis words.** A run that is a meet-in-the-middle axis word is a general single-qubit unitary and counts three angles, where a circuit written for rotations would spend two on the axis, or fold the axis into the next rotation. R_low is the count that no rewriting of the runs alone can beat; the truth for a re-tuned method lies between, or below R_low if it merges rotations across two-qubit gates.
- **(b) was measured on H₄ alone,** with one construction (Günther et al.'s split into deterministic and sampled terms, without their phase-estimation analysis) and S2 or S4 over the kit's greedy groups. A formula with a better deterministic part, such as the fitted angles of the frontier entry, could take the same random part; the random part saved 6,064 T here, a fifth of the frontier's whole T-count.
- **The check was timed at 8 qubits only.** At 10 qubits each dense simulation costs about 16 times more, as it does for the present verifier. The prototype has no floating-point margins; the verifier would add them as it does for `numerical_margin` in `suite/suite.json`.
- **The mixed-word figure is an estimate** from word T-counts and the rule δ'²/2 per rotation; no mixture of words was built or certified.

## What would make a retry worthwhile

- **(a)** A cost model in which rotations are not synthesized from T gates, stated by someone who works with one, with its error budget, time and size; and entries tuned for rotations rather than re-read. Even then the measurement above says what to expect on these three molecules: the T ranking is a rotation ranking with word choice on top. A molecular rotation task would rank by whatever cuts rotations (orbital rotations, fitted angles, fitted rates), and those already lead the T board. The issue's source, Kanasugi et al., costs analog rotations on the STAR architecture; a task built for that model would need its error budget for a rotation, which this note does not have.
- **(b)** A molecule where most of λ sits in many small terms. On H₄ only 20 of 184 terms are below 3% of the largest coefficient, and the next 40 bring λ_R t to 0.31, where sampling costs more than it saves. Larger active spaces, which `fieldnotes/2026-12-24-relevance-and-scale.md` puts out of reach of simulated tasks, are where Günther et al. report orders-of-magnitude gains and where Kanasugi et al. (20 to 50 spatial orbitals) work. On a simulated task, a channel check is worth a new look only once a maintainer has decided whether mixed words belong on the board, since they give four times the gain and touch every task.
- **For issue 317,** a randomized method that passes as one fixed sample would need a sample error that falls faster than λt / √N, such as the symmetrised or derandomised samplers `fieldnotes/2026-12-25-kit-absent-families.md` names.

No submission was opened: no circuit here moves a frontier, and the partially randomized circuit is a channel the present rules do not admit.
