---
title: "Issue 317, pilots 1 and 2: Non-Clifford Fusion and halved controlled Trotter steps both verify and both lose to the frontier, by 6 to 8 times and by 25% to 57% in T-count"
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

## Setup

- **Code.** `research/kit/ncf.py` and `research/kit/halving.py` build the circuits; `spikes/issue317_pilots.py` scans step counts and tunes the precision; `tests/test_issue317_pilots.py` checks on small systems that each circuit is the product formula it claims (NCF against a direct product of exponentials in its reordered order, the halved circuit against the kit's controlled formula, with its control-0 block the identity to 1e-12).
- **Read at** `main` commit f568c2d on 2026-12-25. The figures to beat are from `cli/synth.py targets` that day; the best `general` figures are those of `research/OPEN_PROBLEMS.md` (read 2026-12-24).
- **Formula and regime.** S2, fixed before any run, except the fourth-order rows of pilot 2, added after review (below). For each circuit only the number of steps and one precision shared by every word were chosen against the task: a few step counts around the least that leaves room, then a log-scale bisection for the loosest precision that passes at 0.98 ε, as the baselines do. Every S2 circuit below is therefore `general`.
- **Rebuilding a row.** `uv run --frozen python spikes/issue317_pilots.py rows --out-dir DIR` rebuilds every row of the two tables at the precision the tuning kept, held in full in the spike's `ROWS`, and writes each gate list for `cli/synth.py new ... --dry-run`; `--only` picks rows by task, method, formula and steps, such as `--only "hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3 ncf-rzaxis S2 8"`. The precisions in the tables are rounded for reading; a rounded one can give another circuit (3.2e-5 gives 11,972 T on Hubbard 2×2, where the kept 3.223709795470626e-05 gives 11,956).
- **Receipts.** Every figure in the tables was printed by `cli/synth.py new ... --dry-run --json` on the gate list the spike wrote (`"passed": true` in each), except where a row says otherwise.
- **Machine.** One process under a 6 GB cap, on a shared machine with a load average near 40.

### Trasyn could not be used

The NCF paper synthesises each merged unitary with Trasyn. Its package is public: `trasyn` 0.3.0 on PyPI (MIT licence, https://github.com/haoty/trasyn), wheel SHA-256 `4caa911e2e9b115e3e823a738095b8e69c110f764e49ab24371a3e3753b401d7`. It was read before it was run, kept in its own directory outside the repository and run with `python -I`. It imports `psutil` only to size its sampling from free memory; a stub stood in for it, and every call passed explicit per-tensor budgets and sample counts.

On one random single-qubit unitary, on CPU (there is no GPU here), the best distance it reached was 1.6e-3, with 32 T gates (budgets 12, 12, 12 and 100 samples). Two tensors of 10 with 2,000 samples reached 4.8e-3 with 20 T and used 3.6 GB; four tensors of 12 with 50 samples gave 7.0e-3 with 44 T, as fewer samples cost more than the larger budget gains; two tensors of 13 with 2,000 samples did not finish in 15 minutes. The circuits here need about 2e-5 to 3e-5 per word. So the pilot uses the fallback named in the criteria: each merged unitary U is synthesised as Rz(α) V, with V a meet-in-the-middle axis word for U†ZU and Rz(α) a gridsynth word, each at half the precision (`ncf.rz_axis`). That costs about 5 log2(1/ε) T gates where a direct synthesis costs about 3 log2(1/ε). This is a deviation from the paper.

## Pilot 1: NCF on Heisenberg 10q and Hubbard 2×2

The grouping, run on the terms in task-file order with w = 4 after the terms the kit applies once (`groups.partition`'s rule), fuses all 20 remaining Hubbard 2×2 terms into 10 pairs, and 26 of the 37 Heisenberg terms into 13 pairs. Each Heisenberg pair joins a coupling of one bond with an anticommuting coupling of the next (once, a YY term with a field); the 11 left over (two ZZ terms and nine fields) form one commuting group. No triple occurs on either task.

| Task | Circuit | Steps | Precision | T-count | T-depth | Ancillas | Error |
|---|---|---:|---:|---:|---:|---:|---:|
| Hubbard 2×2 | NCF, axis word + gridsynth per fused unitary | 8 | 3.2e-5 | 11,956 | 11,620 | 0 | 7.29e-4 |
| Hubbard 2×2 | one gridsynth word per Pauli rotation (the paper's gridsynth baseline), at NCF's steps | 8 | 1.2e-5 | 15,726 | 15,362 | 0 | 8.00e-4 |
| Hubbard 2×2 | the same, at its own least passing steps | 7 | 1.1e-5 | 14,834 | 14,470 | 0 | 9.31e-4 |
| Hubbard 2×2 | the kit's diagonalised commuting groups | 7 | 8.0e-6 | 10,080 | 1,652 | 0 | 9.30e-4 |
| Hubbard 2×2 | frontier, `submissions/hubbard-2x2-8q-ffft-splitting-word-choice/` | | | 1,568 | 314 | 0 | |
| Hubbard 2×2 | frontier, `submissions/hubbard-2x2-8q-ffft-hamming-weight/` | | | 1,144 | 313 | 2 | |
| Hubbard 2×2 | best `general`, `submissions/hubbard-2x2-8q-qiskit-default/` | | | 23,023 | 13,341 | 0 | |
| Heisenberg 10q | NCF, axis word + gridsynth per fused unitary | 7 | 2.1e-5 | 18,705 | 6,349 | 0 | 8.96e-4 |
| Heisenberg 10q | one gridsynth word per Pauli rotation, at NCF's steps | 7 | 1.3e-5 | 26,978 | 20,776 | 0 | 9.26e-4 |
| Heisenberg 10q | the same, at its own least passing steps | 6 | 6.4e-6 | 24,186 | 18,546 | 0 | 8.40e-4 |
| Heisenberg 10q | the kit's diagonalised commuting groups | 6 | 6.4e-6 | 16,170 | 2,196 | 0 | 9.27e-4 |
| Heisenberg 10q | frontier, `submissions/heisenberg-10q-parity-blocks-word-choice/` | | | 2,952 | 507 | 0 | |
| Heisenberg 10q | best `general`, `submissions/heisenberg-10q-tket-default/` | | | 17,558 | 12,262 | 0 | |

**Verdict: no-go on both tasks.**

- **G1** holds: both NCF circuits pass, under every cap (798 and 701 dense ops against caps of 5,500 and 3,500).
- **G2** fails: the frontier point at 0 ancillas has 7.6 times fewer T gates and 37 times less T-depth on Hubbard 2×2, and 6.3 and 12.5 times on Heisenberg. The dry runs name 5 and 4 dominating entries.
- **C1** holds on Heisenberg and fails on Hubbard 2×2. At the same formula and steps, as the criterion says, NCF cuts the T-count by 24.0% on Hubbard 2×2 (11,956 against 15,726, both 8 steps) and by 30.7% on Heisenberg (18,705 against 26,978, both 7 steps), against the 28.5% set in advance; the T-depth falls by 24.4% and 69.4%. The paper reports 57.0% and 65.4% against gridsynth. The first version of this note judged C1 at different step counts, pairing NCF with the per-term circuit at its own least passing steps (7 and 6), and gave 19.4% and 22.7%; that compared the wrong circuits. Against those circuits NCF still saves 19.4% and 22.7%.
- **The verdict stays no-go,** and it rests on G2: C1 only measures the paper's claim, and the go needs G2.
- **Against `general`:** NCF beats the best `general` Hubbard 2×2 entry on both axes (48% fewer T gates). On Heisenberg it has 6.5% more T gates than the TKET entry and half its T-depth, so neither dominates the other. The kit's own commuting groups beat NCF on both tasks on both axes.

**Why it falls short, in order of size.**

- **The board already fuses more.** The Heisenberg frontier applies XX + YY and the field difference of a bond as one controlled single-qubit gate from axis words (`notes/heisenberg-10q-parity-blocks-word-choice.md`), with 73 non-Clifford gates in all where NCF has 253 words. The Hubbard 2×2 frontier diagonalises the hopping with a fermionic Fourier transform. NCF's anticommuting pairs are a weaker form of what these entries already do.
- **The stand-in synthesiser.** A fused word costs about 78 T gates on Hubbard 2×2 (11,956 T over 145 fused unitaries and 8 rotations), where a gridsynth rotation in the per-term circuit costs 54 at a tighter precision. A synthesiser at 3 log2(1/ε) would make a fused word cost about one rotation word; that would put the Hubbard 2×2 circuit near 7,000 to 7,500 T gates. This is an estimate from the word counts, not a verified figure; it is still 4.5 to 5 times the frontier.
- **Reordering costs a step.** The grouping pulls together strings that are not neighbours, which changes the product. Its formula error is larger than the task-order product's at the same step count (8.5e-4 against 6.5e-4 at 7 steps on Hubbard 2×2, 6.1e-4 against 4.8e-4 on Heisenberg), so NCF needs one more step on both tasks: 8 against 7, and 7 against 6. That step is why NCF saves 24.0% and 30.7% at equal steps but 19.4% and 22.7% against each circuit at its own least steps.
- **Depth.** A fused group's Clifford frame spans the qubits of both strings, and the paper's reordering only pulls up groups on disjoint qubits, so on Hubbard 2×2 the T-depth is 97% of the T-count. The kit's diagonalised groups run a whole set of rotations in parallel.
- **Sizes.** The paper's benchmarks have 12 to 60 qubits and 79 to 16,121 strings, and count error as a per-unitary budget; here a whole 8- or 10-qubit task is checked in the exact norm.

## Pilot 2: halved controlled steps on LiH and Hubbard 1×4

Three variants, all S2 over the kit's greedy commuting groups with gridsynth words: the construction applied to the whole circuit, which is one palindrome (`halving`); the paper's figure, each step controlled on its own (`halving-step`); and, for comparison, the kit's controlled construction, where each controlled rotation is two axis words (`rotations.controlled`).

| Task | Circuit | Steps | Precision | T-count | T-depth | Ancillas | Error |
|---|---|---:|---:|---:|---:|---:|---:|
| LiH, controlled | halving, whole circuit | 1 | 5.9e-5 | 9,438 | 3,028 | 0 | 9.71e-4 |
| LiH, controlled | the kit's controlled rotations | 1 | 2.8e-5 | 12,136 | 3,851 | 0 | 9.30e-4 |
| LiH, controlled | frontier, `submissions/lih-8q-orbrot-duhamel-mitm/` | | | 7,082 | 1,090 | 0 | |
| LiH, controlled | best `general`, `submissions/lih-8q-qiskit-default/` | | | 19,274 | 13,591 | 0 | |
| Hubbard 1×4, controlled | halving, whole circuit | 8 | 1.9e-5 | 9,492 | 1,780 | 0 | 8.98e-4 |
| Hubbard 1×4, controlled | halving, each step on its own | 8 | 9.1e-6 | 14,646 | 2,688 | 0 | 7.27e-4 |
| Hubbard 1×4, controlled | the kit's controlled rotations | 8 | 1.3e-5 | 11,654 | 2,257 | 0 | 9.61e-4 |
| Hubbard 1×4, controlled | halving, whole circuit, O4 (added after review) | 1 | 5.5e-5 | 5,854 | 1,092 | 0 | 7.49e-4 |
| Hubbard 1×4, controlled | halving, whole circuit, S4 (added after review) | 1 | 5.8e-5 | 5,862 | 1,096 | 0 | 9.12e-4 |
| Hubbard 1×4, controlled | the kit's O4 recipe, controlled rotations (`fieldnotes/2026-12-24-baseline-headroom.md`, not filed) | 1 | 3.2e-5 | 7,108 | 1,349 | 0 | 6.51e-4 |
| Hubbard 1×4, controlled | frontier, `submissions/hubbard-1x4-8q-dst-splitting-mitm/` | | | 2,520 | 566 | 0 | |
| Hubbard 1×4, controlled | frontier, `submissions/hubbard-1x4-8q-dst-hamming-weight/` | | | 2,324 | 550 | 1 | |
| Hubbard 1×4, controlled | best `general`, `submissions/hubbard-1x4-8q-tket-default/` | | | 19,572 | 11,550 | 0 | |

With exact rotations each variant has exactly the error of the kit's controlled S2 at the same steps (4.4e-4 at one step on LiH, 7.4e-4 at eight on Hubbard 1×4). On Hubbard 1×4, S2 over the greedy groups needs 8 steps; 9 and 10 steps of the whole-circuit variant cost 10,612 and 11,828 T gates. Applying the middle factor once as a controlled factor instead of in two halves (`middle="controlled"`) gives 9,414 T gates and T-depth 2,998 on LiH, by the kit's own check (`errors.check`), not run through `new`; the same variant on Hubbard 1×4 was not finished.

**Verdict: no-go on both tasks; the paper's claim holds.**

- **G1** holds: all circuits pass, under every cap (449 and 491 dense ops for the two `halving` circuits, against caps of 1,500 and 2,500).
- **G2** fails: the frontier at 0 ancillas has 25% fewer T gates and 64% less T-depth on LiH, and 73% fewer T gates and 68% less T-depth than the S2 circuit on Hubbard 1×4 (57% and 48% than the fourth-order ones below).
- **C2** holds: the whole-circuit variant has 209 rotation words on LiH against 204 for the uncontrolled S2 of the same groups and step, and 193 against 176 on Hubbard 1×4. The extra words are the control's phase, the middle factor applied in two halves and the terms applied once, also in two halves. The kit's controlled construction needs two axis words per rotation; against it, the halved circuit has 22.2% (LiH) and 18.6% (Hubbard 1×4) fewer T gates, and 21.4% and 21.1% less T-depth.
- **Per step or whole circuit:** controlling each step on its own, as the paper's figure draws it, leaves the boundary between steps unmerged (273 words against 193) and costs 54% more T gates on Hubbard 1×4. On LiH, at one step, the two are the same circuit.
- **Against `general`:** both whole-circuit circuits have about half the T gates of the best `general` entry of their task (9,438 against 19,274, and 9,492 against 19,572), with far less T-depth; the dry runs list 9 and 10 entries each beats. They are still dominated, so by `AGENTS.md` they are not worth filing.

**Added after the review of PR 329.**

- **Fourth order on Hubbard 1×4.** The criteria allow fourth order when S2 needs too many steps, and S2 needs 8 here. The whole-circuit construction on O4 at one step gives 5,854 T gates and T-depth 1,092. That is still dominated: the frontier at 0 ancillas has 57% fewer T gates and 48% less T-depth, so G2 fails again. It has 70% fewer T gates than the best filed `general` entry. It also has 17.6% fewer T gates and 19.0% less T-depth than the kit's unfiled O4 run with controlled rotations (7,108 / 1,349 in `fieldnotes/2026-12-24-baseline-headroom.md`), the same gain as at S2. The S2 row alone understated the method: the halved S2 circuit (9,492 / 1,780) is dominated by that kit O4 run. S4, the fourth order the criteria named ("through its second-order parts"), gives 5,862 T gates and T-depth 1,096 at one step, almost the same circuit cost, and is `general` by the criteria as committed.
- **Their regime.** O4 at one step is the kit's `general` recipe of `fieldnotes/2026-12-24-baseline-headroom.md`. That note fixed it in advance from held-out chains, and it is applied unchanged here, with only the precision tuned, so the circuit is `general`; it was added after the first measurements, at the review's suggestion. S4 at one step is what the criteria named, so it is `general` without that argument.
- **The general share on Hubbard 1×4** goes from that note's 46% / 73% to 56% / 81% of the log-factor between the best baseline (17,166 / 16,728) and the frontier.
- **LiH.** The halved S2 circuit (9,438 / 3,028 / 0) dominates every `general` entry on LiH (the Qiskit, TKET and PyZX defaults) and both baselines, as its dry run lists. On the headroom note's log scale, with the best baseline at 19,688 / 14,998 and the frontier at 7,082 / 1,090, the general share on LiH goes from 2% / 10% to 72% / 61%. For LiH, this supersedes that note's sentence "On the molecular tasks, general methods have not moved at all"; the older note itself is unchanged. On LiH the same O4 recipe is no help: at one step it needs 43,622 T gates by the kit's check, and its receipt fails the task's cap of 1,500 dense ops (2,069). It is still not filed: `submissions/lih-8q-orbrot-duhamel-mitm/` dominates it.

**Why it falls short.**

- **The board's controlled rotation is already cheap.** The paper halves against a controlled rotation built from two half-angle rotations, 6 log2(1/ε) T gates. The kit, and both frontier entries, build it from two axis words, about 4 log2(1/ε), so there was at most a quarter to gain over them, and the pilot measured 19% to 22%.
- **The frontier circuits are not palindromes.** The construction needs the second half to undo the first on control 0. The LiH frontier applies its five off-diagonal cliques once each, in one sweep, and the Hubbard 1×4 frontier uses an asymmetric 4V + 3T splitting. Made symmetric, either would apply most terms twice.
- **Structure, not control, sets these frontiers.** Both frontier entries spend their gain on an uncontrolled basis change (an orbital rotation on LiH, a sine transform on Hubbard 1×4) that cuts the number of controlled rotations to 122 and 34, where the halved S2 circuits have 209 and 193 words.
- **Both branches carry word error.** The kit's controlled rotations are exactly the identity on control 0. In the halved circuit the 0 branch is the identity only with exact rotations; with words both branches have error, which the precision must cover.

## What would make a retry worthwhile

- **NCF:** a single-qubit synthesiser that reaches 1e-5 at about 3 log2(1/ε) T gates (Trasyn on a GPU or with far more memory, or a meet-in-the-middle search in SU(2)); a grouping that pairs only strings whose reordering leaves the product unchanged, or that measures the reordered formula's error before it commits; and fusing pairs inside diagonalised commuting groups instead of in place of them. Even then the estimate above stays several times the frontier on these two tasks, where the frontier entries already fuse more.
- **Halving:** a palindromic splitting with as few factors as the frontier's, on the frontier's basis change. A gridsynth word at about 1e-4 costs 38 to 42 T gates by the figures of `notes/hubbard-1x4-8q-dst-splitting-mitm.md`, against 40 to 52 for its controlled rotations, so the gain would be a few percent of the rotations unless the symmetric splitting also needs fewer factors. On tasks where the best entry still uses two rotations per controlled rotation, the construction pays as the paper says.
- **Trotter error untouched.** Both methods leave the product formula's error as it is, which is what decides the step count on Hubbard 2×2, Heisenberg and Hubbard 1×4.

No submission was opened: no circuit here moves a frontier.
