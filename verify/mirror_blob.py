"""Mirror a contributor's large-entry artifact from their GitHub release into this repository's release.

Run before merging a pull request that adds a contributor `"blob": true` entry (issue #484, step 4). Fetches the
artifact from `artifact.url` (strictly validated as a public GitHub release asset URL), verifies its download size
and SHA-256 (and, when `encoding == "gzip"`, verifies streaming decompression to the declared uncompressed size and
SHA-256), and uploads `<sha256>.txt` or `<compressed_sha256>.txt.gz` to this repository's release WITHOUT `--clobber`.
If an asset with the same name already exists on the release, it is verified against the pin and left untouched.

Stdlib only (plus `gh` for reading PR envelopes and uploading release assets).

    python3 verify/mirror_blob.py --pr-number N [--repo OWNER/NAME] [--rerun-failed-checks] [--dry-run]

With `--rerun-failed-checks`, it then re-runs the failed jobs of the pull request's newest failed pr-checks run,
so the checks see the mirror without a second manual step (issue #643). Uploading an asset triggers no
`pull_request` event, and failed jobs never re-run by themselves.
"""

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import blobs  # noqa: E402
import layout  # noqa: E402


def _run(cmd, *, cwd=None):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def pr_blob_envelopes(repo, pr_number):
    """Return [(path, head_ref_oid)] for added submission.json files in PR `pr_number`."""
    files_out = _run([
        "gh", "api", "--paginate",
        f"repos/{repo}/pulls/{pr_number}/files?per_page=100",
        "--jq", '.[] | select(.status == "added") | .filename',
    ])
    paths = [
        p for p in files_out.splitlines()
        if p.startswith("submissions/") and p.count("/") == 2 and p.endswith(f"/{layout.ENVELOPE_FILE}")
    ]
    if not paths:
        return []
    head_sha = _run([
        "gh", "api", f"repos/{repo}/pulls/{pr_number}", "--jq", ".head.sha",
    ]).strip()
    return [(p, head_sha) for p in paths]


def fetch_pr_envelope(repo, path, ref):
    """Return raw bytes of `path` at commit `ref` via GitHub API."""
    import base64

    encoded = _run([
        "gh", "api", f"repos/{repo}/contents/{path}?ref={ref}", "--jq", ".content",
    ])
    return base64.b64decode(encoded)


def asset_exists(repo, tag, name):
    """True if release `tag` in `repo` already contains an asset named `name`."""
    out = _run([
        "gh", "release", "view", tag, "--repo", repo, "--json", "assets",
    ])
    assets = json.loads(out).get("assets") or []
    return any(isinstance(a, dict) and a.get("name") == name for a in assets)


def mirror_entry(entry, upstream, repo, *, dry_run=False):
    """Download `entry` from `upstream`, verify all hashes/sizes, and upload to `repo`'s release `entry['tag']`."""
    tag = entry["tag"]
    name = entry["name"]
    if asset_exists(repo, tag, name):
        print(f"already mirrored: {name} in release {tag!r}; verifying existing asset")
        with tempfile.TemporaryDirectory(prefix="mirror-verify-") as tmp:
            blobs.read_artifact_bytes(entry, upstream_url=None, cache=tmp)
        print(f"ok    existing {name} in {repo}@{tag} matches pin")
        return False
    with tempfile.TemporaryDirectory(prefix="mirror-blob-") as tmp:
        # Fetch directly from upstream (mirror URL does not exist yet).
        tmp_entry = dict(entry, url=upstream)
        local_path = pathlib.Path(tmp) / name
        blobs._download(tmp_entry, local_path)
        data = local_path.read_bytes()
        if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise blobs.BlobError(f"downloaded {name} changed before upload")
        if entry.get("encoding") == "gzip":
            plain = blobs.decompress_gzip(data, entry["uncompressed_size"])
        else:
            plain = data
        if (len(plain) != entry["uncompressed_size"]
                or hashlib.sha256(plain).hexdigest() != entry["uncompressed_sha256"]):
            raise ValueError(f"uncompressed content of {name} does not match declared sha256/size")
        if dry_run:
            print(f"dry-run: would upload {name} ({entry['size']:,} bytes) to {repo} release {tag!r}")
            return True
        _run(["gh", "release", "upload", tag, str(local_path), "--repo", repo])
        print(f"ok    uploaded {name} ({entry['size']:,} bytes) to {repo} release {tag!r}")
        return True


