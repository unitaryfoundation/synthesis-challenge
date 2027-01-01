"""Baselines of the arithmetic track (issue 462): the published constructions of the #518 pilot, rebuilt from recipes.

Each baseline is one circuit built by a builder of the pilots under spikes/ with the settings its recipe records:

- `lookup`: QROM lookup of the whole table (Babbush et al., arXiv:1805.03662) with SelectSwap (Low, Kliuchnikov and
  Schaeffer, arXiv:1812.00954), `shift_pilot.build_lookup`.
- `sanders`: degree-1 piecewise-linear interpolation, unmasked, no joint search, no SelectSwap (Sanders et al.,
  arXiv:2007.07391), `arcsin_pilot.build`.
- `haner`: degree-2 piecewise polynomial, unmasked, no joint search, no SelectSwap (Haener, Roetteler and Svore,
  arXiv:1805.12445), `arcsin_pilot.build`.
- `ahammad-shift`: shift-and-add slopes of 2 to 4 digits (Ahammad et al., arXiv:2612.14542), `shift_pilot.build_shift`.
- `ahammad-mult`: piecewise-linear with a SelectSwap coefficient lookup and a local coefficient search (Ahammad et
  al., arXiv:2612.14542), `arcsin_pilot.build`.
- `combined`: the earlier pilots' combined builder (masked multiplier, joint coefficient search, SelectSwap):
  published parts, put together by the pilots, `arcsin_pilot.build`.
- `mod-mul-shift-add` and `mod-mul-windowed`: out-of-place a x mod N by controlled modular constant additions, or by
  windowed lookup-and-add (Gidney, arXiv:1905.07682), on Gidney's adder (arXiv:1709.06648),
  `arith_reopen_pilot.build_mod_mul_*`.

The set pinned for each function task is chosen by `select` from every circuit the grid of #518's
`run_task_baselines` builds (`spikes/arith_reopen_pilot.py`), so that no circuit of that grid would be a significant
record against the baselines under the track's eps-dominance rule (`significant`). The builders are the spikes' and untrusted: the verifier checks what they build. Their fits use numpy's
polyfit, so a recipe records the numpy it was built with and is rebuilt only under that version.

    python baselines/arith_baselines.py sweep TASK_ID OUT.json     # the grid, with each point's recipe
    python baselines/arith_baselines.py write SWEEP.json ...       # select and write submissions/<id>/
    python baselines/arith_baselines.py --rebuild [ID ...]
"""

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
from fractions import Fraction
from importlib.metadata import version

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _d in ("verify", "spikes"):
    sys.path.insert(0, str(ROOT / _d))
import arithmetic  # noqa: E402
import verify  # noqa: E402

SCRIPT = "baselines/arith_baselines.py"
BAR = Fraction(1, 20)
MAX_CIRCUIT_BYTES = 2_000_000  # the git cap on one file

# The pilot's name for each function task, and its output width.
FUNCTION = {"rsqrt": "rsqrt", "arcsin": "asin"}

# method: (name on the board, references, tags)
METHODS = {
    "lookup": ("QROM lookup of the whole table with SelectSwap (Babbush et al.; Low, Kliuchnikov and Schaeffer)",
               ["arXiv:1805.03662", "arXiv:1812.00954"], ["qrom-lookup"]),
    "sanders": ("Sanders et al.: degree-1 piecewise linear, unmasked, no SelectSwap",
                ["arXiv:2007.07391"], ["qrom-lookup"]),
    "haner": ("Haener, Roetteler and Svore: degree-2 piecewise polynomial, unmasked, no SelectSwap",
              ["arXiv:1805.12445"], ["qrom-lookup"]),
    "ahammad-shift": ("Ahammad et al.: shift-and-add slopes", ["arXiv:2612.14542", "arXiv:1812.00954"],
                      ["qrom-lookup"]),
    "ahammad-mult": ("Ahammad et al.: piecewise linear, SelectSwap coefficients, local coefficient search",
                     ["arXiv:2612.14542", "arXiv:1812.00954"], ["qrom-lookup"]),
    "ahammad-shift-searched": ("Ahammad et al.: shift-and-add slopes, digit palette searched by the earlier pilot",
                               ["arXiv:2612.14542", "arXiv:1812.00954"], ["qrom-lookup", "search"]),
    "combined": ("combined pilot builder: masked multiplier, joint coefficient search, SelectSwap",
                 ["arXiv:2007.07391", "arXiv:2612.14542", "arXiv:1812.00954"], ["qrom-lookup"]),
    "mod-mul-shift-add": ("double-and-add by controlled modular constant additions (Gidney adders)",
                          ["arXiv:1709.06648"], ["qrom-lookup"]),
    "mod-mul-windowed": ("Gidney windowed arithmetic: windowed lookup-and-add",
                         ["arXiv:1905.07682", "arXiv:1709.06648"], ["qrom-lookup"]),
}


