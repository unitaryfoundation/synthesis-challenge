"""The block-encoding cost model of PR 383 against the circuits of PR 382, stage by stage, without measurement.

For fieldnotes/2026-12-26-block-encoding-model-against-built-circuits.md. Every built circuit here passes
or fails the exact check of `select_rotations.certify`, and its T gates are counted by part.

- `stages`: on H4, H6 and H8, at the coin and angle bits of PR 382, the T of each part of the circuits
  PR 382 built, beside the same part of PR 383's model at the same bits.
- `chains`: the improved builders (`encode_reflected(..., lean=True)` and select-swap lookups) against the
  corrected model `be_estimates.reflected` and `be_estimates.unitary_plain`, on H4 to H8, at PR 382's bits
  and at the model's own coin bits. Each circuit is checked.
- `mid`: one larger point, built and checked (default H12).
- `femoco`: the FeMoco and H50 comparisons of PR 383 recosted with the corrected model, from the factor
  counts, alphas, string counts and angle errors saved in `be_estimates_results.json`.

Each part adds its figures to `be_reconcile_results.json` next to this file.
"""

import argparse
import json
import math
import pathlib
import resource
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import be_estimates as be  # noqa: E402
import block_encoding_track as bt  # noqa: E402
import double_factorization as df  # noqa: E402
import select_rotations as sr  # noqa: E402

RESULTS = HERE / "be_reconcile_results.json"
BITS = {4: 14, 6: 15, 8: 16, 10: 17, 12: 17, 14: 18, 16: 18}
PARTS = ("PREPARE outer", "PREPARE inner", "SELECT data", "SELECT rotations", "reflection")


def per_use(tally):
    return sum(t for p, t in tally.items() if p != "phase gradient")


def built_reflected(h, g, mu, b, **kw):
    c, alpha, tally, f0 = df.encode_reflected(h, g, mu[0], mu[1], b, **kw)
    return c, alpha, tally, {"f": (f0, 0.0, 0.0), "electrons": len(h), "value": f0}


def check(c, terms, h, g, alpha, shift, eps=1e-2):
    """The exact check, against the Pauli strings, and for a factorized encoding also against the integrals."""
    t0 = time.process_time()
    r = sr.certify(c, terms, alpha, eps, measured=False, shift=shift)
    out = {"pauli_bound": r["bound"], "passed_pauli": r["passed"], "seconds": time.process_time() - t0}
    if shift is not None:
        rf = sr.certify(c, sr.Integrals(h, g, traceless=True), alpha, eps, measured=False, shift=shift)
        out.update({"fermion_bound": rf["bound"], "passed_fermion": rf["passed"]})
    out["passed"] = out["passed_pauli"] or out.get("passed_fermion", False)
    return out


# --- stages: PR 382's circuits against PR 383's model, same bits ---

def model_383_stages(n, ng, alpha, mu, b):
    """PR 383's `reflected` split by part, at coin bits mu = (outer, inner) instead of its own."""
    k1, kk = max(3, math.ceil(math.log2(ng))), math.ceil(math.log2(n))
    mu1, mu2 = mu
    d_in, d_ang, w_ang = ng << kk, ((ng - 1) << kk) + n, (n - 1) * b + 2
    lookups = [(k1, 1 << k1, k1 + mu1, 1), (k1 + kk, d_in, kk + mu2, 2), (k1 + kk, d_ang, w_ang, 2)]
    _, _, s, _ = be.best(lookups, 0, 0, swaps=("toffoli",))
    lp = [c * be.pair(k, d, w, si, "toffoli") for (k, d, w, c), si in zip(lookups, s)]
    return {"PREPARE outer": 8 * (mu1 + k1) + lp[0], "PREPARE inner": 2 * 8 * (mu2 + kk) + lp[1],
            "SELECT data": lp[2] + 2 * (14 * n + 16), "SELECT rotations": 2 * 32 * (n - 1) * (b - 1),
            "reflection": 8 * (kk + mu2), "blocks": s}


