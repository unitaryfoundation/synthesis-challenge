"""Tests for TermMixture and sub-circuit mixing-lemma bounds in spikes/term_mixtures.py (#465)."""

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "spikes"))

import mixtures  # noqa: E402
import term_mixtures as tm_mod  # noqa: E402


def test_term_mixture_gcd_and_validation():
    tm = tm_mod.TermMixture.from_pairs([(4, "a"), (6, "b")])
    assert tm == ((2, "a"), (3, "b"))
    assert tm.total == 5
    assert tm.probabilities == (0.4, 0.6)
    with pytest.raises(ValueError):
        tm_mod.TermMixture.from_pairs([(1, "only-one")])
    with pytest.raises(ValueError):
        tm_mod.TermMixture.from_pairs([(0, "a"), (1, "b")])
    with pytest.raises(ValueError):
        tm_mod.TermMixture.from_pairs([(True, "a"), (1, "b")])


def test_matches_single_qubit_word_delta():
    W = mixtures.rotation(0.123)
    m = mixtures.from_pairs([(3, "HT"), (5, "SHT")])
    expected = mixtures.delta(W, m)

    tm = tm_mod.TermMixture.from_pairs(list(m))
    err_fn = lambda w: [x - w0 for x, w0 in zip(mixtures.aligned(W, mixtures.matrix(w)), W)]
    b, a2, bound = tm_mod.term_mixture_components(err_fn, tm)
    assert math.isclose(bound, expected, rel_tol=1e-14, abs_tol=1e-15)
    assert b >= 0.0 and a2 >= 0.0


def test_multi_qubit_qdrift_tail_bound_is_sound():
    # Two-qubit target W = exp(-i * theta * (Z \otimes Z)) approximated by mixing I and exp(-i * phi * (Z \otimes Z)).
    Z = np.array([[1, 0], [0, -1]], dtype=complex)
    ZZ = np.kron(Z, Z)
    I4 = np.eye(4, dtype=complex)

    def exp_zz(angle):
        return math.cos(angle) * I4 - 1j * math.sin(angle) * ZZ

    rng = np.random.default_rng(42)
    for _ in range(10):
        theta = float(rng.uniform(0.001, 0.05))
        phi = float(rng.uniform(theta, 0.2))
        W = exp_zz(theta)
        U1 = I4
        U2 = exp_zz(phi)
        # Integer weights approximating p = theta / phi
        n2 = max(1, round(1000 * theta / phi))
        n1 = max(1, 1000 - n2)
        tm = tm_mod.TermMixture.from_pairs([(n1, U1), (n2, U2)])
        b, a2, bound = tm_mod.term_mixture_components(
            lambda U: U - W, tm, norm_fn=lambda M: float(np.linalg.norm(M, 2))
        )
        # Check exact Choi trace-distance bound (<= 0.5 * ||Phi - W||_diamond) via Kraus sum on maximally entangled state
        d = 4
        ket = np.eye(d, dtype=complex).reshape(-1) / math.sqrt(d)
        rho_phi = np.zeros((d * d, d * d), dtype=complex)
        for p, U in zip(tm.probabilities, (U1, U2)):
            v = np.kron(U, I4) @ ket
            rho_phi += p * np.outer(v, v.conj())
        vw = np.kron(W, I4) @ ket
        rho_w = np.outer(vw, vw.conj())
        half_trace_dist = 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh(rho_phi - rho_w))))
        assert half_trace_dist <= bound + 1e-12
        assert b >= 0.0 and a2 >= 0.0


def test_sequence_diamond_bound():
    assert math.isclose(tm_mod.sequence_diamond_bound(1e-4, [2e-4, 3e-4]), 6e-4)
    with pytest.raises(ValueError):
        tm_mod.sequence_diamond_bound(-1e-6, [1e-4])
