"""Mixed-unitary synthesis (verify/mixtures.py): the format, the certificate's soundness, the ranked figures, and
what is refused. A mixture is accepted only on a task with "mixtures": true."""

import itertools
import json
import math
import pathlib

import mpmath
import numpy as np
import pytest

import baselines
import certified
import check_pre_commit
import mixed_words
import mixtures
import verify

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUITE = json.loads((ROOT / "suite" / "suite.json").read_text())
MIXED_TASKS = [t for t in SUITE["tasks"] if t.get("mixtures")]
SMOKE = SUITE["smoke_task"]
PAULI = (np.array([[0, 1], [1, 0]], dtype=complex), np.array([[0, -1j], [1j, 0]]), np.array([[1, 0], [0, -1]], dtype=complex))


@pytest.fixture(scope="module")
def synth():
    return baselines.GridSynth()


def word_matrix(word):
    return np.array(mixtures.matrix(word)).reshape(2, 2)


def mix(synth, phi, budget):
    m = mixed_words.rotation_mixture(synth, phi, budget)
    assert m is not None
    return m


# --- the format ---

def test_a_mixture_has_one_spelling():
    m = mixtures.parse("{3:-,1:HTH,2:Z}")
    assert m == ((3, ""), (1, "HTH"), (2, "Z")) and mixtures.dumps(m) == "{3:-,1:HTH,2:Z}"
    assert mixtures.from_pairs([[4, "Z"], [6, "-"], [2, "HTH"]]) == m  # reordered and reduced
    for bad in ("{1:T}", "{1:T,1:T}", "{2:T,2:t}", "{1:t,1:T}", "{01:T,1:t}", "{0:T,1:t}", "{1:T,1:x}", "{1:T,1:}",
                "{1:T;1:t}", "{1:T,1:t,}", "1:T,1:t", "{1:T,1:t", "{-1:T,1:t}", "{1:T, 1:t}", "{1:T,1:--}",
                "{" + ",".join(f"1:{'H' * k}" for k in range(1, 66)) + "}", "{9007199254740992:T,1:t}"):
        with pytest.raises(ValueError):
            mixtures.parse(bad)


def test_a_circuit_with_a_mixture_round_trips_and_the_hook_agrees():
    gates = [["H", 0], ["MIX", 0, [[1, "T"], [1, "HHT"]]], ["S", 0], ["CNOT", 0, 1], ["MIX", 1, [[3, "-"], [1, "Z"]]]]
    text = verify.dumps_circuit("some-task", 2, gates)
    assert "0 H{1:HHT,1:T}S\n" in text and "1 {3:-,1:Z}\n" in text
    parsed = verify.parse_circuit_text(text.encode())
    assert verify.dumps_circuit("some-task", 2, parsed["gates"]) == text
    assert parsed["gates"][1] == ["MIX", 0, mixtures.Mixture(((1, "HHT"), (1, "T")))]
    assert check_pre_commit.check_circuit_bytes(text.encode()) is None
    for bad in (text.replace("{1:HHT,1:T}", "{1:T,1:HHT}"), text.replace("{3:-,1:Z}", "{6:-,2:Z}"),
                text.replace("{1:HHT,1:T}", "{1:HHT}"), text.replace("{1:HHT,1:T}", "{1:HHT,1:Q}")):
        with pytest.raises(ValueError):
            verify.parse_circuit_text(bad.encode())
        assert check_pre_commit.check_circuit_bytes(bad.encode()) is not None
    with pytest.raises(ValueError):
        verify.dumps_circuit("some-task", 2, [["MIX", 0, [[1, "T"]]]])


