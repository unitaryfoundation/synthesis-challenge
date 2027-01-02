"""Machine-readable exports: leaderboard JSON and CSV, the ledger, stats, feed, sitemap, robots and llms.txt."""

import csv
from datetime import datetime, timezone
from email.utils import format_datetime
import io
import json
from xml.sax.saxutils import escape

import site_block
from site_data import data_release, declared_source, frontier, source_status
from site_ledger import LEDGER_FIELDS, comparison_text, figures_text, ledger_records
from site_pages import board_health, cap_pressure_report, family_title, leaders, task_title
from site_render import REPO_ROOT, SITE_NAME, SITE_URL

AXES = ("t_count", "t_depth", "ancillas", "cnot_count", "clifford_count", "total_gates",
        "two_qubit_count", "two_qubit_depth", "pauli_layers")
ARITH_AXES = ("and_count", "and_depth")


def _error_target(err):
    if not isinstance(err, dict):
        return None
    for key in ("epsilon_target", "delta_target", "tolerance"):
        val = err.get(key)
        if val is not None:
            return val
    return None


def _error_kind(err):
    if not isinstance(err, dict) or not err:
        return None
    if err.get("tolerance") is not None:
        return "output_units"
    if err.get("averaged_channel"):
        return "half_diamond_channel"
    if err.get("certified"):
        return "certified_bound"
    return "spectral_norm_clean_ancillas"