def stages():
    out = {}
    for n in (4, 6, 8):
        terms, h, g = bt.hamiltonian(n)
        b, mu = BITS[n], 12
        c, alpha, tally, _ = built_reflected(h, g, (mu, mu), b)
        ng = len(df.factors(h, g)[2]) + 1
        model = model_383_stages(n, ng, alpha, (mu, mu), b)
        pc, pa, ptally = df.encode(df.pauli_groups(terms), 2 * n, mu, measure=False)
        pm = be.unitary_plain([len(terms)], 2 * n, pa, None, mu=mu, swaps=("toffoli",))
        row = {"bits": b, "mu": mu, "factors": ng - 1, "alpha": alpha,
               "reflected_built": {p: tally.get(p, 0) for p in PARTS} | {"total": per_use(tally)},
               "reflected_model_383": model | {"total": sum(model[p] for p in PARTS)},
               "pauli_built": per_use(ptally), "pauli_model_383": pm["T"], "pauli_blocks_383": pm["blocks"]}
        # The fixes one at a time: the lean layout with unary lookups, then select-swap lookups.
        for key, kw in (("lean, unary", {}), ("lean, select-swap clean", {"blocks": "min_t"}),
                        ("lean, select-swap kept", {"blocks": "min_t", "swap": "kept"})):
            _, _, t2, _ = built_reflected(h, g, (mu, mu), b, lean=True, **kw)
            row[key] = {p: t2.get(p, 0) for p in PARTS} | {"total": per_use(t2)}
        _, _, pt2 = df.encode(df.pauli_groups(terms), 2 * n, mu, measure=False, blocks="min_t")
        row["pauli select-swap clean"] = per_use(pt2)
        out[f"H{n}"] = row
        print(f"H{n}: {json.dumps(be.plain(row))}", flush=True)
    return out


# --- chains: the improved builders against the corrected model ---

def pauli_row(n, mu, swap, terms, h, g, cap=None, checked=True):
    """Pauli strings with select-swap, at the model's block sizes, uncapped or within cap qubits."""
    pa = math.fsum(abs(x) for _, x in terms)
    pm = be.unitary_plain([len(terms)], 2 * n, pa, None, mu=mu, swaps=(swap,), cap=cap)
    k = pm["index"]
    choice = {(1 << k, k + mu): (pm["blocks"][0], pm["swaps"][0]),
              (len(terms), 1 + 4 * n): (pm["blocks"][1], pm["swaps"][1])}
    pc, alpha, ptally = df.encode(df.pauli_groups(terms), 2 * n, mu, measure=False, swap=swap,
                                  blocks=lambda k_, d, w: choice[d, w])
    row = {"alpha": alpha, "built_T": per_use(ptally), "model_T": pm["T"], "built_qubits": pc["n"],
           "model_qubits": pm["qubits"], "blocks": pm["blocks"], "cap": cap}
    if checked:
        row["check"] = check(pc, terms, h, g, alpha, None)
    return row


def chain_row(n, mu, b, swap, terms, h, g, mu_pauli=None, checked=True):
    ng = len(df.factors(h, g)[2]) + 1
    row = {}
    c, alpha, tally, shift = built_reflected(h, g, mu, b, lean=True, blocks="min_t", swap=swap)
    m = be.reflected(n, ng - 1, alpha, b, mu=mu, swaps=(swap,), stages=True)
    row["reflected"] = {"alpha": alpha, "built_T": per_use(tally), "model_T": m["T"], "built_qubits": c["n"],
                        "model_qubits": m["qubits"], "blocks": m["blocks"],
                        "built_stages": {p: tally.get(p, 0) for p in PARTS}, "model_stages": m["stages"]}
    if checked:
        row["reflected"]["check"] = check(c, terms, h, g, alpha, shift)
    mu_p = mu_pauli or mu[0]
    row["pauli"] = pauli_row(n, mu_p, swap, terms, h, g, checked=checked)
    row["pauli_capped"] = pauli_row(n, mu_p, swap, terms, h, g, cap=c["n"], checked=checked)
    for key in ("pauli", "pauli_capped"):
        r = row[key]
        row[f"factor_{key}"] = r["alpha"] * r["built_T"] / (alpha * row["reflected"]["built_T"])
    return row


def chains():
    out = {}
    for n in (4, 6, 8):
        terms, h, g = bt.hamiltonian(n)
        b = BITS[n]
        alpha = df.reflected_figures(h, g)[0]
        pa = math.fsum(abs(x) for _, x in terms)
        own = (be.mu_for(alpha, be.EPS_COEF / 2), be.mu_for(4 * alpha, be.EPS_COEF / 2))
        for label, mu in (("PR 382 coins", (12, 12)), ("model coins", own)):
            for swap in be.BUILDABLE:
                key = f"H{n}, {label} {mu}, {swap} swaps"
                # Pauli strings: 12 coin bits at PR 382's bits, their own budget's otherwise.
                mu_p = None if label == "PR 382 coins" else be.mu_for(pa, be.EPS_COEF)
                row = chain_row(n, mu, b, swap, terms, h, g, mu_p)
                out[key] = row
                print(f"{key}: {json.dumps(be.plain(row))}", flush=True)
    return out


