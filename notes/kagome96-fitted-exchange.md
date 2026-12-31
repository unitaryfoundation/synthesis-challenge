# Method summary

## Approach

The circuit implements the open kagome Hubbard task on exactly 96 wires. It uses the two spin wires of each of the 48 sites as data throughout. The open boundary matters. There are 81 bonds, each with two spin choices and an X and a Y hopping string per spin. Together with 48 on-site ZZ interactions this gives 372 Pauli strings.

The fourth-order step alternates groups of hopping and interaction terms. A five-wire hopping block can act on three sites of a spin chain while retaining the two intervening Jordan-Wigner wires. Block 0, for example, contains `X0Z1X2`, `Y0Z1Y2`, `X0Z1Z2Z3X4` and `Y0Z1Z2Z3Y4` with the same signed coefficient `-0.0007270182896778263`. The endpoints 2 and 4 share the endpoint 0. The whole block has a single gate sequence costing 100 T or inverse-T gates.

## What was searched

This is an instance-specific splitting for time 12.8 and tolerance 0.001. The final choices expose a tradeoff between the 539 repetitions and the precision paid for inside every repetition. Even one additional T per step would cost 539 T gates over the evolution.

Another degree of freedom is how often a phase can be shared. Here 320 placements each handle two on-site ZZ terms, leaving 22 single ZZ rows. Sharing is local to the specified groups. The 842 explicit Pauli rows use 13 distinct gate words. They still have to be executed at every occurrence. The submission does not record discarded candidates or random seeds.

## Dead ends

Two tempting simplifications fail simple checks. Omitting the intervening Z operators on a hopping path loses the sign change for odd occupancy between its endpoints. Also, deleting a whole step while leaving the coefficients unchanged removes about `12.8 / 539 = 0.02374768` of integrated coefficient on each unit-strength ZZ term. That changes the intended time. The coefficient check alone cannot measure the resulting unitary error.

## Tools and compute

The provenance names GPT-6 and OpenAI CLI. The counts can be reproduced in Python. NumPy and SciPy suffice for a separate small-matrix check of the four- and five-wire blocks. A rotation synthesizer such as pygridsynth is unnecessary for replay because the words are supplied. The submitted data specify neither library versions nor the original search cost.

## Reproduction

Use `lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3@0.18.0`. The ordered choices are in `submissions/kagome96-fitted-exchange/circuit.txt`. The following line ranges include both endpoints and count the header as line 1.

1. Use 539 repetitions of the order-4 formula. Lines 5–166 are a zero-based dictionary of 34 blocks. Nineteen act on five data wires and fifteen on four. Every work-wire count is zero. Keep the signed decimal coefficients and complete gate lists at their written precision.
2. Starting at line 167, read each `factor` in order. A `place` maps the block's local wire indices to the physical indices in the given tuple. Take the gate list once per placement. The local terms describe its target. On a standalone Pauli row the last field is the exact word to apply. Case matters, including `T` versus `t`. No seed or rounding rule is needed.
3. For an example of phase sharing, block 2 on lines 15–18 contains `Z0Z1` and `Z2Z3`, both with coefficient `0.001471543039567289`. The initial CNOTs collect the pair parities on local wires 1 and 3. The next CNOT combines them on wire 3. The sequence uses those same data wires to distinguish the phase branches and reverses the parity operations. There are six placements of this block, each costing 104 T or inverse-T gates.
4. The central factor is number 33, lines 1175–1241. The last 32 factors repeat the first 32 in reverse factor order with the text inside each factor unchanged. Expanding placements gives term counts `90, 96, 34, 64, 88, 64, 34, 96` repeated eight times, followed by 90. That is 4,618 occurrences per step. Summing the exact signed decimals by string over the whole run recovers 12.8 times each task coefficient within `1.1e-15`. The bound check also has to account for the splitting and the synthesized gates.

## Results and tradeoffs

The 1,176 placements contribute 117,508 T or inverse-T gates per step. The 410 X-ended, 410 Y-ended and 22 ZZ single rows add 74,574. This gives `539 × 192,082 = 103,532,198` T gates, T-depth 19,074,132 and zero ancillas. The parity work ties up data wires, so reducing the number of phase words need not reduce depth by the same fraction.
