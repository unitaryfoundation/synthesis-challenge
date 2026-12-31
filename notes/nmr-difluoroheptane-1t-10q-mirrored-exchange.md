# Method summary

## Approach

This is one uncontrolled evolution for ten nuclear spins in anti-3,5-difluoroheptane at a field of one tesla. The two fluorines occupy wires 2 and 7. The other eight spins are protons. The task has eight single-Z shifts, 22 ZZ couplings and twelve pairs with both XX and YY terms. The 54 terms act for the task time 7.3, about 1.16 milliseconds in the physical model.

On a pair of like nuclei, XX and YY cancel on the even-parity states and add on the odd-parity states. In the basis `|01>, |10>` the exchange part is off-diagonal and the difference of the two Z shifts is diagonal. This is a two-dimensional rotation problem. The submission uses two mirrored exchange sweeps around one ZZ stage, with parity controls to share words across branches. The final gate order interleaves operations on different wires.

## What was searched

The submission identifies an instance-specific fit. The choices concern how to fold the shift differences into the exchange blocks, which branches can share a sequence and how to schedule the rotations. A change to one letter in a shared word affects several branches. The error of the complete ten-spin unitary is therefore the relevant test. The delivered words fix the outcome. The files give no trial count or search seed.

## Dead ends

The identity circuit has error 1.4135176968 in the task data, against an allowance of 0.001. A purely diagonal model would keep every computational basis population fixed. It cannot represent the exchange matrix element connecting `|01>` to `|10>`. A second shortcut, treating all like-spin pairs as having identical shifts, would lose the Z difference on pairs such as wires 0 and 3. Their task coefficients are `-0.013963284` and `0.047484533`.

## Tools and compute

The recorded model and harness are GPT-6 and OpenAI CLI. An independent numerical replay used Python, NumPy 2.4.6 and SciPy 1.17.1 with dense matrices of dimension 1,024. The submitted words are sufficient without another synthesis pass in pygridsynth. No original search runtime or synthesis library versions are specified in the submission.

## Reproduction

Use `molecular-evolution.nmr-difluoroheptane-1t-10q-uncontrolled-t7.3-eps1e-3@0.18.0` with `submissions/nmr-difluoroheptane-1t-10q-mirrored-exchange/circuit.txt`. The file is the full gate sequence. Apply it once.

1. Read the ten-wire header. Lines 4–922, inclusive, contain 919 instructions. Each numbered wire has a case-sensitive gate word. Read the letters left to right. Lowercase `s` and `t` are the inverses of `S` and `T`. In a CNOT row the first wire controls the second. The first three instructions are `5 H`, `3 sH` and `CNOT 5 3`. Preserve the final single-wire words through `9 HXS`. There are no free rotation angles or precision parameters.
2. Count each `T` or `t` as one T gate. For depth, start ten counters at zero. Add the count in each word to its wire. At a CNOT set the two counters to their maximum. After lines 232, 462, 692 and 922 the cumulative T counts are 474, 583, 765 and 1,162. The corresponding peak counters are 151, 180, 231 and 351.
3. For a numerical check, form the Hamiltonian from the 54 task coefficients as written. They already include the spin normalization. Diagonalize it and exponentiate each eigenvalue `e` with phase `-7.3 e`. Apply the gate sequence to the identity to obtain the circuit matrix. Form the target adjoint times this matrix. Its eigenphases occupy a short arc. Halfway between the two extremes gives the common phase that minimizes the largest chord distance.

## Results and tradeoffs

There are 609 forward T gates and 553 inverse T gates in 465 single-wire words, plus 454 CNOTs. Total T-count is 1,162, T-depth is 351 and ancilla use is zero. Relative to the trace phase, the extreme eigenphases in the numerical replay were about -0.000974342 and +0.000981480 radians. For their separation `w`, the largest chord after centering is `2 sin(w/4)`, about 0.000977911. This is a floating-point check for the specified task. The small error margin is a reason to keep the exact words.
