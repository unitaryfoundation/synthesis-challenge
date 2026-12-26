---
title: "A small lattice phi^4 task: no-go on the published parameters, where one step is enough; the weaker coupling of the issue meets the same thresholds on 2 sites of 4 qubits, once the transform's phases are folded"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/308 proposes a small bosonic task: lattice phi^4 in a binary field basis at 2 or 3 sites, 8 or 9 qubits. Nothing on the board is bosonic. The claim to test is that such a task would rank two method families that no present task ranks: a split-operator step, which reaches the basis where the kinetic term is diagonal through a quantum Fourier transform, and the synthesis of a dense diagonal phase. The known risk is the time: the high-field states of the truncated register set the spectral spread, so the suite's rule gives a short time, at which one or two steps may be enough and rounding to whole steps would decide the ranking.

The pilot builds its task dicts in memory, tunes with `baselines/baselines.py` and checks every circuit with `verify/verify.py`. Nothing under `suite/`, `verify/` or `baselines/` changes.

## Digitization, fixed before any measurement

Read in the LaTeX source of arXiv:2312.11637 (Hariprakash, Modi, Kreshchuk, Kane and Bauer, "Strategies for simulating time evolution of Hamiltonian lattice field theories"), Section IV, and for the Fourier transform in the LaTeX source of arXiv:1808.10378 (Klco and Savage, "Digitization of Scalar Fields for Quantum Computing"), on 2026-12-25.

