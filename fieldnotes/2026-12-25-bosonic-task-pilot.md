---
title: "A small lattice phi^4 task is a no-go for #308: at the spectral-rule time one or two steps suffice, and a textbook split-operator step saves only 18% to 25% of T gates, though merging its diagonal phases saves 36% to 47%"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/308: should the suite gain a small bosonic task, checked as it is by the exact verifier at 12 qubits or fewer, that ranks something the current tasks do not? The candidates are lattice phi^4 in a binary field basis and a three-mode grid vibrational Hamiltonian. The methods it could rank are a split-operator step, which switches each site between the field and the momentum basis with a quantum Fourier transform, and the synthesis of the dense diagonal phase functions this leaves.

## Go/no-go criteria, fixed before any measurement

This section was committed on its own, in the first commit of this pull request, before the spike was written and before any Hamiltonian, spectrum, circuit or error was computed.

**Known by then.** The text of issue 308 and its comment, including the literature search's own figures (2 sites of 4 qubits: 82 Pauli terms and t = 0.027; 3 sites of 3 qubits: 51 terms and t = 0.045, with a grid spacing of sqrt(2 pi / N) that the search chose itself). `suite/suite.json`, `suite/generate/build_suite.py` (the spectral rule, the expm against eigh check, the non-triviality floor, the 12-qubit limit), `verify/verify.py` (the dense clean-ancilla check and the dense-op count), `baselines/baselines.py` (`tune` and its variants, the 0.98 epsilon headroom) and `research/kit/`. `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md`, where the full-space time of the Schwinger chain left one second-order step at 10 qubits. And the sources, each read on its arXiv page on 2026-12-25:

- **Hariprakash, Modi, Kreshchuk, Kane and Bauer**, "Strategies for simulating time evolution of Hamiltonian lattice field theories", arXiv:2312.11637 (v2). Section IV.1 gives the lattice phi^4 Hamiltonian (Eq. 121): a^d times the sum over sites of (m/2) phi^2 + (lambda/4!) phi^4 + pi^2/2, plus (phi_j - phi_i)^2 / (2 a^2) over the links. Section IV.1.1 gives the digitization: N = 2^nq field values from -phi_max to phi_max in steps of 2 phi_max / (N - 1) (Eqs. 122 to 124), phi_max = 2^nq sqrt(2 pi / (2^(nq+1) + 1)) (Eq. 128), and pi = FT pi^(p) FT^-1 with pi^(p) diagonal from -pi_max to pi_max, pi_max = pi / delta phi, in steps of 2 pi_max / (N - 1) (Eqs. 125 and 126), with FT "the symmetric Fourier transform". The paper writes the field operator as a weighted sum of Z operators, which is a binary encoding. The excerpt read gives no numerical values of m and lambda and no spatial boundary condition.
- **Malpathak, Kallullathil, Loaiza, Fomichev, Arrazola and Izmaylov**, "Trotter simulation of vibrational Hamiltonians on a quantum computer", arXiv:2508.11865 (J. Chem. Theory Comput. 22, 95, 2026). Its real-space form uses 2^Nq grid points a mode at q_n = (n - 2^(Nq-1)) Delta with Delta = sqrt(pi 2^(1-Nq)), and shifted QFTs for the kinetic term. Its Hamiltonians, H2S among them, are generated with PennyLane, and the text read prints no potential energy surface.
- **Sawaya et al.**, "HamLib: A library of Hamiltonians for benchmarking quantum algorithms and hardware", arXiv:2306.13126 (Quantum 8, 1559, 2024), which holds vibrational and Bose-Hubbard instances.

Nothing about these instances had been computed.

### The instances

