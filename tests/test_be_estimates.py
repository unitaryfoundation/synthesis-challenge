"""The block-encoding estimates: the cost model against the spike's built circuits, strings and check."""

import functools
import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.stats import ortho_group

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import be_estimates as be  # noqa: E402
import double_factorization as df  # noqa: E402
import oracles  # noqa: E402
import select_rotations as sr  # noqa: E402


@functools.cache
def chain(n):
    return df.hydrogen_chain(n)


@pytest.mark.parametrize("n", [4, 6])
def test_blocked_integrals_are_the_spikes(n):
    h, g = chain(n)
    h2, g2 = be.hydrogen_chain(n)
    assert np.abs(h - h2).max() < 1e-12 and np.abs(g - g2).max() < 1e-12


@pytest.mark.parametrize("n", [4, 6])
def test_majorana_coefficients_are_the_spikes_strings(n):
    h, g = chain(n)
    theirs = np.sort([abs(c) for _, c in df.pauli_strings(h, g)])
    mine = np.sort(np.concatenate([np.repeat(np.abs(a[np.abs(a) > be.CUT]), c) for a, c in be.pauli_parts(h, g)]))
    assert len(mine) == len(theirs) == 2 * n * n + n ** 4 + (n * (n - 1)) ** 2 // 2
    assert np.abs(mine - theirs).max() < 1e-12
    assert be.pauli_strings(h, g)[:2] == pytest.approx((math.fsum(theirs), len(theirs)))


def test_truncated_strings_drop_at_most_the_budget():
    h, g = chain(4)
    alpha, count, dropped = be.pauli_strings(h, g, 0.01)
    full, total, _ = be.pauli_strings(h, g)
    assert 0 < dropped <= 0.01 and count < total and alpha + dropped == pytest.approx(full)


@pytest.mark.parametrize("k,d", [(3, 8), (4, 11), (6, 33), (7, 128), (5, 17)])
def test_unary_iteration_count(k, d):
    ops = oracles.unary_iteration(list(range(k)), list(range(k, 2 * k - 1)), d, lambda c, j: [])
    assert be.ui(k, d) == sum(op[0] == "AND" for op in ops)


def built_t(groups, n_sys, mu, b):
    _, alpha, tally = df.encode(groups, n_sys, mu, b)
    return alpha, sum(t for p, t in tally.items() if p != "phase gradient")


def test_measured_model_is_the_built_pauli_circuit():
    h, g = chain(4)
    terms = df.pauli_strings(h, g)
    alpha, t = built_t(df.pauli_groups(terms), 8, 12, 0)
    assert be.measured_plain([len(terms)], 8, 12) == t == 2056
    assert be.pauli_strings(h, g)[0] == pytest.approx(alpha)


def test_measured_model_is_the_built_rotated_circuit():
    h, g = chain(4)
    alpha, t = built_t(df.factorize(h, g), 8, 12, 14)
    w, f, U, L, h1 = be.factors(h, g)
    keep = np.array([t for t in range(len(w)) if (np.abs(w[t] * np.outer(np.repeat(f[t], 2), np.repeat(f[t], 2)) / 4)
                                                  [np.tril_indices(8, -1)] > be.CUT).any()])
    m = be.df_model(w, f, L, h1, keep)
    assert be.measured_plain(m["sizes"], 8, 12, 14, flips=False) == t == 4460
    assert m["alpha_plain"] == pytest.approx(alpha, rel=1e-9)


def test_angle_error_is_what_the_check_finds():
    """The model's exact error at coarse angles against `certify` on the built circuit, up to the alias rounding."""
    h, g = chain(4)
    groups = df.factorize(h, g)
    mu = 18 - be.layout([len(items) for _, items in groups], True)[2]
    circuit, alpha, _ = df.encode(groups, 8, mu, 6)
    found = sr.certify(circuit, df.pauli_strings(h, g), alpha)["operator_pauli_norm"]
    w, f, U, L, h1 = be.factors(h, g)
    mine = be.Encoded(w, f, U, L, h1, g, np.arange(len(w)), "whole").error(6)
    assert found > 0.3 and abs(mine - found) <= alpha * 2.0 ** -mu


def test_one_orbital_rotations_rebuild_unit_columns():
    V = ortho_group.rvs(7, random_state=4)
    assert np.abs(be.one_orbital(V, None) - V).max() < 1e-12
    Q = be.one_orbital(V, 10)
    assert np.abs(np.linalg.norm(Q, axis=0) - 1).max() < 1e-12 and 0 < np.abs(Q - V).max() < 0.05


def test_exact_angles_leave_only_the_truncation():
    h, g = chain(6)
    w, f, U, L, h1 = be.factors(h, g)
    keep, bound = be.truncate(w, f, L, 0.005)
    errors = [be.Encoded(w, f, U, L, h1, g, keep, kind).error(None) for kind in ("whole", "one")]
    assert errors[0] == pytest.approx(errors[1], abs=1e-9) and 0 < errors[0] <= bound
    assert be.Encoded(w, f, U, L, h1, g, np.arange(len(w)), "one").error(None) < 1e-9


def test_fcidump_round_trip(tmp_path):
    h, g = chain(4)
    lines = [" &FCI NORB=  4,NELEC=4,MS2=0,", "  ORBSYM=1,1,1,1,", "  ISYM=1,", " &END"]
    for i, j, k, l in np.ndindex(4, 4, 4, 4):
        if i >= j and k >= l and i * 4 + j >= k * 4 + l:
            lines.append(f" {float(g[i, j, k, l])!r} {i + 1} {j + 1} {k + 1} {l + 1}")
    lines += [f" {float(h[i, j])!r} {i + 1} {j + 1} 0 0" for i in range(4) for j in range(i + 1)] + [" 1.5 0 0 0 0"]
    path = tmp_path / "h4.fcidump"
    path.write_text("\n".join(lines) + "\n")
    h2, g2, const, n, electrons = be.read_fcidump(path)
    assert (n, electrons, const) == (4, 4, 1.5) and np.abs(h2 - h).max() < 1e-13 and np.abs(g2 - g).max() < 1e-13
    path.write_text("\n".join(lines + [" 0.123 1 1 1 1"]) + "\n")
    with pytest.raises(AssertionError):
        be.read_fcidump(path)


def test_no_measurement_costs_more_than_measured():
    h, g = chain(6)
    w, f, U, L, h1 = be.factors(h, g)
    keep, _ = be.truncate(w, f, L)
    m = be.df_model(w, f, L, h1, keep)
    r = be.reflected(6, m["factors"], m["alpha_reflected"], 16)
    assert r["T"] > r["measured_T"] > 0
    capped = be.unitary_plain([1818], 12, 10.74, None, cap=r["qubits"])
    free = be.unitary_plain([1818], 12, 10.74, None)
    assert capped["qubits"] <= r["qubits"] and capped["T"] >= free["T"]
