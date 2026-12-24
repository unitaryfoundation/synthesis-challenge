# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/check_validator_integrity.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: this repository's trusted closure, found by glob; no validation gate before re-pinning
"""Integrity check for the repo-local production verdict/policy closure (CI).

Validation is only as trustworthy as the entrypoints, local dependencies, schema,
build inputs, and workflow definitions that produce its verdicts. If one of those
could change without appearing in the manifest, a later submission would inherit a
different trusted gate with no re-pin to call attention to the change. This pins the
SHA-256 of the current repo-local production closure and fails if any of it drifts.

Effect: a change to the trusted stack cannot be silent. It must re-pin the manifest
(`--update`), and that manifest diff is a small, reviewable, CODEOWNERS-gatable line
in the PR. Code submissions are still judged by the base branch's trusted checkout;
the manifest is the durable review signal for deliberate changes to that checkout.

  python verify/check_validator_integrity.py             # verify; exit 1 on drift
  python verify/check_validator_integrity.py --update     # re-pin a reviewed change
  python verify/check_validator_integrity.py --root PATH  # check another tree
"""

import argparse
import glob
import hashlib
import json
import os
import pathlib
import stat
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)

# Explicit repo-relative production closure: every local source or setting
# that can change a verdict or a check's outcome. The globs below add every
# file of the trusted directories, so a new trusted file must be pinned before
# it can run. Tests, submissions and generated output are not verdict
# dependencies. validator_manifest.json cannot hash itself without recursion.
TRUSTED = (
    # Who must review a change to the trusted paths.
    ".github/CODEOWNERS",
    # Environment definition, and the test configuration CI loads.
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    "conftest.py",
    # Suite data. suite.json pins MANIFEST.json, which pins each task file,
    # and each task file pins its committed Hamiltonian.
    "suite/suite.json",
    "suite/tasks/MANIFEST.json",
)

# Everything under .github/ (workflows in either extension, local actions,
# CODEOWNERS, templates), .githooks/ (the hooks contributors install),
# calibration/ (the cap calibration script invoked by calibrate-caps.yml),
# schemas/ (the vendored envelope schema and its pin), verify/ (the verifier,
# the frontier, every repository check and any data they read) and site/ (the
# board builder, which ranks entries on main), recursively.
TRUSTED_GLOBS = (".github/**", ".githooks/**", "calibration/**", "schemas/**", "verify/**", "site/**")
# The most bytes a trusted file may have. The largest today is uv.lock, under 400 KB. A pull request
# could add a file of gigabytes under a trusted directory, and this check reads every trusted file,
# so it stops at the cap instead of reading the rest.
MAX_TRUSTED_FILE_BYTES = 16 * 1024 * 1024
_CHUNK = 1024 * 1024

# Never pinned: the manifest itself, and caches.
UNTRACKED = ("verify/validator_manifest.json",)
UNTRACKED_PARTS = ("__pycache__",)


def _is_safe_relpath(fn):
    """True iff `fn` is a normalized relative POSIX path without traversal or special separators."""
    if not isinstance(fn, str) or not fn or "\0" in fn or "\\" in fn:
        return False
    if fn.startswith("/") or fn.endswith("/"):
        return False
    return all(part not in ("", ".", "..") for part in fn.split("/"))


def _is_sha256_hex(digest):
    """True iff `digest` is a SHA-256 hex digest as `hashlib` writes it: 64 lowercase hex characters."""
    return isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)


def _has_symlink_component(root, fn):
    """True iff `fn` or any of its parent directories under `root` is a symlink."""
    cur = pathlib.Path(root)
    for part in fn.split("/"):
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def _safe_regular_file(root, fn):
    """True iff `root/fn` is a regular file inside `root` with no symlink component."""
    if not _is_safe_relpath(fn) or _has_symlink_component(root, fn):
        return False
    cur = pathlib.Path(root, *fn.split("/"))
    if not cur.is_file():
        return False
    try:
        return cur.resolve().is_relative_to(pathlib.Path(root).resolve())
    except OSError:
        return False


def trusted_files(root=_ROOT):
    files = list(TRUSTED)
    for pattern in TRUSTED_GLOBS:
        for path in sorted(glob.glob(os.path.join(root, pattern), recursive=True, include_hidden=True)):
            if not os.path.isfile(path) and not os.path.islink(path):
                continue
            relative = os.path.relpath(path, root).replace(os.sep, "/")
            if relative in UNTRACKED or any(part in UNTRACKED_PARTS for part in relative.split("/")):
                continue
            if relative not in files:
                files.append(relative)
    return tuple(files)


def _manifest_path(root):
    return os.path.join(root, "verify", "validator_manifest.json")


class TooLarge(OSError):
    """A trusted file over MAX_TRUSTED_FILE_BYTES."""


