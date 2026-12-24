---
title: "Pilot: a 10 x 10 transverse-field Ising task matched to Beverland et al."
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/278 proposes a 100-qubit task on the transverse-field Ising model on an open 10 x 10 lattice, H = -J sum ZZ - g sum X, checked by the bound in `verify/certified.py`. https://github.com/unitaryfoundation/synthesis-challenge/issues/247 asks whether such a task can be matched to a published resource estimate, so the board can say "X% below <paper>". Issue 278 names Beverland et al., arXiv:2211.07629.

## Go/no-go criteria, fixed before any measurement

This section was committed before the paper was read and before anything was computed, so its date in the history comes first.

- **C1, the instance.** The paper states, for its 2D transverse-field Ising problem: the lattice (size, open or periodic), J and g, the evolution time, and the error target. Each is either matched exactly by the task or the difference is stated precisely.
- **C2, the figure.** The paper reports a logical count for the algorithm on that instance: a T-count, a Toffoli count, or a rotation count with a stated synthesis cost. A count that has to be read off a plot, or a physical estimate alone (physical qubits, runtime) with no logical count, does not satisfy C2.
- **C3, the error definition.** The paper's error is, or can be converted exactly to, the board's: the spectral-norm distance of the whole circuit from e^{-iHt} (up to a global phase), with the formula error proven and the synthesis errors added. If the paper splits its budget, uses an empirical error, or targets something else (an energy, an observable), the difference is stated and the comparison is fair only if one side can be recomputed on the other's terms.
- **C4, the bound fits.** For a fourth-order Suzuki formula over the commuting groups, expanded to order 6 as the existing 100-qubit baselines are, the bound of `verify/certified.py` at the matched instance takes at most half of the existing 60,000,000-unit work cap, within the 20,000-term cap.
- **C5, a baseline passes.** A formula built with the repository's code reaches a certified error of at most 0.98 epsilon at the matched instance, with a T-count computed from real gridsynth words, not estimated.
- **C6, like for like.** The paper's count and the board's T-count count the same thing: the gates of e^{-iHt} alone, without phase estimation, state preparation or distillation overhead, in T gates (a Toffoli converted at 4 T only where the paper reports Toffolis, and said so).

**Verdict rule.** Go if C1 to C6 all hold. Go with changes if C4 and C5 hold and every gap in C1, C2, C3 or C6 can be closed by choosing the task's parameters or by stating the claim differently, with the change named. No-go for the "X% below" claim if the paper gives no logical count for the instance (C2) or the bound does not fit (C4); a task may still be worth adding without that claim, which this note says separately.

## Results

Pending: measured after the criteria above were committed.
