"""Combine several calibrate_caps.py runs into the slowest figure per task.

Runner speed on the hosted image varies by up to about 45% between runs, so a
cap is set from the slowest of several runs. The calibrate-caps workflow runs
three calibrations side by side and this script reads their caps.json files.
For every task (and ancilla count) it keeps the smallest cap that fits the
budget and the largest time, and for every family the largest total. It uses
the standard library only, so the workflow's last job needs no environment.

    python calibration/slowest_caps.py run1/caps.json run2/caps.json ... \
        --out slowest.json --summary summary.md

It exits 1 when a draft cap does not fit in at least one run, or when no run
was read.
"""
import argparse
import json
import pathlib
import sys

# For each row field: how the runs combine into the slowest run's figure.
ROW_FIELDS = {
    "error_computation_worst_s": max, "per_monomial_gate_us": max, "per_dense_op_ms": max,
    "per_mixture_letter_us": max, "per_mixture_ms": max,
    "gate_cap_without_dense_cap": min, "dense_op_cap_with_draft_gate_cap": min,
    "draft_dense_op_cap_fits": all, "worst_case_s_at_draft_caps": max,
}
BOUND_FIELDS = {
    "seconds_at_draft_cap": max, "mixture_seconds_at_size_cap": max, "work_units_per_second": min,
    "work_cap_within_budget": min, "draft_work_cap_fits": all,
    "expansion_units_per_second": min, "patch_units_per_second": min, "patch_seconds_measured": max,
}


def _combine(groups, fields):
    out = []
    for rows in groups.values():
        merged = dict(rows[0])
        for field, pick in fields.items():
            values = [r[field] for r in rows if field in r]
            if values:
                merged[field] = pick(values)
        merged["runs"] = len(rows)
        out.append(merged)
    return out


def slowest(runs):
    """The slowest figure per task over a list of loaded caps.json documents."""
    rows, bounds, families = {}, {}, {}
    for run in runs:
        for r in run.get("rows", []):
            rows.setdefault((r["task"], r["ancillas"]), []).append(r)
        for r in run.get("bound_rows", []):
            bounds.setdefault(r["task"], []).append(r)
        for fid, total in (run.get("family_worst_case_s") or {}).items():
            families[fid] = max(families.get(fid, 0.0), total)
    return {
        "runs": len(runs),
        "runners": [run.get("runner") for run in runs],
        "pinned_runner": bool(runs) and all(run.get("pinned_runner") for run in runs),
        "budget_seconds": sorted({run.get("budget_seconds") for run in runs}, key=str),
        "family_budget_seconds": sorted({run.get("family_budget_seconds") for run in runs}, key=str),
        "bound_budget_seconds": sorted({run.get("bound_budget_seconds") for run in runs}, key=str),
        "family_worst_case_s": families,
        "bound_rows": _combine(bounds, BOUND_FIELDS),
        "rows": _combine(rows, ROW_FIELDS),
    }


def misfits(result):
    """The ids of tasks and families whose draft cap does not fit in the slowest run."""
    bad = [f"{r['task']} ({r['ancillas']} ancillas)" for r in result["rows"] if not r["draft_dense_op_cap_fits"]]
    bad += [r["task"] for r in result["bound_rows"] if not r["draft_work_cap_fits"]]
    budget = max((b for b in result["family_budget_seconds"] if isinstance(b, (int, float))), default=None)
    if budget is not None:
        bad += [fid for fid, total in result["family_worst_case_s"].items() if total > budget]
    return bad


def summary(result):
    """A Markdown table of the slowest run's caps, for the job summary."""
    lines = [f"### Slowest of {result['runs']} calibration runs (pinned ubuntu-24.04 runner)", ""]
    if not result["pinned_runner"]:
        lines += ["**At least one run was not on the pinned runner.**", ""]
    bad = misfits(result)
    if bad:
        lines += ["**Draft caps that do not fit in the slowest run: " + ", ".join(bad) + ".**", ""]
    if result["rows"]:
        lines += ["| Task | Ancillas | Runs | Gate cap alone | Dense-op cap with draft gate cap | Draft dense-op cap | Fits | Worst case (s) |",
                  "|---|---:|---:|---:|---:|---:|---|---:|"]
        lines += [f"| {r['task']} | {r['ancillas']} | {r['runs']} | {r['gate_cap_without_dense_cap']} | "
                  f"{r['dense_op_cap_with_draft_gate_cap']} | {r['draft_dense_op_cap']} | "
                  f"{'yes' if r['draft_dense_op_cap_fits'] else 'NO'} | {r['worst_case_s_at_draft_caps']} |"
                  for r in sorted(result["rows"], key=lambda r: (r["task"], r["ancillas"]))]
        lines.append("")
    if result["bound_rows"]:
        lines += ["| Task checked by a bound | Runs | Work cap within budget | Draft work cap | Fits | Seconds at draft cap |",
                  "|---|---:|---:|---:|---|---:|"]
        lines += [f"| {r['task']} | {r['runs']} | {r['work_cap_within_budget']} | {r['draft_work_cap']} | "
                  f"{'yes' if r['draft_work_cap_fits'] else 'NO'} | {r['seconds_at_draft_cap']} |"
                  for r in sorted(result["bound_rows"], key=lambda r: r["task"])]
        lines.append("")
    if result["family_worst_case_s"]:
        lines += ["| Family | Worst case for all members (s) |", "|---|---:|"]
        lines += [f"| {fid} | {total:.0f} |" for fid, total in sorted(result["family_worst_case_s"].items())]
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("caps", nargs="*", help="caps.json files written by calibrate_caps.py --out")
    ap.add_argument("--out", help="write the slowest figures as JSON")
    ap.add_argument("--summary", help="append a Markdown table to this file (the job summary)")
    args = ap.parse_args(argv)
    runs = []
    for path in args.caps:
        try:
            runs.append(json.loads(pathlib.Path(path).read_text()))
        except (OSError, ValueError) as exc:
            print(f"::warning::{path}: not read ({exc})", flush=True)
    result = slowest(runs)
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    text = summary(result)
    if args.summary:
        with open(args.summary, "a") as fh:
            fh.write(text)
    print(text, end="")
    if not runs:
        print("::error::no caps.json was read", flush=True)
        return 1
    for name in misfits(result):
        print(f"::error::{name}: a draft cap does not fit in the slowest of {len(runs)} runs", flush=True)
    return 1 if misfits(result) else 0


if __name__ == "__main__":
    sys.exit(main())
