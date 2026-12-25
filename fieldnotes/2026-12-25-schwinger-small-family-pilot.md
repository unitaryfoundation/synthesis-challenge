---
title: "A small truncated Schwinger family at 6, 8 and 10 qubits: criteria fixed, nothing measured yet"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

`fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md` found that the staggered Schwinger model of Farrell, Illa, Ciavarella and Savage (arXiv:2401.08044), its electric interaction truncated beyond one spatial site, fits the certified bound at 100 qubits and ranks formula choice much as the two 100-qubit chains do. The same builder, `spikes/schwinger_truncated.py`, gives 6, 8 and 10 qubits. Would a simulated family at those sizes rank anything that the two chain families of `TRACKS.md` (Heisenberg at t = 0.4, Hubbard at t = 0.97) do not? At these sizes an entry may use up to 2 ancillas and methods that work on the whole circuit, which the 100-qubit format forbids, so the answer can differ from the 100-qubit one.

The script is `spikes/schwinger_family.py`, tested in `tests/test_schwinger_family.py`. It imports the builder of `spikes/schwinger_truncated.py`, the circuits and the tuning of `spikes/v03_candidates.py` and `baselines/baselines.py`, and `verify/verify.py`. The task dicts exist only in memory. Nothing under `suite/`, `verify/` or `baselines/` changes.

## Criteria, fixed before any measurement

This section was committed on its own, before the script existed and before anything was computed for this note. Known by then: the 100-qubit note above with its three times by the spectral rule (0.65, 0.48 and 0.38 at 6, 8 and 10 qubits), `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` (the untruncated model at its full-space time needs one or two second-order steps, and sharing through ancillas saves 13% to 22% of its T gates), and the chain families' figures in `TRACKS.md` and `fieldnotes/2026-12-24-first-wave-size-families.md`. No circuit of the truncated model at 6, 8 or 10 qubits had been built.

### The family as measured

- **Members:** 6, 8 and 10 qubits (3, 4 and 5 spatial sites), m = 0.5, g = 0.3, the interaction truncated beyond one spatial site, identity dropped, as `terms()` of `spikes/schwinger_truncated.py` builds them. 8 and 10 qubits are scored and 6 is shown, as 4 and 6 are in the chain families.
- **Shared time: t = 0.38.** It is the spectral rule on the 10-qubit member (pi / 8.2833 = 0.3793, from the 100-qubit note), which is how a 100-qubit task of this model would take its time, so the family and that task would share one t as the chains do. Every smaller member then spreads its eigenphases over less than half a circle. epsilon = 0.001.
- **Caps, those of the chain families:** at most 2 ancillas, 400,000 gates, and dense ops of 20,000 at 6 qubits, 8,000 at 8 qubits, and 5,800, 2,300 and 1,100 at 10 qubits with 0, 1 and 2 ancillas. The task dicts carry these caps, so the verifier enforces them.

### Baselines

