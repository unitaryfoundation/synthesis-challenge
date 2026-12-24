---
title: "Headroom over the baselines in suite 0.3.0: where gains came from, and where room is left"
date: 2026-12-24
author: "@MathysRennela"
task: "molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3, molecular-evolution.lih-8q-controlled-t0.63-eps1e-3, molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3, lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3, lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3, lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3, lattice-evolution.heisenberg-chain-t0.4-eps1e-3, lattice-evolution.hubbard-chain-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Hypothesis and setup

The question: does each scored task and family still reward a better circuit, or are its baselines near-optimal, or does the remaining gain come only from fitting one small instance? Read at `origin/main` commit `9db3f96` (2026-12-24), suite 0.3.0, with the published `leaderboard.json` of the same day for verified errors and levels.

What was done:

- **Entries.** Every committed entry was read with the structural scan of `cli/synth.py`. The significance replay of `verify/frontier.py` was run in merge order; it agrees with the published levels on every entry. Each entry's `training_regime` and its `notes/<id>.md` were read to see what was fitted.
- **Bounds.** Per-rotation word costs, error budget, and the commuting-layer count (`pauli_layers`) that the verifier reports next to T-depth. Dense-op and gate use of the leading entries against the caps.
- **Baseline stress test.** A fixed `general` recipe from `research/kit/` was run on four tasks: groups in task-file order, Ostmeyer's O4 formula, one step, and one shared precision scanned over two to four values. Every run was kept under about a minute.

"Share of the gain from general methods" is measured on a log scale: ln(B/G) / ln(B/F), with B the best baseline, G the best general point and F the frontier, at the same ancilla budget. A share of 50% means general methods covered half the factor between baseline and frontier.

## Outcome

### Per task

```
task                    best baseline T/D/anc         frontier T/D/anc              gain T/D   general share T/D       room left (how)                           verdict
h4-chain-8q             66,864/55,946/0               27,298/5,247/0                59%/91%    0%/0%                   <=25% from words at 680 rotations (a)     general track flat; structure only
lih-8q controlled       19,688/14,998/0               7,082/1,090/0                 64%/93%    2%/10% (compilers only) <=28% from words at 122 c-rotations (a)   general track flat; structure only
n2-stretched-10q        35,264/10,516/0               = baselines                   none yet   frontier is general     ~50%: instance fit at 17,388 T (b)        clear room
hubbard-2x2-8q          12,718/12,382/0; 13,728/8,060/0   1,568/314/0; 1,144/313/2  88%/96%    60%/60% (c)             <=19% at 0 anc, <=9% at 2 anc (a)         saturated at its structure
hubbard-1x4-8q contr.   17,166/16,728/0; 24,582/13,776/0  2,520/566/0; 2,324/550/1  85%/96%    46%/73% (c)             <=9% from words; 864 T in basis change    saturated at its structure
heisenberg-10q          17,202/3,414/0                2,952/507/0                   83%/85%    39%/35% (c)             <=14% from words (a)                      saturated at its structure
heisenberg-chain fam.   8q 12,196/2,532; 10q 15,502/2,525 (O4, 0 anc)   no significant record; general record 9,874/2,769 and 12,794/2,841   T 19%/17%   100% general   general, carries across fields   room; bar blocks the trade
hubbard-chain fam.      8q 12,096/2,372; 10q 24,448/3,734 (0 anc)       records: general 9,120/3,576 and 13,058/3,764; inst. 6,776/2,638 and 15,698/4,508   T 44%/47%   8q 48%, 10q 100%   step counts decide size by size   room; step rounding
heisenberg-chain-100q   1,654,072/27,230/0            1,567,248/25,968/0            5%/5%      0%                      a step is about 1/7 of T (d)             step rounding
hubbard-chain-100q      2,041,632/65,376/0            = baselines                   none       n/a                     not studied (d)                           step rounding
```

