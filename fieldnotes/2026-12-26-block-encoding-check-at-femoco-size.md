---
title: "Block-encoding track, step 2: the exact check of SELECT with basis rotations reaches 108 system qubits and 42 coin and index bits, with the reflection, one orbital at a time and an electron-number shift, without measurement"
date: 2026-12-26
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/381 proposes a third track, block encodings ranked by alpha x T per use, with FeMoco in the active space of Reiher et al. (arXiv:1605.03590, 54 orbitals, 108 system qubits) as its headline task. Its step 2 is to extend the exact check of `spikes/select_rotations.py` so that it reaches double-factorized encodings of that size. It also informs https://github.com/unitaryfoundation/synthesis-challenge/issues/280. The check of `fieldnotes/2026-12-23-v03-select-basis-rotations.md` stopped at 28 enumerated label bits and 31 system qubits. It did not implement the reflection rule it derived, and it never built the rotation of one orbital at a time.

The maintainer fixed two rules for the track on 2026-12-26, and everything below follows them:

- **No measurement or feed-forward.** Uncomputation is unitary. Every circuit here is built that way: a lookup is erased by running it again, and every AND_UNC is the inverse of its AND, at 4 T gates.
- **Electron-number shift.** An entry may encode H + f(N), with f(N0) zero or a declared constant at the task's electron number N0. The check proves that identity coefficient by coefficient.

The code is `spikes/select_rotations.py` (the check), `spikes/double_factorization.py` (the circuits) and `spikes/block_encoding_track.py` (the figures). The tests are `tests/test_select_rotations_large.py`, and `tests/test_select_rotations.py` still passes unchanged. What the figure commands printed is in `spikes/block_encoding_track_results.txt`.

## What the check now proves

Each extension comes with a hint, as the earlier `BEGIN` and `SCOPE` did. A hint says where to look. What a marked part does is recomputed from its gates, so a wrong hint can only cause a refusal or a looser bound.

### 1. Structured labels: coins are counted, not enumerated

Alias sampling compares a uniform coin of mu bits with a loaded limit l. The earlier check enumerated every coin value, so mu was bounded by 28 bits of label in all.

- **The comparison is proved on its structure.** A `COMPARE` block names its coin, limit and flag. It may hold only X, CNOT, AND and AND_UNC, on the coin, the limit, the flag and clean work. The check runs it once on reduced ordered binary decision diagrams, with the coin and limit bits interleaved as variables. It proves that the flag ends as [coin < limit], or its negation, for every coin and every limit value. A ripple comparator keeps the diagrams to a few nodes per bit, so the cost grows with mu, not with 2^mu.
- **The coin cannot leak any other way.** After the block, the coin and every work qubit it touched are locked. No gate outside may write them, and no gate may read the coin or any qubit whose value changed. The flag, and the limit if it is unchanged, may be read. The second `COMPARE` on the same coin must be the gate-by-gate inverse of the first, which restores every locked qubit. A coin is compared once, or once more after a reflection draws it again.
- **The flag becomes a label bit, with an exact count.** For each value of the enumerated bits, the number of coins that give flag 1 is l or 2^mu - l, an integer. Two flags on the same coin, one in each half of a reflection, get the joint counts min(l1, l2), max(l1 - l2, 0), max(l2 - l1, 0) and 2^mu - max(l1, l2). Coins on different registers are independent.

So a label is the enumerated index bits plus one bit per flag, with integer weights. The block is the same weighted sum over labels as before, so the theorem of the earlier note holds unchanged.

**Checked against enumeration.** Without the hints, the same circuit is checked the old way, every coin bit enumerated. On H4 with the squares expanded (7 coin bits), the bound, the operator error and every other figure are identical. The structured check uses 10 label bits, the enumerated one 16. For each of the four encodings below, at 3 coin bits, both ways gave the same bound on H4, H6 and H8.

### 2. Adders by structure

