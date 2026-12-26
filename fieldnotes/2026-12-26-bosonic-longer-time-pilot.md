---
title: "Lattice phi^4 on 2 sites of 4 qubits at t = 0.081: criteria fixed before any measurement"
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