- **(a)** Floor at the frontier's own rotation count, if no word were more precise than ε = 1e-3. At δ = 1e-3 that is about 3 log2(1/δ) ≈ 30 T for a gridsynth Rz (Ross and Selinger, arXiv:1403.2975) and about 2 log2(1/δ) ≈ 20 T for an axis word (`research/kit/rotations.py`). It is not a proof: cancelling words can each exceed ε, but the frontier's own words already sit near 1.4e-4 (`notes/heisenberg-10q-parity-blocks-word-choice.md`). The frontier now pays:
  - H4: 40.1 T per Rz;
  - LiH: 56 T per controlled rotation;
  - Hubbard 2x2: 37.6 T per Rz;
  - Hubbard 1x4: 46 T per controlled rotation;
  - Heisenberg 10q: 35 T per Rz and 46 T per block.
- **(b)** From `fieldnotes/2026-12-24-v03-stretched-n2-task.md`: a fit to the task's own unitary, paired, 2 ancillas, gives 17,388 T and 4,042 depth. It is `instance_specific` and was not filed.
- **(c)** The general point is the unfiled kit run described below. No entry declared `general` beats a baseline on these three tasks.
- **(d)** Issue 241 covers step rounding.

**Significant records per task**, all `instance_specific`; no declared-`general` entry has one:

- H4: 2.
- LiH: 5.
- N2: 0.
- Hubbard 2x2: 6.
- Hubbard 1x4: 7.
- Heisenberg 10q: 2.
- Heisenberg 100q: 1.
- Hubbard 100q: 0.
- Each family: 0.

### Where the gains came from

On the five 8- to 10-qubit single tasks that have entries, every frontier entry is `instance_specific`. What each note says was fitted to the exact unitary:

- **H4**, `submissions/h4-chain-8q-fitted-angles-word-choice/`: 680 fitted angles let 2 steps pass where 4 were needed. That removes 46% of the rotations. The searched words then take the average from 52.6 to 40.1 T per rotation. Both parts are fitted; the note says nothing carries to a size whose unitary cannot be computed.
- **LiH**, `submissions/lih-8q-orbrot-duhamel-mitm/`, and **Hubbard 1x4**, `submissions/hubbard-1x4-8q-dst-splitting-mitm/`: most of these gains are structure that would carry:
  - an uncontrolled basis change (orbital rotation for LiH, sine transform for Hubbard 1x4);
  - controlled rotations from two axis words, about 2 log2(1/δ) each;
  - diagonal groups placed by a rule.

  On top of that come fitted parts: the Duhamel rescaling, the splitting weights and the words.
- **Hubbard 2x2**, `submissions/hubbard-2x2-8q-ffft-splitting-word-choice/`: an exact 8-T fermionic Fourier transform, which is general for this lattice. Then fitted 4-stage splitting weights and searched words.
- **Heisenberg 10q**, `submissions/heisenberg-10q-parity-blocks-word-choice/`: a bond block that is general for XX+YY chains with Z fields. Then 109 fitted angles and searched words. The note says the circuit passes only because word errors cancel.

**General methods reach a large part of that gain on the lattice tasks.** The kit recipe, unfiled and checked with `research/kit/errors.py`, gives:

- **Hubbard 2x2:** 3,616 T and 1,156 depth at 0 ancillas (O4, paired layer, precision 6e-5, error 8.18e-4). Against the term-ordered baseline that is 72% fewer T and 91% less depth.
- **Hubbard 1x4, controlled:** 7,108 T and 1,349 depth (O4, axis-word controlled rotations, precision 3.2e-5, error 6.51e-4). That is 59% fewer T and 92% less depth than the term-ordered baseline.
- **Heisenberg 10q:** 8,578 T and 1,736 depth (O4, paired, precision 3.5e-5, error 7.41e-4). That is 50% fewer T and 49% less depth than the baseline.

**On the molecular tasks, general methods have not moved at all.** The kit did worse than the H4 baseline: O4 at one step with groups by size has 1,564 rotations. At precision 2e-5 it gave 77,662 T and 38,208 depth, and missed ε at 1.01e-3. The three public compilers on H4 and LiH sit at or above the baselines. LiH was not tried with the kit.

