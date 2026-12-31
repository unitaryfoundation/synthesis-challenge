# Method summary

## Approach

This circuit uses three extra qubits on the open 48-site kagome Hubbard task. The extra space goes to a single kind of phase block. All hopping blocks act on data alone. The 96 data wires put the two spins of site `s` on wires `2s` and `2s+1`. The 81 bonds give 324 hopping strings, with X or Y endpoints and the intervening Jordan-Wigner Z string. The 48 on-site interactions give another 48 strings of type ZZ.

The step is a symmetric, fourth-order product. Hopping paths with two edges share a site. For example, block 2 contains the X and Y strings for both edges of the path 0–2–4, each with coefficient `-0.000734034740434743`. It has one gate list for the four terms. Treating the two edges as independent commuting operations would change the local evolution.

## What was searched

The submission records an instance-specific fit. The choices that can be read back are the step size, splitting coefficients, groups and actual rotation words. For this task, more steps multiply the full cost of a step. Longer words spend more T gates on synthesis. These choices must share one error allowance of 0.001 at time 12.8.

One visible choice is how to pay for equal ZZ rotations. A step has 286 placements of a block carrying two ZZ terms and 90 individual ZZ words. Only six of the paired placements use an extra wire. The file records the selected circuit and does not specify a candidate count or a search seed.

## Dead ends

A shortcut would be to use one parity phase for two equal ZZ rotations. Let the two ZZ eigenvalues be `a,b` in `{+1,-1}`. The required phase depends on `a+b`. Both `(+1,+1)` and `(-1,-1)` have the same product, yet their sums are +2 and -2. The parity can control a branch, but the branch must retain the sign. This rules out the shortcut directly.

## Tools and compute

The recorded model is GPT-6 and the harness is OpenAI CLI. A Python check can count gates and expand the placements. NumPy and SciPy can check the small block matrices. For a fresh approximation one could use pygridsynth, but the gate words here are already fixed. The submission gives no library versions or elapsed search time. The resource figures below count the circuit.

## Reproduction

Use task `lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3@0.18.0` and the complete choices in `submissions/hubbard-kagome-96q-weighted-hopping/circuit.txt`. Line numbers start at 1. Block numbers start at 0.

1. Read `steps 539` and `order 4`. Lines 5–150 define 30 blocks. Keep every decimal literal and the complete ordered list after each `gates`. The `term` lines specify that block's generator. Do not execute them as extra rotations.
2. Starting at line 151, keep the 65 factors in file order. Factor 33 is on lines 1168–1234. Factors 34 through 65 repeat factors 32 through 1 in reverse factor order. Keep the order within each factor. Substitute the listed wire tuple for the local data wires in every `place` and use its last field for the work wire. For explicit Pauli rows, use the case-sensitive word in the final column verbatim. This fully specifies the precision choices without rerunning a synthesizer.
3. Check block 16 on lines 83–86. Its two local ZZ coefficients are both `-0.0015577513799098365`. It computes the pair parities on local wires 1 and 3, combines them on wire 4, uses the controlled rotation sequence and reverses the parity computation. In factors 17 and 49 the placements are `(10,11,18,19)` with wire 96, `(22,23,46,47)` with 97 and `(70,71,94,95)` with 98. No other placement calls for a work wire.
4. Repeat the step 539 times. As a coefficient check, expand the 1,158 placements and 878 single rows into 4,618 term occurrences per step. Sum the signed decimals by Pauli string and multiply by 539. Across all 372 strings, the maximum absolute difference from 12.8 times the task coefficient is below `2.61e-14`. This checks transcription only. The task requires a separate error bound.

## Results and tradeoffs

Each step spends 115,572 T or inverse-T gates in blocks and 78,304 in single words. The total is `539 × 193,876 = 104,499,164` with T-depth 17,925,523. Three of the 50 permitted extra qubits are used. The result is for the open lattice and the task's bound check. A periodic lattice would add 15 bonds.