- **Primary, P1:** lattice phi^4, 2 sites of nq = 4 qubits (8 qubits), and **P2:** 3 sites of nq = 3 qubits (9 qubits). Both in d = 1 with a = 1, an open chain (one link for P1, two for P2), m = 1 and lambda = 1 with the paper's prefactors (m/2 and lambda/4!). The digitization is that of Eqs. 122 to 128 as printed. The encoding is binary: site s holds qubits nq s to nq s + nq - 1, the first the most significant bit of the field index j, and phi_j = -phi_max + j delta phi. FT is read as the centred discrete Fourier transform, FT_jk = e^(2 pi i (j - c)(k - c) / N) / sqrt(N) with c = (N - 1) / 2; pi^2 does not depend on the sign of the exponent. These choices (boundary, m, lambda, the reading of FT) are mine, not the paper's.
- **The terms** are the exact Pauli decomposition of this H: the diagonal part (mass, phi^4, link) by a Walsh transform, each site's pi^2 / 2 by the trace with every Pauli string on its nq qubits. Coefficients below 1e-12 in absolute value are dropped as rounding.
- **Not built: the vibrational instance.** Malpathak et al. print no surface, generating it needs PennyLane and an electronic-structure run that this environment does not have, and a HamLib file would have to be downloaded and pinned. Any instance I wrote down myself would not come from a confirmed source. So this pilot judges phi^4 only, and the note says so in its verdict.
- **For comparison only, not judged:** the spectral-rule time and the term count of the same two lattices on the grid of Malpathak et al. (spacing sqrt(2 pi / N), from (-N/2) Delta to (N/2 - 1) Delta), which is close to the issue's search, to see whether the cutoff explains a difference from its figures.

### The task, as the builder would make it

The time follows the spectral rule, t = pi / (lambda_max - lambda_min) on the full space, rounded to two significant figures; the task is uncontrolled, epsilon = 1e-3, the ancilla cap is 12 minus the system qubits (4 for P1, 3 for P2), the gate cap 400,000. Until a calibration on the pinned runner, the dense-op cap is taken from the existing task of the same width: 5,500 at 8 qubits (Hubbard 2x2) and 2,500 at 9 (Hubbard 1x4).

### The methods

- **Pauli-term Trotter (the reference family):** the repository's baselines, `tune` of `baselines/baselines.py` with the variants term-ordered, commuting-groups and, where it applies, parity-ancillas, and the formulas S2, S4 and BM4 of `research/kit/formulas.py` over its greedy commuting groups.
- **Split-operator (the new family):** two groups, the diagonal V (every Z string of H: mass, phi^4, links) and the kinetic K. K is applied as a QFT on each site, a diagonal phase in the momentum basis and the inverse QFT, its bit reversal done by relabelling and the centring phases of FT merged into the diagonal layers. Each controlled phase of the QFT is three Z rotations, exact where its angle is a multiple of pi/4. Formulas S2, S4 and BM4 over (V, K). Tuned like the baselines: for each step count, one rotation precision by bisection, refinement and a scan of looser values.
- **Second structured ideas, on the split-operator circuit:** (a) diagonal-phase merging: the single-qubit rotations of every controlled phase commute to an end of the QFT and are merged into the adjacent diagonal layer, so only its ZZ rotation stays inside the QFT; (b) equal angles shared: rotations of one diagonal layer with equal angles shared through ancillas by Hamming-weight phasing (`research/kit/rotations.py`), or paired.

Every circuit that a criterion uses passes `verify.verify_circuit` against the in-memory task, at an error of at most 0.98 epsilon.

### Criteria

A criterion holds for an instance when it holds on P1 or on P2, each judged on its own.

- **C1, the instance.** It is built as above and passes the builder's checks: the spectral rule, expm against eigh to 1e-12, the identity circuit at least 10 epsilon from the target, at most 12 qubits with the ancilla cap.
- **C2, it fits the check.** Every circuit the verdict uses is within the gate cap and the dense-op cap above, and verifies in under 60 s on this machine.
- **C3, a baseline.** A baseline built by `tune` of `baselines/baselines.py` passes at no more than 0.98 epsilon.
- **C4, the time is not degenerate.** At the spectral-rule time, the cheapest tuned circuit of each family (Pauli-term and split-operator, each without ancillas) uses at least 3 steps of its formula.
- **C5, it ranks a new family by a wide margin.** The cheapest tuned split-operator circuit without ancillas (plain QFT, idea (a) not used) has a T-count at least 30% below that of the cheapest tuned Pauli-term circuit without ancillas, any formula of either family.
- **C6, a second idea moves the frontier.** Idea (a) or (b) gives a circuit whose T-count or T-depth is at least 10% below that of every other measured circuit with at most as many ancillas.

