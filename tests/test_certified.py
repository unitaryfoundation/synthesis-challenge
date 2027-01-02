"""Entries checked by a provable bound (verify/certified.py): the format, the bound's soundness, and what is refused."""

import json
import math
import pathlib
import sys

import mpmath
import numpy as np
import pytest
import scipy.linalg

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import baselines  # noqa: E402
import certified  # noqa: E402
import certified_bound as spike  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

FIELD = [0.31, -0.84, 0.57, -0.12, 0.93, -0.46]
TASK_ID = "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3"


def small_task(t=0.4):
    n = len(FIELD)
    terms = [t for part in spike.heisenberg_chain(n, FIELD) for t in part]
    return {"id": "small", "target_qubits": n, "system_qubits": n, "t": t, "epsilon": 1e-3, "terms": terms,
            "max_terms": 5000, "max_work": 10 ** 7, "model": "heisenberg_chain", "check": "bound"}


def small_formula(task, steps=4, precision=1e-6):
    return baselines.certified_formula(task, baselines.GridSynth(), order=4, grouping="even-odd", middle=2,
                                       steps=steps, precision=precision)


def test_a_formula_has_one_spelling():
    f = small_formula(small_task())
    text = certified.dumps("small", f)
    parsed = certified.parse(text, "f")
    assert parsed["task_id"] == "small" and certified.dumps("small", parsed["formula"]) == text
    lines = text.split("\n")
    term = next(i for i, line in enumerate(lines) if line.startswith("X0X1 "))
    coefficient = lines[term].split(" ")[1]
    for bad in (lines[term].replace("X0X1", "X1X0"), lines[term].replace(coefficient, coefficient + "0"),
                lines[term].replace("X0X1", "X00X1"), lines[term] + " ", lines[term].rsplit(" ", 1)[0] + " HQ"):
        with pytest.raises(ValueError):
            certified.parse("\n".join(lines[:term] + [bad] + lines[term + 1:]), "f")
    with pytest.raises(ValueError, match="no term"):
        certified.parse(text + "factor\n", "f")
    with pytest.raises(ValueError, match="at most"):
        certified.parse(text.replace("order 6", "order 9"), "f")


def test_the_word_error_is_the_distance_from_the_rotation_up_to_a_phase():
    rng = np.random.default_rng(3)
    mats = {k: np.array(v, dtype=complex) for k, v in certified._GATE.items()}
    for _ in range(50):
        word = "".join(rng.choice(list("HSsXYZTt"), size=rng.integers(0, 30)))
        c = float(rng.uniform(-2, 2))
        M = np.eye(2, dtype=complex)
        for letter in word:
            M = mats[letter] @ M
        R = np.diag([np.exp(-1j * c), np.exp(1j * c)])
        phases = np.angle(np.linalg.eigvals(M @ R.conj().T))
        gap = abs((phases[0] - phases[1] + math.pi) % (2 * math.pi) - math.pi)
        assert certified.word_error(word, c) == pytest.approx(2 * math.sin(gap / 4), abs=1e-9)
    synth = baselines.GridSynth()
    word = "".join(verify.GATE_LETTER[g] for g in synth.synthesize_rz(0.3, 1e-8))
    assert certified.word_error(word, 0.15) <= 1e-8


def _circuit_error(f, task):
    """The phase-invariant spectral distance of the circuit a formula stands for from e^{-iHt}, built as matrices."""
    n = task["target_qubits"]
    mats = {k: np.array(v, dtype=complex) for k, v in certified._GATE.items()}
    eye = np.eye(2 ** n, dtype=complex)
    step = eye
    for factor in f.factors:
        for x, z, _, word in factor:
            letters = ["IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n)]
            q = next(i for i, ch in enumerate(letters) if ch != "I")
            P = hamiltonian_matrix(n, [("".join(letters), 1.0)])
            Q = hamiltonian_matrix(n, [("I" * q + ("X" if letters[q] == "Z" else "Z") + "I" * (n - q - 1), 1.0)])
            M = np.eye(2, dtype=complex)
            for letter in word:
                M = mats[letter] @ M
            a, b = (M[0, 0] + M[1, 1]) / 2, (M[0, 0] - M[1, 1]) / 2
            c, d = (M[0, 1] + M[1, 0]) / 2, 1j * (M[0, 1] - M[1, 0]) / 2
            step = (a * eye + b * P + c * Q + d * 1j * Q @ P) @ step
    assert np.allclose(step.conj().T @ step, eye, atol=1e-9)
    U = scipy.linalg.expm(-1j * task["t"] * hamiltonian_matrix(n, task["terms"]))
    ph = np.sort(np.angle(np.linalg.eigvals(U.conj().T @ np.linalg.matrix_power(step, f.steps))))
    arc = 2 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]]))))
    return 2 * math.sin(arc / 4)


