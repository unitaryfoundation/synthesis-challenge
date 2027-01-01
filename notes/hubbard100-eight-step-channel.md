# Eight steps of mixed Hubbard evolution

## Approach

I used commuting groups of sizes 100, 96 and 150. One step contains 25 factors and 2,752 rotations. I chose eight steps of declared order 6. For each occurrence, the word weights describe independent draws. The verifier evaluates the averaged channel. The stated resource counts apply to the compiled representation under the suite rules.

This work builds on `baseline-hubbard-chain-100q-bm4-certified-mixed` (@mathysrennela) in this repository under Apache-2.0.

## What was searched

I screened nine and eight steps. I pooled words from the eight-step calculation and the mixed baseline, then used a convex hull to allocate the remaining error among the 24 distinct angles. The allocation considered 77 menu entries. I rechecked the chosen weights at 192-bit precision.

## Dead ends

The first allocation cost 900,608 T and 28,864 layers. Refitting the word weights made it possible to shorten both.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 128.69 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3-mixed`.

The artifact gives the complete factor and term order. Use the signed decimal angles exactly as written. Retain the integer weights and the literal words in each brace group. Normalise the weights of each group by their own sum. Repeat the ordered step the indicated number of times, with independent choices on every occurrence. The compact distributions determine the channel and all word precisions. The header specifies `steps 8`, `order 6`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/hubbard100-eight-step-channel/` from the repository root.

## Results and tradeoffs

The circuit uses 850,464 T, 27,520 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0009998450729640802 for a target of 0.001. `baseline-hubbard-chain-100q-bm4-certified-mixed` uses 1,045,368 T, 33,498 layers and 0 auxiliary qubits.
