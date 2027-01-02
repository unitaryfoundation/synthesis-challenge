"""Result levels for the Synthesis Challenge.

Every comparison is exact integer arithmetic on (t_count, t_depth, ancillas), or
on (rotation_count, rotation_depth, ancillas) for a task over Clifford+Rz. Below,
T-count and T-depth stand for the first two in either case. Entries over
different gate sets are never compared.

- A **valid entry** passed the verifier.
- A **record** is a valid entry on its task's Pareto frontier: no other listed
  entry (baseline or valid submission) strictly dominates it. Exact ties are
  co-records. A record loses that status when a later entry beats it.
- An entry is **board-advancing** if it was a record when it merged and did not
  merely tie an earlier entry, so it moved the Pareto frontier. This is an
  event, not a level: the flag stays after the entry is beaten.
- A **significant record** is board-advancing at merge and clears the bar
  against a point of its significance frontier that fits its ancilla budget
  (that point uses no more ancillas than it does): it cuts T-count by at least
  the bar while T-depth rises by at most the bar, or cuts T-depth by at least
  the bar while T-count rises by at most the bar. Ancilla reductions alone are
  never significant; they show as records in a smaller ancilla cell.

The significance frontier is the Pareto frontier of the pinned baselines plus the
accepted significant records. Intermediate records never join it, so a chain of
sub-bar edits cannot ratchet the bar. Entries are judged in merge order alone:
each is measured against the baselines and every significant record merged
before it. Baselines join in merge order too: a baseline merged after an entry
is never a witness for it and never counts in its board-advancing check. So
whether an entry is a significant record, and whether it was board-advancing,
is final when it merges; a later baseline joins the comparison only for the
entries merged after it. (Whether an entry is a record is read off the final
board, so a later entry or baseline that beats it takes that away.) A baseline
with no known merge place, such as one outside a git checkout, counts from the
start. Of two PRs open together, the one merged first can therefore raise the
bar for the other. No contributor-proof record of when a PR's circuit last
changed exists (a PR branch's commit dates are the contributor's to set), so
merge order is the only fair clock. A significant record label computed at PR
time is provisional.

**Families.** A family entry has one circuit per member of a family, and its
receipt lists `sizes`: for each size, the worst value over that size's members
on each axis. The definitions above carry over with every scored size as three
more axes: one entry dominates another when it is at least as good on every
axis at every scored size and better on one. Nothing is summed, and unscored
sizes never count. A significant record clears the bar at one scored size or
more, while at every other scored size T-count and T-depth each rise by at most
the bar, all against the same point, which may use no more ancillas at any
scored size.

Board structure: within a task, the boards are nested cells
`ancillas <= k`, one for each k from 0 to the task's ancilla cap. Each cell
shows the Pareto frontier of its entries, sorted by T-count. Since ancillas are
a frontier axis, a cell's frontier is always a subset of the task's frontier.
A significant record records every axis on which it clears the bar
(`advances_by`).
"""

import math
from fractions import Fraction

OBJECTIVES = ("t_count", "t_depth", "ancillas")
# The block-encoding track (issue 381) ranks alpha x T per use, T-depth and logical qubits (README, "The
# block-encoding track"). The axes are positional: the first two trade against each other under the bar,
# and the third is the budget, so logical qubits play the part of ancillas. alpha x T is a double: it is
# compared exactly, as a Fraction, like the integers.
BLOCK_AXES = ("alpha_x_t", "t_depth", "logical_qubits")
ARITHMETIC_AXES = ("and_count", "and_depth", "ancillas")
# First, as a block-encoding receipt also reports a t_count (`objectives` takes the first that fits).
AXES = {"block-encoding": BLOCK_AXES, "arithmetic": ARITHMETIC_AXES, "clifford+t": OBJECTIVES,
        "clifford+rz": ("rotation_count", "rotation_depth", "ancillas")}
AXIS_NAME = {"t_count": "T-count", "t_depth": "T-depth", "ancillas": "ancillas",
             "and_count": "AND-count", "and_depth": "AND-depth",
             "rotation_count": "rotation count", "rotation_depth": "rotation depth",
             "alpha_x_t": "alpha x T per use", "logical_qubits": "logical qubits"}


def objectives(resources: dict):
    """The ranked axes of a circuit, from the figures its receipt has: T gates or rotations, never both."""
    return next((axes for axes in AXES.values() if axes[0] in resources), OBJECTIVES)


