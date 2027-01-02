"""Step-count and rounding-sensitivity diagnostic for task and family frontiers.

    uv run --frozen python research/step_sensitivity.py --check    # exit 1 if research/STEP_SENSITIVITY.md is stale
    uv run --frozen python research/step_sensitivity.py --write    # rewrite it, computing any bound it lacks
    uv run --frozen python research/step_sensitivity.py            # print the Markdown report
    uv run --frozen python research/step_sensitivity.py --json

The bounds at `steps - 1` take minutes each on the 100-qubit tasks, so they are kept in
`research/step_sensitivity_bounds.json`, each under the hashes of the entry's circuit and its task's file, with the
hash of `verify/certified.py` for them all. `--check` computes no bound: it reads the stored ones, and fails when
one it needs is missing or was computed on other inputs. `--write` computes those and stores them.

For every task and family in `suite/suite.json`, this script:
- collects `steps` and `expansion_order` (`order` header, the bound's commutator expansion order)
  from `submissions/*/circuit.txt` for product-formula entries (circuit-level submissions without a
  formula header are reported as having no machine-readable step count);
- evaluates the formula's certified commutator bound at `steps - 1` (`bound(r - 1) / epsilon`)
  directly with `verify/certified.py`, separating entries that are one rounding step from passing
  at `steps - 1` (e.g. near or below 1.0 epsilon) from entries far above epsilon at `steps - 1`;
- flags rounding-sensitive / cliff-dominated frontiers where either a frontier or best-general
  formula entry has `bound(r - 1) / epsilon <= 1.5` or the task is annotated with a known
  step-count cliff fieldnote.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "cli"))

import certified  # noqa: E402
import entry_figures  # noqa: E402
import frontier  # noqa: E402
import verify  # noqa: E402

# Flag a formula frontier as rounding-sensitive when one step is a material share of T-count
# (steps <= MAX_CLIFF_STEPS, i.e. >= 5%) AND its certified formula bound at (steps - 1) is
# within PREV_STEP_CLIFF_RATIO of epsilon.
MAX_CLIFF_STEPS = 20
PREV_STEP_CLIFF_RATIO = 1.5

# Curated step-count cliff annotations pointing to committed fieldnotes.
CLIFF_NOTES = {
    "molecular-evolution.beh2-stretched-10q-uncontrolled-t0.48-eps1e-3": (
        "one-step floor dominates the frontier",
        "fieldnotes/2026-12-26-beh2-10q-pilot.md",
    ),
    "molecular-evolution.lih-8q-controlled-t0.63-eps1e-3": (
        "one-step floor on controlled LiH",
        "fieldnotes/2026-12-24-baseline-headroom.md",
    ),
    "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3": (
        "one whole step is ~1/6 to 1/7 of total T-count",
        "fieldnotes/2026-12-25-family-fitted-splitting-pilot.md",
    ),
    "lattice-evolution.heisenberg-chain-t0.4-eps1e-3": (
        "whole-step counts decide rankings between 8q and 10q",
        "fieldnotes/2026-12-22-v02-size-scaling.md",
    ),
    "lattice-evolution.hubbard-chain-t0.97-eps1e-3": (
        "whole-step counts decide rankings between 8q and 10q",
        "fieldnotes/2026-12-22-v02-size-scaling.md",
    ),
}

DOC_PATH = ROOT / "research" / "STEP_SENSITIVITY.md"
BOUNDS_PATH = ROOT / "research" / "step_sensitivity_bounds.json"
RERUN = "uv run --frozen python research/step_sensitivity.py --write"

_STEPS_RE = re.compile(r"^steps\s+(\d+)\s*$", re.MULTILINE)
_ORDER_RE = re.compile(r"^order\s+(\d+)\s*$", re.MULTILINE)


def read_formula_meta(sub_dir: pathlib.Path) -> dict:
    """Return {'steps': int|None, 'expansion_order': int|None} from a submission's circuit.txt header."""
    p = sub_dir / "circuit.txt"
    if not p.is_file():
        return {"steps": None, "expansion_order": None}
    try:
        head = p.read_text(encoding="utf-8", errors="ignore")[:512]
    except OSError:
        return {"steps": None, "expansion_order": None}
    if not head.startswith("synthesis-formula") or head.startswith(certified.MAGIC_SEGMENTS):
        # A "synthesis-formula 3" entry has a step count per segment, not one to take a step off.
        return {"steps": None, "expansion_order": None}
    ms = _STEPS_RE.search(head)
    mo = _ORDER_RE.search(head)
    return {
        "steps": int(ms.group(1)) if ms else None,
        "expansion_order": int(mo.group(1)) if mo else None,
    }


