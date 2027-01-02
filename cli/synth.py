"""synth: inspect tasks, frontiers and past attempts, import OpenQASM, prepare, verify and preflight a submission.

    python cli/synth.py tasks [--json]
    python cli/synth.py frontier <task-id> [--json]
    python cli/synth.py targets [<task-id>] [--json]
    python cli/synth.py history [<task-or-family-id>] [--without <baseline-id>] [--json]
    python cli/synth.py start <task-id> [<entry-id>] <folder> [--no-check]
    python cli/synth.py recent [--limit N] [--json]
    python cli/synth.py negatives [--task <task-id>] [--json]
    python cli/synth.py import-qasm <file.qasm> [--out gates.json]
    python cli/synth.py check-rz <task-id> (--gates gates.json | --qasm circuit.qasm) [--json]
    python cli/synth.py new <task-id> <id> (--gates gates.json | --qasm circuit.qasm)
        --author @you --method "what you did" [--tag T ...]
        --training-regime general|instance_specific [--dry-run] [--json]
    python cli/synth.py new <family-id> <id> --member 8q=a.json --member 10q=b.qasm ...
    python cli/synth.py verify <id> [--json]
    python cli/synth.py format
    python cli/synth.py preflight --author <github-login>
    python cli/synth.py submit <id> [--author <github-login>] [--branch <name>] [--yes]
    python cli/synth.py hooks

`new` writes submissions/<id>/circuit.txt from a JSON gate list or OpenQASM 2.0
Clifford+T file using the verifier's own writer, writes the envelope in
canonical form, verifies the result, and compares it against the task's local
Pareto frontier. For a family it takes one circuit per member. `check-rz`
measures the error of a circuit whose rotations are not synthesized yet, and
writes nothing. `preflight` runs exactly the checks CI runs on a pull request
and then the verifier on every added submission. `hooks` points git at
`.githooks/`, installing both `.githooks/pre-commit` (fast staged submission
check) and `.githooks/pre-push` (offline preflight).
"""

import argparse
import contextlib
import json
import math
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(HERE))
import entry_figures  # noqa: E402
import frontier  # noqa: E402
import frontmatter  # noqa: E402
import layout  # noqa: E402
import qasm_import  # noqa: E402
import verify  # noqa: E402

REPO = "unitaryfoundation/synthesis-challenge"


def _remote_matches_repo(url: str, repo: str) -> bool:
    """True when a git remote URL points at GitHub repository `owner/name`."""
    low = url.strip().lower().rstrip("/")
    if low.endswith(".git"):
        low = low[:-4]
    target = repo.lower()
    return low.endswith(f"github.com/{target}") or low.endswith(f"github.com:{target}")


def default_upstream_remote(root=ROOT, repo=REPO) -> str:
    """Detect the git remote pointing to `repo`, falling back to `origin`.

    Prefers `origin` when it points to `repo`, then `upstream`, then any other
    remote matching `repo` in sorted order, and falls back to `origin`.
    """
    proc = subprocess.run(
        ["git", "-C", str(root), "remote", "-v"],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        return "origin"
    remotes = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] == "(fetch)":
            remotes[parts[0]] = parts[1]
    if not remotes:
        return "origin"
    if _remote_matches_repo(remotes.get("origin", ""), repo):
        return "origin"
    for name in ("upstream", *sorted(remotes)):
        if name in remotes and _remote_matches_repo(remotes[name], repo):
            return name
    return "origin"


def _ref_exists(root, ref: str) -> bool:
    return subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", f"refs/remotes/{ref}"],
                          capture_output=True, text=True, check=False).returncode == 0


def default_base_ref(root=ROOT, repo=REPO, branch: str = "main") -> str:
    """Default git base ref (`<upstream-remote>/main`) for format and preflight.

    Nothing here fetches (the pre-push hook runs offline), so a freshly added
    `upstream` remote may have no `upstream/main` yet. Then fall back to
    `origin/main`, if that exists, and say how to check against the current
    base, instead of failing every push on a ref that is not there.
    """
    remote = default_upstream_remote(root, repo)
    ref = f"{remote}/{branch}"
    if remote != "origin" and not _ref_exists(root, ref) and _ref_exists(root, f"origin/{branch}"):
        print(f"note: {ref} has not been fetched yet, so this checks against origin/{branch}, which may be "
              f"stale. Run `git fetch {remote} {branch}` (make preflight does it for you) to check against "
              f"the challenge's current {branch}.", file=sys.stderr)
        return f"origin/{branch}"
    return ref


LOCAL_NOTE = ("local checkout only: entries are checked structurally (caps, envelope) but their error "
              "is not re-simulated; the published board is authoritative")


def _tracked_submission_ids(root):
    """Ids with files committed in HEAD, or None outside a git checkout (then every directory counts)."""
    proc = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "submissions/"],
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    return {p.split("/")[1] for p in proc.stdout.split("\0") if p.count("/") == 2}


def _committed_dirs(root):
    """The directories of the committed submissions under `root`, by id."""
    subs_dir = pathlib.Path(root) / "submissions"
    if not subs_dir.is_dir():
        return []
    tracked = _tracked_submission_ids(root)
    return [d for d in sorted(subs_dir.iterdir())
            if verify.SUBMISSION_ID_RE.fullmatch(d.name) and d.is_dir() and not d.is_symlink()
            and (tracked is None or d.name in tracked)]


def _scan_task_entries(root=ROOT, task_id=None):
    """Exact (t_count, t_depth, ancillas) of the committed entries under `root`, by task.

    An entry counts only if it would get past every check short of the error
    simulation: a valid id, a real directory, the envelope cross-checks and the
    verifier's structural validation (ancilla, qubit, gate and dense-op caps).
    Untracked directories are skipped. The error bound is not re-simulated, so
    `tasks`, `frontier` and the dominance feedback stay fast; entries merged on
    main passed the full verifier in CI.
    """
    suite = verify.load_suite()
    wanted = [t["id"] for t in suite["tasks"] if task_id in (None, t["id"])]
    return _by_target(root, suite, wanted)


def _by_target(root, suite, wanted):
    """The committed entries on each task or family of `wanted`, read in one pass."""
    by_target = {t: [] for t in wanted}
    for e in entry_figures.figures(_committed_dirs(root), suite, only=set(wanted)).values():
        target = e["family_id"] if "sizes" in e else e["task_id"]
        if target in by_target:
            by_target[target].append(e)
    return by_target


def _family_ids():
    return [f["id"] for f in verify.load_suite().get("families", [])]


def _scan_family_entries(root, family_id):
    """The committed entries of one family, on the terms of _scan_task_entries."""
    return _by_target(root, verify.load_suite(), [family_id])[family_id]


def compare_to_frontier(task_id: str, receipt: dict, *, root=ROOT, exclude_id=None):
    """Compare a passing receipt against existing local entries on its task, or on its family."""
    if not receipt.get("passed"):
        return {
            "status": "invalid",
            "board_advancing": False,
            "dominated_by": [],
            "ties": [],
            "beats": [],
            "summary": "not valid",
        }
    found = (_scan_family_entries(root, receipt["family_id"]) if "sizes" in receipt
             else _scan_task_entries(root, task_id=task_id).get(task_id, []))
    existing = [e for e in found if e["submission_id"] != exclude_id]
    duplicates = sorted(e["submission_id"] for e in existing
                        if receipt.get("artifact_sha256") and e.get("artifact_sha256") == receipt["artifact_sha256"])
    if duplicates:
        return {
            "status": "duplicate",
            "board_advancing": False,
            "dominated_by": [],
            "ties": duplicates,
            "beats": [],
            "summary": f"duplicate: byte-identical to {', '.join(duplicates)} (the duplicate check refuses it)",
            "note": LOCAL_NOTE,
        }
    if not existing:
        return {
            "status": "board_advancing",
            "board_advancing": True,
            "dominated_by": [],
            "ties": [],
            "beats": [],
            "summary": "board-advancing (no other entries on local board)",
            "note": LOCAL_NOTE,
        }
    cand_vec = frontier.vector(receipt)
    dominated_by = sorted(e["submission_id"] for e in existing if frontier.dominates(e, receipt))
    ties = sorted(e["submission_id"] for e in existing if frontier.vector(e) == cand_vec)
    beats = sorted(e["submission_id"] for e in existing if frontier.dominates(receipt, e))
    advancing = frontier.board_advancing(receipt, existing)
    if advancing:
        status = "board_advancing"
        detail = f"beats {', '.join(beats)}" if beats else "new Pareto tradeoff"
        summary = f"board-advancing ({detail})"
    elif ties and not dominated_by:
        status = "co_record"
        summary = f"co-record (ties {', '.join(ties)}; does not advance frontier)"
    else:
        status = "dominated"
        summary = f"dominated by {', '.join(dominated_by)} (does not advance frontier)"
    return {
        "status": status,
        "board_advancing": advancing,
        "dominated_by": dominated_by,
        "ties": ties,
        "beats": beats,
        "summary": summary,
        "note": LOCAL_NOTE,
    }


def _read_input(path):
    try:
        return pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        sys.exit(f"cannot read {path}: {e}")


def _load_gates(path, *, qasm, rotations=False):
    raw = _read_input(path)
    if qasm:
        try:
            qasm_qubits, gates = qasm_import.parse_qasm2(raw, rotations=rotations)
        except ValueError as e:
            sys.exit(f"OpenQASM import error in {path}: {e}")
        return gates, qasm_qubits
    try:
        return json.loads(raw), 0
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON: {e}")


def _load_task_or_exit(task_id):
    try:
        return verify.load_task(task_id)
    except ValueError as exc:
        sys.exit(f"{exc} (see `synth.py tasks`)")


def _gate_qubits(g):
    """The qubits of one gate: an RZ carries an angle and a MIX its words after the qubit."""
    return g[1:2] if g[0] in ("RZ", "MIX") else g[1:]


def _gate_list_problem(gates, n_max):
    """Why a gate list lacks the shape [[name, qubit, ...], ...] on qubits below n_max, or None.
    Names and arities are left to dumps_circuit."""
    if not isinstance(gates, list):
        return f'expected a list of gates like [["H", 0], ["CNOT", 0, 1]], not {type(gates).__name__}'
    for i, g in enumerate(gates):
        if not (isinstance(g, list) and len(g) > 1 and isinstance(g[0], str)):
            return f'gate {i} is {g!r}, expected a name and its qubits like ["CNOT", 0, 1]'
        qubits = _gate_qubits(g)
        if not all(isinstance(q, int) and not isinstance(q, bool) and q >= 0 for q in qubits):
            return f"gate {i} is {g!r}, expected its qubits as integers from 0"
        if max(qubits) >= n_max:
            return f"gate {i} is {g!r}, but the task allows qubits 0 to {n_max - 1} (its target qubits plus max_ancillas)"
    return None


def _circuit_text(task, gates, qasm_qubits):
    problem = _gate_list_problem(gates, task["target_qubits"] + task["max_ancillas"])
    if problem:
        sys.exit(f"malformed gate list for {task['id']}: {problem}")
    gate_set = verify.task_gate_set(task)
    if gate_set == verify.CLIFFORD_T and any(g[0] == "RZ" for g in gates):
        sys.exit(f"{task['id']} takes Clifford+T gates only: synthesize the RZ gates first "
                 "(`check-rz` measures the error of the circuit before that)")
    if not task.get("mixtures") and any(g[0] == "MIX" for g in gates):
        sys.exit(f"{task['id']} does not admit mixtures: only the tasks with \"mixtures\": true take a MIX gate")
    n_qubits = 1 + max(q for g in gates for q in _gate_qubits(g)) if gates else task["target_qubits"]
    try:
        return verify.dumps_circuit(task["id"], max(n_qubits, qasm_qubits, task["target_qubits"]), gates, gate_set)
    except ValueError as exc:
        sys.exit(f"invalid circuit for {task['id']}: {exc}")


def _member_paths(family, given):
    """{label: path} from the --member LABEL=PATH options, one for every member of the family."""
    paths = {}
    for item in given:
        label, sep, path = item.partition("=")
        if not sep or not path:
            sys.exit(f"--member {item!r}: write it as LABEL=PATH")
        if label in paths:
            sys.exit(f"--member {label} is given twice")
        paths[label] = path
    want = [m["label"] for m in family["members"]]
    if set(paths) != set(want):
        sys.exit(f"{family['id']} needs one --member LABEL=PATH for each of: {', '.join(want)}")
    return paths