def axes_of(entry: dict):
    """The ranked axes of an entry, for one task or for a family."""
    return objectives(entry["resources"] if "sizes" not in entry else entry["sizes"][0]["resources"])


def _same_axes(entries):
    """The one set of axes `entries` are ranked on, or ValueError if they mix gate sets."""
    found = {axes_of(e) for e in entries}
    if len(found) > 1:
        raise ValueError("entries over different gate sets cannot be compared")
    return found.pop() if found else OBJECTIVES


def _exact(resources: dict):
    names = objectives(resources)
    v = tuple(resources[k] for k in names)
    if not all((isinstance(x, int) and not isinstance(x, bool) or k == "alpha_x_t" and isinstance(x, float)
                and math.isfinite(x)) and x >= 0 for k, x in zip(names, v)):
        raise ValueError(f"resources must be non-negative integers (alpha x T a finite double), got {v!r}")
    return v


def scored_points(entry: dict):
    """{size: (t_count, t_depth, ancillas)} for each scored size; one point under None for a single-task entry.

    The figures are exact integers. Anything else is refused, never coerced.
    """
    if "sizes" not in entry:
        return {None: _exact(entry["resources"])}
    points = {s["size"]: _exact(s["resources"]) for s in entry["sizes"] if s["scored"]}
    if not points:
        raise ValueError("a family entry needs at least one scored size")
    return dict(sorted(points.items()))


def vector(entry: dict):
    """(t_count, t_depth, ancillas), repeated for each scored size of a family in ascending order."""
    return tuple(x for point in scored_points(entry).values() for x in point)


def ancilla_budget(entry: dict) -> int:
    """The most ancillas the entry uses at any scored size."""
    return max(point[2] for point in scored_points(entry).values())


def exact_bar(bar):
    """The significance bar as an exact Fraction. A float is refused: 0.05 is not exactly 1/20."""
    if isinstance(bar, float):
        raise TypeError("the significance bar must be exact: pass a string such as \"0.05\" or a Fraction, not a float")
    return Fraction(bar)


def weakly_dominates(a, b) -> bool:
    """a <= b on every objective (vectors of the same task or family)."""
    if len(a) != len(b):
        raise ValueError("entries with different scored sizes cannot be compared")
    return all(x <= y for x, y in zip(a, b))


def dominates(a: dict, b: dict) -> bool:
    """Strict Pareto dominance between entries: <= everywhere, < somewhere."""
    _same_axes((a, b))
    va, vb = vector(a), vector(b)
    return weakly_dominates(va, vb) and va != vb


def pareto_frontier(entries):
    """Passed entries that no other passed entry strictly dominates (ties are kept)."""
    valid = [e for e in entries if e.get("passed")]
    return [e for e in valid if not any(dominates(o, e) for o in valid if o is not e)]


def _cuts_by_bar(new: int, old: int, bar: Fraction) -> bool:
    # new <= (1 - bar) * old, and a strict improvement, in exact arithmetic.
    return new < old and Fraction(new) <= (1 - bar) * old


def _within_bar(new: int, old: int, bar: Fraction) -> bool:
    # new <= (1 + bar) * old: the axis not being improved may rise by at most the bar.
    return Fraction(new) <= (1 + bar) * old


def fits_budget(new, old) -> bool:
    """`old` is a fair witness for `new`: it uses no more ancillas."""
    return old[2] <= new[2]


def _cleared_axes(new, old, bar: Fraction, names):
    """Axes on which `new` clears the significance bar against `old` (a point that fits its budget)."""
    axes = []
    for cut, kept in ((0, 1), (1, 0)):
        if _cuts_by_bar(new[cut], old[cut], bar) and _within_bar(new[kept], old[kept], bar):
            axes.append((names[cut], f"{AXIS_NAME[names[cut]]} {new[cut]} <= {1 - bar} x {old[cut]} with "
                                     f"{AXIS_NAME[names[kept]]} {new[kept]} <= {1 + bar} x {old[kept]}"))
    return axes


