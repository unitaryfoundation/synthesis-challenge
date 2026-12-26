---
title: "The truncated Schwinger model at 100 qubits and t = 14, the paper's longest time: pilot for a second scored task"
date: 2026-12-26
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

Is the truncated Schwinger model at 100 qubits and t = 14 ready to be proposed as a second scored task, next to `suite/tasks/lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3.json`?

The time of the committed task, t = 0.38, was chosen to match a 10-qubit member of a small family. The pilot of that family (https://github.com/unitaryfoundation/synthesis-challenge/pull/360) found it a no-go, so nothing ties the 100-qubit task to t = 0.38 any more. Farrell, Illa, Ciavarella and Savage (arXiv:2401.08044) evolve the model to t = 14.

## Criteria, fixed before any new measurement

This section was committed alone, before anything new was computed. Known by then, from `fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md`: at t = 14, Suzuki 4 (even hops, odd hops, diagonal) certifies at 789 steps with T = 269,724,384, T-depth 5,142,702, words at precision 8.1e-11 and 13,391,652 units of work; the work of a bound does not depend on t; at expansion order 5 the Suzuki bounds take 61 to 95 million units and at order 6 more than 60 million. Known from `TRACKS.md`: on the Heisenberg ring at t = 100, about 11,000 steps and 30 million rotations, the verifier's allowance on each word adds up. Known from the LaTeX source of arXiv:2401.08044v2, read again on 2026-12-26 before this commit: "We implement time evolution for t = {1, 2, ..., 14}" with 2 ceil(t / 2) second-order Trotter steps, and the abstract's "up to 14 Trotter steps".

The bar is whether the task is sound, whether rounding to whole steps stays out of the ranking, and whether it leaves contributors room. Whether the baselines rank something the other tasks do not is **not** a criterion: what contributors will find cannot be predicted. It is reported as information only.

- **C1, the instance.** The task is the committed one with only the time changed: the 540 terms of `schwinger_truncated` in `suite/generate/build_suite.py` at L = 50, m = 0.5, g = 0.3, truncation at one spatial site, epsilon = 0.001, uncontrolled, no ancillas, `max_terms` 20,000, `max_work` 60,000,000, and t = 14. Holds if the builder's terms equal the committed task's terms, and t = 14 is a time the paper itself runs, with the place in its source named. Whatever differs from the paper is listed.
- **C2, baselines pass.** `tune_certified` of `baselines/baselines.py`, with the committed grouping `even-odd-diagonal` and expansion order 4, gives for each of Suzuki 4, BM4 and O4 a formula that, written to the file format and parsed back, passes `certified.structure()` and `certified.certify()` with a certified error of at most 0.98 epsilon within the work cap. Suzuki 4 and BM4 must pass for a go. If O4 alone fails, the note says why and what would admit it, and the go is qualified.
- **C3, room under the work cap.** The work of each baseline as a share of the 60,000,000 units, and the same for at least one formula with more factors than any baseline. Holds if the heaviest of the three baselines takes at most 50% of the cap, so that a formula with twice its work still fits. Between 50% and 100% the note recommends a higher cap and says what it should be.
- **C4, whole steps.** For every baseline that passes, one step is at most 5% of its T-count, which is to say at least 20 steps.
- **C5, the allowance on each word.** The sum over all rotations of `certified.word_slack`, times the steps, is at most 0.1% of epsilon (1e-6) and at most 2% of the words' share of the certified error, for every baseline that passes. The same two figures are computed for the committed Heisenberg ring baseline, `submissions/baseline-heisenberg-ring-100q-suzuki4-certified/`, as the point of comparison. Also reported: how far below (bound's room) / (rotations) the tuner had to set the precision.
- **C6, size and time of an entry.** The formula file of each baseline is at most 2,000,000 bytes, a quarter of the 8 MiB the verifier allows a circuit file, and parsing plus `structure()` plus `certify()` plus `resources()` takes at most 120 s on this laptop, measured with one process. The time `tune_certified` takes is reported, with no threshold other than this pilot's limit of about 10 minutes a command; a tuning that takes longer is listed with its command and not run.
- **C7, rescaling the t = 0.38 entries (information only).** Each committed baseline of the t = 0.38 task is taken at its own step size, with ceil(steps x 14 / 0.38) steps and its own precision, without words (the bound alone) and with words; the note reports whether it certifies at t = 14, and what the tuned t = 14 baseline changes: step size, precision, the group in the middle and the best formula.
- **Expansion order 5 or 6 (information only).** These are over the work cap for this model whatever t is, since the work does not depend on t. If a bound at order 5 finishes in about 10 minutes with the cap lifted in memory, the note reports the steps it would allow at t = 14 and the cap it would need. Otherwise it is listed, not run.

**Verdict rule.** Go if C1, C2 (Suzuki 4 and BM4), C4, C5 and C6 hold. C3 qualifies a go with a recommended cap; it reverses it only if no baseline fits under any cap that a calibration could plausibly give, taken here as 240,000,000 units, four times today's. No-go otherwise. A no-go on C5 alone is reported as "sound only with a change to the verifier", with the change named.

Every T-count, T-depth, error and work figure reported comes from `verify/certified.py`; anything else is labelled an estimate.
