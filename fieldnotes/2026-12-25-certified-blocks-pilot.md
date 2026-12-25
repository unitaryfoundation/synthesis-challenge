---
title: "Certified local blocks are sound and cut the T-count of the 100-qubit chains by 45% to 49% and their T-depth by half or more, with 50 ancillas: a go for #279"
date: 2026-12-25
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/279: can an entry for one of the two 100-qubit chain tasks give each factor of its product formula as Clifford+T circuits on disjoint small blocks, with local ancillas, instead of one word per rotation? The verifier would check each distinct block by dense simulation against the exponential of its own declared part of H, and the certified error would be the commutator bound of `verify/certified.py` plus the sum of the block errors. Is that sound, does it lower T-count or T-depth at the same epsilon, and what does it cost to check?

## Go/no-go criteria, fixed before any measurement

This section was committed on its own, in the first commit of this pull request, before the spike was written and before anything was built or measured.

**Known by then.** The text of issue 279. `verify/certified.py` as it stands on `main` at f568c2d: the bound's theorem (S'(s) = -i F(s) S(s), and |S - e^{-iHt/r}| at most the integral of |F(s) - Ht/r|), `structure()`, `certify()` and the formula format. The certified tuner `tune_certified` and the groupings of `split_terms` in `baselines/baselines.py`. `fieldnotes/2026-12-24-relevance-and-scale.md`, which proposes certified local blocks, and `fieldnotes/2026-12-24-patch-norm-bound-pilot.md`. The committed entries of the two tasks, read from their files:

- **Heisenberg chain:** `submissions/baseline-heisenberg-chain-100q-suzuki4-certified/` (12 steps, 2,635 rotations a step, T = 2,558,232, T-depth 42,264), `submissions/baseline-heisenberg-chain-100q-bm4-certified/` (7 steps, 3,132 rotations a step, T = 1,654,072, T-depth 27,230), and the frontier entry `submissions/heisenberg-chain-100q-fitted-splitting/` (6 steps, T = 1,567,248, T-depth 25,968). All three use the even-odd grouping, with the field as its own group, and about 75 T gates a rotation.
- **Hubbard chain:** `submissions/baseline-hubbard-chain-100q-suzuki4-certified/` (16 steps, 2,310 rotations a step, T = 3,018,176, T-depth 96,576) and `submissions/baseline-hubbard-chain-100q-bm4-certified/` (9 steps, 2,752 rotations a step, T = 2,041,632, T-depth 65,376, the frontier).
- **Both tasks** have `max_ancillas` 0 today.

Also known, from reading the code and not measured: the small chain families already have entries that put the three equal rotations of a Heisenberg bond into one rotation on the AND of its two qubits, through one clean ancilla (`_bond_layer` in `baselines/baselines.py`), and that share equal rotations by Hamming-weight phasing (`_equal_rotations`). The bond blocks of those families, with the field inside the bond, need axis words, and `baselines/axis_words.py` stops at 38 T gates a word, about 2 log2(1/delta) T, so at delta of about 2^-19. The certified entries use words near 1e-8.

**Planned constructions.** All keep the factors of a committed certified baseline (same grouping, middle group and formula) and change only how a factor is compiled, so the formula bound is the one the verifier computes today:

- **Heisenberg, bond AND-blocks:** each bond XX + YY + ZZ of a bond factor as one block of two qubits and one local ancilla, one rotation instead of three; the field terms stay one rotation each.
- **Hubbard, on-site AND-blocks and hopping blocks:** each on-site term as one block of two qubits and one ancilla, one rotation instead of three; each bond of a hopping factor (four equal rotations) as one block with a full adder on a local ancilla, three rotations instead of four.
- **If time allows:** larger Hamming-weight blocks on the Hubbard chain, and the two-group bond blocks with the field inside the bond, which the theorem allows (the terms of a block need not commute) but which need axis words at a precision `baselines/axis_words.py` does not reach.

