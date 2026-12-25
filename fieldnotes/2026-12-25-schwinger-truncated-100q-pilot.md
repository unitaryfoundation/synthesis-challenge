---
title: "A 100-qubit Schwinger model with electric interactions truncated at one spatial site fits the certified bound at expansion order 4, a go for #310, though it ranks formula choice much as the two chains do"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/310: does a 100-qubit staggered Schwinger model, with the electric interaction truncated beyond λ̄ = 1 spatial sites as in Farrell, Illa, Ciavarella and Savage (arXiv:2401.08044), fit the bound of `verify/certified.py` within the caps of the existing 100-qubit tasks for a fourth-order formula, and does a baseline pass?

The script is `spikes/schwinger_truncated.py`, tested in `tests/test_schwinger_truncated.py`. It uses `verify/certified.py` and the certified tuning of `baselines/baselines.py` as they stand on `main` at f568c2d, and builds its task dicts in memory. Nothing under `suite/`, `verify/` or `baselines/` changed.

## Go/no-go criteria, fixed before any measurement

This section was committed on its own, in the first commit of this pull request, before the paper's Hamiltonian was built and before anything was computed. Known by then: the text of issue 310, `fieldnotes/2026-12-24-relevance-and-scale.md` (the untruncated model at 100 qubits has 5,148 terms and is over the work cap), `fieldnotes/2026-12-24-patch-norm-bound-pilot.md` (expansion order 4 is much cheaper than 5 or 6) and the five committed entries of the two 100-qubit chains. The criteria below are unchanged.

- **C1, the instance.** The Hamiltonian, m, g, the truncation and the boundary are taken from the paper, each with where it is stated. Whatever the paper leaves open, or whatever is changed to fit 100 qubits (the paper uses 112), is named. This is a condition on the build, not a go/no-go by itself.
- **C2, the bound fits.** For a fourth-order Suzuki formula over commuting groups of the truncated Hamiltonian on 100 qubits (50 spatial sites, Jordan-Wigner), with at least one grouping, the bound takes at most 30,000,000 units of work, half of the 60,000,000-unit cap, at some expansion order from 4 to 6, and the Hamiltonian has at most 20,000 terms.
- **C3, a baseline passes.** `baselines.tune_certified`, at an expansion order that meets C2, gives a formula that passes `certified.structure()` and `certified.certify()` with a certified error of at most 0.98 epsilon, every rotation a real gridsynth word.
- **The time.** By the convention of the two 100-qubit tasks, the evolution time of the 10-qubit member of the same family: t = pi / (lambda_max - lambda_min) of the truncated Hamiltonian on 10 qubits (5 spatial sites) with the same parameters, over the full space, rounded to two significant figures, as `spectral_rule_time` in `suite/generate/build_suite.py` does. epsilon = 0.001.

**Verdict rule.** Go if C2 and C3 hold with the instance of C1. No-go otherwise.

**Does it rank something the chains do not?** Judged separately, and it qualifies a go without reversing it. The levers an entry has under the formula format are the grouping, the order of the groups (which one is in the middle), the formula (Suzuki, BM4 or another splitting), the steps and the precision of each word. For each, the effect measured here is compared with the same measurement on the two 100-qubit chains, from their committed baselines or measured the same way:

- **M1, formula.** The T-count of the tuned BM4 baseline over that of the tuned fourth-order Suzuki baseline.
- **M2, grouping.** The T-count of the best tuned fourth-order Suzuki baseline over the worst, across the groupings that commute (for instance by Pauli letter, or even and odd hops with the diagonal part as one group).
- **M3, words.** The number of distinct rotation angles in one step of the Suzuki baseline, which decides whether a per-rotation choice of precision has anything to work on.

If none of M1 to M3 differs from both chains by more than 20%, the note says that the task ranks formula choice as the chains do, and its case rests on the physics it adds.

## Verdict in brief

