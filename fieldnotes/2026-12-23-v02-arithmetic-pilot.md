---
title: "Arithmetic pilot: 1/sqrt(x) at 16 bits passes all four criteria; bare multiplication does not"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/205 proposes a quantum-arithmetic track. Before it opens, a pilot has to show four things for each primitive:

- at least two distinct published methods each hold a point on the Pareto frontier;
- a modest, time-limited effort beats the best published circuit by at least 5% on some axis, and is not just a parameter sweep of it;
- a plain lookup table does not win at the pinned width;
- the worst circuit allowed under the proposed caps verifies within the suite's time budget.

The lookup board of https://github.com/unitaryfoundation/synthesis-challenge/issues/55 failed the same kind of pilot, because nothing beat the published circuit (`fieldnotes/2026-12-23-v02-lookup-pilot.md`). The code is `spikes/arith_pilot.py` and the tests are `tests/test_arith_pilot.py`. Cryptographic arithmetic is out of scope.

## The check

**Gate set.** Four operations:

- `X`;
- `CNOT`;
- `AND`, Gidney's 4-T AND (arXiv:1709.06648), whose target must be 0 on every input;
- `AND_UNC`, measured uncomputation, whose target must equal the AND of its controls on every input and then becomes 0.

**Method.** One Python integer per qubit, whose bit j is the qubit's value on input j, runs the circuit on every input at once. The circuit is accepted when three things hold on every input, inside the domain or not:

- every input qubit ends as it started;
- every output lies within the tolerance (this one only on the domain);
- every other qubit ends at 0.

**Why bits are enough.** X and CNOT permute basis states. On a clean target, AND gives |a, b, ab> exactly. AND_UNC on a target holding f gives outcome m with the factor (-1)^(m f) (-1)^(m ab), which is 1 when f = ab, and the check demands f = ab on every input. So the circuit maps |x>|0> to |x>|y(x)>|0> with no phase, and by linearity it does so on superpositions too. The output is a deterministic function of x by construction.

The tests confirm this against the Clifford+T expansion in `spikes/extsim.py`. On every input of a 2-bit multiplier, the statevector has amplitude 1 on the expected basis state. The statevector and the bit check refuse the same invalid AND_UNC.

**What the tests refuse:** a wrong output, a dirty ancilla, an AND onto a dirty target, an invalid AND_UNC, a changed input and malformed ops.

**Speed.** About 100,000 ops per second over all 2^16 inputs on this machine, which is shared with other sessions.

**Ranked figures:** ANDs, AND depth and ancillas. AND depth follows the rule of `spikes/lookup_pilot.py`: an AND puts its three qubits one layer past the latest of them, and a CNOT or AND_UNC brings its qubits to the latest of theirs. A control shared by many ANDs therefore serialises them, and the SelectSwap circuits fan their controls out into copies to avoid it.

**Undoing work.** Garbage is undone by running the computation backwards, with AND and AND_UNC exchanged. That costs one AND for every AND_UNC of the forward pass. So any local clean-up inside a computation that is later undone is paid for twice. This makes the space-time trade of Bennett (SIAM J. Comput. 18(4), 1989) an axis of its own.

## What the gate set leaves out, and whether that biases the comparison

**Register-wide erasure is left out.** The gate set has no measurement of a whole register followed by a phase fixup, the erasure of Berry et al. (arXiv:1902.02134, appendix C) that `spikes/erasure.py` checks. A lookup with that erasure needs 2,284 ANDs at this width, with AND depth 2,219 and 1,144 ancillas; that circuit passes `erasure.check`. The best lookup without it needs 3,550 ANDs (SelectSwap, 2,047 ancillas).

**Dirty ancillas are left out.** Lookups that borrow dirty qubits are excluded too, since every ancilla must start at 0.

**The bias.** Both exclusions bias the comparison against lookups. For arithmetic, the measured erasure would need the phase of every garbage bit as a function of x, which is a computation of its own. The bias does not change any verdict below: the best arithmetic circuits need 339 to 683 ANDs, at most 30% of the erased lookup's 2,284.

## Primitive 1: 1/sqrt(x) at 16 bits

**The task.**

