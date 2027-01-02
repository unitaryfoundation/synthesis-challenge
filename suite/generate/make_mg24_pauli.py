"""Deterministic Jordan-Wigner Pauli generator for Mg-24 USDB (issue #648).

Converts suite/hamiltonians/mg24-usdb-24m.json (Brown & Richter USDB m-scheme
matrix elements with two_body_scale applied) into canonical Pauli terms [(P, c), ...]
using either protons-first or isospin-interleaved qubit ordering via
spikes/nuclear_shell_be.py's word_paulis() Jordan-Wigner mapper.

Usage:
    uv run --frozen python suite/generate/make_mg24_pauli.py [--order protons-first|interleaved]
"""

import argparse
import collections
import hashlib
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
MG24_PATH = ROOT / "suite" / "hamiltonians" / "mg24-usdb-24m.json"

sys.path.insert(0, str(ROOT / "spikes"))
import nuclear_shell_be  # noqa: E402


def mode_permutation(n_modes=24, order="protons-first"):
    """Map original mode index -> qubit index."""
    half = n_modes // 2
    if order == "protons-first":
        return list(range(n_modes))
    if order == "interleaved":
        perm = [0] * n_modes
        for i in range(half):
            perm[i] = 2 * i
            perm[half + i] = 2 * i + 1
        return perm
    raise ValueError(f"unknown order {order!r}")


def _masks_to_pauli(x_mask, z_mask, n):
    out = []
    for q in range(n):
        xb = (x_mask >> q) & 1
        zb = (z_mask >> q) & 1
        out.append("Y" if xb and zb else "X" if xb else "Z" if zb else "I")
    return "".join(out)


def build_pauli_terms(path=MG24_PATH, order="protons-first", cutoff=1e-12):
    """Convert mg24-usdb-24m.json to sorted canonical Pauli terms and summary metadata."""
    raw = pathlib.Path(path).read_bytes()
    data = json.loads(raw)
    n = int(data["n_modes"])
    perm = mode_permutation(n, order)
    scale = float(data["two_body_scale"])

    # Note: nuclear_shell_be.jw uses Y = i X Z so real-valued matrix elements accumulate real coefficients
    # in the (x_mask, z_mask) convention. Track coefficients with the exact complex product and verify reality.
    H = collections.defaultdict(complex)
    for row in data["single_particle_energies"]:
        q = perm[int(row["mode"])]
        e = float(row["energy_mev"])
        for p, c in nuclear_shell_be.word_paulis([("c", q), ("a", q)]).items():
            H[p] += e * c
    for a, b, c, d, v in data["two_body_elements"]:
        val = float(v)
        if not val:
            continue
        val *= scale
        pa, pb, pc, pd = perm[int(a)], perm[int(b)], perm[int(c)], perm[int(d)]
        words = [[("c", pa), ("c", pb), ("a", pd), ("a", pc)]]
        if (pa, pb) != (pc, pd):
            words.append([("c", pc), ("c", pd), ("a", pb), ("a", pa)])
        for w in words:
            for p, cf in nuclear_shell_be.word_paulis(w).items():
                H[p] += val * cf

    H = {p: c for p, c in H.items() if abs(c) > cutoff}
    max_imag = max((abs(c.imag) for c in H.values()), default=0.0)
    if max_imag >= 1e-10:
        raise ValueError(f"Hamiltonian is not Hermitian/real in Pauli basis (max imag {max_imag:.3e})")

    ident = float(H.get((0, 0), 0.0).real)
    terms = [(_masks_to_pauli(xm, zm, n), float(c.real)) for (xm, zm), c in sorted(H.items())]
    non_id = [(xm, zm, float(c.real)) for (xm, zm), c in H.items() if (xm, zm) != (0, 0)]
    alpha_traceless = math.fsum(abs(c) for _, _, c in non_id)
    weights = sorted(bin(xm | zm).count("1") for xm, zm, _ in non_id)
    meta = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "n_modes": n,
        "order": order,
        "units": data.get("units", "MeV"),
        "delta_target": float(data.get("delta_target", 0.01)),
        "two_body_scale": scale,
        "num_terms": len(non_id),
        "identity_coeff": round(ident, 10),
        "alpha_traceless": round(alpha_traceless, 10),
        "alpha_full": round(alpha_traceless + abs(ident), 10),
        "pauli_weight_max": weights[-1] if weights else 0,
        "pauli_weight_median": weights[len(weights) // 2] if weights else 0,
        "pauli_weight_mean": round(sum(weights) / len(weights), 4) if weights else 0.0,
    }
    return terms, meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--order", choices=("protons-first", "interleaved"), default="protons-first")
    args = ap.parse_args(argv)
    _, meta = build_pauli_terms(order=args.order)
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
