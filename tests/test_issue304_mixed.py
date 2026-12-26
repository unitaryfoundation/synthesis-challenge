"""spikes/issue304_mixed.py: the mixtures, their certificate and its exact check."""

import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import issue304_mixed as m  # noqa: E402


def test_cliffords_and_split_run_keep_the_unitary():
    assert len(m.CLIFFORDS) == 24
    rng = np.random.default_rng(7)
    for _ in range(20):
        i, j = rng.integers(24, size=2)
        G = m.rz(rng.uniform(-3, 3)) @ m.xy_rotation(*rng.normal(0, 1e-4, size=2))
        M = m.CLIFFORDS[i][0] @ G @ m.CLIFFORDS[j][0]
        a, b, H = m.split_run(M)
        assert m.phase_distance(m.CLIFFORDS[a][0] @ H @ m.CLIFFORDS[b][0], M) < 1e-12
        phi, x, y = m.rz_part(H)
        assert m.phase_distance(m.rz(phi) @ m.xy_rotation(x, y), H) < 1e-12
        assert math.hypot(x, y) < 1e-3


def test_mixture_is_dyadic_and_its_mean_is_the_target():
    rng = np.random.default_rng(3)
    for budget in (1e-4, 1e-6):
        phi = float(rng.uniform(-3, 3))
        mix = m.rotation_mixture(phi, budget)
        assert sum(mix["counts"]) == m.DEN and all(n > 0 for n in mix["counts"])
        assert math.fsum(n / m.DEN for n in mix["counts"]) == 1.0
        assert mix["delta"] + m.mix_slack(mix["words"]) <= budget
        assert m.phase_distance(m.polar(mix["counts"], mix["words"], frame=m.rz(phi)), m.rz(phi)) < 1e-9
        assert mix["t"] < m.t_of(m.gridsynth(phi, budget))


def test_one_word_bound_is_at_least_its_word_error():
    for phi, eta in ((0.3, 1e-2), (-1.1, 1e-3), (2.0, 1e-4)):
        word = m.gridsynth(phi, eta)
        assert m.delta(m.rz(phi), [m.DEN], [word]) >= m.certified.word_error(word, phi / 2) * (1 - 1e-12)


def test_exact_distance_on_channels_with_known_values():
    I = np.eye(2, dtype=complex)
    half = m.DEN // 2
    assert abs(m.exact_half_diamond(I, [half, half], ["", "Z"]) - 0.5) < 1e-9  # full dephasing
    q = m.DEN // 4
    assert abs(m.exact_half_diamond(I, [q, q, q, q], ["", "X", "Y", "Z"]) - 0.75) < 1e-9  # full depolarising
    assert abs(m.exact_half_diamond(I, [m.DEN], ["T"]) - math.sin(math.pi / 8)) < 1e-9  # one unitary
    alpha = 1e-3  # dephasing by mixing over- and under-rotations: sin^2(alpha)
    W = m.rz(0.0)
    J = (0.5 * np.outer(m._vec(m.rz(2 * alpha) - W), m._vec(m.rz(2 * alpha) - W).conj())
         + 0.5 * np.outer(m._vec(m.rz(-2 * alpha) - W), m._vec(m.rz(-2 * alpha) - W).conj()))
    mean = 0.5 * (m._vec(m.rz(2 * alpha) - W) + m._vec(m.rz(-2 * alpha) - W))
    J = J + np.outer(m._vec(W), mean.conj()) + np.outer(mean, m._vec(W).conj())
    assert abs(m._objective(J, np.zeros(3)) - math.sin(alpha) ** 2) < 1e-15


def test_bound_exact_and_lower_are_ordered():
    rng = np.random.default_rng(11)
    for _ in range(6):
        phi = float(rng.uniform(-3, 3))
        mix = m.rotation_mixture(phi, float(10 ** rng.uniform(-6, -3)))
        W = m.rz(phi)
        lower = m.choi_lower(W, mix["counts"], mix["words"])
        exact = m.exact_half_diamond(W, mix["counts"], mix["words"])
        assert lower * (1 - 1e-9) <= exact <= m.delta(W, mix["counts"], mix["words"])


def test_certificate_is_never_below_the_exact_channel():
    for seed in (1, 2, 3, 4):
        row = m.soundness_instance(seed)
        assert row["sound"], row


def test_simulator_matches_the_verifier_on_a_clifford_t_circuit():
    sys.path.insert(0, str(ROOT / "verify"))
    import verify
    rng = np.random.default_rng(5)
    n, gates = 3, []
    for _ in range(40):
        if rng.random() < 0.3:
            c, t = rng.choice(n, size=2, replace=False)
            gates.append(["CNOT", int(c), int(t)])
        else:
            gates.append([str(rng.choice(["H", "S", "T", "Tdg", "X"])), int(rng.integers(n))])
    ops = verify.fuse_1q_runs(n, [(g[0], tuple(g[1:])) for g in gates])
    data = {"n": n, "slots": [], "ops": [["run", o[1], "".join(m.LETTER[x] for x in o[2])] if o[0] == "RUN"
                                         else [o[0], o[1], o[2]] for o in ops]}
    mine = m.Circuit(data).run([])
    sys.path.insert(0, str(ROOT / "spikes"))
    import issue304_pilot
    theirs = issue304_pilot.unitary(n, gates)
    assert m.phase_distance(mine, theirs) < 1e-12


def test_mixed_check_with_every_word_kept_is_the_present_check():
    task = {"terms": [["XXI", 0.4], ["ZZI", -0.3], ["IYY", 0.2], ["ZIZ", 0.1]], "t": 0.5, "max_work": 10 ** 6,
            "epsilon": 1e-3}
    factors = []
    for p, c in task["terms"]:
        x = sum(1 << q for q, ch in enumerate(p) if ch in "XY")
        z = sum(1 << q for q, ch in enumerate(p) if ch in "ZY")
        factors.append([(x, z, c * task["t"] / 4, m.gridsynth(c * task["t"] / 2, 1e-3))])
    formula = m.certified.Formula(4, 1, factors)
    table = {(c, w): {"mixture": None} for f in factors for _, _, c, w in f}
    assert m.mixed_certify(formula, task, m.mixed_terms(formula, table)) == m.certified.certify(formula, task)
