"""The ledger: one record per merged entry, in merge order, of what it did to its task's or family's frontier.

It is derived from the board on each build and never committed. Merge order and `merged_at` come from main's
first-parent history (site_data), the level and the board-advancing flag from frontier.replay, and the frontier before
each merge from frontier.pareto_frontier over what was listed then: the passed baselines and the passed entries merged
earlier. Nothing here ranks or judges an entry.
"""

from site_data import frontier


def _as_entry(e):
    """The form frontier.py reads: an entry's receipt with its id."""
    return {**e["receipt"], "submission_id": e["id"]}


def _board_of(board, e):
    """("task" or "family", id, the board's lists) for an entry, or (None, None, None) for one on neither."""
    if e["task_id"] in board["tasks"]:
        return "task", e["task_id"], board["tasks"][e["task_id"]]
    if e.get("family_id") in board["families"]:
        return "family", e["family_id"], board["families"][e["family_id"]]
    return None, None, None


def _figures(entry, earlier):
    """For each scored size (None for a single task), each ranked axis's value, best earlier value and change.

    The best earlier value is the lowest on that axis alone among `earlier`, so it may come from a different entry on
    each axis. It and the change are None when nothing was listed before.
    """
    axes = frontier.axes_of(entry)
    before = [frontier.scored_points(p) for p in earlier]
    out = []
    for size, point in frontier.scored_points(entry).items():
        row = {"size": size}
        for i, axis in enumerate(axes):
            best = min((p[size][i] for p in before), default=None)
            row[axis] = {"value": point[i], "best_before": best, "change": None if best is None else point[i] - best}
        out.append(row)
    return out


def ledger_records(board):
    """One record per merged entry, in merge order. See LEDGER_FIELDS for what each field means."""
    listed = {}  # (kind, id) -> receipts listed so far on that board, in merge order after the baselines
    records = []
    for sid in board["merged_order"]:
        e = board["entries"][sid]
        kind, bid, b = _board_of(board, e)
        rec = {"merge_index": e["merge_index"], "submission_id": sid, "merged_at": e.get("merged_at"),
               "task_id": bid if kind == "task" else None, "family_id": bid if kind == "family" else None,
               "level": e["level"], "board_advancing": bool(e.get("board_advancing")),
               "advances_by": list((e.get("significance") or {}).get("advances_by") or []),
               "significance_witness": (e.get("significance") or {}).get("significance_witness"),
               "axes": None, "figures": None, "removed_from_frontier": []}
        records.append(rec)
        if kind is None or not e["receipt"].get("passed"):
            continue
        earlier = listed.setdefault((kind, bid), [_as_entry(x) for x in b["baselines"] if x["receipt"].get("passed")])
        entry = _as_entry(e)
        rec["axes"] = list(frontier.axes_of(entry))
        rec["figures"] = _figures(entry, earlier)
        before = frontier.board_order(frontier.pareto_frontier(earlier))
        rec["removed_from_frontier"] = [p["submission_id"] for p in before if frontier.dominates(entry, p)]
        earlier.append(entry)
    return records


def changes(board):
    """The records of the merges that moved a frontier, newest first."""
    return [r for r in reversed(ledger_records(board)) if r["board_advancing"]]


def _signed(n):
    return "\u00b10" if n == 0 else f"{n:+,}".replace("-", "\u2212")


def axis_text(axis, cell):
    """One axis of a record as text, such as "T-count 1,234 (−56, −4.3%, against 1,290)".

    The figure in brackets is the change against the best earlier value, then that as a share of it. With nothing
    earlier, only the value is given.
    """
    name, value, best = frontier.AXIS_NAME[axis], cell["value"], cell["best_before"]
    if best is None:
        return f"{name} {value:,}"
    share = f", {cell['change'] / best * 100:+,.1f}%".replace("-", "\u2212") if best and cell["change"] else ""
    return f"{name} {value:,} ({_signed(cell['change'])}{share}, against {best:,})"


def figure_lines(rec):
    """[(size or None, [text of each axis])] for a record with figures, else []."""
    return [(row["size"], [axis_text(a, row[a]) for a in rec["axes"]]) for row in rec["figures"] or []]


def figures_text(rec):
    """Every ranked figure of a record and its change, as one line of plain text, or "" for an invalid entry."""
    return "; ".join((f"at {size} qubits: " if size is not None else "") + ", ".join(parts)
                     for size, parts in figure_lines(rec))


LEDGER_FIELDS = {
    "merge_index": "position in merge order on main, from 0, over every task and family",
    "submission_id": "the entry, as submissions/<id>/",
    "merged_at": "UTC time its directory first appeared on main's first-parent history, never earlier than the entry "
                 "before it; null outside a full git checkout",
    "task_id": "its task, or null",
    "family_id": "its family, or null",
    "level": "its level on today's board: invalid, valid, record or significant_record",
    "board_advancing": "whether it moved its task's or family's Pareto frontier when it merged: nothing listed then was "
                       "at least as good on every ranked axis",
    "advances_by": "for a significant record, the axes on which it cleared the significance bar",
    "significance_witness": "for a significant record, the point it was measured against",
    "axes": "the ranked axes, in order; null for an invalid entry",
    "figures": "one object per scored size (size null for a single task). Each ranked axis gives the entry's value, "
               "best_before, the lowest value on that axis alone among the passed baselines and entries listed before "
               "it, and change, value minus best_before (negative is lower). Null for an invalid entry",
    "removed_from_frontier": "the entries on the Pareto frontier just before it merged that it beats: at least as good "
                             "on every ranked axis and better on one",
}