def _rfc2822_pub_date(iso_str):
    """Format an ISO 8601 UTC string as an RFC 2822 GMT date for RSS <pubDate>, or None."""
    if not isinstance(iso_str, str) or not iso_str.strip():
        return None
    try:
        dt = datetime.fromisoformat(iso_str.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return format_datetime(dt, usegmt=True)


# A row is one entry on one task, or one member of a family entry. These columns tell them apart: on a
# single-task row they are empty and `scored` says whether the task is.
FAMILY_FIELDS = ("family_id", "member", "size", "scored", "worst_at_size")
ROTATION_AXES = ("rotation_count", "rotation_depth")
# The block-encoding track (issue 381): its ranked axes are alpha_x_t, t_depth and logical_qubits; alpha, t_per_use and
# qpe_uses are shown and never ranked. Empty on every other row.
BLOCK_FIELDS = ("alpha_x_t", "logical_qubits", "alpha", "t_per_use", "qpe_uses", "gradient_t_count",
                "and_gadgets", "and_unc_gadgets")
DERIVED_BLOCK_FIELDS = ("t_per_use_meas_eq", "alpha_x_t_meas_eq")


def _block_values(res):
    vals = {a: res.get(a) for a in BLOCK_FIELDS}
    meas = site_block.measurement_assisted_estimate(res) if res.get("alpha_x_t") is not None else None
    vals["t_per_use_meas_eq"] = meas["t_per_use_meas_eq"] if meas else None
    vals["alpha_x_t_meas_eq"] = meas["alpha_x_t_meas_eq"] if meas else None
    return vals


def _member_rows(e, board, common):
    """One row per member of a family entry, with that member's own figures and error."""
    fb = board["families"][e["family_id"]]
    receipt = e["receipt"]
    worst = {s["size"]: s["resources"] for s in receipt.get("sizes") or []}
    for m in fb["family"]["members"]:
        r = (receipt.get("members") or {}).get(m["label"]) or {}
        res, err = r.get("resources") or {}, r.get("error") or {}
        ranked = frontier.objectives(res)
        yield {**common, "task_id": m["task_id"], "family_id": e["family_id"], "member": m["label"], "size": m["size"],
               "scored": m["scored"], "on_frontier": e["id"] in fb["frontier"],
               "on_general_frontier": e["id"] in fb.get("general_frontier", ()),
               # The ranked axes on which this member sets the entry's figure at its size.
               "worst_at_size": [a for a in ranked if m["size"] in worst and res[a] == worst[m["size"]][a]],
               **{a: res.get(a) for a in AXES + ROTATION_AXES + ARITH_AXES},
               "achieved_error": err.get("achieved_error"), "numerical_upper_bound": err.get("numerical_upper_bound"),
               "error_target": _error_target(err), "error_kind": _error_kind(err),
               "tolerance": err.get("tolerance"),
               **dict.fromkeys(BLOCK_FIELDS + DERIVED_BLOCK_FIELDS), "delta_target": None}


def leaderboard_rows(board):
    rows = []
    frontier_of = {tid: set(tb["frontier"]) for tid, tb in board["tasks"].items()}
    general_frontier_of = {tid: set(tb.get("general_frontier", ())) for tid, tb in board["tasks"].items()}
    for e in board["entries"].values():
        tid = e["task_id"]
        fid = e.get("family_id")
        r = e["receipt"]
        res = r.get("resources") or {}
        err = r.get("error") or {}
        env = e["envelope"]
        method = env.get("method") if isinstance(env.get("method"), dict) else {}
        tags = method.get("tags") if isinstance(method.get("tags"), list) else []
        regime = env.get("training_regime")
        repository, revision = declared_source(env)
        sig = e.get("significance") if isinstance(e.get("significance"), dict) else {}
        fb = board["families"].get(fid) if fid else None
        if fb is not None:
            on_frontier = e["id"] in fb["frontier"]
            on_general_frontier = e["id"] in fb.get("general_frontier", ())
            scored = any(m.get("scored") for m in fb["family"].get("members", ()))
        else:
            on_frontier = e["id"] in frontier_of.get(tid, set())
            on_general_frontier = e["id"] in general_frontier_of.get(tid, set())
            scored = board["tasks"][tid]["task"]["role"] == "scored" if tid in board["tasks"] else None
        row = {
            "task_id": tid,
            "submission_id": e["id"],
            "baseline": e["baseline"],
            "baseline_class": e.get("baseline_class"),
            "level": e["level"],
            "witness": sig.get("witness"),
            "board_advancing": bool(e.get("board_advancing")),
            "on_frontier": on_frontier,
            "on_general_frontier": on_general_frontier,
            "badges": list(e.get("badges") or []),
            "method_tags": [str(t) for t in tags],
            "training_regime": regime if isinstance(regime, str) else None,
            "source_status": source_status(e),
            "declared_source_repository": repository,
            "declared_source_revision": revision,
            **{a: res.get(a) for a in AXES},
            "achieved_error": err.get("achieved_error"),
            "numerical_upper_bound": err.get("numerical_upper_bound"),
            "error_target": _error_target(err),
            "error_kind": _error_kind(err),
            "tolerance": err.get("tolerance"),
            "authors": [str(a) for a in env.get("authors", [])] if isinstance(env.get("authors"), list) else [],
            "merge_index": e.get("merge_index"),
            "builds_on": list(e.get("builds_on") or []),
            "built_on_by": list(e.get("built_on_by") or []),
            "first_with_tags": list(e.get("first_with_tags") or []),
            "merged_at": e.get("merged_at"),
            **dict.fromkeys(FAMILY_FIELDS),
            "scored": scored,
            "worst_at_size": [],
            **{a: res.get(a) for a in ROTATION_AXES},
            **{a: res.get(a) for a in ARITH_AXES},
            **_block_values(res),
            "delta_target": err.get("delta_target"),
        }
        # Family entries emit per-member rows only (never a separate aggregate row).
        rows.extend(_member_rows(e, board, row) if fid else [row])
    return rows


def leaderboard_json(board):
    general_frontiers = {
        **{tid: list(tb.get("general_frontier", ())) for tid, tb in board["tasks"].items()},
        **{fid: list(fb.get("general_frontier", ())) for fid, fb in board["families"].items()},
    }
    return json.dumps({"challenge": SITE_NAME, "suite_version": board["suite"]["version"],
                       "status": board["suite"].get("status"), "draft": board["suite"].get("status") != "frozen",
                       "significance_bar": board["suite"]["significance_bar"], "entries": leaderboard_rows(board),
                       "contributors": board.get("contributors") or [],
                       # Who leads each scored task, and each scored size of an open family, on its first ranked
                       # axis, as the pages show it: display only, the levels and the frontier rank.
                       "leaders": leaders(board),
                       # Nested general-method frontier (site_data.counts_as_general: entries declaring "general",
                       # and baselines that don't declare "instance_specific").
                       # Derived from the self-reported regime and unranked; overall frontier and levels are unchanged.
                       "general_frontiers": general_frontiers},
                      indent=1, sort_keys=True) + "\n"


def leaderboard_csv(board):
    rows = leaderboard_rows(board)
    buf = io.StringIO()
    cols = list(rows[0]) if rows else ["task_id", "submission_id"]
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        r = dict(r)
        r["authors"] = " ".join(r.get("authors", []))
        r["badges"] = " ".join(r.get("badges", []))
        r["method_tags"] = " ".join(r.get("method_tags", []))
        for k in ("builds_on", "built_on_by", "first_with_tags"):
            r[k] = " ".join(r[k])
        r["worst_at_size"] = " ".join(r["worst_at_size"])
        # A leading =, +, - or @ would be read as a formula by a spreadsheet.
        for k, v in r.items():
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
                r[k] = "'" + v
        w.writerow(r)
    return buf.getvalue()


def size_budget_report(root=None):
    """Tracked repository byte counts against check_size_budget limits, with non-git filesystem fallback."""
    import os
    import pathlib
    import check_size_budget

    root_path = pathlib.Path(root) if root is not None else pathlib.Path(__file__).resolve().parent.parent
    try:
        sizes = check_size_budget.tracked_files(str(root_path))
    except Exception:
        sizes = {}
        for dirpath, dirnames, filenames in os.walk(root_path):
            dirnames[:] = [d for d in dirnames if d != ".git"]
            for fn in filenames:
                p = pathlib.Path(dirpath) / fn
                try:
                    if p.is_file():
                        sizes[p.relative_to(root_path).as_posix()] = p.stat().st_size
                except OSError:
                    continue
    sub_bytes = sum(sz for rel, sz in sizes.items() if rel.startswith("submissions/"))
    tree_bytes = sum(sizes.values())
    sub_budget = check_size_budget.SUBMISSIONS_BUDGET_BYTES
    tree_budget = check_size_budget.TREE_BUDGET_BYTES
    return {
        "submissions_bytes": sub_bytes,
        "submissions_budget_bytes": sub_budget,
        "submissions_remaining_bytes": max(0, sub_budget - sub_bytes),
        "tree_bytes": tree_bytes,
        "tree_budget_bytes": tree_budget,
    }


def stats_json(board):
    subs = [e for e in board["entries"].values() if not e["baseline"]]
    return json.dumps({
        "tasks": len(board["tasks"]),
        "families": len(board["families"]),
        "baselines": sum(1 for e in board["entries"].values() if e["baseline"]),
        "submissions": len(subs),
        "valid_submissions": sum(1 for e in subs if e["level"] != "invalid"),
        "significant_records": sum(1 for e in subs if e["level"] == "significant_record"),
        "draft": board["suite"].get("status") != "frozen",
        # The files kept outside git, in the repository's release by SHA-256 (verify/blobs.py), from their pins.
        "data_release": board.get("data_release") or data_release(),
        "size_budget": board.get("size_budget") or size_budget_report(),
        "cap_pressure": cap_pressure_report(board),
        **board_health(board),
    }, indent=1, sort_keys=True) + "\n"


def ledger_json(board):
    """Every merged entry in merge order, with its figures, the earlier values they are compared with and what it displaced."""
    return json.dumps({"challenge": SITE_NAME, "suite_version": board["suite"]["version"],
                       "draft": board["suite"].get("status") != "frozen", "fields": LEDGER_FIELDS,
                       "records": ledger_records(board)}, indent=1, sort_keys=True) + "\n"


def _board_title(board, rec):
    if rec["task_id"]:
        return task_title(board["tasks"][rec["task_id"]]["task"])
    if rec["family_id"]:
        return family_title(board["families"][rec["family_id"]]["family"])
    return "no known task"


def _feed_text(board, rec):
    """What a feed item says: the task or family, every ranked figure and its change, and what the entry displaced."""
    if rec["figures"] is None:
        return f"{_board_title(board, rec)}: not valid."
    moved = ("Moved the frontier" + (", removing " + ", ".join(rec["removed_from_frontier"]) if rec["removed_from_frontier"]
                                     else "") + "." if rec["board_advancing"] else "Did not move the frontier.")
    figures = figures_text(rec)
    return f"{_board_title(board, rec)}. {figures[:1].upper()}{figures[1:]}. {comparison_text(rec)} {moved}"


def feed_xml(board):
    items = []
    records = {r["submission_id"]: r for r in ledger_records(board)}
    for sid in reversed(board["merged_order"][-50:]):
        e = board["entries"][sid]
        pub = _rfc2822_pub_date(e.get("merged_at"))
        pub_tag = f"<pubDate>{escape(pub)}</pubDate>" if pub else ""
        items.append(f"<item><title>{escape(sid)} ({escape(e['level'].replace('_', ' '))})</title>"
                     f"<link>{SITE_URL}/entries/{escape(sid)}.html</link><guid>{SITE_URL}/entries/{escape(sid)}.html</guid>"
                     f"<description>{escape(_feed_text(board, records[sid]))}</description>"
                     + pub_tag + "</item>")
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>'
            f"<title>{SITE_NAME}</title><link>{SITE_URL}/</link><description>New entries</description>"
            + "".join(items) + "</channel></rss>\n")