def mid(n, b=None, own=True):
    """One larger chain: the improved reflected encoding and Pauli strings, built, counted and checked.

    With own, the coin bits are the model's, from the coefficient budget; otherwise 12 on each register.
    """
    t0 = time.time()
    h, g = df.hydrogen_chain(n)
    terms = df.pauli_strings(h, g)
    print(f"H{n}: {len(terms)} strings ({time.time() - t0:.0f} s)", flush=True)
    alpha, pa = df.reflected_figures(h, g)[0], math.fsum(abs(x) for _, x in terms)
    mu = (be.mu_for(alpha, be.EPS_COEF / 2), be.mu_for(4 * alpha, be.EPS_COEF / 2)) if own else (12, 12)
    out = chain_row(n, mu, b or BITS[n], "clean", terms, h, g, be.mu_for(pa, be.EPS_COEF) if own else None)
    out.update({"mu": mu, "bits": b or BITS[n]})
    out["strings"] = len(terms)
    out["peak_MB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    out["seconds"] = time.time() - t0
    print(f"H{n}: {json.dumps(be.plain(out))}", flush=True)
    return out


# --- FeMoco and H50, recosted ---

def recost(rec):
    """Rows of PR 383's comparison with the corrected model, from a saved record of `be_estimates.estimate`."""
    n, m, p = rec["orbitals"], rec["df"], rec["pauli"]
    rows = {}
    for b in sorted(int(x) for x in rec["rows"]):
        row = {"error_one": rec["rows"][str(b)]["error_one"], "old": {
            "reflected_T": rec["rows"][str(b)]["reflected"]["T"], "reflected_qubits": rec["rows"][str(b)]["reflected"]["qubits"],
            "pauli_capped_T": rec["rows"][str(b)]["pauli_capped"]["T"]}}
        for label, kw, swaps in (("built", {}, be.BUILDABLE), ("clean only", {}, ("clean",)),
                                 ("spin swaps, not checkable", {"spin": "swap"}, ("clean",))):
            r = be.reflected(n, m["factors"], m["alpha_reflected"], b, swaps=swaps, **kw)
            pc = be.unitary_plain([p["strings"]], 2 * n, p["alpha"], None, cap=r["qubits"], swaps=swaps)
            row[label] = {"reflected": r, "pauli_capped": pc,
                          "reflected_aT": m["alpha_reflected"] * r["T"], "pauli_aT": p["alpha"] * pc["T"],
                          "factor": p["alpha"] * pc["T"] / (m["alpha_reflected"] * r["T"])}
        rows[b] = row
    free = be.unitary_plain([p["strings"]], 2 * n, p["alpha"], None, swaps=be.BUILDABLE)
    caps = {}
    for cap in (4000, 6000):
        b = rec["primary_b"]["one"]
        r = be.reflected(n, m["factors"], m["alpha_reflected"], b, cap=cap)
        pc = be.unitary_plain([p["strings"]], 2 * n, p["alpha"], None, cap=cap, swaps=be.BUILDABLE)
        caps[cap] = None if r is None or pc is None else {
            "reflected_aT": m["alpha_reflected"] * r["T"], "pauli_aT": p["alpha"] * pc["T"],
            "factor": p["alpha"] * pc["T"] / (m["alpha_reflected"] * r["T"])}
    return {"primary_b": rec["primary_b"]["one"], "rows": rows, "pauli_uncapped": free,
            "pauli_uncapped_aT": p["alpha"] * free["T"], "fixed_caps": caps}


def femoco():
    saved = json.loads((HERE / "be_estimates_results.json").read_text())
    out = {}
    for name in ("femoco", "h50"):
        out[name] = recost(saved[name])
        primary = out[name]["primary_b"]
        for b in (primary, primary + 8):
            if b in out[name]["rows"]:
                r = out[name]["rows"][b]["built"]
                print(f"{name} b={b}: reflected T {r['reflected']['T']} on {r['reflected']['qubits']} qubits, "
                      f"alpha x T {r['reflected_aT']:.3g}; capped Pauli {r['pauli_aT']:.3g}; factor {r['factor']:.1f}",
                      flush=True)
    return out


def save(key, value):
    data = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    data[key] = be.plain(value)
    RESULTS.write_text(json.dumps(data, indent=1, sort_keys=True, default=float) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=("stages", "chains", "mid", "femoco"))
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--b", type=int)
    ap.add_argument("--coins", choices=("own", "12"), default="own")
    a = ap.parse_args()
    if a.part == "stages":
        save("stages", stages())
    elif a.part == "chains":
        save("chains", chains())
    elif a.part == "mid":
        save(f"H{a.n}, b {a.b or BITS[a.n]}, coins {a.coins}", mid(a.n, a.b, a.coins == "own"))
    else:
        save("femoco", femoco())
