"""Tests for Pauli block-encoding targets, per-task units, shift gating, and Mg-24 generator (issue #648)."""

import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "site"))
sys.path.insert(0, str(ROOT / "suite" / "generate"))

import block_encoding  # noqa: E402
import make_mg24_pauli  # noqa: E402
import site_block  # noqa: E402
import verify  # noqa: E402


def test_pauli_inline_target_canonical_and_validates():
    task = {
        "id": "block-encoding.toy-4q",
        "system_qubits": 4,
        "target": {
            "form": "paulis",
            "terms": [["ZIII", 0.5], ["ZIII", 0.25], ["XXII", -1.0], ["IIII", 0.0]],
        },
    }
    got = verify.block_encoding_target(task)
    assert got == [("ZIII", 0.75), ("XXII", -1.0)]

    bad_len = {"id": "t", "system_qubits": 4, "target": {"form": "paulis", "terms": [["ZI", 1.0]]}}
    with pytest.raises(RuntimeError, match="invalid Pauli string"):
        verify.block_encoding_target(bad_len)

    bad_ch = {"id": "t", "system_qubits": 2, "target": {"form": "paulis", "terms": [["QA", 1.0]]}}
    with pytest.raises(RuntimeError, match="invalid Pauli string"):
        verify.block_encoding_target(bad_ch)

    bad_coeff = {"id": "t", "system_qubits": 2, "target": {"form": "paulis", "terms": [["ZI", float("nan")]]}}
    with pytest.raises(RuntimeError, match="non-finite"):
        verify.block_encoding_target(bad_coeff)


def test_paulis_data_target_loader(monkeypatch):
    fake_npz = {
        "x_mask": np.array([0, 3], dtype=np.int64),
        "z_mask": np.array([1, 0], dtype=np.int64),
        "coeff": np.array([0.5, -1.0], dtype=float),
    }
    monkeypatch.setattr(verify, "task_data", lambda task: fake_npz)
    task = {"id": "block-encoding.toy-data", "system_qubits": 4, "target": {"form": "paulis-data"}}
    assert verify.block_encoding_target(task) == [("ZIII", 0.5), ("XXII", -1.0)]


def test_task_shift_refuses_non_electron_tasks():
    dec = {"shift": {"f": [0.0, 1.0, 0.0], "f_at_electrons": 0.0}}
    with pytest.raises(block_encoding.Refused, match="electron-number shifts"):
        block_encoding.task_shift(dec, {"system_qubits": 4, "shift": False})
    with pytest.raises(block_encoding.Refused, match="electron-number shifts"):
        block_encoding.task_shift(dec, {"system_qubits": 4})


def test_unit_aware_energy_formatting():
    ha_task = {"delta": 0.01}
    mev_task = {"delta": 0.01, "units": "MeV"}
    dim_task = {"delta": 0.01, "units": ""}
    assert site_block.units(ha_task) == "Ha"
    assert site_block.format_energy(0.01, ha_task) == "0.01 Ha (10 mHa)"
    assert site_block.format_energy(0.01, mev_task) == "0.01 MeV"
    assert "mHa" not in site_block.format_energy(0.01, mev_task)
    assert site_block.format_energy(0.01, dim_task) == "0.01"


def test_mg24_pauli_generator_deterministic():
    _, m_pf = make_mg24_pauli.build_pauli_terms(order="protons-first")
    _, m_il = make_mg24_pauli.build_pauli_terms(order="interleaved")
    assert m_pf["num_terms"] == m_il["num_terms"] == 12892
    assert m_pf["alpha_traceless"] == m_il["alpha_traceless"]
    assert m_pf["pauli_weight_median"] < m_il["pauli_weight_median"]
    assert m_pf["units"] == "MeV"


def test_paulis_data_rejects_over_63_qubits(monkeypatch):
    monkeypatch.setattr(verify, "task_data", lambda task: {})
    task = {"id": "block-encoding.too-wide", "system_qubits": 64, "target": {"form": "paulis-data"}}
    with pytest.raises(RuntimeError, match="at most 63 system qubits"):
        verify.block_encoding_target(task)


def test_block_details_handles_task_without_electrons():
    import site_pages
    task = {
        "id": "block-encoding.toy-pauli",
        "description": "Toy Pauli target",
        "delta": 0.01,
        "units": "MeV",
        "qpe": {"target_accuracy": 0.01},
        "track": "block-encoding",
        "target": {"form": "paulis", "terms": [["ZI", 1.0]]},
    }
    html = site_pages._block_details(task, task["id"], "..")
    assert "<dt>Electrons</dt>" not in html
    assert "0.01 MeV" in html


def test_a_pauli_target_verifies_end_to_end_through_check_entry():
    """A small Pauli-target task: its "paulis" target, read by `block_encoding_target`, checks a Pauli-LCU
    circuit through `block_encoding.check_entry` in the Majorana form, and a wrong sign or coefficient fails."""
    sys.path.insert(0, str(ROOT / "spikes"))
    import double_factorization as df

    terms = [("ZZI", -1.0), ("IXX", 0.5), ("XIZ", 0.25), ("IZI", 0.125)]
    n = 3
    c, alpha, _ = df.encode(df.pauli_groups(terms), n, 8, measure=False)
    c = {**c, "ops": [tuple(tuple(x) if isinstance(x, list) else x for x in op) for op in c["ops"]]}
    tid = "block-encoding.toy-pauli-3q"
    text = block_encoding.dumps(tid, c, {"alpha": alpha, "family": "pauli-lcu", "parameters": {"coin_bits": 8}})

    def task(terms):
        return {"id": tid, "system_qubits": n, "max_qubits": 1000, "delta": 0.01 * alpha, "units": "",
                "target": {"form": "paulis", "terms": [[p, c] for p, c in terms]}}

    good = task(terms)
    target = verify.block_encoding_target(good)
    assert isinstance(target, list) and not isinstance(target, block_encoding.Integrals)
    r = block_encoding.check_entry(text, good, target)
    assert r["passed"], r["reason"]
    assert r["error"]["bound"] <= good["delta"]

    wrong_sign = task([("ZZI", 1.0), *terms[1:]])
    assert not block_encoding.check_entry(text, wrong_sign, verify.block_encoding_target(wrong_sign))["passed"]
    wrong_coeff = task([*terms[:-1], ("IZI", 0.5)])
    assert not block_encoding.check_entry(text, wrong_coeff, verify.block_encoding_target(wrong_coeff))["passed"]


def test_problem_text_carries_the_task_units():
    ha_task = {"delta": 0.01, "system_qubits": 4}
    mev_task = {"delta": 0.01, "units": "MeV", "system_qubits": 4}
    assert site_block.with_units(0.01, ha_task) == "0.01 Ha"
    assert site_block.with_units(0.01, mev_task) == "0.01 MeV"
    assert site_block.with_units(0.01, {"units": ""}) == "0.01"
    assert "0.01 Ha" in site_block.pass_condition(ha_task) and "0.01 Ha" in site_block.ask(ha_task)
    assert "0.01 MeV" in site_block.pass_condition(mev_task) and "0.01 MeV" in site_block.ask(mev_task)
    assert "Ha" not in site_block.pass_condition(mev_task)
    assert "no number of electrons" in site_block.shift_text(mev_task)
