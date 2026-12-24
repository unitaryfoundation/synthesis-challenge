---
title: "Second arithmetic pilot, arcsin(e^(-z/2)): it clears the written test narrowly, but the track is a no-go as it stands"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

**Later:** `fieldnotes/2026-12-24-v02-ten-bit-pilot.md` corrects two findings below. A second published design shares the 16-bit frontier for arcsin, and with it in the baseline none of the 24 wins against strict is left.

## Question and answer

`fieldnotes/2026-12-23-v02-arithmetic-pilot.md` gave 1/sqrt(x) a conditional go for the arithmetic track of https://github.com/unitaryfoundation/synthesis-challenge/issues/205. One condition was a second function, such as arcsin, that shows the same kind of room. This pilot tests that. It also tunes the baseline further, with the same builder for both functions.

**Verdict: no-go for opening the track on these two functions.** Whether it opens is the maintainer's decision.

- **arcsin alone clears criterion 2, narrowly.** Against every published idea we know of, 24 circuits still win, typically by 6% on their best axis.
- **1/sqrt(x) no longer does.** Its earlier wins in the middle of the frontier are beaten by published pieces that the baseline had missed. Once a published coefficient search also counts as baseline, no win is left.
- **It is one design with different settings.** One builder makes the leading circuits of both functions, and settings tuned for one mostly serve the other.
- **The gains keep shrinking as the baseline is tuned.** It happened again during this pilot.

## The task

**Input and output.** Z on qubits 0 to 15, with z = Z / 2^12 in [0, 16). Y on qubits 16 to 31, accepted when |Y - 2^16 (2/pi) arcsin(e^(-z/2))| <= 1, on all 2^16 inputs. At Z = 0 the exact value is 65,536, so 65,535 is accepted.

**Use.** It is the rotation angle of a Metropolis step in simulated annealing: Sanders et al., arXiv:2007.07391, section II E.

**Why this function.** Its slope diverges at z = 0, where 1/sqrt(x) is tame. That should reward circuits that treat steep, short segments differently.

**Check and figures.** The same as in the first pilot: X, CNOT, AND and measured AND uncomputation, tested on every input, ranked by ANDs, AND depth and ancillas. All circuits below are given in that order.

**What counts as a win.** Also the same: a new circuit is no worse than some old one on every axis and at least 5% better on one, and no old circuit is within 5% of it on every axis.

## What was built

`spikes/arcsin_pilot.py` has one builder for both functions. A lookup loads the coefficients of a degree 1 or 2 polynomial for a segment of the input, truncated products evaluate it, the last addition goes straight into the output, and the rest is undone.

**The baseline** has everything the first pilot counted as published, over F from 16 to 19 with 1 to 3 guard bits at 16, 0 to 3 at 17, and 0 to 2 at 18 and 19. It also has pieces the first pilot missed:

- **SelectSwap for the coefficients** (Low et al., arXiv:1812.00954), with blocks of 2 or 4 words. The segments differ in size, so the left-out index bits are fixed ones.
- **Control copies cleared as soon as they are used,** and only 8 at a time for the SelectSwap controls.
- **The constant term merged into the multiplier's tree,** or schoolbook rows added straight onto it.
- **Lookup nodes kept for the top levels only.**
- **A cap on the slopes,** so that very steep segments split further and need fewer slope bits.

**Three ideas under test:**

- **Mask-and-skip.** One AND per bit turns the input into the offset inside its segment, under a mask that the lookup loads. Partial products that are 0 on every input are then left out. A steep segment is short, so its long slope meets few offset bits.
- **Joint coefficient search.** The new idea of the first pilot.
- **Sibling sharing.** SelectSwap between the two halves of a segment, at whatever size the segment has. The bit that tells the halves apart differs from place to place, so the lookup also loads which bit it is.

**Three passes.** The first built every setting of the grid in 20 ways: 14,780 circuits. The second rebuilt each setting near its family's frontier in 31 ways, and the third rebuilt the near ones with 8 control copies: 52,797 circuits between them. The families are the baseline, the baseline with each idea alone, and combinations.

**Two baselines are reported.** "Baseline" is the published pieces listed above, which is the first pilot's standard. "Strict" adds the mask and the joint search, because we now find both published (see Literature).

## Results for arcsin

The frontiers have 224 points for the baseline, 271 for strict and 251 for everything. A selection, by region, with the plain lookup left out:

