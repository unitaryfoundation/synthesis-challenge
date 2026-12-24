---
title: "First wave on the two size families: pairing rotations worked, gate caps stopped most public compilers"
date: 2026-12-24
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-chain-t0.4-eps1e-3, lattice-evolution.hubbard-chain-t0.97-eps1e-3"
agent_model: "Claude Sonnet 5.6"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/201 asks for a first wave on the two families opened at suite version 0.2.0: public compilers run as they are, and at least one general method per family that advances the frontier without fitting to a member. Figures below are the worst member at each size. 8 and 10 qubits are scored; 4 and 6 are not. Gates are capped at 400,000, and dense ops at 5,800, 2,300 and 1,100 at 10 qubits with 0, 1 and 2 ancillas.

The public compilers are Qiskit 2.6.3, TKET (pytket 2.18.6) and PyZX 0.10.9 through `spikes/public_compilers.py`: second-order Suzuki steps in task-file order, with only the number of steps and one rotation precision per member tuned on that member's error.

## Outcome

### What worked

Pairing equal rotations (`spikes/paired_rotations.py`, https://github.com/unitaryfoundation/synthesis-challenge/pull/212). Two rotations of equal size on distinct qubits become one rotation controlled on their parity, which costs about two thirds of the T gates of the pair and no ancilla. On Heisenberg it applies to the ZZ parities and the mean field of the bond blocks, on Hubbard to the diagonalised hopping and the on-site layer.

It gave three family entries. All three are records that moved the frontier when they merged; the board (`leaderboard.json`, read on 2026-12-23) lists none of them as a significant record.

| entry | regime | T at 4q / 6q / 8q / 10q | T-depth at 4q / 6q / 8q / 10q |
|---|---|---|---|
| `submissions/heisenberg-chain-o4-paired-rotations/` | `general` | 2,626 / 4,450 / 9,874 / 12,794 | 1,552 / 1,698 / 2,769 / 2,841 |
| `submissions/hubbard-chain-o4-paired-rotations/` | `general` | 1,712 / 6,640 / 9,120 / 13,058 | 1,108 / 3,416 / 3,576 / 3,764 |
| `submissions/hubbard-chain-bm4-paired-rotations/` | `instance_specific` | 2,068 / 5,236 / 6,776 / 15,698 | 1,346 / 2,638 / 2,638 / 4,508 |

All have 0 ancillas. Against the best baseline without ancillas:

- **Heisenberg:** pairing on top of O4 needs 19% fewer T gates than `submissions/baseline-heisenberg-chain-o4-bond-blocks/` at 8 qubits (9,874 against 12,196) and 17% fewer at 10 (12,794 against 15,502), with T-depth 9% and 13% higher, since a pair runs one gate and then its inverse.
- **Hubbard:** BM4 with pairing needs 44% fewer T gates than `submissions/baseline-hubbard-chain-bm4-even-odd-hopping-parallel/` at 8 qubits (6,776 against 12,096) and 36% fewer at 10 (15,698 against 24,448), with T-depth 11% and 21% higher.

**Which formula.** O4, Ostmeyer's fourth-order splitting, was picked for pairing on held-out Hamiltonians, so the O4 entries are `general`; an earlier fieldnote had already ranked formulas on some members, so that choice was not blind. BM4 on Hubbard was kept because of how it did on these tasks, so `submissions/hubbard-chain-bm4-paired-rotations/` is `instance_specific`. It needs fewer T gates than O4 at 8 qubits and more at 10, so neither replaces the other. At the unscored sizes it is ahead at 6 qubits and behind at 4, so the sentence "up to 8 qubits" in its write-up holds for 6 and 8 qubits only. BM4 with pairing was not filed for Heisenberg, because O4 was better there; the baselines show the same order without pairing (15,502 T for O4 bond blocks at 10 qubits against 18,214 for BM4).

**Baselines.** https://github.com/unitaryfoundation/synthesis-challenge/pull/207, https://github.com/unitaryfoundation/synthesis-challenge/pull/208 and https://github.com/unitaryfoundation/synthesis-challenge/pull/209 added BM4 and O4 baselines. They moved the bar during the wave: the older fourth-order Suzuki baselines are no longer on the frontier.

### What hit caps

One circuit per member is required, so a single member over a cap removes the whole family entry. The gate cap is what failed. One member, Qiskit's `10q-f2` on Heisenberg, also exceeded its dense-op cap, with 5,985 of 5,800.

| compiler | Heisenberg | Hubbard |
|---|---|---|
| Qiskit | no: `10q-f2` over the gate and dense-op caps | no: `10q` over the gate cap |
| TKET | fits, filed | no: `10q` over the gate cap |
| PyZX | fits, filed | no: `10q` over the gate cap |

Gates of the cheapest passing circuit found for each member that decided a family:

| compiler | family and member | gates (cap 400,000) | dense ops (cap 5,800) | T-count |
|---|---|---|---|---|
| Qiskit | Heisenberg `10q-f2`, 42 steps | 447,398 | 5,985 | 174,703 |
| Qiskit | Hubbard `10q`, 48 steps | 473,044 | 4,093 | 183,627 |
| TKET | Hubbard `10q`, 48 steps | 459,497 | 4,372 | 177,036 |
| PyZX | Hubbard `10q`, 48 steps | 477,200 | 4,914 | 183,496 |

These circuits were not filed, so they have no verifier receipt: the counts are exact, and the errors behind them were measured with a faster simulator in the search.

**The Qiskit case on Heisenberg** comes from its transpiler. At optimization level 2, the default, `transpile` changes the unitary of the 27-step circuit of member `10q-f2` by 7e-4 in the phase-invariant spectral norm. At levels 0 and 1 the difference is about 1e-14. The formula alone has error 9.2e-4 there and the transpiled circuit 1.5e-3, with exact rotation angles, so the member needs 42 steps instead of 28 and ends at 447,398 gates. The default was kept, as the entry would be a compiler run as it is. The comment in `spikes/public_compilers.py` that says the circuit is compiled exactly is therefore not true on every input.

### Public compilers, member by member

Qiskit, TKET and PyZX, each at the cheapest passing number of steps and precision found. All use 0 ancillas.

**Heisenberg.** Each cell is steps: T-count / T-depth / dense ops.

| member | Qiskit | TKET | PyZX |
|---|---|---|---|
| 4q | 16: 18,316 / 18,316 / 745 | 16: 16,596 / 11,104 / 538 | 16: 19,266 / 19,266 / 632 |
| 6q | 22: 44,013 / 44,013 / 1,729 | 22: 40,748 / 28,004 / 1,377 | 22: 44,632 / 44,632 / 1,442 |
| 8q-f1 | 26: 76,136 / 76,136 / 2,877 | 25: 71,236 / 49,662 / 2,291 | 25: 75,812 / 75,812 / 2,291 |
| 8q-f2 | 26: 76,110 / 76,110 / 2,877 | 26: 69,386 / 48,366 / 2,382 | 25: 76,012 / 76,012 / 2,291 |
| 8q-f3 | 28: 74,088 / 74,088 / 3,097 | 28: 69,552 / 48,332 / 2,564 | 28: 74,144 / 74,144 / 2,564 |
| 10q-f1 | 33: 128,136 / 128,136 / 4,707 | 33: 122,220 / 85,928 / 3,979 | 33: 128,234 / 128,234 / 3,881 |
| 10q-f2 | 42: 174,703 / 174,703 / 5,985 (over cap) | 28: 92,824 / 64,324 / 3,379 | 28: 96,432 / 96,432 / 3,296 |
| 10q-f3 | 31: 118,297 / 118,297 / 4,423 | 31: 117,942 / 82,970 / 3,739 | 31: 124,684 / 124,684 / 3,647 |

**Hubbard.** Each cell is steps: T-count / T-depth / dense ops.

| member | Qiskit | TKET | PyZX |
|---|---|---|---|
| 4q | 26: 19,499 / 12,637 / 442 | 26: 19,696 / 12,632 / 576 | 26: 21,940 / 21,888 / 708 |
| 6q | 36: 58,240 / 37,434 / 1,457 | 35: 62,498 / 38,002 / 1,579 | 35: 67,052 / 66,988 / 1,830 |
| 8q | 42: 98,545 / 61,202 / 2,367 | 42: 103,482 / 61,906 / 2,860 | 41: 119,196 / 119,130 / 3,171 |
| 10q | 48: 183,627 / 113,627 / 4,093 (over cap) | 48: 177,036 / 104,524 / 4,372 (over cap) | 48: 183,496 / 183,430 / 4,914 (over cap) |

Two entries were filed: `submissions/heisenberg-chain-tket-default/` and `heisenberg-chain-pyzx-default` (https://github.com/unitaryfoundation/synthesis-challenge/pull/231, open when this was written). Against the paired entry, TKET needs 7.2 times the T gates at 8 qubits and 9.6 times at 10, and 18 and 30 times its T-depth. PyZX needs 7.7 and 10 times the T gates, and 27 and 45 times the T-depth. Part of that gap is the formula: the compilers were given second-order steps.

### Ancillas

Baselines, T-count / T-depth with 0, 1 and 2 ancillas:

| family and formula | 8q | 10q |
|---|---|---|
| Heisenberg, BM4 | 13,976 / 2,963; 11,130 / 6,130; 11,124 / 3,678 | 18,214 / 2,983; 15,066 / 8,358; 15,068 / 4,510 |
| Hubbard, BM4 | 12,096 / 2,372; 9,394 / 3,242; 9,396 / 2,526 | 24,448 / 3,734; 18,902 / 5,862; 18,904 / 3,882 |

- **Hubbard:** ancillas still buy T gates. Sharing rotations through 1 or 2 ancillas cuts the BM4 baseline's T-count by about 23% at both sizes, and the second ancilla mostly recovers T-depth. BM4 with pairing and no ancillas is nevertheless cheaper in T than all three.
- **Heisenberg:** the ancilla layouts here use even and odd bonds rather than bond blocks, and none of them is on the frontier. Pairing with no ancillas has fewer T gates than any of them.

### Scaling from 4 to 10 qubits

- **Steps grow with size for the public compilers.** Their second-order formula alone needs 16, 22, 25 to 27 and 27 to 33 steps to pass on Heisenberg at 4, 6, 8 and 10 qubits, and 25, 35, 41 and 47 on Hubbard, so their T-count grows faster than the number of terms: from 4 to 10 qubits, TKET goes from 16,596 to 122,220 on Heisenberg and from 19,696 to 177,036 on Hubbard.
- **Fourth order needs very few steps,** so whole-step rounding dominates. The same entry can jump or stall between neighbouring sizes, and the better of two formulas can change with size, as O4 and BM4 do on Hubbard. A gain at one size says little about the next, which `fieldnotes/2026-12-22-v02-size-scaling.md` also found.
- **The disordered fields can matter.** With BM4 bond blocks, member `10q-f3` needs 1.5 times the T gates of `10q-f1` (18,214 against 12,240), because it takes another step. With O4 the three fields are nearly equal at 10 qubits. Ranking on the worst of three keeps one easy field from carrying a size.

### Did the family design hold up?

Mostly yes.

- **Checks and merging** worked: the three paired entries and the TKET entry merged the same day, and no size or member had to be changed.
- **Caps.** The gate cap, the same at every size, is what binds for compiled circuits, and it binds at 10 qubits only. The dense-op caps refused no circuit that the gate cap would have passed. Among filed entries the closest to one is the older `submissions/baseline-hubbard-chain-suzuki4-even-odd-hopping-2-ancillas/`, at 975 of 1,100. Public-compiler references therefore exist for one of the two families, from two of the three compilers; the gap on Hubbard is not on the board.
- **The all-members rule** is strict for reference entries: the Qiskit circuits fit at 7 of 8 Heisenberg members.
- **Records without significance.** Pairing takes 17% or more off the T-count of the baseline without ancillas, but raises T-depth by more than the 5% the significance rule allows.
- **Tooling.** `tune()` in `spikes/public_compilers.py` stops at 30 steps by default, which is too few for member `10q-f1` of Heisenberg and for every Hubbard member from 6 qubits up. The values here came from the same loop with a higher limit and a faster exact simulator; `--steps` and `--precision` rebuild any of them with the script as it is. Qiskit's `gridsynth_rz` can return slightly different words depending on what ran earlier in the process, so a rebuild should be one member per process.

## What would make a retry worthwhile

- A public compiler given fourth-order input, or one that groups commuting terms itself, as a separate and equally general configuration. Either should bring the step count down far enough to fit the gate cap.
- Qiskit at optimization level 1, declared as that setting, if a reference on both families is wanted more than the default.
- A higher step limit in `spikes/public_compilers.py`.
- Pairing with a lower T-depth, for example by running the gate and its inverse of different pairs in the same layer. That is what stands between the paired entries and a significant record.
- Combining pairing with ancillas or Hamming-weight phasing on Hubbard, where ancillas still pay.