def test_a_formula_with_a_mixture_round_trips():
    text = (f"{certified.MAGIC}\ntask some-task\nsteps 2\norder 2\nfactor\nZ0 0.25 {{1:HTH,3:T}}\nX0X1 0.5 -\n")
    parsed = certified.parse(text, "f")
    assert parsed["formula"].factors[0][0][3] == mixtures.Mixture(((1, "HTH"), (3, "T")))
    assert certified.dumps("some-task", parsed["formula"]) == text
    assert check_pre_commit.check_circuit_bytes(text.encode()) is None
    for bad in (text.replace("{1:HTH,3:T}", "{3:T,1:HTH}"), text.replace("{1:HTH,3:T}", "{1:HTH}"),
                text.replace("{1:HTH,3:T}", "{1:HTH, 3:T}")):
        with pytest.raises(ValueError):
            certified.parse(bad, "f")


# --- refused where mixtures are not admitted ---

def test_a_mixture_is_refused_on_a_task_that_does_not_admit_mixtures():
    task, _ = verify.load_task(SMOKE)
    assert not task.get("mixtures")
    text = verify.dumps_circuit(SMOKE, 4, [["H", 0], ["MIX", 0, [[1, "T"], [1, "t"]]], ["CNOT", 0, 1]])
    res = verify.verify_circuit_bytes(text.encode())
    assert not res["passed"] and "does not admit mixtures" in res["reason"]
    # The same for a formula, on every task checked by a bound that is not marked for mixtures.
    for t in SUITE["tasks"]:
        if t.get("check") == "bound" and not t.get("mixtures"):
            task, _ = verify.load_task(t["id"])
            formula = certified.Formula(1, 2, [[(1, 0, 0.1, mixtures.parse("{1:HTH,1:T}"))]])
            with pytest.raises(ValueError, match="does not admit mixtures"):
                certified.structure(formula, task)


def test_every_task_with_mixtures_is_a_variant_of_one_without():
    assert MIXED_TASKS
    ids = {t["id"]: t for t in SUITE["tasks"]}
    for t in MIXED_TASKS:
        parent = ids[t["mixed_variant_of"]]
        assert t["id"] == parent["id"] + "-mixed" and not parent.get("mixtures")
        task, _ = verify.load_task(t["id"])
        ptask, _ = verify.load_task(parent["id"])
        assert task["mixtures"] is True and task["terms"] == ptask["terms"] and task["t"] == ptask["t"]
        assert task["epsilon"] == ptask["epsilon"] and task["controlled"] == ptask["controlled"]


# --- the bound for one mixture ---

def _choi_states(W, m):
    """The normalised Choi states of the averaged channel and of W, with the reference first."""
    def vec(M):
        return M.reshape(4) / math.sqrt(2)  # row-major: (I (x) M) on the maximally entangled state, reference second
    rho = sum((n / m.total) * np.outer(vec(word_matrix(w)), vec(word_matrix(w)).conj()) for n, w in m)
    return rho, np.outer(vec(W), vec(W).conj())


def _input_bound(W, m, rng, inputs=40):
    """The most half the trace distance of the outputs reaches over random entangled inputs: below the exact value."""
    best = 0.0
    mats = [(n / m.total, word_matrix(w)) for n, w in m]
    for k in range(inputs):
        psi = (np.eye(2).reshape(4) / math.sqrt(2) if k == 0 else
               (lambda v: v / np.linalg.norm(v))(rng.normal(size=4) + 1j * rng.normal(size=4)))
        P = psi.reshape(2, 2)  # psi = sum_ab P[a, b] |a>|b>, the channel on the first factor
        out = sum(p * np.outer((M @ P).ravel(), (M @ P).ravel().conj()) for p, M in mats)
        ideal = np.outer((W @ P).ravel(), (W @ P).ravel().conj())
        best = max(best, 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh(out - ideal)))))
    return best


def test_delta_with_its_slack_is_never_below_the_channel_and_is_close_to_it(synth):
    """The lesson of the pilot's B2: compare the exact channel with delta plus its slack, the quantity the check adds."""
    rng = np.random.default_rng(366)
    ratios = []
    for _ in range(40):
        phi = float(rng.uniform(-math.pi, math.pi))
        m = mix(synth, phi, float(10 ** rng.uniform(-8, -3)))
        W = np.array(mixed_words.rz(phi)).reshape(2, 2)
        d = mixtures.delta(mixed_words.rz(phi), m)
        rho, ideal = _choi_states(W, m)
        choi = 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh(rho - ideal))))
        lower = max(choi, _input_bound(W, m, rng))
        assert lower <= d + mixtures.slack(m)
        ratios.append(d / choi)
    assert max(ratios) < 1.05  # the bound is close to tight on mean-exact mixtures