- **Hamiltonian, from the first paper's lattice Hamiltonian with a = 1:** H = sum_i [pi_i^2 / 2 + (m^2 / 2) phi_i^2 + (lambda / 4!) phi_i^4] + sum over links (phi_i - phi_j)^2 / 2. The paper prints the mass term as (m / 2) phi^2 and bounds its coefficient by m^2; at m = 1 the two agree.
- **Field grid, from the paper:** nq qubits a site hold N = 2^nq field values, phi = -phi_max, ..., phi_max in steps of d_phi = 2 phi_max / (N - 1), with phi_max = N sqrt(2 pi / (2N + 1)). That is phi_max = 4.8636 and d_phi = 1.3896 at nq = 3, and phi_max = 6.9815 and d_phi = 0.9309 at nq = 4.
- **Momentum, from the paper and from Klco and Savage:** pi = FT diag(pi_k) FT^-1 with N momentum values symmetric about zero and the symmetric Fourier transform FT_jk = exp(2 pi i j k' / N) / sqrt(N), j = 0, ..., N - 1, k' = -(N - 1)/2, ..., (N - 1)/2. The first paper states pi_max = pi / d_phi with a spacing of 2 pi_max / (N - 1), which taken literally is not a unitary transform. **My reading:** the spacing is 2 pi / (N d_phi), so that the transform is unitary and pi_max = (pi / d_phi)(N - 1)/N, which is what Klco and Savage state for it.
- **Parameters, from the paper's numerical study:** m = 1 and lambda = 32. The paper evolves a single site at nq = 3 with these and gives no instance of several sites.
- **My choices, not the paper's:** 2 sites of 4 qubits and 3 sites of 3 qubits, as the issue asks; an open chain, so 1 and 2 links; site i on qubits i nq to i nq + nq - 1, most significant bit first; the identity term dropped, as an uncontrolled task does not see it.
- **The issue's own digitization** (m = lambda = 1, d_phi = sqrt(2 pi / N)) is built only to compare the builder with the two term counts and times the issue quotes, and for the step counts of the time criterion as a second data point. The criteria are judged on the paper's parameters.

## Go/no-go criteria, fixed before any measurement

This section and the one above were committed on their own, before the Hamiltonian was built and before anything was computed. Known by then: the text of issue 308, the two papers above, `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` (Schwinger at the full-space time needs one second-order step at 10 qubits) and the tools of `research/kit/`. The thresholds are those the pilot was asked to use.

- **C1, split-operator.** On at least one of the two instances, a split-operator circuit beats the best Pauli-gadget product formula by at least 30% in verified T-count, at the same ancilla count (0) and with a verified error no larger.
- **C1, the split-operator circuit** is the plain one: a second-order formula over the potential (diagonal in the field basis) and the kinetic term, each kinetic exponential a Fourier transform to the momentum basis, one ZZ rotation per pair of qubits of a site, and the transform back. The transform is the textbook circuit, every controlled phase written as three rotations, and every rotation is one gridsynth word at one shared precision.
- **C1, the Pauli-gadget formula** is the lowest verified T-count among second- and fourth-order Suzuki formulas over commuting groups of the Pauli strings of H in the field basis, tuned by `baselines.tune_suzuki` through `spikes/v03_candidates.py`, without ancillas.
- **C1, equal error.** Both are tuned to pass with an error of at most 0.98 epsilon. If the split-operator circuit comes out with the larger error of the two, its precision is tightened until it does not, and that circuit is the one compared.
- **C2, a second structured idea.** One more idea lowers the best verified T-count of C1's instance by at least 5%, the board's significance bar, at the same ancilla count. Two are named now, and either counts: (a) folding the phases of the whole circuit before synthesis with `research/kit/phases.py`, which should cancel the single-qubit phases of each Fourier transform against its inverse across the diagonal blocks; (b) pairing the equal rotations of different sites into one parity-controlled gate with `rotations.paired` of `research/kit/rotations.py`. Resynthesis of the potential with ancillas (Hamming-weight phasing of the equal link angles) is a third, tried only with budget to spare, and it would count in the cell of its own ancilla count.
- **C3, the time.** At the time proposed for the task, the Pauli-gadget formula of C1 with the lowest verified T-count uses at least 3 steps.
- **C3, first the suite's rule:** t = pi / (lambda_max - lambda_min) on the full space, to two significant figures, for each instance.
- **C3, if that fails, one family-style time, fixed now:** 3 times the spectral-rule time of the 8-qubit instance (2 sites of 4 qubits), to two significant figures, for both instances. This is the convention of the two chain families, whose times are close to 3 times the spectral-rule time of their 8-qubit member (`fieldnotes/2026-12-22-v02-time-families-and-rz-track.md`). Both times are reported.
- **C4, fit.** Every circuit reported verifies with `verify/verify.py` within the 400,000-gate cap and within the dense-op caps `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` compares with: 8,000 at 8 qubits, and 5,800 at 9 qubits without ancillas (2,300 and 1,100 with 1 and 2).

**Verdict rule.** Go if C1 to C4 hold together on one instance at one of the two times. No-go if one of them fails on both instances at both times. Not decided if the compute budget (no command over about ten minutes, on a shared laptop) stops a criterion from being measured; the note then gives the command still to run.

**What would qualify a go.** If only idea (a) meets C2, the note says so plainly: folding is a compiler pass that exists in the kit, so it shows that the plain circuit has slack, not that a new family of methods has room.

## Second round: a family time on the instances of the merged pilot, fixed before measuring at it

This section was committed on its own on 2026-12-26, after the first round below it in time and before anything was computed on P1 or P2 at the time it fixes.

**What changed.** While this pilot ran, another pilot of the same issue was merged: `fieldnotes/2026-12-25-bosonic-task-pilot.md`, with `spikes/bosonic_task.py`. Its verdict is a no-go at the spectral rule's times, and the first condition it names for a retry is a family time that leaves at least three steps to the cheapest circuit. That question is what is left for this note. Its spectral-rule figures are not measured again here; the first round of this note is kept as a cross-check.

**The instances** are now the merged note's P1 (2 sites of 4 qubits) and P2 (3 sites of 3), built by `spikes/bosonic_task.py`: the grid of arXiv:2312.11637 with m = 1 and lambda = 1. They differ from the instances of my first round in two ways. The coupling is 1 where mine took the 32 of the paper's numerical study. And the momentum values are spaced 2 pi_max / (N - 1) with pi_max = pi / d_phi, as the paper prints them, where I read the spacing as 2 pi / (N d_phi); that makes the kinetic term (N / (N - 1))^2 times mine, 14% more at 4 qubits. The field grid, the open chain and the qubit order are the same.

**The time: t = 0.027 for both instances.** It is the rule fixed in the criteria above before any measurement, applied to P1: 3 times the spectral-rule time of the 8-qubit instance, 3 x 0.009, to two significant figures, for every member. The reason is the one given there: it is the convention of the two chain families. Nothing else was considered. By coincidence it is the time the issue quotes for its own, narrower grid.

**Known before measuring.** The merged note's figures at t = 0.009 and 0.016: one second-order step has a formula error of 0.939 epsilon on P1 and 1.342 on P2, a fourth-order step 0.006 and 0.016. Scaling those as t^3 and t^5 predicts about 5 second-order steps on P1 and 3 on P2, or 2 fourth-order steps on P1, so I expect C3 to hold; that is an expectation, not a measurement. Also known: everything in the first round below, on other instances. There the same rule gave t = 0.0014 on my lambda = 32 instances and failed C3, and two cases outside that verdict (the issue's digitization at t = 0.027, and lambda = 32 at t = 0.0048) met the thresholds on 2 sites of 4 qubits.

