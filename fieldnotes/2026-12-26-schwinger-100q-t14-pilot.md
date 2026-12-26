---
title: "The truncated Schwinger model at 100 qubits and t = 14 is sound as a second scored task: three baselines pass at 466 to 799 steps, but the work cap sits 1.6% below a bound that halves their T-count"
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

The title of this note was rewritten once the verdict was known. Nothing else above this line changed after the first commit.

## Verdict in brief

- **Go, with one decision for the maintainers.** C1, C2, C4, C5 and C6 hold, and so does C3 as it was written.
- **Baselines.** At expansion order 4 and under the 60,000,000-unit cap, BM4 passes at 466 steps with T = 184,028,992, O4 at 697 steps with T = 234,086,056 and Suzuki 4 at 799 steps with T = 270,020,452. One step is 0.13% to 0.21% of the T-count, so whole steps do not decide a ranking.
- **The allowance on each word stays small:** 0.06% to 0.09% of epsilon, and under 1% of the words' share. On the Heisenberg ring the same sums give 1.07% of epsilon and 23% of the words' share. Suzuki 4 is close to the 0.1% threshold fixed above.
- **The decision: where the work cap sits.** Expanding the bound to order 5 instead of 4 roughly halves the steps, and its cheapest case for a baseline formula takes 60,953,482 units, 1.6% over the cap. So today's cap admits order 5 only for formulas with fewer factors than the baselines. With the cap lifted to 120,000,000 in memory, BM4 passes at 248 steps with T = 94,619,936, 51% of its order-4 figure. This was not among the criteria; it is the main thing I would settle before proposing the task. The same holds for the committed t = 0.38 task, since work does not depend on t.
- **Room for contributors, as information.** A textbook formula that no baseline uses, three second-order blocks (Forest and Ruth, Yoshida), fits order 5 under today's cap at 53% of it and passes at 1,180 steps with T = 238,166,480: 12% below the Suzuki 4 baseline, above O4 and BM4.
- **Rescaling the t = 0.38 entries does not work.** At their own step size and precision they certify 3.4e-2 and 3.6e-2, some 35 times epsilon.
- **One collision to fix in the tooling:** `certified_baseline_id` in `baselines/baselines.py` drops the time from a task's name, so the baselines of the two Schwinger tasks would get the same ids.

## The instance (C1)

`check`: the 540 terms of the committed task equal those of `schwinger_truncated(50)` in `suite/generate/build_suite.py`, lambda_1 = 206.8675, so lambda_1 t = 2896.145 at t = 14, 36.84 times the committed task's. The three groups of `even-odd-diagonal` have 98, 100 and 342 terms.

The time is in the paper's source: Section V, "We implement time evolution for t = {1, 2, ..., 14} with 2 ceil(t / 2) second-order Trotter steps (a maximum step size of delta t = 1)"; the abstract and introduction, "up to 14 Trotter steps"; the appendix states that four kinds of circuits were run "for each time t = {1, 2, ..., 14}" and tabulates the chiral condensate at t = 14. So t = 14 is the last point of the paper's own evolution, in the paper's units (staggered lattice spacing one). **C1 holds.**

What differs from the paper, as for the committed task: 100 qubits (L = 50) instead of 112 (L = 56); the truncated operator is certified on the full space although it was derived for the zero-charge sector; the task asks for the unitary to epsilon = 0.001 in operator norm, where the paper runs 14 second-order steps of size 1 and reads local observables. The paper gives no fault-tolerant count.

## Baselines at t = 14 (C2, C3, C4, C6)

`tune --order 4`, `tune --order bm4`, `tune --order o4`: `baselines.tune_certified` with the committed grouping and expansion order 4, each formula written to the file format, parsed back, and passed through `structure()`, `certify()` and `resources()`. Every figure in this table is the verifier's.

| formula | groups, outermost first | steps | precision | T-count | T-depth | rotations | certified error | formula bound | words | work | of the cap |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Suzuki 4 | even, odd, diagonal | 799 | 1.19e-10 | 270,020,452 | 5,156,746 | 2,628,710 | 9.725e-4 | 8.478e-4 | 1.247e-4 | 13,391,652 | 22.3% |
| BM4 | odd, even, diagonal | 466 | 1.69e-10 | 184,028,992 | 3,506,184 | 1,835,108 | 9.729e-4 | 8.495e-4 | 1.234e-4 | 16,418,542 | 27.4% |
| O4 | odd, even, diagonal | 697 | 1.35e-10 | 234,086,056 | 4,460,800 | 2,298,706 | 9.756e-4 | 8.493e-4 | 1.263e-4 | 13,340,258 | 22.2% |

