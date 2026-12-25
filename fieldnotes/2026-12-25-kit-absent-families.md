---
title: "Kit starting points for four absent method families: random samples, swap networks, phase folding, meet-in-the-middle"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
task: "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3, lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3"
---

## Hypothesis and setup

Issue https://github.com/unitaryfoundation/synthesis-challenge/issues/268 asks for `research/kit/` builders for method families that the rules admit and no entry uses, and for the figures each reaches on a scored task. This note records those figures, so the kit's starting point for each family is on record. None of them comes near a frontier, and none was meant to.

The builders are `research/kit/randomised.py`, `research/kit/swaps.py` and `research/kit/phases.py`. The fourth family needed no new code (see below). Every circuit used the kit's greedy groups or the network's fixed order, one rotation precision for the whole circuit, and the fewest steps whose error with exact rotations is under 0.6 ε (0.75 ε for H₄). The precision is the loosest that passes of 1e-4, 5e-5, 3e-5, 2e-5, 1.5e-5, 1e-5, 7e-6, 5e-6 and 3e-6 (for H₄, of 1e-5, 7e-6, 5e-6 and 3e-6). Each T-count, T-depth, ancilla count and error below was printed by `python cli/synth.py new` with `--gates` and `--dry-run` on the circuit, on the main branch of 2026-12-24 and 2026-12-25 with the kit of this note's pull request; the qDRIFT errors, which no circuit reached, come from `research/kit/errors.py` with exact rotations.

Papers, each checked against its arXiv abstract page on 2026-12-24:

- Campbell, "A random compiler for fast Hamiltonian simulation", arXiv:1811.08017 (qDRIFT).
- Ouyang, White and Campbell, "Compilation by stochastic Hamiltonian sparsification", arXiv:1910.06255.
- Kivlichan, McClean, Wiebe, Gidney, Aspuru-Guzik, Chan and Babbush, "Quantum simulation of electronic structure with linear depth and connectivity", arXiv:1711.04789.
- Amy, Maslov and Mosca, "Polynomial-time T-depth optimization of Clifford+T circuits via matroid partitioning", arXiv:1303.2042.
- Nam, Ross, Su, Childs and Maslov, "Automated optimization of large quantum circuits with continuous parameters", arXiv:1710.07345.
- Heyfron and Campbell, "An efficient quantum compiler that reduces T count", arXiv:1712.01557.

## Outcome

### Random samples

`randomised.sparsified` draws a new Hamiltonian at each step: a term with |c| at or above a threshold θ is kept, a smaller one is kept with probability |c| / θ and then given coefficient ±θ, so each step's Hamiltonian is H on average (the idea of arXiv:1910.06255). The draws are recorded by the seed.

- **H₄ chain, S2, 4 steps, θ = 0.003 of the largest |c|, seed 1, precision 7e-6:** T-count 73,092, T-depth 29,442, 0 ancillas, error 9.50e-4. Only 4 of the 184 terms fall under θ. Frontier: 27,298, 5,247, 0 (`submissions/h4-chain-8q-fitted-angles-word-choice/`).
- **A larger θ does not pass.** With θ = 0.03 (20 terms random), S4 stayed between 7.9e-3 and 2.5e-2 from 1 to 8 steps with exact rotations: the noise of the sample falls only like 1 / √steps. With θ = 0.003, S4 and BM4 needed 2 steps. S4 still failed at precision 1e-5 (error 1.65e-3), and BM4 passed from 4e-6 down to 1.5e-6 with 593,041 to 632,543 gates, over the task's cap of 400,000. S2 has fewer rotations per step, which is why it was the one to pass.

- **qDRIFT on its own cannot pass a scored task.** The verifier checks one sample in the worst-case norm, and a sample's error falls like λt / √N, not like the 2λ²t² / N bound on the average channel. With exact rotations and seed 1, a sample of N strings reached:
  - Hubbard 2×2 (λt = 2.60, over the 20 hopping and density terms a sample draws from; counting also the eight conserved number terms, which `formulas.opening` applies once and exactly and the sample leaves out, it would be 3.64): 0.177 at N = 1,000, 0.074 at 4,000, 0.034 at 16,000.
  - H₄ chain: 0.333 at 1,000, 0.161 at 4,000, 0.088 at 16,000.
  - Reaching ε = 1e-3 on the 2×2 ring would take about 2 × 10⁷ samples at that rate, far above the task's cap of 400,000 gates.

### Fermionic swap network

`swaps.circuit` runs the odd-even network of arXiv:1711.04789 forward for half a step and back for the other half, with fourth-order Suzuki steps. Every pair of modes meets on neighbouring qubits, so no rotation needs a Jordan-Wigner string.

