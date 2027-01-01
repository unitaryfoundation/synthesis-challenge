# Two-site field evolution with seven kinetic layers

## Approach

I alternated diagonal potential phases with a Fourier transform, diagonal kinetic phases and an inverse transform on each four-qubit site. Both sites run together. Parity networks implement the diagonal masks.

## What was searched

I screened two proposals and kept one finalist. The time weights, in thousandths, are 49, 117, 150, 162, 152, 144, 149, 154, 149, 144, 152, 162, 150, 117, 49. Start and end with position. Each parity of the list sums to 1,000. The balanced schedule has 508 rotations at a word budget of 1.1409044199402124e-5.

## Dead ends

The ideal circuit already spent about 0.0007463 of the 0.001 error target. I retained the kinetic basis changes when assigning the remaining budget.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 1.53 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.phi4-2x4-8q-uncontrolled-t0.081-eps1e-3`.

The artifact lists the final Clifford and T words as data. Start with the header register size, then take the records in file order. Expand each numbered wire word left to right on that wire. Keep every two-wire record at its indicated position and respect its argument order. The compact records determine the complete gate list, including basis changes and phase corrections.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/phi4-two-site-palindrome-seven/` from the repository root.

## Results and tradeoffs

The circuit uses 20,668 T, 5,352 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0008204130593634715 for a target of 0.001. `nihoniumqc-phi4-paired-parity-qft` uses 23,570 T, 21,205 layers and 0 auxiliary qubits.
