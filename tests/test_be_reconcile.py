"""The improved builders of `spikes/double_factorization.py` and the corrected model of `spikes/be_estimates.py`.

Select-swap lookups without measurement, the lean reflected encoding, and the model's T count equal to the
built circuit's, part by part.
"""

import functools
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import be_estimates as be  # noqa: E402
import double_factorization as df  # noqa: E402
import extsim  # noqa: E402
import select_rotations as sr  # noqa: E402

PARTS = ("PREPARE outer", "PREPARE inner", "SELECT data", "SELECT rotations", "reflection")


@functools.cache
def h4():
    terms, n = df.h4()
    h, g = df.integrals(terms, n)
    return terms, h, g


def shift_of(f0, electrons):
    return {"f": (f0, 0.0, 0.0), "electrons": electrons, "value": f0}


def per_use(tally):
    return sum(t for p, t in tally.items() if p != "phase gradient")


@pytest.mark.parametrize("swap", ("clean", "kept"))
@pytest.mark.parametrize("k,d,w,s", [(4, 16, 3, 1), (5, 23, 4, 2), (6, 64, 2, 3), (3, 5, 5, 2)])
def test_select_swap_loads_and_its_inverse_erases(k, d, w, s, swap):
    """Every index gives its word, then the inverse leaves every qubit but the index at 0, with no phase."""
    rng = np.random.default_rng(k * 100 + d)
    data = [int(x) for x in rng.integers(0, 1 << w, d)]
    B = df.Builder(False, lambda *_: s, swap)
    index = B.take(k)
    out = B.lookup(index, data, w)
    ops_load = list(B.ops)
    B.erase(index, out, data)
    assert sr.t_count(B.ops, False) == df.lookup_pair_t(k, d, w, s, swap) == be.pair(k, d, w, s, swap)
    full = data + [0] * ((1 << k) - d)
    j = np.arange(1 << k)
    bits = np.zeros((B.n, 1 << k), dtype=np.int64)
    for i in range(k):
        bits[index[i]] = j >> (k - 1 - i) & 1
    got, _, _, ph = extsim.track_classical(B.n, bits, ops_load)
    assert list(sum(got[q] << (w - 1 - i) for i, q in enumerate(out))) == full and not ph.any()
    got, _, _, ph = extsim.track_classical(B.n, bits, B.ops)
    assert (got == bits).all() and not ph.any()


@pytest.mark.parametrize("kw", [{"lean": True}, {"lean": True, "blocks": "min_t"},
                                {"lean": True, "blocks": lambda *_: 1, "swap": "kept"}],
                         ids=("lean", "lean, select-swap", "lean, kept swaps"))
def test_lean_reflection_matches_simulation(kw):
    """H2 with the lean layout: the block, followed amplitude by amplitude, is what the check derives."""
    h, g = df.hydrogen_chain(2)
    c, alpha, _, f0 = df.encode_reflected(h, g, 1, 1, 2, pg_delta=1e-1, **kw)
    B, leak = sr.simulate_block(c)
    r = sr.certify(c, df.strings_of(alpha * B, 4), alpha, measured=False)
    assert r["reflection"] == -1 and r["operator_error"] <= r["pg_error"] + r["rounding"] + 1e-12
    terms = df.pauli_strings(h, g)
    error = np.linalg.norm(alpha * B - sr.dense(sr.string_terms(terms), 4) - f0 * np.eye(16), 2)
    bound = sr.certify(c, terms, alpha, measured=False, shift=shift_of(f0, 2))["bound"]
    assert error <= bound <= 1.1 * error


def test_lean_layout_encodes_the_same_operator_on_h4():
    terms, h, g = h4()
    kw = {"measured": False, "keep": True}
    a, alpha, ta, f0 = df.encode_reflected(h, g, 8, 8, 12)
    b, beta, tb, f1 = df.encode_reflected(h, g, 8, 8, 12, lean=True, blocks="min_t")
    assert alpha == beta and f0 == f1 and per_use(tb) < per_use(ta)
    ra, rb = (sr.certify(x, terms, alpha, shift=shift_of(f0, 4), **kw) for x in (a, b))
    da, db = sr.pauli_terms(ra["derived"]), sr.pauli_terms(rb["derived"])
    assert max(abs(da.get(p, 0) - db.get(p, 0)) for p in da.keys() | db.keys()) < 1e-12
    assert rb["bound"] == pytest.approx(ra["bound"], rel=1e-9)
    # Refused like the old layout: alpha 1% off.
    assert sr.verdict(b, terms, alpha * 1.01, 5e-3, measured=False, shift=shift_of(f0, 4)).startswith("bound")


@pytest.mark.parametrize("swap", ("clean", "kept"))
@pytest.mark.parametrize("mu", [(8, 8), (12, 12), (14, 16)])
def test_model_is_the_built_reflected_circuit_part_by_part(mu, swap):
    terms, h, g = h4()
    c, alpha, tally, _ = df.encode_reflected(h, g, *mu, 14, lean=True, blocks="min_t", swap=swap)
    m = be.reflected(4, len(df.factors(h, g)[2]), alpha, 14, mu=mu, swaps=(swap,), stages=True)
    assert {p: tally.get(p, 0) for p in PARTS} == m["stages"] and per_use(tally) == m["T"]
    assert c["n"] <= m["qubits"] <= c["n"] + 10


@pytest.mark.parametrize("swap", ("clean", "kept"))
def test_model_is_the_built_pauli_circuit(swap):
    terms = h4()[0]
    c, alpha, tally = df.encode(df.pauli_groups(terms), 8, 12, measure=False, blocks="min_t", swap=swap)
    m = be.unitary_plain([len(terms)], 8, alpha, None, mu=12, swaps=(swap,))
    assert per_use(tally) == m["T"] and c["n"] <= m["qubits"] <= c["n"] + 10


def test_pr_383_figures_are_kept_by_reflected_383():
    """The old model, unchanged, under its own name: FeMoco at 25 bits as `be_estimates_results.json` has it."""
    r = be.reflected_383(54, 1167, 296.90971827927353, 25)
    assert (r["T"], r["qubits"]) == (737034, 12950)


@pytest.mark.parametrize("cap", (None, 180, 260))
def test_the_models_choice_of_blocks_and_swaps_is_built(cap):
    """Both swap kinds allowed, with a qubit cap: the circuit built at the model's choice has its T and fits."""
    terms = h4()[0]
    alpha = sum(abs(c) for _, c in terms)
    m = be.unitary_plain([len(terms)], 8, alpha, None, mu=12, cap=cap)
    choice = {(1 << m["index"], m["index"] + 12): (m["blocks"][0], m["swaps"][0]),
              (len(terms), 17): (m["blocks"][1], m["swaps"][1])}
    c, _, tally = df.encode(df.pauli_groups(terms), 8, 12, measure=False, blocks=lambda k, d, w: choice[d, w])
    assert per_use(tally) == m["T"] and c["n"] <= m["qubits"] <= (cap or m["qubits"])
