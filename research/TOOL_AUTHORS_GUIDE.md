# Tool authors: verify your construction in 15 minutes

A practical guide for compiler, QROM, block-encoding, and quantum-arithmetic tool authors turning an existing construction into a verified Synthesis Challenge entry.

## 1. Quick-start builders (all tracks)

Run any starter offline with repository dev dependencies (`uv sync --frozen --group dev`):

- **Evolution (simulated Clifford+T):** `uv run --frozen python starter/example_trotter.py --steps 12 --precision 1e-5 --out gates.json`
- **Block-encoding (H₄ Pauli-LCU):** `uv run --frozen python starter/be_pauli_lcu.py`
- **Arithmetic (exact 12-bit mod-mul):** `uv run --frozen python starter/arithmetic_kernel.py`
- **Bound-checked formulas (36/96/100q):** `uv run --frozen python starter/bound_formula.py --task lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3`

## 2. Converting from Qiskit, TKET, PyZX, or OpenQASM

- **OpenQASM 2.0 Clifford+T:** `uv run --frozen python cli/synth.py import-qasm circuit.qasm --out gates.json`
- **Unsynthesized `RZ/H/CX` circuits** (zero edits to `pyproject.toml`/`uv.lock` via `uv run --with`):

```sh
uv run --with qiskit --with pygridsynth python starter/tool_adapters.py ops.json --out gates.json --rz-precision 1e-7
uv run --with pytket --with pygridsynth python starter/tool_adapters.py ops.json --out gates.json --rz-precision 1e-7
```

Remember **endianness**: Synthesis Challenge is **big-endian** (character `k` of a Pauli string acts on qubit `k`), whereas Qiskit labels Pauli strings little-endian. Reverse qubit indices when exporting from Qiskit.

When declaring a fixed accuracy rule (e.g., tolerance `rz_precision` chosen solely from the task's error budget, not searched per rotation), your entry qualifies as `"training_regime": "general"` (see [`../SUBMIT.md`](../SUBMIT.md)).

## 3. Three worked block-encoding examples

1. **Pauli-LCU with `SCOPE` marks:** see `submissions/h4-reto-44/` (`synthesis-block-encoding 1`, 71 logical qubits).
2. **Compressed-coin LCU with `COMPARE` flags:** see `submissions/h8-pauli-lcu-158-22-205/` (`label_bits` 20, `flags: 1`).
3. **Double-factorized recipe (`reflected-df-one-orbital-1`):** see `submissions/baseline-be-h4-chain-8q-df-reflected/`, `spikes/double_factorization.py`, and `spikes/be_recipe_writer.py`.

## 4. Annotating PREPARE/SELECT circuits

The verifier (`verify/block_encoding.py`) treats marks (`BEGIN`/`END`, `SCOPE`/`ENDSCOPE`, `COMPARE`/`ENDCOMPARE`, `REFLECT`) as **hints recomputed from the gates** — wrong marks only loosen the bound or fail verification; they are never blindly trusted.

## 5. Ranked axes and uncomputation accounting

| Track | Ranked axes (lower is better) | Uncomputation accounting |
|---|---|---|
| `molecular-evolution` / `lattice-evolution` | T-count, T-depth, ancillas | Unitary Clifford+T gates |
| `block-encoding` | α × T per use, T-depth, logical qubits | Charges 4 T per `ANDDG`; `T (meas. eq.)` shown unranked |
| `arithmetic` | AND-count, AND-depth, ancillas | Charges 0 `and_count` on `AND_UNC` (measurement-based uncompute) |

## 6. Caps, blobs, and the tool-developer exception

- Always check task caps before submitting: `max_label_bits`, `max_qubits`, `max_operations`, `max_ancillas`, `max_dense_ops`.
- Check rotation synthesis error before calling `pygridsynth` with `cli/synth.py check-rz`.
- For large circuits, use hash-pinned `"blob": true` hosting (see [`../SUBMIT.md`](../SUBMIT.md)); `cli/synth.py blob <id>` packages a deterministic `.txt.gz` and canonical envelope (available once #646 lands).
- **Tool-developer `"general"` configuration exception:** maintainers of a public tool may file one published `"general"` configuration on every scored task their tool supports, chosen without running it on these tasks (see [`../SUBMIT.md`](../SUBMIT.md)).
