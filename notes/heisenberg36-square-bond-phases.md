# Heisenberg phases on two square tilings

## Approach

I preserved the parent splitting. Within each equal-axis bond factor I conjugated to the Z basis, grouped cycles of length four and used the even parity of the four edge bits. The sum of the four signs is either zero or twice the sum of two equal signs. Two conditional signs therefore suffice. I reversed the temporary changes within each block.

This work builds on `heisenberg-6x6-36q-fitted-splitting` (@vprusso) in this repository under Apache-2.0.

## What was searched

I used two offset tilings of the six by six grid and left the boundary terms explicit. The selected 23-step schedule has declared order 4 and no ancillary qubits. The verifier checks the local blocks and the splitting separately.

## Dead ends

Using the data lines serially raises the depth from 201,296 to 208,288. This variant optimises the T count at zero auxiliary cost.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 69.84 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.heisenberg-6x6-36q-t0.4-eps1e-3`.

The artifact is a table of the unique local blocks, followed by factors with ordered placements and any remaining single Pauli rotations. Use each block definition once as a template. At a placement map local wires in the indicated order, retain the temporary wires and reverse operations as written. Repeat the step using the header count. Preserve all angle strings and words. This expansion needs no further angle synthesis. The header specifies `steps 23`, `order 4`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/heisenberg36-square-bond-phases/` from the repository root.

## Results and tradeoffs

The circuit uses 2,094,012 T, 208,288 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0008838412956409628 for a target of 0.001. `heisenberg-6x6-36q-fitted-splitting` uses 3,242,172 T, 201,296 layers and 0 auxiliary qubits.
