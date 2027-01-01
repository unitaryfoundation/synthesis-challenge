"""Tests for automatic blob mirroring, rerun gating, mirror-only PR diagnosis, and release asset warnings (issue #643)."""

import hashlib
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "site"))

import blobs  # noqa: E402
import mirror_blob  # noqa: E402
import pr_diagnosis_comment  # noqa: E402
import site_data  # noqa: E402
import verify_changed  # noqa: E402


def test_should_rerun_pr_checks_logic():
    assert mirror_blob.should_rerun_pr_checks("abc", "abc", 1) is True
    assert mirror_blob.should_rerun_pr_checks("abc", "abc", 0) is False
    assert mirror_blob.should_rerun_pr_checks("abc", "def", 1) is False
    assert mirror_blob.should_rerun_pr_checks("", "", 1) is False


def _pr_with_one_blob(monkeypatch, *, already_mirrored, runs):
    """Fake the GitHub API for a PR at head `h1` adding one blob entry; return the gh commands run."""
    import json
    calls = []

    def fake_run(cmd, cwd=None):
        calls.append(cmd)
        if cmd[:2] == ["gh", "api"] and "actions/workflows/pr-checks.yml/runs" in cmd[-1]:
            return json.dumps({"workflow_runs": runs})
        return ""
    monkeypatch.setattr(mirror_blob, "_run", fake_run)
    monkeypatch.setattr(mirror_blob, "pr_blob_envelopes", lambda repo, n: [("submissions/x/submission.json", "h1")])
    monkeypatch.setattr(mirror_blob, "fetch_pr_envelope", lambda repo, path, sha: b"{}")
    monkeypatch.setattr(mirror_blob.layout, "blob_artifact", lambda raw: {"sha256": "f" * 64})
    monkeypatch.setattr(mirror_blob.blobs, "default_release", lambda *a, **k: {"repository": "o/r", "tag": "data"})
    monkeypatch.setattr(mirror_blob.blobs, "load_pins", lambda *a, **k: {})
    monkeypatch.setattr(mirror_blob.blobs, "artifact_pin", lambda art, rel, **k: ({"name": "f.txt", "tag": "data"}, "u"))
    monkeypatch.setattr(mirror_blob, "mirror_entry", lambda e, u, repo, dry_run=False: not already_mirrored)
    return calls


RERUN = "repos/o/r/actions/runs/{}/rerun-failed-jobs"


def test_mirroring_reruns_the_newest_failed_run_at_the_pr_head(monkeypatch):
    runs = [{"id": 7, "run_number": 3, "conclusion": "failure", "head_sha": "h1"},
            {"id": 9, "run_number": 5, "conclusion": "failure", "head_sha": "h1"},
            {"id": 11, "run_number": 6, "conclusion": "success", "head_sha": "h1"},
            {"id": 13, "run_number": 7, "conclusion": "failure", "head_sha": "h0"}]
    calls = _pr_with_one_blob(monkeypatch, already_mirrored=False, runs=runs)
    assert mirror_blob.main(["--pr-number", "5", "--repo", "o/r", "--rerun-failed-checks"]) == 0
    assert ["gh", "api", "-X", "POST", RERUN.format(9)] in calls
    assert not any("rerun-failed-jobs" in c[-1] and c[-1] != RERUN.format(9) for c in calls)


def test_an_earlier_mirror_still_reruns_stale_checks(monkeypatch):
    runs = [{"id": 9, "run_number": 5, "conclusion": "failure", "head_sha": "h1"}]
    calls = _pr_with_one_blob(monkeypatch, already_mirrored=True, runs=runs)
    assert mirror_blob.main(["--pr-number", "5", "--repo", "o/r", "--rerun-failed-checks"]) == 0
    assert ["gh", "api", "-X", "POST", RERUN.format(9)] in calls


@pytest.mark.parametrize("argv_extra, runs", [
    ([], [{"id": 9, "run_number": 5, "conclusion": "failure", "head_sha": "h1"}]),  # not asked to
    (["--rerun-failed-checks"], [{"id": 9, "run_number": 5, "conclusion": "failure", "head_sha": "h0"}]),  # superseded
    (["--rerun-failed-checks", "--dry-run"], [{"id": 9, "run_number": 5, "conclusion": "failure", "head_sha": "h1"}]),
])
def test_no_rerun_unless_asked_for_the_current_head(monkeypatch, argv_extra, runs):
    calls = _pr_with_one_blob(monkeypatch, already_mirrored=False, runs=runs)
    assert mirror_blob.main(["--pr-number", "5", "--repo", "o/r", *argv_extra]) == 0
    assert not any("rerun-failed-jobs" in c[-1] for c in calls)


