"""Smoke-render added PR receipts through entry_page and site exports.

Reads receipt JSON files produced by verify/verify_changed.py (--out-dir) and
the matching submission envelopes from --submissions, builds a minimal board,
and asserts that site_pages.entry_page and site_exports render every entry
without raising.
"""

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "verify"))

import site_data  # noqa: E402
import site_exports  # noqa: E402
import site_pages  # noqa: E402
import verify  # noqa: E402


def smoke_render_receipts(receipts_dir, submissions_dir):
    receipts_dir = pathlib.Path(receipts_dir)
    submissions_dir = pathlib.Path(submissions_dir)
    if not receipts_dir.is_dir():
        print("no receipts directory; nothing to smoke-render")
        return 0
    files = sorted(receipts_dir.glob("*.json"))
    if not files:
        print("no added-entry receipts; nothing to smoke-render")
        return 0

    suite = verify.load_suite()
    tasks_by_id = {t["id"]: t for t in suite.get("tasks", [])}
    families_by_id = {f["id"]: f for f in suite.get("families", [])}
    entries = {}
    tasks = {}
    families = {}

    for path in files:
        sid = path.stem
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(receipt, dict) or not receipt.get("passed"):
            continue
        env_path = submissions_dir / sid / verify.ENVELOPE_FILE
        env = json.loads(env_path.read_text(encoding="utf-8")) if env_path.is_file() else {}
        tid = receipt.get("task_id")
        fid = receipt.get("family_id")
        ent = {
            "id": sid,
            "merge_index": len(entries),
            "task_id": tid,
            "family_id": fid,
            "baseline": bool(env.get("baseline")),
            "receipt": receipt,
            "envelope": env,
            "badges": site_data.compute_badges(receipt),
            "level": "valid",
            "board_advancing": False,
            "significance": None,
            "note_html": None,
            "note_path": None,
            "recipe_path": None,
        }
        entries[sid] = ent
        if tid and tid in tasks_by_id:
            if tid not in tasks:
                full_task, _ = verify.load_task(tid)
                tasks[tid] = {
                    "id": tid,
                    "task": full_task,
                    "meta": tasks_by_id[tid],
                    "baselines": [],
                    "submissions": [],
                    "frontier": [],
                    "general_frontier": [],
                    "cells": {},
                    "significance_frontier": [],
                }
            tasks[tid]["submissions"].append(ent)
        elif fid and fid in families_by_id:
            if fid not in families:
                families[fid] = {
                    "id": fid,
                    "family": {
                        **families_by_id[fid],
                        "members": [
                            {**m, "task": verify.load_task(m["task_id"])[0]}
                            for m in families_by_id[fid].get("members", [])
                        ],
                    },
                    "baselines": [],
                    "submissions": [],
                    "frontier": [],
                    "general_frontier": [],
                    "cells": {},
                    "significance_frontier": [],
                }
            families[fid]["submissions"].append(ent)

    if not entries:
        print("no passing added-entry receipts to smoke-render")
        return 0

    board = {
        "suite": suite,
        "tasks": tasks,
        "families": families,
        "entries": entries,
        "contributors": [],
        "fieldnotes": [],
        "merged_order": list(entries),
        "data_release": {"releases": {}, "assets": 0, "bytes": 0},
    }
    for sid in entries:
        html = site_pages.entry_page(board, sid)
        if "<html" not in html.lower() or sid not in html:
            raise RuntimeError(f"entry_page({sid!r}) did not render expected HTML")
    for tid in tasks:
        site_pages.task_page(board, tid)
    for fid in families:
        site_pages.family_page(board, fid)
    lb_json = json.loads(site_exports.leaderboard_json(board))
    if len(lb_json["entries"]) < len(entries):
        raise RuntimeError("leaderboard_json omitted an added entry")
    lb_csv = site_exports.leaderboard_csv(board)
    if "submission_id" not in lb_csv:
        raise RuntimeError("leaderboard_csv missing submission_id header")
    site_exports.stats_json(board)
    print(f"ok: smoke-rendered {len(entries)} added entr{'y' if len(entries) == 1 else 'ies'}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--receipts", required=True, help="directory of receipt JSON files from verify_changed.py")
    ap.add_argument("--submissions", required=True, help="directory containing <id>/submission.json")
    args = ap.parse_args(argv)
    return smoke_render_receipts(args.receipts, args.submissions)


if __name__ == "__main__":
    sys.exit(main())
