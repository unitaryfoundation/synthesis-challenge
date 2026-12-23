---
title: "v0.3 block encodings: SELECT with basis rotations checks exactly at 581 qubits, and still loses to Pauli strings at 8 orbitals"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/189 asks whether a block encoding whose SELECT applies basis rotations can be verified past 12 qubits, and whether that opens a scored track. `fieldnotes/2026-12-22-v02-block-encoding-contract.md` had left it as the main open problem. The verifier is `spikes/select_rotations.py`, the circuits and measurements are `spikes/double_factorization.py`, and the tests are `tests/test_select_rotations.py`.

**Verdict: go on verification, no-go on a scored track now.** The check works at every size tried, but on those sizes the easy encoding still wins.

## The method in the issue is not enough

The issue proposes to check each small rotation block densely against its ideal and to add the errors up into d_S. Three things are wrong with that:

- **It checks SELECT against a declared SELECT.** Nothing shows that the declared angles and coefficients encode A. Past the dense limit, that needs the same algebra as the method below, so the declaration buys nothing.
- **It is loose.** On H4 with hard-coded words, the declared-angle sum is 2.4e-3 for the words alone, where the method below certifies the whole circuit at 7.9e-4. At epsilon = 1e-3 one refuses the circuit and the other passes it.
- **It is built for hard-coded rotations.** Those cost 8 times the T gates of loaded ones here (36,424 against 4,412 on H4), so it would check well only what nobody should use.

It does have one advantage, generality: a dense block need not be a free-fermion rotation. The method below refuses anything else inside a basis rotation.

## The bound

Take the file as Hadamards on the m block qubits, a middle part M, and Hadamards again. Suppose that for every label j of the block register, and clean work qubits, M applies some V_j to the system and returns the work qubits to 0, on every measurement branch. Then the block is B = 2^-m sum_j V_j. If G_j is an operator the verifier derives with ||V_j - G_j|| <= d_j, then

- ||alpha B - A|| <= ||alpha 2^-m sum_j G_j - A|| + alpha 2^-m sum_j d_j.

**Proof sketch.** The first Hadamards make the uniform sum over j, the last ones have overlap 2^(-m/2) with every label, and the triangle inequality does the rest. There is no split into PREPARE, SELECT and an adjoint, so the 2 d_P + d_S of the earlier note does not appear. Alias sampling fits because it is Hadamards followed by a classical circuit.

How each V_j is derived:

- **Labels, coins, tables, work qubits:** every such bit is an exact function of the label, tracked over all 2^m labels. Measured erasure must leave no phase at all, not even a constant one, because a block encoding has no free global phase.
- **Loaded angles:** an adder into a phase gradient register is a classical circuit. Its truth table is run over every register value, both values of its system qubit and every angle that occurs. If it adds s, it is exactly a phase on the ideal gradient state, so d_j does not grow with the number of rotations.
- **Hard-coded words:** the 2x2 matrix is computed for every control value that occurs. The verifier takes the nearest diagonal rotation, and the distance goes into d_j. The angle error of the word is not lost: it stays in G_j.
- **Whole basis rotations:** each rotation is about a product of two Majorana operators, so it acts on the 2n Majorana operators as a 2n x 2n matrix (Jozsa and Miyake, arXiv:0804.4050, theorem 3). A number operator becomes a polynomial of degree 2 and a pair of them degree 4. The weighted sum over labels is compared with A coefficient by coefficient. A wrong angle, a wrong coefficient and a truncated factorization all show up there.
- **The gradient state itself:** if its preparation and its inverse miss the ideal by sines s_in and s_out, the block moves by |1 - overlap| + s_in s_out, which is of second order, and the leakage is at most s_in + s_out. M keeps the ideal state and its complement apart.