SIGNIFICANCE_RULES = (
    "current_board_5",
    "current_board_5_be_budget",
    "arithmetic_eps_dominance",
    "eps_dominance_5",
)
DEFAULT_SIGNIFICANCE_RULE = "current_board_5"
# First-parent merge commits on main that changed significance semantics for newly merged entries.
# Entries already present on main before a boundary commit keep the rule in force when they merged.
# A first-parent commit that changes `significance_rule` in suite/suite.json is a boundary too, found
# from git history by site_data.significance_rule_lookup: suite 0.19.0's `eps_dominance_5` (#571).
RULE_BOUNDARIES = (
    ("341d72948171266ac23ccacce526b6a3e2da0938", "current_board_5_be_budget"),
)


def _eps_dominance_verdict(candidate, significance_frontier, bar: Fraction, names, new):
    """eps-dominance: no point within `bar` on every axis, and the candidate at or under some point on every axis
    while cutting one by `bar`. A family is compared at every scored size, as `current_board_5` compares it."""
    for point in significance_frontier:
        old = scored_points(point)
        if set(old) != set(new):
            raise ValueError("entries with different scored sizes cannot be compared")
        if all(_within_bar(old[s][i], new[s][i], bar) for s in new for i in range(3)):
            pid = point.get("submission_id", "unknown")
            return {
                "is_significant": False,
                "witness": None,
                "advances_by": [],
                "witnesses": {},
                "reason": f"within {bar} on all three axes of {pid}",
            }
    witness, reason, best, witnesses, sizes = None, None, 0, {}, {}
    for point in significance_frontier:
        old = scored_points(point)
        if not all(new[s][i] <= old[s][i] for s in new for i in range(3)):
            continue
        axes = [
            (names[i], ("" if s is None else f"at {s} qubits: ") + f"{AXIS_NAME[names[i]]} {new[s][i]} <= {1 - bar} x {old[s][i]}", s)
            for s in new for i in range(3) if _cuts_by_bar(new[s][i], old[s][i], bar)
        ]
        pid = point.get("submission_id", "unknown")
        if len(axes) > best:
            witness, reason, best = pid, axes[0][1], len(axes)
        for a, _, s in axes:
            witnesses.setdefault(a, pid)
            if s is not None:
                sizes.setdefault(a, set()).add(s)
    if witness is None:
        return {
            "is_significant": False,
            "witness": None,
            "advances_by": [],
            "witnesses": {},
            "reason": "does not weakly dominate and cut any significance frontier point by the bar",
        }
    verdict = {
        "is_significant": True,
        "witness": witness,
        "reason": reason,
        "advances_by": [a for a in names if a in witnesses],
        "witnesses": {a: witnesses[a] for a in names if a in witnesses},
    }
    if sizes:
        verdict["advances_at"] = {a: sorted(sizes[a]) for a in names if a in sizes}
    return verdict