def should_rerun_pr_checks(pr_head_sha, run_head_sha, on_release):
    """True only when this PR's blobs are on the release now and the failed run still tests the PR's head.

    `on_release` counts the PR's unpinned blob artifacts that were mirrored now or found mirrored already: a
    maintainer dispatching again for a PR mirrored earlier still gets its stale failed checks re-run.
    """
    return bool(on_release > 0 and pr_head_sha and run_head_sha and pr_head_sha == run_head_sha)


def latest_failed_pr_checks_run(repo, head_sha):
    """(run id, head SHA) of the newest failed pull_request run of pr-checks.yml at `head_sha`, or None."""
    out = _run(["gh", "api", f"repos/{repo}/actions/workflows/pr-checks.yml/runs?event=pull_request"
                f"&head_sha={head_sha}&per_page=20"])
    runs = [r for r in json.loads(out).get("workflow_runs") or []
            if isinstance(r, dict) and r.get("conclusion") == "failure" and r.get("head_sha") == head_sha
            and isinstance(r.get("id"), int)]
    if not runs:
        return None
    newest = max(runs, key=lambda r: (r.get("run_number") or 0, r.get("run_attempt") or 0))
    return newest["id"], newest["head_sha"]


def rerun_failed_jobs(repo, run_id, *, dry_run=False):
    """Request GitHub Actions to re-run failed jobs of workflow run `run_id`."""
    if dry_run:
        print(f"dry-run: would rerun failed jobs of {repo} run {run_id}")
        return
    _run(["gh", "api", "-X", "POST", f"repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs"])
    print(f"ok    triggered rerun-failed-jobs for run {run_id}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pr-number", type=int, required=True)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    ap.add_argument("--rerun-failed-checks", action="store_true",
                    help="once the PR's blobs are on the release, re-run the failed jobs of its newest failed "
                         "pr-checks run, if that run tested the PR's current head")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if not args.repo:
        print("error: --repo or GITHUB_REPOSITORY is required", file=sys.stderr)
        return 2

    # An artifact names its release with its own `tag` (verify/blobs.py); the verifier looks for the mirror there,
    # so this script uploads there too and never picks another release for it.
    release = blobs.default_release()
    pinned = blobs.load_pins()
    found = pr_blob_envelopes(args.repo, args.pr_number)
    if not found:
        print(f"no added submission.json files in PR #{args.pr_number}")
        return 0
    mirrored = on_release = 0
    pr_head_sha = found[0][1]
    for path, head_sha in found:
        raw = fetch_pr_envelope(args.repo, path, head_sha)
        art = layout.blob_artifact(raw)
        if art is None:
            continue
        if art.get("sha256") in pinned:
            print(f"skip  {path}: already pinned in suite/blobs.json")
            continue
        try:
            entry, upstream = blobs.artifact_pin(art, release, min_uncompressed=blobs.MIN_CONTRIBUTOR_BLOB_BYTES)
            if mirror_entry(entry, upstream, args.repo, dry_run=args.dry_run):
                mirrored += 1
            on_release += 1
        except (blobs.BlobError, ValueError, subprocess.CalledProcessError) as e:
            detail = getattr(e, "stderr", None) or str(e)
            print(f"FAIL  {path}: {detail.strip()}", file=sys.stderr)
            return 1
    print(f"done: {mirrored} artifact(s) mirrored for PR #{args.pr_number}")
    if args.rerun_failed_checks:
        run = latest_failed_pr_checks_run(args.repo, pr_head_sha)
        if run and should_rerun_pr_checks(pr_head_sha, run[1], on_release):
            rerun_failed_jobs(args.repo, run[0], dry_run=args.dry_run)
        else:
            print(f"skip  rerun: {'no failed pr-checks run at ' + pr_head_sha[:12] if not run else 'no blob on the release'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
