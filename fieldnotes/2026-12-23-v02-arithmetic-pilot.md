---
title: "Arithmetic pilot, corrected: a conditional go for 1/sqrt(x); no-go for multiplication and squaring"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.5; corrected with Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Correction

The first version of this note, merged in https://github.com/unitaryfoundation/synthesis-challenge/pull/221, called 1/sqrt(x) a no-go. A review after the merge beat its "published frontier" with little work. We rebuilt and rechecked each headline circuit of the review. All of them work, but some of its conclusions changed too. What was wrong:

- **The published circuits were undertuned.** Only four settings of the fixed-point width F and the guard bits were tried, and the first that fitted was kept. With F and the guard tuned, the same constructions need 8% to 17% fewer ANDs.
- **Published savings were missed.** Kept lookup nodes used two qubits each, where one is enough and already published. Copies of the index bits and an out-of-place last addition were not tried.
- **The verdict used a harder test than the criterion.** Criterion 2 asks for 5% on some axis. The note asked for a win on every axis. By the board's own significant-record rule, its point (434, 75, 565) already beat (447, 81, 561).
- **Sanders et al. were credited with too much.** Fitted constants, bisection and kept garbage are not in their paper.
- **"No published quantum squaring circuit" was wrong.** There are at least two. The better one beats the squarer that the note offered as a gain.

Old and new figures, as (ANDs, AND depth, ancillas):

```
1/sqrt(x) at 16 bits                 first version     corrected
published, all garbage kept          345, 105, 525     312, 108, 506
published, degree 2, all kept        447,  81, 561     373,  79, 484
published, all cleaned locally       683, 593,  79     627, 554,  73
strengthened baseline, kept          none              307,  42, 401
strengthened baseline, cleaned       none              620, 557,  64
joint coefficient search, middle     none              397, 191, 302
joint coefficient search, middle     none              584, 454, 137

squaring at 8 bits
best published, as rebuilt here      "none found"       56,  29,  73
ours, products cleared per row        62,  57,  16      54,  38,  19
squaring at 12 bits
best published, as rebuilt here      "none found"      132,  67, 181
ours, products cleared per row       142, 133,  24     130,  82,  31
```

**The verdict changes** from no-go to a conditional go for 1/sqrt(x). Multiplication stays a no-go, and squaring is now judged against published circuits: also a no-go. Whether the track opens is the maintainer's decision.

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/205 proposes a quantum-arithmetic track. Before it opens, a pilot has to show four things for each primitive:

- at least two distinct published methods each hold a point on the Pareto frontier;
- a modest, time-limited effort beats the best published circuit by at least 5% on some axis, and is not just a parameter sweep of it;
- a plain lookup table does not win at the pinned width;
- the worst circuit allowed under the proposed caps verifies within the suite's time budget.

The lookup board of https://github.com/unitaryfoundation/synthesis-challenge/issues/55 failed the same kind of pilot (`fieldnotes/2026-12-23-v02-lookup-pilot.md`). The code is `spikes/arith_pilot.py` and the tests are `tests/test_arith_pilot.py`. Cryptographic arithmetic is out of scope.

## The check

**Gate set.** `X`; `CNOT`; `AND`, Gidney's 4-T AND (arXiv:1709.06648), whose target must be 0 on every input; and `AND_UNC`, measured uncomputation, whose target must equal the AND of its controls on every input and then becomes 0.

**Method.** One Python integer per qubit, whose bit j is the qubit's value on input j, runs the circuit on every input at once. The circuit is accepted when every input qubit ends as it started, every output lies within the tolerance (on the domain only), and every other qubit ends at 0 on every input.

**Why bits are enough.** X and CNOT permute basis states, and on a clean target AND gives |a, b, ab> exactly. AND_UNC on a target holding f gives outcome m with the factor (-1)^(m f) (-1)^(m ab), which is 1 when f = ab, and the check demands that on every input. So the circuit maps |x>|0> to |x>|y(x)>|0> with no phase, and by linearity it does so on superpositions. The tests compare this with the Clifford+T expansion in `spikes/extsim.py`, and show that the check refuses each kind of fault.

**Ranked figures:** ANDs, AND depth and ancillas. AND depth follows `spikes/lookup_pilot.py`: an AND puts its three qubits one layer past the latest of them, and a CNOT or AND_UNC brings its qubits to the latest of theirs. A control shared by many ANDs therefore serialises them, unless CNOT copies are made.

**Undoing work.** Garbage is undone by running the computation backwards, which turns every AND_UNC into an AND. So a local clean-up inside a computation that is later undone is paid for twice, and keeping garbage trades ancillas for ANDs (Bennett, SIAM J. Comput. 18(4), 1989).

