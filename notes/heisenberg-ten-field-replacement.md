# A field-word substitution for the ten-site chain

## Approach

I retained the parent parity blocks. I formed the target-relative unitary, removed the trace phase and projected the Pauli response of the field words onto 32 eigenvectors at each edge of its Hermitian sine. For each candidate I removed the phase of the relative two by two matrix and used its Pauli components to estimate the spectral width.

This work builds on `heisenberg-10q-parity-blocks-word-choice` (@MathysRennela) in this repository under Apache-2.0.

## What was searched

I screened seven expensive near-diagonal words, trying up to 15 tolerances and four phase conjugations. I changed the first word on line zero, checked the full overlap, then merged commuting phases using the public rewrite pass. The final gate list is fixed.

## Dead ends

The linear model suggested a smaller error than the full overlap gave. I kept its largest promising count reduction only after a dense check.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 24.16 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3`.

The artifact lists the final Clifford and T words as data. Start with the header register size, then take the records in file order. Expand each numbered wire word left to right on that wire. Keep every two-wire record at its indicated position and respect its argument order. The compact records determine the complete gate list, including basis changes and phase corrections.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/heisenberg-ten-field-replacement/` from the repository root.

## Results and tradeoffs

The circuit uses 2,945 T, 505 layers and 0 auxiliary qubits. Its measured or bounded error is 0.000981847459020809 for a target of 0.001. `heisenberg-10q-parity-blocks-pauli-merging` uses 2,948 T, 505 layers and 0 auxiliary qubits.
