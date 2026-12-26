---
title: "A small lattice phi^4 task at a family time: at 3 times the spectral rule's time the split-operator step wins by 38% on 2 sites of 4 qubits, but a one-step fourth-order formula is still the cheapest circuit there"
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

## Second round: verdict in brief

- **By the letter of the criteria above, P1 at t = 0.027 is a go; I would not call it one.** The cheapest Suzuki formula over Pauli terms takes 5 steps and 34,472 T (C3). The plain split-operator circuit takes 21,476 T at no larger an error, 37.7% fewer (C1, threshold 30%). Merging the diagonal phases gives 14,532 T, 30.7% below the best circuit without it (C2, threshold 5%). Everything fits (C4).
- **The qualification:** C3 as I wrote it looks only at Suzuki formulas. The fourth-order formula O4 of `research/kit/formulas.py` passes in 1 step on P1 and is the cheapest circuit of both families: 31,860 T over Pauli terms (7.6% below the 5 steps) and 13,968 T with merged phases (3.9% below). So the condition the merged note names for a retry, at least three steps to the cheapest circuit, is not met on P1 at 3 times the rule. The frontier there is still a one-step circuit, by a margin the size of the tuners' scatter.
- **P2 fails C1 and passes the rest.** 3 steps for the cheapest circuit of every family, O4 included, but the plain split-operator circuit is only 18.5% below the Pauli-term circuit. Merging gives 24.1% more.
- **What I would do with it:** keep the no-go of the merged note for the spectral rule, and treat 3 times that time as not yet enough on its own. A retry should fix a longer time before measuring. By step counts with exact rotations, at 9 times the rule (t = 0.081) every formula tried needs at least 3 steps on P1 and second order has the fewest rotations; that is an estimate, and no circuit was tuned there.

## Second round: measurements

All on P1 and P2 at t = 0.027, on 2026-12-26, on a shared laptop, at most two processes at a time, each tuning in 12 seconds to 4 minutes. Every figure is `verify.verify_circuit`'s for the tuned circuit; all pass, with no ancilla. Every command and what it printed are in `spikes/bosonic_phi4_results.txt`. I merged `main` into the branch and used both spikes: `spikes/bosonic_task.py` as merged (unchanged), and my own `spikes/bosonic_phi4.py`, to which P1 and P2 were added with the momentum spacing as printed; `tests/test_bosonic_phi4.py` checks that its terms equal the merged builder's to 1e-9.

Columns: steps / T-count / T-depth / verified error in units of 1e-4 / dense ops. "mine" is `spikes/bosonic_phi4.py` (`baselines.tune_suzuki`), "merged" is `spikes/bosonic_task.py` (its own tuner, with a finer search of the precision).