def _sha256(root, filename, cap=None):
    """The SHA-256 of a regular file, read without following a final symlink and at most `cap` + 1 bytes of it.

    Raises TooLarge for a file over the cap, and OSError for one that is not a regular file.
    """
    cap = MAX_TRUSTED_FILE_BYTES if cap is None else cap
    fd = os.open(os.path.join(root, filename), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise OSError(f"{filename} is not a regular file")
        if info.st_size > cap:
            raise TooLarge(f"{filename} is {info.st_size} bytes, over the {cap}-byte cap for a trusted file")
        digest, read = hashlib.sha256(), 0
        while chunk := f.read(min(_CHUNK, cap + 1 - read)):
            read += len(chunk)
            if read > cap:  # it grew after the size was read
                raise TooLarge(f"{filename} is over the {cap}-byte cap for a trusted file")
            digest.update(chunk)
        return digest.hexdigest()


def _hashes(root):
    """({file: SHA-256} of the trusted files that can be read, {file: why not} of those over the cap)."""
    hashes, refused = {}, {}
    for fn in trusted_files(root):
        if not _safe_regular_file(root, fn):
            continue
        try:
            hashes[fn] = _sha256(root, fn)
        except TooLarge as e:
            refused[fn] = str(e)
    return hashes, refused


def current_hashes(root=_ROOT):
    return _hashes(root)[0]


def update(root=_ROOT):
    expected = trusted_files(root)
    hashes, refused = _hashes(root)
    missing = [fn for fn in expected if fn not in hashes]
    if missing:
        print("FAIL: cannot re-pin an incomplete trusted validation closure:")
        for fn in missing:
            print(f"  - {refused.get(fn) or f'{fn}: missing from tree'}")
        return 1
    manifest = {
        "_comment": (
            "Pinned SHA-256 of every trusted file: the verifier, the "
            "repository checks, the workflows, the suite pins and the environment. "
            "CI (check_validator_integrity.py) fails if any of these files "
            "drifts from this pin. Re-pin deliberately with "
            "`python verify/check_validator_integrity.py --update` and get "
            "the diff reviewed."
        ),
        "files": hashes,
    }
    manifest_path = _manifest_path(root)
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"re-pinned {len(expected)} files -> {os.path.relpath(manifest_path, root)}")
    return 0


def check(root=_ROOT):
    manifest_path = _manifest_path(root)
    if not os.path.exists(manifest_path):
        print(f"FAIL: no manifest at {manifest_path}; run --update to create it")
        return 1
    try:
        with open(manifest_path) as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        print(f"FAIL: could not read integrity manifest: {e}")
        return 1
    if not isinstance(manifest, dict):
        print("FAIL: integrity manifest must be a JSON object")
        return 1
    pinned = manifest.get("files", {})
    if not isinstance(pinned, dict):
        print("FAIL: integrity manifest 'files' must be an object")
        return 1
    malformed = sorted(fn for fn, digest in pinned.items() if not _is_sha256_hex(digest))
    if malformed:
        print("FAIL: integrity manifest hashes must be 64-character lowercase hex SHA-256 strings:")
        for fn in malformed:
            print(f"  - {fn!r}: {pinned[fn]!r}")
        return 1
    cur, refused = _hashes(root)
    expected = trusted_files(root)
    # Checking another tree (--root) means this checker's trusted list is the
    # base branch's and the manifest is the other tree's. A change that grows
    # or shrinks the list re-pins in its own tree, which this list cannot see
    # yet, so the two may differ by exactly that change: a file the other tree
    # pins at its present hash, or a file it neither carries nor pins. Every
    # other mismatch still fails, and the manifest diff is what review reads.
    foreign = os.path.abspath(root) != os.path.abspath(_ROOT)
    drift, notes = [], []
    if foreign:
        # The trusted checkout's own trusted files are expected too, so a change
        # cannot delete one and unpin it in the same diff. A file the change adds
        # to the trusted set is reported, so a grown closure is never silent.
        base_files = trusted_files(_ROOT)
        for fn in expected:
            if fn not in base_files:
                notes.append(f"{fn}: added to the trusted files by this change; it must be pinned and reviewed")
        expected = tuple(dict.fromkeys(expected + base_files))
    for fn in expected:
        if fn not in cur:
            if fn in refused:
                drift.append(refused[fn])
            elif _is_safe_relpath(fn) and _has_symlink_component(root, fn):
                drift.append(f"{fn}: symlink is not allowed for a trusted file")
            else:
                # Removing a trusted file is never silent: it fails here, and a
                # maintainer who wants it merges past this check deliberately.
                drift.append(f"{fn}: missing from tree (removing a trusted file needs a maintainer's override)")
        elif fn not in pinned:
            drift.append(f"{fn}: not pinned (new trusted file)")
        elif pinned[fn] != cur[fn]:
            drift.append(f"{fn}: changed (pinned {pinned[fn][:12]}..., now {cur[fn][:12]}...)")
    stale = [fn for fn in pinned if fn not in expected]
    for fn in stale:
        if not _is_safe_relpath(fn):
            drift.append(f"{fn!r}: invalid manifest path (must be a normalized repo-relative POSIX path)")
            continue
        if _has_symlink_component(root, fn):
            drift.append(f"{fn}: symlink is not allowed in the manifest")
            continue
        if foreign and _safe_regular_file(root, fn) and _pinned_hash(root, fn) == pinned[fn]:
            notes.append(f"{fn}: added to the trusted list by this change")
        else:
            drift.append(f"{fn}: pinned but no longer in the trusted list")
    for n in notes:
        print(f"note: {n}")
    if drift:
        print("FAIL: the trusted validation stack drifted from its pin:")
        for d in drift:
            print(f"  - {d}")
        print(
            "\nIf this change is intended, re-pin with "
            "`python verify/check_validator_integrity.py --update` and have the "
            "manifest diff reviewed (these files gate what the board accepts)."
        )
        return 1
    print(f"ok: trusted validation stack matches the pin ({len(expected)} files)")
    return 0


def _pinned_hash(root, fn):
    try:
        return _sha256(root, fn)
    except OSError:
        return None


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=_ROOT, help="repository tree to check (default: this checkout)")
    ap.add_argument("--update", action="store_true", help="replace the manifest with hashes from the selected tree")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    return update(root) if args.update else check(root)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