def test_the_certificate_bounds_the_true_error_of_the_circuit():
    """On six qubits the circuit the formula stands for can be built: every word between a Clifford.

    A word is a I + b Z + c X + d Y. A Clifford that maps Z on its qubit to the term's string P maps X to some
    string Q that anticommutes with P, and Y = i X Z to i Q P, which gives the gadget without building the Clifford.
    """
    task = small_task()
    f = small_formula(task, steps=3, precision=1e-4)
    cert = certified.certify(f, task)
    exact = _circuit_error(f, task)
    assert 0 < exact <= cert["certified_error"]
    assert cert["certified_error"] == pytest.approx(cert["formula_bound"] + cert["word_error"])


def test_the_bound_is_the_spike_bound_and_holds_for_exact_rotations():
    task = small_task()
    n = task["target_qubits"]
    f = small_formula(task, steps=1, precision=None)
    factors = [{(x, z): c for x, z, c, _ in fac} for fac in f.factors]
    got = certified.formula_bound(factors, certified.hamiltonian(task), 5, certified._Work(10 ** 9))
    S = np.eye(2 ** n, dtype=complex)
    for fac in f.factors:
        B = sum(c * hamiltonian_matrix(n, [("".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n)), 1.0)])
                for x, z, c, _ in fac)
        S = scipy.linalg.expm(-1j * B) @ S
    exact = np.linalg.norm(S - scipy.linalg.expm(-1j * task["t"] * hamiltonian_matrix(n, task["terms"])), 2)
    assert exact <= got
    ops = [spike.operator(p) for p in spike.heisenberg_chain(n, FIELD)]
    ops.insert(1, ops.pop(2))
    H = {}
    for o in ops:
        H = spike.add(H, o)
    want = spike.bound(spike.formula_bound(spike.suzuki(ops, 4), H, 5), task["t"], 1)
    assert got == pytest.approx(want, rel=1e-6)


def test_what_the_structure_check_and_the_caps_refuse():
    task = small_task()
    f = small_formula(task)
    certified.structure(f, task)
    x, z, c, w = f.factors[0][0]
    clash = certified.Formula(f.steps, f.order, [[*f.factors[0], (1, 2, c, w)], *f.factors[1:]])  # Y0X1 against X0X1
    with pytest.raises(ValueError, match="does not commute"):
        certified.structure(clash, task)
    with pytest.raises(ValueError, match="twice"):
        certified.structure(certified.Formula(1, 6, [[(x, z, c, w), (x, z, c, w)]]), task)
    with pytest.raises(ValueError, match="not below"):
        certified.structure(certified.Formula(1, 6, [[(1 << 6, 0, c, w)]]), task)
    with pytest.raises(ValueError, match="cap"):
        certified.structure(f, {**task, "max_terms": 10})
    with pytest.raises(certified.WorkCap):
        certified.certify(f, {**task, "max_work": 1000})


def test_a_missing_term_or_a_loose_word_fails_the_certificate():
    task = small_task()
    good = small_formula(task, steps=8)
    assert certified.certify(good, task)["certified_error"] <= task["epsilon"]
    dropped = certified.Formula(good.steps, good.order, [good.factors[0][1:], *good.factors[1:]])
    assert certified.certify(dropped, task)["certified_error"] > 0.05
    x, z, c, _ = good.factors[0][0]
    loose = certified.Formula(good.steps, good.order, [[(x, z, c, ""), *good.factors[0][1:]], *good.factors[1:]])
    assert certified.certify(loose, task)["certified_error"] > task["epsilon"]


def test_the_figures_follow_the_words_and_the_layout():
    f = certified.Formula(3, 2, [[(1, 0, 0.1, "TT"), (2, 0, 0.1, "TTTt"), (3, 3, 0.1, "T")], [(0, 1, 0.2, "HTH")]])
    r = certified.resources(f, 4)
    # X0 and X1 share a layer of depth 4, Y0Y1 follows them with depth 1, and the second factor adds 1.
    assert (r["t_count"], r["t_depth"], r["ancillas"], r["rotations"]) == (3 * 8, 3 * 6, 0, 12)


