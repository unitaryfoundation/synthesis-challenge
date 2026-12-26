---
title: "Issue 304: would a track scored by the STAR architecture's angle-weighted rotation cost reorder the lattice methods?"
date: 2026-12-26
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3, lattice-evolution.heisenberg-ring-100q-t100-eps1e-3, lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3, lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3, lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3, lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3, lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3, lattice-evolution.heisenberg-chain-10q-f1-t0.4-eps1e-3, lattice-evolution.hubbard-chain-10q-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/304 asked whether a rotation-count task would rank methods differently from the T-count board. `fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md` answered no for a plain rotation count, or for a fixed T price per rotation, on the three molecules. A cost that depends on the angle is the one case it left open. This pilot asks:

- **Would a track scored by the STAR architecture's angle-weighted rotation cost reorder the lattice methods enough to be worth a task?**
- **In particular, do second-order or qDRIFT formulas, whose angles add up to only λt, land on that track's frontier, where the T board puts fourth-order formulas first?**

## Sources, opened for this note

Each id was checked against `export.arxiv.org/api/query` on 2026-12-26 (title and authors).

- **Kanasugi, Toshio, Maruyama and Oshima, arXiv:2603.22778 (v3), HTML and PDF.** The text was read in Sections V.1 and V.2, Appendix E.2.1 and Appendix F. Fig. 12 (PDF page 48) was viewed and digitized.
  - **Eq. 38:** a rotation R_P(θ) = e^{iθP} has the logical error P_L(θ) = α_RUS(θ) · θ · p_ph.
  - **Eq. 39:** the circuit's total is P_total = Σ_j α_RUS(θ_j) |θ_j| p_ph.
  - **Eq. 40:** the sampling overhead of probabilistic error cancellation is γ² ≃ e^{4 P_total}.
  - **Eq. 43:** runtime counts clocks, C_total = Σ_j C_smm(θ_j).
  - **Eq. 44:** one shot takes C_total · d code cycles.
  - **Eq. 45:** time to solution is Σ_m e γ_m² N_m T_m.
  - **Fig. 12:** α_RUS(θ) and C_smm(θ) at d = 21, for p_ph = 1e-3 and 5e-4. Panels (a) and (b) are the "accuracy-prioritized" setting, in which the threshold θ_th is chosen per angle to minimize P_L. Panels (c) and (d) are the "speed-prioritized" setting.
  - **The paper's estimates assume p_ph = 1e-3 and a rotated surface code.**
- **Toshio, Kanasugi, Fujisaki, Oshima, Sato and Fujii, arXiv:2603.22891, "STAR-Magic Mutation" (HTML).** This is Kanasugi et al.'s Ref. 106, the source of α_RUS. Read in Sections I, III.4 and IV.
  - **Gate set:** STAR ver. 3 compiles to Clifford + T + φ. Its digital rotations are R_P(±π/8), the T gates, made by magic state cultivation. Every other angle is an analog rotation R_P(θ).
  - **Eq. 28** defines α_RUS. **Eq. 39** adds N_T · p_m for the T gates, with p_m = 2e-9 in its examples.
  - **Eq. 42:** for a first-order formula, P_total ≤ α_max λ T p_ph. The paper quotes α_max ≃ 0.1 at d = 21 and θ_th = 0.01.
  - **Eq. 44 (STAR ver. 1):** an angle-independent 2 · (2/15) p_ph per rotation.
  - **Section III.4** gives a magic state's preparation time as 10 clocks.
- **Akahoshi, Maruyama, Oshima, Sato and Fujii, arXiv:2303.13181 (HTML).** The original STAR architecture: an analog rotation with logical error 2p/15 + O(p²), independent of the angle (its Section IV and Appendix A).
- **Toshio, Akahoshi, Fujisaki, Oshima, Sato and Fujii, arXiv:2408.14848 (abstract only; no HTML exists).** A worst-case rotation error below O(|θ| p_ph).
- **Campbell, arXiv:1811.08017 (PDF).** qDRIFT: N rotations of angle λt/N, each on a term drawn with probability |c_j|/λ. The half-diamond error is at most 2λ²t²/N · e^{2λt/N} (Eq. 10, App. B, Eq. B12, and subadditivity).

**Angle convention.** The sources write R_P(θ) = e^{iθP}. A board term (P, c) applied for a time τ is e^{-icτP}, so its STAR angle is |cτ|. The verifier's RZ(φ) is e^{-iφZ/2}, so its STAR angle is |φ|/2.

## Criteria, committed before any measurement

**Known when this was written:**
- the two notes above, `fieldnotes/2026-12-24-relevance-and-scale.md` and the sources;
- an outside estimate that the 100-qubit formula entries have angle sums of 1.54 to 1.96 λt;
- Fig. 12, digitized below.