### Gains that hold across instances, and gains from one instance's error

The families let the two be told apart, because each scored size has three random fields (Heisenberg) or is checked at two sizes (Hubbard).

- **General gains carry.** Against the O4 baseline, `submissions/heisenberg-chain-o4-paired-rotations/` cuts T-count by:
  - 19.1%, 16.5% and 19.1% on the three 8-qubit fields;
  - 17.4%, 17.6% and 17.4% on the three 10-qubit fields.

  The method only reads the terms, and the gain is the same within 3 points on every field.
- **Field-to-field noise is below the bar.** The O4 baseline's own T-count ranges over 3.1% across the 8-qubit fields and 0.2% across the 10-qubit ones. A gain that depends on one field's lucky word errors is about that size. It is under 5%, and the family score takes the worst field.
- **The one `instance_specific` family entry is a step-count effect, not a fit.** `submissions/hubbard-chain-bm4-paired-rotations/` swaps O4 for BM4. It has fewer T than the general O4 entry at 6 and 8 qubits (6,776 against 9,120 at 8q) and more at 10 qubits (15,698 against 13,058). The note gives the reason: BM4 takes 2 steps at 8q and 3 at 10q.
- **On the single tasks, the fitted part does not transfer by construction.** Fitted angles, fitted splitting weights and error-cancelling words are chosen against the exact 2^n-dimensional unitary. They need a new fit, with an exact simulation, for every other instance. The structural part (basis changes, blocks, axis words, pairing, Hamming-weight phasing) would carry.
- **The one fit on a 100-qubit task is a fit to the bound, not to a unitary.** `submissions/heisenberg-chain-100q-fitted-splitting/` fits splitting weights to the commutator bound, which depends only on the terms. Whether its weights carry to other fields was not tested. Its whole 5.3% gain is one step fewer (6 instead of 7).

### How close to ε the leading entries are

Verified errors of the frontier entries, as fractions of ε:

- H4: 0.998.
- LiH: 0.956.
- Hubbard 2x2: 0.881 and 0.973.
- Hubbard 1x4: 0.941 and 0.878.
- Heisenberg 10q: 0.981.
- Heisenberg 100q: 0.999, a certified bound.
- N2 baselines: 0.930 to 0.963.

The largest gap, 12%, is worth about 3 log2(1.12) ≈ 0.5 T per rotation, about 1% of the T-count. No task can gain a significant record from the error budget alone.

### T-depth against the commuting-layer count

The verifier reports `pauli_layers` next to T-depth: the layers of mutually commuting rotations of the same circuit in submitted order. The frontier entries' T-depths are within 3% of it:

- H4: 5,247 against 5,188.
- LiH: 1,090 against 1,066.
- Hubbard 2x2: 314 against 314.
- Hubbard 1x4: 566 against 551.
- Heisenberg 10q: 507 against 498.

Rescheduling the same gates cannot reach the 5% bar on any frontier. A lower depth needs fewer rotation layers.

The v0.1 baselines are a different case. Their T-depths are 1.5 to 2.4 times their layer counts:

- Hubbard 2x2: 8,060 against 3,354.
- LiH: 14,998 against 7,552.
- H4: 55,946 against 38,885.
- Hubbard 1x4: 16,728 against 9,820.

On these tasks, scheduling alone would once have cleared the bar against a baseline. The N2 baselines are within 0.3% to 4.0% of their layer counts, so N2 offers no cheap scheduling win.

### Caps