def test_a_task_takes_only_its_own_kind_of_entry():
    task, _ = verify.load_task(TASK_ID)
    circuit = {"task_id": TASK_ID, "n_qubits": 100, "gates": [["H", 0]]}
    with pytest.raises(ValueError, match="takes a formula"):
        verify.validate_circuit_structure(circuit, task, verify.load_suite())
    small, _ = verify.load_task("molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3")
    formula = {"task_id": small["id"], "kind": certified.KIND, "formula": certified.Formula(1, 2, [[(1, 0, 0.1, "T")]])}
    with pytest.raises(ValueError, match="takes a circuit"):
        verify.validate_circuit_structure(formula, small, verify.load_suite())
    r = verify.verify_circuit_bytes(certified.dumps(TASK_ID, certified.Formula(1, 2, [[(1, 0, 0.1, "T")]])).encode())
    assert not r["passed"] and "certified error" in r["reason"]
    # The 100-qubit chain takes the patch norm for its rows (task field patch_windows).
    assert r["verification"]["method"] == verify.PATCH_METHOD


def test_the_committed_baselines_name_their_recipes():
    for d in sorted((ROOT / "submissions").glob("baseline-*-certified")):
        env = json.loads((d / verify.ENVELOPE_FILE).read_text())
        task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
        assert task["check"] == "bound" and env["recipe"]["check"] == "bound"
        assert d.name == baselines.certified_baseline_id(task, env["recipe"]["order"], env["recipe"]["steps"])
        parsed = verify.parse_circuit_text((d / verify.CIRCUIT_FILE).read_bytes())
        assert parsed["formula"].steps == env["recipe"]["steps"]


def test_calibration_times_the_bound_of_a_bound_task(monkeypatch, capsys):
    sys.path.insert(0, str(ROOT / "calibration"))
    import calibrate_caps
    task = {**small_task(), "max_work": 20000}
    formula = calibrate_caps.bound_formula(task)
    certified.structure(formula, task)  # its groups commute
    seconds, units = calibrate_caps.bound_seconds(task)
    assert seconds > 0 and units == 20000  # stopped at the cap
    monkeypatch.setattr(verify, "load_task", lambda tid: ({**task, "id": tid}, None))
    assert calibrate_caps.main(["--only", TASK_ID, "--bound-budget", "1e6"]) == 0
    assert "fits" in capsys.readouterr().out
    assert calibrate_caps.main(["--only", TASK_ID, "--bound-budget", "1e-9"]) == 1
    assert "::error::" in capsys.readouterr().out


@pytest.mark.parametrize("formula", [f for f in baselines.SPLITTINGS if f not in baselines.SECOND_ORDER_SPLITTINGS])
def test_an_optimised_formula_gets_a_sound_and_smaller_certificate_than_suzuki(formula):
    """With exact rotations: the bound holds for the true error, and is below that of Suzuki's formula."""
    task = small_task()
    H = certified.hamiltonian(task)
    n, exact = task["target_qubits"], scipy.linalg.expm(-1j * task["t"] * hamiltonian_matrix(6, task["terms"]))

    def bound_and_error(order):
        f = baselines.certified_formula(task, None, order=order, grouping="even-odd", middle=2, steps=4, precision=None)
        factors = [{(x, z): c for x, z, c, _ in factor} for factor in f.factors]
        bound = 4 * certified.formula_bound(factors, {k: c / 4 for k, c in H.items()}, 6, certified._Work(10 ** 7))
        U = np.eye(2 ** n, dtype=complex)
        for factor in f.factors:
            terms = [("".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n)), c) for x, z, c, _ in factor]
            U = scipy.linalg.expm(-1j * hamiltonian_matrix(n, terms)) @ U
        return bound, np.linalg.norm(np.linalg.matrix_power(U, 4) - exact, 2)
    bound, error = bound_and_error(formula)
    assert error <= bound < 0.5 * bound_and_error(4)[0]


