# PyZX 0.10.9 with default settings on the Heisenberg chain family

## Approach

A public compiler run as it is, to show what general compilation costs next to structured methods. It does not advance the frontier.

- **Input:** a second-order Suzuki formula over the Pauli terms in task-file order, with nothing special-cased for any member.
- **Compiler:** PyZX 0.10.9: Pauli gadgets as CNOT ladders, then `teleport_reduce` and `basic_optimization` with their default settings. PyZX stops at Rz rotations, which go through gridsynth (`pygridsynth 2.0.0`, with the `GridSynth` wrapper in `baselines/baselines.py`).
- **Cleanup:** `peephole_circuit` from `baselines/baselines.py`. No ancillas.

## Key parameters and reproducibility

- **Tuned on the exact error:** per member, the number of steps and one rotation precision shared by the whole circuit, so the entry is `general`.
- **Source code:** `spikes/public_compilers.py`, with versions pinned in `spikes/public_compilers.txt`. Each member is rebuilt by `spikes/public_compilers.py pyzx <member task id> --steps <steps> --precision <precision>`, with the values in the table below.
- **Search:** the script's own `tune()` loop, with two differences that only affect how the values were found. Its step limit was raised above the default of 30, which the 10-qubit member `10q-f1` needs more than, and the error was evaluated with a faster exact simulator. Each final circuit was built by the unmodified script and checked by the verifier.

## Results

Each circuit has 0 ancillas. The gate cap is 400,000, and the dense-op cap is 5,800 at 10 qubits with no ancillas.

| member | steps | rotation precision | T-count | T-depth | dense ops | gates | error |
|---|---|---|---|---|---|---|---|
| 4q | 16 | 5.011872336272715e-06 | 19,266 | 19,266 | 632 | 50,758 | 9.628e-04 |
| 6q | 22 | 3.3496543915782657e-06 | 44,632 | 44,632 | 1,442 | 120,324 | 9.681e-04 |
| 8q-f1 | 25 | 1.4125375446227497e-06 | 75,812 | 75,812 | 2,291 | 194,961 | 9.730e-04 |
| 8q-f2 | 25 | 1.584893192461111e-06 | 76,012 | 76,012 | 2,291 | 195,861 | 9.498e-04 |
| 8q-f3 | 28 | 7.079457843841373e-06 | 74,144 | 74,144 | 2,564 | 188,569 | 9.533e-04 |
| 10q-f1 | 33 | 1.995262314968875e-06 | 128,234 | 128,234 | 3,881 | 327,394 | 9.100e-04 |
| 10q-f2 | 28 | 3.981071705534969e-06 | 96,432 | 96,432 | 3,296 | 245,217 | 9.550e-04 |
| 10q-f3 | 31 | 9.99999999999996e-07 | 124,684 | 124,684 | 3,647 | 329,858 | 9.778e-04 |
