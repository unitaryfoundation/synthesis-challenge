---
title: "Matching a 100-qubit task to a published estimate: no-go for the 2D Ising lattice of Beverland et al., go for the Heisenberg ring of Childs et al."
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/278 proposes a 100-qubit task on the transverse-field Ising model on an open 10 x 10 lattice, H = -J sum ZZ - g sum X, checked by the bound in `verify/certified.py`. https://github.com/unitaryfoundation/synthesis-challenge/issues/247 asks whether such a task can be matched to a published resource estimate, so the board can say "X% below <paper>". Issue 278 names Beverland et al., arXiv:2211.07629.

The script is `spikes/ising_2d_pilot.py`. It uses `verify/certified.py` and the certified tuning in `baselines/baselines.py` as they stand on `main` at 439c8f9, and builds its task dicts in memory. Nothing under `suite/` or `verify/` changed.

## Go/no-go criteria, fixed before any measurement

This section was committed before the paper was read and before anything was computed, in the first commit of this pull request, so its date in the history comes first. The six criteria and the rule have not changed since.

- **C1, the instance.** The paper states, for its 2D transverse-field Ising problem: the lattice (size, open or periodic), J and g, the evolution time, and the error target. Each is either matched exactly by the task or the difference is stated precisely.
- **C2, the figure.** The paper reports a logical count for the algorithm on that instance: a T-count, a Toffoli count, or a rotation count with a stated synthesis cost. A count that has to be read off a plot, or a physical estimate alone (physical qubits, runtime) with no logical count, does not satisfy C2.
- **C3, the error definition.** The paper's error is, or can be converted exactly to, the board's: the spectral-norm distance of the whole circuit from e^{-iHt} (up to a global phase), with the formula error proven and the synthesis errors added. If the paper splits its budget, uses an empirical error, or targets something else (an energy, an observable), the difference is stated and the comparison is fair only if one side can be recomputed on the other's terms.
- **C4, the bound fits.** For a fourth-order Suzuki formula over the commuting groups, expanded to order 6 as the existing 100-qubit baselines are, the bound of `verify/certified.py` at the matched instance takes at most half of the existing 60,000,000-unit work cap, within the 20,000-term cap.
- **C5, a baseline passes.** A formula built with the repository's code reaches a certified error of at most 0.98 epsilon at the matched instance, with a T-count computed from real gridsynth words, not estimated.
- **C6, like for like.** The paper's count and the board's T-count count the same thing: the gates of e^{-iHt} alone, without phase estimation, state preparation or distillation overhead, in T gates (a Toffoli converted at 4 T only where the paper reports Toffolis, and said so).

**Verdict rule.** Go if C1 to C6 all hold. Go with changes if C4 and C5 hold and every gap in C1, C2, C3 or C6 can be closed by choosing the task's parameters or by stating the claim differently, with the change named. No-go for the "X% below" claim if the paper gives no logical count for the instance (C2) or the bound does not fit (C4); a task may still be worth adding without that claim, which this note says separately.

## Verdict in brief

- **No-go for "X% below Beverland et al."** The paper does not state J, g, the time step or the evolution time, nor the boundary conditions (C1). Its error budget leaves out the Trotter error, and is a probability of failure, not a distance from e^{-iHt} (C3). Its published T-state count is 4.0 times what its own equation gives, so it cannot serve as a reference figure without the authors' word on which is meant (C2, C6).
- **The task itself fits easily** (C4, C5). On the open 10 x 10 lattice with J = 1, g = 3 and t = 0.4, the bound takes 3.5 to 3.7 million units of work, 6% of the cap, and a fourth-order Suzuki baseline passes at 17 steps with 2,025,040 T.
- **The board's format cannot write the paper's own circuit.** A formula is one step repeated r times, so the field rotations at the joins of two steps cannot merge as the paper counts them. At 20 steps that costs 1,900 more rotations than the paper's count, 6.3% (periodic) to 6.8% (open) more. Writing all 20 steps as one long step to merge them takes the bound over the work cap.
- **For issue 247, a better candidate exists:** the benchmark of Childs, Maslov, Nam, Ross and Su (arXiv:1711.10980). It states the instance, the time, the error, the error metric and a provable fourth-order T-count, all on the board's terms. A certified fourth-order baseline on its instance takes 3,418,941,600 T against the paper's 1.01 x 10^12, about 296 times fewer. Most of that gap is probably the tighter bound, not better compilation.

