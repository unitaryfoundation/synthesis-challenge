"""Generate or check the bound-tightness calibration summary for every bound-checked task (#523).

Usage:
    uv run --frozen python calibration/bound_tightness.py --write
    uv run --frozen python calibration/bound_tightness.py --check
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUITE_PATH = ROOT / "suite" / "suite.json"
OUT_PATH = ROOT / "calibration" / "bound_tightness.json"

sys.path.insert(0, str(ROOT / "baselines"))
import baselines  # noqa: E402

DEFAULT_EXPANSION = baselines.CERTIFIED_EXPANSION
EXPANSION_BY_MODEL = baselines.CERTIFIED_EXPANSION_BY_MODEL

# Documented exact-vs-bound ratios at matched small instances from committed fieldnotes.
# Tasks without a matched exact measurement are explicitly marked unknown.
KNOWN_RATIOS = {
    "heisenberg_grid": {
        "exact_vs_bound_ratio": "132-512x",
        "reference_note": "fieldnotes/2026-12-26-heisenberg-6x6-pilot.md",
        "ratio_source_date": "2026-12-26",
    },
    "heisenberg_chain": {
        "exact_vs_bound_ratio": "5.7-20x (12q, width-8 windows)",
        "reference_note": "fieldnotes/2026-12-24-patch-norm-bound-pilot.md",
        "ratio_source_date": "2026-12-24",
    },
    "hubbard_chain": {
        "exact_vs_bound_ratio": "10-29x (12q, width-8 windows)",
        "reference_note": "fieldnotes/2026-12-24-patch-norm-bound-pilot.md",
        "ratio_source_date": "2026-12-24",
    },
    "tfim_grid": {
        "exact_vs_bound_ratio": "33-131x (3x4, no windows)",
        "reference_note": "fieldnotes/2026-12-24-patch-norm-bound-pilot.md",
        "ratio_source_date": "2026-12-24",
    },
}


def build_report(suite=None):
    if suite is None:
        suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    tasks = []
    for t in suite["tasks"]:
        if t.get("check") != "bound":
            continue
        model = t.get("model")
        order = baselines.certified_expansion(t)
        known = KNOWN_RATIOS.get(model)
        ratio = known["exact_vs_bound_ratio"] if known else None
        tasks.append({
            "task_id": t["id"],
            "model": model,
            "patch_windows": t.get("patch_windows"),
            "max_work": t.get("max_work"),
            "max_terms": t.get("max_terms"),
            "max_expansion_order": order,
            "cap_limits_expansion": order < DEFAULT_EXPANSION,
            "exact_vs_bound_ratio": ratio,
            "ratio_status": "calibrated" if ratio else "unknown",
            "reference_note": known["reference_note"] if known else None,
            "ratio_source_date": known["ratio_source_date"] if known else None,
        })
    return {
        "default_expansion_order": DEFAULT_EXPANSION,
        "tasks": tasks,
    }


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = ap.parse_args()
    report = build_report()
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.write:
        OUT_PATH.write_text(text, encoding="utf-8")
        print(f"Wrote {len(report['tasks'])} bound-checked tasks -> {OUT_PATH.relative_to(ROOT)}")
        return 0
    if not OUT_PATH.is_file():
        print(f"Missing {OUT_PATH.relative_to(ROOT)}; run with --write", file=sys.stderr)
        return 1
    current = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    if current != report:
        print(f"{OUT_PATH.relative_to(ROOT)} is out of date; run with --write", file=sys.stderr)
        return 1
    print(f"ok: {len(report['tasks'])} bound-checked tasks match {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