No lattice entry had been re-read as a Clifford+Rz circuit. No construction had been built, and no STAR cost had been computed for any circuit.

### Cost models

Every model uses p_ph = 1e-3, the sources' baseline.

**Reduction.** An angle is first reduced to its distance from the nearest multiple of π/4, θ_red = |remainder(θ, π/4)| ∈ [0, π/8]. The multiple of π/4 is a Clifford, which is free. An angle with θ_red within 1e-9 of π/8 is a T gate, a digital rotation. Every other angle with θ_red > 1e-12 is an analog rotation.

**M3, the deciding model: STAR ver. 3 as Kanasugi et al. cost it.**
- **An analog rotation:**
  - error P_L(θ) = α_acc(θ) · θ_red · p_ph;
  - time C(θ) = C_acc(θ) clocks.
  - α_acc and C_acc are the blue (p_ph = 1e-3) points of Fig. 12(a) and 12(b), digitized below. They are interpolated linearly in log θ and log value.
  - Below 1e-7, each is held at its first value. Above 0.1, P_L and C are held at their values at 0.1: both curves are flat there, since such angles go to T-gate synthesis.
- **A T gate:** error p_m = 2e-9, and 10 clocks, a magic state's preparation time.
- **The scalar.** The figure ranked is the source's time to solution, up to the factors a circuit does not change (the shot count N_m, the prefactor e, and d):
  - K = C_total · e^{4 P_total};
  - C_total = Σ C;
  - P_total = Σ P_L + N_T p_m.

**M1, the starting model: linear in the angle.** This model is reported, but it does not decide.
- An analog rotation has P_L = 0.1 · θ_red · p_ph, with α_max = 0.1 of arXiv:2603.22891.
- Every non-Clifford rotation, T gates included, takes one clock, so C_total = N_rot.
- T gates are as in M3.
- The scalar is again K = N_rot · e^{4 P_total}.

**M0: STAR ver. 1.** This model is reported, but it does not decide. It charges 4p_ph/15 for every rotation, whatever its angle, so it ranks by rotation count.

**What is left out.** Neither source gives a rotation depth: runtime is the serial clock sum (sequential Pauli-based computation). So no depth axis is used. Speed-prioritized panels (c) and (d) are not used: past θ = 1e-2 their p_ph = 1e-3 points lie under the 5e-4 points in the figure and cannot be read apart.

**Digitized α_acc and C_acc**, from Fig. 12(a) and 12(b), blue points. The x positions are the figure's grid of 4 per decade. The y values are read from marker centres against the axis ticks, to about ±5% for α and ±10% for C.

| θ | α_acc | C_acc | θ | α_acc | C_acc |
|---:|---:|---:|---:|---:|---:|
| 1.00e-7 | 0.0820 | 1.86 | 3.16e-4 | 0.0740 | 6.8 |
| 1.78e-7 | 0.0801 | 1.86 | 5.62e-4 | 0.0724 | 11.7 |
| 3.16e-7 | 0.0788 | 1.86 | 1.00e-3 | 0.0699 | 21.8 |
| 5.62e-7 | 0.0783 | 1.90 | 1.78e-3 | 0.0624 | 20.8 |
| 1.00e-6 | 0.0783 | 1.91 | 3.16e-3 | 0.0495 | 40.6 |
| 1.78e-6 | 0.0788 | 1.96 | 5.62e-3 | 0.0321 | 87 |
| 3.16e-6 | 0.0792 | 2.06 | 1.00e-2 | 0.0176 | 87 |
| 5.62e-6 | 0.0801 | 2.12 | 1.78e-2 | 0.00959 | 87 |
| 1.00e-5 | 0.0811 | 2.15 | 3.16e-2 | 0.00529 | 87 |
| 1.78e-5 | 0.0801 | 2.19 | 5.62e-2 | 0.00290 | 87 |
| 3.16e-5 | 0.0783 | 2.42 | 1.00e-1 | 0.00178 | 87 |
| 5.62e-5 | 0.0775 | 2.68 | | | |
| 1.00e-4 | 0.0757 | 3.3 | | | |
| 1.78e-4 | 0.0749 | 4.6 | | | |

### What is re-read

- **The 100-qubit tasks, all six, every entry (11).** A formula entry's angles are |c| for each term of each factor, times `steps`. The words are dropped: on a Clifford+Rz track each term is one exact rotation.
- **Five simulated lattice tasks, every entry (52):**
  - `hubbard-2x2-8q-uncontrolled` (12) and `hubbard-1x4-8q-controlled` (12);
  - `heisenberg-10q-uncontrolled` (7);
  - the 10-qubit members `heisenberg-chain-10q-f1` (12) and `hubbard-chain-10q` (9), each family's largest.