def _axes(task):
    """The ranked axes of a task: T gates, rotations over Clifford+Rz, block-encoding, or arithmetic."""
    if task.get("track") == verify.BLOCK_ENCODING_TRACK:
        return frontier.AXES["block-encoding"]
    if task.get("track") == verify.ARITHMETIC_TRACK:
        return frontier.AXES["arithmetic"]
    return frontier.AXES[verify.task_gate_set(task)]


def _figures(e):
    """The ranked figures of an entry, by name."""
    return {a: e["resources"][a] for a in frontier.axes_of(e)}


def _columns(e):
    """The ranked figures of an entry as printed: T or R for the count, D for the depth; on the block-encoding track
    alpha x T per use, the depth and the logical qubits; on the arithmetic track AND-count, AND-depth and ancillas."""
    count, depth, anc = frontier.vector(e)
    if "alpha_x_t" in e["resources"]:
        return f"aT={count:>12,.2f}  D={depth:>7,}  qubits={anc}"
    if "and_count" in e["resources"]:
        return f"AND={count:>8,}  D={depth:>7,}  anc={anc}"
    return f"{'T' if 't_count' in e['resources'] else 'R'}={count:>8,}  D={depth:>7,}  anc={anc}"


def _is_block(task):
    return task.get("track") == verify.BLOCK_ENCODING_TRACK


def _is_arith(task):
    return task.get("track") == verify.ARITHMETIC_TRACK


def _cells(task, ents):
    """The nested budget cells of a task: ancillas <= k up to its cap, or, on the block-encoding track, logical
    qubits <= k at each count an entry uses, as the board groups them (site/site_data.py, qubit_cells)."""
    if _is_block(task) or _is_arith(task):
        return _site_data().qubit_cells(ents)
    return frontier.cell_frontiers(ents, task["max_ancillas"])


def cmd_tasks(args):
    suite = verify.load_suite()
    family_ids = [f["id"] for f in suite.get("families", [])]
    by_target = _by_target(ROOT, suite, [t["id"] for t in suite["tasks"]] + family_ids)
    rows = []
    for meta in suite["tasks"]:
        tid = meta["id"]
        task, _ = verify.load_task(tid)
        ents = by_target[tid]
        fr = frontier.board_order(frontier.pareto_frontier(ents))
        rows.append({
            "task_id": tid,
            "track": meta["track"],
            "role": task["role"],
            # A block-encoding task has no target unitary, ancilla cap or time: its system qubits and delta instead.
            "target_qubits": task.get("target_qubits", task.get("system_qubits")),
            "max_ancillas": task.get("max_ancillas"),
            "t": task.get("t"),
            **({"delta": task["delta"]} if _is_block(task) else {}),
            "controlled": bool(task.get("controlled")),
            "entries": len(ents),
            **{f"best_{a}": min((e["resources"][a] for e in ents), default=None) for a in _axes(task)[:2]},
            "frontier_size": len(fr),
        })
    families = [{"family_id": f["id"], "track": f["track"], "role": f["role"],
                 "members": [{k: m[k] for k in ("label", "size", "scored", "task_id")} for m in f["members"]],
                 "entries": len(by_target[f["id"]])} for f in suite.get("families", [])]
    if args.json:
        print(json.dumps({"suite_version": suite["version"], "note": LOCAL_NOTE, "tasks": rows,
                          "families": families}, indent=1))
        return 0
    print(f"{'Task':<56} {'Role':<10} {'Q':>3} {'Anc':>3} {'t':>5} {'Best T':>9} {'Best D':>8} {'Entries':>7}")
    print("-" * 108)
    for r in rows:
        # Rotations for a Clifford+Rz task, marked R.
        rz, be, ar = "best_rotation_count" in r, "best_alpha_x_t" in r, "best_and_count" in r
        bt, bd = ((r["best_rotation_count"], r["best_rotation_depth"]) if rz else
                  (r["best_alpha_x_t"], r["best_t_depth"]) if be else
                  (r["best_and_count"], r["best_and_depth"]) if ar else
                  (r["best_t_count"], r["best_t_depth"]))
        # alpha x T per use, marked aT, on the block-encoding track; ANDs marked A on arithmetic.
        bt = "-" if bt is None else f"aT {bt:,.0f}" if be else f"A {bt:,}" if ar else f"{'R ' if rz else ''}{bt:,}"
        bd = "-" if bd is None else f"{bd:,}"
        anc = "-" if r["max_ancillas"] is None else r["max_ancillas"]
        t = f"d={r['delta']}" if be else "-" if r["t"] is None else r["t"]
        print(f"{r['task_id']:<56} {r['role']:<10} {r['target_qubits']:>3} {anc:>3} "
              f"{t:>5} {bt:>9} {bd:>8} {r['entries']:>7}")
    for f in families:
        print(f"\nFamily {f['family_id']} ({f['role']}, {f['entries']} entries)")
        for m in f["members"]:
            print(f"  {m['label']:<16} {m['size']:>3} qubits  {'scored' if m['scored'] else 'shown only':<10}  {m['task_id']}")
    print(f"\n({LOCAL_NOTE})")
    return 0


def _print_sizes(sizes):
    """The ranked figures of a family entry, one line per size."""
    for s in sizes:
        r = s["resources"]
        count, depth, _ = frontier.objectives(r)
        print(f"    {s['size']:>3} qubits  {'T' if count == 't_count' else 'R'}={r[count]:>8,}  D={r[depth]:>7,}  "
              f"anc={r['ancillas']}"
              + ("" if s["scored"] else "  (not scored)"))


def _family_frontier(family_id, as_json):
    ents = _scan_family_entries(ROOT, family_id)
    fr = frontier.board_order(frontier.pareto_frontier(ents))
    if as_json:
        print(json.dumps({"family_id": family_id, "note": LOCAL_NOTE,
                          "frontier": [{k: e[k] for k in ("submission_id", "baseline", "sizes")} for e in fr]}, indent=1))
        return 0
    print(f"Family: {family_id}\n({LOCAL_NOTE})\n\nPareto frontier over every scored size:")
    if not fr:
        print("  (no entries)")
    for e in fr:
        print(f"  {e['submission_id']}{' [baseline]' if e['baseline'] else ''}")
        _print_sizes(e["sizes"])
    return 0


def cmd_frontier(args):
    if args.task_id in _family_ids():
        return _family_frontier(args.task_id, args.json)
    task, _ = _load_task_or_exit(args.task_id)
    ents = _scan_task_entries(ROOT, task_id=task["id"]).get(task["id"], [])
    fr = frontier.board_order(frontier.pareto_frontier(ents))
    cells = _cells(task, ents)
    if args.json:
        payload = {
            "task_id": task["id"],
            "role": task["role"],
            "target_qubits": task.get("target_qubits", task.get("system_qubits")),
            "max_ancillas": task.get("max_ancillas"),
            "note": LOCAL_NOTE,
            "frontier": [
                {
                    "submission_id": e["submission_id"],
                    "baseline": e["baseline"],
                    **_figures(e),
                }
                for e in fr
            ],
            "cells": {
                str(k): [
                    {
                        "submission_id": e["submission_id"],
                        "baseline": e["baseline"],
                        **_figures(e),
                    }
                    for e in cell_ents
                ]
                for k, cell_ents in cells.items()
            },
        }
        print(json.dumps(payload, indent=1))
        return 0
    if _is_block(task):
        print(f"Task: {task['id']} ({task['role']}, {task['system_qubits']} system qubits, delta={task['delta']})")
    else:
        print(f"Task: {task['id']} ({task['role']}, {task['target_qubits']}q, max_ancillas={task['max_ancillas']})")
    print(f"({LOCAL_NOTE})")
    print(f"\nOverall Pareto frontier ({', '.join(frontier.AXIS_NAME[a] for a in _axes(task))}):")
    if not fr:
        print("  (no entries)")
    else:
        for e in fr:
            print(f"  {e['submission_id']:<42} {_columns(e)}{' [baseline]' if e['baseline'] else ''}")
    budget = "logical qubits" if _is_block(task) else "ancillas"
    print(f"\nNested {'qubit' if _is_block(task) else 'ancilla'} cells:")
    for k, cell_ents in cells.items():
        print(f"  {budget} <= {k}:")
        if not cell_ents:
            print("    (empty)")
            continue
        for e in cell_ents:
            print(f"    {e['submission_id']:<40} {_columns(e)}")
    return 0


def significance_points(task_id, entries):
    """The points a new entry on the task is measured against: the baselines and the significant records.

    Replays the entries in merge order, as the board does (see verify/frontier.py).
    """
    task, _ = verify.load_task(task_id)
    entries = [{**e, "task_role": task["role"]} for e in entries]
    suite = verify.load_suite()
    start, merged = frontier.merge_sequence(entries, _site_data()._git_added_order(ROOT))
    _, points = frontier.replay(start, merged, suite["significance_bar"], rule_for_entry=_rule_lookup(ROOT, suite))
    return frontier.board_order(points)


def next_rule(root, suite):
    """The significance rule an entry merged next is judged by: the one in force after every rule boundary."""
    return _rule_lookup(root, suite)({"submission_id": None})


def _merge_sorted(entries, order):
    """The entries that are not baselines, in merge order as the board sorts them (site/site_data.py, load_board).

    `order` lists ids oldest first, from main's first-parent history; an id it lacks goes last, by id.
    """
    index = {sid: i for i, sid in enumerate(order)}
    return sorted((e for e in entries if not e["baseline"]),
                  key=lambda e: (index.get(e["submission_id"], len(index)), e["submission_id"]))


def targets(entries, points, max_ancillas, bar, *, cells=None, rule=None):
    """What a new entry has to reach, per ancilla budget k.

    `advance` lists the frontier with ancillas <= k: a circuit with k ancillas
    moves the frontier unless one of these matches or beats it on both axes.
    `significant` lists boxes: T-count and T-depth at or under both limits
    clears the bar against `witness`. `sure` says the whole box also moves the
    frontier; if it is false, a circuit in the box still has to be checked
    against `advance`. `rule` is the significance rule the new entry is judged by
    (`next_rule`); under `eps_dominance_5`, as on the arithmetic track, a box has a
    limit on all three axes (`_arith_boxes`).
    """
    bar = frontier.exact_bar(bar)
    out = {}
    cells = frontier.cell_frontiers(entries, max_ancillas) if cells is None else cells
    arith = rule == "eps_dominance_5" or any(frontier.axes_of(p) == frontier.ARITHMETIC_AXES for p in points)
    for k, cell in cells.items():
        boxes = []
        for p in points:
            t, d, anc = frontier.vector(p)
            count, depth, _ = frontier.axes_of(p)
            if anc > k:
                continue
            if arith:
                boxes += _arith_boxes(p, points, cell, bar)
                continue
            for axis, max_t, max_d in ((count, (1 - bar) * Fraction(t), (1 + bar) * d),
                                       (depth, (1 + bar) * Fraction(t), (1 - bar) * d)):
                corner = (_floor(max_t, double=isinstance(t, float)), int(max_d), k)
                boxes.append({"axis": axis, f"max_{count}": corner[0], f"max_{depth}": corner[1],
                              "witness": p["submission_id"],
                              "sure": not any(frontier.weakly_dominates(frontier.vector(e), corner) for e in cell)})
        out[k] = {"advance": [{"submission_id": e["submission_id"], **_figures(e)} for e in cell], "significant": boxes}
    return out