- **Input:** X on qubits 0 to 15, bit i on qubit i, with x = X / 2^14.
- **Domain:** 2^14 < X < 2^16, so 1 < x < 4. At x = 1 the exact value 1 does not fit in 16 fractional bits, so that point is left out.
- **Output:** Y on qubits 16 to 31, accepted when |Y - 2^23 / sqrt(X)| <= 1, that is |y - 1/sqrt(x)| <= 2^-16 with y = Y / 2^16. Any Y within that is accepted.

Every circuit first complements X with X gates. Within a segment of the complement, every polynomial for 1/sqrt then has nonnegative coefficients, so all arithmetic is unsigned.

**Methods built and checked:**

- **plain lookup:** unary iteration (Babbush et al., arXiv:1805.03662), and SelectSwap (Low, Kliuchnikov, Schaeffer, arXiv:1812.00954) with 2^3 to 2^7 words per block;
- **Newton iteration:** y <- y + y (1 - x y^2) / 2, used by Häner, Roetteler and Svore (arXiv:1805.12445, appendix C), Jones et al. (arXiv:1204.0567, appendix B) and Bhaskar et al. (arXiv:1511.08253). We built their version, a guess per octave and four steps at one fixed width (three steps miss without their tuned constant), and one step from tables of 384 to 1,536 guesses;
- **piecewise polynomial**, from Häner et al. (section IV), and its degree-1 case, **table plus linear interpolation:** coefficients loaded by unary iteration on dyadic segments, Horner's rule with truncated schoolbook or tree multiplications, and everything undone after the copy. Degrees 1 to 3, uniform or adaptive segments, local clean-up or none.

Every fit was checked exhaustively. The constant term of each segment, and the bias of the Newton circuits, are set so that the truncated arithmetic lands inside the tolerance.

**The frontier (ANDs, AND depth, ancillas), every point checked over all 2^16 inputs:**

- 339, 103, 529: degree 1, 137 adaptive segments, tree multiplier, no local clean-up;
- 409, 99, 581: degree 2, 96 uniform segments, tree, no clean-up;
- 434, 75, 565: degree 2, 48 uniform segments, tree, no clean-up;
- 495, 68, 613: degree 2, 28 adaptive segments, tree, no clean-up;
- 510, 348, 242: degree 1, 137 adaptive segments, tree, clean-up;
- 543, 230, 429: degree 2, 48 uniform segments, tree, clean-up;
- 580, 66, 701: degree 2, 23 adaptive segments, tree, no clean-up;
- 683, 593, 79: degree 1, 137 adaptive segments, schoolbook, clean-up;
- 751, 675, 75, then 1,061, 998, 71, then 1,777, 1,726, 67: degree 1 with more and smaller segments;
- 49,151, 49,151, 15: the plain lookup by unary iteration.

`spikes/arith_pilot.py rsqrt` prints the full list, with the points in between.

**Off the frontier:**

- **Newton:** Häner et al.'s version needs 12,545 ANDs, AND depth 9,954 and 553 ancillas. The best one-step version needs 1,590 ANDs with 2,445 ancillas, or 3,170 with 119. Both are dominated by about four times.
- **Degree 3:** the best is 624 ANDs, AND depth 84, 763 ancillas, dominated by degree 2.
- **SelectSwap:** 3,550 ANDs at best.

**What the published circuits cost.** Häner et al.'s appendix B gives a Toffoli count for their piecewise polynomial, for computing only. It finds the interval with one comparator per interval, at 4Mn Toffoli gates. We placed their interval borders by their rule, the largest interval a degree-d fit can cover, found by binary search, and needed M = 103, 17 and 6 intervals for degrees 1, 2 and 3. At n = 16 and with the p terms of their formula left out (each is nonnegative), the counts are at least 11,151, 2,782 and 1,845 Toffoli gates. Their Newton count at n = 20 with four steps is 14,212. Undoing the computation would roughly double each figure. These are lower bounds read from their formulas: we did not rebuild their comparator circuit.

**Criterion 1, two published methods on the frontier: pass, narrowly.**