- **Go.** C2 holds at expansion order 4 only: fourth-order Suzuki takes 13.3 to 20.3 million units of work (22% to 34% of the cap) across two groupings and three orders of the groups, and BM4 16.4 to 24.7 million. Order 5 takes 61 to 95 million units, and order 6 went past 60 million before it finished. C3 holds: a Suzuki baseline passes at 9 steps with T = 2,337,192, and a BM4 one at 6 steps with T = 1,776,816.
- **540 terms** at 100 qubits, of range at most 3, against 5,148 untruncated.
- **t = 0.38** by the convention, lambda_1 t = 78.61, about half that of the chains.
- **It ranks formula choice much as the chains do.** BM4 saves 24% of Suzuki's T gates here against 32% to 35% on the chains (M1), the grouping by hop parity saves 14% against 5% on the Heisenberg chain (M2), and a step has 109 distinct angles, between the chains' 5 and 204 (M3). By the letter of the rule M3 differs from both chains by more than 20%; it sits between them, so it offers no lever the Heisenberg chain does not already offer more of. The case for the task is the physics: the board's first lattice gauge theory at 100 qubits, with a staggered mass and diagonal terms of range 3.
- **One change to the tooling:** `baselines/baselines.py` expands every certified bound to order 6, which does not fit here. A suite change needs a per-task expansion order and a grouping rule for this model.

## What the paper states

Read in the LaTeX source of arXiv:2401.08044v2 (11 June 2024, "Quantum Simulations of Hadron Dynamics in the Schwinger Model using 112 Qubits"; Phys. Rev. D 109, 114510), confirmed on its abstract page on 2026-12-25.

- **Hamiltonian, Eq. (1):** H = (m/2) sum_j [(-1)^j Z_j + I] + (1/2) sum_j (sigma+_j sigma-_{j+1} + h.c.) + (g^2/2) sum_{j <= 2L-2} (sum_{k <= j} Q_k)^2 with Q_k = -(1/2)[Z_k + (-1)^k I], on 2L staggered sites, in axial gauge, with open boundaries, no background field and the Jordan-Wigner mapping, the staggered lattice spacing set to one. The hopping is (1/4)(X_j X_{j+1} + Y_j Y_{j+1}).
- **Truncation, Eqs. (2) and (5):** the electric term is rewritten in the Q = 0 sector in a CP-symmetric form that decouples the two halves of the lattice (Eq. 2), then in spatial charges and dipoles, and the interactions beyond λ̄ spatial sites are dropped (Eq. 5 for even L, its appendix for odd L). Eq. (6) gives the λ̄ = 1 interaction in Pauli form, for even L of at least 4, identity dropped.
- **Parameters:** m = 0.5 and g = 0.3 "throughout this work", λ̄ = 1 for time evolution (correlation length about 0.5 spatial sites). The hardware runs use L = 56 (112 qubits), and the classical checks L = 12.
- **Evolution:** second-order Trotter, ordered kinetic-odd, kinetic-even, mass, electric, at t = 1 to 14 with 2 ceil(t/2) steps (step at most 1). No fault-tolerant count is given.

**C1 holds, with three choices named.** L = 50 (100 qubits) instead of 56, which keeps L even so that Eq. (6) applies; the truncated operator is used on the full space, though it was derived for the Q = 0 sector, since the bound certifies the whole unitary; and the time follows the board's convention rather than the paper's, which starts at t = 1 (below).

**The builder is checked against the paper exactly** (`python spikes/schwinger_truncated.py check`, in rationals): Eq. (5) at λ̄ = 1 equals Eq. (6) term by term at L = 4, 6, 8, 12 and 50; Eq. (5) without truncation equals Eq. (2), and Eq. (2) equals the electric term of Eq. (1), on every Q = 0 basis state at L = 3 to 6, which covers the odd-L form of the appendix as well.

## Measurements

`census`, `work`, `tune` and `chains`. Each job ran alone under a 6 GB memory cap, one process, on a shared machine with many other jobs, so times are only relative; work units are exact.

### The Hamiltonian at 100 qubits

- **540 terms:** 99 XX and 99 YY hops (coefficient 1/4), 100 Z, and 242 ZZ terms, 98 of range 1, 96 of range 2 and 48 of range 3. The two halves of the lattice have no ZZ term between them, only the hop between qubits 49 and 50. The untruncated electric term has 4,950 Z and ZZ terms at this size, so 5,148 with the hops, as `fieldnotes/2026-12-24-relevance-and-scale.md` found.
- **Coefficients:** 57 distinct values, from -0.295 to 1.09125. The ZZ coefficients grow linearly towards the outer ends, (g^2/2)(L/2 - 3/4 - n) on the left half, because Gauss's law is integrated in from each end: a charge near an end sets the field on more links.
- **lambda_1 = 206.8675.** The file lists the hops by parity of the bond, then the Z terms, then the ZZ terms in greedy colours of disjoint supports, so that the T-depth layout of `certified.resources`, which follows file order, stays shallow.

