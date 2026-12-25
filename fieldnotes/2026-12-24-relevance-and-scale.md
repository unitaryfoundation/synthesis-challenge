---
title: "Relevance and scale: the board has the right kinds of Hamiltonian at the wrong sizes and times; a 2D Ising lattice fits the 100-qubit bound now, molecules need a block-encoding check"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question and sources

Does the Synthesis Challenge rank circuits for problems that matter in fault-tolerant quantum simulation? And could it add more problems at up to 100 qubits without self-reported figures? This note reviews suite 0.3.0 as of commit 9db3f96 on `main`. It does not cover the other open reviews of this date: a longer-time task (https://github.com/unitaryfoundation/synthesis-challenge/issues/241), headroom over the baselines, entry diversity, and the comparison with ECDSA.fail in `fieldnotes/2026-12-24-lessons-from-ecdsa-fail.md`.

The script is `spikes/relevance_scale.py`. It uses the bound of `verify/certified.py` as it stands. It was run with two threads on a machine with a load average near 40, so its times are only relative. The board's own timings come from `suite/suite.json`. Each arXiv id below was checked against the arXiv listing on this date. A claim taken from inside a paper, not from its abstract, says so.

## Verdict in brief

**Corrected on 2026-12-24.** The first version of this note said that at application size chemistry estimates use qubitization, and that for molecules at size qubitization wins. That holds for fully fault-tolerant estimates. Early fault-tolerant estimates also cost molecules with product formulas: Kanasugi, Toshio, Maruyama and Oshima (arXiv:2603.22778) use Trotter-based and partially randomized formulas at about 20 to 50 spatial orbitals. Four sentences are narrowed: in this list, in the H4 verdict of section 1, in the section on where product formulas are the method of choice, and in the list of what should not be added. Section 1 now cites the paper. Nothing else changed. See https://github.com/unitaryfoundation/synthesis-challenge/issues/305.

- **The kinds of model are right.** Hubbard, the disordered Heisenberg chain, and small molecules near equilibrium and stretched are what resource-estimation papers cost.
- **The small tasks are compilation benchmarks.** They are not small copies of an application. Sizes are 8 to 10 qubits, against about 100 to 500 system qubits in application papers. The Heisenberg tasks run about two orders of magnitude shorter in time than the dynamics benchmark they cite. Errors are measured as a worst case over the full space, where the condensed-matter papers ask for an energy per site. A gain there transfers in kind, and the README's Scope section already says it may not transfer in size.
- **Product formulas are the method of choice for the lattice tasks, and one route among others for the molecules.** At application size, fully fault-tolerant chemistry estimates usually use qubitization with factorized Hamiltonians. Early fault-tolerant estimates also use Trotter-based and partially randomized formulas (arXiv:2603.22778). Lattice models, Hubbard included, are where Trotter methods win or compete.
- **The two 100-qubit chains are the board's most transferable tasks.** Their entries hold at the size of the Childs et al. benchmark, under a proven bound. But they are one-dimensional, and their time is 250 times shorter than that benchmark's.
- **One more 100-qubit task fits the current verifier with no change to `verify/`:** a 10 x 10 transverse-field Ising lattice, the dynamics problem costed by Beverland et al. Its bound takes 6% of the work cap, and at 12 qubits the bound costs fewer extra steps than on the chains.
- **2D Heisenberg, 2D Hubbard and Schwinger at 100 qubits are over the work cap** at expansion orders 6 and 5. Only second-order formulas fit, at about 10^8 T, so these models need a cheaper bound first.
- **Molecules at 100 qubits cannot be reached by product formulas** under any bound the board can compute. The only route without self-reported figures is a block-encoding track built on the check of `spikes/select_rotations.py`.

## 1. Relevance, task by task

What the literature targets:

- **Spin chains:** the disordered Heisenberg chain with h = 1, t = n and epsilon = 1e-3, for n up to 100: Childs, Maslov, Nam, Ross and Su (arXiv:1711.10980; the time and the field are in its text). It finds higher-order product formulas best with empirical error estimates, and quantum signal processing best among methods with rigorous guarantees.
- **2D spin models:** Yoshioka et al. (arXiv:2210.14109) put the quantum-classical crossover for ground states of the 2D Heisenberg and 2D Hubbard models at a few hundred thousand physical qubits. Beverland et al. (arXiv:2211.07629) cost a 2D transverse-field Ising model with 100 spins, by a fourth-order Trotter formula (in its text).
- **Hubbard:** Kivlichan et al. (arXiv:1902.10673) found that optimised Trotter methods can beat LCU methods for the Hubbard model and plane waves, and that low orders do well when the target is a relative precision such as an energy per cell. Campbell (arXiv:2012.09238) costs 8 x 8 and 16 x 16 lattices at about a million Toffoli gates with plaquette Trotterization. Its text places the hard regime at 4 < u/tau < 12, 10% to 20% below half filling, and its phase estimation has an error of 0.0051 L^2. Schubert and Mendl (arXiv:2306.10603) give higher-order commutator bounds for 1D and 2D Hubbard and find that they still overestimate the error on a small system.
- **Molecules:** FeMoco in the active space of Reiher et al. (arXiv:1605.03590) and the larger one of Li et al. (arXiv:1809.10307). Cytochrome P450 (Goings et al., arXiv:2202.01244). The ruthenium catalysts of von Burg et al. (arXiv:2007.14460). These fully fault-tolerant estimates all use qubitization with factorized Hamiltonians, low rank (Berry et al., arXiv:1902.02134; von Burg et al.) or tensor hypercontraction (Lee et al., arXiv:2011.03494). The Trotter step for chemistry was studied early (Poulin et al., arXiv:1406.4920; Babbush et al., arXiv:1410.8159), and the observed errors there are far below the provable bounds. An early fault-tolerant estimate goes the other way: Kanasugi, Toshio, Maruyama and Oshima (arXiv:2603.22778) cost iron-sulfur clusters, cytochrome P450 active sites and CO2-utilization catalysts at about 20 to 50 spatial orbitals with single-ancilla, Trotter-based phase estimation and partially randomized time evolution. In its text, the non-Clifford rotations are analog rotations on the STAR architecture, error-mitigated rather than made from distilled magic states, the deterministic part is a second-order Trotter formula and the randomized part is qDRIFT.
- **Jellium and plane waves:** qubitization with linear T complexity (Babbush et al., arXiv:1805.03662). Trotter methods within the eta-electron sector (Su, Huang and Campbell, arXiv:2012.09194) and faster Trotter steps (Low et al., arXiv:2211.09133). First quantization at large sizes (Su et al., arXiv:2105.12767).
- **Lattice gauge theories:** Shaw et al. (arXiv:2002.11146) and Kan and Nam (arXiv:2107.12769) cost the Schwinger model and U(1), SU(2) and SU(3) with product formulas. Rhodes, Kreshchuk and Pathak (arXiv:2405.10416) report far smaller costs from post-Trotter methods for the non-Abelian theories.
- **Benchmark libraries:** HamLib (Sawaya et al., arXiv:2306.13126) has Heisenberg, Fermi-Hubbard, Bose-Hubbard, electronic and vibrational structure instances from 2 to 1000 qubits.

The tasks against that list:

- **H2, 4 qubits.** A smoke test by design. Not judged.
- **H4 chain, 8 qubits.** The kind of molecule is fine, and t is set by the chemical-accuracy rule, which matches one block of phase estimation. The size is far from any application, and at application size fully fault-tolerant estimates use qubitization. The early fault-tolerant estimate that does use Trotter steps counts rotations, not T gates, and randomizes part of each step. So the board ranks a method the large estimates do not use in this form. `fieldnotes/2026-12-22-provable-error-bounds.md` found that tuning to a provable bound raises its T-count up to 3.6 times. Verdict: a compilation benchmark for many terms with spread-out sizes, with little transfer.
- **LiH, controlled, 8 qubits.** The task says itself that its active space holds 1.8 mHa of correlation. The controlled block is the right shape for phase estimation, and that is what it tests. Verdict: a compilation benchmark for controlled blocks, with no chemical content.
- **Stretched N2, 10 qubits.** The most relevant molecule on the board: bond breaking, strong correlation. But (6e, 6o) in STO-3G is trivial for full configuration interaction, and its method has the same problem as H4. Verdict: right kind, wrong size, and the wrong method at size.
- **Hubbard 2x2 and 1x4, 8 qubits.** The model is a leading application target, and product formulas are its method of choice. Three things differ from what application papers cost:
  - The coupling is U = 2, below the hard range 4 < u/tau < 12.
  - The geometry is a ring and an open chain, never a genuine 2D lattice. The fast fermionic Fourier transform behind the ring's best entry needs a lattice side that is a power of 2, and Campbell introduced plaquette Trotterization for other sizes.
  - The error is measured in the operator norm over the full space, while those papers target an energy per site.

  Verdict: right model, wrong parameters. Formula and synthesis gains transfer partly; layout gains on the ring do not.
- **Heisenberg, 10 qubits.** This is the model of Childs et al. at n = 10, but at t = 0.11 instead of t = 10. With one or two steps, whole-step rounding decides the ranking (`fieldnotes/2026-12-22-provable-error-bounds.md`). Verdict: right model, too short a time for formula choices to transfer.
- **The chain families, 4 to 10 qubits.** The right design for growth with size, at one time per family. They are one-dimensional, and their times are short.
- **The 100-qubit chains.** The closest thing on the board to an application benchmark. The size is that of Childs et al., and the error is proven. Two limits:
  - **Time.** It is t = 0.4, against t = n = 100 in Childs et al. For a fourth-order formula the rotations grow as t^(5/4), so on the Heisenberg chain the application time costs roughly 1,000 times more than the 1.6 to 2.6 million T gates of its current entries.
  - **Hardness.** The 1D Hubbard chain is integrable, and short-time 1D dynamics is within reach of matrix-product methods. That does not matter for a compilation benchmark, but it means neither task is a classically hard instance.

  Verdict: the most transferable tasks. Gains in formula, splitting and synthesis carry to size.

## Where product formulas are, and are not, the method of choice

- **Local lattice models:** yes, or competitive. Product formulas are nearly optimal for lattice Hamiltonians (Childs and Su, arXiv:1901.00564), win empirically on spin chains (arXiv:1711.10980), and win for Hubbard (arXiv:1902.10673, arXiv:2012.09238).
- **The exception that concerns the 100-qubit tasks:** with rigorous error bounds, Childs et al. found quantum signal processing better than product formulas at t = n. The certified tasks rank product formulas in exactly that rigorous setting. At t = 0.4 product formulas are probably still competitive, but the board cannot show that, because it has no qubitization entry to compare with.
- **Molecules at size:** not in fully fault-tolerant estimates, where qubitization with low-rank or tensor-hypercontraction encodings is the usual choice (arXiv:1902.02134, arXiv:2007.14460, arXiv:2011.03494). Early fault-tolerant estimates do use product formulas, as arXiv:2603.22778 does, and its text finds qubitized phase estimation more spacetime-efficient once long coherent computations are feasible. That paper is still not a T-count benchmark for this board, for two reasons:
  - It counts analog rotations on the STAR architecture, not distilled T gates, so its figures are rotation counts.
  - Its randomized part is qDRIFT, a distribution over circuits, which the verifier cannot check as one unitary.

  It bears on the rotation-count (Clifford+Rz) and randomized-formula pilots of https://github.com/unitaryfoundation/synthesis-challenge/issues/304.
- **Plane waves and jellium:** both are in use, depending on size and on whether the electron number is used.
- **Abelian lattice gauge theory:** product formulas are standard. For non-Abelian theories, post-Trotter methods report large gains.

## 2. More 100-qubit models under the existing bound

### How tight the bound is at 12 qubits

`python spikes/relevance_scale.py tight`. Each model uses a fourth-order Suzuki formula over commuting groups, with the bound of `verify/certified.py` expanded to order 6 as the 100-qubit baselines are. The exact error is ||S^r - e^{-iHt}||, computed with exact rotations and no word errors, with no phase minimised. For each model: the steps the bound needs to reach epsilon / 2, the bound over the exact error at that step count, and the steps the exact error needs.

- **Heisenberg chain, 12 qubits, t = 0.4:** 8 steps by the bound, which is 24 times the exact error there. The exact error needs 4 steps.
- **XXZ chain (Delta = 0.5) with the same disorder, 12 qubits, t = 0.4:** 6 steps against 3. The bound is 19 times the exact error.
- **Heisenberg 3 x 4 with disorder, t = 0.4:** 16 against 6, at 74 times.
- **Transverse-field Ising 3 x 4 (J = 1, g = 3), t = 0.4:** 11 against 6, at 20 times.
- **Hubbard 2 x 3 (12 qubits, U = 2), t = 0.97:** 13 against 5, at 58 times.
- **Spinless t-V 3 x 4, t = 0.97:** 19 against 7, at 78 times.
- **Schwinger, 12 qubits, gauge field eliminated, t = 0.034:** 1 step either way, at 5.5 times. At the suite's full-space time one step is enough, as `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` found at 10 qubits.

For a fourth-order formula the step count goes as the fourth root of the bound's overestimate. So a bound 20 to 80 times too large costs 1.8 to 2.7 times the steps. 2D lattices with fermions or with three couplings per bond pay about a third more than chains, and the Ising lattice pays less than the chains. Measured this way, the bound stays meaningful on all these lattices: it ranks formulas within a factor of three in steps of what they need. The word errors, which the bound adds up with no credit for cancellation, come on top. The spectral norm of the error grows with n for local models, as does the bound, so the ratio should roughly hold at 100 qubits. That was not measured.

### Work and steps at 100 qubits

`python spikes/relevance_scale.py scale`. The board's cap is 60,000,000 units of work, which the pinned runner reaches in about 42 s according to `suite/suite.json`. Each model below uses its own field draw, so the chain does not reproduce the committed task exactly. T gates are estimated at 3 log2(1/precision) + 4 per rotation, with half of epsilon for the words.

- **Heisenberg chain, 100 qubits, t = 0.4:** 397 terms, 30.5 million units, 14 steps, about 3.3 million T. The committed Suzuki baseline takes 12 steps and 2,558,232 T, so the estimate is in line.
- **XXZ chain, 100 qubits:** the same 30.5 million units, 11 steps, about 2.6 million T.
- **Transverse-field Ising, 10 x 10, t = 0.4:** 280 terms in two commuting groups, 3.7 million units (6% of the cap, a few seconds on the runner), 20 steps, about 2.6 million T.
- **Heisenberg, 10 x 10, t = 0.4:** 640 terms, over the cap at order 6 and at order 5. So are the 6 x 6 lattice at order 6, and even the 3 x 4 lattice: it needs more than 60 million units at order 6 and 23.7 million at order 5.
- **Spinless t-V, 10 x 10, t = 0.97:** 540 terms, over the cap at orders 6 and 5.
- **Hubbard, 10 x 5 sites (100 qubits, the short side along the Jordan-Wigner snake), t = 0.97:** 490 terms, over the cap at orders 6 and 5.
- **Schwinger, 100 qubits, gauge field eliminated, t = 0.034:** 5,148 terms, most of them the long-range ZZ couplings that Gauss's law leaves, and over the cap.

On 2D lattices the work grows fast with the order: each nested commutator spreads in two directions, Heisenberg has three couplings per bond, and the formula has five groups where a chain has three. At 12 qubits and order 6, the work rises from 2.4 million units on the chain to more than 60 million on the 3 x 4 lattice. The Ising lattice escapes this because it has only two groups.

A second-order formula does fit. Expanded to order 3 or 4, its bound takes 1.0 to 15.4 million units on these three lattices at 100 qubits. But it needs 1,229 steps on Heisenberg, 740 on Hubbard and 1,342 on t-V, and about 0.6 to 1.4 x 10^8 T. That is some 20 to 55 times the fourth-order figures above for the chain and the Ising lattice. A cap that only second-order entries can meet would rank a method nobody would use there. These lattices need a cheaper way to compute the bound, not a higher cap.

None of these runs went over the 3 GB memory limit it was given.

## Other ways to check large circuits

For each method: what the verifier checks exactly, what rests on a proof, what is trusted, and whether every ranked figure is still recomputed.

- **A tighter norm in the same bound.** The bound sums absolute Pauli coefficients. The nested commutators of a lattice model are sums of terms on small patches, and one can instead sum exact spectral norms of patches of at most about 10 qubits. That is still an upper bound, by the triangle inequality. `fieldnotes/2026-12-22-provable-error-bounds.md` found that the full spectral norm instead of the Pauli norm takes the Heisenberg baseline from 41,810 T to 22,320, so there is room. Trusted: dense norms of small matrices, which the verifier already computes. Ranked figures: unchanged, since they come from the words. Every certified entry stays valid, because a tighter bound passes what a looser one passed. Whether it also lowers the work in 2D was not measured.
- **Certified local blocks.** Let a factor be a product of circuits on disjoint small blocks, each checked by dense simulation against the exponential of its own part of H, with local ancillas if needed. The formula error is the same commutator bound, since the theorem never needs the terms of a factor to commute, only that each factor be exactly e^{-iB_k}. The error of the circuit adds the block errors. Checked exactly: each block. Proven: the bound and subadditivity of unitary errors. Ranked figures: recomputed from the block circuits. This lets the methods that lead the small tasks compete at 100 qubits: bond blocks, paired rotations and local Hamming-weight phasing. Today the README excludes them.
- **Lieb-Robinson block decompositions** (Haah, Hastings, Kothari and Low, arXiv:1801.03922). Blocks are checked densely and the decomposition is proven. The block size for epsilon = 1e-3 at n = 100 was not computed here. It grows as log(nt / epsilon) with loose constants, and may exceed what can be simulated, and the method fixes the structure of every entry. Not recommended before a pilot.
- **Symmetry sectors and particle number.** Sector-restricted Trotter bounds exist (arXiv:2012.09194; Sahinoglu and Somma, arXiv:2006.02660), but they are analytic and model-specific, and a Pauli-norm bound cannot see a sector. It would also break the suite's deliberate rule of measuring error on the full space. No.
- **Matrix-product-operator checks.** These compute a normalised Frobenius distance, with a truncation error that can be bounded rigorously. They give the spectral norm only from below, by variational search, and the only rigorous upper bound from the Frobenius norm is 2^(n/2) times larger. So such a check changes the metric to an average-case error. It also works only where operator entanglement is low, which is where the instance is classically easy. No for ranking. It could serve as an unranked figure next to the bound on the 1D tasks, to show how loose the bound is there.
- **A certified budget for rotation synthesis.** `verify/certified.py` already computes the exact error of each word, so that part is done. The real gain would come from mixed-unitary synthesis (Hastings, arXiv:1612.01011; Campbell, arXiv:1612.02689). Each mixed rotation has a diamond-norm error that the verifier can compute exactly from a single-qubit channel, and diamond-norm errors add up, so this too can be proven at any size. A word of precision delta then costs an error of about delta^2 instead of delta. But an entry would then be a distribution over circuits, which the README rules out. It is a rules change for a maintainer, not a verifier task.

## Which molecular problems could be reached, and how

- **As product formulas: none at 100 qubits.** Fifty spatial orbitals without point-group symmetry have about 50^4 / 8, or 780,000, distinct two-electron integrals, each giving several Pauli strings. The cap is 20,000 terms a step, and the bound's work grows with the length of the Jordan-Wigner strings, which reach 100 here. The bound is also loose on molecules, as the README says.
- **As block encodings: yes, in principle, at any width.** `fieldnotes/2026-12-23-v03-select-basis-rotations.md` checks double-factorized encodings exactly, by the Majorana algebra of the basis rotations, up to 581 qubits in all and 16 system qubits (H8), in 25 to 37 s on a busy laptop. Nothing is self-reported: alpha and the block error are recomputed, and the ranking is alpha times the T-count. Its verdict was no-go for a scored track at up to 8 orbitals, because Pauli strings with a published lookup still win there. At 50 orbitals the factorized encodings are the ones the estimates cited above use, so that verdict may well change, but nothing here measures it.
- **Candidate instances:** a hydrogen chain family built from the closed-form integrals already used in `spikes/double_factorization.py`, up to H50 (100 system qubits). It is cheap to pin and scales cleanly, but it is classically easy. A published active space, such as that of Reiher et al. for FeMoco, is 108 system qubits.
- **What it needs:** measured AND and measured erasure in the trusted verifier, the reflection rule that the select-rotations note derived but did not implement, and the contract's two open points (the identity term, and a gradient state shared by all uses).

## 3. Recommendations, ranked

### Additions that fit the current verifier

- **First: a 100-qubit transverse-field Ising task on a 10 x 10 open lattice,** checked by the existing bound. It is the 2D dynamics problem of Beverland et al., and its bound costs 3.7 million units of work, a few seconds on the runner. Two decisions are open:
  - the field (g = 3 here, near the critical value of the 2D model);
  - the time (t = 0.4 here, by the rule of the existing chains).

  Effort is small: a builder in `suite/generate/build_suite.py`, the task file, `suite/tasks/MANIFEST.json` and `suite/suite.json`, two baselines from `baselines/baselines.py --certified`, a work-cap calibration on the pinned runner, the task page in `site/`, and a re-pinned `verify/validator_manifest.json`. Build time: two more certified entries at a few seconds each, plus the full re-verify that any suite change causes, about 13 minutes today against the board job's 30. One caveat: all rotations in a group have equal angles, so word reuse is trivial and the task mostly ranks formula choice.
- **Second: a variant with the error per site, not per system.** Campbell's error target grows with the number of sites. A copy of one 100-qubit task with epsilon proportional to n would rank the regime of condensed-matter phase estimation, where Kivlichan et al. found low orders surprisingly good. It costs one task file and a baseline, with the same trusted paths as above. Settle it together with https://github.com/unitaryfoundation/synthesis-challenge/issues/241, since time and epsilon trade against each other.
- **Not worth adding: XXZ with disorder.** It fits easily, but it is the existing chain with one coupling changed.

### Additions that need a new checking method

- **First: patch spectral norms in the bound.** It changes only `verify/certified.py`, with tests, a re-pinned manifest and a recalibrated cap. Existing entries keep passing, and certified entries need fewer steps. The gain on 2D lattices should be measured first, at 12 qubits, against the factors of 1.8 to 2.7 above.
- **Second: certified local blocks.** It touches `verify/certified.py` and its format, `schemas/`, `SUBMIT.md` and `site/`. It is the one change that lets the methods that lead the small tasks into the 100-qubit tasks, under the same proof. The board's build cost is a dense simulation of each distinct block, which is small.
- **Third: a molecular block-encoding track at up to 100 system qubits,** on the select-rotations check. It is large: measured gates in the trusted verifier, a new artifact kind, a new ranking (alpha times T), and a pinned Hamiltonian of around a million integrals. It is the only route to molecules at size without self-reported figures. Start with a pilot that builds the low-rank and the Pauli-string encodings of one hydrogen chain at 50 or more orbitals.
- **2D Heisenberg and 2D Hubbard at 100 qubits** need a bound whose work grows more slowly with the order in 2D. Raising the cap is not enough: the 3 x 4 lattice is already over it, and the cap was set well below the time budget because memory grows with work too. One route is to compute the commutators of each local patch once, with the disorder entering only as coefficients. It was not tried.

### What should not be added

- **Molecular product-formula tasks above 12 qubits under the bound:** the term cap, the bound's looseness, and the fact that fully fault-tolerant estimates do not use the method at size all rule them out.
- **Schwinger with the gauge field eliminated:** at the suite's time one step suffices on small instances, and at 100 qubits it has over 5,000 long-range terms and is over the cap. A local encoding with explicit gauge links, as in Shaw et al., was not measured.
- **Matrix-product-operator checks, sector-restricted bounds and Lieb-Robinson blocks as ranked checks,** for the reasons above.
- **More molecules under 12 qubits presented as application instances:** at that size they stay compilation benchmarks, and the README should keep saying so.

## What this does not show

- Only fourth-order Suzuki over one grouping per model. Optimised splittings such as Blanes-Moan need more factors and more work per bound.
- One field draw per disordered model. No 100-qubit formula was built, no word was synthesised, and no circuit went through the verifier.
- T-counts at 100 qubits are estimates from the rotation count.
- Times come from a heavily loaded machine. Units of work are exact and machine-independent. No cap was calibrated.
- The bound's tightness was measured only at 12 qubits and at the suite's short times.
- The relevance verdicts rest on the papers cited. No new resource estimate was made.

## What would make a retry worthwhile

- A calibration run of the Ising task's work cap on the pinned runner, and a decision on its field and time.
- A measurement of patch spectral norms on the 12-qubit lattices above.
- A block-encoding pilot at 50 or more orbitals in which the factorized encoding beats Pauli strings on alpha times T.
- A local Schwinger encoding with explicit links, measured for work at 100 qubits.
