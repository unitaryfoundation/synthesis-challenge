---
title: "v0.3 spike: state preparation separates methods on Dicke states and molecular weights, not on smooth profiles"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/203 asks whether v0.3 should open a state-preparation track. It needs three answers: a contract, caps that keep a check well under 60 s, and at least two families of methods that separate on T-count, T-depth and ancillas. The check is `spikes/state_prep.py`, the methods are `spikes/state_prep_methods.py` and the tests are `tests/test_state_prep.py`. Times are from a busy laptop, not the pinned runner.

**Verdict: a conditional go**, for Dicke states up to 14 qubits and molecular weights at 11 qubits. It is a no-go for smooth profiles, and for 18 to 20 qubits as the issue pictured them.

## Contract

- **Distance:** a circuit V passes when min over phi of the norm of V|0> - e^(i phi) |psi>|0>, plus a margin, is at most 1e-3. A wrong amplitude, a wrong relative phase and a dirty ancilla all count.
- **It works.** The tests refuse a wrong state, a relative phase, a dropped T gate, and ancillas left dirty or entangled.
- **It shuts out coherent alias sampling**, which leaves garbage entangled with the index. That is the PREPARE used at application scale (Babbush et al., arXiv:1805.03662). A track under this contract therefore ranks clean state preparation, not the best PREPARE for a block encoding.

## Caps and runtime

**The pinned simulator already does one column**, with no change. But the suite's 400,000-gate cap does not carry over:

- 16 qubits: 0.2 to 0.8 ms per CNOT, CZ or lone T, and 2 to 6 ms per dense op. In the worst case 400,000 gates take minutes.
- 18 qubits: 2.5 to 7 ms, and 10 to 18 ms.
- 20 qubits: 9 to 28 ms, and 17 to 75 ms. In 40 s that is one to a few thousand gates.

The ranges are the spread between runs on this machine.

**A dense check also leaves no room for ancillas**, since each one doubles the cost. So the prototype has a second check that stores only the nonzero amplitudes. An ancilla that holds a function of the system register is then free, and circuits of up to 63 qubits can be checked. Three points matter if it is ever made trusted:

- **Where a run of 1-qubit gates is applied.** The board's format merges the end of one use of an ancilla with the start of the next. Applied as one step, that keeps the ancilla in superposition in between, and the amplitudes multiply. The check splits each run where its qubit is closest to a basis state. The result depends only on the order of gates that share a qubit.
- **Small amplitudes.** Approximate rotations on ancillas leave many of them. Those under 1e-7 are dropped, and their norm is added to the margin, which is a rigorous bound.
- **Measured AND.** With approximate rotations the target is not exactly a AND b. A mismatch of tau costs 2 tau in the margin. These add up, and force more precise rotations than the error itself needs.

**Proposed draft caps:** 150,000 gates, 63 qubits in all, and 1.5e8 units of work, where a unit is one live amplitude passing one gate or fused run.

- The worst stream tried costs 110 to 230 ns per unit from 12 to 18 live qubits, so 17 to 35 s, plus up to 12 s of fixed cost per gate.
- At 10 live qubits the fixed cost dominates, at about 500 ns per unit, and a legal circuit could take about 50 s. That is under 60 s, but not well under. A fixed charge per gate in the work figure would close the gap.
- They have to be measured on the pinned runner before any freeze.

## Do methods separate?

All figures are Clifford+T circuits checked at 1e-3, with gridsynth words at one shared precision, tuned on a coarse grid. They are given as T-count, T-depth, ancillas. The first lists are unitary circuits, with 8 T gates for an AND and its inverse.

**Dicke states: yes.** Three published ideas were built, and no method beats the others on all three figures.

Dicke(14,4), the uniform superposition of the 14-bit strings of weight 4:

- one qubit at a time (Baertschi and Eidenbenz, arXiv:1904.07358): 3,310, 2,213, 0;
- divide and conquer (after Aktar et al., arXiv:2112.12435): 2,618, 1,114, 2;
- the same, with the halves in parallel: 2,640, 765, 12;
- amplitude amplification (Brassard et al., arXiv:quant-ph/0005055) of a product state, with equal rotations merged through their Hamming weight (Gidney, arXiv:1709.06648): 1,730, 324, 13;
- the same without the merging: 3,200, 236, 13.

Dicke(16,4), in the same order:

- 3,996, 2,639, 0;
- 2,694, 1,002, 2;
- 2,722, 618, 14;
- 2,212, 352, 18;
- 3,552, 234, 18.