- **Dense ops.** The frontier entries use 2% to 34% of their dense-op caps (H4: 2,010 of 6,000), so the caps do not bind there.
- **N2's 2-ancilla cap of 730 is the exception.** The general layered baselines need 1,406 to 1,446 dense ops, so no general layered method can use the second ancilla. The instance-specific 2-ancilla fits of the N2 fieldnote need 704, 96% of the cap. At 1 ancilla the baselines use 74% to 76% of 1,900.
- **The Hubbard chain at 10 qubits** with 2 ancillas: the baseline uses 881 of 1,100, 80%.
- **Gates.** The largest count among the entries checked is the H4 baseline's 184,621, 46% of the 400,000 cap. The cap binds only on public compilers, as `fieldnotes/2026-12-24-first-wave-size-families.md` found.
- **12 qubits.** The limit rules out phase-gradient rotations and Hamming-weight phasing over large sets of equal angles; both need several ancillas. Without measurement, a phase-gradient adder of about log2(1/δ) bits is not clearly cheaper than a 45-T gridsynth word at these precisions, so little is likely lost. The larger restriction is a task setting, not the limit: `lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3` allows 0 ancillas, which excludes Hamming-weight phasing there. Its family members at 10 qubits allow 2.

### Rules that kept a real improvement from counting

- **A baseline merged after an entry re-judges it.** `submissions/heisenberg-chain-o4-paired-rotations/` merged at 18:54 UTC on 2026-12-23 in PR 214, a `general` entry 17% to 19% below the O4 baseline in T-count. `submissions/baseline-heisenberg-chain-o4-bond-blocks/` merged seven minutes later, in PR 209. The replay treats every baseline as if it had always been there, so the entry is now a record only. Replayed without that baseline, it is a significant record against `submissions/baseline-heisenberg-chain-bm4-bond-blocks/`: at 8 qubits, T-count 9,874 is at most 0.95 × 13,976, with T-depth 2,769 at most 1.05 × 2,963. The README says a significant record keeps its level after it is beaten. It does not say what happens when a baseline arrives later. Replaying every task and family with each baseline judging only the entries merged after it changes no other level.
- **The bar does not reward trades.** A cut on one axis counts only if the other axis rises by at most 5%, against one point of the significance frontier, at every scored size of a family.
  - `submissions/hubbard-2x2-8q-suzuki4-diagonalised/` cut T-depth by 67% against `submissions/hubbard-2x2-8q-rotation-choice-zx/` with 8.6% more T: valid only.
  - The general Heisenberg family entry above loses 9.4% of T-depth at 8 qubits against the O4 baseline.
  - `submissions/hubbard-chain-o4-paired-rotations/` is 47% below the 0-ancilla BM4 baseline in T-count at 10 qubits, with T-depth within 1%. At 8 qubits its T-depth is 51% higher, so it is not significant either. The 2-ancilla baselines cannot be its witness, because it uses 0 ancillas.

  The bar works as designed, but on the families it hides general methods that trade a little depth for a lot of T-count.
- **Fewer ancillas.** No case was found where this rule blocked a real improvement. A 1-ancilla circuit is judged only against points with at most 1 ancilla, so matching a 2-ancilla point's figures with one ancilla fewer usually clears the bar against the 1-ancilla points. What the rule excludes is a lower ancilla count with the same figures as a point within the same budget.
- **Duplicate check.** No trap found. Two people running the same general recipe, such as the kit at one precision, would get byte-identical circuits, and the second is refused. That is the intended effect.
- **T-depth counter.** See above: the frontier entries are already within 3% of their layer counts, so the counter does not hide a 5% gain from scheduling. It did leave easy depth gains in the v0.1 baselines, which entries have long since taken.
- **Immutability.** It does not block improvements: a retuned entry is a new id and must clear the bar against its predecessor, as `submissions/hubbard-1x4-8q-dst-hamming-weight/` (7.8% fewer T) and `submissions/hubbard-2x2-8q-ffft-hamming-weight/` (27% fewer) did. Combined with the re-judging above, though, an entry's level can change while its files cannot.
- **The training-regime declaration.** It is self-reported and never ranked. The rule itself blocks nothing. But on the 8- to 10-qubit single tasks, a better `general` circuit cannot be ranked or even shown, because the instance-fitted frontier dominates it. `AGENTS.md` asks not to file a dominated circuit unless it is a public compiler run as it is. So the board's comparison line for general methods stays at the baselines, whatever general methods reach. Issues 259 and 267 discuss a ranked general league and a reference lane. The two `suzuki4-diagonalised` Hubbard entries, which use one formula and one precision, do not count as general under the current rule either: their groups come from a term-order search on the task's own error.

