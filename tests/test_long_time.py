"""spikes/long_time.py: its errors, its step search and its circuits against the code they replace."""

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import high_precision as hp  # noqa: E402
import long_time as lt  # noqa: E402
import verify  # noqa: E402

BLOCKS = lt.baselines.BOND_BLOCKS


@pytest.mark.parametrize("case, grouping, same", [("heisenberg-4q-f1", BLOCKS, BLOCKS),
                                                  ("hubbard-6q-u2", "middle-onsite", None)])
@pytest.mark.parametrize("formula", ["S2", "BM4", "BM6"])
def test_errors_are_the_verifiers(case, grouping, same, formula):
    t = 0.7
    task, errors = lt.case_task(case, t), lt.Errors(lt.case_task(case), grouping)
    for steps in (1, 3):
        got = errors.error(formula, steps, t)
        if same:
            assert got == pytest.approx(hp.Exact(task, same).error(formula, steps), abs=1e-9)
        circ = lt.paired_circuit(task, lt.baselines.ExactRz(), order=formula, grouping=grouping, steps=steps)
        gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in circ["gates"]]
        n = task["target_qubits"]
        assert got == pytest.approx(lt.baselines._unitary_error(n, gates, verify.target_unitary(task)), abs=1e-9)


def test_least_steps_is_the_least_from_any_guess():
    errors = lt.Errors(lt.case_task("heisenberg-4q-f1"), BLOCKS)
    for formula in ("S2", "O4"):
        found = {errors.least_steps(formula, 0.9, guess)[0] for guess in (1, 4, 60)}
        assert len(found) == 1
        steps = found.pop()
        assert errors.error(formula, steps, 0.9) <= lt.LIMIT < errors.error(formula, steps - 1, 0.9)


@pytest.mark.parametrize("case, grouping, formula", [("hubbard-8q-u2", "middle-odd", "BM4"),
                                                     ("hubbard-10q-u2", "middle-onsite", "O4"),
                                                     ("heisenberg-10q-f1", BLOCKS, "BM6")])
def test_the_cost_model_counts_the_words_of_the_circuit(case, grouping, formula, monkeypatch):
    """Every axis word appears twice as V and V^dag, and every other rotation is one gridsynth word."""
    counted = {"axis": 0, "rz": 0}

    class Synth(lt.baselines.GridSynth):
        def synthesize_rz(self, theta, precision):
            counted["rz"] += abs(math.remainder(theta, math.pi / 4)) > 1e-12
            return ()

    def word(axis, synth, precision):
        counted["axis"] += 2
        return ()

    monkeypatch.setattr(lt.baselines, "_axis_word", word)
    task = lt.case_task(case)
    blocks = grouping == BLOCKS
    lt.paired_circuit(task, Synth(), order=formula, grouping=grouping, steps=2, precision=1e-3)
    axis, single, _ = lt.content(case.split("-")[0], task["target_qubits"], grouping, formula, 2)
    assert counted["rz"] == single
    if blocks:  # a bond block looks its word up once per angle, so only an upper bound can be counted here
        assert counted["axis"] <= axis
    else:
        assert counted["axis"] == axis


def test_a_judgement_on_made_up_costs():
    def cell(**cost):
        return {f: (cost.get(f, 9.0), 10, "g", 1.1 * cost.get(f, 9.0), 1.0) for f in lt.FORMULAS}
    steady = {("a", k): cell(BM4=1.0, O4=1.3) for k in range(3)}
    j = lt.judge(steady, ["a"], 1)
    assert (j["lead"], j["other"]) == ("BM4", "O4") and j["C1"] and j["C2"] and j["C3"]
    close = {("a", k): cell(BM4=1.0, O4=1.1) for k in range(3)}
    assert not lt.judge(close, ["a"], 1)["C3"]
    swap = steady | {("a", 2): cell(BM4=1.3, O4=1.0)}
    j = lt.judge(swap, ["a"], 1)
    assert j["flips"] == ["O4/BM4"] and not j["C2"]


def test_a_sweep_resumes(tmp_path, monkeypatch):
    monkeypatch.setattr(lt, "FORMULAS", ("S2", "O4"))
    out = tmp_path / "rows.jsonl"
    lt.sweep(["heisenberg-4q-f1"], out, 60, [BLOCKS], 2)
    text = out.read_text()
    lt.sweep(["heisenberg-4q-f1"], out, 60, [BLOCKS], 2)
    assert out.read_text() == text and len(text.splitlines()) == 4
    assert all(r["errors"][str(r["steps"])] <= lt.LIMIT for r in map(json.loads, text.splitlines()))
