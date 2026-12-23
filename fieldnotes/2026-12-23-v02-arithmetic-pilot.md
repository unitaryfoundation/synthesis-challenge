---
title: "Arithmetic pilot: no-go. Against the published circuits, 1/sqrt(x) misses criterion 2 narrowly and multiplication misses it outright"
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

**Revised after a literature check.** A first version of this note compared 1/sqrt(x) only with Häner, Roetteler and Svore (arXiv:1805.12445) and passed it. Later papers already publish most of the construction that beat them, so criterion 2 is now judged against the strongest published circuit rebuilt in the pilot's gate set, and it fails. The section "Later work" below says what is published, and the verdicts changed accordingly.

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
- **piecewise polynomial**, from Häner et al. (section IV), and its degree-1 case, **table plus linear interpolation** (Sanders et al., below): coefficients loaded by unary iteration on dyadic segments, Horner's rule with truncated schoolbook or tree multiplications, and everything undone after the copy. Degrees 1 to 3, uniform or adaptive segments, and local clean-up everywhere, in the lookup only, in the arithmetic only, or nowhere.

Every fit was checked exhaustively. The constant term of each segment, and the bias of the Newton circuits, are set so that the truncated arithmetic lands inside the tolerance.

**The frontier over all circuits (ANDs, AND depth, ancillas), a selection, every point checked over all 2^16 inputs:**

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

`spikes/arith_pilot.py rsqrt` prints the full list, with the points in between, the published frontier on its own, and the margin test of criterion 2.

**Off the frontier:**

- **Newton:** Häner et al.'s version needs 12,545 ANDs, AND depth 9,954 and 553 ancillas. The best one-step version needs 1,590 ANDs with 2,445 ancillas, or 3,170 with 119. Both are dominated by about four times.
- **Degree 3:** the best is 624 ANDs, AND depth 84, 763 ancillas, dominated by degree 2.
- **SelectSwap:** 3,550 ANDs at best.

**What the published circuits cost.** Häner et al.'s appendix B gives a Toffoli count for their piecewise polynomial, for computing only. It finds the interval with one comparator per interval, at 4Mn Toffoli gates, and loads coefficients with multi-controlled NOTs. We placed their interval borders by their rule, the largest interval a degree-d fit can cover, found by binary search, and needed M = 103, 17 and 6 intervals for degrees 1, 2 and 3. At n = 16 and with the p terms of their formula left out (each is nonnegative), the counts are at least 11,151, 2,782 and 1,845 Toffoli gates. Their Newton count at n = 20 with four steps is 14,212. These are lower bounds read from their formulas: we did not rebuild their comparator circuit, because later work below beats it.

## Later work, and what of this construction is already published

The papers below were read in full at the sections cited. Each was confirmed on its arXiv abstract page.

- **Sanders et al.**, arXiv:2007.07391, "Compilation of fault-tolerant quantum heuristics for combinatorial optimization" (section II E, figures 3 and 4, equations 91 to 98, appendix D). It evaluates functions by linear interpolation, with slope and intercept loaded by a QROM on regions that ignore low bits. The regions are power-of-two blocks addressed by the leading bits, of sizes that may differ across the domain (figure 3b). The product is a truncated schoolbook multiplication with Gidney's adders, and compute and uncompute are charged as twice the compute cost. It is evaluated only at low accuracy, and its counts carry O-terms, so we quote no number from it.
- **Liu et al.**, arXiv:2612.11020 (section III B). Cubic splines on uniform cells from the leading bits, with coefficients loaded by a QROM and Horner's rule. The loaded words are erased by measurement, which this gate set excludes.
- **Ahammad et al.**, arXiv:2612.14542 (sections 3 to 5). The same gate model as here: Gidney's AND, measured uncomputation and Gidney's adders. A piecewise-linear baseline after Sanders, with SelectSwap-loaded coefficients on octaves split by the next bits, and a variant that multiplexes shifted copies of the input in place of the multiplication. Both reset registers by measurement with CZ fixups, which this gate set excludes. Their counts are at 2^-12 or coarser: for example 145 to 290 Toffoli gates for 1/x at about 3 to 7 x 10^-3, not comparable with 2^-16.
- **Adaptive dyadic segments:** a segment split in two until its fit holds, so that each segment is one bit prefix, appears in Sun et al., arXiv:2409.04587 (appendix B), and Araki, Stokes and Veerapaneni, arXiv:2212.04942 (sections 2 and 3), both for phase oracles. Häner et al. adapt their intervals too, with free endpoints.
- **Keeping all garbage until one uncompute** is Bennett's original construction (IBM J. Res. Dev. 17(6), 1973), and the trade between kept registers and recomputation is the pebbling that Häner et al. discuss (section III, table 1).