- **How a simulated entry is re-read.** It goes through the re-reading of `spikes/issue304_pilot.py`, unchanged:
  - each maximal single-qubit run becomes C · Rz(a) H Rz(b) H Rz(c);
  - angles are snapped at the first τ of 1e-3, 1e-4, 1e-5 and 0 for which `cli/check_rz.py` passes.
- **Two counts per simulated entry:**
  - **up:** every RZ of the re-read circuit, at STAR angle |φ|/2;
  - **low:** one rotation per run, at the run's distance to the nearest Clifford, min over the 24 Cliffords C of arccos(|tr(C†U)|/2).
  - Since P_L is non-decreasing and concave in θ (to be checked on the table), P_low is a lower bound on P_total for any rewriting of the runs alone. C_low is only optimistic, not a bound, because C is not subadditive.
  - A construction written in rotations has up = low.
- **T-count** comes from the verifier's count on the entry's circuit, as on the board.

### What is built

Each construction has exact rotations, and the whole of ε goes to the formula.

- **On every tested task, S2 (Strang) and S4 (Suzuki) are built.**
  - **On the simulated tasks:** with `research/kit/formulas.py` over its greedy groups and `ExactRz` of `baselines/baselines.py`, at the fewest steps whose `cli/check_rz.py` error is at most 0.98 ε.
  - **On the 100-qubit tasks:** with `certified_formula` of `baselines/baselines.py`, over the baselines' grouping and every choice of middle group. The steps are the fewest whose bound from `verify/certified.py` is at most 0.98 ε. That bound is expanded to order 3 for S2 and to the task's baseline order for S4.
  - **On the three 100-qubit tasks whose baselines include BM4** (the two chains and Schwinger), BM4 is built the same way.
- **qDRIFT on every uncontrolled task, from Campbell's bound.** N is the fewest rotations with 2λ²t²/N · e^{2λt/N} ≤ 0.98 ε, each of angle λt/N, where λ is the one-norm of H without its identity and conserved terms.
  - It is a channel, judged in half the diamond norm. The present rules do not admit it.
  - No circuit is needed: its cost follows from N and λt alone.
- **A construction over the work cap** is reported as such and left out.

### Ranking and verdict

On each task:

- **The T leader** is the entry with the lowest T-count; tied entries are all leaders.
- **A pair (A, B) is significant** when T(A) ≤ 0.95 T(B), the bar of `suite/suite.json`.
- **A pair is robustly reversed under a model** when K_up(B) ≤ 0.95 K_low(A).
- **The new frontier** is the set of items, entries at their low figures and constructions, that no other item matches or beats on both C_total and P_total.

**Go if, under M3, on at least one task:**

- **G1, the leader changes:** some entry B has K_up(B) ≤ 0.95 K_low(L) for every T leader L; or
- **G2, the order changes:** at least 25% of the significant pairs are robustly reversed;
- **and G3:** on that same task, an S2 or qDRIFT construction is on the new frontier.

**No-go otherwise.** The note reports, for every item, T, N_rot, the angle sum Σθ_red, P_total, C_total and K, under M3 and M1. It also gives the verdict M1 would give, and says so where the two disagree.

**Also answered, not deciding:**

- What such a task would need from the verifier.
- Whether its ε should be a STAR logical-error budget rather than ε = 1e-3 in the spectral norm, and how the two relate.

## Setup

- **Read at** `main` commit 56dde0e on 2026-12-26.
- **Code.** `spikes/star_track.py` does every measurement below, and `tests/test_star_track.py` tests the model, the counts, the low angle, qDRIFT's count and the criteria.
- **Machine.** A shared machine of 8 cores, with a load average of 40 to 48 during the runs.
  - The 100-qubit bounds ran under the shared heavy-work lock, capped at 6 GB, except the ring's (see the changes of method).
  - The simulated tasks ran under a 3 GB cap, three at a time.
  - Re-reading one entry at 10 qubits, with its checks through `cli/check_rz.py`, took three to eight minutes.
- **Re-reading.** All 52 simulated entries passed `cli/check_rz.py`: 43 at τ = 1e-3, 4 at 1e-4, 5 at 1e-5.
- **Constructions.** On the simulated tasks, S2 needs 6 to 39 steps and S4 needs 1 to 4. On the 100-qubit tasks:
  - S2 needs 72 to 805 steps, and 1,159,115 on the ring;
  - S4 needs 9 to 51, and 10,851 on the ring;
  - BM4 needs 5 to 9.
  - With exact rotations, S4 and BM4 need the same steps as their committed baselines, or a few percent fewer (10,851 against 10,996 on the ring): the words held a small part of ε.

