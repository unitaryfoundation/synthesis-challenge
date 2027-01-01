# Concurrent controls for paired hopping rotations

## Approach

I paired equal-magnitude signed rotations. A change to parity coordinates makes one branch trivial. On the other branch I used a conjugated Z reflection followed by a conditional bit flip. Reversing the change of coordinates restores the input convention. I computed the AND of the external control and each signed pair parity into one of two clean lines. Both products are live during the reflections. The two uncomputations return those lines to zero.

This work builds on `hubbard-1x4-8q-dst-splitting-mitm` (@FarLab) in this repository under Apache-2.0.

## What was searched

I compared the serial and concurrent schedules for the same selected axes. The complete controlled map, including its relative phase, enters the error test.

## Dead ends

The serial version used 2,296 T at depth 701. Keeping both controls live reduced that to 593.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 6.79 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3`.

The artifact lists the final Clifford and T words as data. Start with the header register size, then take the records in file order. Expand each numbered wire word left to right on that wire. Keep every two-wire record at its indicated position and respect its argument order. The compact records determine the complete gate list, including basis changes and phase corrections.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/hubbard-four-site-paired-controls/` from the repository root.

## Results and tradeoffs

The circuit uses 2,296 T, 593 layers and 2 auxiliary qubits. Its measured or bounded error is 0.000807416348219217 for a target of 0.001. `hubbard-1x4-8q-dst-hamming-weight` uses 2,324 T, 550 layers and 1 auxiliary qubits.
