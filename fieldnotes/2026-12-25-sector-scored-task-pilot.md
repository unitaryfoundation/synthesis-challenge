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

## Verdict in brief

- **No-go.** C2 fails on T1 and cannot hold on T2, so the verdict is no-go whatever C1 says. C1 holds in (b) and (c), and misses (a) by a hair: on one circuit of 24 the prototype's ε_S is 1.01e-9 above the minimum over the phase, against the 1e-9 allowed, and it errs on the high side. The criteria above are unchanged.
- **On these tasks the physical sector is where the full-space error sits.** With exact rotations, every formula's error on the sector equals its full-space error to within 1.3% (R2), on both tasks and at every step count measured, and the worst block of (electrons up, electrons down) is the physical one. Restricting the norm removes no formula error.
- **T1 (Hubbard 1×4, controlled):** tuned to the sector error, the 8 general methods gain 0% to 9.0% (median 2.3%), and the order changes little (Kendall τ_b = 0.78, same winner, O4 at 6,478 T). The sector-only lever, dropping the 8 number terms, is worth a fixed 344 to 480 T, 4.3% to 7.2%. Best sector circuit 6,014 T against 6,478 on the full space: 0.93, where the go needed 0.80. C3 holds only through the fixed lever (b).
- **T2 (N2, tapered):** none of the 8 kit methods fits the task's dense-op cap of 4,600 at any step count, so C2 and C3 cannot hold there with the methods fixed above. Measured anyway with the layout of the committed N2 baselines (a change of method after the criteria, under its own heading), the restriction gains 0% and the sector-only lever 9.4% to 9.7%: 31,946 T against 35,264, a ratio of 0.91.
- **The frontier has a little room on T1 and none on T2** (R1): the two leading Hubbard 1×4 entries have ε_S / ε_F = 0.79 and 0.86, the N2 leader 0.99.
- **The check itself is cheap, and errs only on the safe side**; it is described below. It would cost less than the present one, since it simulates 72 of 512 columns on T1 and 400 of 1,024 on T2.

## How the verifier could check a sector

The prototype is `simulate_columns`, `restricted_error` and `sector_error` in `spikes/sector_pilot.py`, tested in `tests/test_sector_pilot.py`.

- **What the task file would add.** A `sector` field the verifier can evaluate, for instance `{"electrons": 4, "two_sz": 0}` with the qubit ordering (interleaved Jordan-Wigner, even qubits spin up) and, for a tapered model, the parities of the removed orbital, as `GROUND_SECTOR` and `TAPERED_PARITIES` already record them in `suite/generate/build_suite.py`. The builder would also pin the number of sector states and a hash of their list, and check that H has no element from the sector to outside it.
- **What the verifier computes.** The same simulation as now, started from the sector's basis columns |x⟩ ⊗ |0^anc⟩ only (on a controlled task, with the control at both values), and the same phase-invariant spectral norm of V P − e^{iφ} W P on those columns. The Gram form and the eigenphase search of `phase_invariant_isometry_error` carry over to the d × d overlap matrix, d the number of columns. Leakage out of the sector, or into the ancillas, counts as error, because W P has no component there.
- **What it guarantees.** For every input state in the sector, the circuit's output is within ε_S of the target's, up to one global phase. That is what phase estimation or a dynamics run started in the sector needs. It says nothing about states outside the sector, which a sector-only circuit may get wrong by any amount: the circuits of M_S below have ε_F ≈ 1.06 on T1 and 1.23 on T2.
- **Soundness.** ε_S ≤ ε_F for every circuit, since P only removes columns and the full-space optimal phase is one of those searched; so a sector task accepts every circuit the full task accepts.
- **Cost.** Each dense op acts on d columns instead of 2^n: 14% of the work on T1 and 39% on T2. On the 24 T1 circuits the prototype took 0.55 to 6.3 s against 4.8 to 44 s for the verifier's own routine on the same circuit (4.3 to 10 times less, median 10), and on the T2 circuits 12 to 41 s against 37 to 118 s (2.2 to 3.3 times less), on a loaded machine. For the same time, the dense-op cap could be 2^n / d times higher.
- **The time t.** The spectral rule on the sector gives t = 0.32 on T1 and 0.78 on T2, against 0.28 and 0.64 on the full space (R3). A sector task under the rule of `CONTRIBUTING.md` would therefore differ from its full-space twin in t as well as in the norm, and its id would carry the new t. This pilot compares at the present t, so that only the norm changes.

