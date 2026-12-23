---
title: "Clifford+Rz at epsilon = 1e-6: the best formula changes, but the gate set is not why, and fitting still wins"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/193 asks whether the two size families should return over Clifford+Rz at epsilon = 1e-6. https://github.com/unitaryfoundation/synthesis-challenge/issues/54 dropped the Clifford+Rz families because they would rank methods much as T-count does, because the longer time did not change which formula wins, and because nobody had entered the open families. A go has to answer all three at 1e-6.

The script is `spikes/high_precision.py`, with tests in `tests/test_high_precision.py`. It takes the open family members at their own times (Heisenberg 0.4, Hubbard 0.97) and changes the gate set and epsilon in memory. It compares eight product formulas: orders 2, 4 and 6 by Strang and Suzuki, Yoshida's sixth order, the optimised splittings of Blanes and Moan (BM4, BM6) and of Ostmeyer (O4), and the eighth order of Morales et al. (M8). The coefficients are those printed in arXiv:2211.02691. Each formula's order was checked numerically and came out within 0.1 of the published one.

**Verdict: no-go for the families. Keep the Clifford+Rz path, which `check-rz` now uses, but open no task on it.**

## Outcome

**The motivation is half documented.**

- Splitting a total error over segments is standard. Childs et al. (arXiv:1711.10980) give each of r segments an error of epsilon / r in their Taylor-series and signal-processing circuits.
- No source was found that asks for a product-formula block at 1e-6 to be repeated 1,000 times. With product formulas, the step count is chosen for the whole evolution.
- Phase estimation does not need it. The error of one block shifts an energy by about that error divided by t (Kivlichan et al., arXiv:1902.10673), however often the block is repeated. At t = 0.4, an energy error of 1e-3 allows a block error of about 4e-4.
- For long dynamics, linear growth is a fair estimate and not a far worst case. Over 1,000 identical blocks the measured error was 0.30 to 0.94 of the linear sum, on 8-qubit Heisenberg and Hubbard with three formulas.

**The best formula does change.** Fewest rotations at 1e-3, then at 1e-6, with fourth-order Suzuki at 1e-6 for comparison:

- **Heisenberg 8q, fields 1 and 3:** O4 with 382, then M8 with 1,270. Suzuki needs 2,602 and 2,707.
- **Heisenberg 8q, field 2:** O4 and BM6 with 382, then M8 with 1,231. Suzuki needs 2,602.
- **Heisenberg 10q, fields 1 and 2:** BM4 with 570, then BM6 with 1,830. Suzuki needs 3,630 on field 1.
- **Heisenberg 10q, field 3:** BM4 with 579, then BM6 with 1,895. Suzuki needs 3,775.
- **Hubbard 8q:** BM4 with 256, then BM6 with 1,016. Suzuki needs 1,816.
- **Hubbard 10q:** O4 with 408, then BM6 with 1,318. Suzuki needs 2,488.

Second order needs about 19,000 to 31,500 rotations at 1e-6 on the 8-qubit members and Hubbard 10q. So the second reason in issue 54 does not carry over to 1e-6. Three things weaken this as a case for a board:

- **It is a lookup.** BM6 or M8 is best on all eight members, and both are printed with their coefficients. An entrant who reads one table is done.
- **Rounding picks between the two.** They need 2 to 5 steps. M8 on 8-qubit Heisenberg costs 1,270 rotations with two steps and about 1,900 with three. At the longer times of 1.35 and 3.22, where steps are finer, the two are within 6% of each other on the 8-qubit members tried.
- **It comes from epsilon, not from the gate set.** On 8-qubit Hubbard at 1e-6 over Clifford+T, BM6 needs 82,240 T gates, M8 85,296, O4 111,296 and BM4 111,328. Their rotation counts are 1,016, 1,036, 1,316 and 1,336: the same order, at 81 to 85 T gates per rotation. At 1e-3 the five formulas also come in the same order on both counts, on Hubbard and on Heisenberg field 1 with either grouping tried.

