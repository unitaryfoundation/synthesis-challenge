---
title: "Block-encoding cost model against the built circuits, without measurement: the 3x and 12x gaps explained and closed gate for gate; FeMoco still a go, by 51x instead of 73x"
date: 2026-12-26
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

Two notes on the block-encoding track of https://github.com/unitaryfoundation/synthesis-challenge/issues/381 disagreed by large factors, and this one settles the gap before step 3, the trusted verifier. It also informs https://github.com/unitaryfoundation/synthesis-challenge/issues/280.

- **PR 382,** `fieldnotes/2026-12-26-block-encoding-check-at-femoco-size.md`, built and exactly checked circuits without measurement. On H8 its reflected double factorization, one orbital at a time, cost 52,736 T per use, and its Pauli strings 223,592.
- **PR 383,** `fieldnotes/2026-12-26-block-encoding-estimates-pilot.md`, gave a cost model without measurement. Its FeMoco go rests on that model: the reflected encoding beats Pauli strings by 73 times at equal logical qubits. On H8 the model gave 15,760 and 17,926, about 3 and 12 times less.

So which is wrong, stage by stage? And does the FeMoco go survive a model that matches circuits the check accepts?

## Verdict

**Both were partly wrong. Both gaps are now closed exactly, and the FeMoco go holds, by 51 times instead of 73.**

- **The circuits wasted T.** They loaded the spin bit in two lookups that do not need it, and they had no select-swap. Fixed in `spikes/double_factorization.py`. On H8 the reflected encoding falls from 52,736 to 25,216 T per use, and the Pauli strings from 223,592 to 28,104, at the same bits.
- **The model undercounted T.** It rotated one spin after controlled swaps of the two spin registers, which the check cannot follow. It also charged 7 T per controlled swap, a Toffoli the check's gate set does not contain. Corrected in `spikes/be_estimates.py`.
- **Model and built circuit now agree exactly.** On H4, H6 and H8, at two sets of coin bits and with both swap kinds, the T per use is equal in all 36 encodings built, and so is every part of the reflected ones. The model's qubit count is 1 to 9 above the built one. All 36 pass the exact check of `spikes/select_rotations.py`, two of them (H8 at 12 coin bits) on the fermion bound only. H12 agrees too, at 18 and 20 angle bits (below).
- **FeMoco, recosted** from the factor counts, alphas and angle errors of PR 383. At the primary 25 rotation bits, the reflected encoding reaches alpha x T = 2.0e8, on 24,715 logical qubits. Pauli strings given those qubits reach 1.0e10, **51 times more**. At 33 bits the factor is 37. The go rule asks for 3 and 1, so it still holds. With only the 8-T swaps, at the 12,952 qubits PR 383 used, the factors are 62 and 53.
- **On chains the picture changes.** With select-swap, Pauli strings beat the reflected encoding on H4, are near even on H6, and on H8 lose by 1.7 to 2.5 times at equal qubits only. PR 382's "4.3 times on H8" came from Pauli strings without select-swap.

The code is `spikes/be_reconcile.py`, its figures are in `spikes/be_reconcile_results.json`, and the tests are in `tests/test_be_reconcile.py`. Nothing under `verify/`, `suite/`, `site/`, `baselines/` or `submissions/` changed.

## Where the extra T went, part by part

H8 at PR 382's bits: 12 coin bits on each register, 16 angle bits, all 29 factors. T per use, without the gradient state. "Lean" is `encode_reflected(..., lean=True)`. "PR 383 model" is its `reflected` run at these same bits.

| part | PR 382 built | lean, unary | lean, select-swap | PR 383 model | corrected model |
|---|---:|---:|---:|---:|---:|
| PREPARE outer | 616 | 616 | 616 | 598 | 616 |
| PREPARE inner, both halves | 15,584 | 7,888 | 3,568 | 3,388 | 3,568 |
| SELECT lookups and Z | 22,976 | 7,664 | 7,472 | 7,256 | 7,472 |
| SELECT rotations | 13,440 | 13,440 | 13,440 | 6,720 | 13,440 |
| reflection | 120 | 120 | 120 | 120 | 120 |
| **total** | **52,736** | **29,728** | **25,216** | **18,082** | **25,216** |

The same steps on H4 take 12,736 to 8,512 to 8,256, against 5,832 in PR 383's model. On H6 they take 36,928 to 20,736 to 17,952, against 13,150. Each difference, and whose it was:

- **Spin in the inner PREPARE: the circuit was wasteful, 7,696 T on H8.** The inner alias table ran over (factor, spin-orbital), 480 entries, with its own coins. The coefficients of the two spins are equal, so the spin bit only needs a Hadamard. The lean layout samples the orbital alone, over 240 entries, as the model assumed.
- **A separate lookup for the sign and the Z target: the circuit was wasteful, 15,312 T on H8.** PR 382 looked up a 3-bit word over (factor, spin-orbital): the sign and which spin gets Z. The lean layout puts the sign and an "active" bit on the angle word, which is indexed by (factor, orbital), as the model's word of (n - 1) b + 2 bits had it. One AND of the active bit and the spin bit then sends Z to orbital 0 of that spin: 8 T per half.
- **No select-swap: the circuit was wasteful, 4,512 T on H8.** Every lookup was unary iteration, run again to erase it. `Builder(blocks="min_t")` now uses select-swap, Low, Kliuchnikov and Schaeffer (arXiv:1812.00954), without measurement. The junk words are kept to the end of the use, and the exact inverse erases them, as the model counts. This is also the whole 12x gap of the Pauli strings: 223,592 T unary, 28,104 with select-swap.
- **Both spins rotated: the model undercounted, 6,464 T on H8.** The model swapped the spin-down orbitals into the spin-up ones under the spin bit, n controlled swaps each way, and rotated one spin: 32 (n - 1)(b - 1) + 14 n per half. The built circuit rotates orbital 0 of both spins: 64 (n - 1)(b - 1). A swap of system qubits controlled by a label is not a Clifford frame, and the check of `select_rotations.py` follows only Clifford frames, Pauli tables and adder blocks on the system. So the model now counts both spins. The spin-swap variant is kept as `reflected(..., spin="swap")`, marked as not checkable; on FeMoco it would save 9%.
- **8 T per controlled swap, not 7: the model undercounted, 654 T on H8.** A Toffoli is 7 T (Amy et al., arXiv:1206.0758), but the classical part of the check accepts X, CNOT, AND and AND_UNC only. A controlled swap is then an AND onto a clean qubit and its AND_UNC, 8 T ("clean"). A second kind keeps the AND until the inverse undoes it, 4 T each way, at one more qubit per swap ("kept"). Both are built and checked, and the model counts both. On the Pauli strings of H8 this accounts for their whole remaining 1,740 T against PR 383's model.
- **Coin bits, angle bits and factors: only different.** The 15,760 of PR 383 on H8 used its own coin bits (15 and 17), 17 angle bits and 16 factors after its truncation budget of 0.006 Ha. PR 382 kept all 29 factors at 12 coin bits. Coins move T by about 3% (25,216 at 12 and 12, 25,840 at 15 and 17); truncation is a saving the builders do not take yet.
- **Smaller points.** PR 383's model sized the outer index at 3 bits or more, where the circuit uses 2 or more. It also gave its 2^s junk words no clean swap qubit or lookup work. Both now follow the builder.

## Built against model, at matched parameters

The model's coin bits, from the budget of 0.001 Ha for alias rounding, and PR 382's angle bits. "Capped" Pauli strings get the built reflected encoding's qubits, at the model's choice of blocks under that cap. Every row is a built circuit. T and qubits are the builder's, and "model" is the corrected model's T. Every circuit passes the exact check at 0.01 Ha. The bound is against the Pauli strings, the sum of their coefficients on H6 and H8.

