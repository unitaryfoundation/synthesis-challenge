---
title: "Pilot of a small lattice phi^4 task: criteria fixed before any measurement"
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