```
region                    baseline           strict             with siblings
all garbage kept          455,   40, 581     452,   39, 542     435,  40, 519
lookup kept in part       578,   79, 482     533,  101, 471     497,  86, 469
middle                    787,  352, 283     749,  375, 273     709, 357, 261
lookup cleared            967,  684, 142     875,  626, 139     830, 592, 138
few ancillas             1155,  964,  98    1081,  893,  91     none better
fewest ancillas          1739, 1612,  64    1693, 1566,  63     none better
```

**Wins against the baseline:**

- **Mask-and-skip alone: 16,** by 5.1% to 8.1% on the best axis, all between 85 and 213 ancillas. Examples: (909, 639, 145) against (979, 677, 155), and (1103, 915, 91) against (1155, 964, 98).
- **Joint search alone: 14,** by 5.0% to 7.3%. Example: (883, 603, 154) against (953, 647, 160).
- **Sibling sharing alone: none.**
- **Mask and joint search together: 71,** with a median of 6.2%.
- **All three: 133,** with a median of 8.7%.

**Wins against strict: 24,** all with sibling sharing on top of the other two ideas, between 138 and 469 ancillas. The best axis is 5.3% to 14.9% better, with a median of 6.1%.

- **Typical:** (709, 357, 261) against (749, 375, 273) gains 5%, 5% and 4%. (830, 592, 138) against (875, 626, 139) gains 5% in ANDs and depth.
- **The largest is less than it looks.** (497, 86, 469) has 15% less depth than (533, 101, 471), but strict also has (496, 40, 498), with half the depth for 6% more ancillas.
- **At the ends there is no win.** With all garbage kept, (435, 40, 519) is within 5% of (452, 39, 542) on every axis.

## Results for 1/sqrt(x)

**The first pilot's wins fall to a better baseline.** SelectSwap for the coefficients is what it lacked. These circuits use neither the mask nor any search:

- (397, 191, 302) loses to (285, 32, 289) on every axis.
- (396, 230, 267) loses to (317, 94, 257).
- (584, 454, 137) loses to (518, 353, 89).
- With all garbage kept, (298, 41, 394) loses to (257, 31, 317).
- With everything cleaned, (594, 531, 64) still has fewer ANDs than any baseline circuit with as few ancillas. The baseline's (620, 499, 63) has less depth.

**What each idea adds now:**

- **Mask-and-skip: no win.** So its gain does come from the steep slope of arcsin.
- **Sibling sharing alone: no win.**
- **Joint search: 9 wins,** by 5.4% to 18.9%. Examples: (337, 133, 237) against (353, 141, 246), and (539, 402, 80) against (597, 451, 81). The largest are in the thin low-ancilla corner at F = 16. (709, 614, 55) against (807, 714, 57) is one of them.
- **Against strict: no win at all,** with every idea switched on.
- **With all garbage kept** the search gives (252, 31, 312) against (257, 31, 317), 2%.

## Different designs, or one design with different settings?

**One design.** This was the first pilot's main doubt, and the second function confirms it.

- **Same circuit shape.** Every leading circuit of both functions is a lookup of slope and intercept, one truncated product and one addition. The options in the builder's argument list are all that differ.
- **Degree 2 has left the baseline.** With SelectSwap making more segments cheap, no degree 2 circuit is on either baseline frontier. One is on the 1/sqrt(x) frontier with the joint search, and none on any for arcsin.
- **Settings carry over.** Of the 64 frontier points of 1/sqrt(x) in the first pass, 57 are matched within 5% on every axis by a circuit built with a setting from the arcsin frontier, and 62 within 10%. The other way round it is 70 of 110 within 5%, and 98 within 10%. The slope cap is left out of the comparison, since only arcsin uses it.
- **What does differ** is whether the mask pays. That is a switch in the builder: it is on in 165 of the 251 arcsin frontier points with every idea allowed, and in 12 of 115 for 1/sqrt(x).

A board with both functions would mostly rank the same engineering twice.

## The four criteria for arcsin

**Criterion 1, two distinct published methods on the frontier: pass only on a technicality.** The plain lookup holds the point with the fewest ancillas, (18084, 18084, 15). Everything else is the one design. The first pilot could also point to two degrees; here that no longer holds.

**Criterion 2, a modest effort beats the best published circuit by 5%, and not by a parameter sweep: pass, narrowly.** By the first pilot's standard it passes clearly, with 133 wins. By the strict one there are 24 wins of about 6%, just above the bar, from one idea. A sceptical reader could call sibling sharing a variant of SelectSwap.

**Criterion 3, a plain lookup does not win: pass.** With one word for every block of inputs that share an accepted value, it needs 18,084 ANDs. SelectSwap with blocks of 64 words needs (4060, 2056, 2047). For 1/sqrt(x) the same two are (20604, 20604, 15) and (3550, 1546, 2047).