| chain | swaps | encoding | alpha | T built | T model | qubits | bound | alpha x T |
|---|---|---|---:|---:|---:|---:|---:|---:|
| H4 | clean | reflected, one orbital | 4.772 | 8,496 | 8,496 | 207 | 9.1e-4 | 4.05e4 |
| H4 | clean | Pauli strings | 7.145 | 3,720 | 3,720 | 208 | 3.8e-5 | 2.66e4 |
| H4 | clean | Pauli, capped | 7.145 | 3,912 | 3,912 | 175 | 3.8e-5 | 2.80e4 |
| H4 | kept | reflected, one orbital | 4.772 | 8,208 | 8,208 | 225 | 9.1e-4 | 3.92e4 |
| H4 | kept | Pauli strings | 7.145 | 2,808 | 2,808 | 321 | 3.8e-5 | 2.01e4 |
| H6 | clean | reflected, one orbital | 9.727 | 18,576 | 18,576 | 377 | 7.6e-3 | 1.81e5 |
| H6 | clean | Pauli strings | 10.740 | 13,528 | 13,528 | 470 | 1.4e-4 | 1.45e5 |
| H6 | clean | Pauli, capped | 10.740 | 15,576 | 15,576 | 371 | 1.4e-4 | 1.67e5 |
| H6 | kept | reflected, one orbital | 9.727 | 16,288 | 16,288 | 554 | 7.6e-3 | 1.58e5 |
| H6 | kept | Pauli strings | 10.740 | 10,056 | 10,056 | 1,618 | 1.4e-4 | 1.08e5 |
| H8 | clean | reflected, one orbital | 16.151 | 25,840 | 25,840 | 457 | 8.8e-3 | 4.17e5 |
| H8 | clean | Pauli strings | 16.242 | 28,600 | 28,600 | 1,039 | 1.6e-4 | 4.65e5 |
| H8 | clean | Pauli, capped | 16.242 | 44,312 | 44,312 | 429 | 1.6e-4 | 7.20e5 |
| H8 | kept | reflected, one orbital | 16.151 | 22,960 | 22,960 | 671 | 8.8e-3 | 3.71e5 |
| H8 | kept | Pauli strings | 16.242 | 20,760 | 20,760 | 2,802 | 1.6e-4 | 3.37e5 |
| H8 | kept | Pauli, capped | 16.242 | 57,528 | 57,528 | 500 | 1.6e-4 | 9.34e5 |

- **Tolerance: none needed for T.** The model and the circuit agree to the gate, part by part, in all 36 rows of `chains` in `spikes/be_reconcile_results.json`. Those rows also hold PR 382's 12 coin bits, where H8 passes on the fermion bound only (8.0e-3, against 1.01e-2 on the Pauli one), as PR 382 found.
- **Qubits: the model is 1 to 9 too high on H4 to H8, and 12 on H12,** never low. It adds the largest lookup's work register to the peak, while the builder frees it after each load.
- **Ranking on chains, at equal qubits:** the reflected encoding against capped Pauli strings is 0.69 and 0.72 times on H4, 0.93 and 1.14 on H6, 1.72 and 2.52 on H8, for clean and kept swaps. Without a cap the Pauli strings win on H4 and H6, and on H8 with kept swaps.

**H12, built and checked, a point between H8 and FeMoco** (`python spikes/be_reconcile.py mid --n 12 --b 18`, under the heavy lock, 90 s and 590 MB). It has 24 system qubits, 25,852 Pauli strings and 78 factors, with the model's coin bits, 17 and 19, and clean swaps.

| H12 | alpha | T built | T model | qubits | bound | alpha x T |
|---|---:|---:|---:|---:|---:|---:|
| reflected, one orbital, 18 bits | 33.726 | 52,864 | 52,864 | 783 | 6.7e-3 | 1.78e6 |
| reflected, one orbital, 20 bits | 33.726 | 56,384 | 56,384 | 831 | 1.8e-3 | 1.90e6 |
| Pauli strings | 28.016 | 68,736 | 68,736 | 2,622 | 1.5e-4 | 1.93e6 |
| Pauli, capped at 783 | 28.016 | 126,336 | 126,336 | 728 | 1.5e-4 | 3.54e6 |

At equal qubits the reflected encoding wins by 2.0 times, and without a cap by 1.08. Its alpha is already above that of the Pauli strings, as on H50. At PR 382's 12 coin bits and 17 angle bits the counts agree too (49,248), but that circuit fails the check at 0.01 Ha, with bounds of 1.6e-2 (Pauli) and 1.3e-2 (fermion), so it is not in the table.

## FeMoco and H50, recosted

`python spikes/be_reconcile.py femoco` takes PR 383's saved factor counts, alphas, string counts and angle errors (`spikes/be_estimates_results.json`) and costs them with the corrected model, in seconds. Neither instance was built. "Built swaps" lets each lookup take clean or kept swaps, and its block size, for the fewest T, which is a circuit the builder makes. "Clean only" stays near PR 383's qubit counts.

**FeMoco** (108 system qubits; 1,167 factors, reflected alpha 296.9; 12,530,728 Pauli strings, alpha 1863.2), alpha x T of the reflected encoding and the factor by which capped Pauli strings exceed it:

| angle bits | 12 | 16 | 20 | 24 | 25 | 28 | 33 |
|---|---:|---:|---:|---:|---:|---:|---:|
| reflected, built swaps | 1.3e8 | 1.6e8 | 1.8e8 | 2.0e8 | 2.0e8 | 2.1e8 | 2.3e8 |
| factor, built swaps | 77 | 55 | 44 | 52 | 51 | 40 | 37 |
| factor, clean swaps only | 171 | 134 | 87 | 79 | 62 | 59 | 53 |
| factor in PR 383 | 121 | 151 | 100 | 92 | 73 | 69 | 63 |

Only 25 bits and up meet 0.01 Ha. The joint truncation and angle error is 0.0105 at 24 bits, 0.0053 at 25 and 0.0009 at 28.

- **At the primary 25 bits:** the reflected encoding costs 682,912 T per use on 24,715 qubits (kept swaps). With clean swaps only it costs 861,560 on 12,952 qubits, against PR 383's 737,034 on 12,950. Of that 861,560, the angle lookups and the Z take 596,368, the rotations 162,816 (81,408 in PR 383), the inner PREPARE 94,368 and the outer 7,784.
- **Capped Pauli strings** cost 5,540,440 T on 19,871 qubits under the first cap and 8,562,024 on 12,927 under the second. Uncapped they cost 1,856,680 T, but on 203,223 qubits: an alpha x T of 3.5e9, 17 times the reflected encoding's (20 in PR 383).
- **At fixed caps of 4,000 and 6,000 qubits** and 25 bits the factors are 139 and 109, against 147 and 119 in PR 383.
- **The go stands** under the rule of PR 383, which asks for 3 at the primary bits and more than 1 at 8 bits more. The factor falls by 30% at 25 bits and 40% at 33. Most of the fall is the doubled rotations, and the kept swaps, whose extra qubits also raise the Pauli cap.

**H50** stays a Pauli-strings instance: at its primary 23 bits the reflected encoding is 0.29 times as good as capped Pauli strings (0.38 in PR 383), and 0.21 times uncapped.

## What supersedes what

- **In PR 382's note:** the T per use and alpha x T of the "reflection, one orbital" and "Pauli strings" rows, and the claim that the rotated encoding beats Pauli strings by 1.9 times on H6 and 4.3 times on H8, are superseded by the table above. Those circuits are still valid and still pass. They are just not the cheapest the same construction gives. The check and its proofs are untouched.
- **In PR 383's note:** the model's T-counts, the FeMoco factors (73 and 63) and the H50 factors are superseded by the recosted figures here. Its alphas, factor counts, truncations, angle errors, shift figures and the go are not. Its V2 validation in measured mode is untouched, since measured mode is not used by the track.
- **Code:** `be_estimates.reflected` and `be_estimates.unitary_plain` now give the corrected counts. `be_estimates.reflected_383`, and `unitary_plain(..., swaps=("toffoli",))`, reproduce the merged figures, and a test pins them. The builders keep their old defaults, so PR 382's figures and `spikes/block_encoding_track_results.txt` still reproduce; `lean=True` and `blocks=` select the new layout.

## What was not verified

- **FeMoco and H50 were not built.** Their counts are the model's, and the model now meets the builder gate for gate up to H12. The large lookups at FeMoco, with 3 to 10 bits of blocks and words of up to 1,327 bits, were not built at that size.
- **The lean layout and select-swap were built and checked from H2 to H12 only.** On H2, at 1 coin bit and 2 angle bits, they were also followed amplitude by amplitude (`tests/test_be_reconcile.py`), and select-swap was checked by truth table on random tables.
- **The squares-expanded and whole-basis encodings** get select-swap too, through the same `Builder`, but were not rebuilt or recounted here.
- **No measurement anywhere,** as the track requires. The FeMoco shift figures and the published comparisons of PR 383 were not redone.
- **T-depth** was not counted, and the kept swaps double the qubits of a select-swap lookup.

## What step 3 of issue 381 needs from this

- **Baselines:** the lean layout with select-swap is the reflected baseline to file. Pauli strings need select-swap too, or the track's first comparison is off by up to 8 times on H8.
- **A cheaper spin selection** is the largest saving left. A controlled swap of system qubits under a label would halve the rotations, but the check cannot follow one today. A check extension for label-controlled permutations of system qubits is the natural next step, if the track wants that baseline.
- **Qubits next to alpha x T,** again: at FeMoco the T-optimal reflected encoding doubles its qubits for 21% fewer T, and the factor over Pauli strings moves from 62 to 51 with it.
