---
title: "v0.3 targets: a Schwinger family and one 3x3 lattice fit the caps, dense SYK does not"
date: 2026-12-23
author: "@MathysRennela"
task: "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3"
agent_model: "Claude Sonnet 5.6"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/204 asks which of a genuinely two-dimensional lattice, the 1+1D Schwinger model and the SYK model, if any, should become v0.3 tasks. The script is `spikes/v03_candidates.py`, with tests in `tests/test_v03_candidates.py`. Nothing in the suite changes.

- **Lattices,** open boundaries: the disordered Heisenberg model and spinless fermions with hopping 1 and nearest-neighbour repulsion 2 (t-V, Jordan-Wigner, row-major), on 2x3, 2x4 and 3x3 grids, and Heisenberg also on 2x2. The 2x3 Hubbard ladder (U = 2) is tapered from 12 to 10 qubits by its two spin parities, in the half-filled sector.
- **Schwinger:** staggered Kogut-Susskind with the gauge fields removed by Gauss's law, a g = 1, m/g = 1/2, no background field, at 6, 8 and 10 qubits.
- **SYK:** 2n Majoranas with coupling variance 6 J^2 / (2n)^3 and J = 1. Dense keeps every quartet. The sparse model (arXiv:2008.02303) keeps 4 per Majorana, with Gaussian couplings or with random signs. One seeded instance per size.

Each time follows the spectral rule on the full space, and epsilon is 1e-3. Circuits are product formulas with gridsynth, tuned by `baselines/baselines.py` and checked by `verify/verify.py`, under the 400,000-gate cap. Dense-op caps are not calibrated for these models, so dense ops are compared with the caps of the open families: 8,000 at 8 qubits, and 5,800, 2,300 and 1,100 at 10 qubits with 0, 1 and 2 ancillas. Nothing is calibrated at 9 qubits, where the 10-qubit caps are used.

## Outcome

### Dense SYK: no

| | 8 qubits | 10 qubits |
|---|---|---|
| Pauli terms | 1,820 | 4,845 |
| Rotations in one second-order step | 3,639 | 9,689 |

One second-order step at 8 qubits has 12,497 dense ops (cap 8,000), about 516,000 gates (cap 400,000) and about 184,000 T gates. Its formula error alone is 194 times epsilon. Second-order error falls as the square of the step count, so it would need about 15 steps, which is an extrapolation to about 2.8 million T gates. The 10-qubit model is larger in every respect.

The estimate in the issue holds for the term counts and the rotations per step, and is too kind on dense ops: these circuits use 3.4 per rotation and not 1. Consecutive rotations can share a dense op, so another compiler could do much better on that count, but no layout removes the gates of 3,639 synthesized rotations.

### Sparse SYK: fits at 6 and 8 qubits, not at 10

| | 6 qubits | 8 qubits | 10 qubits |
|---|---|---|---|
| Terms / commuting groups | 48 / 14 | 64 / 16 | 80 / 17 |
| Fourth order, T-count | 46,004 (tuned) | 64,520 (tuned) | about 73,000 |
| Dense ops | 3,182 | 4,737 | 6,536 |

The 10-qubit column is an estimate: two steps have a formula error within epsilon, and the T-count uses the mean word of 40 angles. The same estimate came out 9% and 11% below the two tuned circuits. Second order needs 13 steps and 8,486 dense ops at 10 qubits. So the cheapest formula tried is 13% over the 10-qubit cap before any ancilla. Random-sign couplings give the same layout and nearly the same figures.

No ancilla method tried lowers its T-count: the angle-sharing rules need diagonal groups or two-body bonds. T-depth is within 2% of T-count at 8 qubits, so there is little to parallelise in this layout.

### Lattices and Schwinger

Tuned circuits. T-count and T-depth are for the best formula tried without ancillas, then with 2 ancillas sharing equal angles.

