# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/check_pr_duplicates.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: the identity is layout.duplicate_fingerprint of the circuit files, compared with the base branch as well as open PRs; code identities, WL signatures and the (n, k) filter dropped; an entry on a -mixed task also compared with its parent task's
"""Refuse a submission whose circuit is already on the board or in another open PR.

The circuit grammar is strict (ASCII, LF line endings, one space between
fields, no blank lines or comments) and fixes where single-qubit gates go, but a
Clifford+T circuit may list two-qubit gates on disjoint qubits in any order. The
fingerprint is therefore the SHA-256 of the circuit with those gates in one
fixed order (layout.duplicate_fingerprint). Two submissions with the same
fingerprint are one circuit filed twice. A family entry has one fingerprint for
its circuits at every scored size, so it is a duplicate only if all of those are
the same. Which sizes are scored is read from this checkout's suite.json, never
from the submitted one.

This catches a circuit filed twice, by accident or through a tool that lists its
gates in another order. It is no defence against someone who sets out to
disguise a copy: an inserted XX, relabelled ancillas or any rewriting gives
another fingerprint. For those the verifier warns that an existing entry matches
or beats the new one on every ranked figure, and a maintainer decides.

This runs on a submission PR and compares the fingerprint of every submission
whose circuits the PR adds or changes with:

- every circuit on the base branch. A match is always refused: the circuit
  is already on the board.
- every circuit another open PR adds or changes. The later PR, the higher
  number, is the one refused, so exactly one of the pair can merge and the
  other waits until the first has landed or been withdrawn; the earlier PR
  gets a warning naming the later one.

The fingerprint covers the task line, so it is per task. One pair of tasks is
compared across: a task with "mixed_variant_of" in suite.json (a -mixed task)
and its parent. A unitary circuit is valid on both, so an entry on a -mixed task
whose circuit, with its task line naming the parent instead, has the
fingerprint of an entry on the parent task repeats that entry unchanged. It is
refused under the same two rules (always against the base branch, the later
filing against an open PR), unless every author of it is an author of the
parent entry: then it is the authors filing their own circuit on the other
frontier. Only that direction is refused; an entry on a parent task is never
compared with the -mixed task's.

Two PRs checked in the same window both see each other as open, and the one
merged first then sits on the base branch, so the second is refused on its
next run either way.

Needs `gh` (the GitHub CLI, on every hosted runner) with a token that can
read the repository's pull requests, and a checkout whose `origin` serves
refs/pull/<n>/head (the base repository holds every PR's head commits, forks
included). The other PRs' heads are fetched with --depth=1 into a throwaway
bare repository that is deleted before exit, so the checkout's own objects,
refs and shallow file are never written. Everything it does on GitHub is
read-only. A listing that fails is
refused: the check fails closed, and is rerun once GitHub answers, rather than
pass a PR whose comparison against the open PRs did not run. Post-merge
duplicate circuits on main are swept by verify/check_submission_tree.py in
hygiene.yml.

Stdlib only: it runs with plain python3 before any environment is installed.

Usage:
  python3 verify/check_pr_duplicates.py --root PATH --base origin/main --repo OWNER/NAME --pr-number N

Exit codes: 0 no duplicate (warnings may be printed), 1 a duplicate this PR
must not merge with, or git failed on this PR's own diff; 2 no repository
given.
"""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

import layout

_HERE = os.path.dirname(os.path.abspath(__file__))
SUITE_FILE = os.path.join(os.path.dirname(_HERE), "suite", "suite.json")

# Copied from verify.SUBMISSION_ID_RE rather than imported: verify.py needs
# numpy and scipy, and this check must run before they are installed.
_SUBMISSION_PATH = re.compile(r"submissions/[a-z0-9][a-z0-9-]{0,127}/([^/]+)")

# Where the other PRs' heads are fetched to, inside a throwaway bare
# repository that is deleted again before exit.
_REF_PREFIX = "refs/pr-dup/"

# Variables git sets for hooks and worktrees that would point a git command at
# the caller's repository instead of the throwaway one.
_GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                      "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE")