## Measurements

The measurements ran on 2026-12-25 and 26 on main at 7f3bb5f, each job alone under a 2 or 3 GB memory cap, niced, on a shared machine with a load of 15 to 50 on 8 cores; times are only relative.

### The sectors (R3) and where the error sits (R2)

| task | sector | states | full-space spread, t | sector spread, t | sector ground state |
|---|---|---:|---|---|---|
| T1, Hubbard 1×4 | 2 up, 2 down | 36 of 256 (72 of 512 columns) | 11.1567, 0.28 | 9.7519, 0.32 | -2.875943, the task file's |
| T2, N2 | 3 up, 3 down | 400 of 1,024 | 4.8745, 0.64 | 4.0379, 0.78 | -107.438531, the task file's, and also the full-space ground state |

With exact rotations (`formulas`), the error on the sector over the full-space error:

- **T1:** 1.000 to four digits for S2 (1 to 10 steps), S4 (1 and 2), O4 and BM4 (1), over both groupings; the worst of the 9 blocks of (up, down) is (2, 2) every time.
- **T2:** 0.999 for S2 (1 to 8 steps), 0.997 for S4, 0.996 for O4 and 0.987 for BM4 at one step; the worst of the 36 blocks is (3, 3) every time.

The physical sector is half filling on both tasks, where hopping and exchange do the most. So the formula error a full-space entry pays for is already the sector's; only the rotation words' error spreads over other sectors.

### The committed entries (R1)

ε_F by the verifier's norm with a full phase search, ε_S by the prototype, on every committed entry of the two tasks (`entries`).

| entry | T-count | ancillas | ε_F | ε_S | ε_S / ε_F |
|---|---:|---:|---:|---:|---:|
| `hubbard-1x4-8q-dst-hamming-weight` | 2,324 | 1 | 8.782e-4 | 7.536e-4 | 0.858 |
| `hubbard-1x4-8q-dst-splitting-mitm` | 2,520 | 0 | 9.413e-4 | 7.448e-4 | 0.791 |
| `hubbard-1x4-8q-suzuki4-diagonalised` | 10,878 | 0 | 9.220e-4 | 7.424e-4 | 0.805 |
| `hubbard-1x4-8q-term-order-search` (and its two fan-out variants) | 13,822 | 0, 1, 2 | 9.033e-4 | 8.740e-4 | 0.968 |
| `baseline-hubbard-1x4-8q-term-ordered` | 17,166 | 0 | 9.519e-4 | 9.483e-4 | 0.996 |
| `hubbard-1x4-8q-tket-default` | 19,572 | 0 | 9.239e-4 | 8.839e-4 | 0.957 |
| `hubbard-1x4-8q-qiskit-default` | 19,972 | 0 | 9.172e-4 | 9.122e-4 | 0.994 |
| `hubbard-1x4-8q-pyzx-default` | 19,978 | 0 | 9.558e-4 | 9.223e-4 | 0.965 |
| `baseline-hubbard-1x4-8q-commuting-groups`, `-ancilla-fanout` | 24,582 | 0, 3 | 9.538e-4 | 9.490e-4 | 0.995 |
| `n2-stretched-10q-fitted-multirate-pairs` | 17,384 | 0 | 6.844e-4 | 6.762e-4 | 0.988 |
| `baseline-n2-stretched-10q-layered-pairs` (and `-1-ancilla`) | 35,264 | 0, 1 | 9.633e-4, 9.461e-4 | 9.424e-4, 9.296e-4 | 0.978, 0.983 |
| `baseline-n2-stretched-10q-layered` (and `-1-ancilla`) | 58,936 | 0, 1 | 9.628e-4, 9.302e-4 | 8.847e-4, 8.534e-4 | 0.919, 0.917 |

