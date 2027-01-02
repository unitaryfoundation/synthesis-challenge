"""The sparse SYK task with random-sign couplings (issue 506): its terms, and its two BM4 layered baselines."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "suite" / "generate"), str(ROOT / "spikes")]
import baselines  # noqa: E402
import build_suite  # noqa: E402
import v03_candidates  # noqa: E402
import verify  # noqa: E402

TASK_ID = "molecular-evolution.sparse-syk-pm-j-10q-uncontrolled-t0.4-eps1e-3"
BASELINES = {baselines.LAYERED_ONE_RATE: "baseline-sparse-syk-pm-j-10q-bm4-layered-one-rate",
             baselines.PAIRED_ONE_RATE: "baseline-sparse-syk-pm-j-10q-bm4-layered-pairs-one-rate"}


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_the_builder_draws_the_terms_of_the_candidates_spike(seed):
    """The pilot's five seeds, term for term and in the same order."""
    spike = [t for g in v03_candidates.syk(10, per_majorana=4, binary=True, seed=seed) for t in g]
    assert build_suite.sparse_syk_binary(10, per_majorana=4, seed=seed) == spike


def test_the_task_is_seed_one_with_couplings_of_one_size():
    task, _ = verify.load_task(TASK_ID)
    assert [tuple(t) for t in task["terms"]] == build_suite.sparse_syk_binary(10, 4, 1)
    assert len(task["terms"]) == 80 and len({p for p, _ in task["terms"]}) == 80
    assert len({round(abs(c), 12) for _, c in task["terms"]}) == 1
    assert task["max_ancillas"] == 0 and task["t"] == 0.4 and not task["controlled"]


def test_an_optimised_formula_is_layered_only_over_the_groups_by_size():
    task, _ = verify.load_task(TASK_ID)
    with pytest.raises(ValueError):
        baselines.build_layered_circuit(task, baselines.ExactRz(), grouping=baselines.LAYERED, steps=1,
                                        order=baselines.BM4)
    c = baselines.build_layered_circuit(task, baselines.ExactRz(), grouping=baselines.LAYERED_ONE_RATE, steps=1,
                                        order=baselines.BM4)
    assert c["n_qubits"] == 10


@pytest.mark.parametrize("grouping", list(BASELINES))
def test_the_baselines_are_one_step_of_bm4_and_cite_the_model(grouping):
    task, _ = verify.load_task(TASK_ID)
    sid = BASELINES[grouping]
    assert baselines.layered_baseline_id(task, grouping, 0, baselines.BM4) == sid
    env = json.loads((baselines.SUBMISSIONS / sid / verify.ENVELOPE_FILE).read_text())
    rec = env["recipe"]
    assert rec["order"] == baselines.BM4 and rec["grouping"] == grouping and rec["ancillas"] == 0 and rec["steps"] == 1
    assert "Blanes-Moan" in env["method"]["name"] and "higher-order-product" in env["method"]["tags"]
    assert env["provenance"]["references"] == baselines.TASK_REFERENCES["sparse_syk_binary_10q"]
    assert env["training_regime"] == "general"