def significance_verdict(candidate: dict, significance_frontier, bar: Fraction, *, rule=None):
    """Whether a candidate clears the bar against the significance frontier.

    This is the bar only: `replay` also requires a significant record to be
    board-advancing when it merges.

    `rule` selects a named rule from `SIGNIFICANCE_RULES` (never read from
    `candidate`). When omitted, arithmetic axes use `arithmetic_eps_dominance`
    and all other axes use `DEFAULT_SIGNIFICANCE_RULE` (`current_board_5`).
    `eps_dominance_5` (suite 0.19.0, #571) applies eps-dominance on every track:
    no point within `bar` on all three axes, and at or under some point on all
    three while cutting one by `bar`, at every scored size of a family.

    Returns {"is_significant", "witness", "reason", "advances_by", "witnesses"}.
    For a family, `advances_at` maps each of those axes to the sizes where it
    clears the bar, against any point.
    """
    bar = exact_bar(bar)
    if not candidate.get("passed"):
        return {"is_significant": False, "witness": None, "reason": "not a valid entry", "advances_by": []}
    names = _same_axes([candidate, *significance_frontier])
    new = scored_points(candidate)
    if rule is None:
        rule = "arithmetic_eps_dominance" if names == ARITHMETIC_AXES else DEFAULT_SIGNIFICANCE_RULE
    if rule not in SIGNIFICANCE_RULES:
        raise ValueError(f"unknown significance rule: {rule!r}")
    if names == ARITHMETIC_AXES or rule in ("arithmetic_eps_dominance", "eps_dominance_5"):
        # Dense trade-off frontiers use eps-dominance (issues #462 / #571):
        # no existing frontier point may be within `bar` on all three axes, and
        # the candidate must be <= on all three axes and cut >= 1 axis by `bar`. Under
        # `eps_dominance_5` a family is compared size by size; `arithmetic_eps_dominance` has one size only.
        if None in new or rule == "eps_dominance_5":
            return _eps_dominance_verdict(candidate, significance_frontier, bar, names, new)
    # Preserves #632's reading of #573 for entries merged after 341d729: for block-encoding
    # tasks, `fits_budget(new, old) or new[2] < old[2]` holds for every pair, so the qubit
    # budget does not limit block-encoding significance under `current_board_5_be_budget`.
    allow_be_smaller_budget = (rule == "current_board_5_be_budget")
    witness, reason, best, witnesses, sizes = None, None, 0, {}, {}
    for point in significance_frontier:
        old = scored_points(point)
        if set(old) != set(new):
            raise ValueError("entries with different scored sizes cannot be compared")
        if not all(fits_budget(new[s], old[s]) or (allow_be_smaller_budget and names == BLOCK_AXES and new[s][2] < old[s][2])
                   for s in new):
            continue
        # Clearing the bar at a size keeps both axes within it there, so this only constrains the other sizes.
        if not all(_within_bar(new[s][i], old[s][i], bar) for s in new for i in (0, 1)):
            continue
        axes = [(a, why if s is None else f"at {s} qubits: {why}", s)
                for s in new for a, why in _cleared_axes(new[s], old[s], bar, names)]
        pid = point.get("submission_id", "unknown")
        if len(axes) > best:
            witness, reason, best = pid, axes[0][1], len(axes)
        for a, _, s in axes:
            witnesses.setdefault(a, pid)
            if s is not None:
                sizes.setdefault(a, set()).add(s)
    if witness is None:
        return {"is_significant": False, "witness": None, "advances_by": [], "witnesses": {},
                "reason": "does not clear the significance bar against any significance frontier point "
                          "that fits its ancilla budget"}
    verdict = {"is_significant": True, "witness": witness, "reason": reason,
               "advances_by": [a for a in names if a in witnesses],
               "witnesses": {a: witnesses[a] for a in names if a in witnesses}}
    if sizes:
        verdict["advances_at"] = {a: sorted(sizes[a]) for a in names if a in sizes}
    return verdict


def significance_witness(candidate: dict, significance_frontier, bar: Fraction):
    """Return (is_significant, witness_id, reason) for a passed candidate."""
    v = significance_verdict(candidate, significance_frontier, bar)
    return v["is_significant"], v["witness"], v["reason"]


def board_order(entries):
    """Default board sort: T-count, then T-depth, ancillas and submission id. It never ranks."""
    return sorted(entries, key=lambda e: (*vector(e), e.get("submission_id", "")))


def cell_frontiers(entries, max_ancillas: int):
    """Nested ancilla cells of one task or family: {k: frontier of passed entries with ancillas <= k}.

    An entry competes in every cell whose budget it meets. Each frontier is in
    board order.
    """
    valid = [e for e in entries if e.get("passed")]
    return {k: board_order(pareto_frontier([e for e in valid if ancilla_budget(e) <= k]))
            for k in range(max_ancillas + 1)}


def board_advancing(entry, listed):
    """True if `entry` moves the Pareto frontier of `listed`: nothing there weakly dominates it.

    An exact tie with a listed entry is weakly dominated, so a co-record joins
    the frontier without advancing it.
    """
    v = vector(entry)
    return not any(weakly_dominates(vector(e), v) for e in listed)


def is_baseline(entry) -> bool:
    """The entry is one of the suite's baselines: its receipt says `"baseline": true`."""
    return entry.get("baseline") is True


def merge_sequence(entries, order):
    """Split one task's or family's entries into `replay`'s two lists.

    `order` lists submission ids oldest first, from main's first-parent history
    (site/site_data.py, `_git_submission_history`). Returns (baselines, merged):
    `baselines` are the baselines `order` lacks, by id, which have no known
    merge place and so count from the start; `merged` is every other entry,
    baselines included, in merge order. An entry that is not a baseline and
    that `order` lacks goes last, by id, as on the board. A baseline that
    `order` places before every entry is judged as if it were there from the
    start, which it was.
    """
    index = {sid: i for i, sid in enumerate(order)}
    start = [e for e in entries if is_baseline(e) and e["submission_id"] not in index]
    rest = [e for e in entries if not (is_baseline(e) and e["submission_id"] not in index)]
    return (sorted(start, key=lambda e: e["submission_id"]),
            sorted(rest, key=lambda e: (index.get(e["submission_id"], len(index)), e["submission_id"])))