def formula_bound_at_prev_step(formula, task: dict) -> float | None:
    """Certified formula error bound `(r - 1) * b_{r-1}` when `formula` is rescaled to `r - 1` steps.

    Returns `None` when `formula.steps <= 1`. Uses `verify/certified.py`'s exact `formula_bound`
    with the task's `patch_windows` and `hamiltonian_error(task, r - 1)`.
    """
    r = formula.steps
    if r <= 1:
        return None
    r_prev = r - 1
    scale = r / r_prev
    H_prev = {k: c / r_prev for k, c in certified.hamiltonian(task).items()}
    factors_prev = []
    for fac, placed in zip(formula.factors, formula.placements):
        B = {(x, z): c * scale for x, z, c, _ in fac}
        for b, sys_q, _ in placed:
            for k, c in certified.placed_strings(formula.blocks[b], sys_q):
                B[k] = c * scale
        factors_prev.append(B)
    work = certified._Work(task["max_work"])
    try:
        b_prev = certified.formula_bound(
            factors_prev,
            H_prev,
            formula.order,
            work,
            certified.hamiltonian_error(task, r_prev),
            certified.patch_windows(task),
        )
    except (OverflowError, certified.WorkCap):
        return None
    return r_prev * b_prev


def _sha256_file(path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _bound_inputs(root: pathlib.Path, sid: str) -> dict:
    """The hashes a stored bound at steps - 1 is valid for: the entry's circuit and its task's file."""
    circuit = root / "submissions" / sid / "circuit.txt"
    tid = certified.parse(circuit.read_text(encoding="utf-8"), str(circuit))["task_id"]
    return {"circuit_sha256": _sha256_file(circuit),
            "task_sha256": _sha256_file(ROOT / "suite" / "tasks" / f"{tid}.json")}


def load_bounds(path: pathlib.Path) -> dict:
    """{sid: {"circuit_sha256", "task_sha256", "prev_step_bound", "prev_step_bound_over_eps"}}, or {} when the file is
    missing or was written under another verify/certified.py."""
    if not path or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("certified_py_sha256") != _sha256_file(ROOT / "verify" / "certified.py"):
        return {}
    return data.get("bounds", {})


def dump_bounds(bounds: dict) -> str:
    return json.dumps({"certified_py_sha256": _sha256_file(ROOT / "verify" / "certified.py"), "bounds": bounds},
                      indent=1, sort_keys=True) + "\n"


class StaleBounds(Exception):
    """--check needs a bound at steps - 1 that is not stored for the current inputs."""


def _eval_prev_step_ratio(args: tuple[str, str]) -> tuple[str, float | None, float | None]:
    """Worker helper: return (sid, prev_step_bound, prev_step_bound / epsilon)."""
    sid, circuit_path = args
    p = pathlib.Path(circuit_path)
    parsed = certified.parse(p.read_text(encoding="utf-8"), str(p))
    formula = parsed["formula"]
    task, _ = verify.load_task(parsed["task_id"])
    bound = formula_bound_at_prev_step(formula, task)
    if bound is None:
        return sid, None, None
    return sid, bound, bound / task["epsilon"]


def _best_general_key(e: dict, is_family: bool):
    if is_family:
        return (
            sum(s["resources"][frontier.objectives(s["resources"])[0]] for s in e["sizes"] if s.get("scored", True)),
            e["submission_id"],
        )
    res = e["resources"]
    axes = frontier.objectives(res)
    return (res[axes[0]], res[axes[1]], e["submission_id"])


def analyze(
    root: pathlib.Path = ROOT,
    *,
    compute_bounds: bool = True,
    workers: int | None = None,
    cache_path: pathlib.Path | None = None,
    stored_only: bool = False,
) -> dict:
    """The report. Bounds at steps - 1 come from `cache_path` where stored for the current inputs; the others are
    computed and stored there, or with `stored_only` raise StaleBounds."""
    suite = verify.load_suite()
    family_ids = {f["id"] for f in suite.get("families", [])}
    targets = [t["id"] for t in suite["tasks"]] + sorted(family_ids)
    subs_dir = root / "submissions"
    dirs = sorted(d for d in subs_dir.iterdir() if d.is_dir()) if subs_dir.is_dir() else []
    figs = entry_figures.figures(dirs, suite, only=set(targets))

    by_target: dict[str, list[dict]] = {t: [] for t in targets}
    regimes: dict[str, str | None] = {}
    meta: dict[str, dict] = {}
    for e in figs.values():
        sid = e["submission_id"]
        env_p = subs_dir / sid / "submission.json"
        try:
            env = json.loads(env_p.read_text(encoding="utf-8"))
            regimes[sid] = env.get("training_regime")
        except (OSError, ValueError):
            regimes[sid] = None
        meta[sid] = read_formula_meta(subs_dir / sid)
        target = e["family_id"] if "sizes" in e else e["task_id"]
        if target in by_target:
            by_target[target].append(e)

    # First pass: determine frontier and best-general entries per target, collecting formula entries to bound.
    selected: dict[str, tuple[list[dict], dict | None]] = {}
    to_eval: dict[str, str] = {}
    for tid in targets:
        ents = by_target[tid]
        is_family = tid in family_ids
        fr = frontier.board_order(frontier.pareto_frontier(ents)) if ents else []
        general = [e for e in ents if regimes.get(e["submission_id"]) == "general"]
        best_gen = min(general, key=lambda e: _best_general_key(e, is_family)) if general else None
        selected[tid] = (fr, best_gen)
        if compute_bounds and not is_family:
            for e in fr + ([best_gen] if best_gen else []):
                sid = e["submission_id"]
                if sid not in to_eval and meta[sid]["steps"] is not None and meta[sid]["steps"] > 1:
                    to_eval[sid] = str(subs_dir / sid / "circuit.txt")

    cache = load_bounds(cache_path) if cache_path else {}
    prev_bounds: dict[str, tuple[float | None, float | None]] = {}
    used: dict[str, dict] = {}
    pending = []
    for sid, cpath in sorted(to_eval.items()):
        inputs = _bound_inputs(root, sid)
        hit = cache.get(sid)
        if hit and all(hit.get(k) == v for k, v in inputs.items()):
            prev_bounds[sid] = (hit["prev_step_bound"], hit["prev_step_bound_over_eps"])
            used[sid] = hit
        else:
            pending.append((sid, cpath))
    if pending and stored_only:
        raise StaleBounds(", ".join(sid for sid, _ in pending))

    def store(sid, b, ratio):
        prev_bounds[sid] = (b, ratio)
        used[sid] = {**_bound_inputs(root, sid), "prev_step_bound": b, "prev_step_bound_over_eps": ratio}
        if cache_path:  # after each bound, so that a stopped run keeps what it computed
            cache_path.write_text(dump_bounds({**cache, **used}), encoding="utf-8")

    if pending:
        n_workers = workers if workers is not None else min(len(pending), os.cpu_count() or 1)
        if n_workers <= 1:
            for item in pending:
                store(*_eval_prev_step_ratio(item))
        else:
            with concurrent.futures.ProcessPoolExecutor(max_workers=n_workers) as ex:
                futs = [ex.submit(_eval_prev_step_ratio, item) for item in pending]
                for fut in concurrent.futures.as_completed(futs):
                    sid, b, ratio = fut.result()
                    store(sid, b, ratio)
                    r_txt = f"{ratio:.3f}" if ratio is not None else "N/A"
                    print(f"[bound] {sid}: {r_txt} eps ({len(prev_bounds)}/{len(to_eval)})", file=sys.stderr, flush=True)
    if cache_path and compute_bounds and not stored_only:
        cache_path.write_text(dump_bounds(used), encoding="utf-8")  # only the bounds the report uses

    rows = []
    for tid in targets:
        ents = by_target[tid]
        is_family = tid in family_ids
        fr, best_gen = selected[tid]
        fr_ids = {e["submission_id"] for e in fr}

        def _row_entry(e):
            sid = e["submission_id"]
            m = meta[sid]
            t_count = None if is_family else e["resources"].get("t_count")
            per_step_t = (t_count / m["steps"]) if (t_count is not None and m["steps"]) else None
            pb, pb_ratio = prev_bounds.get(sid, (None, None))
            return {
                "submission_id": sid,
                "training_regime": regimes.get(sid),
                "baseline": bool(e.get("baseline")),
                "on_frontier": sid in fr_ids,
                "t_count": t_count,
                "steps": m["steps"],
                "expansion_order": m["expansion_order"],
                "t_per_step": round(per_step_t, 1) if per_step_t is not None else None,
                "prev_step_bound": pb,
                "prev_step_bound_over_eps": round(pb_ratio, 3) if pb_ratio is not None else None,
            }

        fr_rows = [_row_entry(e) for e in fr]
        gen_row = _row_entry(best_gen) if best_gen else None
        candidates = fr_rows + ([gen_row] if gen_row else [])
        cliff_ratios = [
            r["prev_step_bound_over_eps"]
            for r in candidates
            if r["steps"] is not None
            and r["steps"] <= MAX_CLIFF_STEPS
            and r["prev_step_bound_over_eps"] is not None
        ]
        all_ratios = [
            r["prev_step_bound_over_eps"]
            for r in candidates
            if r["prev_step_bound_over_eps"] is not None
        ]
        min_prev_ratio = min(cliff_ratios) if cliff_ratios else (min(all_ratios) if all_ratios else None)
        cliff_note = CLIFF_NOTES.get(tid)
        has_bound_cliff = bool(cliff_ratios and min(cliff_ratios) <= PREV_STEP_CLIFF_RATIO)
        flagged = bool(has_bound_cliff or cliff_note is not None)

        rows.append({
            "target_id": tid,
            "is_family": is_family,
            "entries": len(ents),
            "frontier": fr_rows,
            "best_general": gen_row,
            "min_prev_step_bound_over_eps": min_prev_ratio,
            "rounding_sensitive": flagged,
            "cliff_reason": cliff_note[0] if cliff_note else (
                f"formula bound at steps - 1 is {min(cliff_ratios):.2f}\u03b5"
                if has_bound_cliff else None
            ),
            "cliff_fieldnote": cliff_note[1] if cliff_note else None,
        })

    return {
        "suite_version": suite["version"],
        "max_cliff_steps": MAX_CLIFF_STEPS,
        "prev_step_cliff_ratio": PREV_STEP_CLIFF_RATIO,
        "targets": rows,
    }


def render_markdown(report: dict) -> str:
    max_steps = report.get("max_cliff_steps", MAX_CLIFF_STEPS)
    lines = [
        "# Step-count and rounding-sensitivity report",
        "",
        f"Generated from suite `{report['suite_version']}` by `research/step_sensitivity.py`.",
        f"Tasks and families are flagged as **rounding-sensitive** when a frontier or best-general formula entry has "
        f"`steps <= {max_steps}` (one whole step is at least 5% of T-count) and its certified formula bound at "
        f"`steps - 1` is within `{report['prev_step_cliff_ratio']:g}\u03b5` "
        "(meaning one rounding or modest improvement can drop a whole step), "
        "or when a committed fieldnote documents a step-count cliff on that task.",
        "",
        "Notes:",
        "- `Bound(r-1) / \u03b5` is the formula's certified commutator bound when rescaled to `steps - 1`, "
        "computed directly by `verify/certified.py` (excluding word/block error). Values below `1.00` mean "
        "the formula bound alone already passes at `steps - 1` (e.g. tightened by patch windows or limited by word error).",
        "- `Expansion order` is the commutator bound's expansion order from the formula header, not the product formula's order.",
        "- Circuit-level submissions do not carry a `steps` header in `circuit.txt`; those are shown as `\u2014`.",
        "",
        "## Flagged rounding-sensitive frontiers",
        "",
        "| Task / family | Frontier steps | Best general steps | Min Bound(r-1) / \u03b5 | Cliff note |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for t in report["targets"]:
        if not t["rounding_sensitive"]:
            continue
        fsteps = ", ".join(
            f"`{r['submission_id']}`: {r['steps'] if r['steps'] is not None else '\u2014'}"
            for r in t["frontier"]
        ) or "\u2014"
        gsteps = (
            f"`{t['best_general']['submission_id']}`: "
            f"{t['best_general']['steps'] if t['best_general']['steps'] is not None else '\u2014'}"
            if t["best_general"] else "\u2014"
        )
        mratio = f"{t['min_prev_step_bound_over_eps']:.2f}" if t["min_prev_step_bound_over_eps"] is not None else "\u2014"
        note = t["cliff_reason"] or ""
        if t["cliff_fieldnote"]:
            note += f" ([note]({t['cliff_fieldnote']}))"
        lines.append(f"| `{t['target_id']}` | {fsteps} | {gsteps} | {mratio} | {note} |")

    lines += [
        "",
        "## All formula-step entries on task and family frontiers",
        "",
        "| Task / family | Entry | Role | Steps | Expansion order | T-count | T / step | Bound(r-1) / \u03b5 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for t in report["targets"]:
        seen = set()
        for r in t["frontier"] + ([t["best_general"]] if t["best_general"] else []):
            if r["submission_id"] in seen or r["steps"] is None:
                continue
            seen.add(r["submission_id"])
            role = "frontier" if r["on_frontier"] else "best general"
            tc = f"{r['t_count']:,}" if r["t_count"] is not None else "\u2014"
            tps = f"{r['t_per_step']:,.1f}" if r["t_per_step"] is not None else "\u2014"
            ratio = f"{r['prev_step_bound_over_eps']:.2f}" if r["prev_step_bound_over_eps"] is not None else "\u2014"
            ord_s = str(r["expansion_order"]) if r["expansion_order"] is not None else "\u2014"
            lines.append(f"| `{t['target_id']}` | `{r['submission_id']}` | {role} | {r['steps']} | {ord_s} | {tc} | {tps} | {ratio} |")
    lines.append("")
    return "\n".join(lines)


def check(root: pathlib.Path = ROOT, doc: pathlib.Path = DOC_PATH, bounds: pathlib.Path = BOUNDS_PATH) -> tuple[int, str]:
    """(exit code, message) of --check: the document against the report from the stored bounds, computing none."""
    try:
        report = analyze(root, workers=1, cache_path=bounds, stored_only=True)
    except StaleBounds as e:
        return 1, (f"{bounds.name} lacks the bound at steps - 1 of {e}, for the current entry, task and "
                   f"verify/certified.py; run `{RERUN}` (it computes them: minutes each)")
    if not doc.is_file() or doc.read_text(encoding="utf-8") != render_markdown(report):
        return 1, f"{doc.name} is stale; run `{RERUN}`"
    return 0, f"ok: {doc.name} matches the board and the stored bounds"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=pathlib.Path, default=ROOT)
    ap.add_argument("--check", action="store_true", help=f"exit 1 if {DOC_PATH.name} is stale; computes no bound")
    ap.add_argument("--write", action="store_true", help=f"rewrite {DOC_PATH.name} and {BOUNDS_PATH.name}")
    ap.add_argument("--out", type=pathlib.Path, help="write Markdown report to this path")
    ap.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    ap.add_argument("--workers", type=int, default=None, help="parallel workers for bound evaluation")
    ap.add_argument("--cache", type=pathlib.Path, default=BOUNDS_PATH, help="the stored bounds at steps - 1")
    ap.add_argument("--no-bounds", action="store_true", help="skip certified bound evaluation at steps - 1")
    args = ap.parse_args(argv)

    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    if args.check:
        code, message = check(args.root, bounds=args.cache)
        print(message, file=sys.stderr if code else sys.stdout)
        return code
    if args.write:
        args.out = args.out or DOC_PATH
    report = analyze(args.root, compute_bounds=not args.no_bounds, workers=args.workers, cache_path=args.cache)
    if args.json:
        print(json.dumps(report, indent=1))
        return 0
    md = render_markdown(report)
    if args.out:
        args.out.write_text(md, encoding="utf-8")
        flagged = sum(1 for t in report["targets"] if t["rounding_sensitive"])
        print(f"wrote {args.out} ({len(report['targets'])} targets, {flagged} rounding-sensitive)")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
