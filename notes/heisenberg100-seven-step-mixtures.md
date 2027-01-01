# Redistribution of mixed Heisenberg rotations

## Approach

I preserved the seven steps, term order and exact angle strings of the mixed baseline. I reweighted the available rotation words on each angle. For each occurrence, the word weights describe independent draws. The verifier evaluates the averaged channel. The stated resource counts apply to the compiled representation under the suite rules.

This work builds on `baseline-heisenberg-chain-100q-bm4-certified-mixed` (@mathysrennela) in this repository under Apache-2.0.

## What was searched

The starting pool was the public baseline. I retained mixtures on the lower envelope of residual sine versus lost fidelity, then optimised the error allocation with a common cost multiplier. The allocation considered 5882 menu entries. I rechecked the chosen weights at 192-bit precision.

## Dead ends

The 858,102 T starting point used 14,518 layers. The useful saving here comes from the depth reduction as well as a smaller count.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 92.05 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3-mixed`.

The artifact gives the complete factor and term order. Use the signed decimal angles exactly as written. Retain the integer weights and the literal words in each brace group. Normalise the weights of each group by their own sum. Repeat the ordered step the indicated number of times, with independent choices on every occurrence. The compact distributions determine the channel and all word precisions. The header specifies `steps 7`, `order 6`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/heisenberg100-seven-step-mixtures/` from the repository root.

## Results and tradeoffs

The circuit uses 817,824 T, 13,636 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0009992306013560603 for a target of 0.001. `baseline-heisenberg-chain-100q-bm4-certified-mixed` uses 858,102 T, 14,518 layers and 0 auxiliary qubits.
