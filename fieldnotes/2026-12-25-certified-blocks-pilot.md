---
title: "Certified local blocks for the 100-qubit chains (pilot for #279): criteria"
date: 2026-12-25
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/279: can an entry for one of the two 100-qubit chain tasks give each factor of its product formula as Clifford+T circuits on disjoint small blocks, with local ancillas, instead of one word per rotation? The verifier would check each distinct block by dense simulation against the exponential of its own declared part of H, and the certified error would be the commutator bound of `verify/certified.py` plus the sum of the block errors. Is that sound, does it lower T-count or T-depth at the same epsilon, and what does it cost to check?

## Go/no-go criteria, fixed before any measurement

This section was committed on its own, in the first commit of this pull request, before the spike was written and before anything was built or measured.

**Known by then.** The text of issue 279. `verify/certified.py` as it stands on `main` at f568c2d: the bound's theorem (S'(s) = -i F(s) S(s), and |S - e^{-iHt/r}| at most the integral of |F(s) - Ht/r|), `structure()`, `certify()` and the formula format. The certified tuner `tune_certified` and the groupings of `split_terms` in `baselines/baselines.py`. `fieldnotes/2026-12-24-relevance-and-scale.md`, which proposes certified local blocks, and `fieldnotes/2026-12-24-patch-norm-bound-pilot.md`. The committed entries of the two tasks, read from their files:

- **Heisenberg chain:** `submissions/baseline-heisenberg-chain-100q-suzuki4-certified/` (12 steps, 2,635 rotations a step, T = 2,558,232, T-depth 42,264), `submissions/baseline-heisenberg-chain-100q-bm4-certified/` (7 steps, 3,132 rotations a step, T = 1,654,072, T-depth 27,230), and the frontier entry `submissions/heisenberg-chain-100q-fitted-splitting/` (6 steps, T = 1,567,248, T-depth 25,968). All three use the even-odd grouping, with the field as its own group, and about 75 T gates a rotation.
- **Hubbard chain:** `submissions/baseline-hubbard-chain-100q-suzuki4-certified/` (16 steps, 2,310 rotations a step, T = 3,018,176, T-depth 96,576) and `submissions/baseline-hubbard-chain-100q-bm4-certified/` (9 steps, 2,752 rotations a step, T = 2,041,632, T-depth 65,376, the frontier).
- **Both tasks** have `max_ancillas` 0 today.

Also known, from reading the code and not measured: the small chain families already have entries that put the three equal rotations of a Heisenberg bond into one rotation on the AND of its two qubits, through one clean ancilla (`_bond_layer` in `baselines/baselines.py`), and that share equal rotations by Hamming-weight phasing (`_equal_rotations`). The bond blocks of those families, with the field inside the bond, need axis words, and `baselines/axis_words.py` stops at 38 T gates a word, about 2 log2(1/delta) T, so at delta of about 2^-19. The certified entries use words near 1e-8.

**Planned constructions.** All keep the factors of a committed certified baseline (same grouping, middle group and formula) and change only how a factor is compiled, so the formula bound is the one the verifier computes today:

- **Heisenberg, bond AND-blocks:** each bond XX + YY + ZZ of a bond factor as one block of two qubits and one local ancilla, one rotation instead of three; the field terms stay one rotation each.
- **Hubbard, on-site AND-blocks and hopping blocks:** each on-site term as one block of two qubits and one ancilla, one rotation instead of three; each bond of a hopping factor (four equal rotations) as one block with a full adder on a local ancilla, three rotations instead of four.
- **If time allows:** larger Hamming-weight blocks on the Hubbard chain, and the two-group bond blocks with the field inside the bond, which the theorem allows (the terms of a block need not commute) but which need axis words at a precision `baselines/axis_words.py` does not reach.

**The format the spike checks.** An entry is r steps of one step, each factor a list of block placements. A block has n system qubits, m local ancillas, a declared Hamiltonian (Pauli strings on its n qubits with real coefficients, no identity) and a Clifford+T gate list on its n + m qubits. A placement maps the block's system qubits to distinct qubits of the task and its ancillas to ancilla qubits above them. One factor's B_k is the sum of the declared Hamiltonians of its placements, mapped. A single-rotation term is the special case of a one-term block.

**S, soundness. Required for a go.**

- **S1, the argument.** The note writes out why the certified error bounds the clean-ancilla, phase-invariant distance of the whole circuit from e^{-iHt}: that the bound's theorem needs only each factor to equal e^{-iB_k}, never that B_k's terms commute (checked line by line against `formula_bound` and `_expansion`); that disjoint system supports make e^{-iB_k} the product of the blocks' exponentials; that block errors add up across blocks, factors and steps; and what an ancilla must satisfy, with its error measured on the whole block, ancilla included. A gap that cannot be closed is a no-go.
- **S2, the check.** On chains of 6 to 10 qubits of both models, with block entries that use ancillas, at several step counts, the spike's certified error is at least the exact clean-ancilla, phase-invariant distance of the whole assembled circuit (system and every ancilla, simulated densely by `verify.simulate_isometry`) from e^{-iHt}. One violation is a no-go.

**T, tests. Required for a go.** `tests/test_certified_blocks.py` shows that the spike accepts a correct block entry for each of the two 100-qubit tasks (or, if the full bound is too slow for a test, a correct entry on a smaller member of each model plus the measured 100-qubit entries below), and refuses: a wrong block (a gate changed); a dirty local ancilla; two blocks of one factor whose system qubits overlap; a block whose circuit is exact for some other Hamiltonian than the one it declares; and declared parts that do not add up to H.

**G, a measured gain.** On at least one of the two tasks, a block entry that the spike certifies at a certified error of at most 0.98 epsilon (the headroom of the baselines) has a T-count, or a T-depth, at least 10% below that of the committed baseline with the same formula. The note also compares it with the task's best committed entry, and reports its ancillas, which are a ranked axis: an entry with ancillas does not dominate one without.

- A gain of at least 10% counts towards a go.
- A gain above 0 but below 10% makes at most a weaker go: the format would let the methods of the small tasks in, but would not change the board's figures much, and the maintainers would weigh a trusted change against that.
- No gain on either task, on either axis, is a no-go: a trusted change to `verify/` is not worth it for figures that do not move.

**C, cost. Required for a go.** On the measured 100-qubit block entries, the work the blocks add (structure checks, one dense simulation per distinct block, and the sums) takes at most 10% of the time of the entry's formula bound on this machine, single process, with at most 1 GB of peak memory for the block part.

**Verdict rule.** Go if S1, S2, T, C and G (at least 10%) hold. Weaker go if S1, S2, T and C hold and the gain is above 0 but below 10%. No-go otherwise.
