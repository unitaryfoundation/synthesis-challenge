---
title: "Lattice phi^4 on 2 sites of 4 qubits at t = 0.081: 12 steps for the cheapest circuit of each family and three methods that each save over 20%, but no use for ancillas and little gate room over the Pauli-term baseline"
date: 2026-12-26
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

Is lattice phi^4 on 2 sites of 4 qubits, at t = 0.081, ready to be proposed as a scored task? The instance is P1 of `fieldnotes/2026-12-25-bosonic-task-pilot.md`, built by `spikes/bosonic_task.py`: the grid of arXiv:2312.11637 with m = 1 and lambda = 1, an open chain, 8 qubits. Nothing about the instance is chosen here.

The bar is not whether our own baselines already rank a new method family, since nobody can say what contributors will find. It is whether the instance leaves them room, and whether its frontier would be set by rounding to whole steps.

## The time, and how it was picked

**t = 0.081,** 9 times the spectral rule's time of P1 (0.009). It is fixed here and is not moved afterwards, whatever the result.

It was not picked blind. `fieldnotes/2026-12-25-bosonic-phi4-pilot.md` found that at 3 times the rule (t = 0.027) one step of the fourth-order formula O4 is the cheapest circuit of each family, and then looked at step counts with exact rotations at three times: 0.027, 0.054 and 0.081. At 0.081 the fewest steps within 0.98 epsilon are 12 for S2, 4 for S4, 3 for O4 and 3 for BM4, and S2 has the fewest rotations after merging phases (678, against 840 for O4). 0.081 is the shortest of the three where every formula needs at least 3 steps, and that is the whole reason for it. No circuit has been tuned or verified at this time.

## Criteria, fixed before any measurement

Two families, as in the merged note: Pauli-term circuits (a product formula over commuting groups of the Pauli strings of H) and split-operator circuits (a formula over the potential and the kinetic term, the latter through a Fourier transform on each site). Four formulas for each: S2, S4, O4 and BM4 of `research/kit/formulas.py`. Every figure is the verifier's for a tuned circuit that passes at 0.98 epsilon.

- **(a) Steps.** The cheapest tuned circuit of each family, over the four formulas alike, takes at least 3 steps. For the split-operator family this is asked twice, with the plain transform and with merged phases.
- **(a), what is already known.** The step counts above say no formula can pass in fewer than 3 steps, so (a) can only fail if those counts were wrong. What the tuned circuits add is which formula is cheapest and at how many steps. I therefore also report the step count of the cheapest circuit overall and call the result **strong** at 5 steps or more, where one step more or less is at most a fifth of the cost, and **marginal** at 3 or 4.
- **(b) Fit and room.** Every tuned circuit fits 400,000 gates and 8,000 dense ops, the figure `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` compares 8-qubit circuits with. Room: the cheapest circuit of each family uses at most half of each cap, so that a method spending twice its gates still fits. I report both fractions for every circuit.
- **(c) Two methods that move the figure.** At least two distinct methods each lower the best verified T-count without ancillas by at least 5%, each measured against the best circuit that does not use it. The candidates, in the order they are applied: the split-operator step against the best Pauli-term circuit; merging the diagonal phases against the plain transform; pairing equal rotations against the merged circuit. A change of formula alone does not count as a method here.
- **(d) Ancillas.** At least one circuit with ancillas has fewer T gates or a lower T-depth than the best circuit without them, as "Check that ancillas matter" in `CONTRIBUTING.md` asks. The candidate is the Hamming-weight layout of the diagonal layers in `spikes/bosonic_task.py`, on the cheapest merged split-operator formula, with up to 4 ancillas. If none stays on the frontier, the criterion is met only by a recommendation of a cap of 0 ancillas with the reason for it.
- **(d), if the budget stops it.** If tuning an ancilla circuit would pass ten minutes, one ancilla circuit is built at the steps and precision of the tuned circuit without ancillas and verified, and reported as not tuned. If that does not fit either, (d) is not decided and the command is listed.

**Order of work:** Pauli-term S2, S4, O4 and BM4; split-operator with the plain transform and with merged phases for the same four; merged and paired for the two cheapest; then the ancilla check.

**Verdict rule.** Ready to propose if (a) to (d) hold. Not ready if (a) or (b) fails. If only (c) or (d) fails, the note says which and what the task would lack. A measurement that does not fit the budget (no command over about ten minutes, two processes at a time on a shared laptop) is listed with its command and leaves its criterion not decided.