So, piece by piece:

- **coefficients loaded by lookup per segment:** published (Sanders et al., Liu et al., Ahammad et al.);
- **dyadic segments by the leading bits, of different sizes:** published (Sanders et al.); found by bisection for phase oracles (Sun et al., Araki et al.);
- **degree above 1 with lookup-loaded coefficients:** published (Liu et al.);
- **measured uncomputation of carries:** published (Gidney, arXiv:1709.06648) and used for function evaluation by Sanders et al. and Ahammad et al.;
- **kept garbage, and partial keeping:** published, as Bennett's construction and as pebbling;
- **tree multipliers in fixed-point function evaluation:** not found. Wallace's multiplier is classical (IEEE Trans. Electronic Computers EC-13, 1964), and quantum integer versions exist, but we found none used to evaluate a function.

**The strongest published circuit, rebuilt in the gate set.** Everything except the tree multipliers is therefore published. Built with schoolbook multipliers, with any degree, any dyadic segments, and each pebbling choice (all garbage kept, only the lookup's, only the arithmetic's, or none), the published frontier is (ANDs, AND depth, ancillas):

- 345, 105, 525: degree 1, 137 adaptive segments, all garbage kept;
- 421, 103, 578 and 447, 81, 561: degree 2, 96 and 48 uniform segments, all kept;
- 481, 303, 253: degree 1, 137 adaptive segments, arithmetic garbage kept;
- 494, 147, 467 and 516, 240, 388: degree 2, arithmetic garbage kept;
- 509, 74, 608: degree 2, 28 adaptive segments, all kept;
- 579, 430, 221: degree 1, 201 adaptive segments, arithmetic garbage kept;
- 683, 593, 79 and 751, 675, 75: degree 1, adaptive segments, everything cleaned locally. This is Sanders et al.'s construction at this accuracy;
- 1,061, 998, 71 and 1,777, 1,726, 67: degree 1 with more and smaller segments;
- 49,151, 49,151, 15: the plain lookup.

Every point was checked over all 2^16 inputs. With the measured erasure of the loaded coefficients that Liu et al. and Ahammad et al. use, outside this gate set, the undo of the coefficient lookup would cost about 2 sqrt(M) ANDs in place of M; for the 683-AND point that is roughly 570 ANDs. That figure is an estimate; it was not built.

**Criterion 1, two published methods on the frontier: pass, narrowly, unchanged.**