def test_delta_on_exact_cases():
    one = mixtures.rotation(0.0)
    # Full dephasing: half I, half Z. Half the diamond distance to the identity is 1/2, and delta bounds it.
    assert 0.5 <= mixtures.delta(one, mixtures.parse("{1:-,1:Z}")) + 1e-15
    # A mixture of a word with itself up to letters that cancel is that word: delta is its own distance and no more.
    m = mixtures.parse("{1:HHT,1:T}")
    W = mixed_words.rz(math.pi / 4)
    assert mixtures.delta(W, m) < 1e-15
    # delta is at least the distance of a lone word, as a mixture of one.
    assert mixtures.delta(one, mixtures.parse("{1:-,1:T}")) >= 0.5 * certified.word_error("T", 0.0)


# --- the spectral norm of a 2x2 matrix ---

def _exact_norm(m):
    """The largest singular value at 60 digits, from the entries as the doubles they are."""
    with mpmath.workdps(60):
        A = mpmath.matrix([[mpmath.mpc(m[0]), mpmath.mpc(m[1])], [mpmath.mpc(m[2]), mpmath.mpc(m[3])]])
        return max(mpmath.svd_c(A, compute_uv=False))


def _relative_error(m):
    exact = _exact_norm(m)
    with mpmath.workdps(60):
        return abs(float((mpmath.mpf(mixtures.norm(*m)) - exact) / exact)) if exact else mixtures.norm(*m)


def _close_pair(rng, sigma, gap):
    """sigma times a unitary, its singular values pulled apart by about `gap` relative."""
    th, ph = rng.uniform(0, 2 * math.pi, size=2)
    e = complex(math.cos(ph), math.sin(ph))
    m = [complex(math.cos(th)), -math.sin(th) * e.conjugate(), math.sin(th) * e, complex(math.cos(th))]
    m = [sigma * x for x in m]
    m[0] *= 1 + gap
    return [x + sigma * gap * complex(*rng.normal(size=2)) for x in m]


def test_norm_is_exact_to_a_few_ulps_when_the_singular_values_nearly_coincide():
    """The closed form through the determinant lost about half the digits here: 1.3e-11 at sigma = 1e-3, a relative
    gap of 2.6e-8, which no allowance in U covers. norm promises 16 U relative for any entries."""
    rng = np.random.default_rng(376)
    worst = 0.0
    for _ in range(400):
        m = _close_pair(rng, float(10 ** rng.uniform(-6, 0)), float(10 ** rng.uniform(-13, -2)))
        worst = max(worst, _relative_error(m))
    assert worst <= 16 * mixtures.U
    # The case the review found, and exactly equal singular values (W times a real quaternion, the callers' case).
    m = _close_pair(np.random.default_rng(0), 1e-3, 2.6e-8)
    assert _relative_error(m) <= 16 * mixtures.U
    c, s = math.cos(0.3), math.sin(0.3)
    assert _relative_error([1e-3 * complex(c, 0.1), 1e-3 * s, -1e-3 * s, 1e-3 * complex(c, -0.1)]) <= 16 * mixtures.U