Dicke(16,2), in the same order:

- 1,985, 1,946, 0;
- 1,092, 408, 1;
- 1,098, 298, 14;
- 1,282, 206, 18;
- 1,984, 130, 18.

So the order of the methods on T-count changes with the weight. With measured AND, the amplified circuit has the lowest count in all three cases: 1,310, 1,656 and 992. The amplified unitary circuits at 16 qubits need 2.8e8 and 4.9e8 units of work (14 and 37 s here), over the draft cap. At 14 qubits it is 1.1e8.

**Molecular weights: yes, at 11 qubits.** The target holds the square roots of the 1,818 Pauli weights of a six-atom hydrogen chain, with the strings in alphabetical order.

- rotation tree (Grover and Rudolph, arXiv:quant-ph/0208112): 94,300, 93,842, 0;
- angles loaded from a lookup (after Low et al., arXiv:1812.00954): 33,017, 14,341, 21;
- the same, two angles at a time: 19,913, 9,427, 32. With measured AND, 11,985, 6,523, 32.

**At 13 qubits the same target is out of reach of the caps.** An eight-atom chain has 5,768 weights:

- the tree needs 8,138 rotations, or about 414,000 T gates and 1.1 million gates. This is priced from a sample of 200 rotations, and the circuit was not built;
- the lookup, two angles at a time, passes with 53,045, 22,323, 34, but takes 255,061 gates and 1.0e9 units of work.

**A Gaussian: no.**

- **More qubits add nothing.** Within 5e-4, a truncated rotation tree needs 53, 63, 71, 75 and 75 rotations at 10, 12, 14, 16 and 18 qubits. A 16-qubit task would cost barely more than a 12-qubit one.
- **One kind of circuit wins.** At 16 qubits the truncated tree takes 2,672 T gates at depth 1,838, or 2,816 at 1,660 when it uses the mirror symmetry. Layers of disentanglers from a matrix product state (Ran, arXiv:1908.07958) still miss by 4.9e-3 after six layers and 526 rotations.
- **None of these circuits uses an ancilla**, so that axis would be idle.

## Does numerical fitting win outright?

**On the Gaussian it wins, by a little.** Refitting all the angles of the tree together and dropping the smallest gives 2,496 T gates at depth 1,516 with no ancilla. That beats every other circuit here on both counts, by 7% and 9% against the best of each. It is another reason to leave smooth profiles out.

**Shallow circuits did not win.** These were fitted from scratch to half of a 12-qubit Gaussian, where the tree needs 62 rotations for 6e-4:

- two layers of nearest-neighbour rotations with 81 angles reached 1.8e-3;
- a circuit grown one rotation at a time (the idea of arXiv:1812.11173) reached 1.4e-3 with 80.

**On a Dicke state fitting was far off.** Grown the same way on Dicke(12,2), 65 rotations still miss by 0.17, while divide and conquer is exact with 27. The best circuits come from the structure of the state, not from a fit.

These fits had one to two minutes each and at most two-qubit generators. A stronger optimiser could do better.

## Limits

- **Every circuit is a quick build of a published idea**, not its authors' code, and none was optimised. The gaps will shrink or move.
- **The molecular case rests on the order of the terms.** Sorting them, or grouping equal weights (201 distinct values here), changes the problem. A task has to pin the order, or allow any.
- **Lookups are held back by the caps.** Low et al. and Gosset et al. (arXiv:2411.04790) trade many more ancillas for fewer T gates than 63 qubits allow.
- **Polynomial and QSVT methods were not built** (such as McArdle et al., arXiv:2210.14892), and neither was alias sampling. Nothing here says how they would rank.
- **Only epsilon = 1e-3 was tried.**

## Recommendation

- **If a track opens, start with Dicke states** at 12 to 14 qubits, with several weights so that no single identity decides it, and the 11-qubit molecular weights as a second kind of target.
- **Leave out Gaussians and other smooth profiles.**
- **Decide first whether measured AND is allowed.** It changes which method has the fewest T gates on Dicke(16,2).
- **The sparse check is the real cost.** It would be new trusted code, and needs its own review and calibration.

## What would make a retry worthwhile

For 18 to 20 qubits: a faster check, or targets that stay sparse. Dicke circuits built by divide and conquer take under 2 s to check at 16 qubits, and a target given as a list of nonzero amplitudes would let the same check go well past 20. That was not tried.
