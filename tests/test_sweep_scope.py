"""The compatibility sweep runs exactly when a pull request changes an input of the board's receipt memo, or the suite."""

import ast
import os
import pathlib
import subprocess
import sys

import pytest

import board_memo
import check_submission_scope as S
import site_data
import sweep_scope
import verify

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text()
# Trusted paths that cannot change a committed entry's verdict: the board, the workflows, the other checks.
NOT_VERDICT_INPUTS = ("site/build.py", "site/site_data.py", "site/site_pages.py", ".github/workflows/pr-checks.yml",
                      ".github/workflows/site.yml", "verify/check_prose.py", "verify/run_pr_checks.py",
                      "verify/check_submission_scope.py", "calibration/calibrate_caps.py", "conftest.py")


def _step(job, step_id):
    """The shell script of the step with `id: step_id` in `job` of pr-checks.yml."""
    lines = WORKFLOW.split(f"\n  {job}:\n", 1)[1].splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"id: {step_id}")
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run + 1]) - len(lines[run + 1].lstrip())
    body = []
    for line in lines[run + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:])
    return "\n".join(body) + "\n"


def _repo(tmp_path, path):
    """A repository whose main has `path`, and a HEAD that changes it."""
    root = tmp_path / "repo"
    root.mkdir()

    def git(*a):
        subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text("base\n")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    (root / path).write_text("changed\n")
    git("commit", "-q", "-am", "change")
    return root


def _run_sweep_step(tmp_path, path, trusted_changed="true"):
    """Run the scope job's sweep step on a pull request that changes `path`, as GitHub would; return its output.

    A stand-in for uv runs the step's `uv run ... python <script>` with this interpreter and this checkout's
    script, so the step reads the memo key of the code under test.
    """
    root = _repo(tmp_path, path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_uv = bin_dir / "uv"
    fake_uv.write_text(
        '#!/bin/sh\n'
        'echo "uv $*" >> "$UV_CALLS"\n'
        '[ "$1" = sync ] && exit 0\n'
        'shift\n'
        'while [ "${1#--}" != "$1" ]; do shift; done\n'
        '[ "$1" = python ] || exit 99\n'
        'shift\n'
        'script=$1\n'
        'shift\n'
        'exec "$REAL_PYTHON" "$REAL_ROOT/$script" "$@"\n')
    fake_uv.chmod(0o755)
    out, summary, calls = tmp_path / "output", tmp_path / "summary", tmp_path / "uv_calls"
    env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path), "BASE": "main",
           "TRUSTED_CHANGED": trusted_changed, "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(summary),
           "UV_CALLS": str(calls), "REAL_PYTHON": sys.executable, "REAL_ROOT": str(ROOT)}
    subprocess.run(["bash", "-e", "-c", _step("scope", "sweep")], cwd=root, env=env, check=True, capture_output=True)
    flags = dict(line.split("=", 1) for line in out.read_text().split())
    return flags, (calls.read_text() if calls.exists() else "")


@pytest.mark.parametrize("path", [*site_data.memo_key_paths(), "suite/tasks/some-task.json",
                                  "suite/hamiltonians/x.json"])
def test_a_change_to_an_input_of_the_memo_key_or_the_suite_runs_the_sweep(tmp_path, path):
    assert sweep_scope.needs_sweep([path])
    # The step behind it runs only for a trusted change, so each input must be one.
    assert S.is_critical(path)
    flags, calls = _run_sweep_step(tmp_path, path)
    assert flags == {"sweep": "true"}
    assert "uv run --frozen --no-dev python verify/sweep_scope.py --root . --base origin/main" in calls


@pytest.mark.parametrize("path", NOT_VERDICT_INPUTS)
def test_a_trusted_change_that_cannot_alter_a_verdict_runs_no_sweep(tmp_path, path):
    assert S.is_critical(path) and not sweep_scope.needs_sweep([path])
    flags, _ = _run_sweep_step(tmp_path, path)
    assert flags == {"sweep": "false"}
    assert "skipping the compatibility sweep" in (tmp_path / "summary").read_text()


def test_an_untrusted_change_runs_no_sweep_and_installs_nothing(tmp_path):
    flags, calls = _run_sweep_step(tmp_path, "README.md", trusted_changed="false")
    assert flags == {"sweep": "false"} and calls == ""


def test_the_sweep_fails_closed_when_git_cannot_list_the_change(tmp_path, capsys):
    root = _repo(tmp_path, "uv.lock")
    assert sweep_scope.main(["--root", str(root), "--base", "no-such-rev"]) == 1
    assert "true" not in capsys.readouterr().out.split()


def test_the_workflow_runs_the_sweep_on_the_steps_answer():
    scope_job = WORKFLOW.split("\n  scope:\n", 1)[1].split("\n  unit:\n", 1)[0]
    assert "      sweep: ${{ steps.sweep.outputs.sweep }}\n" in scope_job
    assert "if: steps.scope.outputs.trusted_changed == 'true'" in scope_job  # uv only for a trusted change
    sweep_job = WORKFLOW.split("\n  sweep:\n", 1)[1].split("\n  tests:\n", 1)[0]
    assert "    if: needs.scope.outputs.sweep == 'true'\n" in sweep_job
    tests_job = WORKFLOW.split("\n  tests:\n", 1)[1].split("\n  checks:\n", 1)[0]
    assert "SWEEP_NEEDED: ${{ needs.scope.outputs.sweep }}" in tests_job
    assert "METADATA_ONLY: ${{ needs.scope.outputs.metadata_only }}" in tests_job
    assert 'case "$DATA_ONLY/$METADATA_ONLY/$SWEEP_NEEDED" in' in tests_job
    assert "false/true/false) metadata=success unit=skipped sweep=skipped ;;" in tests_job
    assert "false/false/false) metadata=skipped unit=success sweep=skipped ;;" in tests_job
    assert "false/false/true) metadata=skipped unit=success sweep=success ;;" in tests_job