The last point also corrects the issue: Clifford+T can host 1e-6 at 8 qubits. Only Suzuki's fourth order went over the 400,000-gate cap, so the cap refuses the weaker formula and not the task.

**Where the two gate sets do disagree is the grouping.** On 8-qubit Heisenberg at 1e-3, bond blocks and the parallel even-odd layout need 548 and 567 rotations with Suzuki, but 11,960 and 30,198 T gates in the committed baselines. A bond block prescribes an axis and not a full rotation, which saves T gates and no rotations. A rotation board would hide that gain.

**Fitting the angles wins by at least as much as at 1e-3.** Every angle of a formula was freed and fitted to the exact unitary by damped Gauss-Newton, at 8 qubits. This is a short search, so its counts are upper bounds:

- **Hubbard at 1e-3:** 216 rotations pass, against 256 for the best formula, 16% fewer.
- **Hubbard at 1e-6:** 616 rotations pass, against 1,016, 39% fewer.
- **Heisenberg field 1 at 1e-3:** no circuit under the best formula's 382 rotations passed. The closest had 308 and an error of 1.095e-3.
- **Heisenberg field 1 at 1e-6:** 1,122 rotations pass, against 1,270, 12% fewer, with an error of 1.9e-7. Circuits with 752 and 826 rotations reached 2.3e-6 and 2.7e-6.

Counting parameters does not protect the board either. The evolution lies in a group of dimension 12,870 on 8-qubit Heisenberg (6,563 parameters once time-reversal symmetry is used) and 4,900 on Hubbard (2,578). The passing fits had only 908 and 364 free angles. They do not have to match the whole matrix, only the few directions in which a short, local evolution goes wrong at this precision. The two entries on the present board whose angles were fitted this way, `submissions/heisenberg-10q-parity-blocks-word-choice/` and `submissions/h4-chain-8q-fitted-angles-word-choice/`, show that contributors will do it.

**The verifier can be trusted at 1e-6, with one rule to change first.**

- On the 4-qubit member the reported error is within 1e-9 of a 40-digit computation, and never below it. On 17 formula circuits at 8 and 10 qubits it agrees with a separate computation by symmetry sectors to 2e-9, again from above. The excess comes from the phase search, which squares the error and loses digits. So a circuit within about 0.2% of epsilon can be refused. No case was found where the reported error was too low by more than the margin.
- Unitarity drift was at most 5e-13 and the margin 1.4e-10.
- The rule that the fast phase search leaves room for the largest margin, pinned in `tests/test_verifier.py`, fails at 1e-6 for any gate cap. The unitarity tolerance alone gives a margin of 1e-9, which is all the room there is. A cap of 80,000 gates gives 1.8e-9. The tolerance would have to come down to about 1e-11 and the cap below 90,000 gates.
- Checks took 0.3 to 3 s at 8 qubits and 14 to 60 s at 10 qubits, on a machine shared with other work, so the longer times are upper ends. No circuit used more than 28% of its dense-op cap.

**`max_ancillas` should not be 0.** With T counted as a rotation, sharing rotations through logical ANDs does lose: on 8-qubit Heisenberg with Suzuki, 2 ancillas take 2,602 rotations to 5,492 and depth 422 to 1,268. An AND and its uncomputation cost 8 rotations and save one or two in these circuits. But an ancilla can also hold a copy of a parity, which costs only CNOTs. With 4 of them the rotation count stays at 2,602 and the depth falls from 422 to 281. At 4 qubits, 2 ancillas take it from 387 to 221.

**The early fault-tolerant metrics add no useful ranking.** Angles were taken modulo pi/2, since a multiple of pi/2 is a Clifford, so each lies between 0 and pi/4 and a T gate counts pi/4.