**What is measured, all verified by `verify/verify.py`, all without ancillas:**

- **The Pauli-gadget circuit** of C1 as committed: second- and fourth-order Suzuki over commuting groups, both orders of the groups, through `baselines.tune_suzuki` (`spikes/bosonic_phi4.py pauli`). And the best Pauli-term circuit of the merged note's kind: the kit's S2 over greedy groups, tuned by the merged spike (`spikes/bosonic_task.py tune --family pauli --formula S2 --time 0.027`). The lower T-count of the two tools is the reference.
- **The split-operator circuit** with the plain transform, from both spikes (`split --variant plain`, and `tune --family split --formula S2 --time 0.027`), second order; the lower T-count counts.
- **The split-operator circuit with merged diagonal phases,** from both spikes (`split --variant fold`, and `tune ... --merge`); the lower T-count counts. Fourth-order formulas of the split family (S4, O4, BM4) are tuned too if second order needs more than 4 steps, since the cheapest circuit of the family is what C3 and the merged note's C4 ask about.

**Thresholds, unchanged.** C1: the plain split-operator circuit at least 30% below the Pauli-gadget circuit in T-count, its error no larger. C2: merging the phases at least 5% below the best circuit without it; pairing is reported if the budget allows, and it is not needed for C2. C3: the Pauli-gadget circuit with the lowest T-count uses at least 3 steps; I also report the steps of the cheapest split-operator circuit, which the merged note's C4 asks for as well. C4: within 400,000 gates and the dense-op caps named above (8,000 and 5,800), and I also compare with the merged note's stricter 5,500 and 2,500.

**Verdict rule.** Go for the family time if C1 to C4 hold together on P1 or on P2 at t = 0.027. No-go if one of them fails on both. Either way it is a finding for a maintainer: a time other than the spectral rule's is their decision, as the merged note says.

## First round: verdict in brief

- **No-go on the instance as fixed.** With the parameters of the paper (m = 1, lambda = 32) the spectral rule gives t = 0.00048 for 2 sites of 4 qubits and t = 0.0013 for 3 sites of 3. One second-order step then has an error of 4% and 6% of epsilon before synthesis, so C3 fails. The family-style time fixed in advance, t = 0.0014, fails it too: one step is still enough on both instances. C1 fails at every one of the four cases: the plain split-operator circuit needs 22% to 42% more T gates than the best Pauli-gadget formula in three, and 28.8% fewer in the fourth, against a threshold of 30%.
- **The same thresholds are met elsewhere, outside the verdict.** On the digitization the issue quotes (m = lambda = 1), which was built as a second data point, the 2 sites of 4 qubits at the spectral rule's own time, t = 0.027, meet all four: the best Pauli-gadget formula takes 4 steps and 27,166 T, the plain split-operator circuit 18,416 T (32.2% fewer), folding its phases 11,798 T (35.9% fewer again), and pairing the equal rotations of the two sites 7,342 T. So do the paper's parameters at ten times their spectral time, t = 0.0048, a time not fixed in advance: 20,812, 14,296, 8,892 and 5,584 T at 3 steps. The 3 sites of 3 qubits fail C1 there too (18.0% fewer).
- **Why.** A Fourier transform costs the same at any step size, while the Pauli strings of the kinetic term cost less as the time shrinks: at t = 0.00048, 56 of the 134 rotations of the best Pauli-gadget circuit are smaller than the precision and synthesise to nothing. A split-operator method has something to win only when the time is long enough for several steps, and at 4 qubits a site it wins by a wide margin only after its single-qubit phases are folded away.
- **What I would do with it:** not promote the instance as fixed. Rerun as a pilot of its own the 2 sites of 4 qubits (8 qubits), with the instance and the time fixed first on physical grounds, because here they were found after the criteria failed. The 3 sites of 3 qubits should be dropped.

## What was built

The script is `spikes/bosonic_phi4.py`, tested in `tests/test_bosonic_phi4.py`. Every command and the line it printed are in `spikes/bosonic_phi4_results.txt`. All circuits use no ancilla, and every T-count, T-depth, error and dense-op count below is the verifier's figure for the tuned circuit.