**What a go would still need.** A single task's time must follow the spectral rule, so t = 0.081 needs a maintainer's decision whatever the figures say. The note names the check.

## Verdict in brief

- **(a) holds, and strongly where it was measured in full.** The cheapest tuned circuit takes 12 second-order steps in each family: 86,914 T over Pauli terms, 52,518 T for the split-operator circuit with the plain transform, 35,012 T with merged phases. The best fourth-order circuit, O4 at 3 steps, costs 15% to 21% more in each. Rounding to whole steps does not set these figures.
- **(b) fits, with less room than I asked for on one side.** Every circuit is inside 400,000 gates and 8,000 dense ops. The cheapest split-operator circuits use 34% and 23% of the gate cap. The cheapest Pauli-term circuit uses 56%, over the half I fixed, and fourth-order Suzuki over Pauli terms uses 89% to 94%.
- **(c) holds three times.** The split-operator step saves 39.6% against the best Pauli-term circuit, merging the phases 33.3% against the plain transform, and pairing equal rotations 24.0% against the best merged circuit.
- **(d) fails on the one ancilla method tried.** Hamming-weight phasing with 1 or 4 ancillas gives 34,962 T at a T-depth of 9,352, against 35,012 and 9,350 without: 50 T gates in 35,000. So I recommend a cap of 0 ancillas unless the parity baseline, which did not fit the budget, changes that.
- **By the rule fixed above the instance is not ready, on the room clause of (b) alone.** My own reading is milder: the clause misses on the family that is not on the frontier, and a maintainer can settle it with the gate cap. Everything a contributor would compete on is there: 12 steps, a frontier that three methods have each moved by a fifth or more, and a T-count against T-depth trade between the merged and the paired circuit.

## Measurements

P1 at t = 0.081, on 2026-12-26, on a shared laptop, two processes at a time, each command in 2 seconds to 5 minutes. Every figure is `verify.verify_circuit`'s for a circuit that passes. Every command and what it printed are in `spikes/bosonic_longer_time_results.txt`. Two tuners: `spikes/bosonic_task.py` ("merged"), run through `spikes/bosonic_phi4.py merged` so that it starts at the fewest steps that pass with exact rotations, and `spikes/bosonic_phi4.py` itself ("mine", `baselines.tune_suzuki`, a coarser search of the precision). The merged tuner works under a dense-op cap of 5,500; nothing came near it.

Columns: steps / T-count / T-depth / verified error in units of 1e-4 / dense ops / gates. No ancilla unless said.

| circuit | S2 | S4 | O4 | BM4 |
|---|---|---|---|---|
| Pauli-term (merged) | 12 / **86,914** / 27,318 / 9.77 / 2,142 / 225,671 | 4 / 141,202 / 44,218 / 9.49 / 3,550 / 367,083 | 3 / 99,724 / 31,150 / 9.21 / 2,670 / 259,738 | 3 / 120,636 / 37,774 / 9.06 / 3,198 / 313,401 |
| Pauli-term, potential outermost (mine) | 12 / 87,474 / 36,162 / 9.59 / 2,142 / 229,771 | 4 / 144,640 / 59,664 / 8.09 / 3,550 / 375,110 | not built | not built |
| Pauli-term, potential at the centre (mine) | 17 / 119,532 / 51,026 / 9.41 / 3,220 / 312,828 | 4 / 135,604 / 57,694 / 8.34 / 3,784 / 355,120 | not built | not built |
| split, plain transform (merged) | 12 / **52,518** / 16,756 / 9.64 / 1,166 / 134,227 | 4 / 87,292 / 27,932 / 9.38 / 1,918 / 224,313 | 3 / 62,800 / 20,050 / 7.93 / 1,448 / 158,776 | 3 / 75,092 / 24,026 / 9.45 / 1,730 / 190,076 |
| split, plain transform (mine) | 13 / 62,972 / 21,965 / 9.72 / 1,304 / 160,888 | 4 / 98,432 / 34,256 / 7.50 / 1,990 / 252,114 | 3 / 74,148 / 25,812 / 5.98 / 1,500 / 190,282 | 3 / 88,846 / 30,882 / 7.00 / 1,794 / 227,476 |
| split, merged phases (merged) | 12 / **35,012** / 9,350 / 9.65 / 870 / 90,592 | 4 / 56,736 / 14,834 / 9.76 / 1,430 / 146,830 | 3 / 42,440 / 11,240 / 9.57 / 1,080 / 109,692 | 3 / 50,308 / 13,182 / 9.67 / 1,290 / 130,182 |
| split, merged phases (mine, `fold`) | 12 / 35,352 / 15,068 / 9.53 / 870 / 90,763 | 4 / 57,000 / 24,254 / 9.45 / 1,430 / 146,881 | 3 / 42,136 / 17,922 / 9.44 / 1,080 / 108,872 | 3 / 50,344 / 21,414 / 9.64 / 1,290 / 129,850 |
| split, merged and paired (mine) | stopped at 590 seconds | not run | 3 / **26,606** / 17,591 / 9.66 / 1,080 / 76,562 | not run |

