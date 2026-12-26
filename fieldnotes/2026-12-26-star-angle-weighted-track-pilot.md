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