def sitemap_xml(paths):
    urls = "".join(f"<url><loc>{SITE_URL}/{escape(p)}</loc></url>" for p in sorted(paths))
    return ('<?xml version="1.0" encoding="utf-8"?>'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')


def robots_txt():
    return f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n"


def llms_txt(board):
    lines = [f"# {SITE_NAME}", "",
             "> Clifford+T circuits for Hamiltonian evolution, verified to epsilon = 1e-3 and ranked per task on "
             "a Pareto frontier of T-count, T-depth and ancillas.", "",
             f"- Leaderboard data: {SITE_URL}/leaderboard.json and {SITE_URL}/leaderboard.csv",
             "  (`merged_at` is when the entry's directory first appeared on main, in UTC; a time earlier than "
             "the previous entry's is raised to it, so times never go backwards in merge order.)",
             "  (`source_status` is `recipe` when this repository's tests rebuild the circuit, `declared-source` when "
             "the submitter names a public repository and commit, which the board does not check, and `unpublished` otherwise. "
             "The `declared_source_*` fields are the submitter's own words.)",
             "  (`builds_on` lists the entries the submitter says this one builds on, kept only when each was on the "
             "board first; `built_on_by` is the same links read the other way. `first_with_tags` lists the method "
             "tags for which this is the first valid entry on its task or family that a maintainer confirmed uses "
             "them. None of them is ranked.)",
             f"- Ledger: {SITE_URL}/ledger.json, one record per merged entry in merge order, with every ranked "
             "figure, the earlier value and entry it is compared with (a significant record's significance witness, "
             "otherwise the lowest earlier value on that axis among entries with no more ancillas), the change against "
             "it and the entries it removed from the frontier. {SITE_URL}/changes.html lists the merges that moved a frontier, newest first, and "
             f"{SITE_URL}/feed.xml the latest 50 merges.",
             f"- Contributors, with what credits each: {SITE_URL}/contributors.html, and `contributors` in "
             "leaderboard.json",
             f"- Background, for a reader new to the subject: {SITE_URL}/background.html explains why Hamiltonian "
             "simulation matters, why T gates are the cost, and how a Hamiltonian becomes a Clifford+T circuit, with "
             "references.",
             "- The block-encoding track ranks per task on alpha_x_t (alpha x T per use), t_depth and logical_qubits; "
             "alpha, t_per_use and qpe_uses are shown and never ranked, and achieved_error there is a certified upper "
             "bound on the encoding error, against delta_target. Its figures use no measurement, so they do not compare "
             "one for one with published Toffoli counts that uncompute by measurement.",
             "- The arithmetic track ranks per task on and_count, and_depth and ancillas; achieved_error there is the "
             "measured worst case of |y(x) - f(x)| over every input of the domain, in output units like the task's "
             "tolerance, and is never ranked.",
             f"- Rules: {SITE_URL}/rules.html",
             f"- Source and submissions: {REPO_ROOT}", "", "## Tasks", ""]
    lines += [f"- {tid}: {SITE_URL}/tasks/{tid}.html" for tid in board["tasks"]]
    if board["families"]:
        lines += ["", "## Families (one circuit per member; the exports have a row per member)", ""]
        lines += [f"- {fid}: {SITE_URL}/families/{fid}.html" for fid in board["families"]]
    return "\n".join(lines) + "\n"