def _arith_boxes(p, points, cell, bar):
    """The eps-dominance boxes against one point of the arithmetic track (verify/frontier.py,
    significance_verdict): at or under `p` on all three axes, and at or under (1 - bar) x p on one of them.

    `sure` says every circuit in the box is significant and moves the frontier: no significance point lies within
    the bar of the box's corner on all three axes (if none does at the corner, none does anywhere in the box), and
    no entry of the cell matches or beats the corner.
    """
    v = frontier.vector(p)
    names = frontier.axes_of(p)
    boxes = []
    for i, axis in enumerate(names):
        corner = tuple(_floor((1 - bar) * Fraction(x), double=isinstance(x, float)) if j == i else x
                       for j, x in enumerate(v))
        if corner[i] >= v[i]:
            continue  # a figure too small to be cut by the bar
        near = any(all(Fraction(q) <= (1 + bar) * c for q, c in zip(frontier.vector(o), corner)) for o in points)
        boxes.append({"axis": axis, **{f"max_{a}": c for a, c in zip(names, corner)},
                      "witness": p["submission_id"],
                      "sure": not near and not any(frontier.weakly_dominates(frontier.vector(e), corner)
                                                   for e in cell)})
    return boxes


def cmd_targets(args):
    suite = verify.load_suite()
    if args.task_id in _family_ids():
        sys.exit("targets covers single tasks only; `frontier` shows a family's entries at each size")
    wanted = [_load_task_or_exit(args.task_id)[0]["id"]] if args.task_id else [t["id"] for t in suite["tasks"]]
    by_task = _scan_task_entries(ROOT, task_id=args.task_id)
    rule = next_rule(ROOT, suite)
    result = []
    for tid in wanted:
        task, _ = verify.load_task(tid)
        points = significance_points(tid, by_task[tid]) if task["role"] == "scored" else []
        cells = _cells(task, by_task[tid]) if (_is_block(task) or _is_arith(task)) else None
        result.append({"task_id": tid, "role": task["role"],
                       "cells": targets(by_task[tid], points, task.get("max_ancillas"), suite["significance_bar"],
                                        cells=cells, rule=rule)})
    if args.json:
        print(json.dumps({"significance_bar": suite["significance_bar"], "note": LOCAL_NOTE, "tasks": result}, indent=1))
        return 0
    print(f"({LOCAL_NOTE})")
    for r in result:
        print(f"\n{r['task_id']} ({r['role']})")
        count, depth, width = _axes(verify.load_task(r["task_id"])[0])
        letter = {"t_count": "T", "alpha_x_t": "aT", "and_count": "AND"}.get(count, "R")
        name = f"{frontier.AXIS_NAME[count]} or {frontier.AXIS_NAME[depth]}"
        unit = "logical qubits" if count == "alpha_x_t" else "ancillas"
        budgets = list(r["cells"])
        for i, (k, cell) in enumerate(r["cells"].items()):
            if i and cell == r["cells"][budgets[i - 1]]:
                continue
            if count in ("alpha_x_t", "and_count"):  # one cell per count an entry uses
                print(f"  at most {k} {unit}")
            else:
                same = next((j for j in budgets[k + 1:] if r["cells"][j] != cell), budgets[-1] + 1) - 1
                print(f"  {k} {unit}" if same == k else f"  {k} to {same} {unit}")
            print(f"    to move the frontier, beat each of these on {name}:")
            for e in cell["advance"]:
                print(f"      {letter}={_num(e[count]):>7}  D={e[depth]:>7,}  {e['submission_id']}")
            three = any(f"max_{width}" in b for b in cell["significant"])  # eps-dominance boxes
            if cell["significant"]:
                print("    for a significant record, reach "
                      + ("all three limits" if three else "both limits") + " of any line:")
            for b in cell["significant"]:
                if three:  # eps-dominance: all three limits, and no point within the bar
                    print(f"      {letter}<={_num(b[f'max_{count}']):>6}  D<={b[f'max_{depth}']:>6,}  "
                          f"{'q' if width == 'logical_qubits' else 'anc'}<={b[f'max_{width}']:>5,}  against {b['witness']}"
                          + ("" if b["sure"] else "  (and move the frontier, with no entry within the bar)"))
                    continue
                print(f"      {letter}<={_num(b[f'max_{count}']):>6}  D<={b[f'max_{depth}']:>6,}  against {b['witness']}"
                      + ("" if b["sure"] else "  (and move the frontier)"))
    return 0


def _floor(q, *, double=False):
    """The largest figure at or under the exact limit `q`, a positive Fraction: an integer, or for alpha x T per use,
    which is compared exactly as a double, the largest double."""
    if not double:
        return int(q)  # q is positive, so int() rounds down
    x = float(q)
    return math.nextafter(x, 0.0) if Fraction(x) > q else x


def _num(v):
    """A ranked figure as printed: an integer with its thousands, alpha x T per use to two decimals."""
    return f"{v:,.2f}" if isinstance(v, float) else f"{v:,}"


