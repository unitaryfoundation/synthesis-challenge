"""research/kit against the trusted verifier, and the boundary between the two."""

import ast
import json
import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import example  # noqa: E402
import verify  # noqa: E402
from hamiltonian import pauli_matrix  # noqa: E402
from kit import errors, formulas, groups, rotations  # noqa: E402

H2 = "molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3"
HUBBARD = "lattice-evolution.hubbard-chain-4q-t0.97-eps1e-3"
KIT_NAMES = {"research", "kit"}


def small_controlled_task():
    """Three system qubits, no reflection symmetry and an identity term, so a wrong qubit order or phase shows."""
    task, _ = verify.load_task(H2)
    return {**task, "controlled": True, "system_qubits": 3, "target_qubits": 4, "t": 0.4, "epsilon": 0.01,
            "terms": [["III", 0.7], ["XXI", 0.5], ["YYI", 0.3], ["ZII", 0.2], ["IZZ", -0.4], ["IIX", 0.35]]}


def unitary(n, gates):
    return verify.simulate_isometry(n, n, [(g[0], tuple(g[1:])) for g in gates])[0]


# --- the trust boundary ---

def reaches_research(source):
    """Names of the kit imported by `source`, and string constants that spell its path. Docstrings may mention it."""
    tree, found = ast.parse(source), set()
    prose = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names if a.name.split(".")[0] in KIT_NAMES}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found |= {node.module} if node.module.split(".")[0] in KIT_NAMES else set()
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose:
            found |= {node.value} if node.value.strip("/").split("/")[0] in KIT_NAMES else set()
    return found


def test_trusted_code_never_imports_research():
    # baselines/ and the suite's generators are covered too, since trusted code may come to import them.
    files = [p for d in ("verify", "site", "baselines", "suite", "calibration") for p in sorted((ROOT / d).rglob("*.py"))]
    assert {"verify.py", "build.py"} <= {p.name for p in files}
    for path in [*files, ROOT / "conftest.py"]:
        assert not reaches_research(path.read_text(encoding="utf-8")), path
    manifest = json.loads((ROOT / "verify" / "validator_manifest.json").read_text())
    assert "research/" not in json.dumps(manifest)


@pytest.mark.parametrize("line", ["import kit", "from kit.errors import error", "import research.kit as k",
                                  "sys.path.insert(0, str(ROOT / 'research'))", "open('research/kit/errors.py')"])
def test_the_boundary_check_sees_an_import(line):
    assert reaches_research(line)


# --- groups and rotations ---

@pytest.mark.parametrize("strings", [
    ["XXI", "YYI", "ZZI", "IIY"], ["XYZ", "YXZ", "ZZI"], ["ZXY", "XZY"], ["YYYY", "XXXX", "ZZII", "IIZZ", "XXYY"]])
def test_diagonalise_maps_every_string_with_its_sign(strings):
    n = len(strings[0])
    gates, images = groups.diagonalise(strings)
    C = unitary(n, gates)
    for p, (sign, q) in zip(strings, images):
        assert set(q) <= {"I", "Z"}
        assert np.allclose(C @ pauli_matrix(n, p) @ C.conj().T, sign * pauli_matrix(n, q))


def test_diagonalise_refuses_strings_that_do_not_commute():
    with pytest.raises(ValueError, match="commute"):
        groups.diagonalise(["XI", "ZI"])


def rz(angle):
    return np.diag(np.exp([-0.5j * angle, 0.5j * angle]))


@pytest.mark.parametrize("layer, ancillas", [(rotations.plain, []), (rotations.paired, []), (rotations.hamming_weight, [3])])
def test_layers_are_the_rotations_they_replace(layer, ancillas):
    synth, precision, angles = rotations.GridSynth(), 1e-3, (0.3, -0.3, 0.3)
    gates = layer(list(enumerate(angles)), synth, precision, ancillas)
    V, idx, _ = verify.simulate_isometry(3 + len(ancillas), 3, [(g[0], tuple(g[1:])) for g in gates])
    target = np.kron(np.kron(rz(angles[0]), rz(angles[1])), rz(angles[2]))
    assert verify.phase_invariant_isometry_error(V, idx, target)["achieved_error"] < 4 * precision
    assert layer is rotations.plain or rotations.t_count(gates) < rotations.t_count(
        rotations.plain(list(enumerate(angles)), synth, precision))