def test_the_memo_key_and_memo_key_paths_name_the_same_files(tmp_path, monkeypatch):
    """The key hashes exactly the files the sweep watches: none the sweep would miss, none the key would ignore."""
    # Every module the verifier imports is hashed into the key.
    closure, todo = set(), ["verify/verify.py"]
    while todo:
        cur = todo.pop()
        if cur in closure:
            continue
        closure.add(cur)
        for node in ast.walk(ast.parse((ROOT / cur).read_text())):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            todo += [f"verify/{n.split('.')[0]}.py" for n in names if (ROOT / "verify" / f"{n.split('.')[0]}.py").is_file()]
    assert closure <= set(verify.VERIFIER_FILES)
    assert set(verify.verifier_hashes()) == set(verify.VERIFIER_FILES) <= set(site_data.memo_key_paths())
    # Every key hashes each file of memo_key_paths that is not a verifier file, whole, and the part of each
    # verifier file its entry reads: the lockfile pins numpy and scipy, pyproject.toml's [tool.uv] table changes
    # how uv installs them, .python-version pins the Python; machine is the runner's.
    paths = site_data.memo_key_paths()
    assert len(set(paths)) == len(paths)
    assert {"uv.lock", "pyproject.toml", ".python-version"} <= set(paths)
    ctx = board_memo.Context(ROOT, verify.load_suite(), paths)
    menv = ctx.environment
    assert set(menv) == {"inputs_sha256", "python", "machine", "numpy", "scipy", "mpmath"}
    others = [p for p in paths if p not in verify.VERIFIER_FILES and p not in board_memo.ENV_EXCLUDED_FILES]
    assert list(menv["inputs_sha256"]) == others
    assert all(menv["inputs_sha256"][p] == verify.sha256_file(ROOT / p) for p in others)
    # The key itself: the entry's files, the verifier files and that environment, nothing else. An entry the key
    # cannot read holds every verifier file whole; a committed one holds each verifier file, whole or in part.
    d = tmp_path / "e"
    d.mkdir()
    (d / verify.ENVELOPE_FILE).write_text("{}\n")
    (d / verify.CIRCUIT_FILE).write_text("x\n")
    _, _, deps = board_memo.dependencies(d, "e", ctx)
    assert set(deps) == {"memo", "sid", "circuit_sha256", "envelope_sha256", "environment", "verifier"}
    assert deps["verifier"] == {"whole": verify.verifier_hashes()} and deps["environment"] == menv
    for sid in ("baseline-h2-4q-parity-ancillas", "baseline-tfim-10x10-100q-suzuki4-certified"):
        _, _, deps = board_memo.dependencies(ROOT / "submissions" / sid, sid, ctx)
        assert list(deps["verifier"]) == list(verify.VERIFIER_FILES)


def _entry(tmp_path):
    d = tmp_path / "entry"
    d.mkdir()
    (d / verify.ENVELOPE_FILE).write_text("{}\n")
    (d / verify.CIRCUIT_FILE).write_text("x\n")
    return d


def _key(root, d):
    return board_memo.dependencies(d, "entry", board_memo.Context(root, verify.load_suite(),
                                                                   site_data.memo_key_paths()))[0]


def test_a_path_added_to_memo_key_paths_is_hashed_into_the_key(tmp_path, monkeypatch):
    """The review's case: a file appended to the list is watched by the sweep and changes the key as well."""
    d, root = _entry(tmp_path), tmp_path / "repo"
    extra = root / "verify" / "verify_changed.py"
    extra.parent.mkdir(parents=True)
    extra.write_text("one\n")
    before = _key(root, d)
    extra.write_text("two\n")
    assert _key(root, d) == before  # not an input yet: a change to it is ignored
    real = site_data.memo_key_paths
    monkeypatch.setattr(site_data, "memo_key_paths", lambda: (*real(), "verify/verify_changed.py"))
    assert sweep_scope.needs_sweep(["verify/verify_changed.py"])
    listed = _key(root, d)
    assert listed != before
    extra.write_text("three\n")
    assert _key(root, d) != listed


def test_a_change_to_the_uv_table_of_pyproject_changes_the_key_and_runs_the_sweep(tmp_path):
    """uv applies [tool.uv] under --frozen: no-binary-package = ["numpy"] makes it build numpy from source."""
    d, root = _entry(tmp_path), tmp_path / "repo"
    root.mkdir()
    text = (ROOT / "pyproject.toml").read_text()
    assert "[tool.uv]\n" in text
    (root / "pyproject.toml").write_text(text)
    before = _key(root, d)
    (root / "pyproject.toml").write_text(text.replace("[tool.uv]\n", '[tool.uv]\nno-binary-package = ["numpy"]\n'))
    assert _key(root, d) != before
    assert sweep_scope.needs_sweep(["pyproject.toml"])