By the reading fixed above, the T1 leader (0.858) is under 0.9, so the restriction leaves it some room; the N2 leader (0.988) has none. The T1 leaders' room is presumably in their words, not their formula: their splitting's own error is 3.24e-4 on the full space (`notes/hubbard-1x4-8q-dst-splitting-mitm.md`), every formula measured on this task has the same error on the sector (R2), and ε_S is 1.2e-4 to 2.0e-4 below ε_F. Their searches are not published, so how many T gates that room buys was not measured. A rough count, not a measurement: if the words' share of the error could grow by the 1.55 times the room allows, each of the about 68 axis words of 20 to 28 T gates could be some 0.6 bits shorter, about 1 T each, so of the order of 3% to 5%.

### C1, the check

`check` rebuilds each tuned circuit from the steps and precision in its row, then computes the prototype's ε_S, a reference ε_S (every column simulated by `verify.simulate_isometry`, cut to the sector afterwards, and the phase minimised on the norm itself, never through the Gram form), and the verifier's ε_F with its own routine and arguments. On all 24 tuned T1 circuits and the 6 circuits of E1 on T2, the 2-step `L2-pairs` ones included:

- **(b) holds.** ε_S < ε_F on every circuit; the closest are 2.0e-6 apart (S2 even-odd under ε_F), and the sector-only circuits fail the full space by a factor of a thousand.
- **(c) holds.** See "Cost" above: the prototype was faster on every circuit.
- **(a) misses by 1%, and the reference had to be refined twice to tell.** The norm has kinks in φ where the two largest singular values cross, with slopes up to 1, so a bounded search can stop a few 1e-9 above the minimum. The first reference, a 721-point grid and a bounded search, differed from the prototype by at most 1.45e-9 (`S4-greedy-sector`, the reference being the higher). A second, with a finer grid before the search, by 4.5e-9 on the same circuit, again the reference the higher, and by 1.0e-9 on `S4-greedy`, the reference now the lower. The third, nested grids around the best point down to a spacing of 7e-11 on T1 (1.1e-10 on T2), is converged to that spacing. Against it the prototype agrees to 5.1e-11 on 23 of the 24 T1 circuits and to 2.7e-12 on all 6 T2 circuits, and is 1.008e-9 too high on `S4-greedy` (9.482949e-4 against 9.482939e-4, the same circuit under both metrics). So the prototype's figure is an upper bound, as the verifier's is (both report the norm at the phase they chose), and only 1e-6 of ε above the true value; a final phase search as fine as the verifier's (`xatol` 1e-11) would remove it. By the letter of C1(a) this is a miss; it changes nothing in the verdict, which C2 decides.

### T1, the 8 general methods and the sector-only ones

Each cell is the T-count of the cheapest circuit the tuner kept, with its steps; no ancillas. "Sector-only" is the same method on H', tuned to ε_S.

| method | tuned to ε_F | tuned to ε_S | sector-only, tuned to ε_S | restriction alone | sector-only lever |
|---|---:|---:|---:|---:|---:|
| O4, even-odd | 6,478 (1) | 6,478 (1) | 6,014 (1) | 0% | -7.2% |
| S4, even-odd | 6,830 (1) | 6,830 (1) | 6,366 (1) | 0% | -6.8% |
| S4, greedy | 7,030 (1) | 7,030 (1) | 6,686 (1) | 0% | -4.9% |
| O4, greedy | 7,116 (1) | 6,478 (1) | 6,014 (1) | -9.0% | -7.2% |
| BM4, greedy | 7,940 (1) | 7,674 (1) | 7,310 (1) | -3.4% | -4.7% |
| BM4, even-odd | 7,940 (1) | 7,674 (1) | 7,310 (1) | -3.4% | -4.7% |
| S2, greedy | 10,978 (7) | 10,156 (7) | 9,676 (7) | -7.5% | -4.7% |
| S2, even-odd | 11,412 (7) | 11,284 (8) | 10,804 (8) | -1.1% | -4.3% |

"Restriction alone" compares the second column with the first; "sector-only lever" the third with the second. T-depths move with the T-counts: 1,235 for O4 even-odd under both metrics, 1,180 for its sector-only form. S2 even-odd under ε_F stopped at the axis-word floor of 4e-6 (`AXIS_FLOOR` in the spike), so its 11,412 is what the rule could reach, not necessarily its best.