**The format the spike checks.** An entry is r steps of one step, each factor a list of block placements. A block has n system qubits, m local ancillas, a declared Hamiltonian (Pauli strings on its n qubits with real coefficients, no identity) and a Clifford+T gate list on its n + m qubits. A placement maps the block's system qubits to distinct qubits of the task and its ancillas to ancilla qubits above them. One factor's B_k is the sum of the declared Hamiltonians of its placements, mapped. A single-rotation term is the special case of a one-term block.

**S, soundness. Required for a go.**

- **S1, the argument.** The note writes out why the certified error bounds the clean-ancilla, phase-invariant distance of the whole circuit from e^{-iHt}: that the bound's theorem needs only each factor to equal e^{-iB_k}, never that B_k's terms commute (checked line by line against `formula_bound` and `_expansion`); that disjoint system supports make e^{-iB_k} the product of the blocks' exponentials; that block errors add up across blocks, factors and steps; and what an ancilla must satisfy, with its error measured on the whole block, ancilla included. A gap that cannot be closed is a no-go.
- **S2, the check.** On chains of 6 to 10 qubits of both models, with block entries that use ancillas, at several step counts, the spike's certified error is at least the exact clean-ancilla, phase-invariant distance of the whole assembled circuit (system and every ancilla, simulated densely by `verify.simulate_isometry`) from e^{-iHt}. One violation is a no-go.

**T, tests. Required for a go.** `tests/test_certified_blocks.py` shows that the spike accepts a correct block entry for each of the two 100-qubit tasks (or, if the full bound is too slow for a test, a correct entry on a smaller member of each model plus the measured 100-qubit entries below), and refuses: a wrong block (a gate changed); a dirty local ancilla; two blocks of one factor whose system qubits overlap; a block whose circuit is exact for some other Hamiltonian than the one it declares; and declared parts that do not add up to H.

**G, a measured gain.** On at least one of the two tasks, a block entry that the spike certifies at a certified error of at most 0.98 epsilon (the headroom of the baselines) has a T-count, or a T-depth, at least 10% below that of the committed baseline with the same formula. The note also compares it with the task's best committed entry, and reports its ancillas, which are a ranked axis: an entry with ancillas does not dominate one without.

- A gain of at least 10% counts towards a go.
- A gain above 0 but below 10% makes at most a weaker go: the format would let the methods of the small tasks in, but would not change the board's figures much, and the maintainers would weigh a trusted change against that.
- No gain on either task, on either axis, is a no-go: a trusted change to `verify/` is not worth it for figures that do not move.

**C, cost. Required for a go.** On the measured 100-qubit block entries, the work the blocks add (structure checks, one dense simulation per distinct block, and the sums) takes at most 10% of the time of the entry's formula bound on this machine, single process, with at most 1 GB of peak memory for the block part.

**Verdict rule.** Go if S1, S2, T, C and G (at least 10%) hold. Weaker go if S1, S2, T and C hold and the gain is above 0 but below 10%. No-go otherwise.

## Verdict in brief

- **Go.** S1, S2, T, C and G hold, G with gains far above the 10% threshold.
- **Sound.** The bound's theorem never uses that a factor's terms commute (S1), and on 76 small cases with ancillas the certified error was 1.9 to 121 times the exact error of the whole circuit, never below it (S2).
- **The gain, tuned, at the baselines' headroom (certified error at most 0.98 epsilon):** on the Heisenberg chain, BM4 with bond AND-blocks takes T = 838,320 and T-depth 13,454, 49% and 51% below the BM4 baseline and 47% and 48% below the frontier entry. On the Hubbard chain, BM4 with on-site and hopping blocks takes T = 1,125,990 and T-depth 17,982, 45% and 72% below the BM4 baseline, which is the frontier. Both use 50 ancillas.
- **Without retuning,** the committed entries themselves, with only their bonds (and on-site terms) rewritten as blocks at their own steps and word precision, lose 36% to 40% of their T gates and 48% to 70% of their T-depth, and their certified error falls.
- **Cheap to check.** The blocks take 0.1% to 6.7% of the time of the formula bound, 0.1 to 4.3 s here against 52 to 98 s, and a few kilobytes of dense arrays. The whole check ran within 270 MB.
- **The cost is ancillas.** Both tasks have `max_ancillas` 0. One ancilla is enough for the T-count gain; the T-depth gain needs about 25 to 50.
- **Not done here:** the two-group bond blocks with the field inside the bond, and larger Hamming-weight blocks. A go needs a proven rounding allowance for the dense block check, and changes to trusted code listed at the end.

