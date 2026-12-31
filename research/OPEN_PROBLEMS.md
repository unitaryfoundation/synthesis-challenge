# Open problems

Method families that the rules admit and that no entry has tried yet, task by task. Each item names a paper to start from and says why the idea may fail here, so that it is a lead and not a recipe everyone follows. [`AUTORESEARCH.md`](AUTORESEARCH.md) is the workflow, and [`SUBMIT.md`](../SUBMIT.md) and [`AGENTS.md`](../AGENTS.md) are the rules; where this page differs from them, they are right.

## How this page was read, and how to refresh it

[//]: # (GENERATED:stamp)
Read on 2026-12-29 at `main` commit `aa0c6d0`, suite `0.17.0`.
[//]: # (/GENERATED:stamp)
Refresh the generated per-task blocks and stamp with `uv run --frozen python research/refresh_open_problems.py` (check staleness with `--check`). Entries merge every day, so run these again before you start; one merged since may have closed an item:

- **What no entry declares:** `uv run --frozen python research/method_tags.py --task <task id>` lists the method tags of `suite/suite.json` that no committed entry of that task or family carries. Each task below names those that could apply to it. A tag is self-declared, so read the entries' notes too.
- **The figure to beat:** `uv run --frozen python cli/synth.py targets <task id>` for a single task, `frontier <family id>` for a family. The figures below come from these.
- **The best general figure:** the entry with the lowest T-count among those that declare `"training_regime": "general"` in `uv run --frozen python cli/synth.py recent --limit 200 --json`. On most single tasks that is a public compiler run as it is. Baselines filed before the field existed declare no regime, and are left out.
- **What was already tried:** `uv run --frozen python cli/synth.py negatives --task <task id>`, and the fieldnotes named under each task.

`fieldnotes/2026-12-24-baseline-headroom.md` estimates the room left on every task, and `fieldnotes/2026-12-24-entry-diversity.md` drafted the list of absent methods that this page turns into items. Every arXiv id below was checked against its abstract page on 2026-12-24.

**Not on this page:** methods the gate set or the caps rule out. Measurement, feed-forward and catalysis are outside the gate set, mixed-unitary synthesis is admitted only on the `-mixed` tasks, and qubitization or linear combinations of unitaries do not fit under the 12-qubit limit ([`README.md`](../README.md#scope)). The last section is different: it lists candidate tasks and checks that need a rules or a verifier decision, not methods.

## On every task

- **No entry anywhere carries `randomized-product`.** A randomised formula is admitted as one fixed sample (`FAQ.md`, "Submitting"). Its guarantees, such as those of qDRIFT (Campbell, arXiv:1811.08017), hold for the average over samples, while the verifier checks one unitary in the worst-case norm. So one sample is a long shot at these short times, and the items below name it only where many small terms make it plausible.

## Compiler passes of issue 317

https://github.com/unitaryfoundation/synthesis-challenge/issues/317 lists 2024-2025 Hamiltonian-simulation passes that no entry uses. Measured so far:

- **Non-Clifford Fusion** (arXiv:2510.13573) and **halved controlled Trotter steps** (arXiv:2511.13855): `fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md`, both behind the frontier.
- **Group exponentials, one rotation per eigenvalue size** (Mukhopadhyay, Wiebe and Zhang, arXiv:2209.03478; `research/kit/groupexp.py`): `fieldnotes/2026-12-26-group-exponentials-pilot.md`.
- **T-count rewriters on the frontier circuits** (TOHPE and FastTODD, DOI 10.22331/q-2025-09-16-1860; the ZX searches arXiv:2503.10983 and arXiv:2312.11597; merging before rounding, arXiv:2512.00682): `fieldnotes/2026-12-26-t-count-rewriters-headroom.md`. TODD-type passes find at most 50 dependent parities and would need over 1,000 ancillas; merging rotations takes 4 to 40 T gates off three entries.
- **Partially randomised formulas** (arXiv:2503.05647): `fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md`.

Not tried yet, each with why it may fail:

- **The MCR compiler** (Mori, Hakoshima and Fujii, arXiv:2509.20052): ancilla-free rewrites that commute products of Pauli rotations which do not commute pairwise. May fail: no code was found, and merging, which it extends, leaves 0 to 40 T gates on the frontier circuits.
- **Kernpiler's partial Trotterization** (Decker et al., arXiv:2504.07214; code at https://github.com/EllaCrane/Kernpiler, not pinned): compile a non-commuting set of terms as one unitary, so fewer steps. May fail: a block of several qubits must then be synthesised to Clifford+T at about 1e-5, which costs more T gates than its rotations; the Heisenberg frontier already applies one bond block as one controlled single-qubit gate.
- **Second-order orderings beyond Strang** (Lane and Browne, arXiv:2505.04240): recursive and fractional Suzuki decompositions chosen by a local error bound. May fail: the longer decompositions cost exponentially more rotations, and on H₄ and N₂ the frontier passes with fitted angles in one or two steps.
- **F2, offline reinforcement learning over free-fermionic subroutines** (Decker et al., arXiv:2512.08023): no code found. May fail: it optimises gate count and depth, and the Hubbard and LiH frontiers already use exact free-fermion basis changes.
- **PHOENIX** (Yang et al., arXiv:2504.03529): May fail: it reduces CNOTs and two-qubit depth, which the board does not rank.
- **T-depth-optimal circuits for Boolean functions** (Dutta et al., arXiv:2506.01542). May fail: the only Boolean parts of the frontier circuits are the 4-T ANDs and adders of Hamming-weight phasing, whose T-depth is already one or two per gate.
- **Stochastic Zassenhaus expansions** (Peetz and Narang, arXiv:2501.13922): high-order randomised formulas without ancillas. May fail: one fixed sample is checked in the worst-case norm, and one sample of a partially randomised formula already misses ε by 17 times on H₄.
- **Variational product formulas from an action principle** (Assi et al., arXiv:2511.15124). May fail: the fitted-angle entries on H₄ and N₂ already fit every angle to the task's exact evolution, which is what its variational parameters approximate; a formula from it would be `instance_specific`.

## H₄ chain

`molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3`, 8 qubits, up to 4 ancillas.

[//]: # (GENERATED:molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3)
- **To beat:** 2 Pareto points — 21,844 T, T-depth 2,875, 4 ancillas (`submissions/h4-excitation-sweeps/` (`instance_specific`)); 27,258 T, T-depth 5,240, 0 ancillas (`submissions/h4-chain-8q-fitted-angles-pauli-merging/` (`instance_specific`)).
- **Best general:** 94,281 T, T-depth 59,751, 0 ancillas (`submissions/h4-chain-8q-qiskit-default/`).
- **No entry declares:** `higher-order-product`, `randomized-product`, `mixed-unitary`, `symmetry-reduction`, `term-ordering`, `rotation-merging`, `hamming-weight-phasing`, `parity-ancillas`, `control-fanout`, `unitary-synthesis`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3)

Open:

- **Term ordering for molecular Trotter steps** (Tranter et al., arXiv:1912.07555), an open seed of https://github.com/unitaryfoundation/synthesis-challenge/issues/63. May fail: the frontier passes in 2 steps only with fitted angles, so a better order pays only if it removes a whole step or lets coarser words pass.
- **A factorised Hamiltonian as a product formula** (Motta et al., arXiv:1808.02625). An orbital basis change cut LiH, and none has been tried on H₄. May fail: each basis change costs T gates of its own, and the truncation that pays at many orbitals may save little at 4. `fieldnotes/2026-12-23-v03-select-basis-rotations.md` studied factorisation as a block encoding, not as an entry.
- **A composite formula** that treats the many small terms apart from the large ones (Hagan and Wiebe, arXiv:2206.06409). May fail: only one fixed sample can be filed, and the multirate entries already apply the small terms less often.

Closed or measured: `fieldnotes/2026-12-22-public-compilers.md` (default compilers sit above the baseline), `fieldnotes/2026-12-24-baseline-headroom.md` (better words alone leave at most about 25%; a general kit recipe lost to the baseline).

## LiH, controlled

`molecular-evolution.lih-8q-controlled-t0.63-eps1e-3`, 8 + 1 qubits, up to 3 ancillas.

[//]: # (GENERATED:molecular-evolution.lih-8q-controlled-t0.63-eps1e-3)
- **To beat:** 2 Pareto points — 6,221 T, T-depth 1,012, 3 ancillas (`submissions/lih-parity-echo/` (`instance_specific`)); 7,082 T, T-depth 1,090, 0 ancillas (`submissions/lih-8q-orbrot-duhamel-mitm/` (`instance_specific`)).
- **Best general:** 19,274 T, T-depth 13,591, 0 ancillas (`submissions/lih-8q-qiskit-default/`).
- **No entry declares:** `higher-order-product`, `randomized-product`, `mixed-unitary`, `rotation-merging`, `hamming-weight-phasing`, `parity-ancillas`, `t-optimization`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:molecular-evolution.lih-8q-controlled-t0.63-eps1e-3)

Open:

- **Hamming-weight phasing of equal controlled rotations** (Kivlichan et al., arXiv:1902.10673), which pays on both Hubbard tasks. May fail: it needs several equal angles in one diagonalised set, and without measurement each AND costs 8 T gates to compute and uncompute, not 4 (`fieldnotes/2026-12-22-v02-measured-uncomputation-spike.md`). `fieldnotes/2026-12-22-ancillas-can-pay.md` names the LiH version as untried.
- **T-depth resynthesis of the diagonal part as a phase polynomial** (Tpar: Amy, Maslov and Mosca, arXiv:1303.2042), an open seed of issue 63. May fail: the frontier's T-depth is already within 3% of its commuting-layer count (`fieldnotes/2026-12-24-baseline-headroom.md`), and once rotations are synthesised their phases are no longer multiples of π/4. ZX phase teleportation, a related pass, saved 0 to 26 T gates on four circuits built from gridsynth words (`fieldnotes/2026-12-21-first-wave-summary.md`).

Closed or measured: `fieldnotes/2026-12-24-baseline-headroom.md` (words alone leave at most about 28%; new structure is needed), `fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md` (a controlled S2 whose second half undoes the first on control 0, Simon and Love, arXiv:2511.13855: 9,438 T, `general`; it cuts the kit's controlled rotations by 22% but needs a palindrome, which the frontier's sweep is not).

## Stretched N₂

`molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3`, 10 qubits, up to 2 ancillas.

[//]: # (GENERATED:molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3)
- **To beat:** 2 Pareto points — 15,791 T, T-depth 4,726, 1 ancilla (`submissions/n2-excitation-sweeps/` (`instance_specific`)); 17,376 T, T-depth 5,206, 0 ancillas (`submissions/n2-stretched-10q-fitted-multirate-pauli-merging/` (`instance_specific`)).
- **Best general:** 35,264 T, T-depth 9,630, 1 ancilla (`submissions/baseline-n2-stretched-10q-layered-pairs-1-ancilla/`).
- **No entry declares:** `higher-order-product`, `randomized-product`, `mixed-unitary`, `symmetry-reduction`, `term-ordering`, `hamming-weight-phasing`, `control-fanout`, `error-budget-allocation`, `unitary-synthesis`, `peephole-optimization`, `search`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3)

Open:

- **Hamming-weight phasing of the many equal-size terms** (Kivlichan et al., arXiv:1902.10673). May fail: the 2-ancilla cell's cap of 680 dense ops (730 before suite 0.13.0) is below the 1,406 to 1,446 that the general layered baselines need, so a second ancilla may be out of reach (`fieldnotes/2026-12-24-baseline-headroom.md`).
- **A composite formula for the over 100 small terms** (Hagan and Wiebe, arXiv:2206.06409). May fail: the baselines are already two-rate, and only one fixed sample can be filed.
- **A product formula chosen from a catalogue** (Morales et al., arXiv:2210.15817). May fail: at 2 steps, rounding the step count decides more than the formula's order (`fieldnotes/2026-12-22-v02-size-scaling.md`).

Also open, without a paper: one doubly controlled rotation for each set of four exchange terms, seen but not built (`fieldnotes/2026-12-24-v03-stretched-n2-task.md`).

## Hubbard 2×2

`lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3`, 8 qubits, up to 4 ancillas.

[//]: # (GENERATED:lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3)
- **To beat:** 2 Pareto points — 1,144 T, T-depth 313, 2 ancillas (`submissions/hubbard-2x2-8q-ffft-hamming-weight/` (`instance_specific`)); 1,568 T, T-depth 314, 0 ancillas (`submissions/hubbard-2x2-8q-ffft-splitting-word-choice/` (`instance_specific`)).
- **Best general:** 23,023 T, T-depth 13,341, 0 ancillas (`submissions/hubbard-2x2-8q-qiskit-default/`).
- **No entry declares:** `randomized-product`, `mixed-unitary`, `multirate`, `control-fanout`, `unitary-synthesis`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3)

Open:

- **A learned T-count optimiser on the exact parts** (AlphaTensor-Quantum: Ruiz et al., arXiv:2402.14396). May fail: the fermionic Fourier transform already costs 8 T gates, and almost all the rest sit in synthesised rotations that such tools treat as fixed.
- **A superoptimiser** (Quartz: Xu et al., arXiv:2204.09033). May fail: as above, and the frontier's T-depth is already its commuting-layer count.

The headroom fieldnote finds this task near the word floor of its structure: at most about 19% left at 0 ancillas and 9% at 2. Only fewer rotations pay. Closed or measured: `fieldnotes/2026-12-21-hubbard-rate-classes-by-magnitude.md` (rate classes by size give nothing), `fieldnotes/2026-12-22-ancillas-can-pay.md`, `fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md` (Non-Clifford Fusion, arXiv:2510.13573: 11,956 T, 7.6 times the frontier, `general`).

## Hubbard 1×4, controlled

`lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3`, 8 + 1 qubits, up to 3 ancillas.

[//]: # (GENERATED:lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3)
- **To beat:** 2 Pareto points — 2,324 T, T-depth 550, 1 ancilla (`submissions/hubbard-1x4-8q-dst-hamming-weight/` (`instance_specific`)); 2,520 T, T-depth 566, 0 ancillas (`submissions/hubbard-1x4-8q-dst-splitting-mitm/` (`instance_specific`)).
- **Best general:** 19,572 T, T-depth 11,550, 0 ancillas (`submissions/hubbard-1x4-8q-tket-default/`).
- **No entry declares:** `randomized-product`, `mixed-unitary`, `multirate`, `rotation-merging`, `parity-ancillas`, `t-optimization`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3)

Open:

- **A fermionic swap network** (Kivlichan et al., arXiv:1711.04789), an open seed of issue 63. May fail: swaps are Cliffords and do not cut the number of rotations, which sets the T-count, and the frontier already diagonalises the hopping with a sine transform.
- **T-count resynthesis of the exact parts** (TODD: Heyfron and Campbell, arXiv:1712.01557). May fail: only 48 of the frontier's 2,520 T gates are exact; the rest are synthesised rotations, whose phases are not multiples of π/4.

Also open, without a paper: a cheaper basis change. 864 of the frontier's T gates go to the synthesised Givens rotations of its sine transform (`notes/hubbard-1x4-8q-dst-splitting-mitm.md`).

Closed or measured: `fieldnotes/2026-12-21-hubbard-rate-classes-by-magnitude.md`, `fieldnotes/2026-12-24-baseline-headroom.md` (at most about 9% left from words), `fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md` (the halved controlled formula of arXiv:2511.13855: 9,492 T in S2 and 5,854 T in O4 at one step, both `general`).

## Heisenberg chain, 10 qubits

`lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3`, 10 qubits, no ancillas.

[//]: # (GENERATED:lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3)
- **To beat:** 2,948 T, T-depth 505, 0 ancillas (`submissions/heisenberg-10q-parity-blocks-pauli-merging/` (`instance_specific`)).
- **Best general:** 17,558 T, T-depth 12,262, 0 ancillas (`submissions/heisenberg-10q-tket-default/`).
- **No entry declares:** `randomized-product`, `mixed-unitary`, `rotation-merging`, `hamming-weight-phasing`, `parity-ancillas`, `control-fanout`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3)

Open:

- **A randomised term order** (Childs, Ostrander and Su, arXiv:1805.08385). May fail: its bounds are for the average over orders, and one fixed order is just another deterministic one; the frontier passes only because its word errors cancel.
- **Merging rotations before synthesis** (Nam et al., arXiv:1710.07345). May fail: in a brick-wall formula, neighbouring blocks do not commute, so few rotations meet on the same string.

The headroom fieldnote finds at most about 14% left from words; only fewer rotations pay. Closed or measured: `fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md` (Non-Clifford Fusion, arXiv:2510.13573: 18,705 T, 6.3 times the frontier, `general`; the frontier already fuses more).

## Heisenberg chain, 100 qubits (checked by a bound)

`lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3`. An entry is an explicit product formula ([`README.md`](../README.md#tasks-at-application-size)), so circuit optimisers cannot enter; since suite 0.16.0 its factors may hold local blocks of at most 10 qubits with up to 50 ancillas, so rotations can be shared within a block. The pilot's bond blocks reach 838,320 T and T-depth 13,454 with 50 ancillas (`fieldnotes/2026-12-25-certified-blocks-pilot.md`), now on the board as `submissions/heisenberg-chain-100q-bm4-local-blocks/`.

[//]: # (GENERATED:lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3)
- **To beat:** 2 Pareto points — 838,320 T, T-depth 13,454, 50 ancillas (`submissions/heisenberg-chain-100q-bm4-local-blocks/` (`instance_specific`)); 1,567,248 T, T-depth 25,968, 0 ancillas (`submissions/heisenberg-chain-100q-fitted-splitting/` (`instance_specific`)).
- **Best general:** 2,558,232 T, T-depth 42,264, 0 ancillas (`submissions/baseline-heisenberg-chain-100q-suzuki4-certified/`).
- **No entry declares:** `trotter-product`, `randomized-product`, `mixed-unitary`, `multirate`, `symmetry-reduction`, `term-ordering`, `phase-gadget-optimization`, `parity-ancillas`, `control-fanout`, `error-budget-allocation`, `unitary-synthesis`, `peephole-optimization`, `t-optimization`, `search`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3)

Open:

- **A product formula chosen from a catalogue** (Morales et al., arXiv:2210.15817), certified by the same commutator bound (Childs et al., arXiv:1912.08854). May fail: one step is about a seventh of the T-count, so a formula pays only if it removes a whole step, which the fitted splitting already did once.
- **Splitting weights fitted to the bound itself, on fields other than the task's.** The entry to beat fits six shares of a fourth-order formula to this task's own bound, which makes it `instance_specific` (`notes/heisenberg-chain-100q-fitted-splitting.md`). The family fit of `fieldnotes/2026-12-25-family-fitted-splitting-pilot.md` frees every weight of R = 16 to 30 ramps, fits them once on draws that are never scored, and checks them on held-out draws; but it minimises the exact error, which a 100-qubit task never computes, so here the fit would have to target the bound of `verify/certified.py`. This applies to the Hubbard chain below too. May fail: the bound adds up norms of nested commutators, so it does not see the cancellation between terms that a fit to the exact error finds, and a weight list without order conditions keeps low-order commutators that the bound counts in full.

## Hubbard chain, 100 qubits (checked by a bound)

`lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3`, with the same rules.

[//]: # (GENERATED:lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3)
- **To beat:** 2 Pareto points — 1,125,990 T, T-depth 17,982, 50 ancillas (`submissions/hubbard-chain-100q-bm4-local-blocks/` (`instance_specific`)); 1,438,248 T, T-depth 45,864, 0 ancillas (`submissions/hubbard-chain-100q-fitted-splitting/` (`instance_specific`)).
- **Best general:** 3,018,176 T, T-depth 96,576, 0 ancillas (`submissions/baseline-hubbard-chain-100q-suzuki4-certified/`).
- **No entry declares:** `trotter-product`, `randomized-product`, `mixed-unitary`, `multirate`, `symmetry-reduction`, `term-ordering`, `phase-gadget-optimization`, `parity-ancillas`, `control-fanout`, `error-budget-allocation`, `unitary-synthesis`, `peephole-optimization`, `t-optimization`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3)

Open:

- **A splitting for the Hubbard model** (Campbell, arXiv:2012.09238), or splitting weights fitted to the bound as on the Heisenberg chain above. May fail: the verifier's bound is fixed in `verify/certified.py`, so a tighter analysis in a paper only guides the choice of formula; the gain again comes in whole steps.

## Heisenberg family

`lattice-evolution.heisenberg-chain-t0.4-eps1e-3`, scored at 8 and 10 qubits with three fields each, up to 2 ancillas.

[//]: # (GENERATED:lattice-evolution.heisenberg-chain-t0.4-eps1e-3)
- **To beat:** 8q: 6,198 T, T-depth 1,762, 0 anc; 10q: 8,262 T, T-depth 1,845, 0 anc (`submissions/heisenberg-chain-family-fitted-splitting/` (`instance_specific`)).
- **Best general:** 8q: 9,874 T, T-depth 2,769, 0 anc; 10q: 12,794 T, T-depth 2,841, 0 anc (`submissions/heisenberg-chain-o4-paired-rotations/`).
- **No entry declares:** `randomized-product`, `mixed-unitary`, `multirate`, `term-ordering`, `parity-ancillas`, `control-fanout`, `error-budget-allocation`, `t-optimization`, `search`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.heisenberg-chain-t0.4-eps1e-3)

Open:

- **A product formula chosen from a catalogue** (Morales et al., arXiv:2210.15817), applied unchanged to every field. May fail: a significant record has to cut one axis while the other rises by at most 5%, at both scored sizes, so trading depth for T-count does not count (`fieldnotes/2026-12-24-baseline-headroom.md`).
- **A randomised term order as one fixed sample** (Childs, Ostrander and Su, arXiv:1805.08385). May fail: the worst of the three fields counts at each size.
- **The family fit at R = 16 or 18 ramps, with 10-qubit draws.** `submissions/heisenberg-chain-family-fitted-splitting/`, merged after this page was read, fits one formula's weights once for the whole family: 6,198 T and T-depth 1,762 at 8 qubits, 8,262 and 1,845 at 10. To save time, its pilot skipped a fit with 10-qubit draws wherever the 8-qubit fit failed, so on Heisenberg R = 16 and 18 were never fitted at 10 qubits; had either passed, its own rule would have chosen it, at a lower estimated cost (`fieldnotes/2026-12-25-family-fitted-splitting-pilot.md`). May fail: fewer ramps leave fewer weights to cancel the error with, the fit is local and its start decides much, and the worst of the three scored fields still counts at each size.

Closed or measured: `fieldnotes/2026-12-24-first-wave-size-families.md`, `fieldnotes/2026-12-22-v02-size-scaling.md`, `fieldnotes/2026-12-24-v03-longer-time-pilot.md`.

## Hubbard family

`lattice-evolution.hubbard-chain-t0.97-eps1e-3`, scored at 8 and 10 qubits, up to 2 ancillas.

[//]: # (GENERATED:lattice-evolution.hubbard-chain-t0.97-eps1e-3)
- **To beat:** 2 Pareto points — `submissions/hubbard-chain-family-fitted-splitting/` (`instance_specific`) (8q: 6,300 T, T-depth 2,454, 0 anc; 10q: 10,312 T, T-depth 2,978, 0 anc); `submissions/baseline-hubbard-chain-bm4-even-odd-hopping-parallel/` (baseline) (8q: 12,096 T, T-depth 2,372, 0 anc; 10q: 24,448 T, T-depth 3,734, 0 anc).
- **Best general:** 8q: 9,120 T, T-depth 3,576, 0 anc; 10q: 13,058 T, T-depth 3,764, 0 anc (`submissions/hubbard-chain-o4-paired-rotations/`).
- **No entry declares:** `randomized-product`, `mixed-unitary`, `multirate`, `term-ordering`, `phase-gadget-optimization`, `parity-ancillas`, `control-fanout`, `error-budget-allocation`, `peephole-optimization`, `t-optimization`, `search`, `time-quadrature`, `other`, `pauli-lcu`, `double-factorization`, `electron-number-shift`, `qrom-lookup`.
[//]: # (/GENERATED:lattice-evolution.hubbard-chain-t0.97-eps1e-3)

Open:

- **A Hubbard splitting with a tighter error analysis** (Campbell, arXiv:2012.09238). May fail: step counts decide size by size, as BM4 against O4 shows between 8 and 10 qubits.
- **A fermionic swap network** (Kivlichan et al., arXiv:1711.04789). May fail: with the two spins of a site next to each other, the on-site terms are already local, and swaps do not cut the rotation count.

Closed or measured: `fieldnotes/2026-12-24-first-wave-size-families.md` (default public compilers exceed the gate cap at 10 qubits).

## Candidate tasks and checks waiting on a rules or a verifier decision

Carried from issue 370, section D, which lists the candidate tasks left out for want of a verifier change or a rules decision. The maintainer decided on 2026-12-27 that every item below is to be taken up, item by item, each closing with its own issue or decision. None is a method this page's other sections cover, and none can be piloted until its blocker is settled:

- **Spinless t-V 10 x 10.** Needs a work cap over 150 million units at expansion order 4 in the three group orders tried. (2D Heisenberg 10 x 10 landed in `suite/suite.json` as `lattice-evolution.heisenberg-10x10-100q-t0.4-eps1e-3` with `max_work: 159000000`.)
- **Alpha-RuCl3 in a time-varying field** (arXiv:2506.08182; issue 309). (The driven Heisenberg chain landed as `lattice-evolution.driven-heisenberg-chain-8q-t8-eps1e-3`.)
- **An error per site at 100 qubits:** issue 281.
- **epsilon = 1e-6 over Clifford+T.** Needs a tighter unitarity tolerance and a lower gate cap in the verifier, and a stated need from an application; the pilot argued mainly against the Clifford+Rz gate set and found the best textbook formula is a lookup (`fieldnotes/2026-12-23-high-precision-clifford-rz.md`).
- **Hubbard away from half filling.** The hard regime is also 10% to 20% below half filling; it only makes a difference with a chemical potential or a sector-only error.
- **Molecular block encodings at 50 or more orbitals:** issue 280. (Mixed-unitary variants landed in v0.9.0; the arithmetic track landed in v0.18.0 with `rsqrt-10b`, `rsqrt-16b`, `arcsin-16b`, and `mod-mul-12b`.)
- **State preparation, Dicke states of weight 2.** Needs a second trusted checker; the note names it as the place where two methods may still compete (`fieldnotes/2026-12-23-v03-state-preparation.md`).
- **Open-system (Lindblad) evolution** (arXiv:2509.02268). Needs a channel check, which issue 304 also discusses.

## Keeping this page current

When an entry declares a tag that an item here names, or a fieldnote closes an idea, change the item in the same pull request as the note or in a docs pull request after it. Re-read the figures with the commands above, and update the date and commit at the top.