- **The Hamiltonian** is built twice, from Z strings and one-site Pauli decompositions, and from dense one-site matrices; the tests compare the two. The kinetic term of a site in the field basis has 8, 26 and 80 Pauli strings at 3, 4 and 5 qubits.
- **The builder reproduces the issue's figures:** with m = lambda = 1 and a spacing of sqrt(2 pi / N), 82 terms and t = 0.027 for 2 sites of 4 qubits, 51 terms and t = 0.045 for 3 sites of 3.
- **Pauli-gadget formulas** (`pauli`): second- and fourth-order Suzuki over commuting groups, the potential as one group and the kinetic strings in greedy groups, tuned by `baselines.tune_suzuki` through `spikes/v03_candidates.py`. Two orders of the groups: the potential outermost (`v-first`), where it merges across steps, or at the centre (`v-last`), where it is applied once a step.
- **Split-operator circuits** (`split`): a formula over the potential and the kinetic term, the potential outermost. `plain` is the circuit of C1. `fold` passes it through `research/kit/phases.py` before synthesis. `lean` makes the same cancellations by hand and puts the rotations of different sites in one layer; it has the rotation count of `fold` in every case, which the tests check on small instances. `paired` is `lean` with equal rotations of a layer paired by `paired_rotations.rotation_layer` of `spikes/paired_rotations.py`.
- **Before synthesis** each kinetic block equals the exact exponential of the kinetic matrix to 1e-12, and the four variants are one unitary (tests).

## Measurements

Run on a shared laptop on 2026-12-25 and 2026-12-26, at most two processes at a time, each tuning in 10 seconds to 5 minutes.

### The Hamiltonians

`census`. The spread is lambda_max - lambda_min on the full space, lambda_1 the sum of the absolute coefficients, and the gap the difference of the two lowest eigenvalues.

| instance | qubits | terms (diagonal, kinetic) | phi_max | spread | t by the rule | lambda_1 t | lowest gap |
|---|---:|---|---:|---:|---:|---:|---:|
| paper, 2 sites of 4 qubits | 8 | 82 (30, 52) | 6.98 | 6,483.7 | 0.00048 | 2.32 | 1.83 |
| paper, 3 sites of 3 qubits | 9 | 51 (27, 24) | 4.86 | 2,367.4 | 0.0013 | 2.10 | 0.46 |
| issue, 2 sites of 4 qubits | 8 | 82 (30, 52) | 4.70 | 115.3 | 0.027 | 2.85 | 1.09 |
| issue, 3 sites of 3 qubits | 9 | 51 (27, 24) | 3.10 | 69.1 | 0.045 | 2.67 | 1.06 |
| paper, 2 sites of 5 qubits | 10 | 215 (55, 160) | 9.95 | 26,431 | 0.00012 | 2.46 | 2.06 |
| issue, 2 sites of 5 qubits | 10 | 215 (55, 160) | 6.87 | 345.4 | 0.0091 | 2.91 | 1.09 |

With the paper's parameters the quartic term at the edge of the register, (32 / 24) phi_max^4, is 3,168 a site at 4 qubits. It sets the spread, and the kinetic term, at most 5.0 a site, is under a five-hundredth of it. The spectral rule's time is therefore about 1/3,600 of pi over the lowest gap. At 3 qubits a site the paper's grid no longer resolves the model: the gap is 0.46 where 4 and 5 qubits give 1.83 and 2.06.

### C3, the time

`steps`: the fewest steps whose error with exact rotations is within 0.98 epsilon, with that error over epsilon. No circuit is synthesised here.