**Verdict rule.** Go if C1 to C6 hold for one instance. Weaker go if C1 to C5 hold and C6 does not: the task would rank the split-operator family but only one structured idea. No-go otherwise. If C4 is the only criterion that fails, the note says so and also reports the steps at t = 1 (in units of 1/m), but that cannot make a go: a time other than the spectral rule's is a maintainer's decision, as for the families.

## Verdict in brief

- **No-go**, on both instances. C4 and C5 fail on P1 and on P2, and C1 fails on P2 as well.
- **The time is degenerate (C4).** The spectral-rule times are t = 0.009 (P1) and t = 0.016 (P2). The cheapest circuit of each family needs 1 step on P1 and 2 on P2.
- **A textbook split-operator step does not win by a wide margin (C5).** With a plain QFT it takes 25% fewer T gates than the best Pauli-term circuit on P1, and 18% fewer on P2, against a threshold of 30%. The reason is that the QFT's own controlled phases at pi/4 and pi/8 have to be synthesized too.
- **Merging the diagonal phases does move the frontier (C6).** Letting each diagonal rotation wait until a gate that does not commute with it absorbs the single-qubit parts of the QFT's controlled phases into the diagonal layers. That takes the split-operator circuit to 47% below the best Pauli-term circuit on P1 and 36% below on P2. Pairing equal rotations takes off another 11% on P1.
- **The baselines of `baselines/baselines.py` pass (C3), and everything fits the caps (C2).**
- **Not built: the vibrational instance**, as the criteria said: no confirmed source prints a potential energy surface.

## Setup

The script is `spikes/bosonic_task.py`, tested in `tests/test_bosonic_task.py`. It builds the task dicts in memory with the checks of `suite/generate/build_suite.py` (its `spectral_rule_time`, `identity_error` and tolerance) and judges every circuit it reports with `verify.verify_circuit`. Nothing under `verify/`, `suite/`, `baselines/` or `research/` changed. The figures below are saved in `spikes/bosonic_results/`.

- **The instance.** Coded as the criteria fix it. `tests/test_bosonic_task.py` checks the grid against Eqs. 123, 126 and 128, and the Pauli terms against H built directly from the matrices (to 1e-11).
- **The QFT.** `qft_ops` is the textbook circuit; with the reversal of the qubits it is the DFT (checked to 1e-15). Two things are done exactly by bookkeeping rather than with gates: the reversal is applied by relabelling the qubits (the QFT and the momentum phase act on the reversed qubits of each site), and the centring phases of FT cancel between K factors, so only one layer of them stays at each end of the circuit.
- **Correctness of the circuits.** With exact rotations, every split-operator circuit equals its formula built from dense matrices to 1e-14, for S2 and S4, with and without merging, at 1 and 2 steps (in the tests, on P2 and on a 4-qubit instance).
- **Tuning.** The baselines come from `baselines.tune` as it stands, with every variant that applies (term-ordered, commuting-groups, multirate at its three thresholds, and parity-ancillas). The kit's formulas and the split-operator circuits use the spike's `tune`, which follows the same rule: for each step count, a bisection on `PRECISION_GRID`, then refinement and the looser scan, stopping after two step counts that are no cheaper. Inside the loop it uses the kit's error routine and checks the caps. The circuit it settles on at each step count is then verified by `verify.verify_circuit`, and counts only if that receipt passes at 0.98 epsilon.
- **Reproduced.** The tuning ran on `main` at d3a7cd8. After this branch was merged with a later `main` (which changed `baselines/baselines.py` and `research/kit/`), `python spikes/bosonic_task.py recheck` rebuilt all 29 saved circuits from their method, steps and precision. Every one passed the verifier again with the same T-count and T-depth.
- **Machine.** One process, one BLAS thread, under the shared lock with a 6 GB cap, on a shared 8-core machine with a load of 25 to 50. The times are only relative.

## C1: the instances

| | P1: 2 sites x 4 qubits | P2: 3 sites x 3 qubits |
|---|---:|---:|
| phi_max (Eq. 128), pi_max | 6.98, 3.37 | 4.86, 2.26 |
| Pauli terms (Z strings, kinetic strings) | 83 (30, 52) | 52 (27, 24) |
| spectral spread, lambda_1 | 347.1, 270.1 | 200.7, 148.9 |
| t by the spectral rule | 0.009 | 0.016 |
| identity circuit's error (floor 0.01) | 1.408 | 1.439 |
| expm against eigh (limit 1e-12) | 1.6e-13 | **2.9e-12** |
| qubits with the ancilla cap | 8 + 4 | 9 + 3 |

