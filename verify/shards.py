"""Split CI work over runners: which items run in shard K of N.

pr-checks.yml runs the tests (conftest.py's --shard) and the compatibility
sweep (verify_changed.py's --shard) in parallel jobs. Every job computes the
whole split and keeps its own part, so each item lands in exactly one shard,
new items included. The weights only balance the shards: a wrong one makes a
job slower and never drops an item.
"""

import argparse
import json
import math
import pathlib
import re


def shard_arg(text):
    """argparse type for "K/N" with 1 <= K <= N."""
    m = re.fullmatch(r"([1-9][0-9]?)/([1-9][0-9]?)", text)
    if not m or int(m[1]) > int(m[2]):
        raise argparse.ArgumentTypeError(f"expected K/N with 1 <= K <= N, not {text!r}")
    return int(m[1]), int(m[2])


def split(weights, n):
    """The keys of `weights` ({key: cost}) in n disjoint sets of similar total cost, the same on every machine."""
    totals, shards = [0.0] * n, [set() for _ in range(n)]
    for key in sorted(weights, key=lambda k: (-weights[k], k)):
        i = min(range(n), key=lambda i: (totals[i], len(shards[i]), i))
        totals[i] += weights[key]
        shards[i].add(key)
    return shards


def shard_count(weights, target_seconds, *, min_shards=2, max_shards=12):
    """Smallest K in [min_shards, max_shards] such that every shard's total cost is <= target_seconds."""
    if not weights:
        return min_shards
    total = sum(max(0.0, float(v)) for v in weights.values())
    if target_seconds <= 0:
        return max_shards
    lo = max(min_shards, math.ceil(total / target_seconds))
    for k in range(lo, max_shards + 1):
        parts = split(weights, k)
        if max((sum(weights[key] for key in p) for p in parts), default=0.0) <= target_seconds:
            return k
    return max_shards


def matrix_json(n):
    """GitHub Actions matrix object listing every K/N shard once."""
    return {"shard": [f"{k}/{n}" for k in range(1, n + 1)]}


def _unit_weights(root):
    dur_path = root / "tests" / "durations.json"
    if dur_path.is_file():
        return {k: float(v) for k, v in json.loads(dur_path.read_text(encoding="utf-8")).items()}
    return {p.name: 1.0 for p in sorted((root / "tests").glob("test_*.py"))}


def _submission_weights(root, kind):
    suite = json.loads((root / "suite" / "suite.json").read_text(encoding="utf-8"))
    heavy = {t["id"] for t in suite.get("tasks", []) if t.get("heavy_check")}
    bound = {t["id"] for t in suite.get("tasks", []) if t.get("check") == "bound" and t["id"] not in heavy}
    weights = {}
    for env in sorted((root / "submissions").glob("*/submission.json")):
        sid = env.parent.name
        data = json.loads(env.read_text(encoding="utf-8"))
        tids = data.get("task_ids") or []
        raw_tid = tids[0] if tids else (data.get("task") or data.get("task_id") or "")
        tid = raw_tid.split("@", 1)[0]
        if kind == "heavy" and tid in heavy:
            weights[sid] = 300.0
        elif kind == "bound" and tid in bound:
            weights[sid] = 80.0
        elif kind == "sweep" and tid not in heavy:
            weights[sid] = 80.0 if tid in bound else 5.0
    return weights


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compute dynamic CI shard matrix JSON.")
    ap.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent.parent)
    ap.add_argument("--mode", choices=("unit", "sweep", "heavy", "bound"), required=True)
    ap.add_argument("--target-seconds", type=float, default=720.0,
                    help="target max estimated seconds per shard (default: 720s / 12 min)")
    ap.add_argument("--jobs", type=float, default=1.0,
                    help="parallel workers per runner used to scale CPU-seconds to wall-seconds")
    ap.add_argument("--min-shards", type=int, default=2)
    ap.add_argument("--max-shards", type=int, default=12)
    args = ap.parse_args(argv)
    if args.mode == "unit":
        weights = _unit_weights(args.root)
    else:
        raw = _submission_weights(args.root, args.mode)
        scale = max(1.0, args.jobs)
        weights = {k: v / scale for k, v in raw.items()}
    if args.mode == "heavy":
        n = max(args.min_shards, min(args.max_shards, len(weights))) if weights else args.min_shards
    else:
        n = shard_count(weights, args.target_seconds, min_shards=args.min_shards, max_shards=args.max_shards)
    print(json.dumps(matrix_json(n)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