## Setup

The script is `spikes/certified_blocks.py`, tested in `tests/test_certified_blocks.py`. It uses `verify/certified.py`, `verify.simulate_isometry`, `verify.phase_invariant_isometry_error`, `verify.count_resources` and the circuit pieces of `baselines/baselines.py` as they stand on `main` at f568c2d; nothing under `verify/`, `baselines/` or `suite/` changed.

- **Entries.** As in the criteria: blocks with declared terms and gates, placed on the task's qubits and on ancillas numbered from 100. `certify()` runs `structure()`, then the dense error of each distinct block, then `certified.formula_bound` on the factors, with the task's `max_work`. `dumps()` and `parse()` give a text form, used here only to measure its size and to check that it round-trips.
- **One change from the planned format.** Two placements of a factor may share a system qubit if every declared string of one commutes with every declared string of the other. That is exactly today's rule for one-term blocks, so the committed entries are block entries as they stand; blocks whose strings do not commute with a neighbour's must be disjoint, and the overlap test refuses exactly that.
- **Constructions.** Each keeps the factors of `b.certified_formula` (grouping even-odd or even-odd-hopping, a middle group, BM4 or fourth-order Suzuki), so the formula bound is the verifier's:
  - **Heisenberg bond AND-block** (`b._bond_layer` with one ancilla): XX + YY + ZZ of a bond is, after a CNOT and an H, a phase on |11>, made by one rotation on the AND of the two qubits: 8 T gates and one word instead of three words. The field terms keep one word each.
  - **Hubbard on-site AND-block:** -(1/2)(Z_up + Z_down) + (1/2) Z_up Z_down is a phase on |11>, again one word and 8 T gates instead of three words.
  - **Hubbard hopping block** (`b._hopping_layer` with one ancilla): the four hops of both spins on one bond, after a CZ and two Givens frames, are four rotations of one size; a full adder on the ancilla turns three of them into two (Hamming-weight phasing), so three words and 8 T gates instead of four words.
- **Tuning** (`tune`): for every choice of the group in the second position (`middle`), the bound's rows once (they are those of the plain formula), then the two or three most promising step counts and a bisection on one word precision for all words, as `b.tune_certified` does, with the dense block errors in place of word errors. The chosen entry is then certified in full: the bound recomputed at its own steps, every distinct block simulated.
- **Machine.** One process, one BLAS thread, under a 6 GB cap, on a shared 8-core machine with a load of 25 to 40 and other pilots' jobs. Times are only relative; work units are exact.

## S1: why the certified error bounds the circuit's error

Write H' = Ht/r without its identity term (a phase), S = e^{-iB_K} ... e^{-iB_1} for one step, and B_k for the sum of the declared Hamiltonians of factor k's placements.