def _run(cmd, cwd=None, data=None, env=None):
    """Return the stdout of `cmd` as bytes, raising CalledProcessError with its stderr on failure."""
    try:
        return subprocess.run(cmd, cwd=cwd, input=data, check=True, capture_output=True, env=env).stdout
    except subprocess.CalledProcessError as e:
        e.stderr = (e.stderr or b"").decode("utf-8", "replace")
        raise


def _run_text(cmd, cwd=None):
    return _run(cmd, cwd=cwd).decode("utf-8")


def is_circuit(path):
    """Return whether a changed path is a submission's circuit."""
    m = _SUBMISSION_PATH.fullmatch(path)
    return m is not None and layout.is_circuit(m.group(1))


# Bytes of circuits to reorder for one other open PR, so that no PR can slow this
# check down for everyone else: reordering takes up to half a second per MB. A PR
# adds one entry, and the largest merged so far is a family of 0.8 MB. A copy that
# is missed here is still refused once the other PR is on the base branch.
MAX_REORDERED_BYTES = 16 * 1024 * 1024

# The most of a submission.json read for its authors; the size check caps it far lower.
ENVELOPE_CAP = 1024 * 1024


def fingerprints(blobs, max_reordered=None):
    """{path: fingerprint} for the submissions in {circuit path: bytes}.

    A single circuit is named by its path, a family entry by its directory. Once
    the entries come to more than `max_reordered` bytes, the rest are
    fingerprinted by their bytes as they are.
    """
    entries = {}
    for path, data in blobs.items():
        directory, name = path.rsplit("/", 1)
        if name == layout.CIRCUIT_FILE:
            entries[path] = {name: data}
        else:
            entries.setdefault(directory + "/", {})[name] = data
    unscored = layout.unscored_tasks(SUITE_FILE)
    found, spent = {}, 0
    for where, circuits in entries.items():
        spent += sum(map(len, circuits.values()))
        found[where] = layout.duplicate_fingerprint(circuits, unscored,
                                                    reorder=max_reordered is None or spent <= max_reordered)
    return found


def mixed_parents(suite_file=None):
    """{task id: parent task id} for the tasks with "mixed_variant_of", from this checkout's suite.json."""
    try:
        with open(suite_file or SUITE_FILE, encoding="utf-8") as f:
            tasks = json.load(f).get("tasks", [])
    except FileNotFoundError:
        return {}
    return {t["id"]: t["mixed_variant_of"] for t in tasks if t.get("mixed_variant_of")}


def as_parent(data, parents):
    """The circuit file with its task line naming the parent task, if it names a -mixed task; else None.

    Only the second line changes, so the result is what the same gates would be as an entry on the parent task.
    """
    head, nl, rest = data.partition(b"\n")
    line, nl2, tail = rest.partition(b"\n")
    if not (nl and nl2 and line.startswith(b"task ") and line.isascii()):
        return None
    parent = parents.get(line[5:].decode("ascii"))
    return None if parent is None else head + b"\ntask " + parent.encode("ascii") + b"\n" + tail


def parent_fingerprints(blobs, parents, max_reordered=None):
    """{path: fingerprint} for the entries in {circuit path: bytes} on a -mixed task, as if on its parent task.

    The fingerprint is fingerprints()'s, so it matches an entry on the parent task exactly when the duplicate check
    would call the two the same circuit had they been filed on one task.
    """
    copies = {path: as_parent(data, parents) for path, data in blobs.items()}
    entries = {_entry(path) for path, data in copies.items() if data is not None}
    return fingerprints({path: blobs[path] if data is None else data
                         for path, data in copies.items() if _entry(path) in entries}, max_reordered)


def _entry(where):
    """The submission directory of a circuit path, or of the "<directory>/" fingerprints() names a family by."""
    return where[:-1] if where.endswith("/") else where.rsplit("/", 1)[0]


def _envelope(where):
    return f"{_entry(where)}/{layout.ENVELOPE_FILE}"


def authors(envelope):
    """The authors of an entry, as lowercase logins without "@", from the bytes of its submission.json.

    Anything unreadable gives no authors, so the entry counts as another author's.
    """
    try:
        names = json.loads(envelope).get("authors")
        return frozenset(a.strip().lstrip("@").lower() for a in names if isinstance(a, str) and a.strip())
    except (TypeError, ValueError, AttributeError):
        return frozenset()