| instance | t | Pauli S2, v-first | Pauli S2, v-last | Pauli S4, v-first | split S2 | split O4 |
|---|---:|---|---|---|---|---|
| paper, 2x4 | 0.00048 (rule) | 1 (0.036) | 1 (0.072) | 1 (0.000) | 1 (0.036) | 1 (0.000) |
| paper, 2x4 | 0.0014 (fixed in advance) | 1 (0.826) | 2 (0.343) | 1 (0.048) | 1 (0.826) | 1 (0.013) |
| paper, 3x3 | 0.0013 (rule) | 1 (0.059) | 1 (0.117) | 1 (0.000) | 1 (0.059) | 1 (0.000) |
| paper, 3x3 | 0.0014 (fixed in advance) | 1 (0.073) | 1 (0.145) | 1 (0.000) | 1 (0.073) | 1 (0.000) |
| issue, 2x4 | 0.027 (rule) | 4 (0.560) | 5 (0.676) | 1 (0.078) | 4 (0.558) | 1 (0.020) |
| issue, 3x3 | 0.045 (rule) | 3 (0.928) | 5 (0.653) | 1 (0.138) | 3 (0.926) | 1 (0.033) |
| paper, 2x4 | 0.0048 (10 times the rule) | 3 (0.789) | 4 (0.686) | 2 (0.960) | 3 (0.789) | 2 (0.302) |
| paper, 2x4 | 0.014 (30 times the rule) | 8 (0.786) | 9 (0.868) | 7 (0.870) | 8 (0.786) | 4 (0.526) |
| paper, 3x3 | 0.013 (10 times the rule) | 4 (0.652) | 5 (0.772) | 2 (0.595) | 4 (0.652) | 2 (0.166) |
| issue, 2x5 | 0.0091 (rule) | 2 (0.826) | 3 (0.702) | 1 (0.016) | 2 (0.823) | 1 (0.004) |
| paper, 2x5 | 0.00012 (rule) | 1 (0.009) | 1 (0.017) | 1 (0.000) | 1 (0.009) | 1 (0.000) |

- **C3 fails on the instance as fixed, at both times.** The tuned Pauli-gadget formula with the lowest T-count uses 1 step in all four cases (tables below). The time fixed in advance turned out to be a poor fallback: 3 times the 8-qubit time is 0.0014, which is the 9-qubit instance's own time to within 8%, and on the 8-qubit instance the error of one step only rises to 0.83 epsilon.
- **The degeneracy is a matter of coupling, not of bosons.** With lambda = 1 the same rule gives 3 to 4 steps at 8 and 9 qubits. The risk the issue names is real and its size depends on how far the edge of the register lies above the states of interest.
- **It grows with the register.** At 5 qubits a site the issue's digitization is down to 2 steps and the paper's needs a hundredth of epsilon.
- **Split and Pauli-gadget formulas need the same steps.** The kinetic strings of a site do not all commute, but at these times that error is invisible next to the commutator of potential and kinetic term: the two columns agree to within 0.003 epsilon.

### Tuned circuits on the instance as fixed (C1, C2, C4)

`pauli <name> --order 2|4 --grouping v-first|v-last [--paired]` and `split <name> --variant plain|fold|lean|paired`, with `--time 0.0014` for the second time. Every circuit here has 1 step, except the one marked. Columns: T-count / T-depth / verified error in units of 1e-4 / dense ops.

| method | 2x4, t = 0.00048 | 2x4, t = 0.0014 | 3x3, t = 0.0013 | 3x3, t = 0.0014 |
|---|---|---|---|---|
| Pauli S2, v-first | 5,756 / 2,156 / 9.22 / 168 | **7,576** / 2,928 / 9.12 / 198 | 4,256 / 1,428 / 6.59 / 120 | 4,168 / 1,384 / 8.49 / 120 |
| Pauli S2, v-last | **3,798** / 1,506 / 9.43 / 158 | 10,396 / 4,262 / 8.19 / 352 (2 steps) | **3,274** / 1,048 / 9.52 / 123 | **3,196** / 1,022 / 9.68 / 123 |
| Pauli S4, v-first | 25,940 / 10,394 / 8.02 / 728 | 31,716 / 12,628 / 8.70 / 834 | 18,228 / 5,890 / 8.65 / 498 | 19,904 / 6,426 / 8.66 / 522 |
| Pauli S4, v-last | 23,864 / 9,844 / 8.26 / 786 | 26,552 / 11,032 / 9.60 / 848 | 16,522 / 5,494 / 9.35 / 537 | 16,344 / 5,386 / 9.20 / 537 |
| split, plain (C1) | 5,384 / 1,987 / 9.53 / 128 | 5,392 / 2,001 / 8.76 / 128 | 4,058 / 1,310 / 6.18 / 102 | 3,916 / 1,250 / 9.44 / 102 |
| split, fold (C2 a) | 3,884 / 1,666 / 8.76 / 100 | 3,768 / 1,628 / 9.53 / 100 | 3,124 / 1,143 / 9.60 / 87 | 3,016 / 1,091 / 9.01 / 87 |
| split, lean | 3,876 / 1,273 / 8.79 / 100 | 3,836 / 1,257 / 9.52 / 100 | 3,092 / 1,043 / 9.41 / 87 | 3,016 / 1,018 / 8.92 / 87 |
| split, paired (C2 b) | 2,380 / 1,421 / 8.58 / 100 | 2,384 / 1,462 / 8.84 / 100 | 2,556 / 1,180 / 8.82 / 87 | 2,470 / 1,130 / 9.50 / 87 |
| Pauli S2 paired, best order | 2,152 / 1,614 / 9.59 / 218 | 3,770 / 2,658 / 9.48 / 212 | 2,434 / 1,086 / 9.23 / 135 | 2,394 / 1,062 / 9.46 / 135 |
| **C1: plain against the best Pauli** | 41.8% more | 28.8% fewer | 23.9% more | 22.5% more |

