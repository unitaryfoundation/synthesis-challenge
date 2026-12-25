---
title: "Pilots 1 and 2 of issue 317: Non-Clifford Fusion and halved controlled Trotter steps"
date: 2026-12-25
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3, lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, molecular-evolution.lih-8q-controlled-t0.63-eps1e-3, lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Questions

The first two pilots of https://github.com/unitaryfoundation/synthesis-challenge/issues/317:

- **Pilot 1.** Does Non-Clifford Fusion (NCF; Li, Tang, Hovland and Liu, arXiv:2510.13573, v1 of 15 Oct 2025), run as the paper specifies, give a verified circuit that moves the frontier of the Heisenberg 10q or the Hubbard 2×2 task?
- **Pilot 2.** Does the controlled Trotter step of Simon and Love (arXiv:2511.13855, v1 of 17 Nov 2025), "Halving the Cost of Controlled Time Evolution", move the frontier of the controlled LiH or the controlled Hubbard 1×4 task?

## What the papers claim, read before building

Both abstract pages were read on 2026-12-25, and both papers in their TeX source. Neither page links code, and a web search found no code for NCF.

- **NCF.** Pauli strings are grouped so that a Clifford conjugates each group onto one qubit (an anticommuting pair, or a triple whose third member is the product of the first two) or two qubits. The rotations of a group then merge into one single-qubit (or two-qubit) unitary, synthesised by Trasyn (Hao, Xu and Tannu, arXiv:2503.15843) or Synthetiq. Mutually commuting leftovers are conjugated onto distinct qubits so that their rotations run in parallel, and groups are reordered for parallelism. A sliding window of w strings bounds the search; the paper uses w = 4 for single-qubit grouping. Single-qubit NCF reports average reductions of 57.4% in T-count, 49.1% in T-depth and 49.0% in Clifford count against Rustiq+Trasyn, and 57.0%, 65.4% and 52.9% against gridsynth per rotation, over 13 benchmarks of 12 to 60 qubits (LiH, H₂O, N₂, H₂S, CO₂, 2D and 3D Ising and Heisenberg). The issue's figure of -57% T-count and -49% T-depth against Rustiq+Trasyn is right. Three caveats from the text: the error is a budget, the per-unitary threshold times the number of unitaries (0.001 per gridsynth rotation, loosened in proportion for fewer unitaries), not the error of the evolution; the grouping reorders strings, and the paper does not report the Trotter error of the reordered product; two-qubit NCF runs Synthetiq at a threshold of 0.12, which the authors call impractical for fault tolerance, so only single-qubit NCF is a candidate here.
- **Halving.** A symmetric second-order step is U₂(t) = U₁′(t/2) U₁(t/2), with U₁′ the reversed product. Leave U₁(t/2) uncontrolled and "directionally control" each rotation of U₁′(t/2): conjugate it with two CNOTs from the control (open-controlled), so it runs forwards when the control is 1 and backwards when it is 0. On control 0 the second half undoes the first, so the product is exactly the controlled U₂(t) with exact rotations. It needs 2L rotations, the count of the uncontrolled step, where the textbook controlled rotation needs two per term (4L). Higher Suzuki orders are controlled through their second-order parts. The paper gives the construction and the rotation count; it reports no T-count and no benchmark.

## Criteria, committed before any build or measurement

Known by then: the papers above, `research/kit/`, the notes of the frontier entries, and this task list. Nothing had been built or verified. A figure counts only if `cli/synth.py new ... --dry-run` printed it.

**What gets built, as each paper specifies, with the repository's tools.**

- **NCF:** single-qubit NCF with w = 4 on the task's terms in task-file order, as one sweep that a symmetric second-order formula applies forwards and backwards, with r steps. Each merged single-qubit unitary is synthesised by Trasyn (the authors' public package, if its licence allows and it reaches the precision); each lone rotation by gridsynth, as in the paper's baseline. If Trasyn cannot reach the precision the board needs, the fallback synthesises the merged unitary as Rz times an axis word (`research/kit/rotations.py`), and the note says so as a deviation from the paper.
- **Halving:** the construction above on the kit's greedy commuting groups, second order (and fourth order through its second-order parts if second order needs too many steps), every rotation a gridsynth word, with r steps.
- **Regime:** only the number of steps r and one rotation precision shared by the whole circuit are chosen against the task's error. Both are then `general`. Anything else chosen against the task makes it `instance_specific`, and the note says what.

**Go (an entry for the maintainer to decide on) if, on at least one task:**

- **G1, valid:** the receipt says `"passed": true`, under every cap.
- **G2, frontier:** no entry on the board matches or beats it on all three of T-count, T-depth and ancillas.

**The paper's own claim, checked like for like, whatever G2 gives:**

- **C1, NCF:** against the same formula and steps with one gridsynth word per Pauli rotation and no fusion (the paper's gridsynth baseline), each at the loosest shared precision that passes, NCF cuts the verified T-count by at least 28.5% (half the paper's 57.0%) on a task. Less than that on both tasks is a failure to reproduce the size of the gain at these sizes.
- **C2, halving:** the halved circuit has the same number of rotation words as the uncontrolled circuit of the same formula, steps and groups, and its verified T-count is below that of the kit's own controlled construction (two axis words per controlled rotation, `rotations.controlled`) for the same formula, steps and groups at a passing precision.

**No-go otherwise.** The note then reports, per task, the verified figures against the frontier point at the same ancilla budget and against the best `general` entry, by how much it trails, and why.

These criteria were committed on their own, in the first commit of this note, before any build.