- **C2 holds for all three.** Each is at most 0.98 epsilon within the cap. `rebuild --row tune-bm4` rebuilt the BM4 formula from its stored recipe and got the same T-count, T-depth, certified error, work and file size.
- **Suzuki 4 differs slightly from the earlier note.** `fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md` reported 789 steps and T = 269,724,384 at a finer precision (8.1e-11); the tuner on today's `main`, whose step window has widened since, settles on 799 steps, 0.1% more T gates. It certifies only the two candidates its estimate ranks first, here 799 and 800 steps. An entry can do at least as well as the earlier figure.
- **C3 holds as written:** the heaviest baseline, BM4, takes 27.4% of the cap. A formula with many more factors does not fit: the sixth-order Suzuki formula, 101 factors and 16,050 rotations a step, takes 74,889,892 units at expansion order 4 (125% of the cap), and at that order the bound allows it 417 steps, which is more rotations than Suzuki 4 needs (`work --order s6 --expansion 4 --middle 1`). About 0.65 to 0.75 million units a factor, so some 80 factors fit at order 4.
- **C4 holds:** one step is 0.125% (Suzuki 4), 0.215% (BM4) and 0.143% (O4) of the T-count. The tuner's two best candidates for Suzuki 4 were 799 and 800 steps.
- **C6 holds:** the formula files are 954,226, 1,109,539 and 943,599 bytes, since a file holds one step whatever the step count; the longest word has 277 letters. Parsing, `structure()`, `certify()` and `resources()` took 7.4, 8.7 and 9.8 s here with a second job running. The tuning took 47, 63 and 73 s.

## The allowance on each word (C5)

The verifier adds `certified.word_slack` to every word's error: 1e-13 plus 8 units of roundoff a letter, about 3.3e-13 for the words here. Summed over the circuit:

| entry | rotations | allowance | of epsilon | of the words' share |
|---|---:|---:|---:|---:|
| Suzuki 4, t = 14 | 2,628,710 | 8.71e-7 | 0.087% | 0.70% |
| BM4, t = 14 | 1,835,108 | 5.95e-7 | 0.059% | 0.48% |
| O4, t = 14 | 2,298,706 | 7.54e-7 | 0.075% | 0.60% |
| `submissions/baseline-heisenberg-ring-100q-suzuki4-certified/` | 29,139,400 | 1.07e-5 | 1.07% | 23.2% |

**C5 holds**, by 13% for Suzuki 4. The ring has 11 times the rotations and words 40 times finer, which is why the allowance takes a quarter of its words' share there and under 1% here. In all three tunings the first precision tried, (room the bound leaves) / (rotations), fitted at once, and the bisection then loosened it to 2.37 times that figure, because gridsynth words land below the precision asked. On this task the allowance costs an entry under 1% of the words' budget, by my estimate a few hundredths of a T gate a rotation out of about 100.

The margin against this note's own threshold is thin: an entry with 15% more rotations than Suzuki 4, such as a low-order formula at many steps, would cross 0.1% of epsilon. That threshold is mine, not the verifier's, and such an entry would still be at a tenth of the ring's figure.

## Expansion orders 5 and 6

The work of a bound does not depend on t, so these are over the cap as the earlier note found. Run with the cap lifted in memory (`work --order ... --expansion ... --middle ...`), "steps" being the fewest for the bound to leave 5% of 0.98 epsilon to the words:

| formula | factors | expansion order | work | of the cap | steps |
|---|---:|---:|---:|---:|---:|
| Suzuki 4, even, odd, diagonal | 21 | 4 | 13,391,652 | 22.3% | 781 |
| Suzuki 4, even, odd, diagonal | 21 | 5 | 61,345,588 | 102.2% | 462 |
| Suzuki 4, odd, even, diagonal | 21 | 5 | 60,953,482 | 101.6% | 478 |
| Suzuki 4, even, odd, diagonal | 21 | 6 | over 240,000,000 after 227 s | over 400% | not known |
| O4, odd, even, diagonal | 21 | 5 | 60,953,482 | 101.6% | 349 |
| BM4, odd, even, diagonal | 25 | 4 | 16,418,542 | 27.4% | 456 |
| BM4, odd, even, diagonal | 25 | 5 | 75,670,510 | 126.1% | 242 |
| three blocks, odd, even, diagonal | 13 | 4 | 7,183,690 | 12.0% | 2,193 |
| three blocks, even, odd, diagonal | 13 | 5 | 32,006,888 | 53.3% | 1,150 |
| three blocks, even, diagonal, odd | 13 | 5 | 47,927,390 | 79.9% | 879 |
| three blocks, even, odd, diagonal | 13 | 6 | 135,815,422 | 226.4% | 862 |

At order 4 the fifth row of the bound is a crude remainder; at order 5 it is the norm of the true fifth-order term, 16 and 35 times smaller here (1.73e9 against 1.06e8 for Suzuki 4, 2.00e8 against 5.80e6 for BM4), and the remainder moves one order up. At t = 0.38 the earlier note found that it took Suzuki 4 from 11 steps to 7 for a bound of epsilon / 2; at t = 14 it halves the count.

**The cap is 1.6% below the cheapest of these.** So as the task stands:

- **The three baseline formulas are held to order 4** and cost twice what the same formulas would cost under a cap 2% to 26% higher.
- **A formula with fewer factors can use order 5 today.** The three-block formula does, at 53% of the cap: `fixed --order y4 --expansion 5 --middle 1 --steps 1180 --precision 1.5e-10` passes with T = 238,166,480, T-depth 4,566,600, certified error 9.490e-4, work 32,006,888, in a file of 565,350 bytes checked in 20 s. The same command at 1,160 steps fails at 1.012e-3; both rows are in the results file. That is one hand-picked point, not a tuning.
- **An entry that brings a baseline formula's order-5 bound under 60,000,000 units would halve its T-count without a better circuit.** Dropping or merging a few factors might do it; I have not tried. That would be a ranking decided by the placing of the cap.

With the cap lifted to 120,000,000 in memory and the bound at order 5 (`tune --order bm4 --expansion 5 --max-work 120000000`, likewise `o4`), the verifier's figures are:

| formula | steps | precision | T-count | T-depth | certified error | work | checked in |
|---|---:|---:|---:|---:|---:|---:|---:|
| BM4 | 248 | 4.48e-10 | 94,619,936 | 1,804,448 | 9.730e-4 | 75,670,510 | 46 s |
| O4 | 358 | 3.22e-10 | 115,556,672 | 2,195,972 | 9.723e-4 | 60,953,482 | 36 s |

These pass under a cap this task does not have. They are what the baselines would be if the cap were raised, and they still meet C4 (one step is 0.40% and 0.28%) and C5 (0.031% and 0.038% of epsilon). The tunings took 250 and 204 s. `rebuild --row tune-o4-expansion5` reproduced the O4 row.

## Rescaling the t = 0.38 entries (C7, information)

`rescale`: each committed baseline of the t = 0.38 task, with ceil(steps x 14 / 0.38) steps, its own order of the groups and its own precision.

| source | steps | step size | bound without words | certified error with words | T-count |
|---|---:|---:|---:|---:|---:|
| `submissions/baseline-schwinger-truncated-100q-suzuki4-certified/` | 332 | 0.0422 | 2.84e-2 | 3.56e-2 | 87,151,328 |
| `submissions/baseline-schwinger-truncated-100q-bm4-certified/` | 222 | 0.0631 | 1.65e-2 | 3.39e-2 | 66,610,656 |

Neither certifies: the error of a step is the same, and there are 37 times as many. What the tuned t = 14 baselines change:

- **Step size:** 2.4 times smaller for Suzuki 4 (0.0175 against 0.0422) and 2.1 times for BM4 (0.0300 against 0.0633).
- **Precision:** 163 and 312 times finer (1.19e-10 against 1.94e-8, 1.69e-10 against 5.26e-8), so a rotation costs 100 to 103 T gates instead of 75 to 79.
- **Order of the groups:** unchanged for both formulas.
- **Best formula:** BM4 in both, and by more: its T-count is 68.2% of Suzuki 4's at t = 14 against 76.0% at t = 0.38, because one more step out of six or nine no longer matters.
- **T-count for 36.8 times the time:** 116 times for Suzuki 4 and 104 times for BM4.