## Results

### What the model does with an angle

Under M3 (`python spikes/star_track.py model`), P_L/θ is about 7.6e-5 per radian below θ = 1e-4. It falls to 1.8e-5 at 1e-2 and to 1.8e-6 at 0.1.

- **Large angles: almost a fixed error price.** Above about 5e-3, P_L is nearly a fixed price per rotation, 1.6 to 1.8e-7, because those angles go to T-gate synthesis.
- **Large angles: also a fixed time price.** C is 87 clocks above 5.6e-3.
- **Small angles: linear error, cheap time.** P_L is linear in the angle, as M1 assumes, and C is about 2 clocks.

So M3 does weigh the angle, but mostly through time, not error:

- Every task but the ring has P_total ≤ 0.027, so e^{4 P_total} ≤ 1.12, and K is within 12% of C_total.
- A long formula with small angles saves clocks per rotation, and pays for that with more rotations.

**The criteria's check of P_L fails slightly.** The criteria asked whether P_L is non-decreasing and concave. On the digitized table it is neither, by a little:

- P_L falls by up to 9.6% between 1e-2 and 5.6e-2.
- P(a + b) exceeds P(a) + P(b) by at most 1.5%.

Both are within the digitizing error. P_low is therefore a lower bound only to within about 11%, not exactly.

### The 100-qubit tasks

λt is the angle sum of S2 and qDRIFT in each table. Each table lists every item. Two columns are left out because they follow from the others: M3's C_total = K · e^{-4 P_total}, within 12% of K on every task but the ring, and M1's K = N_rot · e^{4 P_total}. `python spikes/star_track.py table` prints them all. A single figure means the low and up counts agree, which is always the case here. qDRIFT is a channel, which the present rules do not admit.

#### `heisenberg-chain-100q-t0.4-eps1e-3`

| Item | T | N_rot | Σθ | M3 P_total | M3 K | M1 P_total |
|---|---:|---:|---:|---:|---:|---:|
| `heisenberg-chain-100q-fitted-splitting` | 1567248 | 1.879e4 | 217 | 0.00306 | 1.396e6 | 0.0217 |
| `baseline-heisenberg-chain-100q-bm4-certified` | 1654072 | 2.192e4 | 217 | 0.00351 | 1.541e6 | 0.0217 |
| `baseline-heisenberg-chain-100q-suzuki4-certified` | 2558232 | 3.162e4 | 276 | 0.00514 | 2.320e6 | 0.0276 |
| `construction-BM4` |  | 2.192e4 | 217 | 0.00351 | 1.541e6 | 0.0217 |
| `construction-S2` |  | 1.883e5 | 141 | 0.00975 | 2.769e6 | 0.0141 |
| `construction-S4` |  | 3.162e4 | 276 | 0.00514 | 2.320e6 | 0.0276 |
| `construction-qDRIFT` |  | 4.045e7 | 141 | 0.0112 | 8.756e7 | 0.0141 |

#### `hubbard-chain-100q-t0.97-eps1e-3`

| Item | T | N_rot | Σθ | M3 P_total | M3 K | M1 P_total |
|---|---:|---:|---:|---:|---:|---:|
| `baseline-hubbard-chain-100q-bm4-certified` | 2041632 | 2.477e4 | 286 | 0.00421 | 1.987e6 | 0.0286 |
| `baseline-hubbard-chain-100q-suzuki4-certified` | 3018176 | 3.696e4 | 348 | 0.00648 | 3.178e6 | 0.0348 |
| `construction-BM4` |  | 2.477e4 | 286 | 0.00421 | 1.987e6 | 0.0286 |
| `construction-S2` |  | 1.886e5 | 168 | 0.0116 | 3.269e6 | 0.0168 |
| `construction-S4` |  | 3.465e4 | 348 | 0.00606 | 2.988e6 | 0.0348 |
| `construction-qDRIFT` |  | 5.747e7 | 168 | 0.0133 | 1.240e8 | 0.0168 |

#### `tfim-10x10-100q-t0.4-eps1e-3`

| Item | T | N_rot | Σθ | M3 P_total | M3 K | M1 P_total |
|---|---:|---:|---:|---:|---:|---:|
| `baseline-tfim-10x10-100q-suzuki4-certified` | 2025040 | 2.550e4 | 345 | 0.00444 | 2.258e6 | 0.0345 |
| `construction-S2` |  | 1.512e5 | 192 | 0.0128 | 3.409e6 | 0.0192 |
| `construction-S4` |  | 2.550e4 | 345 | 0.00444 | 2.258e6 | 0.0345 |
| `construction-qDRIFT` |  | 7.523e7 | 192 | 0.0152 | 1.617e8 | 0.0192 |