def same_authors(new, old):
    """Whether an entry with authors `new` may repeat one with authors `old`: every author of it is one of `old`'s."""
    return bool(new) and new <= old


def changed_circuits(root, base):
    """Return the paths of the submission circuits the PR adds or modifies relative to `base`.

    Three-dot, so only the PR's own side of the diff counts; a deletion carries
    no circuit to compare.
    """
    out = _run_text(
        ["git", "diff", "-z", "--name-only", "--no-renames", "--diff-filter=AM", f"{base}...HEAD", "--", "submissions"],
        cwd=root,
    )
    return [f for f in out.split("\0") if is_circuit(f)]


def _clean_env():
    """The environment without the variables that point git at a particular repository."""
    return {k: v for k, v in os.environ.items() if k not in _GIT_LOCATION_VARS}


def _read_blobs(root, specs, git_dir=None):
    """Return the bytes of each `<rev>:<path>` in `specs`, in one `git cat-file --batch`.

    Reads the repository at `root`, or the bare repository `git_dir` when given.
    """
    if not specs:
        return []
    git, env = (["git", f"--git-dir={git_dir}"], _clean_env()) if git_dir else (["git"], None)
    out = _run([*git, "cat-file", "--batch"], cwd=root, data=("\n".join(specs) + "\n").encode(), env=env)
    blobs, pos = [], 0
    for spec in specs:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].decode()
        if header.endswith(" missing") or header.endswith(" ambiguous"):
            raise ValueError(f"{spec}: {header}")
        size = int(header.split(" ")[2])
        blobs.append(out[nl + 1 : nl + 1 + size])
        pos = nl + 1 + size + 1  # the blob is followed by a newline
    return blobs


def base_circuits(root, base):
    """Return {fingerprint: [path, ...]} for every submission circuit on `base`."""
    out = _run_text(["git", "ls-tree", "-z", "-r", "--name-only", base, "--", "submissions/"], cwd=root)
    paths = [f for f in out.split("\0") if is_circuit(f)]
    found = {}
    blobs = dict(zip(paths, _read_blobs(root, [f"{base}:{p}" for p in paths])))
    for where, fp in fingerprints(blobs).items():
        found.setdefault(fp, []).append(where)
    return found


def open_prs(repo, exclude):
    """Return the other open PRs of `repo` as {number: {"author", "title"}}."""
    out = _run_text(
        [
            "gh",
            "api",
            "--paginate",
            f"repos/{repo}/pulls?state=open&per_page=100",
            "--jq",
            ".[] | {number: .number, author: .user.login, title: .title}",
        ]
    )
    prs = {}
    for line in out.splitlines():
        if not line.strip():
            continue
        pr = json.loads(line)
        if pr["number"] != exclude:
            prs[pr["number"]] = {"author": pr["author"], "title": pr["title"]}
    return prs


def pr_circuits(repo, number):
    """Return the paths of the submission circuits PR `number` adds or modifies."""
    out = _run_text(
        [
            "gh",
            "api",
            "--paginate",
            f"repos/{repo}/pulls/{number}/files?per_page=100",
            "--jq",
            '.[] | select(.status != "removed") | .filename',
        ]
    )
    return [f for f in out.splitlines() if is_circuit(f)]


def _remote_matches_repo(url, repo):
    """True when a git remote URL points at GitHub repository `owner/name`."""
    low = url.strip().lower()
    if low.endswith(".git"):
        low = low[:-4]
    target = repo.lower()
    return (
        low.endswith(f"github.com/{target}")
        or low.endswith(f"github.com:{target}")
    )


