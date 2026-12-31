"""Tests for the generalized block-encoding recipe builder registry and pauli-lcu-select-swap-1 (#528)."""

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))

import be_recipe as br  # noqa: E402
import block_encoding as be  # noqa: E402


def _make_alias_table(weights, mu):
    """Deterministic alias table (alt, keep) for non-negative weights."""
    n = len(weights)
    k = br.lcu_index_bits(n)
    size = 1 << k
    total = float(sum(weights))
    probs = [w * size / total if i < n else 0.0 for i, w in enumerate(weights + [0.0] * (size - n))]
    small = [i for i, p in enumerate(probs) if p < 1.0]
    large = [i for i, p in enumerate(probs) if p >= 1.0]
    alt = list(range(size))
    keep = [1 << mu] * size
    scale = 1 << mu
    while small and large:
        s = small.pop()
        l = large.pop()
        keep[s] = min(scale - 1, max(0, round(probs[s] * scale)))
        alt[s] = l
        probs[l] = (probs[l] + probs[s]) - 1.0
        if probs[l] < 1.0:
            small.append(l)
        else:
            large.append(l)
    for i in small + large:
        keep[i] = scale - 1
        alt[i] = i
    # Clamp keep to mu bits; for exact power-of-two uniform weights this is exact.
    keep = [min((1 << mu) - 1, max(0, v)) for v in keep]
    return alt, keep


def _pauli_lcu_recipe(terms, system_qubits, mu=4, prepare_look=(0, "clean"), select_look=(0, "clean")):
    """Build (layout, data, alpha) for a list of (coeff, x_mask, z_mask) Pauli terms."""
    L = len(terms)
    weights = [abs(c) for c, _, _ in terms]
    alpha = float(sum(weights))
    alt, keep = _make_alias_table(weights, mu)
    sign = [1 if c < 0 else 0 for c, _, _ in terms]
    pauli_x = []
    pauli_z = []
    for _, xm, zm in terms:
        for q in range(system_qubits):
            pauli_x.append((xm >> q) & 1)
            pauli_z.append((zm >> q) & 1)
    layout = {
        "builder": br.PAULI_LCU_BUILDER,
        "schema_version": 1,
        "system_qubits": system_qubits,
        "terms": L,
        "coin_bits": mu,
        "lookups": {"prepare": list(prepare_look), "select": list(select_look)},
    }
    data = {"alt": alt, "keep": keep, "sign": sign, "pauli_x": pauli_x, "pauli_z": pauli_z}
    return layout, data, alpha


def _independent_pauli_lcu_ops(layout, data):
    """Independent reference builder for pauli-lcu-select-swap-1."""
    L, N, mu = layout["terms"], layout["system_qubits"], layout["coin_bits"]
    k = br.lcu_index_bits(L)
    look = {name: tuple(v) for name, v in layout["lookups"].items()}
    ops = []
    B = br.Builder(ops.append, items=False)
    index, coin, system = B.take(k), B.take(mu), B.take(N)
    prep = [a << mu | v for a, v in zip(data["alt"], data["keep"])]
    width = 1 + 2 * N
    ptab = []
    for j in range(L):
        w = int(bool(data["sign"][j])) << (2 * N)
        for q in range(N):
            bit = N - 1 - q
            w |= (int(bool(data["pauli_x"][j * N + q])) << (N + bit))
            w |= (int(bool(data["pauli_z"][j * N + q])) << bit)
        ptab.append(w)
    while ptab and not ptab[-1]:
        ptab.pop()

    B.add(("H", q) for q in index + coin)
    undo_prep = br.alias_sample(B, index, coin, index, prep, look["prepare"])
    B.add([("SCOPE", tuple(index))])
    loaded = B.lookup(index, ptab, width, look["select"])
    sign_q, x_qs, z_qs = loaded[0], loaded[1:1 + N], loaded[1 + N:]
    B.add([("Z", sign_q)])
    for q in range(N):
        B.add([("CNOT", x_qs[q], system[q]), ("CZ", z_qs[q], system[q])])
    B.erase(index, loaded, ptab)
    B.add([("ENDSCOPE",)])
    undo_prep()
    B.add(("H", q) for q in index + coin)
    return {"n": B.n, "block": tuple(index + coin), "system": tuple(system), "pg": (), "ops": ops}