- **C1 fails in all four cases.** Where the plain circuit has the larger error of the two (2x4 at t = 0.00048) it already loses on T-count, so it was not tightened. In the one case it wins, its error is the smaller.
- **C2 holds through pairing everywhere, and through folding only where it is close.** Against the best circuit without the idea, folding gives +2.3%, -30.1%, -4.6% and -5.6%; pairing on top of the best of those gives -37.3%, -36.7%, -17.3% and -18.1%.
- **Pairing is not a split-operator idea.** The last row pairs the equal rotations of the Pauli-gadget formula itself, which was not among the ideas named in advance. With both sides paired the Pauli-gadget formula is the cheaper one in three of the four cases, by 3% to 11%; the transform wins only at 2x4 and t = 0.0014 (36.8% fewer).
- **C4 holds.** The largest circuit here has 82,574 gates of 400,000 and 848 dense ops of 8,000; at 9 qubits 537 of 5,800.
- **Why the transform loses at these times.** The plain kinetic block of a 4-qubit site has 28 synthesised rotations whatever the step, against 26 Pauli strings whose angles shrink with it. At t = 0.00048 the best Pauli-gadget circuit averages 28 T a rotation where the plain split circuit averages 46; counted once by hand at the tuned precision, 56 of its 134 rotations synthesise to the empty word.

### Outside the verdict: the issue's digitization at its spectral time

Not judged by the rule above: the criteria were fixed for the paper's parameters, and this instance was to give step counts only. The thresholds are applied as written. Columns: steps / T-count / T-depth / verified error in units of 1e-4 / dense ops.

| method | issue 2x4, t = 0.027 | issue 3x3, t = 0.045 |
|---|---|---|
| Pauli S2, v-first | 4 / **27,166** / 11,036 / 9.55 / 734 | 3 / **12,526** / 4,110 / 9.71 / 324 |
| Pauli S2, v-last | 5 / 30,948 / 13,126 / 9.66 / 964 | 5 / 17,886 / 5,970 / 6.53 / 561 |
| Pauli S4, v-first | 1 / 32,804 / 13,298 / 7.91 / 910 | 1 / 18,340 / 5,922 / 8.95 / 522 |
| Pauli S4, v-last | 1 / 30,482 / 12,918 / 7.29 / 964 | 1 / 16,670 / 5,524 / 8.78 / 561 |
| split S2, plain (C1) | 4 / 18,416 / 6,493 / 6.94 / 422 | 3 / 10,272 / 3,170 / 9.62 / 252 |
| split S2, fold (C2 a) | 4 / 11,798 / 5,022 / 9.04 / 310 | 3 / 7,660 / 2,765 / 9.58 / 207 |
| split S2, lean | 4 / 11,920 / 4,106 / 7.16 / 310 | 3 / 8,026 / 2,895 / 9.52 / 207 |
| split S2, paired (C2 b) | 4 / 7,342 / 4,819 / 7.99 / 310 | 3 / 6,446 / 2,991 / 9.77 / 207 |
| Pauli S2 paired, v-first | 4 / 16,092 / 12,754 / 9.17 / 758 | 3 / 10,000 / 4,514 / 9.72 / 348 |
| split O4, lean | 1 / 14,812 / 5,119 / 6.66 / 380 | 1 / 11,008 / 3,954 / 9.63 / 327 |
| split BM4, lean | 1 / 16,802 / 5,832 / 9.69 / 450 | 1 / 13,162 / 4,726 / 8.24 / 387 |
| split O4, paired | 1 / 8,866 / 5,842 / 9.01 / 380 | 1 / 9,516 / 4,487 / 9.78 / 327 |
| **C1: plain against the best Pauli** | 32.2% fewer | 18.0% fewer |
| **C2 a: fold against plain** | 35.9% fewer | 25.4% fewer |
| **C2 b: paired against fold** | 37.8% fewer | 15.8% fewer |
| **C3: steps of the best Pauli formula** | 4 | 3 |
| **Split against Pauli, both paired** | 54.4% fewer | 35.5% fewer |

