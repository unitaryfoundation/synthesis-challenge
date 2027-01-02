"""Tests for the trusted-checkout pipeline: validator integrity, the check runner, and verify_changed."""

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

import pytest

import check_validator_integrity as cvi
import run_pr_checks
import verify
import verify_changed

ROOT = pathlib.Path(__file__).resolve().parent.parent


# --- validator integrity ---

def test_this_tree_matches_its_pin():
    assert cvi.check(str(ROOT)) == 0


def _copy_trusted(tmp_path):
    for rel in cvi.trusted_files(str(ROOT)) + ("verify/validator_manifest.json",):
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dst)
    return tmp_path


def test_a_changed_trusted_file_fails_until_re_pinned(tmp_path, capsys):
    root = _copy_trusted(tmp_path)
    (root / "verify" / "verify.py").write_text((root / "verify" / "verify.py").read_text() + "\n# edited\n")
    assert cvi.check(str(root)) == 1
    assert "verify/verify.py: changed" in capsys.readouterr().out
    assert cvi.update(str(root)) == 0
    assert cvi.check(str(root)) == 0


def test_a_new_unpinned_check_is_caught(tmp_path, capsys):
    root = _copy_trusted(tmp_path)
    (root / "verify" / "check_new.py").write_text("print('hi')\n")
    assert cvi.check(str(root)) == 1
    assert "verify/check_new.py: not pinned" in capsys.readouterr().out


def test_workflows_and_suite_pins_are_trusted():
    import check_submission_scope as scope
    files = cvi.trusted_files(str(ROOT))
    for rel in (".github/workflows/pr-checks.yml", ".github/CODEOWNERS", "calibration/calibrate_caps.py",
                "suite/suite.json", "suite/tasks/MANIFEST.json", "uv.lock", ".python-version", "verify/verify.py",
                "verify/run_pr_checks.py", "schemas/submission.schema.json", "schemas/PINS.json"):
        assert rel in files
    assert scope.is_critical(".python-version")
    assert scope.is_critical("calibration/calibrate_caps.py")
    assert scope.classify(["calibration/calibrate_caps.py"]) == (1, ["calibration/calibrate_caps.py"])
    for rel in ("verify/envelope_schema.py", "schemas/submission.schema.json", "schemas/PINS.json"):
        assert rel in verify.VERIFIER_FILES


# --- check runner ---

def test_maintainers_are_the_codeowners():
    assert run_pr_checks.maintainers(ROOT / ".github" / "CODEOWNERS") == ["mathysrennela", "vprusso", "farlab"]


def test_every_planned_check_exists_and_is_trusted():
    args = type("A", (), {"root": "x", "base": "origin/main", "author": "a", "repo": "o/r", "pr_number": 1,
                          "body_file": "b"})()
    trusted = cvi.trusted_files(str(ROOT))
    for _, script, _ in run_pr_checks.plan(args):
        assert (ROOT / "verify" / script).is_file() and f"verify/{script}" in trusted


def test_runner_fails_a_missing_check_and_reports_every_failure(tmp_path, monkeypatch, capsys):
    (tmp_path / "check_submission_scope.py").write_text("import sys; sys.exit(1)\n")
    (tmp_path / "check_size_budget.py").write_text("import sys; sys.exit(0)\n")
    (tmp_path / "check_prose.py").write_text("import sys; sys.exit(3)\n")
    monkeypatch.setattr(run_pr_checks, "HERE", tmp_path)
    monkeypatch.setattr(run_pr_checks, "maintainers", lambda path: ["someone"])
    code = run_pr_checks.main(["--root", "r", "--author", "a", "--pr-number", "1", "--repo", "o/r",
                               "--body-file", "b"])
    out = capsys.readouterr().out
    assert code == 1
    assert "submission scope" in out and "FAILED (exit 1)" in out and "FAILED (exit 3)" in out
    assert "is missing from the trusted checkout" in out
    assert "size budget" in out and "  ok" in out



# --- verify_changed ---

