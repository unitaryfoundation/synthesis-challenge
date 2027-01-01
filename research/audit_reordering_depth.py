"""Audit frontier moves that are weakly dominated under schedule-independent Pauli layers.

Usage:
    uv run --frozen python research/audit_reordering_depth.py [--json] [--check]

Submitted T-depth (or rotation depth) is counted in submitted gate order, with
no commutation or simplification. Receipts also report `pauli_layers`, the layer
count of mutually commuting rotations once every Clifford is pulled to the end.
This script replays each single-task board in merge order on both:

1. Submitted axes: (t_count, t_depth, ancillas) or (rotation_count, rotation_depth, ancillas)
2. Canonical-depth axes: (t_count, pauli_layers, ancillas) or (rotation_count, pauli_layers, ancillas)

It reports entries that were `board_advancing` under submitted depth but are
weakly dominated by an earlier entry under `pauli_layers`, as well as pairs that
match on (count, ancillas, pauli_layers) while differing in submitted depth.
Note: equal Pauli layers does not imply pure gate reordering—two circuits with
different CNOT/Clifford networks around the same rotations share the same Pauli
layers. Pure reorderings on disjoint qubits are already refused by the duplicate
check.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "verify") not in sys.path:
    sys.path.insert(0, str(ROOT / "verify"))

import frontier  # noqa: E402


def _sort_key(entry: dict):
    mi = entry.get("merge_index")
    return (not entry.get("baseline"), mi if mi is not None else -1, entry["id"])


def audit_task_entries(task_id: str, entries: list[dict]) -> dict:
    """Audit one task's entries for frontier moves dominated under Pauli layers.

    Returns a dict with:
      - `task_id`
      - `checked`: number of passed entries with numeric `pauli_layers`
      - `dominated_under_pauli_layers`: list of dicts for board-advancing
        non-baseline entries weakly dominated under (count, pauli_layers, ancillas)
      - `same_canonical_depth_pairs`: list of dicts where two entries share
        (count, ancillas, pauli_layers) and the later improves submitted depth
    """
    ordered = sorted(entries, key=_sort_key)
    earlier: list[tuple[dict, tuple[int, int, int], tuple[int, int, int]]] = []
    dominated = []
    same_canon_pairs = []
    checked = 0

    for e in ordered:
        r = e.get("receipt") or {}
        if not r.get("passed") or e.get("family_id"):
            continue
        res = r.get("resources") or {}
        pl = res.get("pauli_layers")
        if not (isinstance(pl, int) and not isinstance(pl, bool)):
            continue
        axes = frontier.objectives(res)
        if axes == frontier.BLOCK_AXES:
            continue
        count_key, depth_key, anc_key = axes
        sub_vec = (res[count_key], res[depth_key], res[anc_key])
        canon_vec = (res[count_key], pl, res[anc_key])
        checked += 1

        if e.get("board_advancing") and not e.get("baseline"):
            dom_by = [prev_e["id"] for prev_e, _, prev_c in earlier if frontier.weakly_dominates(prev_c, canon_vec)]
            if dom_by:
                dominated.append({
                    "submission_id": e["id"],
                    "level": e.get("level"),
                    "submitted": list(sub_vec),
                    "canonical": list(canon_vec),
                    "pauli_layers": pl,
                    "dominated_under_pauli_layers_by": dom_by,
                })
            for prev_e, prev_s, prev_c in earlier:
                if prev_c == canon_vec and sub_vec[1] < prev_s[1]:
                    same_canon_pairs.append({
                        "earlier_id": prev_e["id"],
                        "later_id": e["id"],
                        "count": sub_vec[0],
                        "ancillas": sub_vec[2],
                        "pauli_layers": pl,
                        "earlier_depth": prev_s[1],
                        "later_depth": sub_vec[1],
                    })

        earlier.append((e, sub_vec, canon_vec))

    return {
        "task_id": task_id,
        "checked": checked,
        "dominated_under_pauli_layers": dominated,
        "same_canonical_depth_pairs": same_canon_pairs,
    }


def audit_board(board: dict) -> dict:
    """Run the Pauli-layers depth audit across every single-task board."""
    tasks_report = []
    total_flagged = 0
    total_pairs = 0
    for tid, tb in sorted((board.get("tasks") or {}).items()):
        entries = list(tb.get("baselines") or []) + list(tb.get("submissions") or [])
        rep = audit_task_entries(tid, entries)
        if rep["checked"] > 0:
            tasks_report.append(rep)
            total_flagged += len(rep["dominated_under_pauli_layers"])
            total_pairs += len(rep["same_canonical_depth_pairs"])
    return {
        "tasks_checked": len(tasks_report),
        "total_dominated_under_pauli_layers": total_flagged,
        "total_same_canonical_depth_pairs": total_pairs,
        "tasks": tasks_report,
    }


def _load_board_from_repo(cache_dir: pathlib.Path | None = None) -> dict:
    if str(ROOT / "site") not in sys.path:
        sys.path.insert(0, str(ROOT / "site"))
    import site_data  # noqa: E402
    return site_data.load_board(cache_dir=cache_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit JSON report.")
    parser.add_argument("--check", action="store_true", help="Exit 1 if any move is dominated under Pauli layers.")
    parser.add_argument("--cache-dir", type=pathlib.Path, default=None, help="Optional board memo cache dir.")
    args = parser.parse_args(argv)

    board = _load_board_from_repo(cache_dir=args.cache_dir)
    report = audit_board(board)

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Checked {report['tasks_checked']} tasks with pauli_layers.")
        print(f"Frontier moves dominated under Pauli layers: {report['total_dominated_under_pauli_layers']}")
        print(f"Same-(count, ancillas, pauli_layers) submitted-depth pairs: {report['total_same_canonical_depth_pairs']}")
        for t in report["tasks"]:
            if t["dominated_under_pauli_layers"] or t["same_canonical_depth_pairs"]:
                print(f"\nTask: {t['task_id']}")
                for item in t["dominated_under_pauli_layers"]:
                    print(f"  [pauli-layers] {item['submission_id']} "
                          f"submitted={tuple(item['submitted'])} canonical={tuple(item['canonical'])} "
                          f"dominated_by={item['dominated_under_pauli_layers_by']}")
                for pair in t["same_canonical_depth_pairs"]:
                    print(f"  [same-pauli-layers] {pair['earlier_id']} -> {pair['later_id']} "
                          f"depth {pair['earlier_depth']} -> {pair['later_depth']} "
                          f"(pauli_layers={pair['pauli_layers']})")

    if args.check and report["total_dominated_under_pauli_layers"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
