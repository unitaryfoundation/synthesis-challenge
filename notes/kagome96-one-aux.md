# An ordered one-ancilla hopping schedule for Kagome 96

## Approach

The local block placements and direct phase rotations within a commuting factor are jobs. A shared data wire prevents two jobs from entering the same layer. I charge each layer the T-depth of its most expensive job, track the live temporary wires and keep the factor boundaries. Reordering the jobs changes when their resources become available.

This schedule adapts `hubbard-kagome-96q-weighted-hopping` (@CYBELYSIA) in this repository under Apache-2.0. The contribution is the new order within 15 factors. The weighted hopping blocks, signed coefficients and 539-step expansion come from the parent.

## What was searched

I held the 65 factors, their supports and the individual jobs fixed. The new list gives a feasible upper bound. The factor scheduling lower bounds add to the same depth of 17,784,844 after 539 repetitions. The heaviest required temporary register has one wire. These bounds apply to this job set and ranking rule only.

## Dead ends

The original job order used three auxiliary wires with a T-depth of 17,925,523. Reordering cannot remove a T instruction from a fixed job. Optimizing only the count would therefore miss the reduction in both depth and width.

## Tools and compute

The checks ran locally on CPUs using Python, NumPy, SciPy and the suite verifier. GPT-6 with OpenAI CLI assisted with search and verification. One local evaluation of this artifact took 132.43 CPU seconds. This timing excludes the search and depends on the machine.

## Reproduction

Use suite 0.18.0 and task `lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3`. Use the 30 block definitions as templates. Replace each placement by its referenced gates in the indicated wire order. Take the placements and the remaining phase operations in file order within each factor. Repeat the fourth-order step 539 times. Keep all decimal strings and rotation words. The artifact records every ordering choice, so expansion requires no scheduling heuristic or random seed.

From the repository root run `uv run --frozen python verify/verify.py submissions/kagome96-one-aux/`. The submission envelope specifies the byte length and SHA-256 of the entire circuit file.

## Results and tradeoffs

The schedule uses 104,499,164 T gates at depth 17,784,844, with 96 data wires and one auxiliary wire. This saves 140,679 layers and two auxiliary wires against the parent at fixed T count. The certified error is 0.0009999732148127404 for a target of 0.001. The zero-auxiliary schedule uses 103,532,198 T gates and depth 17,951,934. This version spends 966,966 more T gates and one more wire to remove 167,090 layers.
