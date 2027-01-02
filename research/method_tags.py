"""Which method tags the committed entries of each task and family carry, and which no entry carries.

    uv run --frozen python research/method_tags.py [--task <task or family id>] [--json]

It reads only `suite/suite.json`, `suite/tasks/*.json` and `submissions/*/submission.json`, offline, and verifies
nothing. A tag is what an entry declares about itself, so an unused tag is a pointer to look at, not proof that a
method was never tried: read the entries' notes and `cli/synth.py negatives` too. `research/OPEN_PROBLEMS.md` is
built on it.

A tag that can never describe an entry of a target, by the target's own fields, is listed as inapplicable instead
of unused: see APPLICABILITY. A tag an entry declares is always counted as used.
"""

import argparse
import collections
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

EVOLUTION_TRACKS = ("molecular-evolution", "lattice-evolution")


def _evolution(task):
    return task.get("track") in EVOLUTION_TRACKS


def _ancillas(task):
    return (task.get("max_ancillas") or 0) > 0


# tag: (the rule, read from a task's fields, that it can apply at all; why not, for a target it cannot).
# Tags not listed apply to every target.
APPLICABILITY = {
    "mixed-unitary": (lambda t: t.get("mixtures") is True, "the task does not admit mixtures"),
    "time-quadrature": (lambda t: "drive" in t, "the Hamiltonian does not change with time"),
    "control-fanout": (lambda t: t.get("controlled") is True and _ancillas(t),
                       "the task is not controlled, or allows no ancillas"),
    "hamming-weight-phasing": (lambda t: _evolution(t) and _ancillas(t), "the task allows no ancillas"),
    "parity-ancillas": (lambda t: _evolution(t) and _ancillas(t), "the task allows no ancillas"),
    **{tag: (_evolution, "the task is not a Hamiltonian evolution")
       for tag in ("trotter-product", "commuting-groups", "higher-order-product", "randomized-product", "multirate",
                   "term-ordering", "error-budget-allocation")},
    **{tag: (lambda t: t.get("track") == "block-encoding", "the task is not a block encoding")
       for tag in ("pauli-lcu", "double-factorization", "electron-number-shift", "qrom-lookup",
                   "tensor-hypercontraction")},
    **{tag: (lambda t: t.get("track") == "arithmetic", "the task is not an arithmetic subroutine")
       for tag in ("polynomial-approximation", "shift-and-add", "parallel-prefix", "carry-save", "modular-arithmetic",
                   "lookup-compression")},
}


def _task_fields(root, entry):
    """A task's entry in suite.json merged with its task file, when it has one (the file's fields win)."""
    path = root / "suite" / "tasks" / f"{entry['id']}.json"
    fields = dict(entry)
    if path.is_file():
        fields.update(json.loads(path.read_text(encoding="utf-8")))
    return fields


def applies(tag, tasks):
    """True when the tag can describe an entry of at least one of these tasks (a family's members, or one task)."""
    rule = APPLICABILITY.get(tag)
    return rule is None or any(rule[0](t) for t in tasks)


def tag_use(root=ROOT):
    """{target id: {"entries": n, "tags": {tag: entries carrying it}, "unused": [...], "inapplicable": [...]}}.

    A target is a single task or a family. Every target of the suite is listed, with or without entries, in
    suite order, and tags follow the order of `method_tags`. "unused" lists the tags no entry carries that can
    apply to the target, "inapplicable" those no entry carries that cannot (APPLICABILITY).
    """
    suite = json.loads((root / "suite" / "suite.json").read_text(encoding="utf-8"))
    tags = list(suite["method_tags"])
    targets = [t["id"] for t in suite["tasks"]] + [f["id"] for f in suite.get("families", [])]
    fields = {t["id"]: [_task_fields(root, t)] for t in suite["tasks"]}
    for f in suite.get("families", []):
        family = {k: v for k, v in f.items() if k != "members"}
        fields[f["id"]] = [_task_fields(root, {**family, **m, "id": m["task_id"]}) for m in f["members"]]
    member_of = {m["task_id"]: f["id"] for f in suite.get("families", []) for m in f["members"]}
    counts = {t: collections.Counter() for t in targets}
    entries = collections.Counter()
    for path in sorted((root / "submissions").glob("*/submission.json")):
        env = json.loads(path.read_text(encoding="utf-8"))
        ids = {member_of.get(i.split("@")[0], i.split("@")[0]) for i in env.get("task_ids", [])}
        for target in ids & counts.keys():
            entries[target] += 1
            counts[target].update(set(env.get("method", {}).get("tags", [])))
    return {t: {"entries": entries[t],
                "tags": {g: counts[t][g] for g in tags if counts[t][g]},
                "unused": [g for g in tags if not counts[t][g] and applies(g, fields[t])],
                "inapplicable": [g for g in tags if not counts[t][g] and not applies(g, fields[t])]}
            for t in targets}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", metavar="ID", help="only this task or family")
    ap.add_argument("--json", action="store_true", help="output machine-readable JSON")
    args = ap.parse_args(argv)
    use = tag_use()
    if args.task:
        if args.task not in use:
            raise SystemExit(f"unknown task or family id: {args.task}")
        use = {args.task: use[args.task]}
    if args.json:
        print(json.dumps(use, indent=1))
        return 0
    for target, u in use.items():
        print(f"{target} ({u['entries']} entries)")
        print("  used:   " + (", ".join(f"{g} {n}" for g, n in u["tags"].items()) or "none"))
        print("  unused: " + (", ".join(u["unused"]) or "none"))
        print("  cannot apply: " + (", ".join(u["inapplicable"]) or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
