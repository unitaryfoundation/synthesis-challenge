---
title: "Pilot for #308: a small lattice phi^4 task for split-operator and diagonal-phase methods (criteria)"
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