def test_norm_is_exact_to_a_few_ulps_on_random_and_special_matrices():
    rng = np.random.default_rng(3766)
    for _ in range(400):
        scale = float(10 ** rng.uniform(-8, 1))
        m = [complex(*(scale * rng.normal(size=2))) for _ in range(4)]
        assert _relative_error(m) <= 16 * mixtures.U, m
    for m in ([0j, 0j, 0j, 0j], [1 + 0j, 0j, 0j, 0j], [0j, 2j, 0j, 0j], [1 + 0j, 1 + 0j, 1 + 0j, 1 + 0j],
              [1 + 0j, 0j, 0j, 1e-300 + 0j], list(mixtures.matrix("HTHtSHT"))):
        assert _relative_error(m) <= 16 * mixtures.U, m
        assert abs(mixtures.norm(*m) - float(np.linalg.norm(np.array(m).reshape(2, 2), 2))) <= 1e-15 * (1 + abs(m[0]))


# --- the certificate of a circuit with mixtures ---

def _embed(M, q, n):
    return np.kron(np.kron(np.eye(2 ** q), M), np.eye(2 ** (n - 1 - q)))


def _two(name, a, b, n):
    return verify.simulate_isometry(n, n, [(name, (a, b))])[0]


def _superop(gates, n):
    """The exact averaged channel of a gate list with mixtures, as a superoperator on row-major vec(rho)."""
    S = np.eye(4 ** n, dtype=complex)
    for name, qs in gates:
        if isinstance(name, mixtures.Mixture):
            K = sum((c / name.total) * (lambda M: np.kron(M, M.conj()))(_embed(word_matrix(w), qs[0], n)) for c, w in name)
        else:
            M = _embed(verify.G1Q[name], qs[0], n) if len(qs) == 1 else _two(name, *qs, n)
            K = np.kron(M, M.conj())
        S = K @ S
    return S


def _instance(seed, synth):
    """A random circuit of CNOTs, Clifford+T letters and mixtures on 2 or 3 qubits, the last one an ancilla for odd seeds."""
    rng = np.random.default_rng(seed)
    n = 2 + seed % 2
    n_tgt = n - (seed % 2)
    gates, slots = [], 0
    for _ in range(int(rng.integers(5, 10))):
        kind = rng.choice(["cnot", "letter", "mix", "mix"])
        q = int(rng.integers(n))
        if kind == "cnot":
            gates.append(["CNOT", q, int((q + rng.integers(1, n)) % n)])
        elif kind == "letter":
            gates.append([str(rng.choice(sorted(verify.ALLOWED_1Q))), q])
        else:
            gates.append(["MIX", q, mix(synth, float(rng.uniform(-3, 3)), float(10 ** rng.uniform(-5, -2.5)))])
            slots += 1
    if not slots:
        return _instance(seed + 1000, synth)
    return n, n_tgt, gates, rng


def _task(n_tgt, n, epsilon=1.0):
    return {"id": "small-mixed", "track": "lattice-evolution", "role": "scored", "target_qubits": n_tgt,
            "max_ancillas": n - n_tgt, "max_gates": 100000, "max_dense_ops": 10000, "epsilon": epsilon, "mixtures": True}