An adder into the phase gradient register was checked by its truth table over every register value and every angle that occurs. That table has 2^(b + 1 + bits of the angle index) entries, too many at b = 16 and hundreds of angles. The same diagrams now prove, once per gate pattern, that the block maps the register x to x + d(q, controls) for every x and every control value. d is read off the diagram for each angle that occurs. A pattern is the gate list with its qubits replaced by their roles, so one proof serves all 848 adder blocks of the 108-qubit case. On H4 the two methods give identical results, and a broken carry is refused by both.

### 3. More than 31 system qubits

The limit came from Majorana masks and per-input Pauli tables held in 64-bit integers. Pauli tables are now multi-word and masks are Python integers, so no part of the check depends on the width any more. Two places still grow with it:

- The rotated operator in Majorana form is a tensor of (2n)^4 entries. Past 2^26 entries the check refuses that form, which is sound, and asks for the target as integrals.
- **The fermion form** takes over. A rotation is accepted only if its 2n x 2n matrix is a real orbital rotation for each spin, checked entry by entry. Then n_i rotates exactly to sum_ab R_ia R_ib a_a^dag a_b, and n_i n_j for i != j to a two-body tensor with no remainder, because the rows of R are orthogonal. The derived operator and the target are compared as normal-ordered coefficients, two-body ones antisymmetrised, so equal operators give exactly zero.

The fermion bound is the smaller of two valid ones: the sum of the coefficients, and a factored form. The factored form writes the operator in centred one-body operators a_a^dag a_b - delta_ab / 2, of which a Z string is a product, and bounds products by a singular value decomposition over pairs of orbitals. A test rebuilds random operators from this form to 1e-15. It is looser than the spectral norm: 0.235 against a true error of 0.103 on H2, and 2.9e-3 against 8.6e-4 for the Pauli-string bound on H4. The two forms derive the same operator, to 3e-16 on H2 and 1e-12 on H4.

### 4. The reflection

A `REFLECT` block holds H on the reflected qubits, a classical middle D, and H again. The diagrams prove that D restores its qubits and work, and that its phase is s(1 - 2|0><0|) with s = 1 or -1. At that point every qubit other than the reflected ones must hold a function of the outer label alone, checked on every label bit. The reflected qubits must hold their own labels, and both halves must be complete block encodings, each with its own scope. Then the block is

- s (E_(o,a)[V2(o,a) V1(o,a)] - 2 E_o[E_b[V2(o,b)] E_a[V1(o,a)]]),

the rule the earlier note derived, with V1 and V2 the halves and o the outer label. The first term is taken over the joint law of the two halves' flags. When both halves rotate a label the same way, V2 V1 is F^dag P2 P1 F and stays a single Pauli in that basis. A word error enters at most three times per half.

**Against simulation.** H2 in STO-3G, with the reflection, rotating the whole basis or one orbital at a time, at 2 coin bits and 4 angle bits: 44 and 42 qubits, followed amplitude by amplitude with `simulate_block`. The derived operator equals the simulated block to 1.8e-14. Against H + f0, the dense error is 0.103 and the bound 0.1035. The tests repeat this at 1 coin bit and 2 angle bits.

**Refused:** D without its sign flip (a valid reflection, the wrong one: by the bound), D with an AND missing, a missing Hadamard, a qubit left depending on the reflected labels, a measurement anywhere in the circuit, alpha off by 1% and f0 off by 0.01.

### 5. One orbital at a time

`encode_reflected` builds double factorization with the reflection (von Burg et al., arXiv:2007.14460). With `one_orbital`, each label (t, k) turns orbital 0 onto column k of the basis U_t, in n - 1 Givens rotations whose angles are looked up by (t, k), and applies Z to orbital 0. Only the first n - 1 rotations of a full decomposition reach orbital 0, so the result is exact. It needs n - 1 rotations per spin and kind instead of n(n - 1)/2, at the price of a lookup over (t, k) instead of t. Its alpha is that of the published formula, 4.772 on H4, as the earlier note estimated. A basis turned by 0.05 in one plane is refused by the bound.

### 6. The shift identity