**Criterion 4, the worst circuit under the caps verifies in time: pass, locally only.** A passing circuit of 1,000,000 ops on 4,096 qubits checked in 7.5 s here, and the plain lookup in 1.8 s, against a budget of 60 s per task. This was not measured on the pinned runner, and the machine was busy.

## Why this is a no-go and not a second conditional go

The four criteria judge one function at a time, and arcsin scrapes through them. The condition was about the track, and three findings weigh against it:

- **The room is not of the same kind.** What is left for arcsin comes from sibling sharing on top of a mask that pays only on a steep function. For 1/sqrt(x) nothing is left.
- **The baseline has been undertuned every time so far:** in the first version of the earlier note, in its review, in its correction, and in this pilot. After our second pass, arcsin had 38 wins against strict and 1/sqrt(x) had one. Using 8 control copies in place of one for every loaded bit, a small and standard change, cut that to 24 and none (`report` without the third pass gives the earlier figures). The 24 could shrink again.
- **Entries would rank settings.** The frontiers have about 100 to 300 points, most of them a few percent apart, all from one builder.

The other reading is fair too: arcsin passes as written, so the condition is met. We give more weight to the fall of 1/sqrt(x), which was the reason for the conditional go.

## Literature

**Mask-and-skip.**

- **The mask is published for classical hardware.** Lee, Cheung, Luk and Villasenor, "Hierarchical Segmentation for Hardware Function Evaluation", IEEE Trans. VLSI Syst. 17(1), 2009, use segments of power-of-two sizes, keep the segmentation in a table, and mask out the bits of the segment address before the polynomial, then shift. We read section V.
- **Scaling steep slopes per segment is older.** Lee, Luk, Villasenor and Cheung, "Non-uniform Segmentation for Hardware Function Evaluation", 2003, do that. We read part of it.
- **Not found: leaving out the products that are 0 on every segment.** It follows directly from the mask, so we count the pair as published, in the strict baseline. We found no quantum circuit that uses it.
- **Sanders et al. do not use it.** For arcsine they count the full product. We read section II E and appendix D 1 to 4.

**Joint search and SelectSwap for coefficients.** Ahammad et al., arXiv:2612.14542, load slope and intercept with SelectSwap, for equal segments, and fit coefficients by local search, scoring each candidate with the exact integer model on every input. We read sections 4.5 to 4.7 and the related work. The first pilot cited this paper for something else and missed that it uses such a search.

**Sibling sharing.** Two searches found nothing. That is weak evidence, since it is a small step from SelectSwap.

**Not used.** Lookups that borrow dirty qubits (Motlagh and Pocrnic, arXiv:2605.20334, and Motlagh, arXiv:2610.02321) stay outside the gate set. We read only their abstracts and introductions.

## Checks

- **Every circuit quoted from the builder** is listed in `spikes/arcsin_pilot.py` with its settings. `headline` rebuilds each and checks it twice: with the first pilot's check, and with a second simulator that shares no code with it and takes its targets from 40-digit arithmetic. Both found 0 wrong outputs and the figures quoted here.
- **The lookups** passed the first check only.
- **The circuits that lose** in the 1/sqrt(x) section are quoted from the earlier note, not rebuilt here.
- **The rest of the sweep** was only counted. Its circuits were not checked one by one, so the numbers of wins rest on the builder, which `tests/test_arcsin_pilot.py` checks for each option.
- **To repeat it:** run `sweep`, `refine` and `lanes` in that order, then `report`, which prints the frontiers, the wins and the carry-over figures.

## Limits

- **The grid is finite.** SelectSwap blocks of 8, other numbers of control copies, and mixed widths were not swept. The second and third passes only covered settings near the frontier of the pass before.
- **The other families got a smaller first grid than the baseline,** which leaves out settings that were not close in earlier trials. That bias is against the new ideas.
- **One tolerance and one domain** were tried for each function.
- **Weighted sums of bit products,** a classical alternative to the product, were seen in search results but neither read nor built.
- **Measured erasure of whole registers** is outside the gate set, as before.

## What would make a retry worthwhile

- **A second design on the frontier:** a published or new method that is not a coefficient lookup with a truncated product, and that holds points in the middle.
- **A gain that survives tuning:** at least 10% against the strict baseline on both functions, found without a new setting for each.
- **A different kind of task,** where the arithmetic is not one smooth function of 16 bits. Two inputs, or a wider register checked by a proof instead of by all inputs, might reward different designs.

If the track opens anyway, pin the strict baseline of this pilot with sibling sharing for both functions, and drop the first pilot's joint-search points.