**Worst case or average.** The earlier note takes d_S as the largest error over index values. That is right when the circuit keeps the index exactly, since the branches are then orthogonal. Here the index is tracked exactly, so this holds, and the block only sees the average over the prepared distribution. On H4 with words that is 6.3e-4 against 1.7e-3 for the worst label. A PREPARE made of synthesised rotations is not covered: it would need the earlier bound.

**Rounding.** Tables, truth tables, loaded angles and probabilities are integers. The matrices and the final sum are doubles, with an allowance that counts operations generously and came to at most 2e-9 here. It is an estimate, not a proven rounding bound. Up to 10 system qubits the operator error is a spectral norm. Beyond that it is the sum of the Pauli coefficients, which was 3 to 5 times larger on H4.

## Trust

The entrant declares alpha, the register roles, and two kinds of marker: where a rotation block starts and ends, and which part touches the system. No angle, ideal or factorization is declared. What a marked part does is recomputed from its gates, so a wrong marker leads to a refusal or a looser bound. T gates are counted over the whole file, markers or not.

Refused in the tests, on H4 circuits of about 170 qubits or on a 12-qubit case:

- a wrong angle in the table, one bit of a loaded angle, one wrong T gate in a word;
- a rotation controlled by an index bit instead of its flag;
- a work qubit left dirty, and a carry that is dirty before the marked part and cleaned after it;
- a block that touches a second system qubit, changes its control, or writes on the index;
- markers that are moved, removed, nested or empty, and T gates or system gates outside them;
- an axis that is not a pair of Majorana operators;
- a missing gate in the gradient state, or a gradient register that is never cleared;
- alpha declared 1% too large or too small.

Three attacks are aimed at this method in particular:

- **A turn by 2 pi is -1, and the 2n x 2n matrix cannot see it.** Rotations left at the end are therefore cancelled as angles modulo 4 pi, never judged by the matrix.
- **Clifford gates that return every Pauli but leave a phase,** such as (SH)^3. The phase is computed.
- **A measurement fixup that leaves the same phase on every label.** The lookup check in `spikes/erasure.py` allows this as a global sign. Here it is refused.

240 random defects in the small circuits were also compared with simulation. No accepted circuit had an error or a leakage above its bound.

## Outcome

**Against simulation.** With loaded angles at 12 qubits, the dense error is 5e-15 and the bound 7e-13. With words the bound is 1.0 to 5.0 times the dense error. Circuits of about 30 qubits with alias sampling, lookups and measurements were followed amplitude by amplitude, and gave the derived operator.

**H4** is the committed Hamiltonian without its identity term, factorized with numpy into 11 bases, at epsilon = 1e-3. The integrals read off the committed data rebuild its 184 strings to 1e-12. Each kind was tuned over a small grid of precisions. T gates are for one use of the encoding, counted from the circuits. The gradient state is left out, since one copy serves every use: it costs 1,058 T gates.

- **Pauli strings:** 146 qubits, alpha 7.145, 1,332 T gates, bound 5.7e-4, checked in 0.1 s.
- **Rotations, loaded angles:** 182 qubits, alpha 7.292, 4,412 T gates, bound 9.3e-4, 0.4 s.
- **Rotations, words:** 157 qubits, alpha 7.292, 36,424 T gates, bound 7.9e-4, 1.0 s.

**Larger hydrogen chains**, STO-3G at 1 angstrom in orthogonalised atomic orbitals, at epsilon = 1e-2. The integrals come from closed formulas. For four atoms they reproduce the spectrum of the committed H4.

- **H6 (12 system qubits), Pauli strings:** 315 qubits, alpha 10.74, 4,776 T gates, checked in 3 s.
- **H6, loaded angles:** 487 qubits, alpha 15.88, 12,504 T gates, 11 s.
- **H8 (16 system qubits), Pauli strings:** 686 qubits, alpha 16.24, 9,748 T gates, 37 s.
- **H8, loaded angles:** 581 qubits, alpha 27.41, 19,868 T gates, 25 s.