- **Why the restriction alone gains so little.** The formula error is the sector's (R2), so the tuner keeps the same step count, and only the precision can loosen. Where it gains, it is because the words' error at a coarser precision happened to fall outside the sector: for O4 greedy, the bisection's precision 4.02e-5 gives ε_F = 1.05e-3 (fails) and ε_S = 7.4e-4 (passes), so the full-space tuning had to go to 3.10e-5. Such gains are of the size of the tuner's own granularity (five bisection rounds) and are not systematic: S4 gains nothing under either grouping.
- **What the sector-only lever is.** On T1 the linear program drops exactly the 8 single-qubit Z terms, whose sum is the number operator times a constant, with c = 0: 25 terms become 17, and the diagonal part's L1 norm 6 becomes 2. The kit applies those terms once, as 8 controlled rotations, so dropping them saves 344 to 480 T whatever the formula. On the full space the leading entries already pay nothing for them: `notes/hubbard-1x4-8q-dst-splitting-mitm.md` folds the number terms into its kinetic layers, where after the sine transform they only shift angles, and uses that freedom to zero one mode per layer. On the sector the shares of the number terms no longer need to add up to 1, but a uniform shift still zeroes only one mode value per layer, so by this reasoning (not measured) the lever is worth nothing more there.
- **The order.** O4 with the even-odd grouping wins under both metrics; under ε_S, O4 greedy ties it at 6,478. Kendall's τ_b between the two orders is 0.781.
- **C2:** 6,014 / 6,478 = 0.928 > 0.80. **Fails.**
- **C3:** (a) fails (same winner, τ_b = 0.781 > 0.6); (b) holds, 6,014 / 6,478 = 0.928 ≤ 0.95. So C3 holds through the fixed lever alone.

### T2, the 8 kit methods