`certify(..., shift={"f": (f0, f1, f2), "electrons": N0, "value": v})` adds f(N) = f0 + f1 N + f2 N^2 to the target before the comparison, in Pauli strings or as fermion operators. It refuses the circuit unless f(N0) = v. The reflected encodings use it at once: the reflection encodes 2(O/lambda)^2 - 1, so each factor leaves a constant, and f0 is that constant from the formulas. With f1 and f2 nonzero, an encoding built from the integrals of H + f1 N + f2 N^2 passes against H with that f, and fails with f2 off by 0.01. On the 4-electron sector of H4, alpha B is H + f(4) within the bound, checked densely.

## Figures

All circuits are without measurement, at mu = 12 coin bits on each register and an epsilon of 1e-2, with b = 14, 15 and 16 angle bits for H4, H6 and H8. T per use leaves out the gradient state. The bound is the one against Pauli strings: a spectral norm on H4, the sum of Pauli coefficients on H6 and H8. Check times are processor seconds, summed over threads, on a shared machine with a load of 12 to 50, not the pinned runner. On H4 most of that time is the dense spectral norm of a 256 x 256 matrix, whose threads spin on a busy machine; the rest of the check takes under half a second there. The "+ shift" rows encode H + f1 N + f2 N^2, with (f1, f2) fitted to the alpha formula by Nelder-Mead, and are checked against H with that shift.

