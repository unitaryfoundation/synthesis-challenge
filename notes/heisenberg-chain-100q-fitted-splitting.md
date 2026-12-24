# Method summary

## Approach

`submissions/heisenberg-chain-100q-fitted-splitting/circuit.txt` is one step of a fourth-order
palindromic product formula, repeated six times, whose six pass weights are fitted to this task's
own commutator bound instead of taken from a textbook splitting.

The frontier entry `baseline-heisenberg-chain-100q-bm4-certified` uses the Blanes-Moan fourth-order
splitting (BM4). Its leading error constant at this Hamiltonian is `c4 = 5.141`, so at six steps the
bound `sum_m c_m / (m+1) / steps^(m+1)` that `verify/certified.py` checks is `1.909e-4`, above the
`0.98 * epsilon / 6 = 1.633e-4` that a six-step entry may use: BM4 must take seven steps. Fitting the
weights lowers `c4` to `4.104`, and the six-step bound `1.544e-4` then fits.

The weights lie on a three-dimensional manifold. The palindromic ramp `half + reversed(half)` has
five free shares (`half[0..4]`, with `half[5] = 0.5 - sum`); `rows[0]` and `rows[1]` vanish
identically, and `rows[2] = rows[3] = 0` are the two fourth-order constraints. A Levenberg-Marquardt
step on the coefficients of `rows[2]`, `rows[3]` (as functions of the five shares, by finite
differences of `verify/certified.py`'s `formula_rows`) projects a nearby small-`c4` guess onto that
manifold, leaving a residual of `2.5e-9` at `c4 = 4.10395`.

## Key parameters and reproducibility

- **Task:** `lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3`
- **Compiler / recipe:** even-odd grouping, middle group 2 (`[even bonds, field, odd bonds]`), six
  steps, declared expansion order 6, one shared rotation precision `1.033288e-08`. The half-ramp is
  `[0.08550275722249391, 0.1284876977657264, 0.20929199673177978, -0.360728396980548,
  0.3223717140561214, 0.11507423120442645]`. Rotations are synthesised by `baselines.GridSynth`
  (pygridsynth 2.0.0) and the step is assembled as in `baselines.certified_formula`.
- **Source code:** built with the tools in this repository (`verify/certified.py`,
  `baselines/baselines.py`); the fitting script itself is unpublished.

## Results and tradeoffs

The verifier reports T-count 1,567,248, T-depth 25,968, ancillas 0 and certified error 9.990e-4,
below epsilon = 1e-3. Against `baseline-heisenberg-chain-100q-bm4-certified` (T-count 1,654,072,
T-depth 27,230) this cuts T-count by 5.3% and T-depth by 4.6%, from one fewer step paid for with a
slightly finer rotation precision. The declared regime is `instance_specific`, because the weights
were chosen by looking at this task's own error.