| Model | Qubits | Terms | t | Order, steps | T / T-depth | Dense ops | With 2 ancillas: T / T-depth |
|---|---|---|---|---|---|---|---|
| Heisenberg 2x2 | 4 | 16 | 0.24 | 4, 2 | 11,360 / 5,196 | 558 | 4,888 / 1,894 |
| Heisenberg 2x3 | 6 | 27 | 0.15 | 4, 2 | 21,488 / 8,270 | 1,098 | 9,316 / 3,552 |
| Heisenberg 2x4 | 8 | 38 | 0.10 | 4, 1 | 14,138 / 4,018 | 756 | 5,950 / 1,902 |
| Heisenberg 3x3 | 9 | 45 | 0.092 | 4, 1 | 19,484 / 5,984 | 972 | 7,976 / 3,602 |
| t-V 2x3 | 6 | 21 | 0.34 | 4, 2 | 15,780 / 10,664 | 908 | 12,684 / 5,852 |
| t-V 2x4 | 8 | 30 | 0.25 | 2, 8 | 18,576 / 10,152 | 992 | 16,180 / 6,186 |
| t-V 3x3 | 9 | 36 | 0.21 | 4, 1 | 15,672 / 8,680 | 807 | 11,190 / 4,188 |
| Hubbard 2x3, tapered | 10 | 46 | 0.17 | 4, 1 | 16,980 / 11,776 | 887 | not tried |
| Schwinger | 6 | 25 | 0.13 | 2, 4 | 5,668 / 2,732 | 252 | 4,424 / 2,162 |
| Schwinger | 8 | 42 | 0.062 | 2, 2 | 4,588 / 1,352 | 208 | 3,972 / 2,080 |
| Schwinger | 10 | 63 | 0.034 | 2, 1 | 3,798 / 1,120 | 163 | 3,202 / 1,618 |

- **Everything here fits with a wide margin.** Without ancillas no circuit uses more than 17% of the dense-op cap it is compared with, and with 2 ancillas none more than half. No tuned circuit of either order uses more than 15% of the gate cap.
- **Ancillas matter on every model tried.** Sharing lowers T-count by 57% to 59% on Heisenberg, where a bond's three rotations become one on the AND of its two qubits, by 13% to 29% on t-V, and by 13% to 22% on Schwinger. So each would give an ancilla-bearing baseline that stays on the frontier.
- **Parity ancillas help little.** Three of them took Schwinger 6q from 2,732 to 2,004 T-depth, but changed T-depth by 6% or less on Heisenberg 2x2 and 2x3 and t-V 2x3, and raised it at Schwinger 8q (1,352 to 1,514).

### Multi-size families

- **Schwinger is a natural family.** One rule builds every even size and 12 qubits fits without ancillas. One shared t must be chosen. The 10-qubit value, 0.034, keeps every size non-trivial: the identity is 0.41 off the target at 6 qubits and 1.43 at 10, against a floor of 0.01. The 8-qubit value, 0.062, would spread the 10-qubit eigenphases over 5.8 radians, well past the half circle the spectral rule allows.
- **Its weakness is that t is very short.** The full-space spread grows from 24.5 to 93.5 and comes from states of high total charge. In the zero-charge sector the rule would give 0.084 at 10 qubits in place of 0.034. At the full-space time one second-order step is enough at 10 qubits, so formula order and step count have little to decide.
- **The 2D lattices are not a natural family.** 2x2, 2x3 and 2x4 are ladders, 3x3 is the only grid with a site inside it, and 3x4 is 12 qubits with no room for ancillas. A family would compare shapes as much as sizes.

## Recommendation

1. **Promote the Schwinger chain as a family** at 6, 8 and 10 qubits. It adds a physics benchmark with long-range diagonal terms, it is cheap to verify, and ancillas have a use. Decide the shared time first: either 0.034 by the suite's rule, or a rule on the zero-charge sector, which would be a new convention.
2. **Add t-V 3x3 as one task.** It is the candidate that tests what the suite lacks: Jordan-Wigner strings across a two-dimensional lattice. Heisenberg 3x3 is the alternative if the ancilla axis matters more than the fermionic structure.
3. **Do not promote SYK now.** Dense fails the caps by a wide margin. A sparse 6 and 8-qubit pair would fit, but it is a random instance with one known seed, no ancilla method here helps it, and it stops short of 10 qubits.
4. **Leave the tapered ladder out.** It is cheap and fits, but it is still a ladder, and tapering hides the structure an entrant would use.

## What this does not show

- Only Suzuki formulas of orders 2 and 4 with one grouping per model and one shared rotation precision. No multirate, term reordering or fitted angles.
- Not every order was tuned at every size: at 9 and 10 qubits only the order that did best on the smaller sizes, or fourth order.
- No cap was calibrated. A freeze needs `calibration/calibrate_caps.py` on the pinned runner, and 9 qubits has no measured cap yet.
- The tuner ran without a dense-op cap, and verification times were not measured.
- One field draw for Heisenberg and one instance for each SYK size.

## What would make a retry worthwhile

- **SYK:** a compiler that diagonalizes each commuting group together, or merges consecutive anticommuting rotations into one synthesized word. Either could bring the 10-qubit sparse model under the cap. Random-sign couplings would then also allow angle sharing.
- **A harder Schwinger task:** a longer time, a background field or a quench from a physical state, if the suite ever scores a sector instead of the whole unitary.
- **A 2D family:** a larger qubit limit than 12.
