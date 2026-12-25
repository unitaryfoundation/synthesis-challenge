# Tracks

Two tracks group the six v0.1 tasks, the two size families and two 100-qubit tasks added in 0.2.0, the N₂ task added in 0.3.0, and two more 100-qubit tasks added in 0.4.0. The 100-qubit tasks are checked by a bound; [the README](README.md#tasks-at-application-size) describes them. A track is a grouping, never a ranking: each task has its own Pareto frontier of T-count, T-depth and ancillas, shown in nested ancilla cells (`ancillas ≤ k`), and no score is summed across a track. A family has one frontier too, over the figures at every scored size.

- **`molecular-evolution`:** Molecular Hamiltonians: many non-local terms with a wide spread of coefficients. These reward term ordering, grouping and the handling of many small terms.
- **`lattice-evolution`:** Lattice Hamiltonians: few, geometrically local terms. These reward commuting-layer parallelism and the structure of the lattice.

Every task and family member asks for e^{−iHt}, or its controlled version with qubit 0 as the control, to ε = 10⁻³.

## Single tasks (v0.1 to v0.4)

The time of each task up to 10 qubits follows the spectral rule, t = π / (λ_max − λ_min), rounded to two significant figures. The 100-qubit tasks are checked by a bound. The two chains use the time of their size family instead, the Ising lattice that of the Heisenberg chain, and the Heisenberg ring the t = n of Childs et al.

| Task | Role | Target qubits | Ancilla cap | t | Description |
| --- | --- | ---: | ---: | ---: | --- |
| `molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3` | smoke | 4 | 2 | 1.5 | H2 STO-3G (R = 0.7414 A, Jordan-Wigner, 15 Pauli terms). Non-competitive smoke test: n = 4 is small enough for unstructured unitary synthesis. |
| `molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3` | scored | 8 | 4 | 0.62 | Linear H4 chain (spacing 1.0 A), STO-3G, all 4 orbitals active, Jordan-Wigner, uncontrolled e^{-iHt}. |
| `molecular-evolution.lih-8q-controlled-t0.63-eps1e-3` | scored | 9 | 3 | 0.63 | LiH (1.595 A), STO-3G, Li 1s frozen, (2e, 4o) active space keeping the degenerate pi pair, Jordan-Wigner, controlled e^{-iHt} with qubit 0 as control (8 + 1 target qubits). |
| `molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3` | scored | 10 | 2 | 0.64 | N2 stretched to 2.0 A, STO-3G, 1s and 2s orbitals frozen, (6e, 6o) active space of all the 2p orbitals, Jordan-Wigner with the two spin parities tapered from 12 qubits to 10, uncontrolled e^{-iHt}. The orbitals are those of the lowest closed-shell RHF solution found that keeps D2h: the pi and pi* orbitals along x are filled and those along y empty. PySCF's default run stops at a saddle point 179 mHa higher, and a solution 17 mHa lower that breaks D2h is deliberately not used. |
| `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3` | scored | 8 | 4 | 0.26 | 2x2 open Fermi-Hubbard lattice (t_hop = 1, U = 2): its 4 bonds form a 4-site ring, one bond more than the 1x4 chain, so nothing genuinely two-dimensional is tested. On-site term U n_up n_down. Jordan-Wigner, uncontrolled e^{-iHt}. |
| `lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3` | scored | 9 | 3 | 0.28 | 1x4 open Fermi-Hubbard chain (t_hop = 1, U = 2), on-site term U n_up n_down, Jordan-Wigner, controlled e^{-iHt} with qubit 0 as control (8 + 1 target qubits), including the identity-term relative phase, which depends on that on-site convention. |
| `lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3` | scored | 10 | 0 | 0.11 | 10-site open Heisenberg chain with a disordered Z field, as in Childs et al. (PNAS 2018): Pauli couplings 1 (4x the spin-1/2 J of a J S.S convention) and h_j uniform in [-1, 1], committed as data. Uncontrolled e^{-iHt}. Spin-system control. |
| `lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3` | scored, by a bound | 100 | 0 | 0.4 | 100-site open Heisenberg chain with a disordered Z field: Pauli couplings 1 and h_j uniform in [-1, 1], committed as data. Uncontrolled e^{-iHt}. Checked by a provable error bound, not by simulation. |
| `lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3` | scored, by a bound | 100 | 0 | 0.97 | 50-site open Fermi-Hubbard chain (t_hop = 1, U = 2), on-site term U n_up n_down, Jordan-Wigner with the two spins of a site next to each other. Uncontrolled e^{-iHt}. Checked by a provable error bound, not by simulation. |
| `lattice-evolution.heisenberg-ring-100q-t100-eps1e-3` | scored, by a bound | 100 | 0 | 100 | 100-site Heisenberg ring (periodic boundaries) with a disordered Z field: Pauli couplings 1 and h_j uniform in [-1, 1], the committed field of the 100-qubit Heisenberg chain task. Its 397 terms come first, then the closing bond X0X99, Y0Y99, Z0Z99. Uncontrolled e^{-iHt}, t = 100. Checked by a provable error bound, not by simulation. This is the benchmark instance of Childs, Maslov, Nam, Ross and Su (arXiv:1711.10980, PNAS 2018) at n = 100, t = n and epsilon = 1e-3 in the spectral norm. Their provable figure for a fourth-order product formula, with their commutator bound and after their optimiser, is 1,010,829,937,718 T, an average over random fields where this task pins one draw (they report T-counts varying by under 1% between draws). No later provable T-count for this instance was found: Childs, Su, Tran, Wiebe and Zhu (arXiv:1912.08854), whose kind of bound the verifier uses, report Trotter step counts for the open chain, not T-counts. The board's baseline is far below the 2018 provable figure mainly because the verifier's bound is tighter, not because it compiles better: both are fourth-order Suzuki formulas with Ross-Selinger words. The paper's empirical counts, about 1.35 x 10^9 T for the fourth-order formula and 9.7 x 10^8 T for its best product formula, are below the board's baseline. |
| `lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3` | scored, by a bound | 100 | 0 | 0.4 | Transverse-field Ising model on an open 10 x 10 lattice, H = -J sum ZZ - g sum X with J = 1 and g = 3, site (r, c) on qubit 10r + c. The 180 ZZ couplings are listed in four colours of disjoint bonds, then the 100 X fields. Uncontrolled e^{-iHt}. Checked by a provable error bound, not by simulation. This is the problem class costed by Beverland et al. (arXiv:2211.07629), not their instance: the paper does not state J, g, t or the boundary, and its error budget is a failure probability that leaves out the Trotter error, so no figure here compares with theirs. Every rotation of a factor has one angle, so word reuse is trivial: the task ranks the formula, the step count and the precision. |

The Heisenberg and Hubbard chains at 100 qubits were added in 0.2.0, the N₂ task (`molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3`) in 0.3.0, and the Heisenberg ring and the Ising lattice in 0.4.0. The others are those of v0.1. The descriptions are those of `suite/suite.json`.

## Size families (v0.2)

A family is one model at several sizes, and an entry holds one circuit for every member. All members share one time t, chosen for the family rather than by the rule above.

| Family | Role | Sizes (qubits) | Scored sizes | Ancilla cap | t | Description |
| --- | --- | --- | --- | ---: | ---: | --- |
| `lattice-evolution.heisenberg-chain-t0.4-eps1e-3` | scored | 4, 6, 8, 10 | 8, 10 | 2 | 0.4 | Open Heisenberg chain with a disordered Z field, at one evolution time for every size. Three pinned fields at each scored size, one at 4 and 6 qubits. Uncontrolled e^{-iHt}. |
| `lattice-evolution.hubbard-chain-t0.97-eps1e-3` | scored | 4, 6, 8, 10 | 8, 10 | 2 | 0.97 | Open Fermi-Hubbard chain (t_hop = 1, U = 2), at one evolution time for every size. Jordan-Wigner with the two spins of a site next to each other. Uncontrolled e^{-iHt}. |

## What each task tests

The caps have two sources. The verifier simulates the whole circuit, which limits it to 12 qubits in all, so the ancilla cap is at most what the target leaves free. The dense-op cap is calibrated so that the worst legal circuit still verifies within the time budget. Neither is a statement about hardware.

The baselines of the v0.1 tasks are second-order Trotter circuits with gridsynth rotations and a tuned step count and precision. They give every rotation the same precision and synthesise each one on its own. Current figures are on the board, and `cli/synth.py targets <task id>` prints what a new entry has to reach.

- **H₂** has 4 qubits, few enough for generic unitary synthesis, so a result says little about Hamiltonian simulation. Use it to try the workflow.
- **H₄ chain** has 184 non-identity terms with a wide spread of sizes. Its cost is the number of rotations. Two ideas have paid off: applying the smallest terms less often, and diagonalising commuting groups so that their rotations run side by side.
- **LiH, controlled** is nearly diagonal, so one Trotter step is enough and what matters is how that step is arranged: a group at the centre is applied once, and a group at the edges twice. Compiled one after another, controlled rotations queue on the control qubit, so T-depth depends heavily on how they are scheduled.
- **Stretched N₂** is the strongly correlated molecule. Two of its commuting groups, the diagonal terms and the exchange terms, carry nearly all of H, and over 100 small terms make up the rest. So a good formula applies the small terms less often. Many terms have equal sizes, so rotations can be paired. Its baselines trade T-count against T-depth, with and without ancillas that hold parities.
- **Hubbard 2×2** is a 4-site ring. Its hopping terms are quadratic in the fermions, so a fermionic Fourier transform diagonalises them all at once. Methods that use this structure go far beyond ones that treat the terms as unrelated Pauli strings.
- **Hubbard 1×4, controlled** combines the chain's structure with the control-qubit bottleneck of LiH. The chain has open ends, so the ring's Fourier transform does not carry over as it stands.
- **Heisenberg chain** has 10 target qubits and an ancilla cap of 0, so parallelism has to come from the circuit itself. Neighbouring couplings do not commute and the field is disordered, which leaves term order and the formula's order as the main choices.
- **The 100-qubit Heisenberg and Hubbard chains** are too large to simulate. An entry is a product formula without ancillas, and its error is a proven commutator bound, so what is ranked is the formula and the synthesis of its rotations. [The README](README.md#tasks-at-application-size) says what fits.
- **The 10 × 10 Ising lattice** is the only 2D lattice at 100 qubits. Its terms fall into two commuting groups, the couplings and the field, and every rotation of a factor has the same angle, so reusing words gains nothing: what is ranked is the formula, the step count and the precision. The task file lists the couplings in four colours of disjoint bonds, and the verifier lays out a factor's rotations in file order, so an entry that keeps that order runs each colour in parallel. Listed site by site, the same baseline has about 7 times the T-depth ([`fieldnotes/2026-12-24-ising-2d-published-estimate-pilot.md`](fieldnotes/2026-12-24-ising-2d-published-estimate-pilot.md)).
- **The 100-site Heisenberg ring** is the open 100-qubit chain closed into a ring, at t = 100 instead of 0.4: the benchmark instance of Childs et al. (2018), whose provable figure the task's description names. The ring still splits into two layers of disjoint bonds, with the closing bond among the odd ones, since it shares site 0 with the first bond. At this time a formula takes about 11,000 steps and 30 million rotations, so whole steps no longer decide a ranking, and the verifier's allowance on each word adds up: the precision of the words matters as much as the step count.

## What the families test

- **Growth with size.** The spectral rule gives a larger system a shorter time, which hides part of how a method's cost grows. At one fixed time, the figures at 8 and 10 qubits differ only through the system.
- **Methods, not instances.** An entry has to work at every size, and its figure at a size is the worst of that size's members. The Heisenberg family has three random fields at each scored size, so a gain on one lucky field alone does not count.
- **Why 4 and 6 qubits are only shown.** So few qubits favour direct synthesis of the matrix over simulating the Hamiltonian ([`fieldnotes/2026-12-22-v02-size-scaling.md`](fieldnotes/2026-12-22-v02-size-scaling.md)). Those members are verified and must pass, but never count.
- **Ancillas against depth.** At 10 qubits the verifier's limit of 12 leaves room for 2 ancillas, and the cap is 2 at every size. The baselines are fourth-order product formulas, Suzuki's or an optimised one, some without ancillas and some that share rotations through 1 or 2. Among the Suzuki ones:
  - **Heisenberg, 10 qubits:** against the even-odd baseline without ancillas, one ancilla halves the T-count and about doubles the T-depth. A second brings the T-depth back to within 16%.
  - **Hubbard, 10 qubits:** one ancilla saves about a quarter of the T gates for about half as much T-depth again. With two, the T-depth is level with the baseline without ancillas.

`cli/synth.py frontier <family id>` prints the current figures at every size. [`SUBMIT.md`](SUBMIT.md#family-entries) has the format of a family entry.

Each entry's note under [`notes/`](notes/) gives the details, and [`fieldnotes/`](fieldnotes/) records what did not work.

The task files under [`suite/tasks/`](suite/tasks/) are binding, and `suite/tasks/MANIFEST.json` pins them by SHA-256. [`CONTRIBUTING.md`](CONTRIBUTING.md#adding-a-task) says how a task is added.
