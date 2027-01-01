# Two-link blocks for Schwinger evolution

## Approach

I selected disjoint pairs of equal-weight links within a factor. A basis change on each link maps XX plus YY to two single-site Z terms. On three of the four sites I computed the parity and the carry, phased them at two different angles, and uncomputed the temporary state.

This work builds on `schwinger-truncated-100q-fitted-splitting` (@vprusso) in this repository under Apache-2.0.

## What was searched

I kept four steps of declared order 4 and used 21 distinct blocks in 2,640 placements. The maximum simultaneous auxiliary demand is 32. The placement data specify every selected link and each leftover term.

## Dead ends

Keeping all individual words at the parent precision would preserve its 1,271,872 T count. The grouped version trades 32 auxiliaries for fewer rotations.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 36.53 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3`.

The artifact is a table of the unique local blocks, followed by factors with ordered placements and any remaining single Pauli rotations. Use each block definition once as a template. At a placement map local wires in the indicated order, retain the temporary wires and reverse operations as written. Repeat the step using the header count. Preserve all angle strings and words. This expansion needs no further angle synthesis. The header specifies `steps 4`, `order 4`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/schwinger100-two-link-blocks/` from the repository root.

## Results and tradeoffs

The circuit uses 1,084,584 T, 23,280 layers and 32 auxiliary qubits. Its measured or bounded error is 0.0009407655266048166 for a target of 0.001. `schwinger-truncated-100q-fitted-splitting` uses 1,271,872 T, 24,512 layers and 0 auxiliary qubits.