- **The formula's error needs nothing inside a factor.** With S(s) = e^{-isB_K} ... e^{-isB_1}, the product rule gives S'(s) = -i F(s) S(s) with F(s) = B_K + e^{-isB_K} B_{K-1} e^{isB_K} + ..., for any Hermitian B_k. Then d/ds (e^{isH'} S(s)) = i e^{isH'} (H' - F(s)) S(s), so |S - e^{-iH'}| is at most the integral over [0, 1] of |F(s) - H'|. `_expansion` in `verify/certified.py` builds F factor by factor: each new factor B adds B to row 0 and conjugates the rows so far by e^{-isB}, expanded as the series of ad_B = -i[B, .] (`_commutator(B, X)` computes -i[B, X] for the whole sum B). Where the expansion stops, at m + q = order, the Taylor remainder of the conjugation is at most s^q / q! times |ad_B^q X_m|, since ad_B commutes with conjugation by e^{-isB}, which keeps norms; later conjugations keep norms too, so the piece is taken once into `rest`. The norm is the Pauli 1-norm, at least the spectral norm of any operator. The rounding allowance (`_weight`, the growth 2 w k) is derived string by string. Nowhere is it used that B_k's strings commute. `structure()` refuses non-commuting terms only because today a factor is realised as the product of its rotations.
- **A factor is the product of its blocks' exponentials.** If two placements of a factor act on disjoint system qubits, their declared Hamiltonians commute; if they overlap but every string of one commutes with every string of the other, they commute too. Either way e^{-iB_k} is the product of the e^{-iH_b}, in any order. A block whose strings do not commute with a neighbour's is refused (`structure()` in the spike); a block's own strings may fail to commute with each other.
- **Block errors add up, ancillas included.** Let P project every ancilla onto |0>, U_b be a placed block's circuit (identity elsewhere), and V_b = e^{i phi_b} e^{-iH_b} tensor the identity on ancillas, with phi_b the block's best phase. The block's error delta_b is |(U_b - V_b) P_b|, with P_b the projector of its own ancillas onto |0>: the clean-ancilla isometry norm of `verify.phase_invariant_isometry_error`, which counts the leaked part, so a block that leaves its ancilla dirty gets an error of order 1. Since P is at most P_b and every V commutes with P, the telescoping sum U_N ... U_1 P - V_N ... V_1 P = sum_j U_N ... U_{j+1} (U_j - V_j) P V_{j-1} ... V_1 P has norm at most the sum of the delta_j, across blocks, factors and steps. V_N ... V_1 is a phase times S^r tensor the identity on ancillas, and |S^r - e^{-iHt}| is at most r |S - e^{-iH'}|. So r (formula bound + the sum of the block errors) bounds min over phi of |C P - e^{i phi} e^{-iHt} tensor |0>|, the metric the verifier uses for every circuit with ancillas.
- **What an ancilla must satisfy.** It starts in |0> once, for the whole circuit. A block may assume its ancillas are |0> on entry and must return them, to within its measured error; the error is that of the whole block's isometry, never of its system part alone. An ancilla is never a system qubit, and two blocks may share one, in which case they run one after the other. Nothing else about ancillas is needed: reuse across factors and steps is covered by the telescoping sum.
- **What is not proven here.** The floating-point error of the dense simulation and of e^{-iH_b} is covered by `block_slack()`, about 1e-12 plus 1e-14 per gate, which is generous for blocks of at most 12 qubits but has no proof. The bound's own arithmetic keeps the allowance of `verify/certified.py`.

No gap was found. S1 holds.

## S2: the certified error against the exact error

`python spikes/certified_blocks.py soundness`. Disordered Heisenberg chains (t = 0.4) and Hubbard chains (t = 0.97) of 6, 8 and 10 qubits, fourth-order Suzuki and BM4, 1 to 3 steps, words at precisions 1e-2 to 1e-4, with one ancilla a block on 6 qubits (3 ancillas) and the ancillas shared, so blocks run one after another, on 8 qubits (2) and 10 qubits (1). The exact error is that of the whole assembled circuit, every ancilla included, simulated by `verify.simulate_isometry` and measured by `verify.phase_invariant_isometry_error` against e^{-iHt}.

- **76 cases, no violation.** Certified over exact error: 1.94 to 66 on Heisenberg 6 qubits, 1.97 to 106 on 8, 2.56 to 121 on 10; 1.96 to 50, 2.15 to 58 and 3.14 to 113 on Hubbard. The smallest margin, certified minus exact, was 6.5e-3.
- **Where the blocks dominate** (35 cases, mostly at precision 1e-2), the ratio is 1.94 to 9.4: the block errors add up with little loss, and the loose cases are those where the formula bound dominates, as on the committed entries.

**S2 holds.**

## T: the tests

`tests/test_certified_blocks.py`, 18 tests in about 27 s here:

- **The verifier reproduced.** One-term blocks made from a formula of `b.certified_formula` give the verifier's formula bound and work to the last bit, its T-count and T-depth, and block errors within 1e-9 of its word errors. On the two committed BM4 entries at 100 qubits (`reproduce`, run once by hand), work, T-count and T-depth agree exactly and the formula bound to 3e-14 relative: that run scaled H by 1 / r where the verifier multiplies by the rounded 1 / r, which the spike now does too. The dense errors of all 21,924 and 24,768 one-term blocks, recomputed after the change of phase search described at the end, add up to within 0.02% and 0.06% of the verifier's word errors, the difference being the spike's slack.
- **Accepted:** a block entry for each model at 6 qubits, which also bounds the exact error and has fewer T gates than the plain entry with the same factors; its text form round-trips; and, for each of the two committed 100-qubit BM4 entries, the same entry with its bonds and sites as blocks has the committed factors exactly and less block error than the words it replaces, so it passes the bound the verifier already computed. Its full certificate is in the measurements below.
- **Refused:** a block with one T changed to its inverse (both models); an ancilla flipped at the end (both models, leakage 1); a bond block whose AND is never uncomputed (leakage at least 0.5); an ancilla placed on a system qubit; a block that shares a system qubit with another whose strings do not commute with its own; a block whose circuit is exact for its terms at 1.5 times their coefficients; a block whose circuit matches its declaration but whose declared coefficients are 1.2 times the task's (the formula bound grows ninefold); and a factor with one bond left out.

**T holds.**

## G: the gain

### The committed entries, with blocks and nothing else changed

`python spikes/certified_blocks.py upgrade <id>`: each committed entry with every bond (Heisenberg) or every site and bond (Hubbard) of a factor rewritten as one block, its words at the entry's own rotation precision (for `submissions/heisenberg-chain-100q-fitted-splitting/`, which has no recipe, the largest error of its words, 5.2e-9), the field terms keeping their committed words, the steps unchanged. Every certificate is computed in full.

| entry | steps | T-count | T-depth | certified error | formula bound | block error |
|---|---:|---:|---:|---:|---:|---:|
| `submissions/baseline-heisenberg-chain-100q-suzuki4-certified/` | 12 | 2,558,232 to 1,542,936 (-39.7%) | 42,264 to 21,240 (-49.7%) | 8.913e-4 | 7.670e-4 | 1.243e-4 |
| `submissions/baseline-heisenberg-chain-100q-bm4-certified/` | 7 | 1,654,072 to 1,011,220 (-38.9%) | 27,230 to 13,888 (-49.0%) | 8.283e-4 | 5.814e-4 | 2.469e-4 |
| `submissions/heisenberg-chain-100q-fitted-splitting/` | 6 | 1,567,248 to 958,536 (-38.8%) | 25,968 to 13,368 (-48.5%) | 9.619e-4 | 9.265e-4 | 3.53e-5 |
| `submissions/baseline-hubbard-chain-100q-suzuki4-certified/` | 16 | 3,018,176 to 1,932,288 (-36.0%) | 96,576 to 28,800 (-70.2%) | 8.411e-4 | 7.279e-4 | 1.132e-4 |
| `submissions/baseline-hubbard-chain-100q-bm4-certified/` | 9 | 2,041,632 to 1,302,696 (-36.2%) | 65,376 to 19,458 (-70.2%) | 9.106e-4 | 8.520e-4 | 5.86e-5 |

All five pass, with 50 ancillas each, and every certified error falls: from 9.337e-4, 9.474e-4, 9.990e-4, 9.371e-4 and 9.648e-4 in the order of the table, since the rewritten part has fewer words.

### Tuned