def fetch_remote(root, repo=None):
    """Remote or URL serving refs/pull/<n>/head for `repo`.

    Prefers `origin` when it points to `repo` (or to a local test path), then
    any other remote (such as `upstream`) pointing to `repo`, and finally
    GitHub's HTTPS URL for `repo` when `origin` is a contributor's fork.
    """
    if not repo:
        return "origin"
    try:
        out = _run_text(["git", "remote", "-v"], cwd=root)
    except subprocess.CalledProcessError:
        return "origin"
    remotes = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] == "(fetch)":
            remotes[parts[0]] = parts[1]
    if not remotes:
        return "origin"
    origin_url = remotes.get("origin", "")
    if _remote_matches_repo(origin_url, repo):
        return "origin"
    for name in ("upstream", *sorted(remotes)):
        if name in remotes and _remote_matches_repo(remotes[name], repo):
            return name
    # Local bare repos used in tests do not carry a github.com URL.
    if origin_url and "github.com" not in origin_url.lower():
        return "origin"
    return f"https://github.com/{repo}.git"


def _fetch_url(root, remote):
    """The URL behind `remote` (a remote name or a URL), usable from any directory."""
    if "://" in remote:
        return remote
    url = _run_text(["git", "remote", "get-url", remote], cwd=root).strip()
    if "://" in url or re.match(r"^[^/]+@[^/:]+:", url):
        return url
    # A local path (tests), relative to the checkout it was configured in.
    return os.path.abspath(os.path.join(root, url))


def fetch_heads(root, numbers, repo=None):
    """Fetch refs/pull/<n>/head of each PR into a new throwaway bare repository.

    Returns the path of that repository, for pr_circuit and drop_heads.

    Nothing is written to the repository at `root`. Fetching into it would be
    unsafe: --depth=1 writes its .git/shallow, and when a fetched head is
    already local (a preflight run sees its own open PR) that head becomes a
    shallow boundary, cutting the checked-out branch off from the base in
    every worktree of the clone, whatever depth the clone had. A separate bare
    repository keeps --depth=1 cheap in every case and leaves the caller's
    objects, refs and shallow file untouched.
    """
    store = tempfile.mkdtemp(prefix="pr-dup-")
    try:
        env = _clean_env()
        git = ["git", f"--git-dir={store}"]
        _run([*git, "init", "--quiet", "--bare"], env=env)
        if numbers:
            url = _fetch_url(root, fetch_remote(root, repo))
            specs = [f"+refs/pull/{n}/head:{_REF_PREFIX}{n}" for n in numbers]
            _run([*git, "fetch", "--quiet", "--no-tags", "--depth=1", url, *specs], env=env)
    except BaseException:
        shutil.rmtree(store, ignore_errors=True)
        raise
    return store


def drop_heads(store, numbers=()):
    """Delete the throwaway repository fetch_heads made; never fails."""
    if store:
        shutil.rmtree(store, ignore_errors=True)


def pr_circuit(store, number, path):
    """Return the bytes of `path` in PR `number`'s head, fetched into `store`, or None if it is a submodule.

    A submodule holds no circuit and the scope check refuses it, so it must not
    make this check fail closed for every other PR.
    """
    entry = _run(["git", f"--git-dir={store}", "ls-tree", "-z", f"{_REF_PREFIX}{number}", "--", path], env=_clean_env())
    if entry.startswith(b"160000 "):
        return None
    return _read_blobs(None, [f"{_REF_PREFIX}{number}:{path}"], git_dir=store)[0]


def base_collisions(mine, on_base):
    """Return (path, base_path) for each of this PR's circuits already on the base branch.

    `mine` maps a path to its fingerprint; `on_base` maps a fingerprint to
    the base paths holding it. A base file at the PR's own path is the
    version the PR replaces, not a duplicate.
    """
    return [
        (path, other)
        for path, fp in sorted(mine.items())
        for other in on_base.get(fp, [])
        if other != path
    ]


def collisions(mine, others):
    """Compare the PR's circuits with the other PRs' circuits.

    `mine` maps a path to its fingerprint; `others` is a list of (number,
    path, fingerprint). Returns one dict per pair with the same fingerprint.
    Unlike entries on a mutable board, two PRs adding the same path are not
    one entry edited twice: submissions are immutable, so circuits are
    compared under any path.
    """
    found = []
    for path, fp in sorted(mine.items()):
        for number, other_path, ofp in others:
            if fp == ofp:
                found.append({"path": path, "number": number, "other_path": other_path})
    return found


