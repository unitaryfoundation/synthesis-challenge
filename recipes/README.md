# Rebuild recipes (`recipes/`)

A recipe is a short script that builds a merged entry's circuit again, from the task file and the functions in [`baselines/baselines.py`](../baselines/baselines.py). The tests rebuild every recipe and compare it with `submissions/<id>/circuit.txt` byte for byte, and the board links to it from the entry's page and from its row in every task table.

It is optional, and it changes nothing about an entry's rank. It is worth writing because a circuit alone does not say how to get the next one.

```sh
uv run --frozen --group dev python recipes/rebuild.py <id>
```

## Writing one

- **File:** `recipes/<id>.py`, for an entry already on `main`, in its own pull request.
- **Contents:** `TASK`, the task id, and `build(task, b, synth)`, which returns `(n_qubits, gates)`. `task` is the task file, `b` is the `baselines` module and `synth` a fresh `GridSynth`. [`heisenberg-10q-multirate-error-budget.py`](heisenberg-10q-multirate-error-budget.py) is a complete example. For a task checked by a bound, `build` returns the product formula instead, as a `b.certified.Formula`; see [`heisenberg-chain-100q-fitted-splitting.py`](heisenberg-chain-100q-fitted-splitting.py).
- **What it rebuilds:** the final circuit, not the search that found it. Write the search's result down as data: the step count, the precision, the term order, or the word chosen for each rotation.
- **Precision:** give floating-point settings in full. gridsynth's output changes in discrete jumps.
- **Dependencies:** the repository's own `dev` group and nothing else, no network access, and about a minute at most.

If the code needs more than that, publish it in a repository of its own and cite it from `notes/<id>.md` with its full commit. This repository does not run code from elsewhere.