Times are processor seconds on a busy laptop, not the pinned runner. They cover the check, not building the circuit.

**PREPARE no longer dominates.** With alias sampling, PREPARE and its inverse together cost 744 T gates on H4 with Pauli strings, where one PREPARE by rotation synthesis took 10,870. Its share of one use:

- Pauli strings: 56% on H4, 51% on H6, 52% on H8. The rest is the lookup in SELECT.
- Loaded angles: 26%, 28% and 18%. The adders take 57%, 54% and 68%.
- Words: 3%.

**The rotated encoding loses on alpha x T,** the figure the contract would rank, by 3.4 times on H4, 3.9 on H6 and 3.4 on H8. These circuits are baselines, not the best published ones:

- The published reflection lowers alpha to 4.77, 9.73 and 16.15 by the formula of von Burg et al. (arXiv:2007.14460), but uses SELECT twice. With these circuits that comes to about the same alpha x T, by estimate.
- Rotating one orbital at a time instead of the whole basis needs fewer adders and larger lookups. It was not built.

Together they could close part of the gap, not visibly all of it at these sizes.

## Does the 100-qubit track make this unnecessary?

https://github.com/unitaryfoundation/synthesis-challenge/pull/191, still open, checks product formulas at 100 qubits by a commutator bound. It removes one reason given in the issue, that nothing goes past the dense limit. It does not answer the same question:

- It bounds a formula with one word per rotation, where the bound can be far above the error. Here the input is the gate list, and nearly all of the bound is the true operator error.
- It covers one method. Lookups, alias sampling, measurement and alpha have no place in it.

The two would meet on evolution. As a rough estimate, not a circuit: evolving H4 for t = 0.62 needs about 20 uses of an encoding with alpha 7.1, by the Jacobi-Anger series and generalized signal processing (Motlagh and Wiebe, arXiv:2308.01501), so near 28,000 T gates. The best H4 entry in the repository on this date, `submissions/h4-chain-8q-fitted-angles-word-choice/`, has 27,298, with no measurement and 8 qubits. So there is no case for block encodings at this size from evolution either.

## Limits

- **The reflection inside a square is not covered.** It puts Hadamards on an index register in the middle of the circuit. The block of such a square is a product of averages, avg(V2 V1) - 2 avg(V2) avg(V1), which the same polynomials can hold. That rule was derived, not implemented or tested.
- **Tensor hypercontraction was not tried.** Its orbitals are not orthogonal, but each term is again a pair of rotated number operators, so the same algebra should apply.
- **Free fermions only,** under Jordan-Wigner, with at most four Majorana operators inside a rotation.
- **The number of labels is the wall.** Index and coin bits are enumerated, up to 2^24 here. A larger alias table needs the comparison checked by its structure.
- **T-depth was not measured,** although the contract ranks it.
- **Borrowed work qubits** stay out, as in the contract.

## Verdict and what would change it

**Verification: go.** The reopening condition of https://github.com/unitaryfoundation/synthesis-challenge/issues/92 is met for double factorization without the reflection.

**A scored v0.3 track: no-go for now.** On every Hamiltonian tried, an entrant should submit Pauli strings with a published lookup. `fieldnotes/2026-12-23-v02-lookup-pilot.md` found no room to improve that lookup, and it makes up most of the cost. The board would reward the method that large estimates do not use, which is the reason the track was held back before.

These would change it:

- a pinned Hamiltonian where a rotated baseline beats Pauli strings on alpha x T, built and checked, not estimated. That probably needs the reflection rule, one-orbital rotations and more orbitals;
- a pilot, like the lookup one, that shows room between the published circuit and a better one. The choice of factorization is the likely place: alpha depends on it, and nothing here optimised it;
- measured AND and measured erasure in the trusted verifier, which every circuit above needs;
- two additions to the contract: whether the identity term counts, and that a gradient state shared by all uses is reported apart from the cost per use.
