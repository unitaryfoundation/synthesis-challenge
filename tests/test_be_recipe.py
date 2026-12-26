"""Recipes for block-encoding entries, verify/be_recipe.py: the verifier builds the circuit, then counts and checks it.

The independent builder is the spike's, spikes/double_factorization.py. Given the bases a recipe declares,
it must produce the same circuit, operation for operation, and the check must judge it as a gate list.
"""

import functools
import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
sys.path.insert(0, str(ROOT / "verify"))
import be_recipe as br  # noqa: E402
import be_recipe_writer as bw  # noqa: E402
import block_encoding as be  # noqa: E402
import double_factorization as df  # noqa: E402


def task(n, delta=0.01):
    return {"id": f"block-encoding.h{n}-test", "system_qubits": 2 * n, "max_qubits": 10 ** 6, "electrons": n,
            "delta": delta}


@functools.cache
def recipe(n=2, mu=6, b=10, c=16):
    h, g = df.hydrogen_chain(n)
    layout, data, alpha, f0, W = bw.recipe(h, g, mu, mu, b, c)
    return layout, data, alpha, f0, W, h, g


def text_of(n=2, **kw):
    layout, data, alpha, f0, _, _, _ = recipe(n, **kw)
    return br.dumps(task(n)["id"], bw.declaration(alpha, f0), layout, data)


def spike_circuit(n, mu, b, c):
    """The spike's circuit for the bases the recipe declares, with the recipe's lookup layout."""
    layout, data, alpha, f0, W, h, g = recipe(n, mu, b, c)
    e, _, facs = df.factors(h, g)
    real = df.factors
    df.factors = lambda *a, **k: (e, W[0], [(w, f, W[t + 1]) for t, (w, f, _) in enumerate(facs)])
    kt, ki = br.index_bits(layout["bases"], n)
    choice = {kt + mu: layout["lookups"]["outer"], ki - 1 + mu: layout["lookups"]["inner"],
              2 + (n - 1) * b: layout["lookups"]["angles"]}
    try:
        c_, alpha_, _, f0_ = df.encode_reflected(h, g, mu, mu, b, one_orbital=True, lean=True,
                                                  blocks=lambda k, d, w: tuple(choice[w]))
    finally:
        df.factors = real
    return c_, alpha_, f0_


# --- the numbers ---

def test_packing_round_trips_and_is_canonical():
    rng = np.random.default_rng(1)
    for bits in (1, 3, 8, 13, 25, 33):
        values = rng.integers(0, 1 << bits, size=37).tolist()
        text = br.pack(values, bits)
        assert br.unpack(text, 37, bits, "x") == values
    with pytest.raises(be.Refused, match="canonical"):
        br.unpack("AR==", 1, 8, "x")  # the byte 1 too, with a stray bit in its last character
    with pytest.raises(be.Refused, match="padding"):
        br.unpack("AQ==", 2, 3, "x")  # one byte, its two spare low bits not 0
    with pytest.raises(be.Refused, match="bytes"):
        br.unpack(br.pack([1, 2, 3], 8), 2, 8, "x")


def test_the_trigonometry_is_pinned():
    """mpmath, not libm, so every machine builds the same circuit. These values are fixed for good."""
    assert br.cos_sin(1, 2) == (6.36831716351095e-25, 1.0)
    assert br.cos_sin(12345, 20) == (0.9972652725020368, 0.07390518426631669)
    assert br.quantised_atan2(0.3, 0.7, 25) == 32473299
    assert br.quantised_atan2(-0.5, -0.1, 16) == 9221


def test_the_bases_are_rebuilt_from_their_givens_angles():
    h, g = df.hydrogen_chain(4)
    e, U0, facs = df.factors(h, g)
    for U in (U0, facs[0][2]):
        values = [round(t * (1 << 30) / (2 * np.pi)) % (1 << 30) for _, t in df.givens(U)]
        W = br.basis(values, 4, 30)
        assert np.allclose(np.abs(W.T @ U), np.eye(4), atol=1e-7)
        assert np.abs(W.T @ W - np.eye(4)).max() < 1e-14


# --- the same circuit as the spike's ---

@pytest.mark.parametrize("n, mu, b, c", [(2, 2, 4, 10), (2, 6, 10, 16), (4, 6, 10, 16)])
def test_the_recipe_builds_the_spikes_circuit(n, mu, b, c):
    want, alpha, f0 = spike_circuit(n, mu, b, c)
    layout, data, ralpha, rf0, _, _, _ = recipe(n, mu, b, c)
    _, _, got = br.circuit(br.dumps("x", bw.declaration(ralpha, rf0), layout, data), 2 * n)
    assert got["ops"] == [tuple(tuple(x) if isinstance(x, list) else x for x in op) for op in want["ops"]]
    assert got["n"] == want["n"] and list(got["block"]) == list(want["block"]) and list(got["pg"]) == list(want["pg"])
    assert ralpha == alpha and rf0 == f0