def test_registry_has_two_constructions():
    assert br.BUILDER in br.REGISTRY
    assert br.PAULI_LCU_BUILDER in br.REGISTRY
    assert len(br.REGISTRY) >= 2
    assert set(br.BUILDERS) == set(br.REGISTRY)
    assert br.REGISTRY[br.BUILDER].schema_version is None
    assert br.REGISTRY[br.PAULI_LCU_BUILDER].schema_version == 1


def test_pauli_lcu_matches_independent_builder():
    # Equal-weight 4-term Hamiltonian on 2 qubits with I, X, Y, Z and a negative sign.
    terms = [
        (1.0, 0b01, 0b00),   # X_0
        (-1.0, 0b00, 0b10),  # -Z_1
        (1.0, 0b01, 0b01),   # Y_0
        (1.0, 0b10, 0b11),   # Y_1 Z_0
    ]
    layout, data, alpha = _pauli_lcu_recipe(terms, system_qubits=2, mu=2, prepare_look=(1, "clean"), select_look=(1, "kept"))
    dec = {"alpha": alpha, "family": "pauli-lcu", "parameters": {"terms": len(terms)}}
    text = br.dumps("block-encoding.lcu-test", dec, layout, data)
    _, _, got = br.circuit(text, 2)
    want = _independent_pauli_lcu_ops(layout, data)
    assert got == want


def test_pauli_lcu_certifies_against_block_encoding():
    # 4 equal-weight terms -> exact uniform distribution over 2-bit index.
    # For each term (coeff, xm, zm), block_encoding expects { (xm, zm): coeff }.
    terms = [
        (0.5, 0b01, 0b00),   # +0.5 X_0
        (-0.5, 0b00, 0b10),  # -0.5 Z_1
        (0.5, 0b11, 0b00),   # +0.5 X_0 X_1
        (0.5, 0b00, 0b11),   # +0.5 Z_0 Z_1
    ]
    layout, data, alpha = _pauli_lcu_recipe(terms, system_qubits=2, mu=2)
    dec = {"alpha": alpha, "family": "pauli-lcu", "parameters": {"terms": len(terms)}}
    text = br.dumps("block-encoding.lcu-test", dec, layout, data)
    task = {"id": "block-encoding.lcu-test", "system_qubits": 2, "max_qubits": 100, "electrons": 1, "delta": 0.05}
    target = [("XI", 0.5), ("IZ", -0.5), ("XX", 0.5), ("ZZ", 0.5)]
    r = be.check_entry(text, task, target)
    assert r["passed"] and r["entry_form"] == "recipe", r["reason"]
    assert r["resources"]["logical_qubits"] > 2
    assert r["resources"]["t_per_use"] >= 0


def test_pauli_lcu_rejects_bad_schema_version_and_keys():
    terms = [(1.0, 0b01, 0b00), (1.0, 0b00, 0b01)]
    layout, data, alpha = _pauli_lcu_recipe(terms, system_qubits=2, mu=2)
    dec = {"alpha": alpha, "family": "pauli-lcu", "parameters": {}}
    text = br.dumps("block-encoding.lcu-test", dec, layout, data)
    lines = text.split("\n")

    bad_ver = {**layout, "schema_version": 2}
    lines_ver = list(lines)
    lines_ver[3] = "layout " + json.dumps(bad_ver, sort_keys=True, separators=(",", ":"))
    with pytest.raises(be.Refused, match="schema_version"):
        br.read_data(br.parse("\n".join(lines_ver)), 2)

    bad_extra = {**layout, "extra": 1}
    lines_extra = list(lines)
    lines_extra[3] = "layout " + json.dumps(bad_extra, sort_keys=True, separators=(",", ":"))
    with pytest.raises(be.Refused, match="exactly the keys"):
        br.read_data(br.parse("\n".join(lines_extra)), 2)