The ancilla check, one circuit each, built at the steps and precision of the tuned merged S2 circuit and verified, not tuned (`one`):

| circuit | ancillas | steps / T-count / T-depth / error / dense ops / gates |
|---|---:|---|
| split S2, merged phases, the same circuit rebuilt | 0 | 12 / 35,012 / 9,350 / 9.65 / 870 / 90,592 |
| split S2, merged phases, Hamming-weight layers | 1 | 12 / 34,962 / 9,352 / 9.66 / 873 / 90,477 |
| split S2, merged phases, Hamming-weight layers | 4 | 12 / 34,962 / 9,352 / 9.66 / 873 / 90,477 |

## The criteria, one by one

**(a) Steps: holds.**

- **Each family's cheapest circuit is S2 at 12 steps.** Over Pauli terms O4 at 3 steps costs 14.7% more; with the plain transform 19.6% more; with merged phases 20.3% more. Those margins are three to four times the scatter of the tuners, so this is not the tie of t = 0.027.
- **Strong by the measure fixed above** for those three: at 12 steps one step is a twelfth of the cost. The formula error of 12 steps is 0.943 epsilon before synthesis, so the words work in the 0.04 epsilon that is left, and 13 steps (0.802) cost 8% to 12% more.
- **Not settled for paired circuits.** The only paired circuit verified is O4 at 3 steps, and it is the cheapest circuit of the whole table. The paired S2 circuit at 12 steps did not finish in ten minutes. If pairing saves on S2 what it saves on O4, 37%, S2 would come out near 22,000 T and stay ahead; that is an estimate, not a measurement. Until it is run, the lowest verified T-count belongs to a 3-step circuit, which is the marginal case.

**(b) Fit and room: fits; the room clause misses for the Pauli-term family.**

| circuit | gates, share of 400,000 | dense ops, share of 8,000 |
|---|---|---|
| cheapest Pauli-term (S2, merged tuner) | 225,671, 56% | 2,142, 27% |
| cheapest split, plain transform | 134,227, 34% | 1,166, 15% |
| cheapest split, merged phases | 90,592, 23% | 870, 11% |
| paired O4 | 76,562, 19% | 1,080, 14% |
| largest circuit of the table (Pauli S4, mine) | 375,110, 94% | 3,550, 44% |
| most dense ops (Pauli S4, potential at the centre) | 355,120, 89% | 3,784, 47% |

- **Room on the frontier is ample:** a method may spend 4.4 times the gates of the merged circuit and 9 times its dense ops.
- **Room over the Pauli-term baseline is 1.8 times,** short of the 2 times I fixed. Fourth-order Suzuki over Pauli terms fits at 4 steps and not at 5 (my tuner stopped there at 419,383 and 441,250 gates). A Pauli-term entry of high order would meet the gate cap before it met the error.
- **The dense-op cap is not a constraint** at 8,000 nor at the merged note's 5,500. Neither is calibrated; that is a maintainer's run on the pinned runner.

**(c) Two methods: holds, with three.**

| method | circuit with it | best circuit without it | change |
|---|---:|---:|---|
| split-operator step | 52,518 | 86,914 (Pauli-term S2) | 39.6% fewer |
| merging the diagonal phases | 35,012 | 52,518 (plain transform) | 33.3% fewer |
| pairing equal rotations | 26,606 | 35,012 (merged S2) | 24.0% fewer |

- **Each is above 20%,** four times the bar. Against the same formula pairing saves 36.9% (O4 merged, 42,136).
- **T-depth trades against T-count.** The merged circuit has the lowest T-depth, 9,350 at 35,012 T; the paired one the lowest T-count, 26,606 at a T-depth of 17,591. Both would sit on a frontier.
- **The two tools agree again with merged phases:** 35,012 and 35,352 T for S2, and within 1% for the other three formulas. With the plain transform mine is 13% to 20% dearer, from a coarser search and a different layout of the transform's phases.

