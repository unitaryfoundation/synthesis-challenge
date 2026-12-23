"""Split CI work over runners: which items run in shard K of N.

pr-checks.yml runs the tests (conftest.py's --shard) and the compatibility
sweep (verify_changed.py's --shard) in parallel jobs. Every job computes the
whole split and keeps its own part, so each item lands in exactly one shard,
new items included. The weights only balance the shards: a wrong one makes a
job slower and never drops an item.
"""

import argparse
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
