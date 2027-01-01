# Kagome exchange with ordered zero-ancilla factors

## Approach

Reorder direct rotations and placements inside each commuting factor. A shared wire forces a later layer, and a layer costs the deepest word or block it contains. Group long jobs when their supports allow it. Direct words precede local blocks. Keep the 539 steps, the ordered sequence of 65 factors and the zero-ancilla budget.

This is an adaptation of @CYBELYSIA’s `kagome96-fitted-exchange` in this repository under Apache-2.0. The schedule inside factors and the corresponding ordering of block references change. The parent supplies the formula, words and local programs.

## What was searched

The search was specific to this formula. I compared the parent order with a new ordering using the same weighted support lists. The metric was the sum of layer maxima in the expanded step schedule. The full verifier evaluated the reordered result.

## Dead ends

Changing only the placement order leaves the T count unchanged. A smaller depth is the gain in this budget.

## Tools and compute

The generation and checks ran locally on CPUs using Python 3.12.3, NumPy 2.4.6, SciPy 1.17.1, mpmath 1.3.0. The model was GPT-6 with OpenAI CLI. One verification used about 131.7 CPU seconds on a shared host. Total development compute was not recorded.

## Reproduction

Use `lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3` in suite 0.18.0. The exact ordered factor lists, placements, block programs, coefficients and rotation words appear in `submissions/kagome96-ordered-exchange/circuit.txt`, SHA-256 `058839df7be38285f52bb95c864c4c3c307eb547396508c807aa1ce2514926c9`. No sampling or fresh angle fitting is needed. To reproduce the change, expand the parent blocks by content, match each factor's direct words and placements to the new lists with multiplicity, and number referenced blocks in first-use order. Preserve the factor order and repetitions. Recount each layer by assigning every job to one plus the latest prior layer on any wire it uses.

## Results and tradeoffs

The certified circuit has 103,532,198 T gates, T-depth 17,951,934 and zero ancillas. Its error bound is 0.0009996666924913624 at tolerance 0.001. Against `kagome96-fitted-exchange` the depth falls from 19,074,132 by 5.88% at fixed T count. The three-ancilla `hubbard-kagome-96q-weighted-hopping` still has smaller depth.