`groups.partition` puts the 247 terms of N2 (217 for H') into many greedy groups, and a diagonalised group costs dense ops for every word. At one step and precision 1e-4, S4 with plain layers has 4,938 dense ops, O4 4,922, BM4 5,862 and S4 on H' 4,682, all over the cap of 4,600 without ancillas; more steps only add to them. S2 needs at least 5 steps (formula error 6.9e-4 at 5) and has 4,978 dense ops there (4,818 on H'), and BM4 paired on H' has 5,752 at one step. The tuner stopped S2 (on H and H', under both metrics) and BM4 paired on H' at their first cap check; the other tunings were stopped by hand, see below. **So no method of M or M_S has a valid circuit on T2, and C2 and C3 cannot hold there.**

## What changed after the criteria, and why

The criteria are unchanged. Four things were done that they did not fix; each is reported, and none enters the verdict.

- **The T2 kit tunings were stopped.** Once S2 and BM4 paired had hit the dense-op cap, the one-step counts above showed that every kit method of T2 does at every step count. The tunings of S4, O4 and BM4 (plain and paired) and of S2 paired were stopped before they finished, rather than left to reach the same cap after hours of axis-word searches.
- **E1, the layout of the committed N2 baselines.** `baselines.build_layered_circuit`, the two-rate second-order formula with diagonalised groups in parallel layers, with plain (`L2-layered`) or paired (`L2-pairs`) rotations, tuned by the same rule under both metrics and on H'. It fits the caps. Under ε_F the tuner reproduces the committed baselines exactly (58,936 and 35,264 T), which checks the tuner.
- **E2, the kit methods with the dense-op cap scaled by 1,024 / 400 = 2.56.** That is the ratio of the work of the full-space check to that of the sector check on T2, so a sector task could give itself this cap for the same verification time. It was started for S2, S4, O4 and BM4 with plain layers and stopped for time, with the machine at a load of 40 to 50 on 8 cores, before any of S4, O4 or BM4 had finished. The only figures it gave are S2's at 5 steps, 119,034 T tuned to ε_S and 108,214 on H', twice the layered baseline and so no help in ranking. E2 is not measured.
- **The reference computation of C1(a)** was refined twice, after its first run disagreed with the prototype by 1.45e-9; see C1 above. The prototype itself was not changed. Its timing (c) was measured a second time, after the verifier's routine had first been called without the `accept_below` and `reject_above` that `verify_circuit` passes, which made it slower than the verifier is.

### E1 on T2

Same table as for T1, steps in brackets, no ancillas.

| method | tuned to ε_F | tuned to ε_S | sector-only, tuned to ε_S | restriction alone | sector-only lever |
|---|---:|---:|---:|---:|---:|
| `L2-pairs` (as `baseline-n2-stretched-10q-layered-pairs`) | 35,264 (2) * | 35,264 (2) * | 31,946 (2) * | 0% | -9.4% |
| `L2-layered` (as `baseline-n2-stretched-10q-layered`) | 58,936 (2) | 58,936 (2) | 53,236 (2) | 0% | -9.7% |

\* The rule then tries 3 steps. For `L2-pairs`, whose words at 3 steps need new axis-word searches, that had not finished after about 1.5 hours under ε_F and ε_S, and was stopped; on H' it was stopped right after the 2-step result. At 3 steps `L2-layered` costs 50% more (89,668, 88,268 and 80,328 T), so 2 steps is very likely the rule's choice for `L2-pairs` too, but the rule did not run to its end there.

- **The restriction alone gains nothing:** both methods keep the same steps and the same precision under both metrics, as R2 predicts (S/F = 0.999 for the formula).
- **H' drops 30 of the 78 diagonal strings** of N2 and brings the diagonal part's L1 norm from 7.944 to 0.772, with c = 0.677 (`reduce`). That costs formula error, 0.654 of ε at 2 steps on the sector against 0.516, but saves rotations: 217 terms instead of 247. The net is 9.4% to 9.7%.
- **By the same measures as C2 and C3,** E1 gives 31,946 / 35,264 = 0.906 (a go would need 0.80), the same order of the two methods under both metrics, and a sector-only lever of 0.906 (under 0.95). The same picture as T1: no change in what wins, and one fixed lever worth under 10%. T-depths: 10,516 for `L2-pairs` under both metrics and 9,478 on H'; 8,448 and 7,748 for `L2-layered`.
- **The frontier:** `n2-stretched-10q-fitted-multirate-pairs` (17,384 T) has ε_S / ε_F = 0.988 (R1). A lever like H' could apply to it, since it is a layered formula over the same terms, but whether its fitted angles and multirate schedule keep a 9% gain on 30 fewer diagonal strings was not measured.

## Verdict: no-go

C2 fails on T1 (0.93 against 0.80) and cannot hold on T2 with the methods fixed above. By the rule, no-go: a task scored on the physical sector only, at the present t and ε, would not change which methods win on these tasks, and the one thing it rewards that the board does not, terms that are constant on the sector, is a fixed offset that the leading entries already avoid on the full space, at least on Hubbard. E1, outside the criteria, shows the same on N2: no change from the restriction alone and a fixed lever of 9.4% to 9.7%.

The reason is physical, and likely general for the board's half-filled lattices and molecules at these times: the sector a phase-estimation run starts in is the one where a product formula's error is largest, so measuring only there removes almost nothing a full-space circuit pays for.

## What this does not show

- **Other sectors or longer times.** A sector far from half filling, or a model whose physical sector is not the worst, could behave differently. So could the longer t that the spectral rule would give on the sector (0.32 and 0.78); that was not measured.
- **Other sector-only levers.** Only one rule was tried: the least-L1 diagonal part on the same Z strings. It keeps many tiny coefficients on N2 (some below 1e-3), each still a rotation. A rule that minimises the number of rotations, or uses Z strings that H lacks, or changes the off-diagonal terms too (for instance shortening Jordan-Wigner strings with the fixed parity), could do more.
- **The frontier entries re-tuned.** Their searches are not published, so R1 gives their room, not their gain.
- **Ancillas.** Every tuned circuit has none.

## What would make a retry worthwhile

- A task whose physical sector is not where the error sits: a sector away from half filling, or a model with a conserved quantity whose largest-error sector is not the one of interest. `formulas` in the spike measures this in minutes, with exact rotations, before any tuning.
- A sector-only construction that is not a fixed offset: one that changes the formula itself, for instance a splitting that is exact on the sector's commutators only, or a compression of the sector's Hilbert space onto fewer active qubits.
- If a sector task is ever added, its dense-op cap should be scaled by the ratio of columns, as E2 does, and its t set by the spectral rule on the sector.

## Reproducing

From the repository root, each command under a memory cap and with `OMP_NUM_THREADS=1` on a shared machine:

```sh
python spikes/sector_pilot.py sectors
python spikes/sector_pilot.py reduce
python spikes/sector_pilot.py entries
python spikes/sector_pilot.py formulas --task T1
python spikes/sector_pilot.py tune --task T1 --method O4-evenodd --metric S --out rows.jsonl
python spikes/sector_pilot.py tune --task T2 --method L2-pairs-sector --metric S --out rows.jsonl
python spikes/sector_pilot.py tune --task T2 --method L2-pairs --metric F --out rows.jsonl
python spikes/sector_pilot.py check --rows rows.jsonl
python spikes/sector_pilot.py report rows.jsonl
```

A T1 tuning takes 3 to 17 minutes here, a T2 one 15 minutes to over an hour. Each row records its steps and precision in full, and `check` rebuilds the circuit from them. The rows behind the tables, with GridSynth and the axis words of `baselines/baselines.py`:

```
T1 BM4-evenodd F: steps 1, precision 3.138761502052918e-05, T 7940
T1 BM4-evenodd-sector S: steps 1, precision 3.52673703983717e-05, T 7310
T1 BM4-evenodd S: steps 1, precision 6.262652540721876e-05, T 7674
T1 BM4-greedy F: steps 1, precision 3.1428615690771286e-05, T 7940
T1 BM4-greedy-sector S: steps 1, precision 3.531343907235714e-05, T 7310
T1 BM4-greedy S: steps 1, precision 6.27083324994385e-05, T 7674
T1 O4-evenodd F: steps 1, precision 4.003682437989581e-05, T 6478
T1 O4-evenodd-sector S: steps 1, precision 4.14865878264631e-05, T 6014
T1 O4-evenodd S: steps 1, precision 4.00368243798258e-05, T 6478
T1 O4-greedy F: steps 1, precision 3.1022962010712263e-05, T 7116
T1 O4-greedy-sector S: steps 1, precision 4.165156793040775e-05, T 6014
T1 O4-greedy S: steps 1, precision 4.019603919485242e-05, T 6478
T1 S2-evenodd F: steps 7, precision 4e-06, T 11412
T1 S2-evenodd-sector S: steps 8, precision 1.8564573380863667e-05, T 10804
T1 S2-evenodd S: steps 8, precision 1.8138967856177532e-05, T 11284
T1 S2-greedy F: steps 7, precision 5.257959093641949e-06, T 10978
T1 S2-greedy-sector S: steps 7, precision 1.808052959185108e-05, T 9676
T1 S2-greedy S: steps 7, precision 1.761234576855449e-05, T 10156
T1 S4-evenodd F: steps 1, precision 3.495967506876245e-05, T 6830
T1 S4-evenodd-sector S: steps 1, precision 3.62255911302637e-05, T 6366
T1 S4-evenodd S: steps 1, precision 3.495967506475508e-05, T 6830
T1 S4-greedy F: steps 1, precision 1.660878926589153e-05, T 7030
T1 S4-greedy-sector S: steps 1, precision 1.5786507793711428e-05, T 6686
T1 S4-greedy S: steps 1, precision 1.6608789265331826e-05, T 7030
T2 L2-layered F: steps 2, precision 1.4230322450903981e-05, T 58936
T2 L2-layered-sector S: steps 2, precision 1.3230790269014896e-05, T 53236
T2 L2-layered S: steps 2, precision 1.4230322787316118e-05, T 58936
T2 L2-pairs F: steps 2, precision 1.551367685761543e-05, T 35264
T2 L2-pairs S: steps 2, precision 1.551367722438995e-05, T 35264
T2 L2-pairs-sector S: steps 2, precision 1.3230790269032592e-05, T 31946
```