def _training_regime(root, sid):
    """What an entry's submission.json declares as its training regime, or None."""
    try:
        env = json.loads((pathlib.Path(root) / "submissions" / sid / verify.ENVELOPE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return env.get("training_regime") if isinstance(env, dict) else None


def merge_indexes(root, suite, order):
    """{id: place in merge order} for every committed entry that is not a baseline, counted as the board counts."""
    ids = [{"submission_id": d.name, "baseline": d.name in suite["baselines"]} for d in _committed_dirs(root)]
    return {e["submission_id"]: i for i, e in enumerate(_merge_sorted(ids, order))}


def _rule_lookup(root, suite):
    """Merge-position significance rule lookup matching site/site_data.py."""
    site_dir = str(ROOT / "site")
    if site_dir not in sys.path:
        sys.path.insert(0, site_dir)
    import site_data  # noqa: E402
    return site_data.significance_rule_lookup(root, suite)


def history(target_id, entries, merge_index, order, suite, *, root=ROOT, without=()):
    """Every entry of one task or family with its level, replayed in merge order by the board's `frontier.replay`.

    `entries` are the target's committed entries, from `_by_target`, `order` is main's first-parent order of
    submission ids, and `merge_index` comes from `merge_indexes`. As on the board (site/site_data.py, load_board),
    `frontier.merge_sequence` puts every entry in merge order, baselines included, so a baseline judges only the
    entries merged after it; a baseline is a record when it is on the final frontier. The rows list the baselines
    by id, then the other entries in merge order. The baselines in `without` are left out: a what-if replay for
    testing a rule, never an input to the board.
    """
    family = next((f for f in suite.get("families", []) if f["id"] == target_id), None)
    role = family["role"] if family else verify.load_task(target_id)[0]["role"]
    entries = [{**e, "task_role": role} for e in entries if e["submission_id"] not in without]
    bases = sorted((e for e in entries if e["baseline"]), key=lambda e: e["submission_id"])
    subs = sorted((e for e in entries if not e["baseline"]), key=lambda e: merge_index[e["submission_id"]])
    rule_for_entry = _rule_lookup(root, suite)
    levels, sig_frontier = frontier.replay(*frontier.merge_sequence(entries, order), suite["significance_bar"],
                                           rule_for_entry=rule_for_entry)
    final = frontier.pareto_frontier(bases + subs)
    on_frontier = {e["submission_id"] for e in final}
    regime = {e["submission_id"]: _training_regime(root, e["submission_id"]) for e in bases + subs}
    rows = []
    for e in bases + subs:
        sid = e["submission_id"]
        lv = None if e["baseline"] else levels[sid]
        rows.append({
            "submission_id": sid,
            "baseline": e["baseline"],
            "merge_index": None if e["baseline"] else merge_index[sid],
            "training_regime": regime[sid],
            **({"sizes": e["sizes"]} if "sizes" in e else _figures(e)),
            "level": lv["level"] if lv else ("record" if sid in on_frontier else "valid"),
            "board_advancing": bool(lv and lv["board_advancing"]),
            "witness": lv["significance_witness"] if lv else None,
            "advances_by": lv["advances_by"] if lv else [],
            "witnesses": lv.get("witnesses", {}) if lv else {},
            **({"advances_at": lv["advances_at"]} if lv and "advances_at" in lv else {}),
            "reason": lv["reason"] if lv else None,
        })
    merged = [r for r in rows if not r["baseline"]]
    significant = [r for r in merged if r["level"] == "significant_record"]
    summary = {
        "entries": len(merged),
        "baselines": len(bases),
        "significant_records": len(significant),
        "significant_records_general": sum(r["training_regime"] == "general" for r in significant),
        "entries_general": sum(r["training_regime"] == "general" for r in merged),
        "frontier": [e["submission_id"] for e in frontier.board_order(final)],
        "significance_frontier": [e["submission_id"] for e in frontier.board_order(sig_frontier)],
    }
    if family is None:
        # The comparison the board prints beside the frontier, from its own helper; it ranks nothing.
        axes = _axes(verify.load_task(target_id)[0])
        site_data = _site_data()

        def cheapest(pool):
            board = {"baselines": [], "submissions": [{"receipt": e, "baseline": e["baseline"],
                                                       "envelope": {"training_regime": regime[e["submission_id"]]}}
                                                      for e in pool]}
            return {a: {"submission_id": e["receipt"]["submission_id"], **_figures(e["receipt"])}
                    for a, e in site_data.cheapest_reference(board, axes).items()}
        summary["cheapest_baseline"] = cheapest(bases)
        summary["cheapest_general"] = cheapest([e for e in subs if regime[e["submission_id"]] == "general"])
    return {"target_id": target_id, "kind": "family" if family else "task", "role": role,
            **({"without": sorted(without)} if without else {}), "entries": rows, "summary": summary}


def _history_figures(r):
    """An entry's ranked figures on one line: for a family, at each scored size."""
    if "sizes" not in r:
        return _columns({"resources": r})
    return "  ".join(f"{s['size']}q {_columns(s)}" for s in r["sizes"] if s["scored"])


def cmd_history(args):
    suite = verify.load_suite()
    families = [f["id"] for f in suite.get("families", [])]
    wanted = [t["id"] for t in suite["tasks"]] + families
    if args.task_id:
        if args.task_id not in wanted:
            sys.exit(f"unknown task or family id: {args.task_id} (see `synth.py tasks`)")
        wanted = [args.task_id]
    without = set(args.without)
    unknown = sorted(without - set(suite["baselines"]))
    if unknown:
        sys.exit(f"--without takes baseline ids only, not: {', '.join(unknown)}")
    root = pathlib.Path(ROOT)
    rev = _merged_rev(root)
    warnings = _history_warnings(root, rev)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    order, _ = _site_data()._git_submission_history(root, rev)
    index = merge_indexes(root, suite, order)
    by_target = _by_target(root, suite, wanted)
    result = [history(t, by_target[t], index, order, suite, root=root, without=without) for t in wanted]
    note = LOCAL_NOTE + ("; --without gives a what-if replay, which the board never uses" if without else "")
    if args.json:
        print(json.dumps({"significance_bar": suite["significance_bar"], "note": note, "warnings": warnings,
                          "targets": result}, indent=1))
        return 0
    print(f"({note})")
    for h in result:
        s = h["summary"]
        print(f"\n{h['target_id']} ({h['kind']}, {h['role']})"
              + (f", without {', '.join(h['without'])}" if h.get("without") else ""))
        if not h["entries"]:
            print("  (no entries)")
        for r in h["entries"]:
            place = "base" if r["baseline"] else f"#{r['merge_index'] + 1:>3}"  # numbered from 1, as on the board
            print(f"  {place}  {r['submission_id']}  ({'baseline' if r['baseline'] else r['training_regime'] or 'regime not declared'})")
            level = r["level"].replace("_", " ") + (", board-advancing" if r["board_advancing"] else "")
            if r["witness"]:
                level += f", against {r['witness']} on {', '.join(frontier.AXIS_NAME[a] for a in r['advances_by'])}"
            print(f"        {_history_figures(r)}  {level}")
        print(f"  {s['significant_records']} significant records ({s['significant_records_general']} declare general); "
              f"{s['entries_general']} of {s['entries']} entries declare general")
        print(f"  frontier: {', '.join(s['frontier']) or '(empty)'}")
        for key, label in (("cheapest_baseline", "cheapest baseline"), ("cheapest_general", "cheapest general entry")):
            if key in s:
                print(f"  {label}: " + ("; ".join(f"{frontier.AXIS_NAME[a]} {p['submission_id']} ({_num(p[a])})"
                                                   for a, p in s[key].items()) or "(none)"))
    return 0


def _recipe(root, sid):
    """recipes/<sid>.py if the entry has a recipe, counted as the board counts them, else None."""
    path = pathlib.Path(root) / "recipes" / f"{sid}.py"
    return path if sid != "rebuild" and path.is_file() else None  # recipes/rebuild.py runs the recipes


def _rebuild():
    sys.path.insert(0, str(HERE.parent / "recipes"))
    import rebuild
    return rebuild


def recipe_input(built):
    """(file name, data) of what a recipe built, as `new` takes it: a gate list (--gates) or a formula (--formula)."""
    import certified
    if isinstance(built, certified.Segmented):
        data = {"segments": [{"share": certified.share_text(share), "steps": seg.steps, "order": seg.order,
                              "factors": _factors_json(certified, seg)} for share, seg in built.segments]}
        if built.has_blocks():
            data["blocks"] = _blocks_json(certified, built.blocks)
        return "formula.json", data
    if isinstance(built, certified.Formula):
        data = {"steps": built.steps, "order": built.order,
                "factors": [[[certified.string_text(x, z), c, word] for x, z, c, word in factor]
                            for factor in built.factors]}
        if built.has_blocks():
            data["blocks"] = [{"qubits": b.n, "ancillas": b.m,
                               "terms": [[certified.string_text(x, z), c] for x, z, c in b.terms],
                               "gates": [list(g) for g in b.gates]} for b in built.blocks]
            for factor, placed in zip(data["factors"], built.placements):
                factor += [{"block": k, "qubits": list(s), "ancillas": list(a)} for k, s, a in placed]
        return "formula.json", data
    return "gates.json", built[1]


def _factors_json(certified, formula):
    """The factors of a formula as --formula takes them: terms, then placements."""
    return [[[certified.string_text(x, z), c, certified.word_text(word)] for x, z, c, word in factor]
            + [{"block": k, "qubits": list(s), "ancillas": list(a)} for k, s, a in placed]
            for factor, placed in zip(formula.factors, formula.placements)]


def _blocks_json(certified, blocks):
    return [{"qubits": b.n, "ancillas": b.m, "terms": [[certified.string_text(x, z), c] for x, z, c in b.terms],
             "gates": [list(g) for g in b.gates]} for b in blocks]


def build_folder(folder):
    """Run `folder`/recipe.py and write its gates.json or formula.json there. Returns (task, path written)."""
    task, built = _rebuild().build(pathlib.Path(folder) / "recipe.py")
    name, data = recipe_input(built)
    path = pathlib.Path(folder) / name
    path.write_text(json.dumps(data) + "\n", encoding="utf-8")
    return task, path


_START_BUILD = '''"""Run recipe.py and write {output}, which `synth.py new` takes with {flag}.

    uv run --frozen python {build}

`synth.py start` copied recipe.py from recipes/{sid}.py, the recipe of submissions/{sid}/.
"""

import pathlib
import sys

sys.path.insert(0, {cli!r})
import synth  # noqa: E402

task, path = synth.build_folder(pathlib.Path(__file__).resolve().parent)
print(f"wrote {{path}} for {{task['id']}}")
'''


def _figure_words(e):
    """An entry's ranked figures in words, such as "T-count 2,324, T-depth 550, ancillas 1"."""
    return ", ".join(f"{frontier.AXIS_NAME[a]} {v:,}" for a, v in _figures(e).items())


def _start_readme(task, e, env, note, dest, output):
    sid, flag = e["submission_id"], "--formula" if output == "formula.json" else "--gates"
    lines = [
        f"# Starting from {sid}",
        "",
        f"`synth.py start` copied `recipes/{sid}.py`, which rebuilds the entry `submissions/{sid}/` of `{task['id']}`.",
        "",
        f"- **Figures:** {_figure_words(e)}",
        f"- **Method:** {env['method']['name']}",
        f"- **Training regime:** {env.get('training_regime') or 'not declared'}",
        f"- **Write-up:** {f'`notes/{sid}.md` in the repository' if note else 'none'}",
        "",
        "## Next steps",
        "",
        f"1. Change `recipe.py`, then run `build.py` from the repository root. It writes `{output}`:",
        "",
        "   ```sh",
        f"   uv run --frozen python {dest / 'build.py'}",
        "   ```",
        "",
        "2. Check the result without writing anything, with your own id, login, method and regime:",
        "",
        "   ```sh",
        f"   uv run --frozen python cli/synth.py new {task['id']} my-entry {flag} {dest / output} \\",
        "     --author @you --method \"what you changed\" --training-regime instance_specific --dry-run",
        "   ```",
        "",
        f"Until `recipe.py` changes, it rebuilds {sid} byte for byte, so `new` reports a duplicate. If you build on it, "
        "say so in your entry's note.",
    ]
    return "\n".join(lines) + "\n"


def _input_text(task, path):
    """circuit.txt as `new` writes it from the gates.json or formula.json at `path`."""
    if path.name == "formula.json":
        return _formula_text(task, path)
    return _circuit_text(task, *_load_gates(path, qasm=False))


def _note(root, sid):
    path = pathlib.Path(root) / "notes" / f"{sid}.md"
    return path if path.is_file() else None


def cmd_start(args):
    if len(args.where) > 2:
        sys.exit("usage: synth.py start <task id> [<entry id>] <folder>")
    entry_id, folder = args.where if len(args.where) == 2 else (None, args.where[0])
    suite = verify.load_suite()
    if args.task_id in _family_ids():
        sys.exit("start covers single tasks: the recipes under recipes/ rebuild single-task entries")
    if args.task_id not in {t["id"] for t in suite["tasks"]}:
        sys.exit(f"unknown task id: {args.task_id} (see `synth.py tasks`)")
    task, _ = verify.load_task(args.task_id)
    entries = _scan_task_entries(ROOT, task_id=task["id"])[task["id"]]
    on_frontier = frontier.board_order(frontier.pareto_frontier(entries))
    if entry_id:
        e = next((x for x in entries if x["submission_id"] == entry_id), None)
        if e is None:
            sys.exit(f"{entry_id} is not a committed entry of {task['id']} (see `synth.py frontier {task['id']}`)")
        if not _recipe(ROOT, entry_id):
            note = _note(ROOT, entry_id)
            sys.exit(f"{entry_id} has no recipe under recipes/; "
                     + (f"notes/{entry_id}.md says how it was built" if note else "it has no note either"))
        if e not in on_frontier:
            print(f"note: {entry_id} is not on the frontier of {task['id']}")
    else:
        with_recipe = [x for x in on_frontier if _recipe(ROOT, x["submission_id"])]
        if not with_recipe:
            print(f"No frontier entry of {task['id']} has a recipe under recipes/. Their notes say how they were built:")
            for x in on_frontier:
                note = _note(ROOT, x["submission_id"])
                print(f"  {x['submission_id']:<42} {f'notes/{note.name}' if note else 'no note'}")
            return 1
        e = with_recipe[0]  # board order: the lowest T-count first
    sid = e["submission_id"]
    dest = pathlib.Path(folder).resolve()
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        sys.exit(f"{dest} already exists and is not an empty folder")
    dest.mkdir(parents=True, exist_ok=True)
    output = "formula.json" if task.get("check") == "bound" else "gates.json"
    env = json.loads((ROOT / "submissions" / sid / verify.ENVELOPE_FILE).read_text(encoding="utf-8"))
    shutil.copyfile(_recipe(ROOT, sid), dest / "recipe.py")
    (dest / "build.py").write_text(_START_BUILD.format(
        output=output, flag="--formula" if output == "formula.json" else "--gates", build=dest / "build.py", sid=sid,
        cli=str(HERE)), encoding="utf-8")
    (dest / "README.md").write_text(_start_readme(task, e, env, _note(ROOT, sid), dest, output), encoding="utf-8")
    print(f"copied recipes/{sid}.py, the recipe of {sid} ({_figure_words(e)}), into {dest}, with build.py "
          "and README.md")
    if args.no_check:
        print("not checked (--no-check): build.py has not been run")
        return 0
    print("checking that it reproduces the entry: running the recipe, then the verifier...", flush=True)
    _, path = build_folder(dest)
    text = _input_text(task, path)
    if text.encode("ascii") != (ROOT / "submissions" / sid / verify.CIRCUIT_FILE).read_bytes():
        print(f"FAILED: {path.name} does not rebuild submissions/{sid}/{verify.CIRCUIT_FILE} byte for byte")
        return 1
    with tempfile.TemporaryDirectory(prefix="synth-start-") as stage:
        staged = pathlib.Path(stage) / sid
        staged.mkdir()
        (staged / verify.CIRCUIT_FILE).write_text(text, encoding="ascii")
        shutil.copyfile(ROOT / "submissions" / sid / verify.ENVELOPE_FILE, staged / verify.ENVELOPE_FILE)
        r = verify.verify_submission_dir(staged)
    if not r["passed"]:
        print(f"FAILED: the rebuilt circuit does not verify: {r['reason']}")
        return 1
    print(f"reproduced {sid} byte for byte, and it passes (dry run, nothing written): {verify.figures(r)}")
    print(f"wrote {path}; {dest / 'README.md'} says what to run next")
    return 0


def _site_data():
    sys.path.insert(0, str(HERE.parent / "site"))
    import site_data
    return site_data


def _merged_rev(root):
    """The newest commit of the upstream main that this checkout contains, or HEAD if no such ref is known.

    On a branch, HEAD's own history would list unmerged entries, and would date
    everything a merge of main brought in by that merge.
    """
    remote = default_upstream_remote(root)
    for ref in dict.fromkeys((f"{remote}/main", "origin/main")):
        if _ref_exists(root, ref):
            proc = subprocess.run(["git", "-C", str(root), "merge-base", "HEAD", f"refs/remotes/{ref}"],
                                  capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                return proc.stdout.strip()
    return "HEAD"


def _history_warnings(root, rev):
    """Why the merge order and dates read from `rev` cannot be relied on, if they cannot."""
    if not (root / ".git").exists():
        return ["not a git checkout: there is no merge history to read"]
    warnings = []
    if rev == "HEAD":
        warnings.append("no upstream main has been fetched, so this reads the history of HEAD, which may list "
                        "entries that are not merged")
    if _site_data()._git_is_shallow(root):
        warnings.append("this is a shallow clone, so merge dates are unknown and the order may be wrong; "
                        "`git fetch --unshallow` gets the full history")
    return warnings


def _recent_submissions(root, limit, rev):
    """The last `limit` merged entries, newest first, with their figures and what they declare."""
    order, times = _site_data()._git_submission_history(root, rev)
    suite = verify.load_suite()
    dirs = [d for d in (root / "submissions" / sid for sid in reversed(order))
            if verify.SUBMISSION_ID_RE.fullmatch(d.name) and not d.is_symlink() and d.is_dir()]  # the rest were retired
    found = []
    while dirs and len(found) < limit:
        batch, dirs = dirs[:limit - len(found)], dirs[limit - len(found):]
        figures = entry_figures.figures(batch, suite)
        found += [(d, figures[d.name]) for d in batch if d.name in figures]
    rows = []
    for d, e in found:
        env = json.loads((d / verify.ENVELOPE_FILE).read_text(encoding="utf-8"))
        rows.append({
            "submission_id": d.name,
            "merged_at": times.get(d.name, {}).get("merged_at"),
            **({"family_id": e["family_id"], "sizes": e["sizes"]} if "sizes" in e
               else {"task_id": e["task_id"], **_figures(e)}),
            "baseline": e["baseline"],
            "method": env["method"]["name"],
            "training_regime": env.get("training_regime"),
        })
    return rows


def _section(body, heading):
    """The text under a level-2 heading of a fieldnote, or None. Headings inside code fences do not count."""
    found, fenced = None, False
    for line in body.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and re.match(r"##?\s", line):
            if found is not None:
                break
            if line[2:].strip().lower() == heading.lower():
                found = []
                continue
        if found is not None:
            found.append(line)
    return "\n".join(found).strip() or None if found is not None else None


def _fieldnotes(root):
    """The committed fieldnotes, newest first, as the board reads them."""
    proc = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "fieldnotes/"],
                          capture_output=True, text=True, check=False)
    tracked = set(proc.stdout.split("\0")) if proc.returncode == 0 else None
    return [{"path": n["path"], "title": n["meta"].get("title") or n["slug"], "date": n["meta"].get("date"),
             "author": n["meta"].get("author"), "tasks": frontmatter.task_ids(n["meta"]), "body": n["body"]}
            for n in _site_data()._load_fieldnotes(root) if tracked is None or n["path"] in tracked]


def cmd_recent(args):
    root = pathlib.Path(ROOT)
    rev = _merged_rev(root)
    warnings = _history_warnings(root, rev)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    subs = _recent_submissions(root, args.limit, rev)
    notes = [{k: v for k, v in n.items() if k != "body"} for n in _fieldnotes(root)[:args.limit]]
    if args.json:
        print(json.dumps({"note": LOCAL_NOTE, "warnings": warnings, "submissions": subs, "fieldnotes": notes}, indent=1))
        return 0
    print(f"({LOCAL_NOTE})\n\nRecently merged submissions, newest first:")
    if not subs:
        print("  (none in this checkout's git history)")
    for r in subs:
        print(f"  {(r['merged_at'] or '')[:10] or 'date unknown'}  {r['submission_id']}{' [baseline]' if r['baseline'] else ''}")
        print(f"    {r.get('family_id') or r['task_id']}")
        if "sizes" in r:
            _print_sizes(r["sizes"])
        else:
            print("    " + _columns({"resources": {k: r[k] for k in (*frontier.AXES["clifford+t"],
                                                                     *frontier.AXES["clifford+rz"]) if k in r}}))
        print(f"    {r['method']} ({r['training_regime'] or 'training regime not declared'})")
    print("\nRecent fieldnotes, newest first:")
    if not notes:
        print("  (none)")
    for n in notes:
        print(f"  {n['date'] or 'no date'}  {n['title']}\n    {n['path']}")
    return 0


def _related_tasks(task_id):
    """The ids a fieldnote on `task_id` may name: a family and its members count as one subject."""
    suite = verify.load_suite()
    if task_id in {t["id"] for t in suite["tasks"]}:
        return {task_id}
    for f in suite.get("families", []):
        members = {m["task_id"] for m in f["members"]}
        if task_id == f["id"]:
            return {task_id} | members
        if task_id in members:
            return {task_id, f["id"]}
    sys.exit(f"unknown task or family id: {task_id} (see `synth.py tasks`)")


def cmd_negatives(args):
    related = _related_tasks(args.task) if args.task else None
    rows = []
    for n in _fieldnotes(pathlib.Path(ROOT)):
        # A note that names no task is about the whole suite, so it is never filtered out.
        if related and n["tasks"] and not related & set(n["tasks"]):
            continue
        body = n.pop("body")
        rows.append({**n, "outcome": _section(body, "Outcome"),
                     "retry": _section(body, "What would make a retry worthwhile")})
    if related:
        rows.sort(key=lambda r: not r["tasks"])  # stable: notes naming the task first, each group newest first
    if args.json:
        print(json.dumps({"task": args.task, "fieldnotes": rows}, indent=1))
        return 0
    if not rows:
        print("(no fieldnotes)")
    for r in rows:
        print(f"{r['date'] or 'no date'}  {r['title']}\n  {r['path']}")
        print(f"  tasks: {', '.join(r['tasks']) or 'none named (whole suite)'}")
        for label, text in (("outcome", r["outcome"]), ("worth a retry if", r["retry"])):
            print(f"  {label}:")
            print("\n".join(f"    {line}" if line else "" for line in (text or "(no such section; read the note)").splitlines()))
        print()
    return 0


def _positive_int(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def cmd_check_rz(args):
    import check_rz  # here, not at the top: it needs scipy, which the other subcommands never load

    if args.task_id in _family_ids():
        members = verify.load_family(verify.load_suite(), args.task_id)["members"]
        sys.exit(f"{args.task_id} is a family: check one member at a time, by its task id:\n"
                 + "\n".join(f"  {m['task_id']}" for m in members))
    gates, qasm_qubits = _load_gates(args.qasm or args.gates, qasm=bool(args.qasm), rotations=True)
    try:
        task, _ = verify.load_task(args.task_id)
        result = check_rz.check(task, gates, qasm_qubits)
    except ValueError as e:
        if args.json:
            print(json.dumps({"check": "pre-synthesis", "task_id": args.task_id, "within_epsilon": None,
                              "reason": str(e)}, indent=1))
        else:
            print(f"cannot check this circuit: {e}")
        return 1
    print(json.dumps(result, indent=1) if args.json else check_rz.describe(result))
    return 0 if result["within_epsilon"] else 1


def cmd_import_qasm(args):
    raw = _read_input(args.qasm)
    try:
        n_qubits, gates = qasm_import.parse_qasm2(raw)
    except ValueError as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    rendered = json.dumps(gates) + "\n"
    if args.out:
        out_path = pathlib.Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"wrote {len(gates)} gates on {n_qubits} qubits to {out_path}")
    else:
        sys.stdout.write(rendered)
    return 0


def _formula_text(task, path):
    """The canonical formula file from JSON {"steps", "order", "factors": [[[string, coefficient, word], ...], ...]}.

    A string is written like "X3Y4" and a word over H S s X Y Z T t, as in the file (verify/certified.py). With
    local blocks ("synthesis-formula 2"), the JSON also has "blocks": [{"qubits": n, "ancillas": m, "terms":
    [[string on qubits 0 .. n - 1, coefficient], ...], "gates": [["H", 0], ["CNOT", 0, 1], ...]}, ...], and a factor
    may also hold placements {"block": index, "qubits": [...], "ancillas": [...]}. The file lists a factor's terms
    before its placements, numbers the blocks in the order they are first placed, and sorts each block's terms.
    With segments ("synthesis-formula 3"), "segments": [{"share": "1/3", "steps", "order", "factors"}, ...] takes
    the place of steps, order and factors, and any blocks are shared by every segment.
    """
    import certified
    import envelope_schema
    data = json.loads(pathlib.Path(path).read_text())
    problems = envelope_schema.errors(data, envelope_schema.load("formula_input.schema.json"))
    if problems:
        sys.exit(f"{path}: " + "; ".join(problems[:5]) + " (schemas/formula_input.schema.json)")
    try:
        if "segments" in data:
            text = certified.dumps(task["id"], _segmented_formula(certified, data))
        elif not data.get("blocks"):
            lines = [certified.MAGIC, f"task {task['id']}", f"steps {data['steps']}", f"order {data['order']}"]
            for factor in data["factors"]:
                lines.append("factor")
                lines += [f"{string} {float(c)!r} {word or '-'}" for string, c, word in factor]
            text = "\n".join(lines) + "\n"
        else:
            text = certified.dumps(task["id"], _block_formula(certified, data))
        certified.parse(text, path)
    except (ValueError, KeyError, TypeError, IndexError) as e:
        sys.exit(f"{path}: {e}")
    return text


def _masks(certified, text):
    if not certified._STRING_RE.fullmatch(text):
        raise ValueError(f"{text!r} is not a Pauli string such as X0Z1")
    return certified._masks(text, "-")


def _given_blocks(certified, data):
    given = []
    for b in data.get("blocks", ()):
        terms = sorted((*_masks(certified, string), float(c)) for string, c in b["terms"])
        given.append(certified.Block(int(b["qubits"]), int(b["ancillas"]), terms,
                                     [(g[0], *map(int, g[1:])) for g in b["gates"]]))
    return given


def _read_factors(certified, factors_json, given, number, blocks):
    """(factors, placements) from the JSON factors, numbering the blocks in `number` in the order first placed."""
    factors, placements = [], []
    for factor in factors_json:
        terms, placed = [], []
        for item in factor:
            if isinstance(item, dict):
                k = int(item["block"])
                if k not in number:
                    number[k] = len(blocks)
                    blocks.append(given[k])
                placed.append((number[k], tuple(map(int, item["qubits"])), tuple(map(int, item.get("ancillas", ())))))
            else:
                string, c, word = item
                terms.append((*_masks(certified, string), float(c), word or ""))
        factors.append(terms)
        placements.append(placed)
    return factors, placements


def _block_formula(certified, data):
    """A certified.Formula with local blocks from the JSON form that _formula_text describes."""
    given = _given_blocks(certified, data)
    number, blocks = {}, []
    factors, placements = _read_factors(certified, data["factors"], given, number, blocks)
    if len(number) != len(given):
        raise ValueError(f"block {min(set(range(len(given))) - set(number))} is never placed")
    return certified.Formula(int(data["steps"]), int(data["order"]), factors, blocks, placements)


def _segmented_formula(certified, data):
    """A certified.Segmented ("synthesis-formula 3") from {"segments": [{"share", "steps", "order", "factors"}, ...]}
    and any "blocks", shared by every segment. A share is a string that fractions.Fraction reads exactly, such as
    "1/3" or "0.25"; the file writes it in lowest terms."""
    given = _given_blocks(certified, data)
    number, blocks, segments = {}, [], []
    for seg in data["segments"]:
        if not isinstance(seg["share"], str):
            raise ValueError(f"a segment's share is a string such as \"1/3\", not {seg['share']!r}")
        factors, placements = _read_factors(certified, seg["factors"], given, number, blocks)
        segments.append((Fraction(seg["share"]), certified.Formula(int(seg["steps"]), int(seg["order"]), factors,
                                                                   blocks, placements)))
    if len(number) != len(given):
        raise ValueError(f"block {min(set(range(len(given))) - set(number))} is never placed")
    return certified.Segmented(segments, blocks)


def _arithmetic_text(task, path):
    """The canonical circuit file of an arithmetic entry from a JSON file {"qubits": n, "input": [...], "output":
    [...], "ops": [["AND", a, b, t], ...]}, with "dirty": [...] too on a task with a dirty register
    (verify/arithmetic.py, `format_circuit`)."""
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        ops = [tuple(op) for op in data["ops"]]
        text = verify.arithmetic.format_circuit(task["id"], int(data["qubits"]), list(data["input"]),
                                                list(data["output"]), ops, list(data.get("dirty", [])))
        verify.arithmetic.parse(text)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        sys.exit(f"--arithmetic {path}: {exc}")
    return text


def cmd_new(args):
    import check_added_blobs
    import check_authorship

    suite = verify.load_suite()
    in_family = args.task_id in _family_ids()
    if in_family != bool(args.member):
        sys.exit(f"{args.task_id} is " + ("a family: give one --member LABEL=PATH per member" if in_family
                                          else "not a family: give its circuit with --gates or --qasm"))
    if not verify.SUBMISSION_ID_RE.fullmatch(args.id):
        sys.exit(f"id {args.id!r} must be 1-128 characters of lowercase [a-z0-9-]")
    if args.id in suite["baselines"]:
        sys.exit(f"{args.id} is a baseline id")
    d = ROOT / "submissions" / args.id
    if d.exists() or d.is_symlink():
        sys.exit(f"{d} already exists: entries are never edited, pick a new id")
    if in_family:
        family = verify.load_family(suite, args.task_id)
        paths = _member_paths(family, args.member)
        texts = {layout.member_file(m["label"]): _circuit_text(m["task"], *_load_gates(
            paths[m["label"]], qasm=paths[m["label"]].endswith(".qasm"))) for m in family["members"]}
        track, task_ids = family["track"], [m["task_id"] for m in family["members"]]
        artifact = verify.family_artifact({n: verify.sha256_bytes(t.encode("ascii")) for n, t in texts.items()})
    else:
        task, _ = _load_task_or_exit(args.task_id)
        if (task["track"] == verify.BLOCK_ENCODING_TRACK) != bool(args.block_encoding):
            sys.exit(f"{args.task_id} is " + ("a block-encoding task: give its entry with --block-encoding"
                                              if not args.block_encoding else "not a block-encoding task"))
        if (task.get("check") == "bound") != bool(args.formula):
            sys.exit(f"{args.task_id} is " + ("checked by a bound: give its formula with --formula"
                                              if not args.formula else "not checked by a bound: give a circuit"))
        if _is_arith(task) != bool(args.arithmetic):
            sys.exit(f"{args.task_id} is " + ("an arithmetic task: give its circuit with --arithmetic"
                                              if not args.arithmetic else "not an arithmetic task"))
        text = (pathlib.Path(args.block_encoding).read_text(encoding="ascii") if args.block_encoding else
                _arithmetic_text(task, args.arithmetic) if args.arithmetic else
                _formula_text(task, args.formula) if args.formula else
                _circuit_text(task, *_load_gates(args.qasm or args.gates, qasm=bool(args.qasm))))
        texts = {verify.CIRCUIT_FILE: text}
        track, task_ids = task["track"], [task["id"]]
        artifact = {"kind": verify.CIRCUIT_KIND, "path": verify.CIRCUIT_FILE,
                    "sha256": verify.sha256_bytes(text.encode("ascii"))}
    authors = [a if a.startswith("@") else "@" + a for a in args.author]
    # The current version: always accepted, and never older than the task's file (layout.entry_floor). An entry
    # may name an earlier accepted one; a bump while its pull request is open leaves it valid.
    env = {
        "schema_version": "0.1.0",
        "challenge_id": verify.CHALLENGE_ID,
        "challenge_version": suite["version"],
        "track_id": track,
        **({"family_id": args.task_id} if in_family else {}),
        "task_ids": [f"{tid}@{suite['version']}" for tid in task_ids],
        "submission_id": args.id,
        "authors": authors,
        "method": {"name": args.method, "tags": args.tag},
        "artifact": artifact,
        "provenance": {"source_repository": args.source_repository, "source_revision": args.source_revision},
        "training_regime": args.training_regime,
    }
    if args.agent_model:
        env["provenance"]["agent_model"] = args.agent_model
    if args.agent_harness:
        env["provenance"]["agent_harness"] = args.agent_harness
    if args.reference:
        env["provenance"]["references"] = args.reference
    note = ROOT / "notes" / f"{args.id}.md"
    note_text = None
    if args.note_file:
        if note.exists() or note.is_symlink():
            sys.exit(f"{note} already exists: drop --note-file, or move that file away first")
        try:
            raw = pathlib.Path(args.note_file).read_bytes()
            note_text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            sys.exit(f"--note-file {args.note_file}: cannot read it as UTF-8 text ({exc})")
        cap = check_added_blobs.MAX_NOTE_BYTES
        if len(raw) > cap:
            sys.exit(f"--note-file {args.note_file} is {len(raw)} bytes; a note may have at most {cap}")
        if not note_text.strip():
            sys.exit(f"--note-file {args.note_file} is empty")
    warnings = [] if note_text is not None or note.exists() else [missing_note_warning(args.id)]
    problem = check_authorship.attribution_violation(env)
    if problem:
        if args.json:
            print(json.dumps({"passed": False, "written": False, "dry_run": bool(args.dry_run), "reason": problem},
                             indent=1))
        else:
            print(f"FAILED: {problem}")
        return 1
    env_text = json.dumps(env, indent=1, ensure_ascii=False) + "\n"
    with tempfile.TemporaryDirectory(prefix="synth-stage-") as stage:
        staged = pathlib.Path(stage) / args.id
        staged.mkdir()
        for name, text in texts.items():
            (staged / name).write_text(text, encoding="ascii")
        (staged / verify.ENVELOPE_FILE).write_text(env_text, encoding="utf-8")
        r = verify.verify_submission_dir(staged, new_entry=True)
    if not r["passed"]:
        if args.json:
            print(json.dumps({"passed": False, "written": False, "dry_run": bool(args.dry_run), "receipt": r},
                             indent=1))
        else:
            print(f"FAILED: {r['reason']}")
        return 1
    cmp = compare_to_frontier(r["task_id"], r, root=ROOT)
    written = False
    if not args.dry_run:
        d.mkdir(parents=True)
        for name, text in texts.items():
            (d / name).write_text(text, encoding="ascii")
        (d / verify.ENVELOPE_FILE).write_text(env_text, encoding="utf-8")
        if note_text is not None:
            note.parent.mkdir(exist_ok=True)
            note.write_text(note_text, encoding="utf-8")
        written = True
    if not args.json:
        for w in warnings:
            print(f"warning: {w}", file=sys.stderr)
    return _print_receipt(r, cmp=cmp, as_json=args.json, written=written, dry_run=bool(args.dry_run),
                          warnings=warnings)


def missing_note_warning(sid):
    """The warning for an entry filed without notes/<id>.md."""
    return (f"no notes/{sid}.md: the entry will have no write-up on the board. Write one (notes/TEMPLATE.md) and pass "
            "it with --note-file, or add notes/<id>.md before you commit; the checks accept an entry without it")


def _print_receipt(r, *, cmp=None, as_json=False, written=None, dry_run=False, warnings=None):
    if as_json:
        payload = {"passed": bool(r["passed"]), "receipt": r}
        if warnings is not None:
            payload["warnings"] = warnings
        if cmp is not None:
            payload["frontier"] = cmp
        if written is not None:
            payload["written"] = written
            payload["dry_run"] = dry_run
        print(json.dumps(payload, indent=1))
        return 0 if r["passed"] else 1
    if r["passed"]:
        prefix = "passed (dry-run)" if dry_run else "passed"
        print(f"{prefix}: {verify.figures(r)}")
        if cmp is not None:
            print(f"frontier: {cmp['summary']}")
            if cmp.get("note"):
                print(f"          ({cmp['note']})")
        return 0
    print(f"FAILED: {r['reason']}")
    return 1


def report(d, *, as_json=False):
    r = verify.verify_submission_dir(d, allow_upstream=True)
    warnings = []
    if r.get("passed") and not r.get("baseline") and "training_regime" not in json.loads(
            (pathlib.Path(d) / verify.ENVELOPE_FILE).read_text()):
        warnings.append("submission.json does not declare training_regime; the pull-request checks refuse a new "
                        "entry without it")
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    cmp = compare_to_frontier(r["task_id"], r, root=ROOT, exclude_id=pathlib.Path(d).name) if r.get("passed") else None
    return _print_receipt(r, cmp=cmp, as_json=as_json, warnings=warnings)


def cmd_verify(args):
    return report(ROOT / "submissions" / args.id, as_json=args.json)


def cmd_format(args):
    base = args.base or default_base_ref(ROOT)
    return subprocess.run([sys.executable, str(ROOT / "verify" / "check_submissions_format.py"), "--root", str(ROOT),
                           "--base", base, "--fix"]).returncode


def _uncommitted_submissions(root):
    proc = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--", "submissions/"],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


_GH_TIMEOUT_SECONDS = 10


def _detect_open_pr_number(root):
    """Return the open PR number for the current branch via `gh`, or 0 if none is found.

    The number is trusted only when the PR's URL is on this repository (REPO): a clone whose
    `gh` resolves to a fork, or any other repository, must not lend its PR number to the
    duplicate check. A `gh` that fails, prompts or stalls past the timeout counts as "not detected".
    """
    try:
        proc = subprocess.run(
            ["gh", "pr", "view", "--json", "number,state,url"],
            cwd=str(root), capture_output=True, text=True, check=False,
            stdin=subprocess.DEVNULL, timeout=_GH_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if proc.returncode != 0:
        return 0
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return 0
    if not isinstance(data, dict) or data.get("state") != "OPEN":
        return 0
    num = data.get("number")
    if not (isinstance(num, int) and not isinstance(num, bool) and num > 0):
        return 0
    url = data.get("url")
    if not isinstance(url, str) or url != f"https://github.com/{REPO}/pull/{num}":
        return 0
    return num


class _Tee:
    """Pass writes through to `stream` while keeping a copy, to read the check summary afterwards."""

    def __init__(self, stream):
        self.stream = stream
        self.parts = []

    def write(self, text):
        self.parts.append(text)
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()

    def getvalue(self):
        return "".join(self.parts)


def _duplicates_failed(summary):
    return any(line.split()[:2] == ["duplicates", "FAILED"] for line in summary.splitlines())


def cmd_preflight(args):
    import run_pr_checks
    dirty = _uncommitted_submissions(ROOT)
    if dirty:
        print("FAILED: submissions/ has uncommitted or untracked changes:")
        for line in dirty:
            print(f"  {line}")
        print("preflight diffs committed changes against --base; commit your submission on a branch first.")
        return 1
    base = args.base or default_base_ref(ROOT)
    pr_number = args.pr_number
    detected_none = False
    if pr_number is None:
        if not args.offline:
            pr_number = _detect_open_pr_number(ROOT)
            if pr_number > 0:
                print(f"preflight: excluding open PR #{pr_number} from duplicate check")
            else:
                detected_none = True
        else:
            pr_number = 0
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as body:
        body.write(args.body or "Local preflight.\n")
    try:
        code = 0
        if not args.offline:
            tee = _Tee(sys.stdout)
            with contextlib.redirect_stdout(tee):
                code = run_pr_checks.main(["--root", str(ROOT), "--base", base, "--author", args.author.lstrip("@"),
                                           "--pr-number", str(pr_number), "--repo", REPO, "--body-file", body.name])
            if detected_none and _duplicates_failed(tee.getvalue()):
                print("preflight: no open PR of this repository was found for this branch; if the duplicate above is "
                      "your own open PR, rerun with PR=<N> (make) or --pr-number <N>")
        else:
            for name, script, extra in run_pr_checks.plan(argparse.Namespace(
                    root=str(ROOT), base=base, author=args.author.lstrip("@"), pr_number=pr_number,
                    repo=REPO, body_file=body.name)):
                if name in ("duplicates", "authorship", "prose"):  # these need GitHub or the PR itself
                    continue
                rc = subprocess.run([sys.executable, str(ROOT / "verify" / script), *extra], capture_output=True,
                                    text=True)
                print(f"  {name:<20} {'ok' if rc.returncode == 0 else 'FAILED'}")
                if rc.returncode:
                    print(rc.stdout[-2000:] + rc.stderr[-2000:])
                    code = 1
    finally:
        pathlib.Path(body.name).unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="synth-receipts-") as out:
        code |= subprocess.run([sys.executable, str(ROOT / "verify" / "verify_changed.py"), "--root", str(ROOT),
                                "--base", base, "--out-dir", out]).returncode
    for w in missing_notes(ROOT, base):
        print(f"warning: {w}")
    for w in missing_recipes(ROOT, base):
        print(f"warning: {w}")
    return code


def missing_notes(root, base):
    """A warning for each non-baseline entry the branch adds against `base` without a committed notes/<id>.md.

    A warning, never a failure: the checks accept an entry without a write-up."""
    import check_authorship
    found = check_authorship.added_submissions(base, root=str(root))
    if found is None:
        return []
    out = []
    for rel in found[0]:
        sid = rel.split("/", 1)[1]
        if _git_out(root, "cat-file", "-e", f"HEAD:notes/{sid}.md") is not None:
            continue
        try:
            env = json.loads((pathlib.Path(root) / rel / verify.ENVELOPE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            env = {}
        if isinstance(env, dict) and env.get("baseline") is True:
            continue
        out.append(missing_note_warning(sid))
    return out


def missing_recipes(root, base):
    """A warning for each non-baseline entry added against `base` whose board source_status would be unpublished.

    A warning, never a failure: recipes/ and a pinned public source are optional, but improve frontier auditability.
    """
    import check_authorship
    if str(ROOT / "site") not in sys.path:
        sys.path.insert(0, str(ROOT / "site"))
    import site_data
    found = check_authorship.added_submissions(base, root=str(root))
    if found is None:
        return []
    out = []
    for rel in found[0]:
        sid = rel.split("/", 1)[1]
        has_recipe = _git_out(root, "cat-file", "-e", f"HEAD:recipes/{sid}.py") is not None
        try:
            env = json.loads((pathlib.Path(root) / rel / verify.ENVELOPE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            env = {}
        if not isinstance(env, dict) or env.get("baseline") is True:
            continue
        if site_data.source_status({"baseline": False, "has_recipe": has_recipe, "envelope": env}) != "unpublished":
            continue
        out.append(
            f"{sid} has no pinned public source (public URL in provenance.source_repository with a full commit hash "
            f"in source_revision) and no recipes/{sid}.py; give the final choices in the Reproduction section of "
            f"notes/{sid}.md, or add recipes/{sid}.py in a follow-up pull request after merge."
        )
    return out


def _git_out(root, *args):
    """The output of a git command that only reads, or None if it fails."""
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    return proc.stdout if proc.returncode == 0 else None


def _run(cmd):
    """Run one step of `submit` that changes something, from the repository root. The tests replace it."""
    print("+ " + " ".join(shlex.quote(str(c)) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], cwd=str(ROOT), stdin=subprocess.DEVNULL, check=False).returncode


def _gh_login():
    """The login `gh` is signed in as, or None."""
    try:
        proc = subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True, text=True, check=False,
                              stdin=subprocess.DEVNULL, timeout=_GH_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (proc.stdout.strip() or None) if proc.returncode == 0 else None


_GITHUB_REMOTE = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                            r"([A-Za-z0-9-]+)/([\w.-]+?)(?:\.git)?/?")


def _github_repo(url):
    """`owner/name` of a GitHub remote URL, or None for another host."""
    m = _GITHUB_REMOTE.fullmatch(url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


def pr_body(template, values):
    """The pull-request template with each `**Label:**` paragraph filled from `values`.

    The template's own instructions are left out. A label that `values` lacks keeps its placeholder, so that
    preflight's prose check refuses the body instead of letting a new field of the template go unfilled.
    """
    out = []
    for para in template.strip().split("\n\n"):
        m = re.match(r"\*\*([^*\n]+):\*\*", para)
        if m:
            out.append(f"**{m.group(1)}:** {values[m.group(1)]}" if m.group(1) in values else para)
    return "\n\n".join(out) + "\n"


def _reported(e):
    """What the verifier counts for an entry, as the template words it: "T-count 2324, T-depth 550, ancillas 1"."""
    def line(r):
        return ", ".join(f"{frontier.AXIS_NAME[a]} {r[a]}" for a in frontier.objectives(r))
    if "sizes" not in e:
        return line(e["resources"])
    return "; ".join(f"at {s['size']} qubits{'' if s['scored'] else ' (not scored)'}, {line(s['resources'])}"
                     for s in e["sizes"])


def _entry_paths(root, sid):
    """The paths a submission pull request adds: submissions/<id>/ and, if it exists, notes/<id>.md."""
    return [f"submissions/{sid}/"] + ([f"notes/{sid}.md"] if (pathlib.Path(root) / "notes" / f"{sid}.md").is_file()
                                      else [])


def submit_plan(root, sid, *, login, branch=None):
    """What `submit` would run for submissions/<sid>/, or sys.exit with the reason it cannot.

    Returns {"branch", "new_branch", "commit", "base", "remote", "head", "title", "body", "steps"}, where each step
    is a command; nothing here changes anything.
    """
    root = pathlib.Path(root)
    suite = verify.load_suite()
    d = root / "submissions" / sid
    if not verify.SUBMISSION_ID_RE.fullmatch(sid) or not d.is_dir() or d.is_symlink():
        sys.exit(f"no entry submissions/{sid}/: write it with `synth.py new` first")
    e = entry_figures.figures([d], suite).get(sid)
    if e is None:
        sys.exit(f"submissions/{sid}/ does not pass the verifier's structural checks: run `synth.py verify {sid}`")
    env = json.loads((d / verify.ENVELOPE_FILE).read_text(encoding="utf-8"))
    if login.lower() not in {a.lstrip("@").lower() for a in env.get("authors", [])}:
        sys.exit(f"@{login}, who would open the pull request, is not among the authors of {sid}: "
                 "the authorship check refuses that")
    status = _git_out(root, "status", "--porcelain", "--untracked-files=all")
    if status is None:
        sys.exit("not a git checkout")
    paths = _entry_paths(root, sid)
    mine, other = [], []
    for line in status.splitlines():
        path = line[3:].split(" -> ")[-1].strip('"')
        (mine if any(path == p or path.startswith(p) for p in paths) else other).append(line)
    dirty = [line for line in other if not line.startswith("??")]
    if dirty:
        sys.exit("uncommitted changes outside the entry; commit or set them aside first:\n"
                 + "\n".join(f"  {line}" for line in dirty))
    remote = default_upstream_remote(root)
    base = default_base_ref(root)
    current = (_git_out(root, "rev-parse", "--abbrev-ref", "HEAD") or "HEAD").strip()
    new_branch = current in ("HEAD", "main", base.partition("/")[2])
    if branch and not new_branch and branch != current:
        sys.exit(f"HEAD is on branch {current}: --branch names the branch to create from main")
    name = branch or (f"submit-{sid}" if new_branch else current)
    if new_branch and _git_out(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}") is not None:
        sys.exit(f"branch {name} already exists: pass --branch <name>, or switch to it and rerun")
    origin = (_git_out(root, "remote", "get-url", "origin") or "").strip()
    own = _github_repo(origin)
    if own is None:
        sys.exit(f"origin ({origin or 'not set'}) is not a GitHub repository: push your branch to one, or add it "
                 "as origin")
    fork = own.lower() != REPO.lower()
    if fork and remote == "origin":
        sys.exit(f"origin is {own}, not {REPO}: add this repository as upstream first, so that preflight checks "
                 f"against its main:\n  git remote add upstream https://github.com/{REPO}.git")
    head = f"{own.partition('/')[0]}:{name}" if fork else name
    task = env.get("family_id") or env["task_ids"][0].partition("@")[0]
    prov = env.get("provenance", {})
    ai = " via ".join(x for x in (prov.get("agent_model"), prov.get("agent_harness")) if x) or "none"
    template = (root / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    art = env.get("artifact")
    if env.get("family_id"):
        kind = "`circuit.<member>.txt` (family)"
    elif isinstance(art, dict) and art.get("kind"):
        kind = f"`{art['kind']}`"
    elif isinstance(art, dict) and art.get("path"):
        kind = f"`{Path(art['path']).name}`"
    else:
        kind = "`circuit.txt`"
    body = pr_body(template, {
        "Task or family": f"`{task}`",
        "Artifact kind": kind,
        "Method": f"{env['method']['name']} (tags: {', '.join(env['method']['tags']) or 'none'}; training regime: "
                  f"{env.get('training_regime') or 'not declared'})",
        "Local check": f"`make preflight AUTHOR={login}` passed, and the verifier reports {_reported(e)}.",
        "AI assistance": ai,
    })
    steps = [["git", "fetch", "-q", remote, "main"]]
    if new_branch:
        steps.append(["git", "switch", "-c", name])
    if mine:
        steps += [["git", "add", "--", *paths], ["git", "commit", "-q", "-m", f"Submit {sid}", "--", *paths]]
    steps += [[sys.executable, str(HERE / "synth.py"), "preflight", "--author", login, "--base", base, "--body", body],
              ["git", "push", "-u", "origin", name],
              ["gh", "pr", "create", "--repo", REPO, "--base", "main", "--head", head, "--title", f"Submit {sid}",
               "--body-file", "<body>"]]
    return {"branch": name, "new_branch": new_branch, "commit": bool(mine), "base": base, "remote": remote,
            "head": head, "title": f"Submit {sid}", "body": body, "steps": steps}


def _shown(cmd):
    """A step as printed in the plan; preflight's --body is the drafted description shown below it."""
    if "--body" in cmd:
        cmd = ["python", "cli/synth.py", *cmd[2:cmd.index("--body")], "--body", "<the description below>"]
    return " ".join(shlex.quote(str(c)) if c != "<body>" and c != "<the description below>" else c for c in cmd)


def cmd_submit(args):
    login = (args.author or _gh_login() or "").lstrip("@")
    if not login:
        sys.exit("cannot tell who will open the pull request: sign in with `gh auth login` or pass --author")
    plan = submit_plan(ROOT, args.id, login=login, branch=args.branch)
    print(f"submit {args.id} as @{login}:")
    for i, cmd in enumerate(plan["steps"], 1):
        print(f"  {i}. {_shown(cmd)}")
    print("It stops at the first step that fails, so nothing is pushed unless preflight passes. It never force-pushes.")
    print(f"\nPull request: {plan['title']}, from {plan['head']} into {REPO} main\n")
    print(plan["body"])
    if not args.yes:
        print("Dry run: nothing was changed. Rerun with --yes to do it.")
        return 0
    with tempfile.NamedTemporaryFile("w", suffix=".md", prefix="synth-pr-", delete=False, encoding="utf-8") as f:
        f.write(plan["body"])
    try:
        for cmd in plan["steps"]:
            cmd = [f.name if c == "<body>" else c for c in cmd]
            rc = _run(cmd)
            if rc:
                print(f"FAILED (exit {rc}): {_shown(cmd)}\nNothing after it ran.")
                return rc
    finally:
        pathlib.Path(f.name).unlink(missing_ok=True)
    return 0


def cmd_hooks(args):
    subprocess.run(["git", "-C", str(ROOT), "config", "core.hooksPath", ".githooks"], check=True)
    print("git now uses .githooks/:")
    print("  - pre-commit: fast offline check on staged submission files (layout, canonical JSON, circuit grammar)")
    print("  - pre-push:   offline preflight and verifier on added submissions")
    return 0


def package_blob(sub_dir, *, url, out_dir, tag=None, circuit_file=None, remove_circuit_file=False):
    """Deterministically gzip a submission's circuit and update submission.json with a validated blob envelope."""
    import gzip
    import hashlib

    sub_dir = pathlib.Path(sub_dir)
    env_path = sub_dir / "submission.json"
    src_path = pathlib.Path(circuit_file) if circuit_file else (sub_dir / "circuit.txt")
    data = src_path.read_bytes()
    uncompressed_sha = hashlib.sha256(data).hexdigest()
    uncompressed_size = len(data)
    gz_bytes = gzip.compress(data, compresslevel=9, mtime=0)
    compressed_sha = hashlib.sha256(gz_bytes).hexdigest()
    compressed_size = len(gz_bytes)

    out_dir_path = pathlib.Path(out_dir)
    out_dir_path.mkdir(parents=True, exist_ok=True)
    gz_name = f"{uncompressed_sha}.txt.gz"
    gz_path = out_dir_path / gz_name
    gz_path.write_bytes(gz_bytes)

    env = json.loads(env_path.read_text(encoding="utf-8"))
    art = dict(env.get("artifact") or {})
    art.update({
        "blob": True,
        "encoding": "gzip",
        "sha256": uncompressed_sha,
        "size": uncompressed_size,
        "compressed_sha256": compressed_sha,
        "compressed_size": compressed_size,
        "url": url,
    })
    if tag:
        art["tag"] = tag
    release = verify.blobs.default_release(ROOT / "suite" / "blobs.json")
    verify.blobs.artifact_pin(
        art, release,
        max_uncompressed=verify.MAX_RECIPE_BYTES,
        min_uncompressed=verify.blobs.MIN_CONTRIBUTOR_BLOB_BYTES,
    )
    env["artifact"] = art
    env_path.write_text(json.dumps(env, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if remove_circuit_file and src_path.is_file() and src_path.parent.resolve() == sub_dir.resolve():
        src_path.unlink()
    return gz_path, env


def cmd_blob(args):
    sub_dir = ROOT / "submissions" / args.id
    if not (sub_dir / "submission.json").is_file():
        print(f"error: {sub_dir / 'submission.json'} not found", file=sys.stderr)
        return 1
    try:
        gz_path, env = package_blob(
            sub_dir,
            url=args.url,
            out_dir=args.out_dir,
            tag=args.tag,
            circuit_file=args.file,
            remove_circuit_file=args.remove_circuit_file,
        )
    except (OSError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    art = env["artifact"]
    print(f"wrote {gz_path} ({art['compressed_size']:,} bytes gz, {art['size']:,} bytes raw)")
    print(f"updated {sub_dir / 'submission.json'}")
    upload_tag = args.tag or "<release-tag>"
    print(f"next: gh release upload {upload_tag} {gz_path}")
    print("note: mirror-before-merge applies; once pushed in a PR, mirroring is handled by repository infrastructure.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="synth", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("tasks", help="list all tasks and current best local resources")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_tasks)

    p = sub.add_parser("frontier", help="show a task's current local Pareto frontier and ancilla cells")
    p.add_argument("task_id")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_frontier)

    p = sub.add_parser("targets", help="show what a new entry has to reach to move the frontier or clear the bar")
    p.add_argument("task_id", nargs="?")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_targets)

    p = sub.add_parser("history", help="replay a task's or family's entries in merge order: level, regime, witness")
    p.add_argument("task_id", nargs="?", help="a task or family id (default: every task and family)")
    p.add_argument("--without", action="append", default=[], metavar="BASELINE",
                   help="what-if: replay without this baseline (repeatable); the board never does this")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_history)

    p = sub.add_parser("start", help="copy a frontier entry's recipe into a folder, and check that it reproduces")
    p.add_argument("task_id")
    p.add_argument("where", nargs="+", metavar="[ENTRY] FOLDER",
                   help="an entry id (default: the frontier entry with a recipe and the lowest T-count), then a "
                        "new or empty folder")
    p.add_argument("--no-check", action="store_true", help="copy only: do not run the recipe and the verifier")
    p.set_defaults(fn=cmd_start)

    p = sub.add_parser("recent", help="list recently merged submissions and recent fieldnotes")
    p.add_argument("--limit", type=_positive_int, default=10, metavar="N",
                   help="at most N submissions and N fieldnotes (default: 10)")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_recent)

    p = sub.add_parser("negatives", help="show what past attempts found and what would make a retry worthwhile")
    p.add_argument("--task", metavar="ID", help="only fieldnotes on this task or family, and those on the whole suite")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_negatives)

    p = sub.add_parser("import-qasm", help="convert an OpenQASM 2.0 Clifford+T file to a JSON gate list")
    p.add_argument("qasm", help="path to an OpenQASM 2.0 file")
    p.add_argument("--out", help="output JSON path (prints to stdout if omitted)")
    p.set_defaults(fn=cmd_import_qasm)

    p = sub.add_parser("check-rz", help="measure the error of a circuit before its RZ rotations are synthesized")
    p.add_argument("task_id", help="a task id; for a family, the task id of one member")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--gates", help="JSON file: a list of Clifford+T gates and [\"RZ\", qubit, angle], in radians")
    src.add_argument("--qasm", help="OpenQASM 2.0 file using Clifford+T gates and rz(angle)")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_check_rz)

    p = sub.add_parser("new", help="write and verify a new submission from a JSON gate list or OpenQASM 2.0 file")
    p.add_argument("task_id", help="a task id, or a family id with --member")
    p.add_argument("id")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--gates", help="JSON file: a list of gates such as [\"H\", 0] or [\"CNOT\", 0, 1], and on a task "
                     "with mixtures [\"MIX\", 0, [[count, word], ...]]")
    src.add_argument("--qasm", help="OpenQASM 2.0 file using the Clifford+T gate set")
    src.add_argument("--formula", help="for a task checked by a bound: JSON with steps, order and factors, each a "
                                       "list of [Pauli string such as \"X3Y4\", coefficient, word], and optionally "
                                       "local blocks and their placements, or segments, each with its share "
                                       "of t, steps, order and factors (SUBMIT.md)")
    src.add_argument("--block-encoding", metavar="FILE",
                     help="for a block-encoding task: the entry as written, a gate list ('synthesis-block-encoding 1') "
                          "or a recipe ('synthesis-block-encoding-recipe 1'), see SUBMIT.md")
    src.add_argument("--arithmetic", metavar="FILE",
                     help="for an arithmetic task: JSON with \"qubits\", \"input\" and \"output\" (qubit lists) and "
                          "\"ops\", a list such as [\"AND\", 0, 1, 20] over X, CNOT, AND and AND_UNC, and \"dirty\" on a "
                          "task with a dirty register (SUBMIT.md)")
    src.add_argument("--member", action="append", metavar="LABEL=PATH",
                     help="for a family: the circuit of one member, as OpenQASM if the path ends in .qasm and as a "
                          "JSON gate list otherwise; repeat for every member")
    p.add_argument("--author", action="append", required=True, help="GitHub handle; repeat for co-authors")
    p.add_argument("--method", required=True, help="what you did, in a few words")
    p.add_argument("--tag", action="append", default=[], help="a tag from method_tags in suite/suite.json")
    p.add_argument("--training-regime", choices=("general", "instance_specific"), required=True,
                   help="self-reported: general if what was chosen using this task's own unitary or error sets only "
                        "the circuit's accuracy (steps, precisions, bit widths, truncation) or picks a method from a "
                        "list named in advance; instance_specific if its structure was searched or fitted to this "
                        "instance")
    p.add_argument("--source-repository", default="unpublished")
    p.add_argument("--source-revision", default="unpublished")
    p.add_argument("--agent-model", help="the AI model that helped, if any")
    p.add_argument("--agent-harness", help="the AI tool that helped, if any")
    p.add_argument("--reference", action="append", default=[], metavar="REF",
                   help="a work the entry builds on, written to provenance.references: an arXiv id "
                        "(arXiv:2209.03478), a DOI (doi:10.1073/pnas.1801723115) or a key of refs.bib; repeat "
                        "for each")
    p.add_argument("--note-file", metavar="PATH",
                   help="a Markdown write-up to copy into notes/<id>.md (at most 32 KiB); without one, and with no "
                        "notes/<id>.md, the command warns")
    p.add_argument("--dry-run", action="store_true", help="verify and compare against the frontier without writing")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("verify", help="verify submissions/<id>/")
    p.add_argument("id")
    p.add_argument("--json", action="store_true", help="output machine-readable JSON")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("format", help="rewrite changed submission.json files in canonical form")
    p.add_argument("--base", default=None,
                   help="git base ref to diff against (default: detected upstream remote's main, or origin/main)")
    p.set_defaults(fn=cmd_format)

    p = sub.add_parser("preflight", help="run the pull-request checks and the verifier locally")
    p.add_argument("--author", default="", help="GitHub login that will open the pull request")
    p.add_argument("--base", default=None,
                   help="git base ref to diff against (default: detected upstream remote's main, or origin/main)")
    p.add_argument("--pr-number", type=int, default=None,
                   help="open pull-request number to exclude from the duplicate check (auto-detected if omitted)")
    p.add_argument("--body", help="the pull-request description, for the prose check")
    p.add_argument("--offline", action="store_true", help="skip the checks that need GitHub or the PR")
    p.set_defaults(fn=cmd_preflight)

    p = sub.add_parser("submit", help="from a verified entry to an open pull request (a dry run without --yes)")
    p.add_argument("id")
    p.add_argument("--author", help="GitHub login that opens the pull request (default: the one `gh` is signed in as)")
    p.add_argument("--branch", help="branch to create (default: submit-<id>), if HEAD is on main")
    p.add_argument("--yes", action="store_true", help="do it: branch, commit, preflight, push and open the PR")
    p.set_defaults(fn=cmd_submit)

    p = sub.add_parser("hooks", help="install the git hooks (.githooks/pre-commit and pre-push)")
    p.set_defaults(fn=cmd_hooks)

    p = sub.add_parser("blob", help="compress a circuit deterministically and update submission.json for blob: true")
    p.add_argument("id", help="submission id under submissions/<id>/")
    p.add_argument("--url", required=True, help="public GitHub release asset URL hosting the uploaded .txt.gz file")
    p.add_argument("--tag", default=None, help="optional release tag to record in artifact.tag")
    p.add_argument("--file", default=None, help="optional circuit file path (default: submissions/<id>/circuit.txt)")
    p.add_argument("--out-dir", default=".", help="directory to write deterministic <sha256>.txt.gz (default: .)")
    p.add_argument("--remove-circuit-file", action="store_true",
                   help="remove submissions/<id>/circuit.txt after writing and validating the blob envelope")
    p.set_defaults(fn=cmd_blob)

    p = sub.add_parser("confirm-tag", help="record maintainer-confirmed method tag(s) in site/confirmed_tags.json")
    p.add_argument("id", help="merged non-baseline submission id")
    p.add_argument("tags", nargs="+", help="method tag(s) declared in submissions/<id>/submission.json")
    p.set_defaults(fn=cmd_confirm_tag)

    p = sub.add_parser("recipe-init", help="scaffold recipes/<id>.py for a merged entry")
    p.add_argument("id", help="merged submission id")
    p.add_argument("--params", help="optional JSON file of final parameters to embed in the recipe")
    p.add_argument("--verify", action="store_true", help="run recipes/rebuild.py <id> after writing")
    p.set_defaults(fn=cmd_recipe_init)

    args = ap.parse_args(argv)
    if args.cmd == "preflight" and not args.offline and not args.author:
        ap.error("preflight needs --author <github login>, or --offline")
    if args.cmd == "preflight" and args.pr_number is not None and args.pr_number < 0:
        ap.error("--pr-number must be non-negative")
    return args.fn(args)


def cmd_confirm_tag(args):
    """Add maintainer-confirmed method tags for a merged non-baseline entry to site/confirmed_tags.json."""
    return confirm_tags(args.id, args.tags, ROOT)


def confirm_tags(sid, tags, root=ROOT):
    """Validate and record confirmed tags for `sid` in `<root>/site/confirmed_tags.json`."""
    root = pathlib.Path(root)
    env_path = root / "submissions" / sid / "submission.json"
    if not env_path.is_file():
        print(f"error: {env_path} does not exist", file=sys.stderr)
        return 1
    env = json.loads(env_path.read_text(encoding="utf-8"))
    if env.get("baseline"):
        print(f"error: {sid!r} is a baseline; baselines cannot have confirmed tags", file=sys.stderr)
        return 1
    declared = set((env.get("method") or {}).get("tags") or [])
    unknown = [t for t in tags if t not in declared]
    if unknown:
        print(f"error: {sid!r} does not declare tag(s) {unknown}; declared: {sorted(declared)}", file=sys.stderr)
        return 1
    ct_path = root / "site" / "confirmed_tags.json"
    data = json.loads(ct_path.read_text(encoding="utf-8")) if ct_path.is_file() else {
        "about": (
            "Method tags a maintainer has confirmed that a merged entry uses, as {entry id: [tags]}. "
            "Each tag must be one the entry's submission.json declares. On each task or family, the board "
            "marks the first valid entry in merge order with each confirmed tag. Read by site/site_data.py; "
            "see Credit in CONTRIBUTING.md."
        ),
        "confirmed": {},
    }
    confirmed = data.setdefault("confirmed", {})
    existing = list(confirmed.get(sid, []))
    for t in tags:
        if t not in existing:
            existing.append(t)
    confirmed[sid] = existing
    data["confirmed"] = dict(sorted(confirmed.items()))
    ct_path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"confirmed {tags} for {sid} -> {ct_path.relative_to(root)}")
    print("re-pin manifest with: uv run --frozen python verify/check_validator_integrity.py --update")
    return 0


def recipe_init(sid, params_path=None, root=ROOT):
    """Write a self-contained recipes/<sid>.py scaffold and return its path."""
    root = pathlib.Path(root)
    env_path = root / "submissions" / sid / "submission.json"
    if not env_path.is_file():
        raise FileNotFoundError(f"{env_path} does not exist")
    env = json.loads(env_path.read_text(encoding="utf-8"))
    task_id = (env.get("task_ids") or [None])[0]
    if not task_id:
        raise ValueError(f"{sid!r} has no task_ids[0]")
    task_id = task_id.partition("@")[0]
    params_repr = "{}"
    if params_path:
        params_data = json.loads(pathlib.Path(params_path).read_text(encoding="utf-8"))
        params_repr = repr(params_data)
    out_path = root / "recipes" / f"{sid}.py"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        f'"""Deterministic rebuild recipe for submissions/{sid}/."""\n\n'
        f'TASK = {task_id!r}\n'
        f'PARAMS = {params_repr}\n\n\n'
        'def build(task, baselines, synth):\n'
        '    """Return (n_qubits, gates), a Formula, ("arithmetic", ...), ("block-encoding", ...), ("be-recipe", ...), or canonical str."""\n'
        '    raise NotImplementedError("replace with deterministic build logic using PARAMS")\n',
        encoding="utf-8",
    )
    return out_path


def cmd_recipe_init(args):
    try:
        out_path = recipe_init(args.id, args.params, ROOT)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out_path.relative_to(ROOT)}")
    print("Note: recipes/ lands in a separate follow-up PR after the submission merges (not inside a submission PR).")
    print(f"Verify locally with: uv run --frozen --group dev python recipes/rebuild.py {args.id}")
    if args.verify:
        import subprocess
        return subprocess.call([sys.executable, str(ROOT / "recipes" / "rebuild.py"), args.id])
    return 0


if __name__ == "__main__":
    sys.exit(main())
