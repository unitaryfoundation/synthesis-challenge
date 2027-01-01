# H4 excitation sweeps as a single channel

## Approach

A deterministic member is a probability-one distribution on unitaries. I retained the parent circuit exactly and changed its task declaration to evaluate that distribution against the mixed task. The underlying synthesis and the grouping are those of the cited parent. The same sole author is listed on both entries.

This work builds on `h4-excitation-sweeps` (@CYBELYSIA) in this repository under Apache-2.0.

## What was searched

I tested one deterministic transfer for this task. There is no random seed or new fit. The verifier applies the target criterion for this task to the transferred words.

## Dead ends

The transfer saves zero gates relative to the parent. The useful comparison is with the starting point on this separate task.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 22.31 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3-mixed`.

Take `submissions/h4-excitation-sweeps/circuit.txt` and replace line 2 with `task molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3-mixed`. Retain its LF line ending and every other byte, including the final LF.

All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/h4-excitation-sweeps-single-channel/` from the repository root.

## Results and tradeoffs

The circuit uses 21,844 T, 2,875 layers and 4 auxiliary qubits. Its measured or bounded error is 0.0005498574610680053 for a target of 0.001. `baseline-h4-chain-8q-multirate-mixed` uses 44,392 T, 37,548 layers and 0 auxiliary qubits.
