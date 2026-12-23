---
title: "v0.3 spike, corrected: no state-preparation track yet, since one well-built method beats most of the others"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Correction

The first version of this note, merged in https://github.com/unitaryfoundation/synthesis-challenge/pull/222, gave a conditional go. A review after the merge found that it does not hold. **The verdict is now: not yet.**

- **"No method beats the others on all three figures" was wrong for Dicke(14,4).** Amplitude amplification from a better start takes 425 T gates at depth 72 with 11 ancillas, where the first version had 1,730, 324 and 13. With 2 ancillas it takes 664, 514. Together these two beat every circuit listed there that uses an ancilla. The gaps in the first version mostly showed how well each method had been built.
- **The check was unsound for circuits with measurements.** It claimed that every record of outcomes stays within the margin. In fact an error can grow by a factor sqrt(2) with each measurement, in a record that is as much less likely. A circuit that passed with a margin of 8.0e-4 had a record, of probability 1/512, with an error of 6.4e-3. No such gap is known for unitary circuits, and their figures stand.
- **The draft caps left out a limit in the code**, 2^21 live amplitudes.
- **Earlier work was not cited**, including a paper that already has the note's amplification method.

Two doubts were checked and came to nothing. The Dicke(16,2) circuits and the six-atom lookups were run again with the final check, and gave the same figures. The fit to a Dicke state got ten minutes instead of 90 seconds, and still lost.

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/203 asks whether v0.3 should open a state-preparation track, at 16 to 20 qubits. It needs three answers: a contract, caps that keep a check well under 60 s, and at least two families of methods that separate on T-count, T-depth and ancillas. The check is `spikes/state_prep.py`, the methods are `spikes/state_prep_methods.py` and the tests are `tests/test_state_prep.py`. Times are from a busy laptop, not the pinned runner.

**Verdict: not yet**, for three reasons:

- **Little separation is shown once one method is built well.** At weight 4 the improved amplification leaves only the circuit without ancillas standing on 12 and 14 qubits. At weight 2 divide and conquer still holds the low-ancilla end, but it was not given the same care.
- **The sizes are too small.** The best circuits fit the draft caps at 11 to 14 qubits, and at 16 only for weight 2. The issue asks for 16 to 20.
- **The contract shuts out alias sampling**, the method used at scale.

## Contract

- **Distance:** a circuit V passes when min over phi of the norm of V|0> - e^(i phi) |psi>|0>, plus a margin, is at most 1e-3. A wrong amplitude, a wrong relative phase and a dirty ancilla all count.
- **It works.** The tests refuse a wrong state, a relative phase, a dropped T gate, and ancillas left dirty or entangled.
- **It shuts out coherent alias sampling**, which leaves garbage entangled with the index. That is the PREPARE used at application scale (Babbush et al., arXiv:1805.03662). A track under this contract therefore ranks clean state preparation, not the best PREPARE for a block encoding. Liu et al. (arXiv:2605.18877) compare compiled rotation circuits with alias sampling and find that sampling needs asymptotically fewer T gates. Their sampling circuits do not clear their work registers, so they would be refused here.

## Caps and runtime

**The pinned simulator already does one column**, with no change. But the suite's 400,000-gate cap does not carry over:

- 16 qubits: 0.2 to 0.8 ms per CNOT, CZ or lone T, and 2 to 6 ms per dense op. In the worst case 400,000 gates take minutes.
- 18 qubits: 2.5 to 7 ms, and 10 to 18 ms.
- 20 qubits: 9 to 28 ms, and 17 to 75 ms. In 40 s that is one to a few thousand gates.

The ranges are the spread between runs on this machine.

**A dense check also leaves no room for ancillas**, since each one doubles the cost. So the prototype has a second check that stores only the nonzero amplitudes. An ancilla that holds a function of the system register is then free, and circuits of up to 63 qubits can be checked. Three points matter if it is ever made trusted:

- **Where a run of 1-qubit gates is applied.** The board's format merges the end of one use of an ancilla with the start of the next. Applied as one step, that keeps the ancilla in superposition in between, and the amplitudes multiply. The check splits each run where its qubit is closest to a basis state. The result depends only on the order of gates that share a qubit.
- **Small amplitudes.** Approximate rotations on ancillas leave many of them. Those under 1e-7 are dropped, and their norm is added to the margin, which is a rigorous bound.
- **Measured AND.** With approximate rotations the target is not exactly a AND b. The two contracts below treat the mismatch differently.

**Measured AND needs a choice of contract.** Let tau be the mismatch at one measurement. The proofs are at the top of `spikes/state_prep.py`.

