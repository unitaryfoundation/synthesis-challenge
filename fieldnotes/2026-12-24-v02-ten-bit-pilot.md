---
title: "Third arithmetic pilot, 10 and 16 output bits: two published designs compete, but too little room is left, so the arithmetic track is not opened"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Question and answer

`fieldnotes/2026-12-24-v02-arcsin-pilot.md` called the arithmetic track of https://github.com/unitaryfoundation/synthesis-challenge/issues/205 a no-go, mainly because one design led for both of its functions at 16 output bits. This note asks whether that was a dead end or an effect of the chosen precision. It repeats the comparison at 10 bits, with a published design that neither earlier pilot built, and then adds that design at 16 bits.

**Decision: the arithmetic track is not opened.** Merging this note records that and closes the issue. The last section says what would reopen it.

- **The "one design" finding was wrong.** Slopes made of shifts and adders are a second, different design. It leads for arcsin at 10 bits, and shares the frontier for 1/sqrt(x) at 10 bits and for arcsin at 16.
- **No task tested has both two competing arithmetic designs and clear room for a new idea.** arcsin at 10 bits has 14 narrow wins but one dominant design. 1/sqrt(x) at 10 bits has two designs and no win. arcsin at 16 bits has two designs and a single win, of 5.3%.
- **Gains shrink when the baseline is tuned, again.** At 10 bits the new idea fell from 84 wins to 14, and at 16 bits from 20 to none, before one more run found the single win.

This is a judgement: gains this thin do not justify a second checker in trusted code, plus baselines that every pilot so far got wrong at first. It does not prove that no room exists.

## Corrections to the arcsine note

- **It did not say how much precision the use needs.** Sanders et al. (arXiv:2007.07391) set the bits of this function to 7 in the notes to their resource tables. In their simulations on 16 qubits, an error of 0.01 in the angle made no meaningful difference (figure 5). We pinned 16 bits.
- **It left out a published design.** Ahammad et al. (arXiv:2612.14542, sections 4.3 and 4.4) make slopes from shifts. The first pilot listed that design as not built. The arcsine note did not mention it.
- **"One design with different settings" does not hold,** not even at 16 bits. Shift-and-add holds 37 of the 123 points on the published frontier there.
- **Its 24 wins at 16 bits are gone.** They were wins of sibling sharing over the multiplier alone. With shift-and-add in the baseline, none is left.

## The three designs

All use the same gate set, check, figures and win test as the earlier pilots, and the same lookup with the same options. Figures are ANDs, AND depth and ancillas, in that order.

- **Multiplier:** a lookup loads slope and intercept, and a truncated product evaluates the line. This is the strict baseline of the arcsine note, with its mask and coefficient search.
- **Shift-and-add:** each slope is a sum of a few signed powers of two. The lookup loads one flag for each shift, the flag gates that shifted copy of the input, and one adder per digit does the rest. There is no product of two loaded numbers.
- **Lookup:** one word for each dyadic block of inputs that share an accepted value.

**What we changed in the shift design.** Ahammad et al. use one or two digits, equal pieces in each octave and measured resets. We allow up to four digits, split a segment only when no slope fits, and uncompute with measured ANDs. The greedy reduction of the set of shifts is theirs in idea; ours minimises our own count of segments, gated bits and adders.

**Two new ideas under test:**

- **Sibling sharing,** from the arcsine note.
- **Co-design.** The published route picks segments, then pays for the shifts they need. Co-design anneals over the set of shifts and lets that set decide the segments, for the same cost count.

**The tasks.** As before, with 16 input bits, but 10 output bits and a tolerance of one step of the 10-bit output: |Y - 2^10 (2/pi) arcsin(e^(-z/2))| <= 1 on all 2^16 inputs, and |Y - 2^17 / sqrt(X)| <= 1 for 2^14 < X < 2^16.

**The passes.** The first builds a grid of settings for each design, the second rebuilds those near their design's frontier with every option, and the third runs the reduction and the co-design search on 27 settings of the shift design. In all 54,425 circuits for arcsin and 30,020 for 1/sqrt(x).