def test_a_certified_baseline_is_named_after_its_formula():
    task, _ = verify.load_task(TASK_ID)
    assert baselines.certified_baseline_id(task, 4) == "baseline-heisenberg-chain-100q-suzuki4-certified"
    assert baselines.certified_baseline_id(task, baselines.O4) == "baseline-heisenberg-chain-100q-o4-certified"
    assert baselines.certified_baseline_id(task, 4, 12) == "baseline-heisenberg-chain-100q-suzuki4-certified"
    # A committed baseline keeps its id; one that a later tuner finds at other steps gets its own.
    ring, _ = verify.load_task("lattice-evolution.heisenberg-ring-100q-t100-eps1e-3")
    assert baselines.certified_baseline_id(ring, 4, 10996) == "baseline-heisenberg-ring-100q-suzuki4-certified"
    assert baselines.certified_baseline_id(ring, 4, 11216) == "baseline-heisenberg-ring-100q-suzuki4-11216-steps-certified"
    # a "-t" inside the task's name is not its time
    schwinger = {"id": "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3"}
    assert baselines.certified_baseline_id(schwinger, 4) == "baseline-schwinger-truncated-100q-suzuki4-certified"


def test_the_groupings_of_the_ring_and_the_ising_lattice():
    """The ring's closing bond shares site 0 with bond (0, 1), so it goes with the odd bonds; the lattice has two groups."""
    ring, _ = verify.load_task("lattice-evolution.heisenberg-ring-100q-t100-eps1e-3")
    terms = [(p, c) for p, c in ring["terms"]]
    with pytest.raises(ValueError, match="do not commute"):
        baselines.split_terms(terms, "even-odd")
    even, odd, field = baselines.split_terms(terms, baselines.CERTIFIED_GROUPING[ring["model"]])
    closing = {"X" + "I" * 98 + "X", "Y" + "I" * 98 + "Y", "Z" + "I" * 98 + "Z"}
    assert (len(even), len(odd), len(field)) == (150, 150, 100) and closing <= {p for p, _ in odd}
    lattice, _ = verify.load_task("lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3")
    groups = baselines.split_terms(lattice["terms"], baselines.CERTIFIED_GROUPING[lattice["model"]])
    assert [len(g) for g in groups] == [100, 180] and all(c == -3.0 for _, c in groups[0])


HUBBARD_GRID = "lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3"
HONEYCOMB = "lattice-evolution.hubbard-honeycomb-100q-t0.97-eps1e-3"
HEISENBERG_GRID = "lattice-evolution.heisenberg-6x6-36q-t0.4-eps1e-3"
SCHWINGER = "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3"


def test_the_groupings_of_the_hubbard_lattice_and_the_schwinger_model():
    """Four colours of disjoint bonds and the on-site terms on the lattice; even hops, odd hops and the diagonal part."""
    lattice, _ = verify.load_task(HUBBARD_GRID)
    terms = [(p, c) for p, c in lattice["terms"] if set(p) != {"I"}]
    colours = baselines.split_terms(terms, baselines.CERTIFIED_GROUPING[lattice["model"]])
    assert [len(g) for g in colours] == [80, 80, 100, 80, 150]  # 20, 20, 25 and 20 bonds of 4 hops, 50 sites of 3
    assert [p for g in colours for p, _ in g] == [p for p, _ in terms]  # the file lists the hops colour by colour
    assert all(set(p) <= {"I", "Z"} for p, _ in colours[4]) and not any(set(p) <= {"I", "Z"} for g in colours[:4] for p, _ in g)
    # on a single row, the colours are the even and odd bonds of the chain
    chain, _ = verify.load_task("lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3")
    hops = [(p, c) for p, c in chain["terms"] if set(p) != {"I"}]
    assert baselines.split_terms(hops, "hopping-colours") == baselines.split_terms(hops, "even-odd-hopping")
    with pytest.raises(ValueError, match="nearest-neighbour"):
        baselines.split_terms([("XZZZX" + "I" * 5, 1.0), ("XZZZZZZX" + "II", 1.0)], "hopping-colours")  # 2 and 3 sites
    schwinger, _ = verify.load_task(SCHWINGER)
    even, odd, diagonal = baselines.split_terms(schwinger["terms"], baselines.CERTIFIED_GROUPING[schwinger["model"]])
    assert (len(even), len(odd), len(diagonal)) == (100, 98, 342)
    assert {p.index("X") % 2 for p, _ in even if "X" in p} == {0} and {p.index("Y") % 2 for p, _ in odd if "Y" in p} == {1}