- **Every record of outcomes within epsilon.** The bound B becomes sqrt(2) B + tau at each measurement. This is now the default, and rounding and dropped amplitudes grow the same way. It is only practical with few measurements, or with ancillas that are exactly clean. A refused circuit is not shown to be bad, only not shown to be good.
- **On average over the records.** The mismatches simply add up. The state of all records together, with the outcomes written down, stays within the sum of the taus. The root mean square error of the output over the records is then at most sqrt(2) times the bound. Single records can be far worse.

The circuit that broke the first version is now a refusal test.

**Proposed draft caps:** 150,000 gates, 63 qubits in all, 2^21 live amplitudes, and 1.5e8 units of work, where a unit is one live amplitude passing one gate or fused run.

- The worst stream tried costs 110 to 230 ns per unit from 12 to 18 live qubits, so 17 to 35 s, plus up to 12 s of fixed cost per gate.
- At 10 live qubits the fixed cost dominates, at about 500 ns per unit, and a legal circuit could take about 50 s. That is under 60 s, but not well under. A fixed charge per gate in the work figure would close the gap.
- They have to be measured on the pinned runner before any freeze.

## Do methods separate?

All figures are Clifford+T circuits checked at 1e-3, given as T-count, T-depth, ancillas. They are unitary circuits, with 8 T gates for an AND and its inverse, unless said otherwise.

**The improved construction** is amplitude amplification with three changes:

- **A start without rotations.** For weight 4 it is the uniform state over the strings of even weight, which is a stabilizer state and needs no T gate. For weight 2 it is H T H on every qubit.
- **An exact landing.** One more qubit gets a short word (9 T gates for Dicke(14,4)), and only its 0 counts as good. This sets the mass of the target close to what a whole number of rounds needs. The other ancillas end exactly clean.
- **A version with 1 or 2 ancillas**, for even n up to 14. It counts the weight in place, and uses qubits it has already read as work space (Khattar and Gidney, arXiv:2407.17966).

The three circuits for Dicke(14,4) were also run through a separate simulator in exact integer arithmetic, which is not kept in the repository. It gave the same counts and errors (4.3e-4, 8.4e-4 and 8.6e-4).

**Dicke(14,4)**, the uniform superposition of the 14-bit strings of weight 4. The first version had:

- one qubit at a time (Baertschi and Eidenbenz, arXiv:1904.07358): 3,310, 2,213, 0. **This one still stands**;
- divide and conquer (after Aktar et al., arXiv:2112.12435): 2,618, 1,114, 2;
- the same, with the halves in parallel: 2,640, 765, 12;
- amplification (Brassard et al., arXiv:quant-ph/0005055) of a product state, with equal rotations merged through their Hamming weight (Gidney, arXiv:1709.06648): 1,730, 324, 13;
- the same without the merging: 3,200, 236, 13.

The improved construction gives:

- 425, 72, 11;
- 664, 514, 2;
- 950, 750, 1.

**Dicke(12,4)**, not in the first version. The improved circuits are 377, 69, 10 and 552, 430, 2 and 790, 626, 1. The older methods, in the order above, give 2,546, 1,727, 0; 2,234, 847, 2; 2,250, 685, 10; 1,422, 288, 12; and 2,872, 250, 12. Again only the first stands.

**Dicke(16,4).** The improved circuits are 680, 88, 19 and 801, 115, 16. They need 3.4e8 and 2.3e8 units of work, over the draft cap. The older ones, in the same order:

- 3,996, 2,639, 0;
- 2,694, 1,002, 2;
- 2,722, 618, 14;
- 2,212, 352, 18, now beaten on all three figures;
- 3,552, 234, 18, now beaten on all three figures.

No version with few ancillas was built for 16 qubits, so the first three stand for now.

**Weight 2 is different.** The improved circuits save T gates, but use one or two more ancillas than the older ones, so they beat none of them on all three figures:

- Dicke(16,2): 345, 42, 19 (1.2e8 units of work). The older ones are 1,985, 1,946, 0; 1,092, 408, 1; 1,098, 298, 14; 1,282, 206, 18; and 1,984, 130, 18.
- Dicke(14,2): 277, 35, 14. The older ones are 1,669, 1,636, 0; 1,170, 478, 1; 1,176, 382, 12; 920, 178, 13; and 1,880, 138, 13. The low-ancilla version is poor here, with 2,183, 1,658, 2.

So the clearest trade-off left among the Dicke states is at weight 2: divide and conquer at 1 ancilla against amplification at 14 or more.

**Dicke(14,7)** takes 223, 45, 11. The older methods were not run at that weight, because their search over orders is too slow.

**With measured AND**, every figure of the first version holds on average only:

- **Dicke, amplified and merged:** 1,310, 1,656 and 992 T gates for (14,4), (16,4) and (16,2). No bound on every record was found for them. The average contract needs a smaller margin than the first version charged, so all three pass it, and retuning the first gives 1,250.
- **Six-atom chain:** 11,985, 6,523, 32, with 1,982 measurements. The same applies.
- **The improved circuits do better.** Dicke(14,4) takes 237, 51, 12 and Dicke(14,2) 171, 24, 15, both within 1e-3 for every record. Dicke(16,2) takes 211, 31, 20, but on average only.

**Molecular weights, at 11 qubits: a trade-off, but between unequal builds.** The target holds the square roots of the 1,818 Pauli weights of a six-atom hydrogen chain, with the strings in alphabetical order.

- rotation tree (Grover and Rudolph, arXiv:quant-ph/0208112): 94,300, 93,842, 0;
- angles loaded from a lookup (after Low et al., arXiv:1812.00954): 33,017, 14,341, 21. It needs 1.8e8 units of work, over the draft cap, which the first version did not say;
- the same, two angles at a time: 19,913, 9,427, 32.

Clearing the angles of one level and loading those of the next can share one lookup. That gives 25,833, 11,687, 21 (1.51e8 units, still just over the cap) and 16,313, 8,075, 32. With measured AND the last is 10,185, 5,847, 32, on average only. So the lookup improved by 18% with one simple step, and the tree is the only method left without ancillas.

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

**On a Dicke state fitting was far off.** The first version gave this one 90-second fit. With ten minutes, a circuit grown the same way on Dicke(12,2) reached 113 rotations and still missed by 0.043, while divide and conquer is exact with 27. On Dicke(8,2), where 11 are enough, 59 rotations missed by 0.019, and 79 with three-qubit generators by 0.007. On Dicke(6,2) the fit did succeed, with 29 rotations against 11.

All of this is one way to fit, which adds one rotation at a time. A fit that starts from a circuit with the right symmetry was not tried. The fits to the Gaussian had one to two minutes each.

## Earlier work the first version missed

- **Joshi and Vasconcelos (arXiv:2601.10693)** prepare Dicke states by exact amplification of a product state, with the angle tuned so that a whole number of rounds lands on the target. That is the amplification of the first version.
- **Huang et al. (arXiv:2611.27640)** give exact circuits with O(n) one-qubit gates and CNOTs, depth O(log n) and no ancillas, also by amplification. They do not count T gates, and this was not built. It is the obvious rival to the one circuit without ancillas that still stands.
- **Kwan (arXiv:2611.17623)** shows that an exact Dicke state costs at least n - 1 T states, or n - 2 at half filling. For Dicke(14,4) that is 13, against the 425 here for an approximate one. Measuring the weight of a uniform state instead takes 11 Toffoli gates at 14 qubits, but gives weight 4 only 6% of the time.
- **Berry et al. (arXiv:2209.13581)** prepare Dicke states entangled with garbage, by comparisons. Their formula gives about 90 Toffoli gates for Dicke(16,4), before allowing for failures. The contract here refuses such a state.

## Limits

- **Most circuits are quick builds of a published idea**, not their authors' code. Only the amplification has had a second round of work, and the other methods might gain as much from one.
- **The molecular case rests on the order of the terms.** Sorting them, or grouping equal weights (201 distinct values here), changes the problem. A task has to pin the order, or allow any.
- **Lookups are held back by the caps.** Low et al. and Gosset et al. (arXiv:2411.04790) trade many more ancillas for fewer T gates than 63 qubits allow.
- **Polynomial and QSVT methods were not built** (such as McArdle et al., arXiv:2210.14892), and neither was alias sampling. Nothing here says how they would rank.
- **Only epsilon = 1e-3 was tried.**

## Recommendation

- **Do not open a track yet.** Nothing here shows a contest between methods at a size that matters.
- **Leave out Gaussians and other smooth profiles** in any case.
- **If the question comes back, settle measured AND first.** The two contracts accept very different circuits.
- **The sparse check is the real cost.** It would be new trusted code. The gap found here shows that it needs its own review.

## What would make a retry worthwhile

- **Two well-built methods that still compete on several (n, k)**, on T-count, T-depth and ancillas, at a size that matters. Dicke states of weight 2 are the place to look: a divide and conquer built with the same care, against amplification with few ancillas. So is an ancilla-free circuit after Huang et al. at weight 4.
- **A contract that admits alias sampling**, with the garbage allowed and accounted for.
- **For 18 to 20 qubits:** a faster check, or targets that stay sparse. Dicke circuits built by divide and conquer take under 2 s to check at 16 qubits, and a target given as a list of nonzero amplitudes would let the same check go well past 20. That was not tried.