# ----------------------------------------------------------------------------------------------------------------
# Building from a recipe


def _pilots():
    import arcsin_pilot
    import arith_reopen_pilot
    import shift_pilot
    return arcsin_pilot, shift_pilot, arith_reopen_pilot


def build_circuit(task, rec):
    """The pilot circuit (an arith_pilot.Circuit) a recipe describes, for `task`."""
    pilot, sp, rp = _pilots()
    spec = task["spec"]
    kw = dict(rec["kwargs"])
    if rec["builder"] == "mod_mul_shift_add":
        return rp.build_mod_mul_shift_add(spec["input_bits"], spec["multiplier"], spec["modulus"])
    if rec["builder"] == "mod_mul_windowed":
        return rp.build_mod_mul_windowed_clean(spec["input_bits"], spec["multiplier"], spec["modulus"], **kw)
    name = FUNCTION[spec["function"]]
    if spec["input_bits"] != pilot.K:
        raise ValueError(f"{task['id']}: the pilots' builders take {pilot.K} input bits")
    pilot.set_width(spec["output_bits"])
    if rec["builder"] == "lookup":
        return sp.build_lookup(name, **kw)
    if rec["builder"] == "shift":
        return sp.build_shift(name, *rec["args"], **kw)
    if rec["builder"] == "shift-flags":  # a digit palette searched by spikes/shift_pilot.py, recorded as its flags
        guard, b, digits, flags = rec["args"]
        flags = tuple(tuple(f) for f in flags)
        return sp.build_shift(name, guard, b, digits, got=sp.co_plan(name, guard, b, digits, flags), **kw)
    if rec["builder"] == "poly":
        return pilot.build(name, *rec["args"], **kw)
    raise ValueError(f"unknown builder {rec['builder']!r}")


def circuit_text(task, rec):
    c = build_circuit(task, rec)
    if c is None:
        raise ValueError(f"{task['id']}: the recipe {rec} builds no circuit")
    return arithmetic.format_circuit(task["id"], c.n, c.inp, c.out, [tuple(op) for op in c.ops])


def reproduces(task, rec, committed):
    """'reproduced' if the recipe rebuilds the committed circuit byte for byte, else None."""
    return "reproduced" if circuit_text(task, rec) == committed else None


def rebuild(ids=None):
    bad = []
    for d in sorted((ROOT / "submissions").glob("baseline-arith-*")):
        if ids and d.name not in ids:
            continue
        env = json.loads((d / verify.ENVELOPE_FILE).read_text())
        rec = env["recipe"]
        if rec.get("numpy") != version("numpy"):  # recorded at creation; the entry is immutable, the rebuild decides
            print(f"{d.name}: recorded with numpy {rec.get('numpy')!r}, rebuilding with {version('numpy')}", flush=True)
        task, _ = verify.load_task(env["task_ids"][0].partition("@")[0])
        got = reproduces(task, rec, (d / verify.CIRCUIT_FILE).read_text())
        print(f"{d.name}: {got or 'DIFFERS'}", flush=True)
        bad += [] if got else [d.name]
    return bad


# ----------------------------------------------------------------------------------------------------------------
# The grid of #518 and the selection


def _recipe(builder, method, args=(), **kwargs):
    return {"script": SCRIPT, "check": "arithmetic", "method": method, "builder": builder, "args": list(args),
            "kwargs": kwargs, "numpy": version("numpy")}