def test_the_groupings_of_the_honeycomb_lattice():
    """Three colours of disjoint bonds and the on-site terms, in the file's order; the square lattice is refused."""
    honeycomb, _ = verify.load_task(HONEYCOMB)
    terms = [(p, c) for p, c in honeycomb["terms"] if set(p) != {"I"}]
    colours = baselines.split_terms(terms, baselines.CERTIFIED_GROUPING[honeycomb["model"]])
    assert [len(g) for g in colours] == [80, 80, 92, 150]  # 20, 20 and 23 bonds of 4 hops, 50 sites of 3
    assert [p for g in colours for p, _ in g] == [p for p, _ in terms]  # the file lists the hops colour by colour
    for group in colours[:3]:  # the bonds of a colour share no site
        sites = [q // 2 for p, _ in group if "X" in p for q in (p.index("X"), p.rindex("X")) if q % 2 == 0]
        assert len(sites) == len(set(sites))
    lattice, _ = verify.load_task(HUBBARD_GRID)
    square = {p: c for p, c in lattice["terms"]}
    assert all(square[p] == c for p, c in honeycomb["terms"]) and len(square) == len(honeycomb["terms"]) + 88
    with pytest.raises(ValueError, match="brick wall"):
        baselines.split_terms([(p, c) for p, c in lattice["terms"] if set(p) != {"I"}], "honeycomb-colours")


KAGOME_OPEN = "lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3"


def test_the_groupings_of_the_open_kagome_lattice():
    """Six types of disjoint bonds and the on-site terms, in the file's order; a hop that is no kagome bond is refused."""
    kagome, _ = verify.load_task(KAGOME_OPEN)
    terms = [(p, c) for p, c in kagome["terms"] if set(p) != {"I"}]
    types = baselines.split_terms(terms, baselines.CERTIFIED_GROUPING[kagome["model"]])
    assert [len(g) for g in types] == [64, 64, 64, 48, 48, 36, 48]  # 16, 16, 16, 12, 12 and 9 bonds of 4 hops, 48 sites
    assert [p for g in types for p, _ in g] == [p for p, _ in terms]  # the file lists the hops type by type
    for group in types[:6]:  # the bonds of a type share no site
        sites = [q // 2 for p, _ in group if "X" in p for q in (p.index("X"), p.rindex("X")) if q % 2 == 0]
        assert len(sites) == len(set(sites))
    assert all(set(p) == {"I", "Z"} and p.count("Z") == 2 for p, _ in types[6])
    with pytest.raises(ValueError, match="kagome lattice"):  # sites 0 and 3 of 48: site 0 of cells (0, 0) and (0, 1)
        baselines.split_terms([("XZZZZZX" + "I" * 89, -0.5)], "kagome-bond-types")


def test_the_grouping_of_the_heisenberg_lattice():
    """XX, YY, and ZZ with the field, each in file order; the terms list the bonds in four colours of disjoint ones."""
    lattice, _ = verify.load_task(HEISENBERG_GRID)
    letters = baselines.split_terms(lattice["terms"], baselines.CERTIFIED_GROUPING[lattice["model"]])
    assert [len(g) for g in letters] == [60, 60, 60 + 36]
    assert [set("".join(p for p, _ in g)) - {"I"} for g in letters] == [{"X"}, {"Y"}, {"Z"}]
    bonds = [tuple(q for q, ch in enumerate(p) if ch == "X") for p, _ in letters[0]]
    assert len(set(bonds)) == 60 and all(b - a == 6 or (b - a == 1 and a % 6 < 5) for a, b in bonds)
    start = 0
    for size in (18, 12, 18, 12):  # between columns from an even and an odd one, then between rows
        sites = [q for bond in bonds[start:start + size] for q in bond]
        assert len(sites) == len(set(sites))
        start += size


def test_the_bound_is_expanded_to_order_four_only_where_six_does_not_fit():
    """Models whose bound does not fit at 6 take 4 or 5; every other task keeps 6, so its committed baselines rebuild."""
    four = {"hubbard_grid", "schwinger_truncated", "hubbard_honeycomb", "heisenberg_grid", "heisenberg_grid_10x10",
            "hubbard_kagome_open", "hubbard_honeycomb_error_per_site"}
    five = {"schwinger_truncated_t14"}
    for entry in verify.load_suite()["tasks"]:
        if entry.get("check") == "bound":
            task, _ = verify.load_task(entry["id"])
            want = 4 if task["model"] in four else 5 if task["model"] in five else 6
            assert baselines.certified_expansion(task) == want
    for d in baselines.baseline_dirs():
        env = json.loads((d / verify.ENVELOPE_FILE).read_text())
        if env.get("recipe", {}).get("check") == "bound":
            task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
            order = certified.parse((d / verify.CIRCUIT_FILE).read_text(), d.name)["formula"].order
            assert order == baselines.certified_expansion(task), d.name
    task = small_task()
    assert small_formula(task).order == baselines.CERTIFIED_EXPANSION == 6
    assert small_formula({**task, "model": "schwinger_truncated"}).order == 4
    assert small_formula({**task, "model": "schwinger_truncated_t14"}).order == 5


PER_SITE_HONEYCOMB = "lattice-evolution.hubbard-honeycomb-100q-t2.91-eps0.742"


def test_the_two_stage_splitting_is_second_order_with_the_rounded_constant():
    """OMF2: shares a, 1/2, 1 - 2a, 1/2, a of the step over two groups, with a = 0.1932 (issue 464)."""
    seq = baselines.suzuki_schedule(2, 1.0, 1, baselines.OMF2)
    assert [k for k, _ in seq] == [0, 1, 0, 1, 0]
    assert np.allclose([dt for _, dt in seq], [0.1932, 0.5, 1 - 2 * 0.1932, 0.5, 0.1932], atol=1e-15, rtol=0)
    H = [np.diag([1.0, -1.0]), np.array([[0.0, 1.0], [1.0, 0.0]])]

    def error(steps):
        U = np.eye(2)
        for k, dt in baselines.suzuki_schedule(2, 1.0, steps, baselines.OMF2):
            U = scipy.linalg.expm(-1j * dt * H[k]) @ U
        return np.linalg.norm(U - scipy.linalg.expm(-1j * sum(H)), 2)
    assert 3.5 < error(8) / error(16) < 4.5  # second order


def test_the_per_site_honeycomb_baselines_keep_the_group_order_the_pilot_measured():
    task, _ = verify.load_task(PER_SITE_HONEYCOMB)
    low, _ = verify.load_task("lattice-evolution.hubbard-honeycomb-100q-t0.97-eps1e-3")
    assert task["terms"] == low["terms"] and task["t"] == 2.91 and math.isclose(task["epsilon"], 0.0051 * 50 * 2.91, rel_tol=1e-3)
    assert baselines.certified_group_order(task, baselines.BM4) == (3, 0, 1, 2)
    assert baselines.certified_group_order(task, baselines.OMF2) == (2, 0, 1, 3)
    assert baselines.certified_group_order(low, baselines.BM4) is None  # the fixed orders are this task's alone
    with pytest.raises(ValueError):
        baselines.certified_formula(task, None, order=baselines.BM4, grouping="honeycomb-colours", middle=1, steps=1,
                                    precision=None)
    groups = baselines.split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}], "honeycomb-colours")
    for formula, perm in ((baselines.BM4, (3, 0, 1, 2)), (baselines.OMF2, (2, 0, 1, 3))):
        sid = baselines.certified_baseline_id(task, formula)
        assert sid == f"baseline-hubbard-honeycomb-100q-t2.91-eps0.742-{formula}-certified"
        d = baselines.SUBMISSIONS / sid
        env = json.loads((d / verify.ENVELOPE_FILE).read_text())
        assert env["recipe"]["group_order"] == list(perm) and "middle" not in env["recipe"]
        f = certified.parse((d / verify.CIRCUIT_FILE).read_text(), sid)["formula"]
        assert f.order == 4
        first = {(x, z) for x, z, _, _ in f.factors[0]}
        assert first == {baselines._mask(p) for p, _ in groups[perm[0]]}
        assert env["provenance"]["references"] == baselines.certified_references(task, formula)
        assert ("higher-order-product" in env["method"]["tags"]) == (formula == baselines.BM4)


