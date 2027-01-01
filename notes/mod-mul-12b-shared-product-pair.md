# Two factored products for the 12-bit multiplier

## Approach

I rewrote the multiplier from Salvador Torres Gomis (@Sasatds), based on the suffix predictor by @CYBELYSIA. Number forward ANDs from one. Products 16, 21 and 22 give AB, BD and ABJ. Their combination used at product 25 is BD XOR ABJ. The later products 43 and 44 use AC and ABC, with BD added to ABC for the last output. I use B(D XOR AJ) in the first position and B(D XOR AC) in the second. Both expressions are exact in the Boolean ring. This takes four forward products in place of five. I keep AC for the other output.

This work builds on `mod-mul-12b-early-release` (@Sasatds) in this repository under Apache-2.0.

## What was searched

I tested erasing AB by itself, then erasing both AB and BD. Moving another product later saved one more wire but cost a layer. I compared the reassociation and the delayed version on all 4096 words, including the three words outside the specified output domain. No random seed is needed.

## Dead ends

Recomputing AB at its second use added an AND. The paired replacement needs two extra layers relative to the parent. I have no proof of optimality.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 0.06 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `arithmetic.mod-mul-12b`.

Read the parent circuit in file order. A and B are the left and right controls of forward AND 16, D is the right control of 21, J that of 22 and C that of 43. The left controls at 21 and 22 are B and AB. AND 44 has controls AB and C. Omit AND 16. Just before forward AND 18 build AJ on wire 27. Omit AND 21. Replace product 22 by B(D XOR AJ) on 33. Remove the two additions from 32 to 0 around AND 25. At the old erasure of product 22 undo both new temporaries, in reverse order. Replace forward AND 44 by B(D XOR AC) on 34, using AC on 24. Omit the old addition from 32 to 34 and the old erasures of products 16 and 21. Use wires 27 and 32 in place of wires 39 and 38 respectively for the later part. For each changed product, synthesize the controls by binary elimination on the live wire truth tables including an affine constant. Use a distinct pivot for the second control and restore all control transformations in reverse. The gate list provides the exact pivots, CNOT order and output wiring.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/mod-mul-12b-shared-product-pair/` from the repository root.

## Results and tradeoffs

The result uses 43 ANDs at depth 19 with 14 auxiliary wires. The error is zero on 4093 residues. All 4096 inputs retain their original values and leave the auxiliary wires clear. The immediate parent uses 44 ANDs at depth 17 with 16 auxiliary wires.