def test_pauli_lcu_108_qubit_scale_recipe_round_trips_and_fits_cap():
    """At FeMoco width (108 system qubits), a recipe fits well under the 16 MiB file cap."""
    n_qubits = 108
    terms = [(1.0, (1 << (i % n_qubits)), (1 << ((i + 1) % n_qubits))) for i in range(64)]
    layout, data, alpha = _pauli_lcu_recipe(terms, system_qubits=n_qubits, mu=8, prepare_look=(2, "clean"), select_look=(2, "kept"))
    dec = {"alpha": alpha, "family": "pauli-lcu", "parameters": {"terms": len(terms)}}
    text = br.dumps("block-encoding.femoco-lcu-test", dec, layout, data)
    assert len(text.encode()) < br.MAX_FILE_BYTES
    parsed = br.parse(text)
    l2, d2 = br.read_data(parsed, n_qubits)
    assert l2 == layout
    assert d2 == data
    items = []
    roles = br.build(l2, d2, items.append, items=True)
    assert len(roles["system"]) == n_qubits
    assert roles["n"] > n_qubits
    assert any(op[0] == "LOOKUP" for op in items)


def test_pauli_lcu_recipe_passes_check_entry_on_integrals_target():
    """Non-Z Pauli-LCU recipe must fall back from fermion to majorana on Integrals targets (#647)."""
    import numpy as np
    # 2 spatial orbitals (4 spin-orbitals): H = E_01 + E_10 = a_{0a}^dag a_{1a} + a_{0b}^dag a_{1b} + h.c.
    h = np.array([[0.0, 1.0], [1.0, 0.0]], dtype=float)
    g = np.zeros((2, 2, 2, 2), dtype=float)
    target = be.Integrals(h, g, constant=0.0)
    # Jordan-Wigner: 0.5 * (X0 Z1 X2 + Y0 Z1 Y2 + X1 Z2 X3 + Y1 Z2 Y3).
    # In be_recipe's packed X/Z convention, X*Z carries phase (-i)^{#Y}, so Y*Y picks up -1 (canceled by sign bit).
    terms = [
        (0.5, (1 << 0) | (1 << 2), (1 << 1)),                         # +0.5 X0 Z1 X2
        (-0.5, (1 << 0) | (1 << 2), (1 << 0) | (1 << 1) | (1 << 2)),  # +0.5 Y0 Z1 Y2
        (0.5, (1 << 1) | (1 << 3), (1 << 2)),                         # +0.5 X1 Z2 X3
        (-0.5, (1 << 1) | (1 << 3), (1 << 1) | (1 << 2) | (1 << 3)),  # +0.5 Y1 Z2 Y3
    ]
    layout, data, alpha = _pauli_lcu_recipe(terms, system_qubits=4, mu=2)
    dec = {"alpha": alpha, "family": "pauli-lcu", "parameters": {"terms": len(terms)}}
    tid = "block-encoding.lcu-integrals-test"
    recipe_text = br.dumps(tid, dec, layout, data)
    task = {"id": tid, "system_qubits": 4, "max_qubits": 100, "electrons": 1, "delta": 0.05}
    r = be.check_entry(recipe_text, task, target)
    assert r["passed"] and r["entry_form"] == "recipe", r.get("reason")

    # Compare with the equivalent gate-list circuit: same resources and built_sha256.
    ops = []
    roles = br.build(layout, data, ops.append)
    c = {**roles, "ops": ops}
    assert r["resources"]["logical_qubits"] == be.resources(c)["logical_qubits"]
    assert r["resources"]["t_per_use"] == be.resources(c)["t_per_use"]


def test_non_df_recipe_enforces_max_operations_incrementally(monkeypatch):
    """Non-DF recipe check stops emitting once max_operations is hit rather than materializing everything (#647)."""
    terms = [(1.0, 0b01, 0b00), (1.0, 0b00, 0b01)]
    layout, data, alpha = _pauli_lcu_recipe(terms, system_qubits=2, mu=2)
    dec = {"alpha": alpha, "family": "pauli-lcu", "parameters": {}}
    tid = "block-encoding.lcu-cap-test"
    recipe_text = br.dumps(tid, dec, layout, data)
    emitted = 0

    def huge_builder(layout_, data_, sink):
        nonlocal emitted
        for _ in range(100_000):
            emitted += 1
            sink(("H", 0))
        return {"n": 2, "block": (), "system": (0, 1), "pg": ()}

    monkeypatch.setattr(br, "build", huge_builder)
    task = {"id": tid, "system_qubits": 2, "max_qubits": 100, "max_operations": 10, "electrons": 1, "delta": 0.05}
    r = be.check_entry(recipe_text, task, [("XI", 1.0), ("IZ", 1.0)])
    assert not r["passed"]
    assert "more operations" in r["reason"]
    assert emitted == 11

