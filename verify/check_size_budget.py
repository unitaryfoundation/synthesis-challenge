# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/check_size_budget.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: circuits/ and docs/ budgets replaced by submissions/, suite/ and whole-tree budgets; per-file caps follow verify.py; .dem rule dropped; sizes the files git tracks (git ls-files), with lstat
"""Size budget audit for the files the repository tracks.

Ratchets the cost of the repository so a PR cannot silently grow it.
Thresholds are deliberately generous today and should be tightened as the
board fills.

    python3 verify/check_size_budget.py              # report + verdict
    python3 verify/check_size_budget.py --root PATH  # another tree
    python3 verify/check_size_budget.py --quiet      # counts only

Checks:
  1. No circuit file in submissions/<id>/ exceeds MAX_CIRCUIT_FILE_BYTES, no
     submissions/<id>/submission.json exceeds MAX_ENVELOPE_FILE_BYTES, and no
     other file under submissions/ exceeds MAX_OTHER_FILE_BYTES.
  2. Total size of submissions/ does not exceed SUBMISSIONS_BUDGET_BYTES.
  3. Total size of suite/ does not exceed SUITE_BUDGET_BYTES.
  4. Total size of the tree does not exceed TREE_BUDGET_BYTES.

Only the files git tracks are sized: ``git ls-files`` in ``--root``, which
includes anything staged with ``git add``. Untracked caches, virtual
environments and build output never count, whatever their directory is named,
and a tracked file counts wherever it sits. Each file is sized with lstat, so
a symlink is never followed; a gitlink (submodule) is not a file and is
skipped. ``--root`` must be a git work tree: anything else exits 2.

The 11 baselines take about 0.8 MB, the largest circuit 0.26 MB, and the
whole tree about 1.6 MB.

Exit status is 0 on a clean tree, 1 otherwise, 2 if the tracked files
cannot be listed (fail closed).
"""

import argparse
import os
import stat
import subprocess
import sys

import layout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Keep in sync with verify/verify.py::MAX_CIRCUIT_BYTES and MAX_ENVELOPE_BYTES.
# This script runs before any environment is installed, so it does not import verify.py.
MAX_CIRCUIT_FILE_BYTES = 8 * 1024 * 1024
MAX_ENVELOPE_FILE_BYTES = 256 * 1024
# The verifier reads only the files above; anything else under submissions/ stays small.
MAX_OTHER_FILE_BYTES = 2_000_000
# Generous today (about 25 times the baselines); tighten as the board fills.
SUBMISSIONS_BUDGET_BYTES = 100_000_000
SUITE_BUDGET_BYTES = 10_000_000
TREE_BUDGET_BYTES = 150_000_000


def tracked_files(root):
    """Return ``{repo-relative path: size}`` for every file git tracks in ``root``.

    Sizes come from lstat, so a symlink counts as its own small size and is
    never followed. A tracked path missing from the work tree, and a gitlink
    (a directory), are skipped. Raises if ``root`` is not a git work tree.
    """
    out = subprocess.run(
        ["git", "-c", "core.quotepath=off", "ls-files", "-z", "--cached"],
        cwd=root, check=True, capture_output=True,
    ).stdout
    sizes = {}
    for raw in out.split(b"\0"):
        if not raw:
            continue
        rel = os.fsdecode(raw)
        try:
            st = os.lstat(os.path.join(root, rel))
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            sizes[rel] = st.st_size
    return sizes


def file_cap(fn):
    """Return the per-file cap for a file named ``fn`` under submissions/."""
    if layout.is_circuit(fn):
        return MAX_CIRCUIT_FILE_BYTES
    if fn == "submission.json":
        return MAX_ENVELOPE_FILE_BYTES
    return MAX_OTHER_FILE_BYTES


def audit(root, quiet=False):
    try:
        sizes = tracked_files(root)
    except (OSError, subprocess.CalledProcessError) as e:
        detail = e.stderr.decode(errors="replace").strip() if getattr(e, "stderr", None) else e
        print(f"could not list the tracked files in {root} (is it a git work tree?): {detail}")
        return 2
    problems = []

    def under(prefix):
        return {rel: sz for rel, sz in sizes.items() if rel.startswith(prefix)}

    submissions = under("submissions/")
    suite = under("suite/")

    # 1. per-file caps
    for rel, sz in sorted(submissions.items()):
        cap = file_cap(rel.rsplit("/", 1)[-1])
        if sz > cap:
            problems.append(f"oversized submission file: {rel} ({sz} > {cap})")

    # 2. submissions budget
    ssz = sum(submissions.values())
    if ssz > SUBMISSIONS_BUDGET_BYTES:
        problems.append(f"submissions/ exceeds budget: {ssz} > {SUBMISSIONS_BUDGET_BYTES} bytes")

    # 3. suite budget
    usz = sum(suite.values())
    if usz > SUITE_BUDGET_BYTES:
        problems.append(f"suite/ exceeds budget: {usz} > {SUITE_BUDGET_BYTES} bytes")

    # 4. tree budget
    tsz = sum(sizes.values())
    if tsz > TREE_BUDGET_BYTES:
        problems.append(f"tree exceeds budget: {tsz} > {TREE_BUDGET_BYTES} bytes")

    if quiet:
        print(f"size problems: {len(problems)}")
    else:
        for p in problems:
            print(p)
        if not problems:
            print(f"ok: submissions={ssz} bytes, suite={usz} bytes, tree={tsz} bytes")
    return 0 if not problems else 1


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=ROOT)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    return audit(args.root, quiet=args.quiet)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