def test_a_recipe_passes_the_check_and_the_figures_come_from_the_build():
    text = text_of(2)
    layout, data, alpha, f0, _, h, g = recipe(2)
    r = be.check_entry(text, task(2), df.pauli_strings(h, g))
    assert r["passed"] and r["entry_form"] == "recipe", r["reason"]
    assert r["error"]["mpmath_recheck"]["passed"]
    _, _, built = br.circuit(text, 4)
    as_gates = be.dumps(task(2)["id"], built, bw.declaration(alpha, f0))
    g_ = be.check_entry(as_gates, task(2), df.pauli_strings(h, g))
    assert g_["resources"] == r["resources"] and g_["error"]["bound"] == r["error"]["bound"]
    assert g_["built_sha256"] == r["built_sha256"]
    # The figures as the verifier streams them, without holding the circuit.
    f = be.Figures(built["pg"])
    br.build(*br.read_data(br.parse(text), 4), f.add)
    assert f.result(built["n"]) == be.resources(built)


def test_a_wrong_recipe_fails():
    layout, data, alpha, f0, _, h, g = recipe(2)
    T = df.pauli_strings(h, g)
    for change in ("inner_keep", "basis", "coef_negative"):
        bad = {k: list(v) for k, v in data.items()}
        i = next(i for i, v in enumerate(bad[change]) if v) if change != "basis" else 0
        bad[change][i] ^= 1 if change == "coef_negative" else 1 << 12 if change == "basis" else 1 << 3
        r = be.check_entry(br.dumps(task(2)["id"], bw.declaration(alpha, f0), layout, bad), task(2), T)
        assert not r["passed"], change
    r = be.check_entry(br.dumps(task(2)["id"], bw.declaration(alpha * 1.01, f0), layout, data), task(2), T)
    assert not r["passed"]


@pytest.mark.parametrize("change, why", [
    (lambda L: {**L, "builder": "mine"}, "builder must be"),
    (lambda L: {**L, "orbitals": 3}, "orbitals for"),
    (lambda L: {**L, "angle_bits": 2}, "angle bits"),
    (lambda L: {**L, "gradient": L["gradient"][:-1]}, "one word"),
    (lambda L: {**L, "lookups": {**L["lookups"], "angles": [9, "clean"]}}, "block bits"),
    (lambda L: {**L, "lookups": {**L["lookups"], "outer": [0, "measured"]}}, "lookups gives"),
    (lambda L: {**L, "extra": 1}, "exactly the keys"),
], ids=["builder", "orbitals", "angle bits", "gradient", "block bits", "swap", "keys"])
def test_a_bad_layout_is_refused(change, why):
    layout, data, alpha, f0, _, h, g = recipe(2)
    text = br.dumps(task(2)["id"], bw.declaration(alpha, f0), layout, data)
    lines = text.split("\n")
    lines[3] = "layout " + json.dumps(change(layout), sort_keys=True, separators=(",", ":"))
    r = be.check_entry("\n".join(lines), task(2), df.pauli_strings(h, g))
    assert not r["passed"] and why in r["reason"], r["reason"]


def test_bad_data_lines_are_refused():
    text = text_of(2)
    h, g = recipe(2)[5:]
    lines = text.split("\n")
    for i, new in ((4, lines[4].replace("outer_alt", "outer_keep")), (5, lines[5].replace(" 6 ", " 7 ", 1)),
                   (6, lines[6][:-4] + "!!!!")):
        bad = "\n".join(lines[:i] + [new] + lines[i + 1:])
        assert not be.check_entry(bad, task(2), df.pauli_strings(h, g))["passed"]
    assert "lines" in be.check_entry("\n".join(lines[:-2]) + "\n", task(2), df.pauli_strings(h, g))["reason"]


def test_a_femoco_sized_recipe_fits_the_file_cap():
    """FeMoco: 54 orbitals, 1,167 factors kept (PR 383), 17 and 19 coin bits, at 25 and at 28 angle bits."""
    def size(b, c):
        layout = {"orbitals": 54, "bases": 1168, "outer_coin_bits": 17, "inner_coin_bits": 19, "angle_bits": b,
                  "basis_bits": c}
        return sum(4 * -(-(-(-count * bits // 8)) // 3) + 40 for count, bits in br.data_shapes(layout).values())
    # The bases dominate: 1,168 x 1,431 angles. Header and gradient words take well under 100 kB.
    assert size(25, 28) == size(28, 28) == 8_146_368
    assert size(28, 28) + 100_000 < br.MAX_FILE_BYTES < size(28, 29)
