"""Writes a block-encoding recipe (`verify/be_recipe.py`) from integrals: what an entrant's own tool would do.

Untrusted, like everything in spikes/. It factorizes as `double_factorization.factors` does, rounds each
basis to its Givens angles at `basis_bits`, and lays out the alias tables and signs of the lean reflected
encoding with one orbital at a time. The verifier trusts none of it: it builds the circuit and checks it.

    python spikes/be_recipe_writer.py h8 --out PATH     H8 at 12 coin bits and 16 angle bits
"""

import argparse
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
sys.path.insert(0, str(ROOT / "verify"))
import be_recipe  # noqa: E402
import double_factorization as df  # noqa: E402


def gradient_words(b, delta):
    """One word per qubit of the phase gradient register, as in `double_factorization.gradient`."""
    names = {"H": "H", "S": "S", "Sdg": "s", "X": "X", "Y": "Y", "Z": "Z", "T": "T", "Tdg": "t"}
    out = [[] for _ in range(b)]
    for name, q in df.gradient(list(range(b)), delta):
        out[q].append(names[name])
    return ["".join(w) for w in out]


def min_t_blocks(k, d, w, swap):
    return [min(range(k), key=lambda s: (df.lookup_pair_t(k, d, w, s, swap), s)), swap]


def recipe(h, g, mu_out, mu_in, b, basis_bits, *, cut=1e-10, pg_delta=1e-5, swap="clean", factorization=None):
    """(layout, data, alpha, f0, bases): the recipe, its alpha and constant, and the bases it declares, rebuilt.

    factorization: (e, U0, [(w, f, U)]) in place of `df.factors(h, g, cut)`, for a shifted or compressed one.
    """
    n = len(h)
    e, U0, facs = factorization or df.factors(h, g, cut)
    bases = [U0] + [U for _, _, U in facs]
    inner = [np.repeat(-e / 2, 2)] + [np.repeat(f, 2) for _, f, _ in facs]
    lam = [np.abs(c).sum() for c in inner]
    outer = [lam[0]] + [abs(wt) * lam[t + 1] ** 2 / 16 for t, (wt, _, _) in enumerate(facs)]
    alpha = math.fsum(outer)
    f0 = sum(wt * (inner[t + 1] ** 2).sum() / 8 - math.copysign(outer[t + 1], wt) for t, (wt, _, _) in enumerate(facs))
    T = len(bases)
    kt, ki = be_recipe.index_bits(T, n)
    K = 1 << (ki - 1)
    alt, keep, _ = df.alias_table(outer, kt, mu_out)
    data = {"outer_alt": list(map(int, alt)), "outer_keep": list(map(int, keep)), "inner_alt": [], "inner_keep": [],
            "coef_negative": [], "active": [], "factor_negative": [0] + [int(wt < 0) for wt, _, _ in facs], "basis": []}
    for t in range(T):
        a, v, _ = df.alias_table(np.abs(inner[t][::2]), ki - 1, mu_in)
        data["inner_alt"] += list(map(int, a))
        data["inner_keep"] += list(map(int, v))
        c = [float(inner[t][2 * k]) if k < n else 0.0 for k in range(K)]
        data["coef_negative"] += [int(x < 0) for x in c]
        data["active"] += [int(x != 0) for x in c]
        data["basis"] += [round(t_ * (1 << basis_bits) / (2 * math.pi)) % (1 << basis_bits) for _, t_ in df.givens(bases[t])]
    angle_words = T * K  # an upper bound on the table, which is what the block choice of the spike sees on its first half
    layout = {"builder": be_recipe.BUILDER, "orbitals": n, "bases": T, "outer_coin_bits": mu_out,
              "inner_coin_bits": mu_in, "angle_bits": b, "basis_bits": basis_bits,
              "lookups": {"outer": min_t_blocks(kt, 1 << kt, kt + mu_out, swap),
                          "inner": min_t_blocks(kt + ki - 1, T * K, ki - 1 + mu_in, swap),
                          "angles": min_t_blocks(kt + ki - 1, angle_words, 2 + (n - 1) * b, swap)},
              "gradient": gradient_words(b, pg_delta)}
    m = n * (n - 1) // 2
    rebuilt = [be_recipe.basis(data["basis"][t * m:(t + 1) * m], n, basis_bits) for t in range(T)]
    return layout, data, alpha, f0, rebuilt


def declaration(alpha, f0, **parameters):
    return {"alpha": alpha, "family": "reflected-double-factorization", "parameters": parameters,
            "shift": {"f": [f0, 0.0, 0.0], "f_at_electrons": f0}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("chain", choices=("h4", "h6", "h8"))
    ap.add_argument("--mu", type=int, default=12)
    ap.add_argument("--b", type=int, default=16)
    ap.add_argument("--basis-bits", type=int, default=20)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    h, g = df.hydrogen_chain(int(a.chain[1:]))
    layout, data, alpha, f0, _ = recipe(h, g, a.mu, a.mu, a.b, a.basis_bits)
    text = be_recipe.dumps(f"block-encoding.{a.chain}-test", declaration(alpha, f0), layout, data)
    pathlib.Path(a.out).write_text(text)
    print(f"{len(text.encode())} bytes, alpha {alpha:.6f}, f0 {f0:.6f}")