def copy_collisions(mine, theirs, new_authors, old_authors):
    """Return (path, other) for each entry of this PR on a -mixed task that repeats an entry on its parent task.

    `mine` maps a path to its parent_fingerprints() fingerprint; `theirs` maps a fingerprint to the paths of the
    entries holding it. new_authors(path) and old_authors(other) give each entry's authors; a repeat by the same
    authors (same_authors) is no copy.
    """
    return [
        (path, other)
        for path, fp in sorted(mine.items())
        for other in theirs.get(fp, [])
        if not same_authors(new_authors(path), old_authors(other))
    ]


def _same(path):
    """How a colliding entry matches; fingerprints() names a family entry by its directory."""
    return layout.same_circuit(path.endswith("/"))


def verdict(found, pr_number, prs, on_base=(), copies=()):
    """Return (exit code, lines to print) for the collisions found.

    A circuit already on the base branch, or the same as one in a
    lower-numbered open PR (or any open PR during local preflight, where
    `pr_number <= 0`), refuses this one (exit 1); the same circuit
    in a higher-numbered PR is a warning. `copies` holds (path, other, number)
    for an entry on a -mixed task that repeats another author's entry on its
    parent task, `other`, on the base branch when `number` is None or else in
    open PR `number`; it is refused under the same rule. The lines carry
    GitHub's ::error:: and ::warning:: prefixes so they surface as annotations
    on the run.
    """
    lines, code = [], 0
    for path, other in on_base:
        code = 1
        lines.append(
            f"::error::{path} is the same circuit as {other}, already on the board ({_same(path)}); "
            f"a circuit is submitted once"
        )
    rule = ("an entry on a -mixed task may not repeat an entry on its parent task unchanged, unless every author "
            "of it is an author of that entry")
    for path, other, number in sorted(copies, key=lambda c: (c[2] or 0, c[0], c[1])):
        what = f"{path} is the same circuit as {other}"
        if number is None:
            code = 1
            lines.append(f"::error::{what}, on the parent task on the board, by other authors ({_same(path)}); {rule}")
            continue
        what += f", on the parent task in open PR #{number} by {prs.get(number, {}).get('author', '?')} ({_same(path)})"
        if pr_number <= 0 or number < pr_number:
            code = 1
            lines.append(f"::error::{what}, by other authors; {rule}")
        else:
            lines.append(f"::warning::{what}; this PR is the earlier filing and may merge")
    for c in sorted(found, key=lambda c: (c["number"], c["path"])):
        who = prs.get(c["number"], {}).get("author", "?")
        what = (f"{c['path']} is the same circuit as {c['other_path']} in open PR #{c['number']} by {who} "
                f"({_same(c['path'])})")
        if pr_number <= 0 or c["number"] < pr_number:
            code = 1
            if pr_number <= 0:
                lines.append(
                    f"::error::{what}: a circuit is submitted once; wait until #{c['number']} has merged "
                    f"or been withdrawn before opening a pull request"
                )
            else:
                lines.append(
                    f"::error::{what}: a circuit is submitted once; this PR is the later filing, "
                    f"so it waits until #{c['number']} has merged or been withdrawn, then re-run this check"
                )
        else:
            lines.append(
                f"::warning::{what}; this PR is the earlier filing and may merge, "
                f"#{c['number']} is held by this check"
            )
    return code, lines


