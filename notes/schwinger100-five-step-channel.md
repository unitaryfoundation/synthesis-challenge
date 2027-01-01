# Five-step mixed Schwinger evolution

## Approach

I used three commuting groups of sizes 98, 100 and 342. A step has 25 factors and 3,938 rotations. I retained five steps of declared order 4. For each occurrence, the word weights describe independent draws. The verifier evaluates the averaged channel. The stated resource counts apply to the compiled representation under the suite rules.

This work builds on `baseline-schwinger-truncated-100q-bm4-certified-mixed` (@mathysrennela) in this repository under Apache-2.0.

## What was searched

I compared five and six steps, pooled the words from both schedules and the mixed baseline, and used a lower convex envelope per angle. The allocation considered 1559 menu entries. I rechecked the chosen weights at 192-bit precision. I shortened 3,926 four-word distributions with two equal pairs. For weights a, b repeated twice, I approximated the smaller fraction a divided by a+b by its nearest rational with denominator at most one billion. I retained the original distribution if the sum of absolute probability changes would exceed 1e-14. The sum across the five steps is bounded by 1.430961e-13. The shorter integer representation preserves all gate words and their order.

## Dead ends

The ideal five-step estimate was already about 0.00094434. This left under 0.000056 for all the words. The first representation occupied 2,042,617 bytes. The adjusted version occupies 1,948,445 bytes.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 38.00 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3-mixed`.

The artifact gives the complete factor and term order. Use the signed decimal angles exactly as written. Retain the integer weights and the literal words in each brace group. Normalise the weights of each group by their own sum. Repeat the ordered step the indicated number of times, with independent choices on every occurrence. The compact distributions determine the channel and all word precisions. The header specifies `steps 5`, `order 4`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/schwinger100-five-step-channel/` from the repository root.

## Results and tradeoffs

The circuit uses 823,280 T, 16,500 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0009999946449087448 for a target of 0.001. `baseline-schwinger-truncated-100q-bm4-certified-mixed` uses 918,888 T, 18,312 layers and 0 auxiliary qubits.