@pytest.mark.parametrize("angle", [0.37, -1.2, math.pi / 2])
def test_controlled_rz_is_the_identity_on_zero(angle):
    V = unitary(2, rotations.controlled([(1, angle)], 0, None, 1e-3))
    phase = V[0, 0]
    assert np.allclose(V[:2, :2], phase * np.eye(2), atol=1e-12)
    assert np.linalg.norm(V[2:, 2:] / phase - rz(angle), 2) < 1.001e-3


# --- formulas ---

def test_custom_splittings():
    strang, lie = formulas.splitting([0.5, 0.5], [1.0]), formulas.splitting([1.0], [1.0])
    assert formulas.schedule(2, 1.0, 2, strang) == formulas.schedule(2, 1.0, 2, "S2")
    assert formulas.schedule(2, 1.0, 2, lie) == [[0, 0.5], [1, 0.5], [0, 0.5], [1, 0.5]]
    assert formulas.schedule(3, 1.0, 2, [1.0]) == [[k, 0.5] for k in (0, 1, 2, 0, 1, 2)]  # an odd number of ramps
    with pytest.raises(ValueError, match="add up"):
        formulas.schedule(2, 1.0, 1, [0.5, 0.4])


@pytest.mark.parametrize("formula, order", [("S2", 2), ("S4", 4), ("O4", 4), ("BM4", 4)])
def test_formulas_have_their_order_on_a_controlled_task(formula, order):
    task = small_controlled_task()
    coarse, fine = (errors.formula_error(task, formula=formula, steps=s) for s in (4, 8))
    assert math.log2(coarse / fine) == pytest.approx(order, abs=0.2)


# --- the error evaluator, and whole circuits through the verifier ---

def verified(task, circuit):
    r = verify.verify_circuit(circuit, task=task)
    c = errors.check(task, circuit)
    assert c["error"] == pytest.approx(r["error"]["achieved_error"], abs=2e-9)
    assert [c[k] for k in ("t_count", "t_depth", "ancillas")] == [r["resources"][k] for k in ("t_count", "t_depth", "ancillas")]
    return r


def test_the_error_is_the_verifiers_on_a_controlled_task_and_sees_qubit_order_and_phase():
    task = small_controlled_task()
    good = formulas.circuit(task, rotations.GridSynth(), formula="O4", steps=1, precision=2e-4)
    assert verified(task, good)["passed"]
    reverse = {1: 3, 3: 1}
    flipped = {**good, "gates": [[g[0], *(reverse.get(q, q) for q in g[1:])] for g in good["gates"]]}
    assert not verified(task, flipped)["passed"]
    assert not verified(task, {**good, "gates": [*good["gates"], ["T", 0]]})["passed"]


@pytest.mark.parametrize("layer, ancillas", [(rotations.plain, 0), (rotations.hamming_weight, 1)])
def test_a_fourth_order_circuit_of_a_family_member_passes(layer, ancillas):
    task, _ = verify.load_task(HUBBARD)
    circuit = formulas.circuit(task, rotations.GridSynth(), formula="O4", steps=3, precision=3e-5, layer=layer,
                               ancillas=ancillas)
    r = verified(task, circuit)
    assert r["passed"], r["reason"]
    assert r["resources"]["ancillas"] == ancillas


def test_the_example_writes_a_circuit_the_verifier_accepts(tmp_path, capsys):
    out = tmp_path / "gates.json"
    assert example.main([H2, "--formula", "S4", "--steps", "3", "--precision", "3e-5", "--out", str(out)]) == 0
    assert "formula error" in capsys.readouterr().out
    r = verify.verify_circuit({"task_id": H2, "n_qubits": 4, "gates": json.loads(out.read_text())})
    assert r["passed"], r["reason"]


def test_a_layer_for_uncontrolled_tasks_is_refused_on_a_controlled_one():
    with pytest.raises(ValueError, match="controlled"):
        formulas.circuit(small_controlled_task(), rotations.GridSynth(), formula="S2", steps=1, precision=1e-3,
                         layer=rotations.paired)