- **Hubbard 2×2 ring (uncontrolled):** 2 steps, precision 3e-5. T-count 19,424, T-depth 3,856, 0 ancillas, error 9.78e-4. With phase folding (below) 15,944, 2,986, 0, 9.55e-4. Frontier: 1,144, 313, 2 (`submissions/hubbard-2x2-8q-ffft-hamming-weight/`) and 1,568, 314, 0 (`submissions/hubbard-2x2-8q-ffft-splitting-word-choice/`).
- **Hubbard 1×4 chain (controlled):** 2 steps, precision 7e-6. T-count 23,018, T-depth 7,793, 0 ancillas, error 5.31e-4. One step was just short: 9.9e-4 with exact rotations.
- **Why it loses:** the swaps are Cliffords. They remove strings, which cost only CNOTs, and add no saving in rotations, which set the T-count. A pass also applies each coupling twice per step, once each way, where a grouped formula merges neighbouring groups.

### Phase folding before synthesis

`phases.fold` tracks the parity on every wire through CNOT and X, gives a wire a new variable at each H, and merges every phase on one parity into one, at its first place: the merging step of arXiv:1303.2042 and arXiv:1710.07345. `phases.synthesize` then compiles what is left with gridsynth.

- **On a grouped formula it merges only where a string is rotated on both sides of a group on other qubits.** With S2 or S4 over two steps, the rotation counts of the Hubbard 2×2, Heisenberg 10-qubit, H₄, H₂ and the 4-qubit Hubbard chain did not change. On all but H₂, the group between two rotations of one string never commutes with it; on H₂ it sometimes does, but it acts on the same qubits, and its diagonalising Clifford puts a Hadamard on them. The 6- and 8-qubit Hubbard chains do merge. On the 8-qubit chain S2 rotates the end-site density terms `ZZIIIIII` and `IIIIIIZZ` on both sides of the hopping group of the middle bonds, which acts only on qubits 2 to 5, so each pair becomes one rotation: 56 rotations became 52 over two steps, and 216 became 196 with S4. On the 6-qubit chain 38 became 35 with S2 and 150 became 131 with S4. On both chains every merge is of this kind: the number of strings rotated on both sides of a group on other qubits equals the number of rotations saved.
- **The controlled Hubbard 1×4 task merges in the same place.** Built with textbook controlled rotations, counting rotations with S2 over two steps, 113 became 105 (and 433 became 393 with S4). The 1×4 task has the 8-qubit chain's groups, and each of the two half rotations of an end-site density term merges with the matching half on the other side of the middle group, so each place saves four rotations where the uncontrolled chain saves two. The two halves of one controlled rotation sit on different parities and never merge with each other. On controlled LiH nothing merged. In the swap networks, where a pass ends and the next begins with the same pair, 28 became 18 on the 4-qubit Hubbard chain and 88 became 76 on the 2×2 ring.
- **Hubbard 1×4 (controlled), O4, one step, textbook controlled rotations with gridsynth halves, precision 5e-5:** 10,878 T, T-depth 2,048, error 8.15e-4 without folding; 9,974 T, T-depth 2,060, error 7.78e-4 with it, 8% fewer T gates. Folding does not make up for the textbook rotations: the default `formulas.circuit` on the same task, with the axis-word controlled rotations of the next section, takes 7,116 T (below), 29% fewer than the folded textbook build.

### Meet-in-the-middle controlled rotations

The issue's premise is wrong here: the kit already had this family when the issue was opened. `rotations.controlled`, which `formulas.circuit` uses for every controlled task, is V, CZ, V†, CNOT with V from the meet-in-the-middle axis-word search of `baselines/axis_words.py`, the synthesis that `submissions/hubbard-1x4-8q-dst-splitting-mitm/` and `submissions/lih-8q-orbrot-duhamel-mitm/` name. Their search code is unpublished, and `recipes/hubbard-1x4-8q-dst-splitting-mitm.py` writes their words out instead of repeating the search, but the method, a controlled rotation as V, CZ, V†, CNOT with a short axis word V, is the one the kit runs. Its words come from the kit's own search, so they need not match theirs.

- **Hubbard 1×4 (controlled), O4, one step, precision 3e-5:** T-count 7,116, T-depth 1,351, 0 ancillas, error 6.18e-4. Against the same formula with textbook controlled rotations (10,878 T above), the axis words take 35% fewer T gates, each circuit at its own loosest passing precision. Frontier: 2,520, 566, 0 (`submissions/hubbard-1x4-8q-dst-splitting-mitm/`) and 2,324, 550, 1 (`submissions/hubbard-1x4-8q-dst-hamming-weight/`).

## What would make a retry worthwhile

- **Random samples:** only where most of λ sits in many small terms that a deterministic formula pays for at every step, and where a sample's own error can be checked with the verifier before filing. A sample whose error falls faster than 1 / √N, as a symmetrised or partly derandomised sampler might give, would change the qDRIFT figures above.
- **Swap networks:** a network built for the task's own order, which brings together only the pairs that interact, not every pair, and a layout of its couplings that runs more of them in one layer.
- **Phase folding:** a circuit that rotates one parity more than once with no Hadamard between, such as a formula whose groups share a diagonalising Clifford, or an optimiser that rewrites the phase polynomial itself (arXiv:1712.01557).
- **Meet-in-the-middle:** the room left is in the basis change and in choosing words, which the frontier entries' notes describe and the kit does not do.
