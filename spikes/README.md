# Spikes for v0.2

Prototypes behind the dated v0.2 fieldnotes. They are not trusted code: the verifier, the board and the checks never import them, and nothing here changes what v0.1 accepts.

- `extsim.py`: a simulator with RZ, the 4-T logical AND and its measured uncomputation, and an exact integer tracker for lookup and SELECT circuits.
- `oracles.py`: unary iteration, QROM, state preparation and block encodings, with their checks.
- `erasure.py`: the published lookup that erases a whole register by measurement, with an exact check. Run it to build and check both circuits at 101,475 words, in one to two minutes.
- `lookup_pilot.py`: whether anything beats the published lookup on AND count, AND depth and ancillas, with parallel and compressed variants. Builds and checks every circuit of `fieldnotes/2026-12-23-v02-lookup-pilot.md` in about twenty minutes.
- `arith_pilot.py`: whether a quantum-arithmetic track has room to improve on published circuits, for `fieldnotes/2026-12-23-v02-arithmetic-pilot.md`. A bit check over every input for circuits of X, CNOT, AND and measured AND uncomputation, and the 1/sqrt(x), multiplication and squaring circuits it compares. `strong` sweeps the strengthened baseline and the joint coefficient search in four processes, for about ten minutes of CPU time; `rsqrt`, `products` and `timing` each take a few minutes. Tested in `tests/test_arith_pilot.py`.
- `arcsin_pilot.py`: the same question for a second function, arcsin(e^(-z/2)), next to 1/sqrt(x), for `fieldnotes/2026-12-24-v02-arcsin-pilot.md`. `headline` rebuilds every circuit the note quotes and checks each with two simulators, in a few minutes; `sweep`, `refine` and `lanes` are the three passes over the grid, saved part by part, for a few hours of CPU time, and `report` prints the frontiers. Tested in `tests/test_arcsin_pilot.py`.
- `shift_pilot.py`: the same functions at 10 output bits, and arcsin at 16, where slopes made of shifts and adders compete with the multiplier and the lookup, for `fieldnotes/2026-12-24-v02-ten-bit-pilot.md`. `headline` rebuilds and double-checks every circuit the note quotes; `sweep`, `refine` and `search` are the saved passes, for a few hours of CPU time, and `report` prints the frontiers. Tested in `tests/test_shift_pilot.py`.
- `select_rotations.py`: a checked bound for whole block encodings with basis rotations inside SELECT, at any width, and a simulator to test it.
- `double_factorization.py`: the circuits it checks, for H4 and longer hydrogen chains, with their T-counts. Prints the figures of `fieldnotes/2026-12-23-v03-select-basis-rotations.md` in one to three minutes; `--only` runs one part.
- `v03_candidates.py`: whether a 2D lattice, the Schwinger chain or SYK would make v0.3 tasks, for `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md`. `census` takes minutes, one `tune` up to half an hour.
- `run.py`: prints the figures quoted in the measured-uncomputation and block-encoding notes, in under a minute.
- `size_scaling.py`: whether rankings on small members of a family hold on larger ones.
- `rotation_track.py`: step and rotation counts at longer evolution times. Heisenberg takes a few minutes, the other tasks seconds.
- `long_time.py`: whether a longer evolution time on the two chains would stop rounding to whole steps from ranking the formulas, for `fieldnotes/2026-12-24-v03-longer-time-pilot.md`. `sweep` computes exact errors and can be resumed, a few minutes per case at 8 qubits and ten or more at 10; `report` judges them in seconds; `tune` builds a verified circuit in a quarter of an hour. Tested in `tests/test_long_time.py`.
- `high_precision.py`: eight product formulas on the family members at epsilon = 1e-6 over Clifford+Rz, with fitted angles, the verifier's rounding, ancillas and T-counts. Most commands take under a minute, `tcount` and `fit` minutes.
- `error_bounds.py`: a provable error bound for the board's methods, and the T-count each needs when it is tuned to that bound. Minutes per task.
- `certified_bound.py`: the same bound without the 2^n matrix, on sums of Pauli strings, to see whether it can be checked at 100 qubits. Seconds for a chain; the 8x8 Hubbard lattice takes over ten minutes.
- `hamming_weight.py`: Hamming-weight phasing on the best Hubbard circuits, which trades ancillas for T gates. It searches for as long as `--seconds` says.
- `exchange_ancilla.py`: the same question for a proposed Heisenberg family member. Minutes at 8 sites.
- `molecular_candidates.py`: molecules past 8 qubits (10-qubit and Z2-tapered active spaces, and two growing families): tapered Hamiltonians, spectra and what product formulas cost. The molecules need PySCF and OpenFermion, in a separate environment described at the top of the file.
- `paired_rotations.py`: the chain families with equal rotations paired into one parity-controlled gate built from axis words, and the choice of its splitting on held-out Hamiltonians (`select`). Its circuits are the family entries `heisenberg-chain-o4-paired-rotations` and `hubbard-chain-o4-paired-rotations`. Minutes to an hour per member.
- `state_prep.py`: a check for state preparation that simulates one column, densely or over the nonzero amplitudes only, and its cost per gate. Under a minute.
- `state_prep_methods.py`: rotation trees, matrix product, fitted, Dicke, amplitude-amplified and lookup circuits compared under that check, for `fieldnotes/2026-12-23-v03-state-preparation.md`. Each part takes from one minute (`size`) to half an hour (`weights`). Both are tested in `tests/test_state_prep.py`.
- `det_pilot.py`: whether loading a pinned list of Slater determinants (H8, H10 and stretched N2, pinned in `det_lists.json`) would make a task, for `fieldnotes/2026-12-24-v03-determinant-loading-pilot.md`: two bit checks, the published isometries and their tuning, random controls and the red team. The default run rebuilds the quoted circuits in a few minutes; `sweep` takes about five minutes a list. Tested in `tests/test_det_pilot.py`.
- `n2_task.py`: how the formula, layouts and fitted angles of the 10-qubit N2 task were chosen, for `fieldnotes/2026-12-24-v03-stretched-n2-task.md`: the choice on held-out molecules (`select`), its check on N2 (`rates`), layers against ancillas (`layers`), fitted angles (`fit`) and circuits through the verifier (`build`). A minute or two each on a free machine; `build` takes longer.
- `relevance_scale.py`: how tight the bound of `verify/certified.py` is on 2D lattices, the Ising model and Schwinger against the exact error at 12 qubits (`tight`, a few minutes on a busy machine), and its units of work, steps and estimated T gates at 100 qubits (`scale`, seconds to minutes a model), for `fieldnotes/2026-12-24-relevance-and-scale.md`. Tested in `tests/test_relevance_scale.py`.
- `public_compilers.py`: Qiskit, TKET and PyZX on the scored tasks. It needs its own environment, described at the top of the file and pinned in `public_compilers.txt`.

```sh
uv run --frozen --group dev python spikes/run.py
uv run --frozen --group dev python spikes/rotation_track.py lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3
uv run --frozen --group dev python spikes/rotation_track.py --verify
```

The claims and the refused circuits are tested in `tests/test_spikes.py`, `tests/test_erasure_spike.py`, `tests/test_lookup_pilot.py`, `tests/test_select_rotations.py`, `tests/test_high_precision.py`, `tests/test_molecular_candidates.py`, `tests/test_v03_candidates.py` and `tests/test_relevance_scale.py`.