- They are not redundant with the rotation count, but nearly its reverse. On 8-qubit Heisenberg with the even-odd grouping at 1e-6, the sum of the angles is 28.2 for BM4, 36.3 for Suzuki, 55.9 for BM6 and 79.5 for M8, which have 2,010, 2,602, 1,492 and 1,270 rotations. The sum of sin^2(theta/2) puts the four in the same order as the sum of the angles.
- The sum of the angles has a floor of 2 t times the sum of the coefficients, 19.1 here, which second order reaches at any step count. Higher orders pay for their backward steps. Toshio et al. (arXiv:2408.14848) make the same point: their error budget depends on the 1-norm and the time, and not on the number of steps.
- The sum of sin^2(theta/2) halves when every rotation is cut in two, so on its own it rewards padding.
- Both are fine as reported figures next to a rotation count, and neither can be ranked alone.

**Public compilers add nothing at 1e-6.** On 8-qubit Hubbard, given fourth-order Suzuki, TKET leaves 416 rotations at 1e-3 and 1,816 at 1e-6, exactly those of the formula. PyZX leaves 416 at 1e-3 and did not finish at 1e-6 in the two minutes allowed. Both have more than twice the rotation depth of the parallel layout. Qiskit's default transpiler was given a finished circuit, which it rewrote with about 2.8 times the rotations at either precision. None of them changed the error by more than 1e-11.

## Keep the path or prune it

Recommendation: keep it.

- **Use:** `python cli/synth.py check-rz` (`cli/check_rz.py`, from https://github.com/unitaryfoundation/synthesis-challenge/issues/192) hands a contributor's circuit with exact rotations to the verifier through this gate set. The family tuner in `baselines/baselines.py` and this spike use it too.
- **Cost of keeping:** about 70 of the 1,504 lines of `verify/verify.py` and 20 of `verify/check_pre_commit.py` mention rotations or angles. `tests/test_rotations.py` covers them in under a second, and no sweep time is spent on them.
- **What could still go:** the command and the tuner pass gate lists in memory. The text format and its parser have no task to serve yet, and they are also the part exposed to hostile input, because a file is read before its task refuses it. Adding them back would mean reviewing again the rule of one spelling per angle.
- **Condition:** if `check-rz` is ever removed, prune the whole path. If no task on this gate set is planned by the next suite version, consider pruning the text format alone and keeping the in-memory gate.

## What this does not show

- The step counts, rotation counts and T-counts are measured. The fitted counts are upper bounds from one local search per start, at 8 qubits only.
- Formula errors come from sector-by-sector matrices. At 1e-6, the best circuit on each of the eight members and both passing fits were also checked with `verify/verify.py`, and all passed. So was the passing fit at 1e-3.
- T-counts were measured on one Heisenberg field and Hubbard at 8 qubits. At 10 qubits, Pauli-type grouping was compared only on Heisenberg field 1 at 1e-6, so another 10-qubit grouping may do slightly better elsewhere.
- Only product formulas were compared.

## What would make a retry worthwhile

- **A stated need:** someone who works with a rotation-based architecture and gives an error budget, a time and a size.
- **A size where fitting is impossible.** The suite's two 100-qubit tasks, such as `suite/tasks/lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3.json`, check a product formula by a provable bound (`verify/certified.py`). Nobody can fit against an exact unitary there, and an entry may use any product formula, so formula order can already be ranked by T-count without a new gate set. A tighter epsilon could be tried on those tasks. Neither that nor BM4, BM6 or M8 under the bound was tested here.
- **Stronger baselines at 1e-3 first.** Over Clifford+T at the present epsilon, BM4 gives 12,096 T gates on 8-qubit Hubbard, against 21,168 for the committed ancilla-free baseline and 15,978 for the one with an ancilla. On 8-qubit Heisenberg field 1 with bond blocks it gives 9,144 against 11,960. The open families gain more from this than from a new gate set.
- **Entrants in the open families.** As of today they hold only baselines, so the third reason of issue 54 stands.
- **If a family is opened anyway:** use BM6 and M8 as baselines, allow ancillas, and fix the fast-search rule first.