def test_the_certified_tuning_skips_an_order_of_the_groups_over_the_work_cap():
    logged = []
    assert baselines.tune_certified({**small_task(), "max_work": 10}, 4, "even-odd", log=logged.append) is None
    assert sum("over the work cap of 10" in m for m in logged) == 3


def test_a_certified_baseline_declares_no_training_regime():
    """The middle group is picked by the bound, so "general" would be wrong, and a baseline need not declare one."""
    task, _ = verify.load_task(TASK_ID)
    _, files = baselines.certified_submission(task, verify.load_suite(), certified.Formula(1, 6, []),
                                              {"order": baselines.BM4}, source_repository="r", source_revision="0" * 40)
    env = json.loads(files[verify.ENVELOPE_FILE])
    assert env["baseline"] is True and "training_regime" not in env


@pytest.mark.parametrize("sid", ["baseline-schwinger-truncated-100q-t14-o4-certified",
                                 "baseline-schwinger-truncated-100q-t14-bm4-certified",
                                 "baseline-schwinger-truncated-100q-t14-suzuki4-certified"])
def test_the_t14_baselines_cite_what_the_generator_cites(sid):
    """The committed envelope holds the references certified_submission writes for its task and formula."""
    env = json.loads((baselines.SUBMISSIONS / sid / verify.ENVELOPE_FILE).read_text())
    task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
    refs = baselines.certified_references(task, env["recipe"]["order"])
    assert env["provenance"]["references"] == refs
    assert refs[0] == "farrell2024quantum" and refs[-1] == "ross2016optimal"