## arcsin at 10 bits

**Shift-and-add dominates.** Of the 96 points on the published frontier it holds 94, the lookup 2 and the multiplier none. A selection:

```
region                 shift-and-add      multiplier
all garbage kept       150,  29, 187      211,  33, 249
middle                 229, 163, 106      352, 191, 124
lookup cleared         283, 183,  72      486, 355,  58
few ancillas           450, 448,  39      537, 396,  48
```

The lookup's two points are (343, 24, 389) and (1822, 1822, 25).

**Co-design wins at 14 points,** by 5.0% to 8.3% on the best axis, with a median of 6.2%:

- (152, 38, 166) against (160, 41, 174): 5% fewer ANDs, 7% less depth, 5% fewer ancillas.
- (216, 155, 100) against (229, 163, 106): 6%, 5% and 6%.
- (170, 27, 197) against (183, 27, 212): 7% fewer ANDs and ancillas at equal depth.
- (279, 171, 66) against (283, 183, 72): 7% less depth and 8% fewer ancillas.

**Sibling sharing gives no win here.**

**How the baseline moved.** Our first fit of the shift design tried only the slopes nearest to each chord. Against that, co-design had 84 wins with a median of 9.2%. With the same choice of slopes and the full reduction for the baseline too, the 14 above were left.

## 1/sqrt(x) at 10 bits

**Two designs share the frontier.** Of its 67 points shift-and-add holds 47, the multiplier 17 and the lookup 3, and each of the first two beats the other somewhere:

- **Shift-and-add has 18 wins,** by a median of 10.3%, mostly in the middle: (118, 83, 70) against (133, 94, 76), (156, 101, 56) against (172, 103, 63), and (170, 128, 42) against (182, 136, 45).
- **The multiplier has 7 wins,** by a median of 14.1%, at the least depth and with few ancillas: (89, 21, 109), and (189, 159, 36) against (220, 181, 39).
- **With all garbage kept they tie:** (84, 23, 106) and (85, 22, 119).
- **The lookup** holds the least depth, (176, 15, 216), and the fewest ancillas, (1014, 1014, 20).

**Neither new idea wins.** Co-design adds frontier points, but none clears 5%. Sibling sharing adds none.

## arcsin at 16 bits

The multiplier circuits are the strict baseline of the arcsine note, from its own sweep. Shift-and-add got a first grid of 18 settings, 14 runs of the greedy reduction and 4 of co-design. That makes 44,866 circuits.

**Two designs share the frontier.** Of its 123 points the multiplier holds 82, shift-and-add 37 and the lookup 4.

- **Shift-and-add has 29 wins,** by a median of 8.0%, from about 460 ancillas down to 130: (466, 77, 438) against (560, 77, 461), (588, 315, 316) against (653, 335, 351), and (830, 575, 132) against (875, 626, 139).
- **The multiplier has 24 wins,** by a median of 15.0%, at the least depth and with few ancillas: (452, 39, 542), and (943, 730, 118) against (1024, 805, 128).
- **The fewest ANDs** are shift-and-add's: (409, 44, 495).

**Sibling sharing gives no win. Co-design gives one:** (1048, 874, 81) against (1096, 923, 85), which is 4%, 5% and 5%.

**How that one win was found.** With 8 of the 14 baseline runs done, co-design had 20 wins, by up to 10.5%. With all of them done it had none. Its two runs had started from a weaker plan than the runs that hold 34 of the 37 shift-and-add points, so we added two runs from the better plan, after seeing that result. They gave the one win. Elsewhere co-design lands within a few percent of the baseline.

## The criteria

```
                            arcsin, 10 bits     1/sqrt(x), 10 bits   arcsin, 16 bits
1 two published methods     only with lookup    pass                 pass
2 a modest effort wins 5%   narrow, 14 wins     fail                 one win, 5.3%
3 the lookup does not win   pass                pass                 pass
4 the check is fast enough  pass, local only    pass, local only     pass, local only
```