- Degree-1 interpolation (Sanders et al.) and degree-2 polynomials (Liu et al.'s construction at degree 2) both hold several points, and the plain lookup holds the 15-ancilla corner.
- Degree 1 and degree 2 are one construction with one parameter changed. Counted that way, the frontier holds one arithmetic method and the lookup.
- Newton is dominated everywhere. The later papers offer no other method that we could rebuild at this accuracy: Ahammad et al.'s multiplexed slopes rely on measured resets, which this gate set excludes, and were not built.

**Criterion 2, a modest effort beats the best published circuit by 5%: fail, narrowly.**

- **The test.** In `spikes/arith_pilot.py`, a new point counts only if no published point comes within 5% of it on every axis at once.
- **What passes that test.** Of all the tree-multiplier circuits, three pass it, all degree 2 with all garbage kept:
  - 434, 75, 565 against the published 447, 81, 561: 3% fewer ANDs, 7% less depth, 0.7% more ancillas;
  - 495, 68, 613 against 509, 74, 608: 3% fewer ANDs, 8% less depth, 0.8% more ancillas;
  - 580, 66, 701: the lowest depth found, 11% below the published 74, for more ANDs and 15% more ancillas.
- **Why we count it a fail.** None of the three beats a published point on every axis; each wins on depth alone. Each is the published circuit with its multiplier changed to another published one. The lookup pilot ruled that changing a setting of the published circuit, there to trade space and count for depth, is moving along the frontier, not past it. By the same standard these three do not clear the bar.
- **Everything else.** The other tree points, such as 510, 348, 242, are within 5% of a published point once the published pebbling choices are included: here 481, 303, 253.
- **The first version's passing argument rested on two things.** One was the lookup-loaded coefficients, which Sanders et al. publish. The other was the dyadic segments, which Sanders et al. and the phase-oracle papers publish. Neither is the pilot's own.

**Criterion 3, the plain lookup does not win: pass, unchanged.**

- **Fewest ANDs:** unary iteration needs 49,151 ANDs and SelectSwap at least 3,550. Even the measured-erasure lookup outside the gate set needs 2,284. The arithmetic circuits need 339 to 683.
- **Fewest ancillas:** the lookup's 15 are the one corner it keeps.

**Criterion 4, the worst circuit under the caps verifies in time: pass, locally, unchanged.**

- **Proposed caps:** at most 1,000,000 ops and 8,192 qubits.
- **Timings here:** a passing circuit of 1,000,000 ops on 4,096 qubits checks in 9.5 s, and one of 2,000,000 ops in 23 s, against a 60 s budget per task. Memory is 8 KiB per qubit.
- **Largest circuits:** the largest checked here, the SelectSwap lookups, have about 820,000 ops and check in 9 to 14 s.
- **Caveat:** these timings are indicative only. The caps would have to be calibrated on the pinned runner, as `CONTRIBUTING.md` describes.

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

- **1/sqrt(x) at 16 bits: no-go.** Criteria 1, 3 and 4 pass, but criterion 2 fails narrowly. Against the strongest published construction rebuilt in this gate set, the one unpublished piece we found gives 7% to 11% less AND depth and never beats a published point on every axis.
- **Multiplication at 8 to 12 bits: no-go, unchanged.** Criterion 2 fails, and at 12 bits criterion 4 is marginal.

So the pilot does not support opening the track. Whether it opens is the maintainer's decision. A reader who counts a multiplier substitution with a 7% depth gain as room to improve would score 1/sqrt(x) as a narrow pass instead; the figures above let that call be made either way.

## Limits

- **Literature.** The search covered the papers above, their references and the work citing Sanders et al. A paper we missed could hold a stronger construction.
- **Rebuilt, not copied.** The published constructions were rebuilt from their descriptions in this gate set. Häner et al.'s comparator circuit was not rebuilt, and is quoted from formulas at assumed widths (n = 16, p = 0).
- **Not built:** Ahammad et al.'s multiplexed slopes, and partial-keeping choices finer than whole parts.
- **One pinning.** Only one domain and one tolerance were tried for 1/sqrt(x), with x = 1 left out of the domain.
- **Newton.** Our Newton circuits keep one width for every step, as Häner et al.'s counts do. Widths that grow with each step, which they recommend, were not tried, and nor was signed arithmetic.
- **Multiplier ancillas.** The schoolbook multiplier holds a row of partial products for each addition. A controlled adder without them would move its ancilla figure.
- **Depth rule.** AND depth follows the lookup pilot's rule, under which unary iteration is serial.
- **Timings** are from a machine shared with other sessions, not the pinned runner.
- **A small waste the tests found:** at small widths the schoolbook adder can spend an AND on a carry that is never set.

## What would make a retry worthwhile

A circuit idea that beats the published construction on one axis without losing on another, or a function where the published construction is weak, such as one with a singularity near the domain or a much higher accuracy. Otherwise a board would rank multiplier and pebbling choices of one published design.

If the maintainer opens the track anyway, this is what the pilot would propose.

**Task.** The 1/sqrt(x) task exactly as pinned above:

- input on qubits 0 to 15, output on 16 to 31, every other qubit an ancilla that must return to 0 on all 2^16 inputs;
- the four-operation gate set;
- the circuit as a list of ops in the plain-text style of today's circuits.

**Ranking.** ANDs, then AND depth by the rule above, then ancillas.

**Caps.** At most 1,000,000 ops and 8,192 qubits, to be calibrated on the pinned runner.

**Baselines.** The published frontier above, the plain lookup and Häner et al.'s Newton, so that only circuits beyond the published constructions move the board.

**Trusted code.** About 200 lines in all, with no new dependency:

- **the check:** about 60 lines of numpy and integers, the `index_bits`, `unpack`, `run_bits` and `check` of `spikes/arith_pilot.py`;
- **the depth rule:** about 20 lines;
- **parser, caps and receipt:** about 100 lines;
- plus tests like those in `tests/test_arith_pilot.py`.

**Scope wording for the README:** "The arithmetic track ranks reversible circuits that compute a fixed-point function of a basis-state input into a clean output register, over X, CNOT, AND and measured AND uncomputation, checked exhaustively on every input. Its tasks come from the arithmetic inside simulation and other scientific algorithms. Cryptographic arithmetic, such as modular exponentiation or elliptic-curve arithmetic, is out of scope."

**Not proposed:** a bare multiplication task, which fails criterion 2. Squaring could be piloted again once a published quantum squaring circuit is found to compare with.