- **P1 passes C1.**
- **P2 fails it.** At ||H t|| of about 3, expm and eigh differ by 2.9e-12, so the builder would refuse the task under its 1e-12 tolerance for a single task. The same number came out with one BLAS thread and with several. It would pass the tolerance of 1e-11 that the builder allows family members.
- **The cutoff sets the time.** At the top of the field grid, the phi^4 term alone is 99 on a P1 site and 23 on a P2 site. On the grid of Malpathak et al. (spacing sqrt(2 pi / N), a smaller phi_max), the same lattices give t = 0.027 (P1, 101 terms) and t = 0.042 (P2, 67 terms). Those are close to the issue's search figures of 0.027 and 0.045; its term counts, 82 and 51, differ from mine. So the issue's times come from that smaller cutoff. The paper's Eq. 128, as printed, makes the time three times shorter.
- **The kinetic strings commute almost entirely.** The greedy grouping puts the 52 kinetic strings of P1 into five commuting groups, and the 24 of P2 into three. A product formula over the greedy groups of the Pauli terms therefore has the same formula error as the split-operator formula over (V, K), to three digits, at every formula and step count measured: for S2 at one step, 0.939 epsilon on P1 and 1.342 on P2. So the two families differ in how K is compiled, not in their formula error.

## C2 and C3

- **C2 holds on both instances.** Every circuit the verdict uses has at most 101,515 gates (the cap is 400,000), at most 1,070 dense ops on P1 (cap 5,500) and 621 on P2 (cap 2,500), and verified in at most 10.2 s on P1 and 15.6 s on P2.
- **C3 holds on both.** The commuting-groups baseline of `baselines.tune` passes at 0.930 epsilon on P1 (1 step) and at 0.838 epsilon on P2 (2 steps). Every other variant passes as well, except multirate at thresholds 0.03 and 0.1 on P2, which found no passing precision at any step count up to 24.

## The tuned circuits

T-count, T-depth, ancillas, steps and verified error over epsilon. The rows without ancillas come first, cheapest first.

### P1, 8 qubits, t = 0.009

| circuit | family | steps | T-count | T-depth | ancillas | error / eps |
|---|---|---:|---:|---:|---:|---:|
| split S2, merged, paired rotations | split, ideas (a)+(b) | 1 | 3,458 | 1,126 | 0 | 0.974 |
| split S2, merged | split, idea (a) | 1 | 3,872 | 1,040 | 0 | 0.970 |
| split S2, plain QFT | split | 1 | 5,500 | 1,620 | 0 | 0.978 |
| kit S2, greedy groups | Pauli | 1 | 7,316 | 2,298 | 0 | 0.958 |
| baseline commuting-groups | Pauli | 1 | 7,360 | 2,854 | 0 | 0.930 |
| baseline term-ordered | Pauli | 1 | 8,054 | 3,998 | 0 | 0.914 |
| baseline multirate (0.01, 0.03, 0.1) | Pauli | 1 | 8,092 | 3,272 to 3,560 | 0 | 0.911 to 0.913 |
| split S4, merged | split, idea (a) | 1 | 14,188 | 3,786 | 0 | 0.956 |
| split S4, plain QFT | split | 1 | 21,128 | 6,640 | 0 | 0.929 |
| split BM4, plain QFT | split | 1 | 25,196 | 7,954 | 0 | 0.761 |
| kit S4 | Pauli | 1 | 33,144 | 10,480 | 0 | 0.963 |
| kit BM4 | Pauli | 1 | 39,040 | 12,508 | 0 | 0.907 |
| split S2, merged, Hamming-weight phasing | split, ideas (a)+(b) | 1 | 4,052 | 1,100 | 4 | 0.979 |
| baseline parity-ancillas | Pauli | 1 | 7,316 | 2,148 | 4 | 0.970 |

### P2, 9 qubits, t = 0.016