- **Criterion 1.** For arcsin at 10 bits, only the lookup shares the frontier with shift-and-add, at the least depth and the fewest ancillas. In the other two tasks, two arithmetic designs hold wide stretches of it.
- **Criterion 2.** Co-design is a search over choices, and a strict reader could call it tuning, as with the joint search of the first pilot.
- **Criterion 4.** The caps and the check are unchanged from the arcsine note, and fewer output bits only make it cheaper. Not measured on the pinned runner.

**arcsin at 16 bits passes only on a technicality.** By the letter, one win of 5% is enough. We do not count it as room to compete: it is a single win next to a frontier of 123 points, just above the bar, from runs added after the planned ones found nothing, and earlier wins of that size went away with more tuning. The search there was small, with 4 runs of co-design against 14 for the baseline, so a real improvement may still exist. That is a reason to reopen later, not to open now.

## The other questions of the issue

- **Multiplication and squaring at 8 to 12 bits:** no-go, from `fieldnotes/2026-12-23-v02-arithmetic-pilot.md`. Nothing here changes that.
- **Modular arithmetic:** not piloted, so we have no finding on it.
- **A second checker in `verify/`:** not justified by gains this thin. `verify/` stays as it is, and the bit checks stay in `spikes/`.
- **Scope in the README:** stays as it is.

## What this says about the track

- **Which design leads depends on the function and the precision.** That is what a board needs in order to be more than a ranking of settings. Ahammad et al. see the same: for the sigmoid, their shift design is cheapest at 8 and 10 bits and their multiplier design from 12.
- **The remaining room is thin.** After tuning, one new idea gives about 6% in one task, one win in another and none in the third. We tried two ideas for a few hours each, so this is not a bound on what entrants could find.
- **The baselines are still the weak point.** In every pilot so far, the first baseline turned out to be too weak.

## Checks

- **Quoted circuits.** `spikes/shift_pilot.py` lists every circuit quoted here with its settings. `headline` rebuilds each and checks it on every input with both simulators of the arcsine pilot, one of which takes its targets from 40-digit arithmetic. All pass with 0 wrong outputs, at the figures quoted.
- **The sweep** was counted, not checked circuit by circuit. `tests/test_shift_pilot.py` checks each option of the builder.
- **The earlier figures.** `spikes/arcsin_pilot.py` now takes the number of output bits as a setting. At 16 bits its circuits are unchanged.
- **To repeat the counts:** `sweep`, `refine`, `search`, then `report`, with `--name rsqrt` for the second function. At 16 bits, run `sweep` and `search` with `--bits 16`, and give `report` the folder of the sweep of `spikes/arcsin_pilot.py` as `--others`.

## Limits

- **More tuning went to the shift design:** the third pass covers it alone. For arcsin that does not change the picture, since it leads by a median of 28.7% on its best axis at 10 bits. For 1/sqrt(x), and for arcsin at 16 bits, it may understate the multiplier.
- **The 16-bit search is small.** The runs are slow there, so shift-and-add and co-design were tried on few settings. 1/sqrt(x) at 16 bits was not tried with shift-and-add at all.
- **No other widths.** We swept 10 and 16 output bits, always with 16 input bits. At 7 bits, which is what Sanders et al. use, a quick look suggested that the plain lookup of merged blocks takes over for arcsin. We did not pursue it.
- **Not built:** the measured resets of Ahammad et al., input truncation, and Booth-style digits for the multiplier.
- **Literature.** For co-design we rely on our reading of sections 4.3 to 4.7 of Ahammad et al. We did not search the classical literature on choosing slopes and segments together, which may well have it.

## What would reopen this

- **A new idea that beats both published designs by about 10%** on 1/sqrt(x) at 10 bits or arcsin at 16 bits, at several points of the frontier, against the pinned baselines. Those are the tasks with two arithmetic designs.
- **Strong baselines pinned first:** all three designs, with the greedy reduction, and the co-design circuits for arcsin.
- **A precision taken from the use,** as 7 to 10 bits would be for arcsin, instead of 16 for every function.