@pytest.mark.parametrize("sid", [f"baseline-hubbard-kagome-open-96q-{f}-certified" for f in ("suzuki4", "o4", "bm4")])
def test_the_kagome_baselines_cite_the_benchmark_they_open(sid):
    """The open kagome lattice is not the paper's, but its baselines cite the benchmark it comes from, as generated."""
    env = json.loads((baselines.SUBMISSIONS / sid / verify.ENVELOPE_FILE).read_text())
    task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
    refs = baselines.certified_references(task, env["recipe"]["order"])
    assert env["provenance"]["references"] == refs
    assert refs[0] == "erickson2026quantum" and refs[-1] == "ross2016optimal"
    assert env["recipe"]["grouping"] == "kagome-bond-types" and baselines.certified_expansion(task) == 4


@pytest.mark.parametrize("order", ["4", "bm4", "o4"])
def test_an_order_is_refused_where_it_would_be_ignored(order, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["baselines.py", "--order", order])
    monkeypatch.setattr(baselines, "run", lambda *_: pytest.fail("tuned the single-task baselines"))
    with pytest.raises(SystemExit):
        baselines.main()
    assert "--order needs --family or --certified" in capsys.readouterr().err


def _exact_bound(factors, H, order):
    """formula_bound in exact rational arithmetic, without any allowance: what the doubles approximate."""
    from fractions import Fraction
    X = [{}] + [None] * (order - 1)
    rest = Fraction(0)

    def commutator(B, A):
        out = {}
        for (x1, z1), cb in B.items():
            for (x2, z2), ca in A.items():
                if certified._anticommute(x1, z1, x2, z2):
                    x3, z3 = x1 ^ x2, z1 ^ z2
                    e = ((x1 & z1).bit_count() + (x2 & z2).bit_count() - (x3 & z3).bit_count()
                         + 2 * (z1 & x2).bit_count()) % 4
                    out[(x3, z3)] = out.get((x3, z3), 0) + (2 if e == 1 else -2) * cb * ca
        return out

    for B in ({k: Fraction(c) for k, c in f.items()} for f in factors):
        new = [None if x is None else dict(x) for x in X]
        for m, x in enumerate(X):
            ad = x
            for q in range(1, order - m + 1):
                if not ad:
                    break
                ad = commutator(B, ad)
                if m + q == order:
                    rest += sum(abs(c) for c in ad.values()) / math.factorial(q)
                elif ad:
                    new[m + q] = new[m + q] or {}
                    for k, c in ad.items():
                        new[m + q][k] = new[m + q].get(k, 0) + c / math.factorial(q)
        for k, c in B.items():
            new[0][k] = new[0].get(k, 0) + c
        X = new
    for k, c in H.items():
        X[0][k] = X[0].get(k, 0) - c
    rows = [sum(abs(c) for c in (x or {}).values()) for x in X] + [rest]
    return sum(c / (m + 1) for m, c in enumerate(rows))