@pytest.mark.parametrize("seed", range(12))
def test_the_certificate_is_never_below_the_exact_channel(seed, synth):
    n, n_tgt, gates, rng = _instance(seed, synth)
    circuit = {"task_id": "small-mixed", "n_qubits": n, "gates": gates}
    parsed = verify.validate_circuit_structure(circuit, _task(n_tgt, n), SUITE)[2]
    hat = verify.mixture_certificate(parsed)[0]
    W_hat = verify.simulate_isometry(n, n, hat)[0]
    # The target: the circuit of polar factors, restricted to clean ancillas, turned by a small random unitary.
    H = rng.normal(size=(2 ** n_tgt,) * 2) + 1j * rng.normal(size=(2 ** n_tgt,) * 2)
    H = H + H.conj().T
    w, Q = np.linalg.eigh(H)
    kick = (Q * np.exp(-1e-3j * w)) @ Q.conj().T
    n_anc = n - n_tgt
    idx = np.arange(2 ** n_tgt) << n_anc
    X, _, Yh = np.linalg.svd(W_hat[np.ix_(idx, idx)])  # the nearest unitary to its clean-ancilla block
    U_tgt = kick @ X @ Yh
    res = verify.verify_circuit(circuit, task=_task(n_tgt, n), U_tgt=U_tgt)
    B = res["error"]["achieved_error"]
    assert res["error"]["averaged_channel"] and res["error"]["mixture_error"] > 0
    # Half the trace distance of the Choi states of rho -> Phi(rho (x) |0><0|) and rho -> U rho U^dag.
    S = _superop(parsed, n)
    d_t = 2 ** n_tgt
    J_phi = np.zeros((d_t * 2 ** n,) * 2, dtype=complex)
    J_tgt = np.zeros_like(J_phi)
    V_iso = np.zeros((2 ** n, d_t), dtype=complex)
    V_iso[idx, :] = U_tgt
    for i, j in itertools.product(range(d_t), repeat=2):
        E = np.zeros((2 ** n, 2 ** n), dtype=complex)
        E[idx[i], idx[j]] = 1.0
        out = (S @ E.reshape(-1)).reshape(2 ** n, 2 ** n)
        Eij = np.zeros((d_t, d_t))
        Eij[i, j] = 1.0
        J_phi += np.kron(Eij, out) / d_t
        J_tgt += np.kron(Eij, V_iso[:, [i]] @ V_iso[:, [j]].conj().T) / d_t
    lower = 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh(J_phi - J_tgt))))
    assert lower <= B * (1 + 1e-9)
    assert res["passed"] == (res["error"]["numerical_upper_bound"] <= 1.0)


def test_a_circuit_without_mixtures_is_checked_as_before(synth):
    """On a task with mixtures, a unitary circuit gets its plain error: the channel check admits it as the unitary
    check does."""
    task, _ = verify.load_task(SMOKE)
    circ = baselines.build_trotter_circuit(task, synth, steps=12, precision=1e-5, variant="trotter2-gridsynth")
    plain = verify.verify_circuit(circ, task=task)
    mixed_task = {**task, "id": "smoke-mixed", "mixtures": True}
    again = verify.verify_circuit({**circ, "task_id": "smoke-mixed"}, task=mixed_task, U_tgt=verify.target_unitary(task))
    assert plain["passed"] and again["passed"]
    assert again["error"] == plain["error"] and again["resources"] == plain["resources"]
    # A mixture of one word with an equal spelling of itself changes nothing but the gate count of the longest draw.
    i = next(k for k, g in enumerate(circ["gates"]) if g[0] == "T")
    gates = circ["gates"][:i] + [["MIX", circ["gates"][i][1], mixtures.from_pairs([[1, "T"], [1, "HHT"]])]] + \
        circ["gates"][i + 1:]
    res = verify.verify_circuit({**circ, "task_id": "smoke-mixed", "gates": gates}, task=mixed_task,
                                U_tgt=verify.target_unitary(task))
    assert res["passed"] and res["error"]["mixture_error"] < 1e-15
    assert abs(res["error"]["achieved_error"] - plain["error"]["achieved_error"]) < 1e-12
    assert res["resources"]["t_count"] == plain["resources"]["t_count"]
    assert res["resources"]["t_depth"] == plain["resources"]["t_depth"]
    assert res["resources"]["mixtures"] == 1


# --- ranked figures ---

def test_t_count_and_t_depth_are_the_most_any_draw_has():
    a, b = mixtures.parse("{1:-,1:TT,2:TTT}"), mixtures.parse("{1:T,1:Z}")
    gates = [(a, (0,)), ("CNOT", (0, 1)), (b, (1,)), ("T", (2,)), ("CNOT", (1, 2)), (a, (2,)), (b, (0,))]
    res = verify.count_resources(3, 0, gates)
    draws = []
    for pick in itertools.product(*[[w for _, w in g[0]] for g in gates if isinstance(g[0], mixtures.Mixture)]):
        it = iter(pick)
        flat = []
        for name, qs in gates:
            flat += ([(verify.LETTER_GATE[ch], qs) for ch in next(it)] if isinstance(name, mixtures.Mixture)
                     else [(name, qs)])
        draws.append(verify.count_resources(3, 0, flat))
    assert res["t_count"] == max(r["t_count"] for r in draws) == 3 + 1 + 1 + 3 + 1
    assert res["t_depth"] == max(r["t_depth"] for r in draws)
    expected = (0 + 2 + 2 * 3) / 4 * 2 + 0.5 * 2 + 1
    assert res["mean_t_count"] == pytest.approx(expected)
    assert res["mixtures"] == 4