def recipe_of(key, params, name, bits):
    """The recipe of one point of `run_task_baselines` (spikes/arith_reopen_pilot.py), from its grid key and the
    parameters it records; the fixed settings are those that function passes."""
    p = params
    if key == "lookup_qrom":
        return _recipe("lookup", "lookup", share=p["share"], keep_lookup=p["keep"], fan=16, lanes=8)
    if key in ("sanders_2020", "haner_2018"):
        return _recipe("poly", "sanders" if key == "sanders_2020" else "haner",
                       (1 if key == "sanders_2020" else 2, p["F"], p["g"], p["b"]),
                       mask=False, joint=False, cap=0, share=0, mult=p["mult"], keep_lookup=p["kl"],
                       keep_arith=p["ka"], fan=1)
    if key in ("ahammad_shift_2d", "ahammad_shift_4d"):
        pal = p["pal"] if key == "ahammad_shift_2d" else bits == 10
        return _recipe("shift", "ahammad-shift", (p["g"], p["b"], p["digits"]), palette=pal, share=p["share"],
                       keep_lookup=p["kl"], keep_terms=p["kt"], fold=p["fold"], fan=16, lanes=8, spread=1)
    if key == "ahammad_mult":
        return _recipe("poly", "ahammad-mult", (1, p["F"], p["g"], p["b"]), mask=False, joint=True, cap=0,
                       share=p["share"], mult=p["mult"], keep_lookup=p["kl"], keep_arith=p["ka"], fan=16, lanes=8)
    if key == "combined_super":
        return _recipe("poly", "combined", (1, p["F"], p["g"], p["b"]), mask=True, joint=True,
                       cap=1 if name == "asin" else 0, share=p["share"], mult=p["mult"], keep_lookup=p["kl"],
                       keep_arith=p["ka"], fan=16, lanes=8)
    raise ValueError(key)


def poly_method(d, kw):
    """The paper a piecewise-polynomial build follows, by the flags #518 tells them apart by."""
    plain = not kw.get("mask") and not kw.get("joint") and not kw.get("share") and kw.get("fan", 1) <= 1
    if plain:
        return "sanders" if d == 1 else "haner"
    if d == 1 and kw.get("joint") and not kw.get("mask"):
        return "ahammad-mult"
    return "combined"


def headlines(name, bits):
    """The recipes of the circuits the earlier pilots print (HEADLINES of spikes/arcsin_pilot.py and
    spikes/shift_pilot.py) at this function and output width: re-running those must not take a record either."""
    pilot, sp, _ = _pilots()
    out = []
    if bits == pilot.K:  # arcsin_pilot's are at 16 output bits
        for n, opts, _ in pilot.HEADLINES:
            if n == name:
                o = dict(opts)
                args = [o.pop(k) for k in ("d", "F", "guard", "b")]
                out.append({**_recipe("poly", poly_method(args[0], o), args, **o),
                            "source": "spikes/arcsin_pilot.py HEADLINES"})
    first = len(out)
    for n, b, design, setting, opts, _ in sp.HEADLINES:
        if n != name or b != bits:
            continue
        if design == "lookup":
            out.append(_recipe("lookup", "lookup", **opts))
        elif design == "shift":
            out.append(_recipe("shift", "ahammad-shift", setting[:3], palette=setting[3], **opts))
        elif design in ("reduced", "codesign"):
            *head, flags = setting
            out.append(_recipe("shift-flags", "ahammad-shift-searched", [*head, [list(f) for f in flags]], **opts))
        else:  # mult: (d, F, guard, b, mask, joint, cap)
            d, F, guard, bb, mask, joint, cap = setting
            o = dict(mask=mask, joint=joint, cap=cap, **opts)
            out.append(_recipe("poly", poly_method(d, o), [d, F, guard, bb], **o))
    for rec in out[first:]:
        rec["source"] = "spikes/shift_pilot.py HEADLINES"
    return out


