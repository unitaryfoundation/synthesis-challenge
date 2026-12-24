"""Which method tags the committed entries of each task and family carry, and which no entry carries.

    uv run --frozen python research/method_tags.py [--task <task or family id>] [--json]

It reads only `suite/suite.json` and `submissions/*/submission.json`, offline, and verifies nothing. A tag is
what an entry declares about itself, so an unused tag is a pointer to look at, not proof that a method was never
tried: read the entries' notes and `cli/synth.py negatives` too. `research/OPEN_PROBLEMS.md` is built on it.
"""

import argparse
import collections
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def tag_use(root=ROOT):
    """{target id: {"entries": n, "tags": {tag: entries carrying it}, "unused": [tags no entry carries]}}.

    A target is a single task or a family. Every target of the suite is listed, with or without entries, in
    suite order, and tags follow the order of `method_tags`.
    """
    suite = json.loads((root / "suite" / "suite.json").read_text(encoding="utf-8"))
    tags = list(suite["method_tags"])
    targets = [t["id"] for t in suite["tasks"]] + [f["id"] for f in suite.get("families", [])]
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
                "unused": [g for g in tags if not counts[t][g]]}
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
