# Nine steps of a mixed transverse-field Ising formula

## Approach

I split the 100 transverse terms from the 180 bonds. One step contains 13 factors and 1,780 Pauli rotations. I assigned probability to short words on opposite sides of the target angle, limiting both average coherent residual and stochastic cost. For each occurrence, the word weights describe independent draws. The verifier evaluates the averaged channel. The stated resource counts apply to the compiled representation under the suite rules.

## What was searched

I screened 10 and 9 steps, with 8 angles selected for tuning. I chose 9 steps with declared order 6 and a uniform initial word allowance of 2.7094525407853133e-8. Each term keeps its own integer weight vector.

## Dead ends

The 10-step estimate for the splitting error was 0.00035525, but it required another full step. Nine steps spent about 0.00055895 before word synthesis.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 10.94 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3-mixed`.

The artifact gives the complete factor and term order. Use the signed decimal angles exactly as written. Retain the integer weights and the literal words in each brace group. Normalise the weights of each group by their own sum. Repeat the ordered step the indicated number of times, with independent choices on every occurrence. The compact distributions determine the channel and all word precisions. The header specifies `steps 9`, `order 6`.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/tfim100-nine-step-channel/` from the repository root.

## Results and tradeoffs

The circuit uses 622,440 T, 10,818 layers and 0 auxiliary qubits. Its measured or bounded error is 0.000949421808027282 for a target of 0.001. `baseline-tfim-10x10-100q-suzuki4-certified-mixed` uses 1,064,200 T, 18,496 layers and 0 auxiliary qubits.