def test_every_letter_of_a_mixture_counts_towards_the_gate_cap():
    task = _task(1, 1)
    long = mixtures.from_pairs([[1, "H" * 40 + "T"], [1, "H" * 40 + "t"]])
    circuit = {"task_id": "small-mixed", "n_qubits": 1, "gates": [["MIX", 0, long]]}
    verify.validate_circuit_structure(circuit, {**task, "max_gates": 82}, SUITE)
    with pytest.raises(ValueError, match="gate cap"):
        verify.validate_circuit_structure(circuit, {**task, "max_gates": 81}, SUITE)


# --- a formula with mixtures ---

def test_a_formula_term_with_a_mixture_adds_its_delta_and_the_most_t():
    sys_task = {"id": "small-mixed", "track": "lattice-evolution", "role": "scored", "target_qubits": 2,
                "system_qubits": 2, "t": 0.3, "epsilon": 1e-3, "terms": [["ZI", 1.0], ["IZ", 0.5], ["XX", 0.7]],
                "max_terms": 100, "max_work": 10 ** 6, "check": "bound", "mixtures": True}
    synth = baselines.GridSynth()
    words = {c: "".join(verify.GATE_LETTER[g] for g in synth.synthesize_rz(2 * c, 1e-4)) for c in (0.3, 0.15, 0.21)}
    plain = certified.Formula(1, 4, [[(0, 1, 0.3, words[0.3]), (0, 2, 0.15, words[0.15])], [(3, 0, 0.21, words[0.21])]])
    budget = certified.word_error(words[0.3], 0.3) + certified.word_slack(words[0.3])
    m = mixed_words.rotation_mixture(synth, 0.6, budget)
    mixed = certified.Formula(1, 4, [[(0, 1, 0.3, m), (0, 2, 0.15, words[0.15])], [(3, 0, 0.21, words[0.21])]])
    certified.structure(mixed, sys_task)
    a, b = certified.certify(plain, sys_task), certified.certify(mixed, sys_task)
    assert a["formula_bound"] == b["formula_bound"]
    term = mixtures.delta(mixtures.rotation(0.3), m) + mixtures.slack(m)
    assert b["word_error"] == pytest.approx(a["word_error"] - budget + term, rel=1e-12)
    assert b["word_error"] <= a["word_error"]
    res = certified.resources(mixed, 2)
    assert res["t_count"] == m.max_t + mixtures.t_count(words[0.15]) + mixtures.t_count(words[0.21])
    assert res["mixture_terms"] == 1 and res["mean_t_count"] <= res["t_count"]
    receipt = verify._certified_receipt(mixed, {**sys_task, "epsilon": 1.0}, SUITE, 0.0, submission_id="x", task_digest=None,
                                        manifest_sha256=None, artifact_sha256=None)
    assert receipt["error"]["averaged_channel"] and "half the diamond norm" in (receipt["verification"]["statement"] or "")


def test_the_fast_path_room_covers_the_largest_margin_with_mixtures():
    """As test_fast_path_room_covers_the_largest_margin, with every delta's slack at its largest: each run with a
    mixture is a dense op, and every letter of every element counts towards the gate cap."""
    m = SUITE["numerical_margin"]
    for t in MIXED_TASKS:
        if t.get("check") == "bound":
            continue
        task, _ = verify.load_task(t["id"])
        dense = task["max_dense_ops"]  # one cap, or one per ancilla count: the largest is the worst case
        slack = (dense if isinstance(dense, int) else max(dense)) * (mixtures.WORD_SLACK + 8 * mixtures.U * mixtures.MAX_ELEMENTS) \
            + 32 * mixtures.U * task["max_gates"]
        worst = max(m["floor"], m["drift_factor"] * SUITE["numerical_unitarity_tol"] + m["per_gate"] * task["max_gates"])
        assert worst + slack < 0.001 * task["epsilon"], t["id"]