def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def pr_tree(tmp_path):
    root = tmp_path / "submitted"
    (root / "submissions").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.org")
    _git(root, "config", "user.name", "t")
    (root / "README.md").write_text("x\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    _git(root, "switch", "-qc", "pr")
    return root


# Any committed H2 baseline will do as a template; the set of baselines changes with the suite.
H2_BASELINE = next((d.name for d in sorted((ROOT / "submissions").glob("baseline-h2-*")) if d.is_dir()), None)


def _add(root, sub_id, src=H2_BASELINE, mutate=None, version=None):
    """Commit a copy of a committed entry as a new submission.

    The copy is restamped to `version`, by default the suite's current version,
    which a new submission may always name; the committed baselines keep the
    version they were recorded at.
    """
    d = root / "submissions" / sub_id
    shutil.copytree(ROOT / "submissions" / src, d)
    env = json.loads((d / "submission.json").read_text())
    env["submission_id"] = sub_id
    env.pop("baseline", None)  # a copy under a new id is an ordinary submission
    env.setdefault("training_regime", "general")  # required of a new submission; the baselines predate it
    version = verify.load_suite()["version"] if version is None else version
    task_id = env["task_ids"][0].partition("@")[0]
    env["challenge_version"] = version
    env["task_ids"] = [f"{task_id}@{version}"]
    if mutate:
        mutate(d, env)
    (d / "submission.json").write_text(json.dumps(env, indent=1) + "\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", sub_id)


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_verify_changed_verifies_added_submissions(pr_tree, tmp_path, capsys):
    _add(pr_tree, "good-entry")
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main", "--out-dir", str(tmp_path / "r")]) == 0
    assert "ok    good-entry" in capsys.readouterr().out
    assert json.loads((tmp_path / "r" / "good-entry.receipt.json").read_text())["passed"]


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_verify_changed_fails_a_bad_submission(pr_tree, capsys):
    def corrupt(d, env):
        (d / "circuit.txt").write_text((d / "circuit.txt").read_text() + "Rz 0\n")
    _add(pr_tree, "bad-entry", mutate=corrupt)
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 1
    assert "FAIL  bad-entry" in capsys.readouterr().out


def test_verify_changed_with_nothing_added_passes(pr_tree, capsys):
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 0
    assert "nothing to verify" in capsys.readouterr().out


def test_verify_changed_fails_closed_on_a_bad_base(pr_tree, capsys):
    assert verify_changed.main(["--root", str(pr_tree), "--base", "no-such-ref"]) == 1
    assert "failing closed" in capsys.readouterr().out


@pytest.mark.parametrize("rel", [".github/workflows/evil.yaml", ".github/actions/a/action.yml",
                                 "verify/sub/mod.py", "verify/extra.json", ".github/workflows/.hidden.yml"])
def test_any_new_file_under_github_or_verify_must_be_pinned(tmp_path, capsys, rel):
    root = _copy_trusted(tmp_path)
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text("x\n")
    assert cvi.check(str(root)) == 1
    assert f"{rel}: not pinned" in capsys.readouterr().out


def test_removing_a_trusted_file_fails_even_when_unpinned(tmp_path, capsys):
    root = _copy_trusted(tmp_path)
    (root / "verify" / "check_prose.py").unlink()
    assert cvi.check(str(root)) == 1
    manifest = root / "verify" / "validator_manifest.json"
    m = json.loads(manifest.read_text())
    del m["files"]["verify/check_prose.py"]
    manifest.write_text(json.dumps(m))
    capsys.readouterr()
    assert cvi.check(str(root)) == 1
    assert "verify/check_prose.py: missing from tree" in capsys.readouterr().out


def test_caches_and_the_manifest_itself_are_not_pinned(tmp_path):
    root = _copy_trusted(tmp_path)
    (root / "verify" / "__pycache__").mkdir()
    (root / "verify" / "__pycache__" / "x.pyc").write_bytes(b"\0")
    files = cvi.trusted_files(str(root))
    assert "verify/validator_manifest.json" not in files and not any("__pycache__" in f for f in files)
    assert cvi.check(str(root)) == 0


def test_codeowners_has_a_catch_all_and_leaves_only_submissions_unowned():
    lines = [l.split() for l in (ROOT / ".github" / "CODEOWNERS").read_text().splitlines()
             if l.strip() and not l.startswith("#")]
    assert lines[0] == ["*", "@mathysrennela", "@vprusso", "@farlab"]
    assert lines[1:] == [["/submissions/"]]


@pytest.mark.parametrize("rel", ["submissions/\u00e9.txt", "submissions/\u00e9/circuit.txt", 'submissions/a"b/circuit.txt'])
def test_verify_changed_does_not_miss_quoted_paths(pr_tree, capsys, rel):
    p = pr_tree / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("synthesis-circuit 1\n")
    _git(pr_tree, "add", "-A")
    _git(pr_tree, "commit", "-qm", "odd path")
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 1
    assert "nothing to verify" not in capsys.readouterr().out


def test_a_grown_trusted_set_is_reported(tmp_path, capsys):
    root = _copy_trusted(tmp_path)
    (root / "verify" / "check_new.py").write_text("print('hi')\n")
    cvi.update(str(root))
    capsys.readouterr()
    assert cvi.check(str(root)) == 0
    assert "verify/check_new.py: added to the trusted files by this change" in capsys.readouterr().out


# --- the workflow's trust boundary ---

WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_trust_boundary(path):
    text = path.read_text()
    assert "pull_request_target" not in text
    assert re.search(r"^permissions:\n  contents: read\n", text, re.M), "default permissions must be read-only"
    for uses in re.findall(r"uses:\s*(\S+)", text):
        # An action in a subdirectory of its repository, such as actions/cache/save, is pinned the same way.
        assert re.fullmatch(r"[\w.-]+/[\w.-]+(?:/[\w.-]+)*@[0-9a-f]{40}", uses), f"action not pinned by commit: {uses}"
    assert text.count("persist-credentials: false") == text.count("actions/checkout@")
    # A cache a pull request could seed must never reach a trusted step: uv's cache stays off.
    assert "enable-cache: true" not in text
    assert text.count("enable-cache: false") == text.count("astral-sh/setup-uv@")
    # Untrusted event text reaches scripts only through the environment.
    for field in ("github.event.pull_request.body", "github.event.pull_request.title", "github.head_ref"):
        for line in text.splitlines():
            if field in line:
                assert re.match(r"\s+[A-Z_]+: \$\{\{ " + re.escape(field) + r" \}\}$", line), line


def test_the_checks_job_runs_only_trusted_code():
    text = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text()
    job = text.split("\n  checks:\n", 1)[1]
    assert "path: submitted" in job and 'git worktree add --detach ../trusted' in job
    for line in job.splitlines():
        if line.strip().startswith(("run:", "python3 ", "uv run")):
            assert "../submitted/" not in line.split("--root")[0], line
    assert "working-directory: submitted" in job.split("capture the PR body")[0]
    assert job.count("working-directory: trusted") >= 2
    assert "for attempt in 1 2" in job and "124" in job
    scope_job = text.split("\n  scope:\n", 1)[1].split("\n  unit:\n", 1)[0]
    assert "data_only=true" in scope_job and "grep -qvE " in scope_job
    sweep_job = text.split("\n  sweep:\n", 1)[1].split("\n  tests:\n", 1)[0]
    assert "verify/verify_changed.py --root . --all" in sweep_job


@pytest.mark.parametrize("files,expected_data_only", [
    (["submissions/my-entry/circuit.txt", "submissions/my-entry/submission.json"], True),
    (["submissions/my-entry/circuit.txt", "submissions/my-entry/submission.json", "notes/my-entry.md"], True),
    (["notes/my-entry.md"], True),
    (["notes/TEMPLATE.md"], False),
    (["notes/README.md"], False),
    (["fieldnotes/2026-12-21-hubbard-rate-classes-by-magnitude.md"], True),
    (["fieldnotes/TEMPLATE.md"], False),
    (["fieldnotes/README.md"], False),
    (["fieldnotes/undated.md"], False),
    (["submissions/my-entry/circuit.txt", "verify/verify.py"], False),
])
def test_pr_checks_data_only_path_filter(files, expected_data_only):
    text = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text()
    scope_job = text.split("\n  scope:\n", 1)[1].split("\n  unit:\n", 1)[0]
    m = re.search(r"grep -qvE '([^']+)'", scope_job)
    assert m is not None
    pattern = m.group(1)
    # Matches the workflow's `! printf '%s\n' "$files" | grep -qvE '<pattern>'`.
    proc = subprocess.run(
        ["grep", "-qvE", pattern],
        input="\n".join(files) + "\n",
        capture_output=True, text=True, check=False,
    )
    is_data_only = proc.returncode != 0
    assert is_data_only is expected_data_only


def test_validator_integrity_rejects_out_of_tree_and_symlink_manifest_keys(tmp_path, capsys):
    import hashlib
    outside = tmp_path / "outside.txt"
    outside.write_text("secret\n")
    outside_sha = hashlib.sha256(outside.read_bytes()).hexdigest()

    root = _copy_trusted(tmp_path / "submitted")
    manifest_path = root / "verify" / "validator_manifest.json"
    base_manifest = json.loads(manifest_path.read_text())

    # 1. Absolute path, parent traversal, backslashes, NUL bytes, and '.' components are rejected.
    for bad_key in (str(outside), "../outside.txt", "verify/../outside.txt", "./verify/verify.py",
                    "verify\\verify.py", "verify/x\x00y"):
        m = {**base_manifest, "files": {**base_manifest["files"], bad_key: outside_sha}}
        manifest_path.write_text(json.dumps(m))
        capsys.readouterr()
        assert cvi.check(str(root)) == 1
        assert "invalid manifest path" in capsys.readouterr().out

    # 2. Symlink inside --root pointing outside or inside the tree is rejected.
    (root / "escape-link.txt").symlink_to(outside)
    m = {**base_manifest, "files": {**base_manifest["files"], "escape-link.txt": outside_sha}}
    manifest_path.write_text(json.dumps(m))
    capsys.readouterr()
    assert cvi.check(str(root)) == 1
    assert "symlink" in capsys.readouterr().out
    (root / "escape-link.txt").unlink()

    (root / "local-target.txt").write_text("hi\n")
    local_sha = hashlib.sha256(b"hi\n").hexdigest()
    (root / "local-link.txt").symlink_to("local-target.txt")
    m = {**base_manifest, "files": {**base_manifest["files"], "local-link.txt": local_sha}}
    manifest_path.write_text(json.dumps(m))
    capsys.readouterr()
    assert cvi.check(str(root)) == 1
    assert "symlink" in capsys.readouterr().out
    (root / "local-link.txt").unlink()
    (root / "local-target.txt").unlink()

    # 3. Replacing a trusted file itself with a symlink is also rejected.
    manifest_path.write_text(json.dumps(base_manifest))
    target_file = root / "verify" / "check_prose.py"
    target_file.unlink()
    target_file.symlink_to(outside)
    capsys.readouterr()
    assert cvi.check(str(root)) == 1
    assert "symlink" in capsys.readouterr().out


def test_pull_requests_run_both_required_jobs():
    """Pull requests and pushes to main, nothing else: there is no merge queue (CONTRIBUTING.md, "Merging")."""
    text = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text()
    triggers = text.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert re.findall(r"^  ([a-z_]+):", triggers, re.M) == ["pull_request", "push"]
    tests_job = text.split("\n  tests:\n", 1)[1].split("\n  checks:\n", 1)[0]
    assert "\n    if: always()\n" in tests_job.split("\n    steps:", 1)[0]
    checks_job = text.split("\n  checks:\n", 1)[1]
    assert "    if: github.event_name == 'pull_request'\n" in checks_job
    assert checks_job.count("verify/run_pr_checks.py --root") == 1


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_verify_changed_all_verifies_every_submission(pr_tree, capsys):
    _add(pr_tree, "entry-one")
    _add(pr_tree, "entry-two")
    assert verify_changed.main(["--root", str(pr_tree), "--all"]) == 0
    out = capsys.readouterr().out
    assert "ok    entry-one" in out and "ok    entry-two" in out


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_verify_changed_timeout_exits_124_without_writing_invalid_receipt(pr_tree, tmp_path, monkeypatch, capsys):
    import time
    _add(pr_tree, "slow-entry")
    monkeypatch.setattr(verify, "verify_submission_dir", lambda p, **_kw: time.sleep(5))
    out_dir = tmp_path / "receipts"
    rc = verify_changed.main(["--root", str(pr_tree), "--base", "main", "--out-dir", str(out_dir),
                              "--timeout-seconds", "0.05"])
    out = capsys.readouterr().out
    assert rc == verify_changed.TIMEOUT_EXIT_CODE
    assert "TIMEOUT  slow-entry" in out and "not an invalid entry" in out
    assert not (out_dir / "slow-entry.receipt.json").exists()


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_verify_changed_second_sigterm_still_exits_124(pr_tree, tmp_path, monkeypatch, capsys):
    """`timeout` signals the child and its process group, and uv forwards: two SIGTERMs are normal."""
    import os
    import signal

    _add(pr_tree, "slow-entry")

    def two_signals(_p, **_kw):
        os.kill(os.getpid(), signal.SIGTERM)

    real_print = print

    def print_then_signal(*a, **kw):
        # A second SIGTERM arriving while the timeout is being reported.
        os.kill(os.getpid(), signal.SIGTERM)
        real_print(*a, **kw)

    monkeypatch.setattr(verify, "verify_submission_dir", two_signals)
    monkeypatch.setattr(verify_changed, "print", print_then_signal, raising=False)
    prev = signal.getsignal(signal.SIGTERM)
    rc = verify_changed.main(["--root", str(pr_tree), "--base", "main", "--out-dir", str(tmp_path / "r")])
    assert rc == verify_changed.TIMEOUT_EXIT_CODE
    assert "TIMEOUT  slow-entry" in capsys.readouterr().out
    assert signal.getsignal(signal.SIGTERM) == prev


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_verify_changed_accepts_an_older_accepted_version_on_a_pr(pr_tree, monkeypatch, capsys):
    """A bump no longer invalidates an open submission pull request that names the version before it."""
    base_suite = verify.load_suite()
    old_version = base_suite["version"]
    major, minor = old_version.split(".")[:2]
    new_version = f"{major}.{int(minor) + 1}.0"  # distinct from the current version, so the test outlives a bump
    bumped = {**base_suite, "version": new_version, "compatible_versions": [*base_suite["compatible_versions"],
                                                                          old_version]}
    monkeypatch.setattr(verify, "load_suite", lambda: bumped)
    _add(pr_tree, "legacy-entry", version=old_version)
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 0
    assert "ok    legacy-entry" in capsys.readouterr().out

    # Once the bump changes the entry's task file, it records the task as revised, and a new entry naming an
    # older version is refused; the --all sweep still accepts a merged entry that names it.
    task_id = json.loads((pr_tree / "submissions" / "legacy-entry" / "submission.json").read_text())["task_ids"][0]
    task_id = task_id.partition("@")[0]
    revised = {**bumped, "tasks": [{**t, "revised": new_version} if t["id"] == task_id else t
                                   for t in bumped["tasks"]]}
    monkeypatch.setattr(verify, "load_suite", lambda: revised)
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  legacy-entry" in out and "older than" in out
    assert verify_changed.main(["--root", str(pr_tree), "--all"]) == 0
    assert "ok    legacy-entry" in capsys.readouterr().out


def test_calibrate_caps_workflow_runs_on_pinned_runner():
    wf = (ROOT / ".github" / "workflows" / "calibrate-caps.yml").read_text()
    assert "workflow_dispatch:" in wf
    assert "runs-on: ubuntu-24.04" in wf
    assert "enable-cache: false" in wf
    assert "calibration/calibrate_caps.py" in wf
    # Where the run happened is read from the environment, never declared by a flag.
    assert "--pinned-runner" not in wf
    # The step propagates the script's exit status after writing the summary.
    assert 'exit "$rc"' in wf
    assert "actions/upload-artifact@" in wf
    # Six calibrations in one dispatch, the fewest the rule takes the slowest of (issue #355), each kept
    # under its own name, and no concurrency group, whose waiting run a newer dispatch would cancel.
    assert "run: [1, 2, 3, 4, 5, 6]" in wf
    assert "fail-fast: false" in wf
    assert "name: caps-run-${{ matrix.run }}" in wf
    assert "concurrency:" not in wf
    assert "calibration/slowest_caps.py" in wf


def _caps_run(dense_cap, worst_s, work_cap, family_s, runner="r", largest_entry=0):
    return {"budget_seconds": 60.0, "family_budget_seconds": 480.0, "bound_budget_seconds": 300.0,
            "pinned_runner": True, "runner": runner, "family_worst_case_s": {"fam": family_s},
            "bound_rows": [{"task": "big", "draft_work_cap": 100, "work_cap_within_budget": work_cap,
                            "seconds_at_draft_cap": 10.0 + worst_s, "draft_work_cap_fits": work_cap >= 100}],
            "rows": [{"task": "t", "ancillas": 0, "gate_cap_without_dense_cap": 10 * dense_cap,
                      "dense_op_cap_with_draft_gate_cap": dense_cap, "draft_dense_op_cap": 500,
                      "draft_dense_op_cap_fits": dense_cap >= 500, "worst_case_s_at_draft_caps": worst_s,
                      "largest_entry_dense_ops": largest_entry}]}


def test_slowest_caps_keeps_the_slowest_run_per_task(tmp_path, capsys):
    sys.path.insert(0, str(ROOT / "calibration"))
    import slowest_caps

    paths = []
    for i, args in enumerate([(700, 40.0, 150, 300.0), (600, 50.0, 120, 350.0), (650, 45.0, 140, 320.0)]):
        paths.append(tmp_path / f"caps-run-{i}.json")
        paths[-1].write_text(json.dumps(_caps_run(*args, runner=f"r{i}")))
    out, summary = tmp_path / "slowest.json", tmp_path / "summary.md"
    assert slowest_caps.main([*map(str, paths), "--out", str(out), "--summary", str(summary), "--min-runs", "3"]) == 0
    result = json.loads(out.read_text())
    assert result["runs"] == 3 and result["pinned_runner"] and result["runners"] == ["r0", "r1", "r2"]
    (row,) = result["rows"]
    assert row["dense_op_cap_with_draft_gate_cap"] == 600 and row["gate_cap_without_dense_cap"] == 6000
    assert row["worst_case_s_at_draft_caps"] == 50.0 and row["runs"] == 3
    (bound,) = result["bound_rows"]
    assert bound["work_cap_within_budget"] == 120 and bound["seconds_at_draft_cap"] == 60.0
    assert result["family_worst_case_s"] == {"fam": 350.0}
    assert "| t | 0 | 3 | 6000 | 600 | 500 | yes | 0 | 500 | 50.0 |" in summary.read_text()

    # Fewer runs than the rule takes the slowest of fail the job, even when every cap fits.
    assert slowest_caps.main(list(map(str, paths))) == 1
    assert "only 3 runs were read" in capsys.readouterr().out

    # A draft cap that fits in two runs but not in the slowest one fails the job, and the rule
    # gives the fitting cap rounded down to a multiple of 10.
    paths[1].write_text(json.dumps(_caps_run(457, 50.0, 120, 350.0)))
    assert slowest_caps.main([*map(str, paths), "--out", str(out), "--min-runs", "3"]) == 1
    assert "::error::t (0 ancillas)" in capsys.readouterr().out
    assert json.loads(out.read_text())["rows"][0]["cap_under_rule"] == 450

    # A cap is never lowered below a merged entry: one with 495 dense ops holds the cap of 500,
    # which passes with a note; one with 480 holds only 480.
    paths[1].write_text(json.dumps(_caps_run(457, 50.0, 120, 350.0, largest_entry=495)))
    assert slowest_caps.main([*map(str, paths), "--out", str(out), "--min-runs", "3"]) == 0
    (row,) = json.loads(out.read_text())["rows"]
    assert row["draft_dense_op_cap_held"] and row["cap_under_rule"] == 500
    paths[1].write_text(json.dumps(_caps_run(457, 50.0, 120, 350.0, largest_entry=480)))
    assert slowest_caps.main([*map(str, paths), "--out", str(out), "--min-runs", "3"]) == 1
    assert json.loads(out.read_text())["rows"][0]["cap_under_rule"] == 480
    capsys.readouterr()

    # A run that wrote no caps.json is skipped with a warning; none at all is an error.
    paths[1].write_text(json.dumps(_caps_run(600, 50.0, 120, 350.0)))
    assert slowest_caps.main([str(paths[0]), str(tmp_path / "missing.json"), "--min-runs", "1"]) == 0
    assert "::warning::" in capsys.readouterr().out
    assert slowest_caps.main([str(tmp_path / "missing.json"), "--min-runs", "1"]) == 1


@pytest.mark.parametrize("bad_hash", [5, None, ["a"], {"sha": "x"}, "abc", "A" * 64])
def test_validator_integrity_reports_a_malformed_hash_without_a_traceback(tmp_path, capsys, bad_hash):
    root = _copy_trusted(tmp_path)
    manifest_path = root / "verify" / "validator_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["verify/verify.py"] = bad_hash
    manifest_path.write_text(json.dumps(manifest))
    assert cvi.check(str(root)) == 1
    out = capsys.readouterr().out
    assert "manifest hashes must be 64-character lowercase hex SHA-256 strings" in out
    assert "'verify/verify.py'" in out


def test_validator_integrity_reports_a_non_object_manifest(tmp_path, capsys):
    root = _copy_trusted(tmp_path)
    (root / "verify" / "validator_manifest.json").write_text("[]\n")
    assert cvi.check(str(root)) == 1
    assert "integrity manifest must be a JSON object" in capsys.readouterr().out


# --- baselines with a new task, warnings and parallel sweeps ---

@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_only_a_baseline_this_checkout_cannot_read_is_deferred(pr_tree, capsys):
    def new_task(d, env):
        text = (d / "circuit.txt").read_text()
        (d / "circuit.txt").write_text(re.sub(r"(?m)^task .*$", "task new.task", text))

    def too_wrong(d, env):
        c = verify.parse_circuit_text((d / "circuit.txt").read_bytes())
        (d / "circuit.txt").write_text(verify.dumps_circuit(c["task_id"], c["n_qubits"], [["H", 0]]))

    _add(pr_tree, "baseline-new", mutate=new_task)
    _add(pr_tree, "baseline-known")
    _add(pr_tree, "baseline-wrong", mutate=too_wrong)
    _add(pr_tree, "bad-entry", mutate=lambda d, env: (d / "circuit.txt").write_text("nonsense\n"))
    suite = verify.load_suite()
    (pr_tree / "suite").mkdir()
    (pr_tree / "suite" / "suite.json").write_text(
        json.dumps({**suite, "baselines": [*suite["baselines"], "baseline-new", "baseline-known", "baseline-wrong"]}))
    _git(pr_tree, "add", "-A")
    _git(pr_tree, "commit", "-qm", "suite")
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 1
    out = capsys.readouterr().out
    assert "defer baseline-new" in out and "ok    baseline-new" not in out and "FAIL  bad-entry" in out
    # The trusted verifier judges the circuit of a baseline whose task it knows.
    assert "ok    baseline-known" in out and "circuit only" in out and "FAIL  baseline-wrong" in out
    assert out.count("defer ") == 1


def test_a_known_baseline_is_never_deferred(tmp_path):
    (tmp_path / "suite").mkdir()
    suite = verify.load_suite()
    (tmp_path / "suite" / "suite.json").write_text(json.dumps(suite))
    assert verify_changed.deferred_baselines(tmp_path, [suite["baselines"][0], "x"]) == set()
    (tmp_path / "suite" / "suite.json").write_text("not json")
    assert verify_changed.deferred_baselines(tmp_path, ["x"]) == set()


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_a_padded_copy_passes_with_a_warning(pr_tree, capsys):
    """Padding with X X changes the bytes, so the duplicate check passes it, but no ranked figure."""
    def pad(d, env):
        c = verify.parse_circuit_text((d / "circuit.txt").read_bytes())
        text = verify.dumps_circuit(c["task_id"], c["n_qubits"], [["X", 0], ["X", 0], *c["gates"]])
        (d / "circuit.txt").write_text(text)
        env["artifact"]["sha256"] = verify.sha256_bytes(text.encode())
    _add(pr_tree, "padded-entry", mutate=pad)
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main"]) == 0
    out = capsys.readouterr().out
    assert "ok    padded-entry" in out
    assert "::warning::padded-entry is valid but would not move the frontier" in out and H2_BASELINE in out


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_a_better_entry_gets_no_warning():
    task_id = verify.parse_circuit_text((ROOT / "submissions" / H2_BASELINE / "circuit.txt").read_bytes())["task_id"]
    receipt = {"submission_id": "x", "task_id": task_id, "resources": {"t_count": 0, "t_depth": 0, "ancillas": 0}}
    assert verify_changed.matched_or_beaten_by(receipt, ROOT / "submissions") == []


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_a_parallel_sweep_reports_the_same_verdicts_in_order(pr_tree, tmp_path, capsys):
    for sid in ("entry-a", "entry-c"):
        _add(pr_tree, sid)
    _add(pr_tree, "entry-b", mutate=lambda d, env: (d / "circuit.txt").write_text("nonsense\n"))
    assert verify_changed.main(["--root", str(pr_tree), "--all", "--jobs", "2", "--out-dir", str(tmp_path / "r")]) == 1
    lines = [line.split(":")[0] for line in capsys.readouterr().out.splitlines()]
    assert lines == ["ok    entry-a", "FAIL  entry-b", "ok    entry-c"]
    assert len(list((tmp_path / "r").glob("*.receipt.json"))) == 3


def test_workers_run_single_threaded_and_leave_the_environment_alone(monkeypatch):
    import os

    import worker_pool
    monkeypatch.setenv("OMP_NUM_THREADS", "7")
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    names = ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"]
    assert list(worker_pool.map_in_processes(os.getenv, names, 2)) == ["1", "1", "1"]
    assert os.environ["OMP_NUM_THREADS"] == "7" and "OPENBLAS_NUM_THREADS" not in os.environ


def test_stopping_early_does_not_wait_for_the_workers():
    import time

    import worker_pool
    results = worker_pool.map_in_processes(time.sleep, [0, 60, 60], 2)
    next(results)
    start = time.monotonic()
    results.close()
    assert time.monotonic() - start < 30


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_a_parallel_sweep_reports_its_timeout_as_a_sweep(pr_tree, capsys):
    for sid in ("entry-a", "entry-b"):
        _add(pr_tree, sid)
    assert verify_changed.main(["--root", str(pr_tree), "--all", "--jobs", "2", "--timeout-seconds", "0.05"]) == 124
    assert "TIMEOUT  parallel sweep, 2 of 2 not reported" in capsys.readouterr().out


SIGNAL_IN_POOL = """
import signal, sys, time
from concurrent.futures import ProcessPoolExecutor

verify_dir, root, where = sys.argv[1:]
sys.path.insert(0, verify_dir)

class SignalWhileHeld:
    def __init__(self, lock):
        self.lock, self.sent = lock, False
    def __enter__(self):
        self.lock.acquire()
        if not self.sent:
            self.sent = True
            signal.raise_signal(signal.SIGTERM)
    def __exit__(self, *exc):
        self.lock.release()

class SignalWhenCollected:
    def __del__(self):
        signal.raise_signal(signal.SIGTERM)

def never_done(_directory):
    time.sleep(600)

def submit(pool, *args, real=ProcessPoolExecutor.submit, seen=[]):
    if not seen:
        seen.append(1)
        if where == "lock":
            pool._shutdown_lock = SignalWhileHeld(pool._shutdown_lock)
        else:
            SignalWhenCollected()
    return real(pool, *args)

if __name__ == "__main__":
    import verify, verify_changed
    ProcessPoolExecutor.submit = submit
    verify.verify_submission_dir = never_done
    sys.exit(verify_changed.main(["--root", root, "--all", "--jobs", "2"]))
"""


@pytest.mark.parametrize("where", ["lock", "callback"])
def test_a_signal_inside_the_pool_code_still_ends_a_parallel_sweep(where, tmp_path):
    """Raised there, the timeout would leave a pool lock held (shutdown hangs) or be discarded (the sweep goes on)."""
    import os
    import signal

    for sid in ("entry-a", "entry-b"):
        (tmp_path / "submissions" / sid).mkdir(parents=True)
    script, log = tmp_path / "sweep.py", tmp_path / "log"
    script.write_text(SIGNAL_IN_POOL)
    with log.open("w") as f:  # a file: workers left by a hung sweep would hold a pipe open
        p = subprocess.Popen([sys.executable, str(script), str(ROOT / "verify"), str(tmp_path), where],
                             stdout=f, stderr=f, start_new_session=True)
        try:
            rc = p.wait(timeout=180)
        except subprocess.TimeoutExpired:
            pytest.fail(f"the sweep hung: {log.read_text()}")
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass  # nothing left of it
            p.wait()
    assert rc == verify_changed.TIMEOUT_EXIT_CODE, log.read_text()
    assert "TIMEOUT  parallel sweep, 2 of 2 not reported" in log.read_text()


def test_the_scope_check_is_told_the_author_and_the_maintainers():
    """Without an author it checks a baseline change for its shape alone, so anyone's would pass."""
    args = argparse.Namespace(root="r", base="b", author="mallory", pr_number="1", repo="o/r", body_file="f")
    [extra] = [extra for name, _, extra in run_pr_checks.plan(args) if name == "submission scope"]
    assert extra[extra.index("--author") + 1] == "mallory"
    owners = run_pr_checks.maintainers(ROOT / ".github" / "CODEOWNERS")
    assert owners and extra[extra.index("--maintainers") + 1] == ",".join(owners)


def test_the_runner_refuses_an_empty_author(capsys):
    with pytest.raises(SystemExit):
        run_pr_checks.main(["--root", "r", "--author", " ", "--pr-number", "1", "--repo", "o/r", "--body-file", "b"])


# --- every script a workflow runs is trusted ---

CODE_DIRS = ("verify", "site", "calibration", "baselines", "cli")


def _with_local_imports(rel):
    """`rel` and every module of this repository it imports, transitively."""
    import ast
    seen, todo = set(), [rel]
    while todo:
        cur = todo.pop()
        if cur in seen:
            continue
        seen.add(cur)
        names = set()
        for node in ast.walk(ast.parse((ROOT / cur).read_text())):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        todo += [f"{d}/{n}.py" for n in names for d in CODE_DIRS if (ROOT / d / f"{n}.py").is_file()]
    return seen


def _other_invocations(code):
    """Commands in a workflow that may run repository code other than as `python <path>.py`."""
    run = re.findall(r"(?<![\w./-])(python3?|bash|sh|source|make)[ \t]+(\S+)", code)
    other = [f"{cmd} {arg}" for cmd, arg in run
             if not (cmd.startswith("python") and re.fullmatch(r"[\w/-][\w./-]*\.py", arg) and arg[0] != "-")]
    uv = re.findall(r"\buv run((?:[ \t]+--\S+)*)[ \t]+(\S+)", code)
    return other + [f"uv run {arg}" for _, arg in uv if arg not in ("python", "pytest")] + re.findall(
        r"(?m)(?:^|[ \t;&|])(\.{1,2}/\S+\.(?:sh|py))\b", code)


@pytest.mark.parametrize("command", [
    "python3 -I cli/synth.py", "python3 -m recipes.rebuild", "bash recipes/run.sh", "sh x.sh", "make verify",
    "./run.sh", "uv run --frozen cli/synth.py", "uv run --frozen python -m recipes.rebuild"])
def test_other_ways_to_run_a_script_are_noticed(command):
    assert _other_invocations(f"        run: {command}\n")


def _refresh_publish_job(text):
    """The one job of refresh-generated-docs.yml that holds a write token.

    Its other job, `regenerate`, runs main's own research/ generators, which are not trusted files, so it must hold
    a read-only token; `publish` commits what it hands over and may run trusted scripts only.
    """
    regenerate, publish = text.split("\n  regenerate:\n", 1)[1].split("\n  publish:\n", 1)
    assert "    permissions:\n      contents: read\n    outputs:" in regenerate
    assert ": write" not in regenerate and "GH_TOKEN" not in regenerate and "github.token" not in regenerate
    assert "contents: write" in publish and "pull-requests: write" in publish
    return publish


def test_the_refresh_workflow_never_pushes_to_main_or_forces():
    text = (ROOT / ".github" / "workflows" / "refresh-generated-docs.yml").read_text()
    publish = _refresh_publish_job(text)
    assert "--force" not in publish and "push -f" not in publish and "HEAD:refs/heads/$BRANCH" in publish
    assert "BRANCH: bot/refresh-generated-docs" in publish
    assert "Close and reopen this PR, or click Update branch, to start its checks." in publish
    assert "github.ref == 'refs/heads/main'" in text


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_script_a_workflow_runs_is_pinned_and_critical(path):
    import check_submission_scope as scope
    text = path.read_text()
    if path.name == "refresh-generated-docs.yml":
        text = _refresh_publish_job(text)
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    scripts = set(re.findall(r"\bpython3? ([\w./-]+\.py)\b", code))
    # Any other way to run a script (python -m, a python flag, a shell script, make) would escape the pattern above.
    assert not _other_invocations(code)
    if path.name in ("pr-checks.yml", "site.yml", "reverify.yml", "hygiene.yml", "main-health.yml"):
        assert scripts, "the pattern above no longer finds this workflow's scripts"
    needed = set().union(*map(_with_local_imports, scripts)) if scripts else set()
    trusted = cvi.trusted_files(str(ROOT))
    assert not [f for f in needed if f not in trusted], "not pinned by check_validator_integrity.py"
    assert not [f for f in needed if not scope.is_critical(f)], "not critical in check_submission_scope.py"
    # A sparse checkout must bring every module its script imports.
    if "sparse-checkout:" in text:
        assert not [f for f in needed if f not in text]


def test_validator_integrity_refuses_an_oversized_trusted_file_without_reading_it(tmp_path, capsys):
    """A sparse file of a gibibyte under verify/: the check stops at the cap, at once and in little memory."""
    root = _copy_trusted(tmp_path)
    with open(root / "verify" / "huge.bin", "wb") as f:
        f.truncate(2 ** 30)
    started = time.monotonic()
    assert cvi.check(str(root)) == 1
    out = capsys.readouterr().out
    assert f"verify/huge.bin is {2 ** 30} bytes, over the {cvi.MAX_TRUSTED_FILE_BYTES}-byte cap" in out, out
    assert cvi.update(str(root)) == 1
    assert "over the" in capsys.readouterr().out
    assert time.monotonic() - started < 5


def test_the_trusted_hash_streams_and_stops_at_the_cap(tmp_path):
    (tmp_path / "f").write_bytes(b"x" * 3000)
    assert cvi._sha256(str(tmp_path), "f", cap=3000) == hashlib.sha256(b"x" * 3000).hexdigest()
    with pytest.raises(cvi.TooLarge):
        cvi._sha256(str(tmp_path), "f", cap=2999)
    (tmp_path / "link").symlink_to("f")
    with pytest.raises(OSError):
        cvi._sha256(str(tmp_path), "link")


@pytest.mark.skipif(H2_BASELINE is None, reason="needs baselines")
def test_an_added_entry_gets_a_summary_the_diagnosis_comment_reads(pr_tree, tmp_path):
    """verify_changed.py writes the summary pr-diagnosis.yml posts on a passing run; the two must agree."""
    import pr_diagnosis_comment

    def pad(d, env):
        c = verify.parse_circuit_text((d / "circuit.txt").read_bytes())
        text = verify.dumps_circuit(c["task_id"], c["n_qubits"], [["X", 0], ["X", 0], *c["gates"]])
        (d / "circuit.txt").write_text(text)
        env["artifact"]["sha256"] = verify.sha256_bytes(text.encode())
    _add(pr_tree, "padded-entry", mutate=pad)
    out = tmp_path / "receipts"
    assert verify_changed.main(["--root", str(pr_tree), "--base", "main", "--out-dir", str(out)]) == 0
    receipt = json.loads((out / "padded-entry.receipt.json").read_text())
    summary = json.loads((out / "padded-entry.summary.json").read_text())
    assert pr_diagnosis_comment.parse_summary("padded-entry", summary) == summary
    assert summary["target"] == receipt["task_id"] and H2_BASELINE in summary["matched_or_beaten_by"]
    assert summary["sizes"] == [{"size": None, "scored": True,
                                 "figures": {a: receipt["resources"][a] for a in ("t_count", "t_depth", "ancillas")}}]
    # The sweep writes receipts only: no pull request to comment on.
    assert verify_changed.main(["--root", str(pr_tree), "--all", "--out-dir", str(tmp_path / "all")]) == 0
    assert not list((tmp_path / "all").glob("*.summary.json"))


def test_a_family_summary_is_one_the_diagnosis_comment_reads():
    import pr_diagnosis_comment
    receipt = {"submission_id": "fam-entry", "family_id": "heisenberg-chain-t1", "sizes": [
        {"size": 8, "scored": True, "resources": {"t_count": 4, "t_depth": 3, "ancillas": 0, "gates": 90}},
        {"size": 12, "scored": False, "resources": {"t_count": 6, "t_depth": 3, "ancillas": 0, "gates": 130}}]}
    summary = json.loads(json.dumps(verify_changed.pr_summary(receipt, ["baseline-x"])))
    assert pr_diagnosis_comment.parse_summary("fam-entry", summary) == summary
    assert summary["sizes"][1] == {"size": 12, "scored": False, "figures": {"t_count": 6, "t_depth": 3, "ancillas": 0}}


def test_a_passing_checks_job_uploads_its_receipts():
    text = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text()
    checks_job = text.split("\n  checks:\n", 1)[1]
    upload = checks_job.split("- name: keep the receipts\n", 1)[1]
    assert upload.startswith("        if: success()\n        uses: actions/upload-artifact@")
    assert "name: receipts\n" in upload and "path: ${{ runner.temp }}/receipts\n" in upload
    assert '--out-dir "$RUNNER_TEMP/receipts"' in checks_job.split("- name: keep the receipts\n", 1)[0]
    diagnosis = (ROOT / ".github" / "workflows" / "pr-diagnosis.yml").read_text()
    assert "actions: read" in diagnosis and "verify/frontier.py" in diagnosis