**Left out:** erasing a whole register by measurement and a phase fixup (Berry et al., arXiv:1902.02134, appendix C), and borrowed dirty qubits. Both biases are against lookups. They do not change criterion 3: the best lookup with that erasure needs 2,284 ANDs, and the best without it 3,550, against about 300 to 700 for the arithmetic circuits quoted here.

## Primitive 1: 1/sqrt(x) at 16 bits

**The task.** Input X on qubits 0 to 15, with x = X / 2^14 and 2^14 < X < 2^16, so 1 < x < 4. Output Y on qubits 16 to 31, accepted when |Y - 2^23 / sqrt(X)| <= 1, which is |y - 1/sqrt(x)| <= 2^-16. At x = 1 the exact value does not fit in 16 fractional bits, so that point is left out.

**The construction.** The leading bits of x pick a segment. A lookup loads the coefficients of a polynomial of degree 1 or 2 for that segment, Horner's rule evaluates it with truncated multiplications, and everything is undone after the output is written.

**What is published, piece by piece:**

- **Slope and intercept from a lookup, on power-of-two regions of different sizes:** Sanders et al., arXiv:2007.07391, section II E and figure 3.
- **Truncated schoolbook multiplication with Gidney's adder:** Sanders et al. too, but in their appendix D, for real numbers in general. Section II E only counts the product to leading order.
- **Not in Sanders et al.:** their line joins the function's values at the sample points, so no constants are fitted, and no error is centred in the tolerance. They count regions from the second derivative and do not split segments until a fit holds. They compute and uncompute, and do not discuss keeping garbage inside the evaluation.
- **Splitting a segment in two until its fit holds:** Sun et al., arXiv:2409.04587, and Araki et al., arXiv:2212.04942, for phase oracles.
- **Higher degree with looked-up coefficients:** Liu et al., arXiv:2612.11020. Häner, Roetteler and Svore, arXiv:1805.12445, have the piecewise polynomial itself, with comparators in place of the lookup.
- **Kept garbage:** Bennett's construction, and the pebbling that Häner et al. discuss.
- **One AND and one qubit per lookup node:** this is standard. Unary iteration (Babbush et al., arXiv:1805.03662, figures 6 and 7) already gets the second child of a node from the first by a CNOT, but it clears nodes as it goes and keeps one qubit per level. The kept form, where the parent's qubit becomes one of the children, is the binary-to-unary map of Berry et al. (figures 8 to 10), which this repository already had as `unary` in `spikes/erasure.py`. The first version of this note spent two qubits per node.
- **Copies of a control to run ANDs side by side, and an adder whose sum is written out before its carries are cleared:** both standard; Gidney's paper has a temporary adder of this kind.

No paper we found puts all of these together, or uses a tree multiplier in function evaluation.

**The baseline.** The strengthened baseline combines everything above, with either multiplier. No published circuit does, so this is the harder comparison. We swept degree 1 with segments of up to 2^8 to 2^10 inputs and degree 2 with up to 2^9 to 2^12, F from 16 to 19, 0 to 4 guard bits, each part's garbage kept or cleared, and 1 to 16 copies of each index bit, with at most 400 segments. `spikes/arith_pilot.py strong` runs it.

**The new idea: a joint search over the rounded coefficients.** The baseline fits by least squares, rounds each coefficient on its own, and centres the constant term. The search tries every slope (and quadratic term) within a few units of the fit, runs the truncated multiplier on each, and keeps the choice that leaves the most room. Coarser segments then pass with fewer bits: at F = 18 with one guard bit, degree 2 needs 48 segments, against 75 with separate rounding. Searching over rounded coefficients is classical (Brisebarre, Muller and Tisserand, ACM Trans. Math. Softw. 32(2), 2006). We found no quantum circuit that uses it.

**The two frontiers.** The same grid was run both ways, 2,232 circuits with separate rounding and 2,760 with the joint search. That gave 84 and 75 frontier points, and each was checked over all 2^16 inputs. A selection:

```
region                      separate rounding    joint search
all garbage kept            307,  74, 366        298,  68, 359
kept, 8 index copies        307,  42, 401        298,  41, 394
middle, tree multiplier     453, 213, 317        397, 191, 302
middle, tree multiplier     424, 247, 289        396, 230, 267
kept lookup, degree 2       664, 503, 150        584, 454, 137
all cleaned locally         620, 557,  64        594, 531,  64
```

The plain lookup's 49,151, 49,151, 15 stays on both.

