"""Issue 381, step 3: a FeMoco-sized recipe, written, then expanded and counted by the trusted verifier.

Measures what the verifier spends on one FeMoco entry before any check: parsing the recipe, deriving
the 53 angles of each of the 63,072 labels from the declared bases, and building and counting the
circuit, streamed so that it is never held whole. The exact check itself is not run here.

The factorization is that of `be_estimates.py` (PR 383): the integrals of FeMoco in the active space of
Reiher et al. (Zenodo record 17066718, CC BY 4.0, not committed), double-factorized and truncated to
0.0005 Ha. Coin bits 17 (outer) and 19 (inner), 25 angle bits and 28 basis bits, clean swaps.

    python spikes/be_recipe_femoco.py PATH/FeMoCo_reiher_dense.fcidump --out DIR
"""

import argparse
import json
import pathlib
import resource
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
sys.path.insert(0, str(ROOT / "verify"))
import be_estimates as est  # noqa: E402
import be_recipe as br  # noqa: E402
import be_recipe_writer as bw  # noqa: E402
import block_encoding as be  # noqa: E402


def peak_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main(path, out, mu_out, mu_in, b, c, limit=None):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    log = {"instance": "FeMoco (Reiher et al.), 54 orbitals", "mu_out": mu_out, "mu_in": mu_in, "angle_bits": b,
           "basis_bits": c}

    def stage(name, t0):
        log[name + "_s"] = round(time.perf_counter() - t0, 1)
        log[name + "_peak_MB"] = round(peak_mb())
        print(json.dumps({name: log[name + "_s"], "peak_MB": log[name + "_peak_MB"]}), flush=True)

    t0 = time.perf_counter()
    h, g, const, n, electrons = est.read_fcidump(path)
    w, f, U, L, h1 = est.factors(h, g)
    keep, bound = est.truncate(w, f, L)
    keep = keep[np.argsort(-w[keep])]
    if limit:
        keep = keep[:limit]
    one = h1 + np.einsum("t,t,tpq->pq", w[keep], f[keep].sum(1), L[keep])
    e, U0 = np.linalg.eigh(one)
    fact = (e, U0, [(float(w[t]), f[t], U[t]) for t in keep])
    log.update(factors=len(keep), truncation_bound=bound)
    stage("factorize", t0)

    t0 = time.perf_counter()
    layout, data, alpha, f0, _ = bw.recipe(h, g, mu_out, mu_in, b, c, factorization=fact)
    text = br.dumps("block-encoding.femoco-reiher-test", bw.declaration(alpha, f0), layout, data)
    (out / "femoco-recipe.txt").write_text(text)
    log.update(alpha=alpha, f0=f0, recipe_bytes=len(text.encode()), cap_bytes=br.MAX_FILE_BYTES,
               lookups=layout["lookups"])
    stage("write", t0)

    t0 = time.perf_counter()
    lay, dat = br.read_data(br.parse(text), 2 * n)
    stage("parse", t0)
    t0 = time.perf_counter()
    angles = br.derived_angles(lay, dat)
    stage("derive_angles", t0)

    t0 = time.perf_counter()
    # The builder takes its registers before any operation, so pg is known from the layout alone.
    probe = br.Builder(lambda op: None)
    kt, ki = br.index_bits(lay["bases"], n)
    probe.take(kt + mu_out + ki + mu_in + 2 * n)
    pg = probe.take(b)
    fig = be.Figures(pg)
    roles = br.build(lay, dat, fig.add, angles)
    assert list(roles["pg"]) == pg
    res = fig.result(roles["n"])
    log.update(figures=res, alpha_x_t=alpha * res["t_per_use"])
    stage("build_and_count", t0)
    (out / "femoco-recipe-run.json").write_text(json.dumps(log, indent=1) + "\n")
    print(json.dumps(log), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("fcidump")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mu-out", type=int, default=17)
    ap.add_argument("--mu-in", type=int, default=19)
    ap.add_argument("--b", type=int, default=25)
    ap.add_argument("--c", type=int, default=28)
    ap.add_argument("--limit", type=int, default=None, help="keep only the largest factors, for a trial")
    a = ap.parse_args()
    main(a.fcidump, a.out, a.mu_out, a.mu_in, a.b, a.c, a.limit)