### Stress test of the baselines, and how both sides were tuned

- **The recipe was fixed before the runs.** O4 is the formula that `notes/heisenberg-chain-o4-paired-rotations.md` chose on held-out chains. The layer is paired for uncontrolled tasks and the kit's axis-word controlled rotation for controlled ones. There is one step, groups follow `research/kit/groups.py`, and one precision is shared by every rotation.
- **Only the precision was tuned:** two to four values per task, keeping the loosest one that passed with 2% headroom, as the baselines do.
- **One exception, on Hubbard 2x2:** plain against paired and O4 against BM4 were compared there. Plain O4 gave 6,048 T and 982 depth at 5e-5. BM4 paired gave 4,336 T and 1,408 depth at 8e-5. Under the strict rule, that comparison would make a filed Hubbard 2x2 version `instance_specific`; the recipe was then applied unchanged to the other tasks.
- **To reproduce,** for example:

```
uv run --frozen --group dev python research/example.py lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3 --formula O4 --steps 1 --layer paired --precision 6e-5
uv run --frozen --group dev python research/example.py lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3 --formula O4 --steps 1 --precision 3.2e-5
uv run --frozen --group dev python research/example.py lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3 --formula O4 --steps 1 --layer paired --precision 3.5e-5
```

- **The baselines were not retuned.** They are compared as pinned.
  - The v0.1 baselines (Hubbard 2x2, Hubbard 1x4, Heisenberg 10q) are second-order formulas without diagonalised groups. A fixed fourth-order recipe with one precision beats them by 50% to 72% in T-count, so they are undertuned against what the kit now offers.
  - The H4 baseline is not undertuned: the kit lost to it.
  - The family baselines (O4 and BM4 bond blocks) and the N2 baselines were tuned on held-out instances, as their notes say, and are strong.
- **No run beat a frontier.** None was filed. The kit checks produced no receipt: the error is the one the verifier reports, computed by `research/kit/errors.py`, and the figures come from the verifier's resource counter.

## What this does not show

- **No lower bound is proved.** The word floors assume the frontier's rotation count and ε-precise words. A new structure with fewer rotations is not bounded by them.
- **Not every task was run.** LiH, N2 and the 100-qubit tasks were not run with the kit, and the 10-qubit runs took about 80 s each on a loaded machine.
- **Some shares rest on one kit run each.** A better general recipe would raise the general share on the lattice tasks.
- **The transfer of fitted parts was argued from the notes, not measured.** No fitted circuit was rerun on a second instance.

## What would make a retry worthwhile

- **N2 has the clearest room.** It is the only scored task whose frontier is still general. A significant record needs at most 33,500 T with at most 11,041 depth at 0 ancillas (`python cli/synth.py targets molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3`). An instance fit already reaches 17,388 at 2 ancillas. A general structural idea named in its fieldnote, one doubly controlled rotation for each set of four exchange terms, has not been built. The 2-ancilla cell is closed to general layered methods by the 730 dense-op cap.
- **The families have general room, but the bar shape hides it.** General gains there carry across fields. A method that cuts T-count without raising T-depth by more than 5% at both scored sizes would count. Trading depth for T-count will not.
- **H4 and LiH need new structure.** Words alone leave at most about 25%. An orbital-basis change or factorised form for H4, of the kind that cut LiH, is untried there.
- **Hubbard 2x2, Hubbard 1x4 and Heisenberg 10q are near the word floor of their current structures**, and a better general method cannot rank there. Work on them pays only with fewer rotations.
- **For the maintainers to decide:**
  - whether a baseline merged after an entry should re-judge it;
  - whether the v0.1 baselines should be shown next to a stronger general reference, so that the comparison line for general methods can move.