- Piecewise polynomials of degree 2 and table plus linear interpolation (degree 1) both hold several points, and the plain lookup holds the 15-ancilla corner.
- Degree 1 is the same construction as degree 2 with one parameter changed. Counted that way, the frontier holds one arithmetic method and the lookup.
- Newton, the other published family, is dominated everywhere.

**Criterion 2, a modest effort beats the best published circuit by 5%: pass on AND count, not on qubits.**

- **Against the formulas:** at the low-ancilla end, 683 ANDs including the undo, against at least 1,845 Toffoli gates for computing alone. That is 2.7 times fewer, and 5.4 times fewer at 339 ANDs with more ancillas.
- **Against our rebuild of their Newton:** 18 times fewer ANDs.
- **Where the gain comes from:** coefficients loaded by unary iteration on dyadic segments, in place of comparators, and adders whose carries are cleared by measurement. Neither is a parameter of the published method.
- **Within the time box:** adaptive dyadic segments, tree multipliers and keeping garbage each moved our own frontier by 5% or more. For example, adaptive segments took degree 1 from 1,061 to 683 ANDs and AND depth from 998 to 593, for 8 more ancillas.
- **Not a strict domination:** by their formula Häner et al. use fewer qubits, (d + 1) n + ceil(log2 M) + 1, which is 40 to 68 at n = 16. Our circuits use at least 99 qubits including the 32 of input and output. None of our points beats theirs on every axis at once.

**Criterion 3, the plain lookup does not win: pass.**

- **Fewest ANDs:** unary iteration needs 49,151 ANDs and SelectSwap at least 3,550. Even the measured-erasure lookup outside the gate set needs 2,284. The arithmetic circuits need 339 to 683.
- **Fewest ancillas:** the lookup's 15 are the one corner it keeps.

**Criterion 4, the worst circuit under the caps verifies in time: pass, locally.**

- **Proposed caps:** at most 1,000,000 ops and 8,192 qubits.
- **Timings here:** a passing circuit of 1,000,000 ops on 4,096 qubits checks in 9.5 s, and one of 2,000,000 ops in 23 s, against a 60 s budget per task. Memory is 8 KiB per qubit.
- **Largest circuits:** the largest checked here, the SelectSwap lookups, have about 820,000 ops and check in 9 to 14 s.
- **Caveat:** these timings are indicative only. The caps must be calibrated on the pinned runner, as `CONTRIBUTING.md` describes.

## Primitive 2: multiplication and squaring at 8, 10 and 12 bits

**Methods.** Exact 2n-bit products, out of place:

- schoolbook, one controlled addition per bit with Gidney's adder, in the add-and-shift form of Muñoz-Coreas and Thapliyal (arXiv:1706.05113);
- a column-compression (Wallace) tree, undone after the copy;
- one level of Karatsuba (Gidney, arXiv:1904.07356; Parent, Roetteler, Mosca, arXiv:1706.03419);
- for squaring, also lookups.

**Multiplication frontier (ANDs, AND depth, ancillas):**

- 8 bits: schoolbook 120, 64, 16; Wallace 136, 36, 146. Karatsuba needs 238 ANDs, dominated.
- 10 bits: schoolbook 190, 100, 20; Wallace 210, 44, 222.
- 12 bits: schoolbook 276, 144, 24; Wallace 300, 53, 314.

**Squaring frontier:**

- 8 bits: 62, 57, 16 for schoolbook rows with the diagonal folded in and each adder cut to the bits that can carry; Wallace 73, 37, 83; plain schoolbook squaring 77, 56, 20; lookup 254, 254, 7. Multiplying by a copy, with the schoolbook circuit above, needs 120 ANDs.
- 12 bits: the folded rows need 142 ANDs, against 187 for plain schoolbook squaring and 276 for a product by a copy.

**Criterion 1: pass.** Schoolbook and the Wallace tree each hold a point at every width. Wallace's method is classical (IEEE Trans. Electronic Computers EC-13, 1964), and the adaptation here is ours.

**Criterion 2: fail for multiplication.**