| circuit | P1, 2 sites of 4 qubits | P2, 3 sites of 3 qubits |
|---|---|---|
| Pauli S2, potential outermost (mine) | 5 / **34,472** / 14,148 / 8.95 / 910 | 3 / **11,488** / 3,756 / 9.42 / 324 |
| Pauli S2, potential at the centre (mine) | 7 / 45,464 / 19,432 / 9.79 / 1,340 | 4 / 13,814 / 4,590 / 9.61 / 453 |
| Pauli S4, potential outermost (mine) | 2 / 68,470 / 28,154 / 8.88 / 1,790 | 1 / 18,044 / 5,838 / 9.09 / 522 |
| Pauli S4, potential at the centre (mine) | 2 / 64,340 / 27,428 / 8.17 / 1,904 | 1 / 16,506 / 5,480 / 8.06 / 561 |
| Pauli S2, the kit's groups (merged) | 5 / 34,472 / 10,808 / 8.75 / 910 | 3 / 11,488 / 3,724 / 9.05 / 324 |
| Pauli O4 (merged) | 1 / 31,860 / 9,992 / 9.60 / 910 | 1 / 17,190 / 5,460 / 9.57 / 522 |
| Pauli BM4 (merged) | 1 / 38,466 / 12,060 / 8.77 / 1,086 | not run |
| split S2, plain transform (mine) | 5 / 22,868 / 8,053 / 9.71 / 520 | 3 / 9,930 / 3,059 / 9.74 / 252 |
| split S2, plain transform (merged) | 5 / 20,968 / 6,592 / 9.48 / 508 | 3 / 9,360 / 3,074 / 9.10 / 249 |
| the same, error held to 0.8749 epsilon (mine) | 5 / 23,176 / 8,203 / 8.31 / 520 | not needed |
| the same, error held to 0.8749 epsilon (merged) | 5 / 21,476 / 6,750 / 8.74 / 508 | not needed |
| split O4, plain transform (merged) | 1 / 21,044 / 6,624 / 9.15 / 508 | 1 / 14,878 / 4,910 / 9.77 / 393 |
| split S2, merged phases (mine, `fold`) | 5 / 14,532 / 6,208 / 9.66 / 380 | 3 / 7,106 / 2,573 / 9.25 / 207 |
| split S2, merged phases (merged) | 5 / 14,532 / 3,820 / 9.76 / 380 | 3 / 7,106 / 1,886 / 8.39 / 207 |
| split O4, merged phases (merged) | 1 / 13,968 / 3,716 / 9.70 / 380 | 1 / 11,018 / 2,752 / 9.65 / 327 |
| split BM4, merged phases (merged) | 1 / 16,646 / 4,404 / 9.56 / 450 | not run |
| split S4, merged phases (merged) | 2 / 28,294 / 7,402 / 9.66 / 730 | not run |
| split S2, merged and paired (mine) | 5 / 9,056 / 5,940 / 9.66 / 380 | 3 / 5,828 / 2,730 / 8.83 / 207 |
| split O4, merged and paired (mine) | 1 / 8,714 / 5,740 / 9.22 / 380 | not run |

**Fixed in advance and not:** the Suzuki circuits, the kit's S2, the plain and merged split circuits, and the fourth-order split formulas on P1 were in the list committed before measuring. The O4 and BM4 circuits over Pauli terms, O4 with the plain transform, and O4 on P2 were added after O4 had won on P1.

Against the thresholds, taking the lower T-count of the two tools as fixed in advance:

| criterion | P1 | P2 |
|---|---|---|
| C3, steps of the cheapest Suzuki formula over Pauli terms, at least 3 | 5, holds | 3, holds |
| steps of the cheapest Pauli-term circuit of any formula tried | 1 (O4, 7.6% cheaper) | 3 |
| steps of the cheapest split-operator circuit, merged phases | 1 (O4, 3.9% cheaper) | 3 |
| C1, plain split-operator circuit against that Suzuki formula, at least 30% | 37.7% fewer, holds | 18.5% fewer, fails |
| the same with my plain circuit | 32.8% fewer | 13.6% fewer |
| cheapest plain split circuit against the cheapest Pauli-term circuit, any formula | 34.2% fewer | 18.5% fewer |
| C2, merged phases against the best circuit without, at least 5% | 30.7% fewer, holds | 24.1% fewer, holds |
| pairing on top of merging | 37.7% fewer | 18.0% fewer |
| cheapest merged circuit against the cheapest Pauli-term circuit | 56.2% fewer | 38.1% fewer |
| C4, gates of 400,000 and dense ops, largest circuit | 178,210 and 1,904, holds | 46,751 and 561, holds |

- **C1 at equal error.** Both Pauli S2 circuits on P1 have 34,472 T, with errors of 0.8953 and 0.8750 epsilon. The plain split circuits came out with larger errors, so both were tuned again under 0.8749 epsilon; those are the circuits compared. On P2 the comparison fails without tightening, which could only add T gates.
- **The two builders agree where they should.** With merged phases they give the same T-count on both instances, 14,532 and 7,106, from different code: mine passes the plain circuit through `research/kit/phases.py`, the merged spike lets each diagonal rotation wait. The plain circuits differ by 7% at one precision (22,836 and 21,240 T gates counted in the built circuits on P1 at 2.7e-5, not verified), a matter of how the transform's own phases are laid out. T-depth differs by layout too: the merged spike's layers give 3,820 where mine give 6,208.
- **Pairing** works through `spikes/paired_rotations.py` in my builder and takes 38% off on P1 and 18% on P2. The merged spike's paired layer stops on both instances with no axis word within 5.6e-8, the failure its note reports for P2. The first round below found that pairing helps the Pauli-term formula as well; that was not run here.
- **C4.** The dense ops are also inside the merged note's stricter 5,500 and 2,500.
- **Why 3 times is not enough on P1.** One second-order step has an error of 0.939 epsilon at the rule's time; at 3 times that time, 5 steps have 0.745. O4 has the rotations of 5 second-order steps in its 1 step (300 after merging, for both) and its error there is 0.377 epsilon, so it can afford coarser words.
- **Longer times on P1, with exact rotations only** (`steps P1 --time T`, no T-count). At t = 0.054: S2 9 steps and 516 rotations after merging, O4 2 steps and 570. At t = 0.081: S2 12 steps and 678, O4 3 steps and 840, S4 4 steps and 1,110, BM4 3 steps and 1,002.