- **Formulas:** Suzuki of order 2 and 4, BM4 and O4, as `suzuki_schedule` of `baselines/baselines.py` gives them.
- **Groupings:** even hops, odd hops and the diagonal part ("even-odd-diagonal"), and XX hops, YY hops and the diagonal part ("pauli-type").
- **Layouts:** without ancillas, the plain layout of `build` in `spikes/v03_candidates.py` and its sharing layout run with no ancilla ("parallel", as the chain families' parallel baselines are); with 1 and 2 ancillas, the sharing layout.
- **Order of the three groups:** chosen for each grouping, formula and size by an estimate, the fewest rotations in all at the least step count whose error with exact rotations is within 0.98 epsilon. Only the chosen order is tuned and verified. The estimates are reported as estimates.
- **Tuning:** steps and one shared rotation precision, by `tune_suzuki` of `baselines/baselines.py` or the same search. Every T-count, T-depth, error and dense-op count reported for a circuit comes from the receipt of `verify.verify_circuit` on that circuit.

### The four comparisons

Each is taken at 8 and at 10 qubits. Where a family has several members at a size, its figure at that size is the worst member's, as on the board. "Differs by more than 20%" means that the ratio of the Schwinger figure to the chain's is above 1.2 or below 1 / 1.2.

- **M1, formula.** The T-count of the better of the tuned BM4 and O4 baselines over that of the tuned Suzuki 4 baseline, each the best without ancillas. Chains: the committed baselines under `submissions/`, bond blocks for Heisenberg (Suzuki 4, BM4, O4) and even-odd hopping in the parallel layout for Hubbard (Suzuki 4 and BM4; no O4 baseline is committed there, so its figure is BM4 over Suzuki 4, and the Schwinger BM4 over Suzuki 4 is given next to it).
- **M2, grouping.** The T-count of the best tuned Suzuki 4 baseline without ancillas over the worst, across groupings. Schwinger: even-odd-diagonal against pauli-type. Heisenberg: the committed Suzuki 4 baselines by Pauli type and by even and odd bonds; the ratio with bond blocks included is given too, as context. Hubbard has one grouping in `baselines/baselines.py`, so its M2 is taken as 1.
- **M3, words.** The number of distinct rotation angles in one step of the Suzuki 4 formula over the baseline grouping (even-odd-diagonal here, even-odd for Heisenberg, even-odd hopping for Hubbard), computed for all three families by the same function from the task's terms and the schedule. Next to it, as context and not as a criterion, how many of a step's rotations have a partner of equal size, which is what pairing and sharing work on.
- **M4, ancilla sharing.** For Suzuki 4 over the grouping with hops by bond parity, in the sharing layout: the T-count of the better of the 1- and 2-ancilla baselines over the T-count with no ancilla (M4-T), and the T-depth with 2 ancillas over the T-depth with none (M4-D). Chains: the committed baselines, parallel against 1 and 2 ancillas. The same two ratios for BM4 are given as context.

### Criteria

- **A different lever.** At least one of M1, M2, M3, M4-T and M4-D, at 8 or at 10 qubits, differs by more than 20% from the same figure on both chain families.
- **Time.** At t = 0.38, the baseline with the lowest T-count among those without ancillas takes at least 3 steps at 8 qubits and at least 3 steps at 10 qubits.
- **Fit.** Every circuit reported passes `verify.verify_circuit` within the caps above.
- **Instance.** The 6-, 8- and 10-qubit Hamiltonians pass a check that is independent of the builder's odd-L branch and goes beyond the untruncated limit, or the note states exactly what remains unchecked. Planned: the truncated operator built a second way, from the untruncated CP-symmetric form written in spatial charges and dipoles with the products between sites further apart than the truncation dropped; the CP symmetry the paper states; and the paper's appendix, if it can be read. A check counts only if it could have failed.

**Verdict rule.** A go needs the first three. If the lever criterion fails, the verdict is that the family repeats the chains, and the note says so plainly. The lever criterion is read by its letter, whichever the direction of the difference; the note then says for each difference whether it is something an entry could use that the chains do not offer, a lever that is weaker here than on both chains, or a figure that lies between the two chains. A go that rests only on the last two kinds is reported as such.

**Compute.** The machine is shared: no command over about ten minutes and at most two heavy processes at once. A measurement that does not fit is not run, and its exact command is listed as still to run.

## A second time, fixed after the first step counts and before anything was computed at it

This section was committed on its own, after the criteria above and before any error, circuit or estimate at the second time.

**What had been seen by then, all at t = 0.38.** With exact rotations, every fourth-order formula is within 0.98 epsilon after one step at 6, 8 and 10 qubits, in every order of the groups, with a formula error of 0.3% to 6% of epsilon; second order takes 4 or 5 steps. One circuit had been tuned and verified: Suzuki 4 at 8 qubits in the plain layout, 1 step, T = 10,096. So at 0.38 the time criterion can only hold if a second-order baseline is the cheapest.

**Why.** The chain families do not sit at the spectral rule of their 10-qubit member, as the 100-qubit note took them to. Their task files give the spread of the eigenphases at the family's time (`spectral_spread_t`): 9.09 to 9.39 at 8 qubits and 10.95 to 11.97 at 10 for Heisenberg, 10.82 and 13.96 for Hubbard, where the spectral rule gives pi. That is 2.9 to 3.4 times the rule's time of the 8-qubit member. At t = 0.38 this family spreads over 2.50 at 8 qubits and 3.15 at 10: one times the rule at 10 qubits, about a third of where the chains sit.

**The second time: t = 1.4.** Three times the spectral-rule time of the 8-qubit member, 3 x 0.4778 = 1.43, to two significant figures. It puts the 8-qubit member at a spread of 9.2, where the Heisenberg family's 8-qubit members are. It also lies in the range the paper evolves over, t = 1 to 14. It was not chosen by trying times: nothing had been computed at any time but 0.38.

**What is measured at t = 1.4.** The same baselines and the same four comparisons, at 8 and 10 qubits, and at 6 qubits if the compute budget allows, with the fourth-order formulas only: second order is not tuned there, and an estimate of its steps and rotations is given in its place. The same criteria are then read a second time. The verdict at t = 0.38 stands as the answer to the question as first put; the reading at t = 1.4 is reported next to it, marked as added after the first step counts were seen.