#### `hubbard-10x5-100q-t0.97-eps1e-3`

| Item | T | N_rot | Σθ | M3 P_total | M3 K | M1 P_total |
|---|---:|---:|---:|---:|---:|---:|
| `baseline-hubbard-10x5-100q-suzuki4-certified` | 18419620 | 2.030e5 | 687 | 0.027 | 8.684e6 | 0.0687 |
| `construction-S2` |  | 6.682e5 | 310 | 0.022 | 6.766e6 | 0.031 |
| `construction-S4` |  | 1.953e5 | 687 | 0.0264 | 8.542e6 | 0.0687 |
| `construction-qDRIFT` |  | 1.966e8 | 310 | 0.0244 | 4.227e8 | 0.031 |

#### `schwinger-truncated-100q-t0.38-eps1e-3`

| Item | T | N_rot | Σθ | M3 P_total | M3 K | M1 P_total |
|---|---:|---:|---:|---:|---:|---:|
| `baseline-schwinger-truncated-100q-bm4-certified` | 1776816 | 2.363e4 | 129 | 0.00338 | 1.317e6 | 0.0129 |
| `baseline-schwinger-truncated-100q-suzuki4-certified` | 2337192 | 2.961e4 | 174 | 0.00438 | 1.618e6 | 0.0174 |
| `construction-BM4` |  | 1.969e4 | 129 | 0.00293 | 1.179e6 | 0.0129 |
| `construction-S2` |  | 5.314e4 | 78.6 | 0.00421 | 1.284e6 | 0.00786 |
| `construction-S4` |  | 2.961e4 | 174 | 0.00438 | 1.618e6 | 0.0174 |
| `construction-qDRIFT` |  | 1.261e7 | 78.6 | 0.00631 | 2.749e7 | 0.00786 |

#### `heisenberg-ring-100q-t100-eps1e-3`

| Item | T | N_rot | Σθ | M3 P_total | M3 K | M1 P_total |
|---|---:|---:|---:|---:|---:|---:|
| `baseline-heisenberg-ring-100q-suzuki4-11216-steps-certified` | 3333350336 | 2.972e7 | 6.977e4 | 3.4 | 7.955e14 | 6.98 |
| `baseline-heisenberg-ring-100q-suzuki4-certified` | 3464707648 | 2.914e7 | 6.977e4 | 3.36 | 6.811e14 | 6.98 |
| `construction-S2` |  | 7.534e8 | 3.550e4 | 2.74 | 1.146e14 | 3.55 |
| `construction-S4` |  | 2.876e7 | 6.977e4 | 3.33 | 6.145e14 | 6.98 |
| `construction-qDRIFT` |  | 2.572e12 | 3.550e4 | 2.91 | 5.448e17 | 3.55 |

### The simulated lattice tasks

Every item's figures, on all five tasks, are in `spikes/star_track_tables.md`. They are printed from the measured rows in `spikes/star_track_rows.json`, because the full tables would take this note past its size cap. In those tables two figures joined by a dash are an entry's low and up counts.

The summary below gives M3 figures at the entries' low counts: K, and P_total. Every K is within 0.2% of its C_total. The nearest other entry's low K is 4% to 120% above the leader's.

| Task | T leader: T, K | S2: K, P | S4: K, P | qDRIFT: K, P |
|---|---|---|---|---|
| `hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3` | `hubbard-2x2-8q-ffft-hamming-weight`: 1,144, 3.89e+03 | 1.601e4, 3.19e-05 | 1.183e4, 2.28e-05 | 6.674e4, 0.000196 |
| `hubbard-1x4-8q-controlled-t0.28-eps1e-3` | `hubbard-1x4-8q-dst-hamming-weight`: 2,324, 1.022e4 | 2.544e4, 5.49e-05 | 2.027e4, 3.99e-05 | not built (controlled) |
| `heisenberg-10q-uncontrolled-t0.11-eps1e-3` | `heisenberg-10q-parity-blocks-word-choice`: 2,952, 9.28e+03 | 2.333e4, 4.8e-05 | 2.050e4, 4.01e-05 | 1.058e5, 0.000274 |
| `heisenberg-chain-10q-f1-t0.4-eps1e-3` | `baseline-heisenberg-chain-bm4-bond-blocks`: 12,240, 3.011e4 | 1.229e5, 0.000269 | 6.006e4, 0.000116 | 9.430e5, 0.00106 |
| `hubbard-chain-10q-t0.97-eps1e-3` | `hubbard-chain-family-fitted-splitting`: 10,312, 2.985e4 | 8.985e4, 0.000182 | 4.682e4, 9e-05 | 5.546e5, 0.000793 |

