"""The ledger: one record per merged entry, in merge order, of what it did to its task's or family's frontier.

It is derived from the board on each build and never committed. Merge order and `merged_at` come from main's
first-parent history (site_data), the level and the board-advancing flag from frontier.replay, and the frontier before
each merge from frontier.pareto_frontier over what was listed then: the passed baselines and the passed entries merged
earlier. A significant record's figures are compared with the significance witness frontier.replay gave it; any other
entry's with what was listed then with no more ancillas. Nothing here ranks or judges an entry.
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


def _against(entry, earlier, witness):
    """The entries each figure of `entry` is compared with, and how they were chosen.

    A significant record is compared with its significance witness, the point frontier.replay measured it against, on
    every axis. Any other entry is compared, axis by axis, with the entries listed before it that use no more ancillas,
    as the board's ancilla cells group them. Returns (compared_with, entries).
    """
    if witness is not None:
        found = [p for p in earlier if p["submission_id"] == witness]
        if not found:
            raise ValueError(f"significance witness {witness} of {entry['submission_id']} was not listed before it")
        return "significance_witness", found
    budget = frontier.ancilla_budget(entry)
    return "best_with_no_more_ancillas", [p for p in earlier if frontier.ancilla_budget(p) <= budget]


def _figures(entry, against):
    """For each scored size (None for a single task), each ranked axis's value, earlier value, change and its entry.

    The earlier value is the lowest on that axis alone among `against`, so it may come from a different entry on each
    axis; `against` names the first entry listed with it. They and the change are None when `against` is empty.
    """
    axes = frontier.axes_of(entry)
    before = [(p["submission_id"], frontier.scored_points(p)) for p in against]
    out = []
    for size, point in frontier.scored_points(entry).items():
        row = {"size": size}
        for i, axis in enumerate(axes):
            best = min((pts[size][i] for _, pts in before), default=None)
            sid = next((s for s, pts in before if pts[size][i] == best), None)
            row[axis] = {"value": point[i], "best_before": best, "change": None if best is None else point[i] - best,
                         "against": sid}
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
               "axes": None, "compared_with": None, "figures": None, "removed_from_frontier": []}
        records.append(rec)
        if kind is None or not e["receipt"].get("passed"):
            continue
        earlier = listed.setdefault((kind, bid), [_as_entry(x) for x in b["baselines"] if x["receipt"].get("passed")])
        entry = _as_entry(e)
        rec["axes"] = list(frontier.axes_of(entry))
        rec["compared_with"], against = _against(entry, earlier, rec["significance_witness"])
        rec["figures"] = _figures(entry, against)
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
    """One axis of a record as text, such as "T-count 1,234 (−56, −4.3%, against 1,290 in some-entry)".

    The figure in brackets is the change against the earlier value it is compared with, then that as a share of it,
    and the entry that value is from. With nothing to compare with, only the value is given.
    """
    name, value, best = frontier.AXIS_NAME[axis], cell["value"], cell["best_before"]
    if best is None:
        return f"{name} {value:,}"
    share = f", {cell['change'] / best * 100:+,.1f}%".replace("-", "\u2212") if best and cell["change"] else ""
    source = f" in {cell['against']}" if cell.get("against") else ""
    return f"{name} {value:,} ({_signed(cell['change'])}{share}, against {best:,}{source})"


def comparison_text(rec):
    """What a record's changes are measured against, as one sentence, or "" for an invalid entry."""
    if rec["compared_with"] == "significance_witness":
        return (f"Each change is against its significance witness, {rec['significance_witness']}, the entry the "
                "significance rule measured it against.")
    if rec["compared_with"] == "best_with_no_more_ancillas":
        return ("Each change is against the lowest earlier value on that axis among the entries with no more "
                "ancillas.")
    return ""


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
    "compared_with": "what its figures are compared with: significance_witness for a significant record, its "
                     "significance witness on every axis; best_with_no_more_ancillas otherwise, the passed baselines "
                     "and entries listed before it that use no more ancillas, as the board's ancilla cells group them. "
                     "Null for an invalid entry",
    "figures": "one object per scored size (size null for a single task). Each ranked axis gives the entry's value, "
               "best_before, the lowest value on that axis alone among what it is compared with (so it may come from "
               "a different entry on each axis), against, the first entry listed with that value, and change, value "
               "minus best_before (negative is lower). best_before, against and change are null when nothing is "
               "there to compare with. Null for an invalid entry",
    "removed_from_frontier": "the entries on the Pareto frontier just before it merged that it beats: at least as good "
                             "on every ranked axis and better on one",
}