- **2 sites of 4 qubits meet all four thresholds,** C1 by a narrow margin: 32.2% against 30%, with the plain circuit's error the smaller of the two. The margin that matters comes with folding: 56.6% fewer T gates than the best Pauli-gadget formula, and 54.4% fewer when both sides pair their equal rotations.
- **3 sites of 3 qubits fail C1.** With 8 kinetic strings a site there is little for a transform to replace.
- **Formula choice is ranked too, by whole steps.** Second order at 4 and 3 steps beats the fourth-order O4 and BM4 at 1 step by 20% to 39% without pairing (lean against lean). On 3x3 the three-step circuit sits at 0.93 epsilon before synthesis, so its words need a precision of 1e-5: the rounding the issue warns of is still visible at 3 steps.
- **T-depth is a second axis here.** Layering the sites (lean) gives the lowest T-depth, 4,106, and pairing the lowest T-count at a T-depth of 4,819, so the two would both sit on a frontier.

### Outside the verdict: the paper's parameters at ten times the spectral time

t = 0.0048 on 2 sites of 4 qubits, a time chosen after the two fixed in advance had failed. Columns as above.

| method | paper 2x4, t = 0.0048 |
|---|---|
| Pauli S2, v-first | 3 / **20,812** / 8,434 / 9.45 / 546 |
| Pauli S2, v-last | 4 / 24,408 / 10,350 / 8.90 / 744 |
| Pauli S4, v-first | 2 / 75,560 / 31,078 / 9.65 / 1,790 |
| split S2, plain | 3 / 14,200 / 5,065 / 9.50 / 324 |
| split S2, plain, error held to the Pauli formula's (C1) | 3 / 14,296 / 5,089 / 9.18 / 324 |
| split S2, fold | 3 / 8,892 / 3,786 / 9.78 / 240 |
| split S2, paired | 3 / 5,584 / 3,615 / 9.74 / 240 |
| Pauli S2 paired, v-first | 3 / 10,568 / 8,068 / 9.65 / 576 |

The same picture as the issue's digitization: 3 steps, the plain circuit 31.3% below the best Pauli-gadget formula once its error is held to that formula's (`--limit 0.9448`), folding 37.4% below plain, pairing 37.2% below that. With both sides paired the split circuit has 47.2% fewer T gates than the Pauli-gadget formula.

### Ten qubits: 2 sites of 5 qubits

The issue's digitization at its spectral time, t = 0.0091. Only these three circuits were tuned at ten qubits, each in 80 to 180 seconds, and the dense ops are compared with the 5,800 of the ten-qubit families. Columns as above.

| method | issue 2x5, t = 0.0091 |
|---|---|
| Pauli S2, v-first | 2 / 40,088 / 17,252 / 9.45 / 989 |
| split S2, plain | 2 / 18,312 / 5,436 / 9.12 / 401 |
| split S2, fold | 2 / 12,220 / 4,286 / 9.68 / 293 |

- **The transform wins without help at 5 qubits a site:** the plain circuit has 54.3% fewer T gates than this Pauli-gadget formula, and the folded one 69.5% fewer. The other Pauli-gadget formulas were not tuned; by their rotation counts with exact rotations (1,065 for S2 v-last at 3 steps, 1,755 and 1,850 for S4 at 1 step, against 773) none should come close.
- **The time is degenerate again:** 2 steps. With the paper's parameters one step has an error of 0.009 epsilon at the rule's t = 0.00012.

## What the pilot shows about the two method families

- **The split-operator step is ranked only when the time is not degenerate,** and then mostly through what is done to the transform. Per kinetic exponential of a 4-qubit site the plain circuit has 28 synthesised rotations and 18 T gates; after folding, 12 and 6. Folding removes every single-qubit phase: those of a transform cancel against its inverse across the momentum phase or across the potential, and the layer that makes the transform symmetric turns what is left at the two ends of the circuit into Clifford gates. That is specific to this structure, but it is a pass the kit already has, so by the qualification fixed above it shows slack in the plain circuit more than a new family.
- **The dense diagonal phase was not tested as a family.** The potential is 30 Z strings at 2x4 (7 a site and 16 on the link) and 27 at 3x3, one rotation each, and no way was found to resynthesise it as a whole without ancillas: the on-site strings have distinct angles, and the link's 16 angles are powers of two times one angle, which suits Hamming-weight phasing or an adder but not a shorter list of rotations. Pairing takes the equal angles of mirrored link strings and of the two sites, which is the idea the chain families already rank.
- **The advantage should grow with the qubits of a site.** The kinetic term has 8, 26 and 80 Pauli strings a site at 3, 4 and 5 qubits; the folded transform and momentum phase have 5, 12 and 22 synthesised rotations.