def replay(baselines, merged, bar, *, rule=None, rule_for_entry=None):
    """Judge merged submissions for one task or family in merge order.

    `baselines` are the baseline receipts in place before the first entry.
    `merged` are the other receipts in merge order: submissions, and the
    baselines merged among them, each marked `"baseline": true` as the
    verifier's receipt is (`merge_sequence` builds both lists). A baseline in
    `merged` gets no level; it joins the significance frontier and the
    board-advancing check at its place, so it judges only the entries merged
    after it. Each entry's significance frontier is the baselines merged
    before it plus every significant record merged before it, and
    board-advancing is judged against every entry and baseline listed before
    it. Submission ids must be unique across both, since
    levels are keyed by them; a duplicate raises ValueError. Returns
    (levels, significance_frontier), where `levels` maps each submission's id to
    {"level", "board_advancing", "significance_witness", "reason", "advances_by"}
    and "level" is one of "invalid", "valid", "record" or "significant_record".
    A significant record keeps its level, and a board-advancing entry its flag,
    even if later entries or baselines beat it; "record" is computed on the
    final state of the board, every baseline included. The returned
    significance frontier is the final one, every baseline included. The
    significance frontier lists the baselines by id, then the significant
    records in merge order; `significance_verdict` names the first point on a
    tie, so that order settles which witness is named. Only a
    scored task has significant records: an entry whose
    receipt gives another task_role (the smoke task) is judged for validity
    and the frontier, never as a significant record.
    """
    ids = [e.get("submission_id") for e in list(baselines) + list(merged)]
    if any(not isinstance(i, str) for i in ids):
        raise ValueError("every baseline and merged entry needs a string submission_id")
    dups = sorted({i for i in ids if ids.count(i) > 1})
    if dups:
        raise ValueError(f"duplicate submission_id in replay: {dups}")
    bar = exact_bar(bar)
    # Baselines are kept by id, whenever they joined, so a tie between two witnesses goes the same way.
    base_ok = sorted((b for b in baselines if b.get("passed")), key=lambda b: b["submission_id"])
    _same_axes(base_ok + [e for e in merged if e.get("passed")])
    accepted = []  # significant records, in merge order
    listed_so_far = list(base_ok)
    levels = {}
    for entry in merged:
        sid = entry["submission_id"]
        if is_baseline(entry):
            if entry.get("passed"):  # from here on it is a witness and counts for board-advancing
                base_ok = sorted([*base_ok, entry], key=lambda b: b["submission_id"])
                listed_so_far.append(entry)
            continue
        if not entry.get("passed"):
            levels[sid] = {"level": "invalid", "board_advancing": False, "significance_witness": None,
                           "reason": None, "advances_by": []}
            continue
        advancing = board_advancing(entry, listed_so_far)
        listed_so_far.append(entry)
        if entry.get("task_role", "scored") != "scored":
            levels[sid] = {"level": "valid", "board_advancing": advancing, "significance_witness": None,
                           "advances_by": [], "witnesses": {},
                           "reason": f"no significant records on a {entry['task_role']} task"}
            continue
        entry_rule = rule_for_entry(entry) if rule_for_entry is not None else rule
        v = significance_verdict(entry, pareto_frontier(base_ok + accepted), bar, rule=entry_rule)
        significant = v["is_significant"] and advancing
        if significant:
            accepted.append(entry)
        reason = v["reason"] if advancing or not v["is_significant"] else \
            "clears the bar but did not advance the Pareto frontier when it merged"
        levels[sid] = {"level": "significant_record" if significant else "valid",
                       "board_advancing": advancing, "significance_witness": v["witness"] if significant else None,
                       "reason": reason, "advances_by": v["advances_by"] if significant else [],
                       "witnesses": v["witnesses"] if significant else {}}
        if significant and "advances_at" in v:
            levels[sid]["advances_at"] = v["advances_at"]

    listed = base_ok + [e for e in merged if e.get("passed") and not is_baseline(e)]
    on_frontier = {id(e) for e in pareto_frontier(listed)}
    for entry in merged:
        if is_baseline(entry):
            continue
        lv = levels[entry["submission_id"]]
        if lv["level"] == "valid" and id(entry) in on_frontier:
            lv["level"] = "record"
    return levels, pareto_frontier(base_ok + accepted)