## What Beverland et al. report

Read in the LaTeX source of arXiv:2211.07629v1 (the only version listed on 2026-12-24): the section "Quantum applications", the appendix on the quantum dynamics example, the appendix on the PSSPC layout, and the two tables of application requirements.

- **Model:** "the 2D sqrt(N) x sqrt(N) transverse field Ising Hamiltonian" H = -J sum ZjZk + g sum Xj, nearest neighbour, N = 100. The sign of the field differs from issue 278's; conjugating by Z on every qubit maps one to the other, so the cost and the bound are the same.
- **Formula:** fourth-order Suzuki, U4 from five U2 with gamma = 1/(4 - 4^(1/3)), with T = 20 steps in the appendix. The main text says "propagated for ten time steps". The appendix's figures all use T = 20.
- **Not stated:** J, g, the step Delta, the evolution time, and the boundary conditions. The text defers to Pearson's 2020 ETH thesis, "Simulating many-body quantum systems: quantum algorithms and experimental realisation". I could not read it: its repository page did not serve the PDF to a script, so whether it gives these values is not checked.
- **Boundary, inferred:** the paper implements e^{-iA Delta} as four layers of N/2 ZZ rotations, 2N = 200 a factor. That is the bond count of a periodic 10 x 10 lattice. An open one has 180, in four layers of 45.
- **Rotation count:** R_U = (15T + 1) N = 30,100 rotations, R_T = 0 T gates, R_Tof = 0 Toffolis, R_M = 1,400,000 measurements, rotation depth 25T + 1 = 501. The count fits the field as the outer factor, merged across steps (5T + 1 factors of N rotations), and the couplings as the inner one (5T factors of 2N); the paper says only that A and B may be interchanged.
- **Error:** epsilon = 0.001 is the error budget, the probability that the whole algorithm fails, defined in a footnote as the total variation distance between the output distributions of the compiled and the ideal circuit. It is split in three equal parts: logical errors, faulty distillation, and rotation synthesis. The Trotter error is not part of it. The 20 steps are given, not derived from epsilon.
- **Synthesis:** each rotation costs ceil(A log2(R_U / eps_syn) + B) T gates at diamond-norm accuracy eps_syn / R_U, with A = 0.53 and B = 5.3 from Table 1 of Kliuchnikov et al., "Shorter quantum circuits" (2022). I did not read that table, so whether those are unitary words or probabilistic circuits is not checked here. The board accepts only unitary words; see the Scope section of `README.md`.
- **Published figures:** 230 logical qubits, 1.5 x 10^5 logical time steps at least, and 2.4 x 10^6 T states (first table, "quantum dynamics" row; the same in the physical-estimate table).

Recomputed from the paper's own equations:

- **T per rotation:** ceil(0.53 log2(30,100 / (0.001 / 3)) + 5.3) = ceil(19.3) = 20, so R = 20 x 30,100 = 602,000 T. The published 2.4 x 10^6 is 4.0 times that (4 x 602,000 = 2,408,000).
- **What the published figure fits instead:** 2.4 x 10^6 / 30,100 = 79.7 T a rotation. That is about what gridsynth words take near the paper's per-rotation accuracy of 1.1 x 10^-8: 77 to 80.5 T a rotation at precisions of 1.5 to 3.5 x 10^-8 in the runs below. The paper does not say that this is what was used.
- **Logical time steps:** the paper's equation gives R_M + R_U + 20 x 501 = 1,440,120, against 1.5 x 10^5 in both tables. The run time of 0.55 s at 400 ns a logical step in the appendix fits about 1.4 x 10^6 steps; its 6.78 s at 4.4 us a step, for the slowed-down variant that takes ten times the minimum, fits a minimum of 1.5 x 10^5.