def sweep(task_id):
    """[(figures, recipe)] for every circuit #518's grid builds for a function task, or its four mod-mul circuits."""
    task, _ = verify.load_task(task_id)
    spec = task["spec"]
    if spec["function"] == "mod_mul":
        recs = [_recipe("mod_mul_shift_add", "mod-mul-shift-add")]
        recs += [_recipe("mod_mul_windowed", "mod-mul-windowed", w=w) for w in (2, 3, 4)]
        return [(list(figures_of(task, r)), {**r, "source": "spikes/arith_reopen_pilot.py run_modular_pilot"})
                for r in recs]
    _, _, rp = _pilots()
    name, bits = FUNCTION[spec["function"]], spec["output_bits"]
    results = rp.run_task_baselines(name, bits, verbose=False)
    pts = [(list(m), {**recipe_of(key, params, name, bits), "source": "spikes/arith_reopen_pilot.py run_task_baselines"})
           for key, got in results.items() for m, params in got]
    for rec in headlines(name, bits):
        pts.append((list(figures_of(task, rec)), rec))
    return pts


def figures_of(task, rec):
    c = build_circuit(task, rec)
    spec = task["spec"]
    return arithmetic.figures(c.n, c.ops, spec["input_bits"], spec["output_bits"])


def covers(b, p, bar=BAR):
    """`b` is within the bar of `p` on all three axes, so `p` filed against `b` is not significant."""
    return all(Fraction(x) <= (1 + bar) * y for x, y in zip(b, p))


def significant(p, chosen, bar=BAR):
    """Whether `p` filed against the points `chosen` would be a significant record under eps-dominance
    (verify/frontier.py, significance_verdict): no point within the bar of it on all three axes, and at or under
    some point on all three axes and at least the bar under it on one."""
    if any(covers(c, p, bar) for c in chosen):
        return False
    return any(all(x <= y for x, y in zip(p, c)) and any(Fraction(x) <= (1 - bar) * y and x < y
                                                         for x, y in zip(p, c)) for c in chosen)


def select(points, task):
    """A small set of the points against which none of them is a significant record (`significant`).

    Points past the task's ancilla cap are left out: they could not be filed. Each method keeps its point with the
    fewest ANDs (then the lowest depth), so every paper has a baseline; the rest are added greedily from the Pareto
    frontier of all the points, each time the one that leaves the fewest significant points. The whole frontier
    leaves none (every point is on it or dominated by a point of it), so this ends.
    """
    fits = [(tuple(m), r) for m, r in points if m[2] <= task["max_ancillas"]]
    uniq = {}
    for m, r in fits:
        uniq.setdefault((m, r["method"]), r)
    pool = sorted(uniq.items())
    figs = sorted({m for (m, _), _ in pool})
    front = [kv for kv in pool if not any(all(x <= y for x, y in zip(o, kv[0][0])) and o != kv[0][0] for o in figs)]
    chosen = {}
    for (m, method), r in pool:
        if method not in {k[1] for k in chosen}:
            chosen[(m, method)] = r

    def left(extra=()):
        pts = [k[0] for k in chosen] + list(extra)
        return [p for p in figs if significant(p, pts)]

    todo = left()
    while todo:
        best = min((kv for kv in front if kv[0] not in chosen), key=lambda kv: (len(left([kv[0][0]])), kv[0]))
        chosen[best[0]] = best[1]
        todo = left()
    return sorted(chosen.items())


def _slug(task_id):
    return task_id.split(".", 1)[1]