So an entrant cannot stretch a t = 0.38 formula, but the same recipe retuned (`tune_certified` with the task's t) gives a valid entry in about a minute. The two tasks ask for the same skill at different step sizes. What t = 14 adds is the paper's own time, a ranking free of whole-step effects, and the order-5 question above at full strength.

## What a suite change needs

Nothing under `verify/` has to change, apart from the pin. The files:

- `suite/suite.json`: a new task, `lattice-evolution.schwinger-truncated-100q-t14-eps1e-3`, a copy of the committed Schwinger entry with `t` 14, its own `scenario` (the paper's last time, no family member behind it) and `caps_status`; the suite version; the new baselines' ids under `baselines`. Its `evolution_time_rule` text names how each time was chosen and needs this one.
- `suite/generate/build_suite.py`: no new builder, since `_schwinger_50` serves any 100-qubit task of the model. Running it writes the task file under `suite/tasks/` and `suite/tasks/MANIFEST.json`. The task file's `lambda1_t` is 2896.145.
- `baselines/baselines.py`: `certified_baseline_id` strips "-t" and the time from the task's name, so both Schwinger tasks map to `baseline-schwinger-truncated-100q-bm4-certified`. The new task needs ids that keep its time, without changing the ids already merged. If the cap is raised and the baselines move to order 5, `CERTIFIED_EXPANSION_BY_MODEL` must be keyed by task, since the t = 0.38 entries were merged at order 4.
- `tests/test_certified.py`: its tests of `certified_baseline_id` and of the expansion order by model.
- `site/site_problems.py`: `BOUND_MODEL_NAME` says of the model "by the spectral rule on its 10-qubit member", which is false for t = 14; it and the model's `Problem` text are keyed by model and need a per-task form. `tests/test_site_problems.py` follows.
- `TRACKS.md` and `README.md`: the task table and the count of tasks.
- `calibration/calibrate_caps.py`: `max_work` on the pinned runner. If order 5 is to be open to the baselines, the cap must be at least 75,670,510 for BM4; 120,000,000 leaves BM4 at 63% and O4 at 51%.
- `verify/validator_manifest.json`: re-pinned.
- `submissions/`: the baselines, written by `python baselines/baselines.py --certified <task id> --order ...` once the id rule is fixed. O4 is not a baseline of the t = 0.38 task; here it costs a minute.

## Suggestions

- **Decide the cap on purpose.** Either raise `max_work` so that order 5 fits the baselines and seed them at order 5 (BM4 at T = 94,619,936), or keep 60,000,000 and say in the task's text that the bound's order is the entrant's choice and that order 5 fits only formulas with fewer than about 20 factors. I would raise it: otherwise the first entries will be a race to shave 1.6% of the work.
- **Seed all three formulas.** O4 lands between the other two at order 4 and is cheap to tune.
- **Keep the t = 0.38 task or retire it as a separate question.** This pilot does not show that t = 14 replaces it; it shows that t = 14 stands on the paper's own time, which t = 0.38 no longer does.
- **Widen the tuner's shortlist.** It certified only two candidates and missed a Suzuki 4 that is 0.1% cheaper.

## Not run, not verified

- No cap was calibrated on the pinned runner. Times are from a shared laptop with two jobs at once.
- Expansion order 6 for Suzuki 4 was stopped at 240,000,000 units after 227 s; its work and steps are not known. To finish it on nipogi: `uv run --frozen --group dev python spikes/schwinger_t14.py work --order 4 --expansion 6 --middle 1 --cap 2000000000`. The same for `--order bm4 --middle 0`.
- Suzuki 4 was not tuned at order 5 with the cap lifted; its bound allows 462 steps there, from the rows alone.
- The three-block formula was checked at two step counts with one precision, not tuned, and no formula was searched for that fits order 5 under today's cap with fewer T gates than BM4.
- No entry was written under `submissions/`, and `cli/synth.py verify` was not run on a submission directory: the figures come from `verify/certified.py` called on the file text.
- The tightness of the bound against an exact error was not measured; at 100 qubits it cannot be.
- The precision the ring's tuner had to step down to was not recomputed, since that needs the ring's bound; only its word sums were.

Results, one line each: `spikes/schwinger_t14_results.jsonl`. Script: `spikes/schwinger_t14.py`, tested in `tests/test_schwinger_t14.py`.