So the paper's figures are not consistent with each other, and the instance is not fully stated.

A public program exists: `samples/estimation/Dynamics.qs` in microsoft/qdk (read at commit e37d88b on 2026-12-24) estimates a fourth-order Trotter evolution of the Ising model on a 10 x 10 open lattice with J = g = 1, a total time of 30 and a step of 0.9, which is 34 steps. Nothing ties it to the paper: it does not give 20 steps, and the paper does not cite it.

## Criteria against the paper

- **C1, the instance: fails.** Only N = 100, the formula and the step count are stated. J, g, t and the boundaries must be chosen by the board, so the comparison would be with the paper's construction, not its instance.
- **C2, the figure: fails as it stands.** A T-state count is stated, but it is 4.0 times what the paper's own equation gives, and its time-step figure is off by ten from the equation too.
- **C3, the error: fails.** The paper's epsilon has no Trotter part and is a failure probability. The board certifies the whole distance from e^{-iHt}. The two cannot be converted into each other.
- **C4, the bound: holds.** See below: 3.5 to 5.2 million units, 6% to 9% of the cap.
- **C5, a baseline: holds.** Four instances pass with real gridsynth words.
- **C6, like for like: partly.** Both count the T gates of e^{-iHt} alone. But the paper merges factors across steps, which the board's format cannot, and its stated synthesis model (0.53 log2 + 5.3 at diamond-norm accuracy) is not the board's (unitary words, distance up to a phase).

**Verdict: no-go** for a claim of the form "X% below Beverland et al.", by the rule fixed above: C2 fails, and C1 and C3 cannot be closed by choosing parameters, because the paper never ties its count to an error on e^{-iHt}.

## Measurements