def write(sweeps, suite_version, revision):
    """Write the selected baselines of each sweep file into submissions/; returns their ids."""
    ids = []
    for path in sweeps:
        got = json.loads(pathlib.Path(path).read_text())
        task, _ = verify.load_task(got["task_id"])
        texts, too_big = {}, set()
        while True:  # a circuit past the git cap is left out, and the selection made again without it
            sel = select([(m, r) for m, r in got["points"] if (tuple(m), r["method"]) not in too_big], task)
            for key, rec in sel:
                if key not in texts:
                    texts[key] = circuit_text(task, rec)
            big = {key for key, _ in sel if len(texts[key].encode()) > MAX_CIRCUIT_BYTES}
            if not big:
                break
            for key in big:
                print(f"{task['id']}: {key} is {len(texts[key].encode())} bytes, past the git cap: left out")
            too_big |= big
        chosen = [k[0] for k, _ in sel]
        left = sorted({tuple(m) for m, _ in got["points"] if significant(tuple(m), chosen)})
        if left:
            raise SystemExit(f"{task['id']}: {left} would be significant against the baselines")
        counts = {}
        for (m, method), rec in sel:
            counts[method] = counts.get(method, 0) + 1
        seen = {}
        for (m, method), rec in sel:
            seen[method] = seen.get(method, 0) + 1
            if rec["builder"] == "mod_mul_windowed":
                suffix = f"win{rec['kwargs']['w']}"
            else:
                suffix = method.removeprefix("mod-mul-") + (f"-{seen[method]}" if counts[method] > 1 else "")
            sid = f"baseline-arith-{_slug(task['id'])}-{suffix}"
            text = texts[(m, method)]
            got_fig = arithmetic.figures(*_fig_args(text, task))
            if list(got_fig) != list(m):
                raise SystemExit(f"{sid}: rebuilt figures {got_fig} differ from the sweep's {m}")
            data = text.encode()
            name, refs, tags = METHODS[method]
            env = {
                "schema_version": "0.1.0",
                "challenge_id": "ft.block-synthesis",
                "challenge_version": suite_version,
                "track_id": "arithmetic",
                "task_ids": [f"{task['id']}@{suite_version}"],
                "submission_id": sid,
                "authors": ["@MathysRennela"],
                "baseline": True,
                "method": {"name": f"{name} ({_settings(rec)})", "tags": tags},
                "artifact": {"kind": "synthesis-circuit", "path": "circuit.txt",
                             "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)},
                "provenance": {"source_repository": "https://github.com/unitaryfoundation/synthesis-challenge",
                               "source_revision": revision, "references": refs},
                # A searched digit palette was chosen against this task's function; a grid setting of a published
                # construction sets only its accuracy and size.
                "training_regime": "instance_specific" if method == "ahammad-shift-searched" else "general",
                "recipe": rec,
            }
            out = ROOT / "submissions" / sid
            out.mkdir(parents=True, exist_ok=True)
            (out / verify.CIRCUIT_FILE).write_bytes(data)
            (out / verify.ENVELOPE_FILE).write_text(json.dumps(env, indent=1, ensure_ascii=False) + "\n")
            print(f"{sid}: {tuple(m)}, {len(data)} bytes", flush=True)
            ids.append(sid)
    return ids


def _fig_args(text, task):
    p = arithmetic.parse(text)
    return p["n_qubits"], p["ops"], task["spec"]["input_bits"], task["spec"]["output_bits"]


def _settings(rec):
    args = {"poly": ("degree", "F", "guard", "b"), "shift": ("guard", "b", "digits"),
            "shift-flags": ("guard", "b", "digits")}.get(rec["builder"], ())
    parts = [f"{k}={v}" for k, v in zip(args, rec["args"])]
    parts += [f"{k}={v}" for k, v in rec["kwargs"].items()]
    return ", ".join(parts) if parts else "as built"


def main():
    ps = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ps.add_argument("--rebuild", nargs="*", metavar="ID")
    sub = ps.add_subparsers(dest="cmd")
    s = sub.add_parser("sweep")
    s.add_argument("task_id")
    s.add_argument("out")
    w = sub.add_parser("write")
    w.add_argument("sweeps", nargs="+")
    w.add_argument("--suite-version", required=True)
    a = ps.parse_args()
    if a.rebuild is not None:
        bad = rebuild(a.rebuild or None)
        raise SystemExit(1 if bad else 0)
    if a.cmd == "sweep":
        pts = sweep(a.task_id)
        pathlib.Path(a.out).write_text(json.dumps({"task_id": a.task_id, "points": pts}, indent=1) + "\n")
        print(f"{len(pts)} points -> {a.out}")
    elif a.cmd == "write":
        rev = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT,
                             check=True).stdout.strip()
        write(a.sweeps, a.suite_version, rev)
    else:
        ps.print_help()


if __name__ == "__main__":
    main()