### The time

The spectral rule on the 10-qubit member (L = 5, the appendix's odd-L form): lambda_max - lambda_min = 8.2833, pi / 8.2833 = 0.3793, so **t = 0.38** and lambda_1 t = 78.60965. The Q = 0 sector has the same spread, at 6, 8, 10 and 12 qubits, so the choice of sector does not move t. For the trend: 0.65 at 6 qubits, 0.48 at 8, 0.31 at 12.

The paper's own times are 1 to 14, so 0.38 is shorter than its first point. That is the same kind of gap as the chains' (`fieldnotes/2026-12-24-relevance-and-scale.md`), and the reason to keep the convention is that the 100-qubit task then matches a 10-qubit family member that can be simulated exactly. For scale, the same tuning at the paper's longest time, t = 14 (`tune --time 14`), passes with 789 steps of Suzuki 4 (even, odd, diagonal), words at precision 8.1e-11, T = 269,724,384, T-depth 5,142,702 and a certified error of 9.564e-4, within the same 13,391,652 units of work, since the work does not depend on t. That is 115 times the T-count of t = 0.38 for 37 times the time; at 789 steps, rounding to whole steps no longer decides a ranking.

### Work (C2)

Fourth-order Suzuki and BM4 over three groups. "Pauli-type" is every XX hop, every YY hop, and the diagonal part; "even-odd-diagonal" is the even hops, the odd hops (each XX with its YY), and the diagonal part. The order column lists the groups as the symmetric formula meets them, outermost first: in Suzuki 4 the outermost group merges across the five second-order blocks and is met six times a step, the second ten times and the centre five times. `tune_certified` tries the three orders that its `middle` parameter gives. "Odd, even, diagonal" is the paper's own order. XX and YY give identical bounds when swapped.

| grouping | formula | order | rotations a step | work at order 4 | of the cap | steps for the bound at epsilon / 2 |
|---|---|---|---:|---:|---:|---:|
| pauli-type | Suzuki 4 | XX, YY, diagonal | 3,294 | 14,148,194 | 23.6% | 12 |
| pauli-type | Suzuki 4 | XX, diagonal, YY | 4,509 | 20,254,573 | 33.8% | 17 |
| pauli-type | BM4 | XX, YY, diagonal | 3,933 | 17,378,308 | 29.0% | 7 |
| pauli-type | BM4 | XX, diagonal, YY | 5,391 | 24,719,737 | 41.2% | 14 |
| even-odd-diagonal | Suzuki 4 | odd, even, diagonal | 3,298 | 13,340,258 | 22.2% | 11 |
| even-odd-diagonal | Suzuki 4 | even, odd, diagonal | 3,290 | 13,391,652 | 22.3% | 11 |
| even-odd-diagonal | Suzuki 4 | even, diagonal, odd | 4,510 | 19,172,984 | 32.0% | 9 |
| even-odd-diagonal | BM4 | odd, even, diagonal | 3,938 | 16,418,542 | 27.4% | 6 |
| even-odd-diagonal | BM4 | even, odd, diagonal | 3,928 | 16,466,564 | 27.4% | 6 |
| even-odd-diagonal | BM4 | even, diagonal, odd | 5,392 | 23,535,804 | 39.2% | 7 |

Each took 31 to 53 s here, at a peak of 128 MB. At order 4 the rows X_1 to X_3 of the bound are at the level of rounding (about 1e-14), as they should be for a fourth-order formula, and the whole bound sits in the remainder pieces.

- **Expansion order 5, Suzuki:** 64,527,171 units (pauli-type, XX, YY, diagonal: 8 steps at epsilon / 2), 94,843,141 (pauli-type, XX, diagonal, YY: 12), 61,345,588 (even-odd-diagonal, even, odd, diagonal: 7) and 89,988,234 (even-odd-diagonal, even, diagonal, odd: 6): 102% to 158% of the cap, at 148 to 228 s each and a peak of 197 MB. So order 5 would cut the Suzuki steps from 11 to 7 but does not fit.
- **Expansion order 6:** stopped at 60,000,000 units after 153 s (even-odd-diagonal, even, odd, diagonal). The expansion to order 6 does every commutator the expansion to order 5 does, and more, so every order-6 bound here is over the cap.

**C2 holds at order 4:** 13.3 million units at best, 22% of the cap, and every Suzuki configuration within the 30 million that C2 allows. 540 terms, against a cap of 20,000.

### Baselines (C3)

`baselines.tune_certified` at expansion order 4 with real gridsynth words, each formula checked again by `structure()` and `certify()`; the second and third were also written out in the file format and parsed back first (that step was added to the script after the first run):

| grouping | formula | order | steps | precision | T-count | T-depth | rotations | distinct angles a step | certified error | formula bound | words |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| even-odd-diagonal | Suzuki 4 | even, odd, diagonal | 9 | 1.94e-8 | 2,337,192 | 44,964 | 29,610 | 109 | 9.682e-4 | 7.759e-4 | 1.923e-4 |
| pauli-type | Suzuki 4 | YY, XX, diagonal | 10 | 1.23e-8 | 2,708,840 | 51,580 | 32,940 | 109 | 9.599e-4 | 8.362e-4 | 1.237e-4 |
| even-odd-diagonal | BM4 | odd, even, diagonal | 6 | 5.26e-8 | 1,776,816 | 33,960 | 23,628 | 174 | 9.580e-4 | 4.554e-4 | 5.026e-4 |

All pass at a certified error of at most 0.98 epsilon. **C3 holds.** The tuning took 156 to 248 s each here. With the diagonal group second the bound allows 8 Suzuki steps instead of 9, but each step has a third more rotations, so the tuning keeps it at the centre. The BM4 baseline has the paper's order.

### Against the two 100-qubit chains

The chains' figures are those of their committed baselines (`submissions/baseline-heisenberg-chain-100q-suzuki4-certified/`, `submissions/baseline-heisenberg-chain-100q-bm4-certified/`, `submissions/baseline-hubbard-chain-100q-suzuki4-certified/`, `submissions/baseline-hubbard-chain-100q-bm4-certified/`), all at expansion order 6.

| task | terms | t | lambda_1 t | expansion | Suzuki 4: steps, T-count, T-depth | BM4: steps, T-count, T-depth | Suzuki 4 work |
|---|---:|---:|---:|---:|---|---|---:|
| Schwinger, truncated (this note) | 540 | 0.38 | 78.6 | 4 | 9, 2,337,192, 44,964 | 6, 1,776,816, 33,960 | 13,391,652 |
| Heisenberg chain | 397 | 0.4 | 140.8 | 6 | 12, 2,558,232, 42,264 | 7, 1,654,072, 27,230 | 25,007,964 |
| Hubbard chain | 347 | 0.97 | 167.8 | 6 | 16, 3,018,176, 96,576 | 9, 2,041,632, 65,376 | 39,325,196 |

So the truncated Schwinger task costs about what the chains cost: its T-counts are within 7% to 23% of theirs. It needs half their lambda_1 t, but its bound must stop at order 4, which is looser. The chains fit at order 6 (`chains --certify` on their committed entries: Suzuki 4 at 41.7% and 65.5% of the cap, BM4 at 51.9% and 81.5%); this model, with its diagonal terms of range 3, is over the cap from order 5.

### Does it rank something the chains do not?

- **M1, formula:** BM4 over Suzuki 4 is 0.760 here (BM4 saves 24%), against 0.647 on the Heisenberg chain and 0.676 on the Hubbard chain. That differs by 17.6% and 12.4%, within 20% of both.
- **M2, grouping:** the best Suzuki grouping over the worst is 0.863 here (hops by parity save 14% over hops by letter). On the Heisenberg chain, the same tuning by Pauli letter, at expansion order 6 as its committed baseline, gives 13 steps and T = 2,685,514 against the committed even-odd 2,558,232, so 0.953. That differs by 9.4%, within 20%. The Hubbard chain has no second grouping in `baselines/baselines.py`: its hops carry Jordan-Wigner strings with mixed letters, so the grouping by letter is refused.
- **M3, words:** 109 distinct angles in a Suzuki step here, against 204 on the Heisenberg chain (its disordered field) and 5 on the Hubbard chain. This differs from both by more than 20%, so by the letter of the rule fixed above the note may not say that the task ranks formula choice only. But it lies between the two: an entry that tunes the precision of each word has less to work on here than on the Heisenberg chain.

My reading, which goes beyond the rule as written: **the task ranks formula choice much as the chains do.** It is again a chain with a commuting diagonal group, the formula and grouping effects are of the size the chains show, and nothing in the format is open here that is closed there. What it adds is the model, and one difference of method: its bound fits only at expansion order 4, so a formula that needs a tighter bound to pay off (more factors, or higher order) is judged under a looser one.

## Verdict: go

C2 and C3 hold with the instance of C1, so by the rule fixed above this is a go. A task would be the board's first lattice gauge theory at 100 qubits. It would mostly rank formula choice, as the two chains do.

## What a suite change would contain

A maintainer's pull request, bumping the suite version, re-pinning `verify/validator_manifest.json`, calibrating `max_work` on the pinned runner (`calibration/calibrate_caps.py`), adding the task page in `site/`, and seeding its baselines in the same pull request. No change under `verify/` is needed. The fields, in the shape of `suite/tasks/lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3.json`:

- **id:** `lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3`; track `lattice-evolution`, role `scored`, check `bound`.
- **model:** `schwinger_truncated`, a new builder in `suite/generate/build_suite.py` that reproduces `terms()` of `spikes/schwinger_truncated.py`; `hamiltonian_source` null.
- **system_qubits** 100, **target_qubits** 100, **controlled** false, **max_ancillas** 0, **max_terms** 20,000, **max_work** 60,000,000 (Suzuki 4 takes 22% to 34% of it, BM4 27% to 41%).
- **t** 0.38 (the spectral rule on the 10-qubit member), **epsilon** 0.001, **lambda1_t** 78.60965.
- **terms:** the 540 terms above, in the builder's order: hops by bond parity, then Z, then ZZ by colour.
- **description:** "50-site open staggered Schwinger model (m = 0.5, g = 0.3, no background field), Jordan-Wigner, with the CP-symmetric electric interaction of the zero-charge sector truncated beyond one spatial site (Farrell et al., arXiv:2401.08044, Eq. 6), identity dropped. Uncontrolled e^{-iHt}. Checked by a provable error bound, not by simulation."
- **scenario:** the Hamiltonian the paper evolves on 112 qubits, at 100 qubits and at the time of the 10-qubit family, saying that the truncation is part of the task, that the operator is certified on the full space although it was derived for the zero-charge sector, and that no fault-tolerant count is published for it.
- **baselines:** `CERTIFIED_GROUPING` in `baselines/baselines.py` needs `"schwinger_truncated": "even-odd-diagonal"` and that rule in `split_terms` (even hops, odd hops, then every Z and ZZ term); and `CERTIFIED_EXPANSION`, fixed at 6 for every task today, must become 4 for this one, or the baseline's bound runs over the cap. With those, the two baselines above: Suzuki 4 at 9 steps (T = 2,337,192) and BM4 at 6 (T = 1,776,816).
- **A small family:** the same builder gives 6, 8 and 10 qubits (t = 0.65, 0.48 and 0.38 by the spectral rule). The 8-qubit member uses Eq. (6); the 6- and 10-qubit members use the appendix's odd-L form, which is checked above only in its untruncated limit.

## What this does not show

- No cap was calibrated on the pinned runner, and no baseline was written under `submissions/`. Times are from a heavily loaded shared machine.
- The truncation's effect on the physics was not re-examined. The paper itself remarks that its vacuum evolves at λ̄ = 1, possibly because λ̄ = 1 is too small for exponential convergence; the task would take the truncated operator as given.
- The bound's tightness on this model was not measured against an exact error, and O4 and other splittings were not tried.
- The bound's arithmetic is in doubles with the rounding allowance of `verify/certified.py`, as for every certified task.
- One truncation only: λ̄ = 2 (ZZ terms of range up to 5) was not measured.
- The odd-L form at λ̄ = 1, which sets t through the 10-qubit member, has no Pauli form in the paper to compare with; it is checked only in its untruncated limit.
