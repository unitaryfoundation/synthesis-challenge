# TKET (pytket 2.18.6) with default settings on the Heisenberg chain family

## Approach

A public compiler run as it is, to show what general compilation costs next to structured methods. It does not advance the frontier.

- **Input:** a second-order Suzuki formula over the Pauli terms in task-file order, with nothing special-cased for any member.
- **Compiler:** TKET (pytket 2.18.6): one `PauliExpBox` per term, then the `PauliSimp` pass with its default settings. TKET stops at Rz rotations, which go through gridsynth (`pygridsynth 2.0.0`, with the `GridSynth` wrapper in `baselines/baselines.py`).
- **Cleanup:** `peephole_circuit` from `baselines/baselines.py`. No ancillas.

## Key parameters and reproducibility

- **Tuned on the exact error:** per member, the number of steps and one rotation precision shared by the whole circuit, so the entry is `general`.
- **Source code:** `spikes/public_compilers.py`, with versions pinned in `spikes/public_compilers.txt`. Each member is rebuilt by `spikes/public_compilers.py tket <member task id> --steps <steps> --precision <precision>`, with the values in the table below.
- **Search:** the script's own `tune()` loop, with two differences that only affect how the values were found. Its step limit was raised above the default of 30, which the 10-qubit member `10q-f1` needs more than, and the error was evaluated with a faster exact simulator. Each final circuit was built by the unmodified script and checked by the verifier.

## Results

Each circuit has 0 ancillas. The gate cap is 400,000, and the dense-op cap is 5,800 at 10 qubits with no ancillas.

| member | steps | rotation precision | T-count | T-depth | dense ops | gates | error |
|---|---|---|---|---|---|---|---|
| 4q | 16 | 4.731512589614793e-06 | 16,596 | 11,104 | 538 | 43,311 | 9.702e-04 |
| 6q | 22 | 3.5481338923357457e-06 | 40,748 | 28,004 | 1,377 | 109,146 | 9.795e-04 |
| 8q-f1 | 25 | 1.584893192461111e-06 | 71,236 | 49,662 | 2,291 | 183,157 | 9.573e-04 |
| 8q-f2 | 26 | 3.5481338923357457e-06 | 69,386 | 48,366 | 2,382 | 177,251 | 9.785e-04 |
| 8q-f3 | 28 | 7.079457843841373e-06 | 69,552 | 48,332 | 2,564 | 176,827 | 9.542e-04 |
| 10q-f1 | 33 | 1.995262314968875e-06 | 122,220 | 85,928 | 3,979 | 312,666 | 9.122e-04 |
| 10q-f2 | 28 | 3.5481338923357457e-06 | 92,824 | 64,324 | 3,379 | 235,189 | 9.752e-04 |
| 10q-f3 | 31 | 1.2589254117941636e-06 | 117,942 | 82,970 | 3,739 | 311,355 | 9.516e-04 |