def test_the_bound_allows_for_the_rounding_of_coefficients_that_cancel():
    """Large coefficients that cancel lose digits that the bound needs; the allowance grows with them (issue 251).

    Q = Z0..Z5 commutes with every term, so three rotations about it, by 2^54, pi/2 and -2^54, multiply to one by
    pi/2. In doubles 2^54 + pi/2 rounds to 2^54, so the sum of the three is 0, the formula looks exactly like the
    good one, and a relative allowance on the bound misses the extra rotation: the circuit is -iQ times the good
    one at every step, an error of sqrt 2 after an odd number of steps.
    """
    task = small_task()
    good = small_formula(task, steps=7)
    assert certified.certify(good, task)["certified_error"] <= task["epsilon"]
    big = 2.0 ** 54
    assert big + math.pi / 2 - big == 0.0
    # The word must be good, or the word check refuses the formula and the bound is never tested. 2 big reduced
    # mod 2 pi in doubles is off by about 0.8 rad, so reduce it exactly.
    with mpmath.workdps(60):
        theta = float(mpmath.fmod(2 * mpmath.mpf(big), 2 * mpmath.pi))
    word = "".join(verify.GATE_LETTER[g] for g in baselines.GridSynth().synthesize_rz(theta, 1e-9))
    inverse = "".join({"T": "t", "t": "T", "S": "s", "s": "S"}.get(ch, ch) for ch in reversed(word))
    assert certified.word_error(word, big) < 1e-8 and certified.word_error(inverse, -big) < 1e-8
    q = (0, 0b111111)
    f = good.factors
    bad = certified.Formula(good.steps, good.order, [f[0] + [(*q, big, word)], f[1] + [(*q, math.pi / 2, "Z")],
                                                      f[2] + [(*q, -big, inverse)], *f[3:]])
    certified.structure(bad, task)
    assert _circuit_error(good, task) < 1e-3 < 1.0 < _circuit_error(bad, task)
    cert = certified.certify(bad, task)
    # The words are within 1e-8, so only the bound can refuse this formula. A relative allowance passed it at 5e-4.
    assert cert["certified_error"] > task["epsilon"], cert
    assert cert["formula_bound"] > 1.0 and cert["word_error"] < 1e-3
    # What the old allowance passed: the same bound as the good formula, times 1 + 1e-9.
    factors = [{(x, z): c for x, z, c, _ in fac} for fac in bad.factors]
    H = {k: c / bad.steps for k, c in certified.hamiltonian(task).items()}
    old = math.fsum(c / (m + 1) for m, c in enumerate(
        certified.formula_rows(factors, H, bad.order, certified._Work(10 ** 8)))) * (1 + 1e-9)
    assert bad.steps * old < 1e-3
    # Exactly, the three rotations leave Q with a coefficient of pi/2 in F(0) - H t / r.
    assert _exact_bound(factors, H, 3) > math.pi / 2


def _cancelling_case(seed):
    """Random commuting factors on three qubits, and a string Q that commutes with all of them, whose coefficients
    b, s and -b in three factors cancel to s exactly but to what doubles make of (b + s) - b in H."""
    rng = np.random.default_rng(seed)
    q = (0, 0b111)
    strings = [(x, z) for x in range(8) for z in range(8)
               if x | z and (x, z) != q and not certified._anticommute(x, z, *q)]
    factors = []
    for _ in range(int(rng.integers(3, 6))):
        factor = {}
        for k in rng.permutation(len(strings))[:4]:
            x, z = strings[k]
            if all(not certified._anticommute(x, z, *other) for other in factor):
                factor[(x, z)] = float(rng.normal() * 0.1)
        factors.append(factor)
    H = {}
    for factor in factors:
        for k, c in factor.items():
            H[k] = H.get(k, 0.0) + c + float(rng.normal() * 1e-4)
    b, small = float(rng.uniform(1, 10) * 10.0 ** rng.integers(4, 17)), float(rng.normal() * 1e-2)
    for factor, c in zip(factors, (b, small, -b)):
        factor[q] = c
    H[q] = (b + small) - b
    return factors, H


@pytest.mark.parametrize("seed", range(30))
def test_the_bound_is_above_its_exact_value_when_large_coefficients_cancel(seed):
    factors, H = _cancelling_case(seed)
    for order in (1, 2, 3):
        assert certified.formula_bound(factors, H, order, certified._Work(10 ** 8)) >= _exact_bound(factors, H, order)


def test_a_coefficient_that_overflows_fails_the_certificate():
    task = small_task()
    good = small_formula(task, steps=7)
    q = (0, 0b111111)
    huge = certified.Formula(good.steps, good.order, [good.factors[0] + [(*q, 1.5e308, "")],
                                                       good.factors[1] + [(*q, 1.5e308, "")], *good.factors[2:]])
    cert = certified.certify(huge, task)
    assert cert["certified_error"] == math.inf and not cert["certified_error"] <= task["epsilon"]


def test_the_word_allowance_grows_with_the_word():
    assert certified.word_slack("") == certified.WORD_SLACK
    assert certified.word_slack("HT" * 100) == pytest.approx(certified.WORD_SLACK + 1600 * certified.U)