| circuit | family | steps | T-count | T-depth | ancillas | error / eps |
|---|---|---:|---:|---:|---:|---:|
| split S2, merged | split, idea (a) | 2 | 4,902 | 1,394 | 0 | 0.960 |
| split S2, plain QFT | split | 2 | 6,336 | 2,054 | 0 | 0.953 |
| baseline commuting-groups | Pauli | 2 | 7,718 | 2,440 | 0 | 0.838 |
| kit S2, greedy groups | Pauli | 2 | 7,718 | 2,544 | 0 | 0.928 |
| baseline multirate (0.01) | Pauli | 2 | 8,428 | 2,724 | 0 | 0.912 |
| baseline term-ordered | Pauli | 2 | 9,452 | 4,020 | 0 | 0.922 |
| split S4, merged | split, idea (a) | 1 | 10,912 | 2,744 | 0 | 0.951 |
| split S4, plain QFT | split | 1 | 14,982 | 4,926 | 0 | 0.635 |
| split BM4, plain QFT | split | 1 | 17,664 | 5,878 | 0 | 0.537 |
| kit S4 | Pauli | 1 | 18,528 | 5,862 | 0 | 0.902 |
| kit BM4 | Pauli | 1 | 20,852 | 6,592 | 0 | 0.918 |
| split S2, merged, Hamming-weight phasing | split, ideas (a)+(b) | 2 | 4,902 | 1,394 | 3 | 0.960 |
| baseline parity-ancillas | Pauli | 2 | 7,490 | 2,590 | 3 | 0.977 |

On P2, Hamming-weight phasing found no rotations of equal size worth sharing, so its circuit is the merged one with three idle ancillas. Paired rotations could not be built: `baselines/axis_words.py` has no word of at most 38 T gates within 5.6e-8 of one of the axes the tuner asked for.

## C4: the time is degenerate

At one step, a fourth-order formula's own error is 0.006 epsilon (S4) and 0.001 epsilon (BM4) on P1, and 0.016 and 0.002 epsilon on P2. With almost nothing left to the formula, the tuner's cheapest circuits are all second order:

- **P1:** S2 at 1 step in both families, with formula errors of 0.939 epsilon and 0.04 epsilon left for the words.
- **P2:** S2 at 2 steps (formula error 0.324 epsilon), since one step's 1.342 epsilon is over epsilon.

Each family's cheapest circuit uses 1 step (P1) or 2 (P2), against at least 3 required. **C4 fails on both.** Here the ranking is a count of rotations in one or two steps, which is exactly the situation where rounding to whole steps decides (#241, #285).

## C5: a textbook split-operator step against the Pauli terms

