---
title: "Expansion-order headroom on the three bound tasks capped at 60,000,000 units of work"
date: 2026-12-31
author: "@vprusso"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

Issue #662 asks to raise a bound task's `max_work` only where a pilot shows that a higher expansion order pays. Three tasks keep the 60,000,000-unit cap of suite 0.2.0, which `caps_status` says was not measured on their own terms: `lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3`, `lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3` and `lattice-evolution.hubbard-honeycomb-100q-t0.97-eps1e-3`. This note measures, on each task's leading entry, how much work the next expansion order takes and how many steps it saves.

## Setup

`spikes/bound_order_headroom.py` reruns the bound of `verify/certified.py` on an entry's own formula with no work cap. `orders` gives the bound at the declared order and each order above it, at the entry's own steps. `steps` finds the fewest steps that still certify by scaling every coefficient, the placed blocks' included, by s0 / s. The words' and blocks' error is taken as the entry's own times s / s0, an estimate, since new angles need new words. The work that `steps` prints leaves out the blocks' own units, which `orders` counts, so the work figures below are from `orders`. Units of work do not depend on the machine. The seconds are from k11, a 16-thread machine, and are not the pinned runner's. The output is in `spikes/bound_order_headroom.txt`.

These criteria were set after the measurement, not before it, so this is a measurement for #662 and not a pilot with a go or no-go.

## Outcome

| task | entry | declared order, steps | next order, at the entry's steps: work (cap multiple) | fewest steps at the next order |
|---|---|---|---|---|
| Schwinger, t = 0.38 | `schwinger-truncated-100q-fitted-splitting` | 4, 4 | 75.7M (1.26) | 3, 25% fewer |
| Hubbard 10×5 | `hubbard-10x5-100q-weight-phasing` | 4, 17 | 250.0M (4.17) | 13, 24% fewer |
| Hubbard honeycomb | `hubbard-honeycomb-100q-charge-splitting` | 5, 16 | 244.2M (4.07) | 15, 6% fewer |

The order after that buys little at about 5 times the cost. On Schwinger, order 6 takes 335.6M units and lowers the certified error at 4 steps only from 0.239 to 0.212 of ε. On the other two, it ran past 900 s and was stopped.

The T-count of a formula entry grows about in proportion to its steps, so the step savings are close to the T savings an entrant could take, less the change in words that new angles need.

## What it shows

- **Schwinger, t = 0.38:** raising the cap pays. Order 5 takes 1.26 times the present cap and saves a quarter of the steps. Its sibling at t = 14 already holds 120,000,000 units, measured on its own terms in calibrate-caps run 52391924777.
- **Hubbard 10×5:** order 5 saves a quarter of the steps, but at four times the cap. Whether 250,000,000 units fit the 300 s bound budget on the pinned runner has to be measured there. `lattice-evolution.heisenberg-10x10-100q-t0.4-eps1e-3` took about 290 s at 159,000,000 units in the slowest of its calibration runs, so it may not fit.
- **Hubbard honeycomb:** 6% of the steps for four times the work. Raising its cap would not pay.

## Retry conditions

- A calibrate-caps run on the pinned runner, with `--only` on each of the three tasks, measured on their own terms, settles the Schwinger cap and whether the 10×5 cap can reach 250,000,000.
- Another entry on these tasks with a different formula shape could trade differently. The spike runs on any entry checked by a bound.