## Verdict

**No-go for the task as fixed before measuring:** lattice phi^4 with the parameters of arXiv:2312.11637 at the spectral rule's time, or at 3 times the 8-qubit time, on either instance. C3 and C1 fail on both instances at both times; C2 holds through pairing and C4 holds.

| criterion | paper 2x4, rule | paper 2x4, t = 0.0014 | paper 3x3, rule | paper 3x3, t = 0.0014 | issue 2x4 (not judged) | issue 3x3 (not judged) |
|---|---|---|---|---|---|---|
| C1, at least 30% fewer T | no (41.8% more) | no (28.8%) | no (23.9% more) | no (22.5% more) | 32.2% | 18.0% |
| C2, at least 5% more | pairing only | yes, both | pairing only | yes, both | both | both |
| C3, at least 3 steps | no (1) | no (1) | no (1) | no (1) | 4 | 3 |
| C4, fits | yes | yes | yes | yes | yes | yes |

**Not decided:** whether a phi^4 task with another instance or time is a go. The measurements outside the verdict say it could be, on 2 sites of 4 qubits; they do not decide it, because the instance and the time were looked for after the criteria had failed.

## Improvements this suggests

- **Fix the instance on physical grounds, then the time.** The paper's lambda = 32 with a grid chosen for lambda = 0 puts most of the register where the quartic term is in the thousands. A second pilot should take either a weaker coupling from a source, or the paper's coupling with a smaller phi_max chosen for it (the paper says such a scan is possible and cites Klco and Savage for it), and state why before measuring.
- **A time rule for bosonic registers.** The full-space spectral rule measures the truncation, not the model. Two candidates, both new conventions that a maintainer has to accept: a fixed multiple of the rule, as the chain families use (10 times gives 3 to 4 second-order steps here), or the rule on the low-energy states the digitization is meant to resolve. For scale, pi over the lowest gap is about 1.7 on the paper's 2x4 instance, some 3,600 times its spectral time. Second order already takes 8 steps at 30 times the rule, so by extrapolation, not by measurement, that time is far beyond the 400,000-gate cap.
- **Keep 8 qubits as 2 sites of 4, drop 3 sites of 3.** At 3 qubits a site the transform has almost nothing to replace and the paper's grid does not resolve the model.
- **State in the task text that the plain transform is not the baseline to beat.** If the task is promoted, seed it with the folded circuit (`split --variant fold`) and the paired one, so that the first entries start from 11,798 and 7,342 T and not from a circuit a compiler pass halves.
- **Ancillas for the diagonal phase.** 8 qubits leave 4 ancillas. Hamming-weight phasing of the link's equal angles, or an adder that turns the link's 16 rotations into fewer, is the test of the diagonal-phase family that this pilot did not make.

## What this does not show

- **Only two times were fixed in advance,** and both failed C3 on the paper's parameters. Everything at t = 0.0048, at ten qubits and on the issue's digitization is exploratory.
- **The tuner is coarse.** `baselines.tune_suzuki` bisects the precision in 5 rounds, so two circuits with the same rotations differ by up to 5% (fold and lean on 3x3: 7,660 and 8,026). The 32.2% and 31.3% margins of C1 are inside that noise of the 30% threshold; the 54% to 57% margins after folding are not.
- **One grouping of the kinetic strings** (greedy commuting groups, 5 at 4 qubits a site) and two orders of the groups. No fitted or reordered Pauli-gadget formula, no parity or sharing ancillas, no optimised splitting beyond O4 and BM4.
- **No ancilla circuit at all,** so the cells with 1 to 4 ancillas are unknown.
- **The 3-mode grid vibrational instance the issue also names was skipped.**
- **No cap was calibrated,** and nothing was written under `submissions/` or `suite/`.
- **The paper gives no instance of several sites.** The open chain, the sizes and the reading of the momentum spacing are mine, as the digitization section says.

## What is still to run

STILL_TO_RUN