- **P1:** the plain-QFT split-operator circuit has T = 5,500 against 7,316 for the best Pauli-term circuit without ancillas (the kit's S2), 24.8% lower. Its T-depth is 1,620 against 2,298, 29.5% lower.
- **P2:** T = 6,336 against 7,718, 17.9% lower. T-depth 2,054 against 2,440, 15.8% lower.

The threshold was 30% in T-count. **C5 fails on both.**

The rotation counts show why. With exact rotations, one S2 step has these Z rotations, counting those that are exact T gates:

| | P1 | P2 |
|---|---:|---:|
| split-operator, plain QFT | 156 | 129 |
| kit S2 over Pauli groups | 156 | 96 |
| split-operator, merged | 96 | 81 |

The QFT replaces a site's 26 kinetic strings (P1) or 8 (P2) by six or three ZZ rotations in the momentum basis. But each QFT has controlled phases at pi/4 and pi/8 (P1), or at pi/4 (P2), and each of those is three rotations that have to be synthesized. On P2 a whole QFT costs more rotations than the kinetic strings it replaces. Some of the plain circuit's rotations are exact T gates (the controlled S), so its T-count still comes out below the Pauli circuit's on P2.

## C6: merging the diagonal phases

**Idea (a), merged diagonal phases.** A controlled phase is three Z rotations, one on each qubit and one on their parity. The single-qubit parts commute past everything up to the next H on their qubit, so they join the diagonal layer next to them, the potential V or the momentum phase. Only the parity rotation stays inside the QFT. The same rule merges the centring phases and any other diagonal rotation into one layer.

- **P1:** T = 3,872 and T-depth 1,040, 29.6% and 35.8% below the plain split-operator circuit, and 47.1% and 54.7% below the best Pauli-term circuit without ancillas.
- **P2:** T = 4,902 and T-depth 1,394, 22.6% and 32.1% below the plain circuit, and 36.5% and 42.9% below the best Pauli-term circuit (the commuting-groups baseline).

**Idea (b), equal angles.**

- **P1, paired rotations (no ancillas):** T = 3,458, 10.7% below the merged circuit, at 8% more T-depth (1,126).
- **P1, Hamming-weight phasing with 4 ancillas:** 4,052, which is worse than without it. The adders cost 8 T gates each, and few rotations have equal angles.

**C6 holds on both instances.** On P2 the merged circuit is at least 22.6% below every other measured circuit without ancillas on T-count, and at least 32% below on T-depth. The Hamming-weight circuit with 3 ancillas is the same circuit. On P1 the paired circuit is 10.7% below every other circuit without ancillas on T-count. The merged circuit is also 29.6% below every circuit that uses neither idea, and its T-depth, 1,040, is the lowest of all; it is 7.6% below the paired circuit's.

## Verdict: no-go

| | C1 | C2 | C3 | C4 | C5 | C6 |
|---|---|---|---|---|---|---|
| P1 | holds | holds | holds | **fails**: 1 step | **fails**: 24.8% | holds |
| P2 | **fails**: expm 2.9e-12 | holds | holds | **fails**: 2 steps | **fails**: 17.9% | holds |

By the rule fixed above, this is a no-go on both instances. C4 is not the only failure on either, so the rule does not call for the step counts at t = 1, and they were not measured.

The result in favour of the issue is C6. Treating the potential and the momentum phase as dense diagonal phase functions, and merging every diagonal rotation into them, takes 36% to 47% off the T-count of the repository's own Pauli-term baselines on this model. That is a method family no current task ranks. But at the spectral-rule time every competitive circuit has one or two second-order steps, so a task built this way would rank the rotation count of a single step, and step rounding would decide the ranking.

## What a suite change would need

These are not proposals. They are what the measurements say a phi^4 task would need before it could pass these criteria.

- **A longer time.** It would be a family time chosen by the maintainers, as for the chains, or a smaller cutoff than Eq. 128. The grid of Malpathak et al. triples t, to 0.027 and 0.042, which is still short; the full-space error rule makes the truncated high-field states set both the time and the error (#303). A task where formula order matters probably needs t of order 1, and then high orders and many steps; nothing was measured there.
- **The tolerance at 9 qubits.** P2 needs the expm against eigh check at 1e-11, as for family members, or a different reference computation.
- **Trusted code.** A builder for the model in `suite/generate/build_suite.py`, the task file, baselines that include the merged split-operator circuit (otherwise its first entry takes 36% to 47% at once), a calibration of the dense-op caps on the pinned runner (the caps used here are those of other tasks of the same width), a re-pinned manifest, and a new method tag for split-operator or diagonal-phase methods in `suite/suite.json` if the board is to show them.

## What was not verified

- **The source, as read.** Eq. 128 was read from the arXiv HTML rendering of v2, not from the PDF. As printed, it gives phi_max = 6.98 with pi_max = 3.37 on P1, which is far from the balanced cutoff that an optimum at lambda = 0 would suggest. If the HTML misprints it, the time changes. Reading FT as the centred DFT is mine, as are m = lambda = 1 and the open chain.
- **The vibrational instance** was not built (see the criteria).
- **The machine.** Times come from a loaded shared machine, not the pinned runner. No cap was calibrated.
- **The tuning.** One precision for every rotation of a circuit. The QFT's controlled phases are synthesized at that precision too. No approximate QFT and no semiclassical QFT were tried, and no other layout of the diagonal layers.
- **Paired rotations on P2** failed for want of an axis word at 5.6e-8. The step counts at t = 1 were not measured.
- **Nothing was written** under `submissions/` or `suite/`.

## What would make a retry worthwhile

- A decision on a family time, or on an error rule over low-energy states, that leaves at least three steps to the cheapest circuit.
- A pinned potential energy surface for a three-mode grid vibrational Hamiltonian, from a source that prints it or from a HamLib file pinned by hash.
- An axis-word synthesiser that reaches 1e-8, for pairing at the precisions this model asks for.