## Second round: verdict

**For the family time t = 0.027: the committed rule says go on P1, and the result does not support promoting it.** C1 to C4 hold together on P1, so by the verdict rule fixed above this is a go for the family time. But C3 was written for Suzuki formulas, and the cheapest circuit of each family on P1 is one step of O4. A task at this time would have its frontier set by a one-step circuit, which is the degenerate case the issue, the merged note and the brief of this pilot all wanted to rule out. P2 has 3 steps for every cheapest circuit and fails C1 at 18.5%.

**Not decided:** whether a longer family time is a go. Nothing was tuned beyond t = 0.027 on P1 and P2, and a time other than the spectral rule's is a maintainer's decision.

**The qualification fixed in advance applies in part.** Merging phases is a pass the kit already has. Here the second idea, pairing, also clears 5% on its own, in my builder only.

## First round, kept as a cross-check

Before the merged note existed, this pilot measured other instances: the same lattices and field grid with lambda = 32 and a momentum spacing of 2 pi / (N d_phi) ("paper"), and the digitization the issue quotes, m = lambda = 1 with a field spacing of sqrt(2 pi / N) ("issue"). The spread is 6,483.7 and 2,367.4 on the paper instances (t = 0.00048 and 0.0013 by the rule) and 115.3 and 69.1 on the issue's (t = 0.027 and 0.045); the builder reproduces the 82 and 51 terms and the two times the issue quotes. The judged cases were the paper instances at the rule's time and at t = 0.0014, the family time of that round. **Its verdict was a no-go:** one step is enough in all four, and the plain circuit never reaches 30%.

Verified T-counts, no ancilla. T-depth, error and dense ops of each, and the other circuits of that round, are in `spikes/bosonic_phi4_results.txt`. "Best Pauli" is the cheapest of S2 and S4 in two orders of the groups.

| case | steps | best Pauli | split, plain | split, folded | folded and paired | plain against Pauli |
|---|---:|---:|---:|---:|---:|---|
| paper 2x4, t = 0.00048 (rule) | 1 | 3,798 | 5,384 | 3,884 | 2,380 | 41.8% more |
| paper 2x4, t = 0.0014 (fixed in advance) | 1 | 7,576 | 5,392 | 3,768 | 2,384 | 28.8% fewer |
| paper 3x3, t = 0.0013 (rule) | 1 | 3,274 | 4,058 | 3,124 | 2,556 | 23.9% more |
| paper 3x3, t = 0.0014 (fixed in advance) | 1 | 3,196 | 3,916 | 3,016 | 2,470 | 22.5% more |
| issue 2x4, t = 0.027 (rule) | 4 | 27,166 | 18,416 | 11,798 | 7,342 | 32.2% fewer |
| issue 3x3, t = 0.045 (rule) | 3 | 12,526 | 10,272 | 7,660 | 6,446 | 18.0% fewer |
| paper 2x4, t = 0.0048 (not fixed in advance) | 3 | 20,812 | 14,296 | 8,892 | 5,584 | 31.3% fewer |
| issue 2x5, t = 0.0091 (rule; one Pauli formula tuned) | 2 | 40,088 | 18,312 | 12,220 | not run | 54.3% fewer |

**Does it agree with the merged note?** No figure can be compared one to one, because no Hamiltonian is shared: the merged note's spectral-rule figures on P1 and P2 are its own, and I did not measure them again. On P1 and P2 my builder gives its terms, its spreads (347.1 and 200.7), its times and its error of one second-order step on P1 (0.939 epsilon). In kind the two rounds agree on every point they share:

