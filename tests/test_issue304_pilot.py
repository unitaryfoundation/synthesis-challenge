"""spikes/issue304_pilot.py: the Clifford+Rz re-reading keeps the circuit, and the mixture certificate is sound."""

import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import issue304_pilot as p  # noqa: E402


def matrix(gates):
    M = np.eye(2, dtype=complex)
    for g in gates:
        M = (p.rz(g[2]) if g[0] == "RZ" else p.M1[g[0]]) @ M
    return M


def phase_free(U, V):
    z = np.trace(U.conj().T @ V)
    return float(np.linalg.norm(V - U * z / abs(z), 2))


def test_cliffords_are_the_24():
    assert len(p.CLIFFORDS) == 24


def test_rewrite_run_counts_and_keeps_the_unitary():
    rng = np.random.default_rng(304)
    for _ in range(100):
        i, j = rng.integers(24, size=2)
        U = p.CLIFFORDS[i][0] @ p.rz(rng.uniform(-3, 3)) @ p.CLIFFORDS[j][0]
        gates, n_arb, n_t, _ = p.rewrite_run(U, 0, 1e-6)
        assert n_arb + n_t == 1 and phase_free(U, matrix(gates)) < 1e-9
        X = np.linalg.qr(rng.normal(size=(2, 2)) + 1j * rng.normal(size=(2, 2)))[0]
        gates, n_arb, n_t, _ = p.rewrite_run(X, 0, 0.0)
        assert n_arb + n_t == 3 and phase_free(X, matrix(gates)) < 1e-9
        gates, n_arb, n_t, _ = p.rewrite_run(p.CLIFFORDS[i][0], 0, 0.0)
        assert n_arb + n_t == 0 and phase_free(p.CLIFFORDS[i][0], matrix(gates)) < 1e-9
    gates, n_arb, n_t, _ = p.rewrite_run(p.M1["T"] @ p.M1["H"] @ p.M1["T"], 0, 0.0)
    assert (n_arb, n_t) == (0, 2)


def test_reread_at_zero_tolerance_is_the_same_circuit():
    sub = ROOT / "submissions" / "baseline-h2-4q-commuting-groups"
    task, _ = p.verify.load_task("molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3")
    circuit, gates, counts = p.reread(sub, 0.0)
    receipt = p.verify.verify_circuit(circuit, task=task)
    c = p.check_rz.check(task, gates, declared_qubits=circuit["n_qubits"])
    assert abs(c["error"] - receipt["error"]["achieved_error"]) < 1e-9
    assert counts["r_low"] <= counts["r_up"] <= 3 * counts["r_low"]


def toy_task(n=3):
    terms = [["XYI", 0.6], ["ZZI", -0.4], ["IXZ", 0.3], ["YIY", 0.05], ["IZX", -0.04], ["XIX", 0.03]][:6]
    if n == 4:
        terms = [[q + "I", c] for q, c in terms] + [["IIIZ", 0.02]]
    return {"id": "toy", "controlled": False, "system_qubits": n, "target_qubits": n, "t": 0.7, "epsilon": 1.0,
            "terms": terms}


def test_certificate_without_mixtures_is_the_board_error():
    task = toy_task()
    r = p.build(task, 0.0, "S2", 2, 1.0, None)
    c = p.formulas.circuit(task, p.rotations.ExactRz(), formula="S2", steps=2)
    U = p.unitary(3, p.plain(c["gates"]))
    assert r["samples"] == 0 and abs(r["B"] - p.phase_distance(U, p.verify.target_unitary(task))) < 1e-12


def test_mixing_lemma_on_one_factor():
    rng = np.random.default_rng(1)
    for _ in range(20):
        Us = [np.linalg.qr(np.eye(4) + 0.05 * (rng.normal(size=(4, 4)) + 1j * rng.normal(size=(4, 4))))[0]
              for _ in range(3)]
        probs = [0.5, 0.3, 0.2]
        W, b, a = p.mixture_certificate(Us, probs)
        S = sum(q * p.superop(U) for q, U in zip(probs, Us))
        assert b + a * a / 2 >= p.choi_distance(S, p.superop(W), 4) - 1e-12


def test_certificate_bounds_the_exact_channel():
    for n, precision in ((3, None), (3, 1e-2), (4, 3e-2)):
        task = toy_task(n)
        r = p.build(task, 0.2, "S2", 1, 0.05, precision)
        factors, ran, lam = p.plan(task, 0.2, "S2", 1, 0.05)
        synth = p.rotations.ExactRz() if precision is None else p.GRIDSYNTH
        kw = p.formulas.options(task)
        S = p.superop(p.unitary(n, p.plain(p.formulas.opening(task, synth, precision, **kw))))
        for f in factors:
            if f[0] == "det":
                S = p.superop(p.unitary(n, p.plain(p.formulas.exponential(f[1], f[2], synth, precision, **kw)))) @ S
            else:
                word = p.sampled_word(f[1], precision)
                S = sum(abs(c) / lam * p.superop(p.unitary(n, p.element_gates(q, math.copysign(1.0, c), f[1], word)))
                        for q, c in ran) @ S
        lower = p.choi_distance(S, p.superop(p.verify.target_unitary(task)), 2 ** n)
        assert r["samples"] > 0 and lower <= r["B"] <= 4 * lower


def test_fast_exact_path_matches_the_gates():
    task = toy_task(4)
    for formula, steps, theta in (("S2", 1, 0.2), ("S4", 1, 0.2), ("S2", 2, 0.0)):
        r = p.build(task, theta, formula, steps, 0.05, None)
        e = p.build_exact(task, theta, formula, steps, 0.05)
        assert r["samples"] == e["samples"] and abs(r["B"] - e["B"]) < 1e-10
