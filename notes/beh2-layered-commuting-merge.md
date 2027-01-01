# Commuting phase merge for a stretched molecule

## Approach

I retained the parent group exponentials and merged compatible phase rotations through Clifford changes of basis. The resulting circuit acts on the original data lines.

This work builds on `beh2-stretched-10q-layered-pairs-group-exponentials` (@MathysRennela) in this repository under Apache-2.0.

## What was searched

I applied the deterministic merging pass to the parent and scored the resulting gate list against the molecular target. There is no new coefficient fit or random seed.

## Dead ends

The gain is four T gates out of 9,600. This is a small count improvement.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 84.17 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `molecular-evolution.beh2-stretched-10q-uncontrolled-t0.48-eps1e-3`.

The artifact lists the final Clifford and T words as data. Start with the header register size, then take the records in file order. Expand each numbered wire word left to right on that wire. Keep every two-wire record at its indicated position and respect its argument order. The compact records determine the complete gate list, including basis changes and phase corrections.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/beh2-layered-commuting-merge/` from the repository root.

## Results and tradeoffs

The circuit uses 9,596 T, 3,149 layers and 2 auxiliary qubits. Its measured or bounded error is 0.0009414147983792999 for a target of 0.001. `beh2-stretched-10q-layered-pairs-group-exponentials` uses 9,600 T, 3,151 layers and 2 auxiliary qubits.