def read_capped(path, cap):
    """The bytes of a regular file of at most `cap` bytes, read without following a final symlink.

    Raises OSError for anything else, before reading more than `cap` + 1 bytes: the verifier refuses a larger
    circuit anyway, and this check should not spend memory on one first.
    """
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError("not a regular file")
        data = f.read(cap + 1)
    if len(data) > cap:
        raise OSError(f"over the verifier's {cap}-byte cap for a circuit")
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=os.path.dirname(_HERE), help="the submitted checkout (default: this repository)")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument(
        "--repo", default=os.environ.get("GITHUB_REPOSITORY"), help="OWNER/NAME (default: $GITHUB_REPOSITORY)"
    )
    ap.add_argument("--pr-number", type=int, required=True)
    args = ap.parse_args(argv)
    if not args.repo:
        print("--repo or GITHUB_REPOSITORY is required")
        return 2

    try:
        changed = changed_circuits(args.root, args.base)
    except subprocess.CalledProcessError as e:
        print(f"could not diff vs {args.base}: {e.stderr.strip()}; failing closed")
        return 1
    if not changed:
        print("no submission circuit added or changed; nothing to compare")
        return 0
    raw = {}
    for path in changed:
        try:
            raw[path] = read_capped(os.path.join(args.root, path), layout.MAX_CIRCUIT_BYTES)
        except OSError as e:
            print(f"could not read {path} ({e}); failing closed")
            return 1
    mine = fingerprints(raw)
    # The entries on a -mixed task, as if on the parent task, and their authors.
    as_parents = parent_fingerprints(raw, mixed_parents())
    my_authors = {}
    for where in as_parents:
        try:
            my_authors[where] = authors(read_capped(os.path.join(args.root, _envelope(where)), ENVELOPE_CAP))
        except OSError:
            my_authors[where] = frozenset()
    copies = []

    try:
        board = base_circuits(args.root, args.base)
        on_base = base_collisions(mine, board)

        def base_authors(other):
            try:
                return authors(_read_blobs(args.root, [f"{args.base}:{_envelope(other)}"])[0])
            except ValueError:
                return frozenset()

        copies += [(path, other, None)
                   for path, other in copy_collisions(as_parents, board, my_authors.get, base_authors)]
    except (subprocess.CalledProcessError, ValueError) as e:
        print(f"could not read the circuits on {args.base} ({getattr(e, 'stderr', '') or e}); failing closed")
        return 1

    try:
        prs = open_prs(args.repo, args.pr_number)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        detail = getattr(e, "stderr", None) or str(e)
        print(
            f"::error::could not list the open pull requests of {args.repo} "
            f"({str(detail).strip()}); the comparison against open PRs did not run. Failing closed: "
            "rerun this check once GitHub answers"
        )
        return 1
    files = {}
    for number in sorted(prs or {}):
        try:
            paths = pr_circuits(args.repo, number)
        except subprocess.CalledProcessError as e:
            print(f"::error::could not list the files of #{number} ({e.stderr.strip()}); failing closed")
            return 1
        if paths:
            files[number] = paths
    others = []
    if prs is not None:
        print(f"{len(prs)} other open PR(s), {len(files)} of them adding or changing circuits")
    if files:
        try:
            store = fetch_heads(args.root, sorted(files), repo=args.repo)
        except subprocess.CalledProcessError as e:
            print(f"::error::could not fetch the heads of the open PRs ({e.stderr.strip()}); failing closed, "
                  "rerun this check once GitHub answers")
            return 1
        try:
            for number in sorted(files):
                blobs = {}
                for path in files[number]:
                    try:
                        blobs[path] = pr_circuit(store, number, path)
                    except Exception as e:
                        print(f"::error::could not read {path} in #{number} ({type(e).__name__}: {e}); "
                              "failing closed")
                        return 1
                blobs = {path: data for path, data in blobs.items() if data is not None}
                theirs = fingerprints(blobs, MAX_REORDERED_BYTES)
                others += [(number, where, fp) for where, fp in theirs.items()]
                by_fp = {}
                for where, fp in theirs.items():
                    by_fp.setdefault(fp, []).append(where)

                def pr_authors(other, number=number):
                    try:
                        return authors(pr_circuit(store, number, _envelope(other)) or b"")
                    except Exception:
                        return frozenset()

                copies += [(path, other, number)
                           for path, other in copy_collisions(as_parents, by_fp, my_authors.get, pr_authors)]
        finally:
            drop_heads(store, sorted(files))

    code, lines = verdict(collisions(mine, others), args.pr_number, prs or {}, on_base, copies)
    for line in lines:
        print(line)
    if not lines:
        print(
            f"no circuit of this PR matches a circuit on {args.base} or in the "
            f"{len(files)} open PR(s) that add or change circuits"
        )
    return code


if __name__ == "__main__":
    sys.exit(main())
