# Early release of a carry wire

## Attribution and changes

Salvador Torres Gomis (@Sasatds) modified the circuit in submissions/mod-mul-12b-suffix-prediction/ by @CYBELYSIA, merged in [#610](https://github.com/unitaryfoundation/synthesis-challenge/pull/610) at commit 342b6d74b2e4a8e5c0acb1a648dc56444643b250. The original and this derivative are distributed under the Apache License 2.0 included in the repository. The tables, prediction and most of the gate sequence are inherited. The changes are an affine control substitution, earlier cleanup and wire reuse. The deposited circuit and scripts are available at [Zenodo, DOI 10.5281/zenodo.25811350](https://doi.org/10.5281/zenodo.25811350). The gate list is byte-identical to that deposit.

## Approach

I start from @CYBELYSIA's mod-mul-12b-suffix-prediction (#610), retaining its window tables and carry prediction. The original circuit uses 41 wires. To erase wire 35 earlier, I rewrote the second control of AND number 34. Write A and B for the original controls on 8 and 7. The replacement control F on wire 4 satisfies A AND (B XOR F) = A on all 4096 words. One CNOT from A therefore repairs the new product. This frees wire 35 to hold that product and eventually output bit 3.

## What was searched

I used exact GF(2) elimination on packed truth tables. For a fixed retained control A and target product T, solve T = A F XOR L with F and L affine in available wires, excluding the wire being released. Seven product and wire pairs were screened, with the original controls and their XOR considered as fixed factors when independent of the excluded wire. No randomness. The final choice uses L = A. A separate rewrite reached the same ranked figures with 1708 operations.

## Dead ends

The screen did not find solutions for six pairs, including releasing wire 22 before the uncompute of 33 and releasing wire 34 before the uncompute of 22. This limited search gives no general lower bound.

## Tools and compute

The synthesis used OpenAI GPT-6 with Codex, Python 3.12.14, the standard library and suite 0.18.0. OpenAI GPT-6.3 Astra with Codex assisted with the submission text and independent verification using Python 3.13.7. Under one CPU-minute for the local algebra and circuit checks. No GPU.

## Reproduction

For arithmetic.mod-mul-12b, parse the circuit of mod-mul-12b-suffix-prediction (SHA-256 f7bdc90e9867237d178c4a31db4ae0ed5339fdba96540953f28996a9117e37d5). Use zero-based indices into its original operations, excluding the header. In a single forward pass apply these edits.

1. Move operations 1081 through 1111 inclusive just before 790. Omit 831 and 837.
2. Before 833 insert CNOTs targeting wire 4 with controls 1, 2, 8, 10, 15, 16, 18, 20, 22, 26, 28, 34, 37 in that order. This builds F.
3. Replace 835 by AND 8 4 35, then CNOT 8 35, then the reverse of the inserted CNOT list.
4. In all retained original operations replace 40 by 35 and replace original 35 by 38 only for indices above 1400. Use 40 qubits, preserve the original input order and replace 40 by 35 in the output list. Serialize with the arithmetic formatter.

The resulting ASCII file has 1,694 operations and SHA-256 6e261278168aec75e9476dbdab64d75260d72434f8ccd346aa939101205c14c2. I checked the reconstruction against the deposit and the control identity on all 4,096 words.

## Results and tradeoffs

The official verifier gives zero error on the 4,093 residues. All 4,096 words restore the input and clear the ancillas. I separately checked the three extra output values 0, 1337 and 2674 for inputs 4093, 4094 and 4095. AND count and depth stay at 44 and 17. Ancillas fall from 17 to 16 (5.88 percent) at the cost of 25 additional operations, from 1669 to 1694.