- **Where one or two steps are enough, the plain transform does not reach 30%.** The merged note has 25% and 18% fewer. Mine has 29% fewer to 42% more: at lambda = 32 the rule's time is 19 times shorter, and the Pauli rotations of the kinetic term then fall below the precision and cost nothing (56 of 134 at t = 0.00048, counted once by hand), while a transform costs the same at any step.
- **Merging the phases takes a further quarter to a third off,** 23% to 37% below plain here, 23% and 30% in the merged note.
- **Split-operator and Pauli-term formulas have the same formula error,** to within 0.003 epsilon: the kinetic strings of a site that do not commute do not show.
- **The 3-qubit sites never reach 30%,** in either note, at any time.
- **One thing only the first round shows:** the degeneracy is a matter of coupling and cutoff. With the issue's narrower grid the rule's own time leaves 4 and 3 second-order steps, and 2 sites of 4 qubits then pass C1 at 32.2%; with lambda = 32 even 3 times the rule leaves 1.

## Improvements this suggests

- **Word the step criterion on the cheapest circuit of any formula.** My C3 named Suzuki formulas and so passed on P1 while O4 won in one step. The merged note's wording, the cheapest tuned circuit of each family, is the right one, and O4 and BM4 belong in the set.
- **A longer family time for a retry, fixed before measuring.** 9 times the spectral rule's time of P1, t = 0.081, is the shortest of the three times looked at where every formula needs at least 3 steps with exact rotations. The chain families' factor of about 3 does not carry over to this model.
- **Or an error rule over low-energy states.** Not tried here. For scale, on the lambda = 32 instance pi over the lowest gap is about 3,600 times the spectral rule's time.
- **Keep 2 sites of 4 qubits, drop 3 sites of 3.** With 8 kinetic strings a site there is little for a transform to replace: C1 fails there in both notes at every time.
- **Seed the task with the merged circuit, not the plain one,** so that entries do not start from a circuit a compiler pass shortens by 30%.
- **Do not take lambda = 32 on this grid.** The quartic term at the edge of the register is 3,168 a site at 4 qubits against a kinetic term of at most 5.0, and the task measures the truncation.

## What this does not show

- **One family time,** fixed in advance, on two instances. The step counts at 0.054 and 0.081 are with exact rotations and no circuit was tuned there.
- **The margins by which O4 wins on P1, 3.9% and 7.6%, are of the size of the tuners' scatter:** my tuner gave 7,660 and 8,026 T for two layouts of one set of rotations in the first round. So "one step is cheapest" may be a tie. A tie between 1 step and 5 is still the degenerate case.
- **The repository's baseline variants were not run at t = 0.027** (parity, multirate and the others of `baselines.tune`); the Pauli-term reference is second- and fourth-order Suzuki through `baselines.tune_suzuki`, and the kit's S2, O4 and BM4.
- **No ancilla circuit,** no pairing in the Pauli-term formula at this time, and BM4 and S4 only on P1.
- **No cap was calibrated,** and nothing was written under `submissions/` or `suite/`. The 3-mode vibrational instance the issue also names was not built.
- **The first round's cases at t = 0.0048, at ten qubits and on the issue's digitization were exploratory:** their times and instances were not fixed in advance.

## What is still to run

Each command is `uv run --frozen python` followed by the line. None was launched: the first is over the budget of ten minutes a command, and the others need a time fixed in a note first.

- **The baseline variants at the family time:** `spikes/bosonic_task.py baselines --name P1 --time 0.027`, and the same for P2. At the rule's time, with 1 step, the merged pilot's saved runs took 94 to 1,442 seconds a variant.
- **A longer time, after fixing it:** `spikes/bosonic_task.py tune --name P1 --family pauli --formula S2 --time 0.081`, the same with `--formula O4`, then `--family split` with and without `--merge` for S2 and O4. Estimated from 12 steps against 5: about 220,000 gates for the Pauli-term circuit, inside the cap.
- **Pairing in the Pauli-term formula:** `spikes/bosonic_phi4.py pauli P1 --order 2 --grouping v-first --paired --time 0.027`. Below a precision of 3e-5 the pairing search takes minutes a circuit.
