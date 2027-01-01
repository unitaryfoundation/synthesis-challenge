# Six steps with local Heisenberg exchange blocks

## Approach

I grouped equal XX, YY and ZZ terms by bond and kept the one-site terms separate. I kept all 25 factors and declared order 6. Preserving the accumulated times required resynthesis. I compiled the doubled rotation angles, using adjoint words for the opposite direction.

This work builds on `heisenberg-chain-100q-bm4-local-blocks` (@MathysRennela) in this repository under Apache-2.0.

## What was searched

I shortened the parent from seven steps to six and rescaled each angle by seven sixths. The word and local synthesis tolerances were 94e-9 and 105e-9. I used 392 distinct compilation keys, 15 local blocks, 5,628 placements and 3,600 explicit rotations across the six steps.

## Dead ends

The 7-step parent cost 838,320 T. A seventh-power extrapolation suggested a total error of about 0.000872 at 6 steps. The final bound comes from verifying the new words.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 104.76 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3`.

The artifact is a table of the unique local blocks, followed by factors with ordered placements and any remaining single Pauli rotations. Use each block definition once as a template. At a placement map local wires in the indicated order, retain the temporary wires and reverse operations as written. Repeat the step using the header count. Preserve all angle strings and words. This expansion needs no further angle synthesis. The header specifies `steps 6`, `order 6`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/heisenberg100-six-step-bond-blocks/` from the repository root.

## Results and tradeoffs

The circuit uses 719,988 T, 11,634 layers and 50 auxiliary qubits. Its measured or bounded error is 0.000738004339187727 for a target of 0.001. `heisenberg-chain-100q-bm4-local-blocks` uses 838,320 T, 13,454 layers and 50 auxiliary qubits.