`python spikes/certified_blocks.py tune <task> <formula>`, every choice of `middle` tried. This departs from the planned constructions in one respect: the grouping and the formula are the baselines', but the group in the second position is chosen again, so the formula bound is not the baselines' bound at the same steps (it is still the verifier's bound, computed in full on the factors). The rewritten entries above are the like-for-like comparison.

| task, formula | group met most often | steps | word precision | T-count | T-depth | ancillas | certified error | formula bound | block error |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Heisenberg, BM4 with bond AND-blocks | odd bonds | 7 | 9.12e-8 | 838,320 | 13,454 | 50 | 9.464e-4 | 6.109e-4 | 3.355e-4 |
| Hubbard, BM4 with on-site and hopping blocks | on-site | 9 | 4.67e-8 | 1,125,990 | 17,982 | 50 | 9.730e-4 | 7.730e-4 | 2.000e-4 |

Against the committed entries with the same formula: on the Heisenberg chain, T-count -49.3% and T-depth -50.6% against `submissions/baseline-heisenberg-chain-100q-bm4-certified/` (1,654,072 and 27,230), and -46.5% and -48.2% against the frontier entry `submissions/heisenberg-chain-100q-fitted-splitting/` (1,567,248 and 25,968), which uses no blocks and a fitted splitting. On the Hubbard chain, -44.8% and -72.5% against `submissions/baseline-hubbard-chain-100q-bm4-certified/` (2,041,632 and 65,376). Both need the same number of steps as their baseline. With half the words a step, each word gets more of the error budget and can be looser (9.1e-8 against 5.1e-8, and 4.7e-8 against 1.2e-8), which saves a few more T gates a word.

The `middle` parameter of `b.certified_groups` puts a group in the second position of the symmetric formula, which it meets most often. The baselines put the Heisenberg field there, as the group with the fewest rotations; with bonds at a third of their cost the odd bonds are now the cheapest group, and the tuner puts them there and the field in the centre. On the Hubbard chain it puts the on-site blocks there, one word a site, instead of the odd hops. A step then holds 1,538 words on the Heisenberg chain against 3,132, and 1,557 against 2,752 on the Hubbard chain.

### Ancillas

Ancillas are a ranked axis, and both tasks allow none today. Any number of ancillas from 1 up gives the same T-count and the same certified error, since blocks that share an ancilla run one after another; only T-depth changes. For the tuned BM4 entries, with the ancillas given out in turn within each factor:

| ancillas | Heisenberg T-depth | Hubbard T-depth |
|---:|---:|---:|
| 50 | 13,454 | 17,982 |
| 25 | 23,660 | 26,334 |
| 10 | 54,278 | 70,650 |
| 5 | 105,308 | 131,670 |
| 1 | 507,136 | 653,922 |

So with 25 ancillas the Heisenberg entry still has 13% less T-depth than the BM4 baseline and 9% less than the frontier entry, and the Hubbard entry 60% less than its frontier. A smarter layout would do better at few ancillas; none was tried.

**G holds** on both tasks and both axes, at 45% to 49% in T-count and 51% to 72% in T-depth with 50 ancillas, against a threshold of 10%.

## C: the cost of checking

Seconds for the blocks (structure, one dense simulation per distinct block, sums) against seconds for the formula bound, in the same run:

- **Tuned Heisenberg BM4:** 404 distinct blocks, 1.3 s against 72.2 s (1.8%).
- **Tuned Hubbard BM4:** 23 distinct blocks, 0.18 s against 98.4 s (0.2%).
- **The rewritten committed entries:** 0.1% to 6.7%. The largest, 4.3 s against 63.2 s, is the Heisenberg BM4 entry with its 1,209 distinct blocks, nearly all field words, each a one-qubit block of its own; checking one-term blocks by their 2x2 word error, as the verifier does today, would take that to almost nothing.
- **Memory:** the largest block is 4 system qubits and 1 ancilla, so its dense array has 32 x 16 entries; all the distinct blocks of an entry together hold at most 8,832. Peak memory of the whole process, bound included, was 227 to 268 MB.
- **File size:** 28 KB to 1.0 MB in the spike's text form, against 547 to 742 KB for the committed files, and under the 8 MiB cap of `verify/layout.py`.

**C holds.**

## Verdict: go

S1, S2, T, C and G hold, so by the rule fixed above this is a go. Letting the factors of a certified entry be checked blocks halves the T-count and T-depth of the two 100-qubit chains with methods the small tasks already use, under the same proof, at a check cost that is small next to the bound.

Two cautions for the maintainers. The gain comes with ancillas, so it moves the board only if the tasks allow some, and it does not dominate the existing entries, which use none. And the gain is mostly the AND trick on bonds and sites with equal coefficients: the disordered field of the Heisenberg chain gets nothing from it: it keeps one word a term, 600 of a step's 1,538 words in the tuned entry (1,200 of 3,132 in the BM4 baseline, where it sits in the second position).

## What a go would need in trusted code

A maintainer's pull request, with a code owner's review and a re-pinned `verify/validator_manifest.json`. Nothing here was changed.

- **`verify/certified.py` and its format.** A second artifact kind next to `synthesis-formula 1`, or a version 2 of it, in the shape of `dumps()` in the spike: block definitions (system qubits, ancillas, declared terms, one line of gates) and, per factor, placements (block, system qubits, ancillas). A one-term block that is a Clifford frame around one word is today's term line, so the existing entries can stay in version 1. `structure()` gains the rules of the spike's `structure()`: a cap on the qubits of a block (12 in the spike; 10 would do for everything measured here), on distinct blocks and on gates, placements whose system qubits overlap only where every declared string commutes, ancillas above the task's width and below its cap. `certify()` adds the dense error of each distinct block, times its placements, to the word errors; `resources()` takes the T-count and T-depth of each block from `count_resources` and lays placements out as terms are laid out today, ancillas included.
- **numpy in the certified path.** The block check uses `verify.simulate_isometry` and `verify.phase_invariant_isometry_error`, which the verifier already trusts for every small task. `verify/certified.py` is stdlib only today, so either the block check lives in `verify/verify.py` or that promise changes.
- **A proven rounding allowance for the blocks.** The spike's `block_slack()` is a guess with a wide margin. A go needs a proof, or an exact computation: a block of Clifford+T gates has entries in Z[1/sqrt 2, i], so a block of at most 10 qubits can be multiplied out exactly, and only e^{-iH_b} then needs a rigorous enclosure.
- **The phase search.** The verifier's phase search works on a Gram form and loses digits at errors near 1e-8 (the error it reports stays an upper bound). The spike also tries the phase of the overlap's trace; on the committed Hubbard BM4 entry that took the sum of the dense errors from 12% above the verifier's 2x2 word errors to 0.06% above, which is the spike's slack.
- **Work.** Count dense entries (2^(n+m) times 2^n per gate of each distinct block) in the task's work cap, or give blocks their own cap.
- **The two tasks.** `max_ancillas` is 0 on both. A block entry needs it raised, which changes `suite/tasks/`, `suite/suite.json` and the suite version; ancillas are a ranked axis, so an entry with 50 ancillas lands in its own cell of the frontier and dominates no entry without.
- **`schemas/`, `SUBMIT.md` and `site/`.** The new artifact kind, how to write one, and the task pages ("one word per rotation, no ancillas" becomes "blocks of at most ... qubits, each checked densely").
- **Tests.** Those of `tests/test_certified_blocks.py`, against the trusted functions, plus a red-team pass in the style of `tests/hostile.py`.

## What was not verified

- `block_slack()` is a guess with a wide margin, not a proof, and the dense simulation is in doubles. The bound keeps the rounding allowance of `verify/certified.py`.
- The soundness check stops at 10 qubits with one ancilla; at 100 qubits only the parts are checked, which is what the argument needs, but the whole circuit was never simulated.
- The tuner is a sketch of `b.tune_certified`: one precision for every word, three candidates. A per-block precision, as on the small tasks, was not tried.
- Only BM4 was tuned with blocks. The fourth-order Suzuki entries were rewritten with blocks (the table above) but not retuned: those runs waited too long for the shared machine and were stopped.
- Not built: the two-group Heisenberg bond blocks with the field inside the bond, which the theorem allows but which need axis words at about 1e-8 (`baselines/axis_words.py` stops at 38 T gates, about 2^-19); Hamming-weight blocks over several bonds or sites; blocks under the patch-norm bound of `fieldnotes/2026-12-24-patch-norm-bound-pilot.md`, which should compound with them since the two act on different parts of the certified error.
- No entry was written under `submissions/`, and no time was measured on the pinned runner.

## What would make a retry worthwhile

- A maintainer's decision on `max_ancillas` for the two tasks, which decides whether the gain can reach the board at all.
- An axis-word synthesiser that reaches 1e-8, for two-group bond blocks with the field inside.
- Larger Hamming-weight blocks within the 10-qubit limit, measured the same way.