| Chain | Encoding | alpha | T per use | alpha x T | Qubits | Bound | Check (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| H4 | Pauli strings | 7.145 | 7,168 | 5.12e4 | 92 | 6.5e-5 | 17.4 |
| H4 | squares expanded | 7.292 | 18,760 | 1.37e5 | 191 | 9.2e-4 | 22.7 |
| H4 | reflection, whole basis | 4.772 | 16,672 | 7.96e4 | 221 | 8.6e-4 | 16.2 |
| H4 | reflection, one orbital | 4.772 | 12,736 | 6.08e4 | 173 | 8.6e-4 | 19.4 |
| H4 | one orbital + shift | 2.940 | 12,736 | 3.74e4 | 173 | 8.4e-4 | 21.5 |
| H6 | Pauli strings | 10.740 | 62,056 | 6.66e5 | 116 | 5.4e-4 | 1.2 |
| H6 | squares expanded | 15.881 | 117,472 | 1.87e6 | 351 | 6.7e-3 | 11.3 |
| H6 | reflection, whole basis | 9.727 | 50,144 | 4.88e5 | 378 | 7.4e-3 | 2.4 |
| H6 | reflection, one orbital | 9.727 | 36,928 | 3.59e5 | 218 | 8.1e-3 | 2.6 |
| H6 | one orbital + shift | 6.367 | 36,928 | 2.35e5 | 218 | 6.5e-3 | 2.3 |
| H8 | Pauli strings | 16.242 | 223,592 | 3.63e6 | 136 | 6.0e-4 | 5.1 |
| H8 | squares expanded | 27.406 | 147,392 | 4.04e6 | 584 | 7.8e-3 | 25.7 |
| H8 | reflection, whole basis | 16.151 | 86,336 | 1.39e6 | 611 | 9.0e-3 | 4.7 |
| H8 | reflection, one orbital | 16.151 | 52,736 | 8.52e5 | 261 | 1.01e-2 | 8.2 |
| H8 | one orbital + shift | 11.232 | 52,736 | 5.92e5 | 261 | 7.5e-3 | 7.5 |

H8 with one orbital at a time misses epsilon by 1% on the Pauli-coefficient bound, and passes on the fermion bound, 8.0e-3. On the other rows the fermion bound is within a factor 3.4 of the Pauli one, and below it on H6 and H8.

- **The reflection lowers alpha by 35 to 41%** against the squares expanded, to the published formula's 4.772, 9.727 and 16.151. The earlier note only estimated these; they are now built and checked.
- **One orbital at a time cuts T per use by 24 to 39%** against rotating the whole basis, and the gap grows with the chain.
- **Without measurement, the rotated encoding now beats Pauli strings on alpha x T** from H6 on: by 1.9 times on H6 and 4.3 on H8. On H4 the Pauli strings still win, 5.1e4 against 6.1e4, as the earlier note found with measurement and without the reflection.
- **A fitted shift lowers alpha by 38, 35 and 31%** on H4, H6 and H8, and then the rotated encoding wins on H4 too, by 1.4 times; by 2.8 on H6 and 6.1 on H8.

These are baselines built the same way, not the best published circuits: every lookup is unary iteration run twice, and the T per use of every row would change with measured uncomputation. Whether the Pauli strings would win back H6 with a cheaper lookup was not measured.

**Cross-checks on every row without a shift:** at 3 coin bits, structured labels and enumeration gave the same bound. Alpha 1% too large is refused, with bounds of 3.2e-2 to 2.8e-1. A gate dropped from the first rotation block, or the first CZ onto the system for Pauli strings, is refused with bounds of 1.8 to 112. The shifted encodings are refused with alpha or f off in `tests/test_select_rotations_large.py`.

### At FeMoco size

`python spikes/block_encoding_track.py large --n 54 --mu 16 --b 16`, run once under a memory cap: a random double-factorized Hamiltonian on 54 orbitals with four factors (`random_factorized` in `spikes/double_factorization.py`, seed 381), rotated one orbital at a time, without measurement.

- **Size:** 108 system qubits, 1,116 qubits in all and 715,719 gates. There are 42 block qubits: 3 bits of factor and 16 of coin outside, 7 of spin-orbital and 16 of coin inside. The check enumerates 10 of them, and counts the coins through 3 flags. The 848 adder blocks share one gate pattern, so one diagram proof covers them all (on a 12-orbital case, 176 blocks and one proof).
- **Figures:** alpha 1,744.8, because the random integrals are large, not chemical; T per use 153,752.
- **Bound:** 8.84, which is 5.1e-3 alpha. Nearly all of it is operator error: 16-bit angles, 16-bit alias weights and the looser fermion norm. The leakage is 4.3e-2, from the gradient words.
- **Refused:** with alpha 1% too large the bound is 152.
- **Cost:** 468 s to build, most of it the factorization of a 2,916 x 2,916 supermatrix. The check took 1,694 processor seconds summed over threads, at a peak memory of 2.4 GB. The same check on 20 orbitals took 39 s and 263 MB.

## What the check does not prove

- **The rounding allowance is still an estimate.** Tables, truth tables, diagrams, loaded angles and label counts are exact integers. The rotation matrices, the fermion tensors and the final comparison are in doubles, with a generous operation count, not a proven bound.
- **The scope still enumerates its inputs,** up to 20 bits. With the reflection, FeMoco needs about 9 bits of factor and 7 of spin-orbital, so this holds. The squares expanded into pairs would need 22 or more.
- **The fermion form is narrower.** It needs real orbital rotations per spin and Z strings of at most two qubits at a rotated place, and it forms products only of one-body operators. A Pauli-string SELECT past 31 qubits stays in the Majorana form, which needs no tensor there.
- **One reflection per circuit,** each half with Paulis at one place. Tensor hypercontraction, nested reflections and a second squaring are not covered.
- **The leftover-Clifford phase** is still computed on at most 12 qubits, as before. Larger leftovers are refused.
- **The 108-qubit case is not FeMoco.** It is a random Hamiltonian with four factors. FeMoco's integrals (Zenodo record 17066718) were not fetched, and its factorization has far more than four factors. The check's cost grows with the number of factors, through its labels and rotation rows, and as n^6 in the final singular value decompositions, so its time on FeMoco is not known.
- **T-depth and ancilla trade-offs** are not measured.
- **These are baselines.** Lookups are unary iteration, run twice. The shift was fitted to alpha alone, and nothing was tuned for alpha x T.

## What step 3 of issue 381 needs from this

A trusted check in `verify/` would need the declaration of the hints and the shift, the integrals as the target format for large tasks, and an exact rounding bound for the doubles. It would also need a decision on which of the two norms is the ranked encoding error. Everything above is in `spikes/` and is not trusted code.