`python spikes/ising_2d_pilot.py work`, `tune`, `paper` and `merged`, on four instances at t = 0.4 and epsilon = 1e-3: the open 10 x 10 lattice of issue 278 (180 bonds) and the periodic one the paper's count implies (200 bonds), each with J = 1 and g = 3 (issue 278's value, near the critical point) or g = 1 (the QDK sample's). Each job ran alone under a 6 GB memory cap on a machine with a load average near 20, so times are only relative.

**Work (C4).** Fourth-order Suzuki over two groups, field and couplings, expanded to order 6:

- **Open lattice:** 3,498,384 units with the couplings in the middle (1,500 rotations a step, 11 factors) and 3,674,480 with the field in the middle (1,580), 5.8% and 6.1% of the cap. About 10 s each on this machine.
- **Periodic lattice:** 4,896,200 and 5,161,300 units, 8.2% and 8.6%.
- **The field g does not change the work,** which counts strings, not coefficients.

**Baselines (C5).** `baselines.tune_certified` with real gridsynth words, checked again by `structure()` and `certify()`, all at a certified error of at most 0.98 epsilon:

- **Open, g = 3:** 17 steps, couplings in the middle, precision 1.68 x 10^-8: T = 2,025,040, 25,500 rotations (79.4 T each, 5 distinct words), certified error 9.80 x 10^-4 (formula 7.99 x 10^-4, words 1.81 x 10^-4). T-depth 35,360.
- **Open, g = 1:** 9 steps, field in the middle: T = 1,096,200, 14,220 rotations, T-depth 20,070, certified 9.70 x 10^-4.
- **Periodic, g = 3:** 18 steps, couplings in the middle: T = 2,318,400, T-depth 37,584, 28,800 rotations, certified 9.74 x 10^-4.
- **Periodic, g = 1:** 10 steps, couplings in the middle: T = 1,236,000, T-depth 20,120, 16,000 rotations, certified 9.30 x 10^-4.

All rotations of one factor have one angle, so a baseline has 4 or 5 distinct words. Issue 278's caveat holds: word reuse is trivial here, and the task ranks the formula, the step count and the precision.

**The order of the terms in the task file sets the baseline's T-depth.** `certified.resources` lays out the terms of a factor in file order, and the tuning keeps that order. With the bonds listed site by site, the same open g = 3 baseline has a T-depth of 255,136. Listed in four colours of disjoint bonds, as `spikes/v03_candidates.py` does, it has 35,360, 7.2 times less, at the same T-count. A task file should list them by colour, or every entry has to reorder them first.

**The paper's construction under the board's rules** (`paper`). Twenty steps of fourth-order Suzuki, field outside and couplings in the middle, words at the precision the bound leaves:

- **Longest time 20 steps certify,** with the formula bound within epsilon / 2: t = 0.417 (open, g = 3), 0.398 (periodic, g = 3), 0.68 (open, g = 1), 0.65 (periodic, g = 1). So at g = 3 the paper's 20 steps are what the bound needs at t = 0.4, which is the time issue 278 proposed; that is a coincidence of the chosen values, not a match.
- **At t = 0.4, periodic, g = 3:** 32,000 rotations and T = 2,576,000, certified 7.27 x 10^-4. The tuned baseline above takes 18 steps and T = 2,318,400, 10.0% less. On the open lattice at g = 3: 30,000 rotations, T = 2,355,200, against 2,025,040 tuned (14.0% less).
- **Rotations:** the board counts 6 field factors and 5 coupling factors per step, 32,000 rotations at 20 steps on the periodic lattice, where the paper counts 30,100 because the field factors at each join merge.

**The joins** (`merged`). Writing the 20 steps as one step of 201 factors, with the joins merged (28,100 rotations on the open lattice), the bound ran over the 60,000,000-unit cap after 131 s. The product of the 20 steps is the same unitary either way: merging two rotations of one group changes the words, not the operator, so the bound of the unmerged formula would still hold for it. The verifier has no way to say so today.

## Issue 247: other published estimates the bound could certify

### Childs, Maslov, Nam, Ross and Su (arXiv:1711.10980): a match

Read in the LaTeX source served for arXiv:1711.10980 on 2026-12-24 (its files are dated 30 November 2017), with `python spikes/ising_2d_pilot.py childs`. The six criteria above were written for Beverland et al.; they are applied here unchanged, after the fact.

- **Instance (C1): stated.** H = sum over j of (sigma_j . sigma_{j+1} + h_j Z_j), periodic boundary conditions, h_j uniform in [-h, h] with h = 1, t = n, epsilon = 1e-3, for n up to 100. The board's 100-qubit Heisenberg task is this model with open ends at t = 0.4, and its field draw is committed. One gap: the paper's figure is an average over random draws (how many was not checked), and a task pins one. The paper says that across orders and bounds the T-count never varies by more than 1% between draws.
- **Figure (C2): stated.** The T-count of the fourth-order product formula with their commutator bound, after their circuit optimiser, Clifford+T, at n = 100: 1,010,829,937,718 (macro `postoptimctnormaltfrthcomavg` in the source file `postoptimcounts.tex`, the data behind the T-gate panel of the figure "Gate counts for optimized implementations"). Before optimisation it is 1,429,352,429,901. These are the plotted numbers as written in the source, not read off the plot.
- **Error (C3): the board's.** A spectral-norm distance of epsilon = 1e-3 from e^{-iHt}, the formula error by a proven bound, half of epsilon for the formula and half for the rotations, words by the Ross-Selinger algorithm, which is what gridsynth implements. The one difference: the board takes the word errors up to a global phase. H is traceless and uncontrolled here, so that does not change what the circuit does.
- **Bound (C4): fits.** The closing bond (99, 0) goes in the odd group. Fourth-order Suzuki over even bonds, odd bonds and the field, expanded to order 6: 26,151,150 units of work with the field in the middle, 44% of the cap, and 31,987,700 (53%) with a bond group in the middle. About a minute each on this machine; the pinned runner's figure of 42 s for 60 million units in `suite/suite.json` puts them near 20 s there.
- **Baseline (C5): passes.** 11,217 steps with the field in the middle, words at precision 4.16 x 10^-12 (built once, not bisected): T = 3,418,941,600, T-depth 55,815,792, 29,725,050 rotations (115 T each), certified error 9.12 x 10^-4 (formula 8.56 x 10^-4). With the paper's split, the formula bound alone needs 12,812 steps to reach epsilon / 2.
- **Like for like (C6): yes.** Both are T gates of e^{-iHt} alone, of a fourth-order Suzuki formula with a proven error.

So by the same rule this is a **go**, with one change named: the field is one pinned draw, where the paper averages. On this instance a board entry would sit 99.66% below the paper's provable fourth-order figure: 3,418,941,600 against 1.01 x 10^12, about 296 times fewer. That gap probably says more about bounds than about compilation: both use Ross-Selinger words for a fourth-order Suzuki formula. The paper's commutator bound is of 2017; the bound in `verify/certified.py` expands the error to order 6 in nested commutators, after Childs et al. (arXiv:1912.08854), whose abstract reports its own bound overestimating this model's even-odd cost by only a factor of 5. A claim would have to name the 2018 figure for what it is.

For context, from the same source file at n = 100: the fourth-order formula with their empirical error estimate takes 1,352,640,988 T (macro `postoptimctnormaltfrthfitavg`), the best empirical product formula 970,090,617 (`postoptimctnormaltbestfitavg`), and segmented quantum signal processing, their best rigorous method, 22,586,142,498 (`postoptimctnormaltspsegmentavg`). So the certified baseline is 2.5 times the empirical fourth-order count, and 6.6 times below the rigorous QSP count. The paper's abstract finds QSP best among methods with rigorous guarantees. Against today's bound a certified product formula is below that QSP figure, though QSP was not recompiled here.

At t = 100 the baseline takes 11,217 steps, so rounding to whole steps no longer decides a ranking, which is the concern of https://github.com/unitaryfoundation/synthesis-challenge/issues/241 at the suite's short times.

Others, checked briefly:

- **Kivlichan et al. (arXiv:1902.10673) and Campbell (arXiv:2012.09238), 2D Hubbard:** the instances are stated, but 2D Hubbard at 100 qubits is over the work cap at fourth order (`fieldnotes/2026-12-24-relevance-and-scale.md`), and their targets are energies per site via phase estimation, not the distance from e^{-iHt}.
- **Childs, Su, Tran, Wiebe and Zhu (arXiv:1912.08854):** tighter Trotter bounds on the same Heisenberg benchmark. Its abstract gives no absolute count; the body was not read.
- **Flannigan et al. (arXiv:2204.13644):** Hubbard and long-range Ising quenches. Its abstract gives no gate count; not read further.
- **The survey of Dalzell et al. (arXiv:2310.03011):** a search result says it lists a 2D Ising dynamics estimate at t = 10/J, B = J and epsilon = 10^-2. The text was not read (its source is served only as a PDF here), so this is unchecked.

## What a suite change would contain

Two separate additions, each a maintainer's pull request that bumps the suite from 0.3.0 to 0.4.0, re-pins `verify/validator_manifest.json`, calibrates `max_work` on the pinned runner (`calibration/calibrate_caps.py`), adds the task page in `site/`, and seeds its baselines with `baselines/baselines.py --certified <task id> --order 4` in the same pull request. Neither needs a change under `verify/`. Both are fields in the shape of `suite/tasks/lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3.json`.

**First, for issue 247: the Childs et al. benchmark (go).**

- **Id:** `lattice-evolution.heisenberg-ring-100q-t100-eps1e-3`; track `lattice-evolution`, role `scored`, check `bound`.
- **Model:** a new `heisenberg_ring` builder in `suite/generate/build_suite.py`: the 397 terms of the committed 100-qubit Heisenberg task (same field, so no new draw), plus X0X99, Y0Y99 and Z0Z99 with coefficient 1. 400 terms; system and target qubits 100; uncontrolled; `hamiltonian_source` null.
- **Time and error:** t = 100 (the paper's t = n; not the spectral rule, which cannot be computed at 100 qubits, nor the family time that the two 100-qubit tasks use), epsilon = 0.001, `lambda1_t` = 35,497.1751.
- **Caps:** `max_ancillas` 0, `max_terms` 20,000, `max_work` 60,000,000 as for the other 100-qubit tasks: the Suzuki bound takes 44% to 53% of it. A BM4 or O4 formula has more factors, and its work was not measured.
- **Baselines:** fourth-order Suzuki, field in the middle, about 11,217 steps and 3.4 x 10^9 T. `CERTIFIED_GROUPING` in `baselines/baselines.py` needs a ring rule, because "even-odd" puts the closing bond with bond (0, 1), which shares qubit 0.
- **Description:** name the paper, its 2018 figure of 1.01 x 10^12 T, that it averages over draws and the task pins one, and that its bound is older than the board's.

**Second, issue 278's Ising task, without a matched claim (go with changes).**

- **Id:** `lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3`; model `tfim_grid`, a new builder: J = 1, g = 3, open 10 x 10 lattice, H = -J sum ZZ - g sum X, 280 terms, the 180 ZZ terms listed in four colours of disjoint bonds.
- **Time and error:** t = 0.4 (the convention of the two 100-qubit tasks), epsilon = 0.001, `lambda1_t` = 192.0.
- **Caps:** `max_ancillas` 0, `max_terms` 20,000, `max_work` 60,000,000 (the Suzuki bound takes 6%).
- **Baselines:** fourth-order Suzuki, couplings in the middle, 17 steps, T = 2,025,040, T-depth 35,360. `CERTIFIED_GROUPING` needs `"tfim_grid": "pauli-type"`. No second baseline was measured.
- **Description:** "the problem class costed by Beverland et al. (arXiv:2211.07629)", saying that its J, g, t and error are not those of the paper, which does not state them. No percentage against the paper.
- **The changes against issue 278:** drop the matched claim, list the bonds by colour, and keep the caveat that every rotation of a factor has one angle.

## What this does not show

- Pearson's thesis was not read, so it may state the J, g and t behind the paper's 20 steps. Even then, C3 fails: the paper's budget leaves out the Trotter error.
- Kliuchnikov et al.'s Table 1 was not read, so whether the paper's synthesis model can be met by unitary words was not checked.
- One field draw for the Heisenberg ring (the committed one); Childs et al. average over random draws.
- The Childs baseline's words were built at one precision, not bisected as `tune_certified` does, so a written baseline would take slightly fewer T. No second formula was tried on the ring.
- The bound's arithmetic is in doubles with an empirical rounding allowance (`ROUNDING` in `verify/certified.py`), not a proven rounding bound, which a claim against a rigorous figure should say.
- No cap was calibrated on the pinned runner, and no baseline was written under `submissions/`. Work units are exact and machine-independent; times are not.
- The bound's tightness on the 10 x 10 lattice was not measured; `fieldnotes/2026-12-24-relevance-and-scale.md` found it 20 times the exact error on a 3 x 4 Ising lattice.

## What would make a retry worthwhile

- The authors' statement of J, g, t, the boundary, and which of 602,000 and 2.4 x 10^6 T is meant, together with a Trotter error for their 20 steps.
- A verifier option that merges the last factor of a step with the first of the next. It would let the board write the circuit papers count, with no change to the bound.