# --- baselines ---

def test_the_generator_meets_its_budget_with_a_mean_exact_mixture(synth):
    for phi, budget in ((0.7, 1e-6), (1e-4, 1e-7), (-2.1, 1e-9)):
        m = mix(synth, phi, budget)
        W = mixed_words.rz(phi)
        assert mixtures.delta(W, m) + mixtures.slack(m) <= budget
        assert m.max_t < mixtures.t_count("".join(verify.GATE_LETTER[g] for g in synth.synthesize_rz(phi, budget)))
        A = np.array(W).reshape(2, 2).conj().T @ verify.mixture_polar(m)  # the polar factor of the mean is W
        A = A / np.sqrt(np.linalg.det(A))
        assert min(np.linalg.norm(A - np.eye(2), 2), np.linalg.norm(A + np.eye(2), 2)) < 1e-12


MIXED_BASELINES = sorted(d for d in (ROOT / "submissions").glob("*/") if (d / "submission.json").is_file()
                         and "mixed_from" in json.loads((d / "submission.json").read_text()).get("recipe", {}))
SAMPLE = 4  # rotations rebuilt per baseline: a whole rebuild takes minutes (baselines.py --rebuild does it)


@pytest.mark.parametrize("d", MIXED_BASELINES, ids=lambda d: d.name)
def test_a_mixed_baseline_keeps_its_source_formula_and_its_mixtures_rebuild(d, synth):
    env = json.loads((d / "submission.json").read_text())
    rec = env["recipe"]
    task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
    parent, _ = verify.load_task(task["mixed_variant_of"])
    assert rec["mixed_from"] == baselines.MIXED_SOURCE[parent["id"]] and env["baseline"] is True
    # Only pygridsynth must match: scipy is recorded at creation in an immutable entry, and the rebuild below decides.
    assert rec["pygridsynth"] == baselines._versions()["pygridsynth"] and "scipy" in rec
    assert "mixed-unitary" in env["method"]["tags"]
    text = (d / "circuit.txt").read_text()
    rng = np.random.default_rng(len(d.name))
    if task.get("check") == "bound":
        formula = certified.parse(text, "circuit.txt")["formula"]
        source = baselines._certified_from_recipe(parent, rec["source_recipe"])
        assert (formula.steps, formula.order) == (source.steps, source.order)
        pairs = []
        for f, g in zip(formula.factors, source.factors, strict=True):
            for (x, z, c, w), (x2, z2, c2, w2) in zip(f, g, strict=True):
                assert (x, z, c) == (x2, z2, c2)  # the formula is the source's, term for term
                pairs.append((c, w, w2))
        mixed = sorted({p for p in pairs if isinstance(p[1], mixtures.Mixture)}, key=lambda p: (p[0], p[2]))
        assert mixed
        for k in rng.choice(len(mixed), size=min(SAMPLE, len(mixed)), replace=False):
            c, m, word = mixed[int(k)]
            budget = certified.word_error(word, c) + certified.word_slack(word)
            assert mixed_words.rotation_mixture(synth, 2.0 * c, budget) == m
            assert certified.term_error(m, c) <= budget and m.max_t < mixtures.t_count(word)
        return
    held = {g[2] for g in verify.parse_circuit_text(text.encode())["gates"] if g[0] == "MIX"}
    _, angles = baselines._slot_circuit(task, rec["source_recipe"])
    assert len(held) <= len(angles)
    names = sorted(angles)
    for k in rng.choice(len(names), size=min(SAMPLE, len(names)), replace=False):
        m = mixed_words.rotation_mixture(synth, angles[names[int(k)]], rec["rotation_budget"])
        assert m in held
