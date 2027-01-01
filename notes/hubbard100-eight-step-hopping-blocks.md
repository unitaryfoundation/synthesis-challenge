# Eight steps with local hopping blocks

## Approach

I grouped the four hopping terms on four lines and evaluated each site interaction as a signed two-bit product. I kept all 25 factors and declared order 6. Preserving the accumulated times required resynthesis. I compiled the doubled rotation angles, using adjoint words for the opposite direction.

This work builds on `hubbard-chain-100q-bm4-local-blocks` (@MathysRennela) in this repository under Apache-2.0.

## What was searched

I reduced nine steps to eight, multiplying every angle by nine eighths. I used a local synthesis tolerance of 72e-9, 32 compilation keys, 23 blocks and 7,352 placements. Every rotation belongs to a local block.

## Dead ends

The nine-step parent cost 1,125,990 T. A seventh-power extrapolation suggested a total error of about 0.000862 for eight steps. I used it only to screen the step count.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 133.16 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3`.

The artifact is a table of the unique local blocks, followed by factors with ordered placements and any remaining single Pauli rotations. Use each block definition once as a template. At a placement map local wires in the indicated order, retain the temporary wires and reverse operations as written. Repeat the step using the header count. Preserve all angle strings and words. This expansion needs no further angle synthesis. The header specifies `steps 8`, `order 6`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/hubbard100-eight-step-hopping-blocks/` from the repository root.

## Results and tradeoffs

The circuit uses 969,880 T, 15,592 layers and 50 auxiliary qubits. Its measured or bounded error is 0.0007268596229012406 for a target of 0.001. `hubbard-chain-100q-bm4-local-blocks` uses 1,125,990 T, 17,982 layers and 50 auxiliary qubits.
