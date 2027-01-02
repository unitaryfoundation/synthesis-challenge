"""Sparse SYK with random-sign couplings at 10 qubits: the pilot of issue 506, rerun on the baseline tuner.

    python spikes/sparse_syk.py [seed ...]

For each seed (default 1 to 5) the instance is sparse_syk_binary(10, 4, seed) of suite/generate/build_suite.py, the
syk(10, per_majorana=4, binary=True, seed=seed) of spikes/v03_candidates.py, at its own spectral-rule time. Each is
an in-memory task with the caps of the suite's task (0 ancillas, 400,000 gates, 4,500 dense ops). BM4 at the fewest
steps is tuned by baselines.tune_suzuki in the two layouts of the task's baselines: diagonalised groups in parallel
layers ("layered-one-rate") and equal rotations paired by parity ("layered-pairs-one-rate"). Every circuit printed
has passed verify.verify_circuit. Seed 1 is the suite's task. The figures are in
fieldnotes/2027-01-02-sparse-syk-pm-j-10q-pilot.md. Minutes per seed; no file is written.
"""

import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "suite" / "generate")]
import baselines  # noqa: E402
import build_suite  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

N = 10
LAYOUTS = (baselines.PAIRED_ONE_RATE, baselines.LAYERED_ONE_RATE)


def instance(seed):
    """The in-memory task of one seed, at its spectral-rule time."""
    terms = build_suite.sparse_syk_binary(N, per_majorana=4, seed=seed)
    evals = np.linalg.eigvalsh(hamiltonian_matrix(N, terms))
    t = build_suite.spectral_rule_time(evals)
    return {"id": f"sparse-syk-seed{seed}", "track": "molecular-evolution", "model": "sparse_syk_binary_10q",
            "system_qubits": N, "target_qubits": N, "controlled": False, "t": t, "epsilon": 1e-3,
            "max_ancillas": 0, "max_gates": 400000, "max_dense_ops": 4500,
            "terms": [[p, c] for p, c in terms]}


def main(seeds):
    for seed in seeds:
        task = instance(seed)
        for layout in LAYOUTS:
            best = baselines.tune_suzuki(task, baselines.GridSynth(), baselines.BM4, layout, log=lambda m: None)
            if best is None:
                print(f"seed {seed} t={task['t']} {layout}: no passing circuit", flush=True)
                continue
            _, r, steps, precision = best
            res = r["resources"]
            print(f"seed {seed} t={task['t']} {layout}: steps={steps} precision={precision:.3e} T={res['t_count']} "
                  f"T-depth={res['t_depth']} gates={res['total_gates']} dense={r['dense_ops']} "
                  f"eps_op/eps={r['error']['achieved_error'] / task['epsilon']:.3f}", flush=True)


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or range(1, 6))