### The criteria, task by task

The table gives each criterion under M3 and, in brackets, under M1:

- **G1:** the entries B with K_up(B) ≤ 0.95 K_low of every T leader;
- **G2:** the robustly reversed pairs, out of the significant ones;
- **G3:** whether S2 or qDRIFT is on the (C_total, P_total) frontier.

| Task | T leader | K leader (low counts) | G1 | G2 | G3 |
|---|---|---|---|---|---|
| Heisenberg chain 100q | `heisenberg-chain-100q-fitted-splitting` | the same (the same) | none (none) | 0 of 3 (0 of 3) | no (S2) |
| Hubbard chain 100q | `baseline-hubbard-chain-100q-bm4-certified` | BM4, tied with the leader (the same) | none (none) | 0 of 1 (0 of 1) | no (S2) |
| Heisenberg ring 100q, t = 100 | `baseline-heisenberg-ring-100q-suzuki4-11216-steps-certified` | `construction-S2` (`construction-S2`) | `baseline-heisenberg-ring-100q-suzuki4-certified`, K 14% lower (none: 2% lower) | no significant pair | **S2** (S2) |
| TFIM 10 × 10 | the one baseline | the baseline and S4, tied (the same) | one entry | no pair | no (S2) |
| Hubbard 10 × 5 | the one baseline | `construction-S2`, 22% below the baseline (`construction-S4`) | one entry | no pair | **S2** (S2) |
| Schwinger 100q | `baseline-schwinger-truncated-100q-bm4-certified` | `construction-BM4` (the same) | none (none) | 0 of 1 (0 of 1) | no (S2) |
| Hubbard 2 × 2 | `hubbard-2x2-8q-ffft-hamming-weight` | the same (`hubbard-2x2-8q-ffft-splitting-word-choice`) | none (two entries) | 4 of 62 (7 of 62) | no (no) |
| Hubbard 1 × 4, controlled | `hubbard-1x4-8q-dst-hamming-weight` | the same (`hubbard-1x4-8q-dst-splitting-mitm`) | none (none) | 4 of 59 (0 of 59) | no (S2) |
| Heisenberg 10q | `heisenberg-10q-parity-blocks-word-choice` | the same (the same) | none (none) | 0 of 16 (0 of 16) | no (S2) |
| Heisenberg chain 10q-f1 | `baseline-heisenberg-chain-bm4-bond-blocks` | the same (the same) | none (none) | 2 of 60 (10 of 60) | no (S2) |
| Hubbard chain 10q | `hubbard-chain-family-fitted-splitting` | the same (the same) | none (none) | 4 of 34 (9 of 34, 26%) | no (S2) |

## Verdict: go by the criteria, on one task, and a no-go everywhere a STAR machine could run the circuits

**By the letter of the criteria, M3 gives a go, on the 100-qubit ring alone.** Two criteria hold there:

- **G1:** `submissions/baseline-heisenberg-ring-100q-suzuki4-certified/` has K = 6.81e14, against 7.96e14 for the T leader `submissions/baseline-heisenberg-ring-100q-suzuki4-11216-steps-certified/`. That is 14% lower.
- **G3:** S2 is on the new frontier, with P_total = 2.74 against 3.33 to 3.40 for the fourth-order formulas, and K = 1.15e14. That is 5.9 and 6.9 times lower than the two entries, and 5.4 times lower than S4 rebuilt with exact rotations (10,851 steps).

**On the other ten tasks, the go fails under M3.** G1 and G2 fail on all ten, and G3 holds only on the 10 × 5 Hubbard lattice.

- **No entry overtakes the T leader.**
- **Reversals are rare:** at most 4 pairs on any task, 12% at most (4 of 34 on the Hubbard chain member), against the bar of 25%.
- **S2 and qDRIFT are dominated** on every task but the 10 × 5 Hubbard lattice, where the task has only one entry, so neither G1 nor G2 can hold.

**What carries the go is not what the question was about.**

- **The ring sits outside the regime where STAR runs anything.**
  - Its P_total is 2.7 to 3.4. arXiv:2603.22891 (Eq. 40) asks for P_total ≲ 1. Kanasugi et al. stay below 0.33 for every instance they cost (their Sec. VI).
  - The sampling overhead e^{4 P_total} is 6 × 10^4 for S2 and 7 × 10^5 for the fourth-order entries. So K ranks circuits that would each need 10^4 to 10^6 times the shots.
  - At t = 100, λt is 35,500, and the source's own feasibility bound λT ≲ 1/(α_max p_ph) = 10^4 (arXiv:2603.22891, Eq. 43) is exceeded 3.5 times.
