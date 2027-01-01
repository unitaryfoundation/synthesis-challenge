# Paired reflections for the four-site Hubbard square

## Approach

I paired equal-magnitude signed rotations. A change to parity coordinates makes one branch trivial. On the other branch I used a conjugated Z reflection followed by a conditional bit flip. Reversing the change of coordinates restores the input convention. Here the signed pair parity itself controls the reflection. The parity update and its inverse operate on data wires, so the complete circuit uses no auxiliaries.

This work builds on `hubbard-2x2-8q-ffft-splitting-word-choice` (@FarLab) in this repository under Apache-2.0.

## What was searched

I kept the parent transform and varied the implementation of a four-phase layer, pairing matched absolute angles. The dense comparison is on all eight data lines.

## Dead ends

This choice favours the T count and zero auxiliaries. The prior 1,144 T circuit had depth 313 with two auxiliaries. This one has depth 434.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 1.08 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3`.

The artifact lists the final Clifford and T words as data. Start with the header register size, then take the records in file order. Expand each numbered wire word left to right on that wire. Keep every two-wire record at its indicated position and respect its argument order. The compact records determine the complete gate list, including basis changes and phase corrections.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/hubbard-square-paired-reflections/` from the repository root.

## Results and tradeoffs

The circuit uses 1,124 T, 434 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0007151945635443451 for a target of 0.001. `hubbard-2x2-8q-ffft-hamming-weight` uses 1,144 T, 313 layers and 2 auxiliary qubits.