**(d) Ancillas: fails as measured; I recommend a cap of 0, with one check outstanding.**

- **The measurement.** With 1 ancilla the Hamming-weight layout has 50 fewer T gates than the same circuit without, 0.14%, and a T-depth 2 higher. It has more T gates than the paired circuit and more T-depth than the merged one, so it is not below the best circuit without ancillas on either figure. Four ancillas give the circuit of one.
- **Why.** Hamming-weight phasing shares three rotations of one size. With 2 sites, equal rotations in a layer come in pairs, which pairing already takes without an ancilla.
- **The recommendation, and its cost.** By "Check that ancillas matter" in `CONTRIBUTING.md`, an axis no baseline uses should be closed: a cap of 0. The cost is that 8 qubits leave 4 ancillas, and the one idea this model invites that needs them, computing the quartic phase with an adder, could then not be entered. Nobody has built it, here or in the merged note.
- **What could change it:** the parity baseline of `baselines/baselines.py`. At the spectral rule's time the merged pilot's saved run of it has 4 ancillas, the T-count of the plain Pauli-term circuit and 7% less T-depth; it is far above the split-operator circuits on both, so I do not expect it on the frontier, but it was not run at this time.

## What a suite change would need

- **A decision on the time.** `suite/generate/build_suite.py` refuses a single task whose time is not the rule's: in `main`, `if not member and t != spectral_rule_time(evals)` raises "does not follow the spectral rule". For P1 the rule gives 0.009. `CONTRIBUTING.md` states the same under "To add a task".
- **Two ways through, both a maintainer's.** A family with P1 as its one member: members are exempt from that check and carry the family's `t`, and "Adding a family" already says the time is chosen for the family. It needs a builder for the model in `FAMILY_BUILDERS` and an entry in `FAMILY_SECTORS` of `suite/generate/build_suite.py`, and the ground-energy checks that go with them. Or an explicit exception for one task, which changes what the rule means for every other task.
- **The model's builder.** `spikes/bosonic_task.py` has it (`phi4_terms`, `make_task`), with the builder's own checks; moving it under `suite/generate/` is trusted code and needs a code owner.
- **Caps.** 400,000 gates as elsewhere, or more if high-order Pauli-term entries are wanted; a dense-op cap from `calibration/calibrate_caps.py` on the pinned runner; `max_ancillas` 0 by the argument above.
- **Baselines to seed:** at least the Pauli-term S2 circuit, the plain and the merged split-operator S2 circuits, and a paired one, so that entries do not start from a circuit a compiler pass shortens by a third.

## What this does not show

- **One instance and one time.** The time was picked from step counts at three candidates, as said above, and not from anything physical.
- **The paired S2 circuit,** which decides whether the lowest T-count belongs to a 12-step or a 3-step circuit.
- **No tuned ancilla circuit.** The Hamming-weight circuits are single builds at a precision tuned for another layout. The variants of `baselines.tune` (parity, multirate, grouped) were not run.
- **Pairing in the Pauli-term formula** was not run here; the first pilot found it helps that family too, so the 39.6% of the split-operator step is against Pauli-term circuits without it.
- **The paired layer of `spikes/bosonic_task.py` was not tried at this time;** at t = 0.027 it found no word.
- **No cap was calibrated,** and nothing was written under `suite/`, `verify/`, `baselines/` or `submissions/`.

## What is still to run

Each is `uv run --frozen python` followed by the line, on a machine without the ten-minute limit.

- **The paired S2 circuit:** `spikes/bosonic_phi4.py split P1 --variant paired --formula S2 --time 0.081`. Stopped here at 590 seconds.
- **The baseline variants, parity among them:** `spikes/bosonic_task.py baselines --name P1 --time 0.081`. At 1 step the merged pilot's saved runs took 94 to 1,442 seconds a variant; this is 12 steps.
- **A tuned Hamming-weight circuit:** `spikes/bosonic_phi4.py merged --limit 0.98 --min-steps 12 tune --name P1 --family split --formula S2 --merge --layer hamming-weight --ancillas 1 --time 0.081`.
- **Pairing over Pauli terms:** `spikes/bosonic_phi4.py pauli P1 --order 2 --grouping v-first --paired --time 0.081`.