def test_mirroring_stays_a_maintainers_dispatch():
    """No workflow mirrors on a pull request's own event: the upload needs a write token and a person's decision."""
    workflows = ROOT / ".github" / "workflows"
    assert not (workflows / "mirror-blob-auto.yml").exists()
    text = (workflows / "mirror-blob.yml").read_text()
    on = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert on.lstrip().startswith("workflow_dispatch:") and "pull_request" not in on and "workflow_run" not in on
    assert "--rerun-failed-checks" in text and "actions: write" in text


def test_mirror_only_diagnosis_omits_make_preflight():
    lines = [
        "ok    entry-1 (alpha_x_t=100)",
        "FAIL  entry-1: artifact deadbeef.txt.gz passed verification from its source URL and is queued for repository mirroring to https://example/deadbeef.txt.gz; PR checks will re-run automatically once mirrored (no author action needed)",
    ]
    assert pr_diagnosis_comment.is_mirror_only(lines) is True
    rendered = pr_diagnosis_comment.render(lines, "0123456789abcdef", "https://github.com/org/repo/actions/runs/1")
    assert "waiting on repository blob mirror" in rendered
    assert "make preflight" not in rendered

    mixed = lines + ["FAIL  entry-2: circuit exceeds max_qubits"]
    assert pr_diagnosis_comment.is_mirror_only(mixed) is False
    rendered_mixed = pr_diagnosis_comment.render(mixed, "0123456789abcdef", "https://github.com/org/repo/actions/runs/1")
    assert "make preflight" in rendered_mixed


def test_unmirrored_reason_mentions_auto_mirror(monkeypatch, tmp_path):
    d = tmp_path / "entry"
    d.mkdir()
    (d / "submission.json").write_text('{"artifact": {"blob": true}}\n')
    entry = {"name": "abc.txt.gz", "url": "https://example.com/abc.txt.gz"}
    monkeypatch.setattr(verify_changed.verify.layout, "blob_artifact", lambda raw: {"sha256": "abc"})
    monkeypatch.setattr(verify_changed.verify, "blob_pins", lambda: {})
    monkeypatch.setattr(verify_changed.verify.blobs, "default_release", lambda path: {"repo": "o/r", "tag": "data"})
    monkeypatch.setattr(verify_changed.verify.blobs, "artifact_pin", lambda art, rel, **kw: (entry, "https://u"))
    monkeypatch.setattr(verify_changed.verify.blobs, "check_mirror_exists", lambda e: False)
    reason = verify_changed._unmirrored_reason(d)
    assert "queued for repository mirroring" in reason
    assert "no author action needed" in reason and "mirror-blob workflow" in reason


def test_mirror_entry_uploads_verified_bytes(monkeypatch):
    payload = b"hello world" * 10
    sha = hashlib.sha256(payload).hexdigest()
    entry = {
        "name": f"{sha}.txt",
        "tag": "data",
        "size": len(payload),
        "sha256": sha,
        "uncompressed_size": len(payload),
        "uncompressed_sha256": sha,
        "encoding": "identity",
        "url": f"https://github.com/o/r/releases/download/data/{sha}.txt",
    }
    monkeypatch.setattr(mirror_blob, "asset_exists", lambda repo, tag, name: False)

    def fake_download(e, dest):
        pathlib.Path(dest).write_bytes(payload)

    commands = []
    monkeypatch.setattr(blobs, "_download", fake_download)
    monkeypatch.setattr(mirror_blob, "_run", lambda cmd, cwd=None: commands.append(cmd) or "")
    assert mirror_blob.mirror_entry(entry, "https://upstream/file.txt", "o/r") is True
    assert commands and commands[0][:4] == ["gh", "release", "upload", "data"]


def test_data_release_warns_above_500_assets(monkeypatch):
    monkeypatch.setattr(site_data.blobs, "release_usage", lambda p: {"assets": 500, "bytes": 10})
    assert "warning" not in site_data.data_release()
    monkeypatch.setattr(site_data.blobs, "release_usage", lambda p: {"assets": 501, "bytes": 10})
    info = site_data.data_release()
    assert "warning" in info and "1,000" in info["warning"]