**Off the frontier.** Häner et al.'s Newton iteration needs 12,545 ANDs, and our best one-step version 1,590 with 2,445 ancillas. A gate count from the formulas of Häner et al.'s piecewise polynomial, for computing only, is at least 1,845 Toffoli gates. We did not rebuild that circuit.

**Criterion 1, two published methods on the frontier: pass, narrowly.** The only points that are not this construction are the plain lookup's, at the fewest ancillas. Degree 1 and degree 2 both hold points, but they are one construction with one parameter changed.

**Criterion 2, a modest effort beats the best published circuit by 5%: pass.** The test: a new point counts when it is no worse than some baseline point on every axis and at least 5% better on one, and no baseline point is within 5% of it on every axis.

- **Middle of the frontier:** (397, 191, 302) against (453, 213, 317) is 12% fewer ANDs, 10% less depth and 5% fewer ancillas. (584, 454, 137) against (664, 503, 150) is 12%, 10% and 9%. A third point, (396, 230, 267) against (424, 247, 289), gains about 7% on each axis.
- **A closer rival for the first one:** (419, 190, 342) has one layer less, for 6% more ANDs and 13% more ancillas.
- **All garbage kept:** no win. The gain in ANDs is 3%.
- **Everything cleaned:** at 64 ancillas no win, with 4% fewer ANDs and 4.7% less depth. There are two wins at 60 and 56 ancillas, but at the edge of the grid, F = 16, where the baseline is least tuned, so we do not lean on them.
- **At equal degree, F, guard and segment size** the search saves only a few segments at degree 1. The larger gains are at degree 2.

**Where this differs from the review.** The review's own strengthened baseline was still undertuned: it had not tried F = 17 with two guard bits, or splitting only the segments that miss. Its circuits all pass the check at the figures it gave, but of its five headline wins, two survive the wider grid:

- (593, 461, 140) stands: 11% fewer ANDs than (664, 515, 144).
- (399, 190, 308) stands on ancillas: 10% fewer, with 4.8% fewer ANDs, than (419, 190, 342) at equal depth.
- (622, 567, 64) falls: the baseline's (620, 557, 64) beats it.
- (299, 73, 358) falls: it is within 3% of the baseline's (307, 74, 366) on every axis.
- (502, 388, 179) falls: the baseline has (492, 378, 181).

**The board's own rule is too weak for this track.** It asks for a 5% cut in count or depth against a point with no more ancillas, while the other rises by at most 5%. (434, 75, 565) clears it, as the review said. But so do 83 of the 84 baseline points when each is judged against the other 83, because most points trade one axis for another.

**Criterion 3, the plain lookup does not win: pass.** It needs 49,151 ANDs by unary iteration and at least 3,550 with SelectSwap (Low et al., arXiv:1812.00954). It keeps one corner, 15 ancillas.

**Criterion 4, the worst circuit under the caps verifies in time: pass, locally only.** With caps of 1,000,000 ops and 8,192 qubits, a passing circuit of 1,000,000 ops on 4,096 qubits checked in 9.5 s here, and 2,000,000 ops in 23 s, against 60 s per task. This was not measured on the pinned runner.

## Primitive 2: multiplication and squaring at 8, 10 and 12 bits

**Multiplication, not reopened here.** Exact products out of place:

- 8 bits: schoolbook (Muñoz-Coreas and Thapliyal, arXiv:1706.05113, with Gidney's adder) 120, 64, 16; Wallace tree 136, 36, 146; one level of Karatsuba 238 ANDs, dominated.
- 12 bits: schoolbook 276, 144, 24; Wallace tree 300, 53, 314.
- Nothing tried beats these by 5% on one axis without a loss on another, so criterion 2 fails. At 12 bits, the 2^24 inputs also put a cap with room for entries at the edge of the time budget.

**Squaring, reopened.** Two published circuits:

- **Sultana and Muñoz-Coreas, arXiv:2406.01875:** T-count 5n^2 - 4n - 4 for even n, so 71 ANDs at 8 bits and 167 at 12. Their T-depth formula runs every AND in series.
- **Cho, Lee and Seo, Quantum Inf. Process. 24:35 (2025):** T-count 4n^2 - 4n, so 56 and 132 ANDs. By our reading of their figure 10, for even n this is n/2 adders of n - 1 ANDs each, shifted by two columns. Our rebuild matches their count, with AND depth 29 and 67; their T-depth formula, n^2 - n + 1, gives 57 and 133 layers of T gates, at two per AND. It uses 73 and 181 ancillas, against 69 and 175 by their qubit formula. They keep some carry qubits and do not say how these are cleared; in our rebuild each carry lands on an output bit that is still 0, so none are needed.

**Our squarers, exact on every input at 3 to 12 bits:**

- **8 bits:** Cho et al.'s rows with each row's products cleared after use: 56, 35, 14. Folded rows: 54, 38, 19, or 54, 27, 66 with all products held.
- **12 bits:** the same three circuits: 132, 75, 22; 130, 82, 31; and 130, 65, 170. The Wallace tree adds 157, 57, 171.
- **Folding** turns a_i + a_(i-1) a_i in one column into one AND that feeds two columns, as classical squarers do.

**The first version's squarer loses.** Its 62, 57, 16 at 8 bits and 142, 133, 24 at 12 beat Sultana and Muñoz-Coreas on ANDs by 13% and 15%, but Cho et al. need fewer ANDs. Their rows, with products cleared per row, beat it on every axis.

**Criterion 2 for squaring: fail.**

- **ANDs:** 3.6% fewer than Cho et al. at 8 bits and 1.5% at 12. The saving is one or two ANDs at any width.
- **Depth, with products held:** 7% less at 8 bits (27 against 29) with no loss elsewhere, but 3% at 12.
- **Ancillas:** clearing the products row by row cuts them from 73 to 14, but the depth rises from 29 to 35. That is a scheduling choice within the published design.

At 8 bits this would scrape past the 5% bar on depth. It fades with width, so it does not show room to improve.

## Verdict

- **1/sqrt(x) at 16 bits: conditional go**, for the maintainer to decide.
- **Multiplication and squaring at 8 to 12 bits: no-go.**

**Conditions, if the track opens:**

- **Strong circuits as baselines.** Pin the strengthened baseline and the joint-search points, not the first version's frontier. Otherwise the first entries would only repeat this note.
- **A stricter bar for significant records**, since the current one rewards moving along a frontier this dense.
- **A second function piloted first**, such as arcsin, whose slope diverges at the end of its domain. One function cannot show that gains here are more than tuning for 1/sqrt(x).
- **Calibration on the pinned runner**, as `CONTRIBUTING.md` describes, for the caps and the time budget.

**Main risks:**

- **One construction.** Every leading circuit is a variant of the same lookup, fit and Horner evaluation. Criterion 1 passes only by counting the lookup or two degrees as separate methods. A board could end up ranking settings of one design.
- **Gains may shrink fast.** They are up to 12% in the middle of the frontier and under 5% for most points near its ends, after one sweep. Each time the baseline was tuned further, the gains fell.
- **The new idea is classical.** A strict reader could call the joint search parameter tuning, which criterion 2 rules out. We count it as more than a sweep because it changes which segments and widths are possible, but that is a judgement.
- **An undertuned baseline can look like a win.** This happened in the first version of this note, and again in the review that corrected it. It could still be true here.

## Proposal, if it opens

**Task.** 1/sqrt(x) exactly as pinned above, over the four operations, with every ancilla returned to 0 on all 2^16 inputs, as a plain-text list of ops. **Ranking:** ANDs, AND depth by the rule above, ancillas. **Caps:** at most 1,000,000 ops and 8,192 qubits, to be calibrated.

**Trusted code.** About 200 lines with no new dependency: the check (`index_bits`, `unpack`, `run_bits` and `check` of `spikes/arith_pilot.py`), the depth rule, and a parser with caps and a receipt.

**Scope wording for the README:** "The arithmetic track ranks reversible circuits that compute a fixed-point function of a basis-state input into a clean output register, over X, CNOT, AND and measured AND uncomputation, checked exhaustively on every input. Its tasks come from the arithmetic inside simulation and other scientific algorithms. Cryptographic arithmetic, such as modular exponentiation or elliptic-curve arithmetic, is out of scope."

## Limits

- **The baseline is one sweep of about ten minutes of CPU time, not a proven optimum.** The best points with the fewest ancillas sit at the edge of the grid. Finer choices of what to keep, mixed widths, and other segment rules were not tried.
- **Literature.** A paper we missed could hold a stronger construction. That is what happened with squaring.
- **Rebuilt, not copied.** Published constructions were rebuilt from their descriptions in this gate set. Ahammad et al. (arXiv:2612.14542) also have multiplexed slopes that rely on measured resets, which were not built.
- **One pinning.** Only one domain and one tolerance were tried for 1/sqrt(x).
- **Newton circuits** keep one width for every step; growing widths and signed arithmetic were not tried.
- **Depth rule.** Under it, each adder runs in series after the one before, which favours fewer or shorter adders.
- **Timings** are from a shared machine.

## What would make a retry worthwhile

For multiplication, a circuit that beats schoolbook or the tree on one axis with no loss on another. For squaring, a gain that holds as the width grows. For 1/sqrt(x), the conditions above, with the second function first.
