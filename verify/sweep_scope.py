"""Whether a pull request can change the verdict on a committed entry, so that the compatibility sweep must run.

    python verify/sweep_scope.py --root . --base origin/main

Prints "true" or "false"; exit code 1 if git cannot list the change. pr-checks.yml asks only once
check_submission_scope.py --trusted-changed says a trusted path changed, and runs the `sweep` jobs when this
prints "true".

A committed entry's verdict depends on its own files, which a trusted pull request cannot change, and on the
inputs the board's receipt memo is keyed on (site_data.memo_key_paths: the verifier closure, uv.lock,
pyproject.toml, whose [tool.uv] table changes how uv installs the dependencies, and the file that pins the
Python). The sweep runs when the pull request changes one of those, or anything under suite/. The memo key
hashes every file of that one list and this script watches every one, so the memo and the sweep cannot
disagree on what a verdict depends on. A
change only to the board builder, the workflows, the repository checks or the tests runs no sweep; the weekly
reverify run still verifies every entry without the memo.
"""

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))
import check_submission_scope  # noqa: E402
import site_data  # noqa: E402

SUITE_PREFIX = "suite/"


def verdict_inputs():
    """The paths whose change can alter a committed entry's verdict, and the prefix of the suite."""
    return frozenset(site_data.memo_key_paths()), SUITE_PREFIX


def needs_sweep(files):
    """True if any of `files` (repository paths) is an input of a verdict."""
    paths, prefix = verdict_inputs()
    return any(f in paths or f.startswith(prefix) for f in files)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--base", default="origin/main")
    args = ap.parse_args(argv)
    files = check_submission_scope.changed_files(args.base, args.root)
    if files is None:
        return 1
    print("true" if needs_sweep(files) else "false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