- **G1 on the ring reverses two entries of one method,** Suzuki 4 at 10,996 and 11,216 steps.
  - Their angle sums are equal, 1.96 λt.
  - The one with 2% fewer rotations has a P_total lower by 0.04, which e^{4P} turns into 14% of K.
  - This is a rotation-count effect amplified by the overhead, not a new method coming first.
- **Where the overhead is small (P_total ≤ 0.03 on all ten other tasks), the angle does not reorder the board.**
  - Under the digitized α_RUS(θ), large angles cost less error per radian, the opposite of the linear model.
  - So S4 or BM4 beats S2 on P_total on every task but the 2D Hubbard lattice and the ring, not only on clocks. For example:
    - Heisenberg chain 100q: BM4 has P_total 3.5e-3, S2 9.8e-3;
    - TFIM: S4 4.4e-3, S2 1.3e-2.
  - The one exception is the 2D Hubbard lattice:
    - S2 at 805 steps has a mean angle near 4.6e-4, against 3.5e-3 for S4. Its rotations cost 9 clocks on average, against 39.
    - It beats S4 there on both axes: C_total 6.2e6 against 7.7e6, and P_total 0.022 against 0.026.
    - With one entry on the task, that cannot reorder anything. A second-order formula would lead such a track, where the T board puts the fourth-order baseline first.
  - qDRIFT is dominated on every task, since its N is 10^2 to 10^4 times the rotations of any formula.

**Under M1, the linear model the pilot started from, the verdict would also be a go: G2 on the Hubbard chain member (9 of 34 pairs, 26%), with S2 on the frontier.** Three things qualify it:

- **What reorders is the rotation count.** P_total ≤ 0.013 on that task, so K = N_rot e^{4P} is within 5% of N_rot.
  - Eight of the nine reversals are Hamming-weight baselines, whose adder T gates M1 counts as rotations, losing to the parallel baselines with fewer rotations. The ninth is `submissions/hubbard-chain-bm4-paired-rotations/` losing to the BM4 parallel baseline.
- **S2 is on the M1 frontier on 10 of 11 tasks,** all but the 2 × 2 Hubbard plaquette, since it has the lowest angle sum, λt. The M1 verdict on the ring is no-go: its G1 margin there is 2%.
- **But M1's linear α contradicts the source's own curve** for every angle above about 1e-3, which covers almost all the board's rotations.

**So the answer to the question is no.** A track scored by STAR's angle-weighted cost would not put second-order formulas ahead on the board's tasks, where its own overhead is small. It would reorder only:

- where the overhead makes the circuits impractical on STAR, as on the ring;
- or, under a linear model the source does not support, through rotation count alone, which `fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md` already treated.

The criteria nonetheless say go. Per the repository's rule for a go that proposes a task, the proposal is filed as https://github.com/unitaryfoundation/synthesis-challenge/issues/371, with the recommendation not to open it in this form.

The issue states the proposal: a STAR figure on the ring with exact rotations, ranked by K with P_total and the rotation count beside it, and the verifier changes below.

## What a STAR track would need from the verifier

- **Exact rotations at 100 qubits.** `verify/certified.py` computes the bound from the coefficients alone; words enter only the word error and the T-count. A STAR task needs a formula whose terms carry no word, no word error in its check, and its figures computed from the coefficients.
- **Exact rotations on simulated tasks.** The Clifford+Rz format exists (`synthesis-circuit-rz 1`, the `CLIFFORD_RZ` gate set of `verify/verify.py` that `cli/check_rz.py` uses), but no task opens it. The verifier would add the reduction rule (mod π/4, a T at π/8) with a stated tolerance.
- **A pinned cost table, the weak point.**
  - α_RUS(θ) and C_smm(θ) exist only as a figure, for one code distance, two error rates and two threshold policies, and the sources expect finer tuning to lower them (arXiv:2603.22778, Sec. V.2).
  - A board would rank under a digitized table no source prints. That is model-specific in a way the T-count, a property of the circuit alone, is not.
- **Ranked figures:** K; P_total, also as a feasibility cap (P_total ≲ 1, arXiv:2603.22891, Eq. 40); and the rotation count. There is no depth figure, since both sources count clocks serially.

## ε: an accuracy, not a STAR logical-error budget