- Nothing tried beats schoolbook on ANDs or ancillas, or Wallace on depth, by 5% without losing on another axis.
- Karatsuba gains only above these widths, and here the undo of its sub-products doubles them.
- We tried the other widths, 10 and 12 bits, and they fail the same way.
- For squaring, the folded rows need 19% to 24% fewer ANDs than plain schoolbook squaring, with fewer ancillas and one more layer of depth. But we found no published quantum squaring circuit to compare with, only the product by a copy, which needs about twice as many ANDs. So that gain is measured against our own baseline.

**Criterion 3: pass.** A lookup of an 8-bit product has 65,536 entries. For squaring, the lookup keeps only the corner with the fewest ancillas.

**Criterion 4: pass at 8 bits, marginal at 12.**

- **8 bits:** a product of two 8-bit numbers has 2^16 inputs, as for 1/sqrt.
- **12 bits:** two 12-bit numbers have 2^24 inputs, 2 MiB per qubit. There, 20,000 ops on 400 qubits took 48 s here. The 12-bit circuits above have about 1,300 to 2,600 ops and check in 7 to 9 s, but a cap with room for entries would sit at the edge of the budget.

## Verdict

- **1/sqrt(x) at 16 bits: all four criteria pass.** Criterion 1 passes narrowly, and criterion 2 passes on AND count against published formulas, not against a rebuilt circuit.
- **Multiplication at 8 to 12 bits: no-go.** Criterion 2 fails, and at 12 bits criterion 4 is marginal.

Whether the track opens is the maintainer's decision.

## Limits

- **Literature.** Only the papers cited here were read, and only Häner et al. gives counts for this function. Work after 2018 that loads coefficients by lookup for function evaluation may exist; if it does, it is the baseline for criterion 2, which must then be judged again.
- **Formulas, not circuits.** The published counts come from formulas at assumed widths (n = 16, p = 0), not from rebuilt circuits.
- **One pinning.** Only one domain and one tolerance were tried for 1/sqrt(x), with x = 1 left out of the domain.
- **Newton.** Our Newton circuits keep one width for every step, as Häner et al.'s counts do. Widths that grow with each step, which they recommend, were not tried, and nor was signed arithmetic.
- **Multiplier ancillas.** The schoolbook multiplier holds a row of partial products for each addition. A controlled adder without them would move its ancilla figure.
- **Depth rule.** AND depth follows the lookup pilot's rule, under which unary iteration is serial.
- **Timings** are from a machine shared with other sessions, not the pinned runner.
- **A small waste the tests found:** at small widths the schoolbook adder can spend an AND on a carry that is never set.

## Proposal, if the maintainer opens the track

**Task.** The 1/sqrt(x) task exactly as pinned above, one task to start:

- input on qubits 0 to 15, output on 16 to 31, every other qubit an ancilla that must return to 0 on all 2^16 inputs;
- the four-operation gate set;
- the circuit as a list of ops in the plain-text style of today's circuits.

**Ranking.** ANDs, then AND depth by the rule above, then ancillas.

**Caps.** At most 1,000,000 ops and 8,192 qubits, to be calibrated on the pinned runner.

**Baselines.** The published methods as rebuilt here:

- unary iteration;
- SelectSwap with 64 words per block;
- Häner et al.'s Newton;
- the degree-2 piecewise polynomial with 96 uniform segments, schoolbook multipliers and local clean-up (833 ANDs, AND depth 698, 99 ancillas).

The better points found here would be entries, not baselines.

**Trusted code.**

- **The check:** about 60 lines of numpy and integers, the `index_bits`, `unpack`, `run_bits` and `check` of `spikes/arith_pilot.py`;
- **the depth rule:** about 20 lines;
- **parser, caps and receipt:** about 100 lines;
- in all about 200 lines, plus tests like those in `tests/test_arith_pilot.py`, and no new dependency.

**Scope wording for the README:** "The arithmetic track ranks reversible circuits that compute a fixed-point function of a basis-state input into a clean output register, over X, CNOT, AND and measured AND uncomputation, checked exhaustively on every input. Its tasks come from the arithmetic inside simulation and other scientific algorithms. Cryptographic arithmetic, such as modular exponentiation or elliptic-curve arithmetic, is out of scope."

**Not proposed:** a bare multiplication task, which fails criterion 2. Squaring could be piloted again once a published quantum squaring circuit is found to compare with.
