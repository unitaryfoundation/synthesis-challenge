# Ising bonds on squares and field phases on triples

## Approach

A four-cycle has even edge parity. Its equal-weight sum of four signs takes only the values 4, 0 and -4. I mapped it to two signed rotations and reversed the parity circuit. I tiled disjoint squares twice with an offset and kept the leftover boundary edges. For the field, I used a parity bit and a carry for each triple. One extra field term is left over.

This work builds on `tfim-10x10-100q-fitted-splitting` (@vprusso) in this repository under Apache-2.0.

## What was searched

I retained the parent splitting and tested three implementations of its layers. The chosen version uses 33 auxiliaries for the triples and reuses them for the squares. The order and all placements are explicit in the artifact.

## Dead ends

The serial square implementation had 801,856 T and 19,888 layers. Adding only the 25 square auxiliaries gave 12,208 layers. The triples then saved T gates at the cost of 320 layers and eight additional auxiliaries.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 27.50 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3`.

The artifact is a table of the unique local blocks, followed by factors with ordered placements and any remaining single Pauli rotations. Use each block definition once as a template. At a placement map local wires in the indicated order, retain the temporary wires and reverse operations as written. Repeat the step using the header count. Preserve all angle strings and words. This expansion needs no further angle synthesis. The header specifies `steps 8`, `order 7`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/tfim100-square-bonds-and-triples/` from the repository root.

## Results and tradeoffs

The circuit uses 683,056 T, 12,528 layers and 33 auxiliary qubits. Its measured or bounded error is 0.000787922274496017 for a target of 0.001. `tfim-10x10-100q-fitted-splitting` uses 1,053,760 T, 18,352 layers and 0 auxiliary qubits.