- **What P_total is.** After twirling, a rotation's logical error is a Pauli Z with probability P_L (arXiv:2603.22891, Eqs. 33–37). So it is P_L in half the diamond norm, and at most P_total over the circuit, by subadditivity.
- **Without error mitigation,** the circuit's error is at most ε_formula + P_total. On the 100-qubit tasks, P_total alone is 3 to 27 times ε = 1e-3 (2.9e-3 to 2.7e-2 under M3, outside the ring).
- **With probabilistic error cancellation,** as the sources assume, the estimates are unbiased for the noiseless circuit. The bias stays ε_formula, and the shots grow by e^{4 P_total}.
- **So ε should stay as it is:** the spectral-norm error of the noiseless Clifford+Rz circuit, all of it for the formula. P_total is a cost, ranked through K and capped for feasibility.
  - A STAR logical-error budget in place of ε would rank an overhead instead of a guarantee on the result.
  - It would also pass a circuit with a large formula error whenever its rotations were cheap.

## What changed after the criteria, and why

- **The middle group of S4 and BM4 at 100 qubits.** The criteria said every choice of middle group. Only the S2 search kept that.
  - **Why.** At a load of 40 to 48, one S4 expansion on the Heisenberg chain took 10 to 16 minutes; every middle would have held the shared lock for hours.
  - **What was used instead.** S4 and BM4 use the middle group of the committed baseline of the same formula on that task, or every middle where none is committed. Every 100-qubit task has a committed S4 baseline, and each of the three BM4 tasks a BM4 one, so no search fell back to every middle.
  - **Evidence that it matters little.** The first, stopped run found 12 steps at middles 0 and 1 of the Heisenberg chain, as at the committed middle 2. S2 found 287 to 291 steps over its three middles there, and 805 to 865 on the 2D lattice.
- **Which middle is kept.** Where several middles were tried, the one with the fewest rotations (steps × terms) is kept, which is not always the one with the fewest steps. On the Heisenberg chain S2 keeps 291 steps at middle 2 over 287 at middle 1.
- **The low angle of a run.** arccos(|tr(C†U)|/2) turned a Clifford run into a 2e-8 rotation by rounding. A test caught it before any entry was re-read; the spike now uses a stable atan2 form.
- **Where every item's figures are.** The criteria said the note reports every item. For the simulated tasks the full tables are in `spikes/star_track_tables.md` instead, because the note's size cap is 32 KB. Two derivable columns are also left out of the note's 100-qubit tables.
- **Ties on the frontier.** Re-read angles and summed coefficients differ in their last digits, so "matches or beats" is tested with a relative tolerance of 1e-9.
- **The ring ran outside the lock.** Other sessions held the lock for over an hour, so the ring's rows were computed as light work under the 3 GB cap (the S4 bound peaked near 130 MB, in 146 s), and the locked run was stopped before the ring.

## What this does not show

- **α_RUS and C_smm are read off a plot,** to about ±5% and ±10%.
  - The verdict on the ten tasks does not hang on that. The figures that decide it differ by factors of 1.2 to 3 (S4 or BM4 against S2 on P_total), and one ratio is 0.79 (S2 against S4 on the 2D lattice).
  - On the ring, G1's 14% margin is the narrowest figure: it is 0.04 in P_total, from a 2% difference in rotations.
- **One setting only:** accuracy-prioritized, p_ph = 1e-3, d = 21. A lower p_ph lowers the overhead, which narrows the ring's go. The speed-prioritized curves were not used.
- **The entries were re-read, not re-tuned for STAR.** An entrant would choose steps and groups for K; the constructions are tuned only for the bound.
- **No tuning of S2 for clocks.** Taking more steps than the fewest lowers each angle and can lower C_total, as on the 2D lattice. Nothing here searched for it.
- **The low count models a rewriting,** one rotation per run. It bounds P from below only to within 11%.
- **qDRIFT is costed from Campbell's bound,** not built.
- **K leaves out** the shot count of phase estimation and the code distance, which Kanasugi et al.'s time to solution also counts, as constants across circuits of one task.

## What would make a retry worthwhile

- A published table of α_RUS(θ) and C_smm(θ), or the authors' spline, for a board to pin.
- A task in the regime the sources cost: phase-estimation circuits at 20 to 50 orbitals with small angles (θ ≲ 1e-4), where P_L is linear in θ and the angle sum is what P_total counts. At the board's sizes and ε = 1e-3, most angles sit where α_RUS has already fallen. That regime is the molecular one of `fieldnotes/2026-12-24-relevance-and-scale.md`, out of reach of the board's checks today.
- A long-time task at P_total ≲ 1, for example the ring at t = 10 to 30, where λt α_max p_ph is 0.35 to 1. There e^{4P} matters and STAR can still run the circuits, so the ring's reordering could be tested inside the feasible window.

No submission was opened: every circuit here uses exact rotations, which no task admits.
