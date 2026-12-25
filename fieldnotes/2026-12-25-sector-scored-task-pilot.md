---
title: "A task scored on its physical sector only: pilot for #303"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/303: would a small task whose error is measured only on the physical sector (fixed electron number and Sz), instead of the full Hilbert space, change which methods win, or reward something the board does not reward today? The issue asks for the T-count a sector-aware construction gains at the same error, weighed against the cost of a second, near-duplicate frontier (`fieldnotes/2026-12-24-entry-diversity.md`). `fieldnotes/2026-12-24-relevance-and-scale.md` turned sectors down for the 100-qubit tasks, whose bound cannot see one; this pilot is about the tasks the verifier simulates exactly.

## Go/no-go criteria, fixed before any build or measurement

This section was committed on its own, in the first commit of this pull request, before any circuit was built or any error computed. Known by then: the text of issue 303, the task files, `verify/verify.py`, the kit under `research/kit/`, `baselines/baselines.py`, and the notes of the committed entries on the two tasks below. In particular `notes/hubbard-1x4-8q-dst-splitting-mitm.md` already uses the conserved number operator to zero one mode in each kinetic layer, on the full space.

**The two candidates,** both named in the issue:

- **T1:** `lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3` (controlled, 8 + 1 qubits, 0 to 3 ancillas). Sector: 2 electrons of each spin on the 8 system qubits, 36 of 256 states, with the control qubit at both values, so 72 of the 512 input columns.
- **T2:** `molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3` (10 qubits, tapered). Sector: 3 electrons of each spin, counted with the tapered orbital as `sector_ground_energy` in `suite/generate/build_suite.py` counts it, 400 of 1,024 states.

Each sector is the `GROUND_SECTOR` of its model in `suite/generate/build_suite.py`, the sector the task file names as `ground_state_sector`.

**The sector error.** For a circuit V on the task's qubits and clean ancillas, W = U_target ⊗ |0^anc⟩ as in the verifier, and P the projector onto the sector's input columns:

ε_S(V) = min over φ of ‖(V − e^{iφ} W) P‖₂,

the verifier's phase-invariant clean-ancilla spectral norm on those columns alone. One global phase serves the whole sector, so on a controlled task the phase between the two control values still counts. Leaking out of the sector counts as error. Since P only removes columns, ε_S ≤ ε_F, the full-space error. The comparison is at the task's own t and ε = 1e-3, so that only the scoring changes; the time the spectral rule would give on the sector is reported, not used.

**Methods.** Every circuit is built with `research/kit/` and tuned the same way for both metrics: the rule of `baselines.tune_suzuki` (fewest steps whose exact-rotation error passes, then more steps until the T-count has risen by over 10% or has not fallen twice, and a log-space bisection over one shared precision at each step count), with an error limit of 0.98 ε in the metric being tuned. No ancillas.

- **M, general methods:** S2, S4, O4 and BM4 from `research/kit/formulas.py`. On T1, each over two groupings, the kit's greedy `groups.partition` and `even-odd-hopping` from `baselines.split_terms` (the conserved single-qubit terms applied once in both, as the kit does), with the kit's controlled rotations: 8 methods. On T2, each over the greedy partition with the `plain` and the `paired` layer: 8 methods.
- **M_S, sector-only methods:** the same 8 methods, built from a sector-reduced Hamiltonian H'. H' keeps every off-diagonal term of H and replaces the diagonal (Z-string) part by the one with the least sum of absolute coefficients, on the same Z strings, that equals it on the sector up to a constant c (a linear program, then a least-squares refit on its support). The constant is folded into the identity term, which on T1 is the phase of the control. So H' = H + c on the sector, and a circuit for H' is exact there and wrong elsewhere. On T1 this rule should drop the 8 single-qubit Z terms, whose sum is constant on the sector; on T2 it may change nothing, and then M_S is M and is said to be.

**Criteria.**

- **C1, the check works.** A prototype of ε_S in the spike, which simulates only the sector's columns, (a) agrees to 1e-9 with an independent computation (all columns simulated by `verify.simulate_isometry`, then restricted, and the phase minimised directly on the norm) on every circuit whose figures the note quotes, (b) never exceeds the verifier's ε_F on them by more than 1e-12, and (c) takes no longer than the verifier's own error routine on the same circuit. This is a condition: without it the verdict is no-go.
- **C2, the gain matters.** On a candidate, the lowest T-count among M and M_S tuned to ε_S is at most 80% of the lowest T-count among M tuned to ε_F. 20% is four times the board's 5% significance bar: a smaller gain is an offset that a new task would mostly copy, not a different competition.
- **C3, the ranking changes, or something new is rewarded.** On the same candidate, either (a) the method of M with the lowest T-count differs between the two metrics, or Kendall's τ_b between the two orders of M by T-count is at most 0.6; or (b) the best of M_S under ε_S has a T-count at most 95% of the best of M under ε_S, so that a lever that exists only on the sector would earn a significant record.

**Verdict rule.** Go if C1 holds, and C2 and C3 hold on the same candidate. No-go otherwise.

**Reported, not deciding:**

- **R1, the frontier's room.** ε_S / ε_F of every committed entry on both tasks. Their words were searched against the full-space error and the searches are not published, so they cannot be re-tuned here. Fixed reading: if the committed entry with the lowest T-count has ε_S ≥ 0.9 ε_F, the note says that the restriction alone leaves the frontier no room, and that any go rests on the sector-only levers.
- **R2, where the full-space error sits.** For each formula with exact rotations, its error on the sector against its error on the full space, and which sector of (electrons, Sz) has the largest error.
- **R3, the time.** t = π / (λ_max − λ_min) on the sector, against the task's t.
- **T-depth** of every tuned circuit.

**Compute.** Each job runs under a memory cap on a shared machine. A method whose tuning has not finished after 2 hours is left out of both orders, and the note says so.
