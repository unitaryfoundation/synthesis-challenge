# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/test_check_size_budget.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: codes/, circuits/ and docs/ budgets and .dem cases replaced by submissions/, suite/ and whole-tree budgets; caps checked against verify.py; trees are git work trees, since only tracked files are sized
"""Tests for verify/check_size_budget.py, ported from qldpc-challenge verify/test_check_size_budget.py."""

import os
import subprocess

import check_size_budget
import verify

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _tree(tmp_path, files=None):
    """A git work tree at ``tmp_path`` with ``files`` (rel -> bytes) written and staged."""
    _git(tmp_path, "init", "-q")
    _track(tmp_path, files or {})
    return tmp_path


def _track(root, files):
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    if files:
        _git(root, "add", "--", *files)


def test_clean_small_tree(tmp_path):
    _tree(tmp_path, {
        "submissions/x/circuit.txt": b"x\n",
        "submissions/x/submission.json": b"{}\n",
        "suite/suite.json": b"{}\n",
    })
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 0


def test_oversized_circuit(tmp_path, capsys):
    _tree(tmp_path, {"submissions/x/circuit.txt": b"x" * (check_size_budget.MAX_CIRCUIT_FILE_BYTES + 1)})
    assert check_size_budget.audit(str(tmp_path)) == 1
    assert "oversized submission file: submissions/x/circuit.txt" in capsys.readouterr().out


def test_oversized_envelope_and_other_file(tmp_path, capsys):
    _tree(tmp_path, {
        "submissions/x/submission.json": b"x" * (check_size_budget.MAX_ENVELOPE_FILE_BYTES + 1),
        "submissions/x/notes.md": b"x" * (check_size_budget.MAX_OTHER_FILE_BYTES + 1),
    })
    assert check_size_budget.audit(str(tmp_path)) == 1
    out = capsys.readouterr().out
    assert "submissions/x/submission.json" in out and "submissions/x/notes.md" in out


def test_a_circuit_between_the_other_cap_and_the_circuit_cap_passes(tmp_path):
    _tree(tmp_path, {"submissions/x/circuit.txt": b"x" * (check_size_budget.MAX_OTHER_FILE_BYTES + 1)})
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 0


def test_submissions_budget_exceeded(tmp_path, monkeypatch):
    monkeypatch.setattr(check_size_budget, "SUBMISSIONS_BUDGET_BYTES", 1)
    _tree(tmp_path, {"submissions/a.txt": b"xx"})
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 1


def test_suite_budget_exceeded(tmp_path, monkeypatch):
    monkeypatch.setattr(check_size_budget, "SUITE_BUDGET_BYTES", 1)
    _tree(tmp_path, {"suite/a.json": b"xx"})
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 1


def test_untracked_files_never_count_whatever_their_directory_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(check_size_budget, "TREE_BUDGET_BYTES", 50)
    monkeypatch.setattr(check_size_budget, "SUBMISSIONS_BUDGET_BYTES", 50)
    monkeypatch.setattr(check_size_budget, "MAX_OTHER_FILE_BYTES", 50)
    _tree(tmp_path, {"README.md": b"ok\n"})
    for d in (".venv", ".tox", "my-env", "build", "receipts", "__pycache__", "submissions/x/build"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
        (tmp_path / d / "blob").write_bytes(b"x" * 100)
    (tmp_path / "untracked.txt").write_bytes(b"x" * 100)
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 0


def test_tracked_files_count_wherever_they_sit(tmp_path, monkeypatch, capsys):
    # Directory names that were once skipped by name are sized when tracked.
    monkeypatch.setattr(check_size_budget, "MAX_OTHER_FILE_BYTES", 50)
    for rel in ("submissions/zz/build/blob", "submissions/zz/receipts/blob", "submissions/zz/.venv/blob"):
        root = tmp_path / rel.replace("/", "_")
        root.mkdir()
        _tree(root, {rel: b"x" * 60})
        capsys.readouterr()
        assert check_size_budget.audit(str(root)) == 1
        assert f"oversized submission file: {rel}" in capsys.readouterr().out


def test_staged_files_count_before_they_are_committed(tmp_path, monkeypatch):
    monkeypatch.setattr(check_size_budget, "TREE_BUDGET_BYTES", 50)
    _tree(tmp_path, {"README.md": b"ok\n"})
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "payload.txt").write_bytes(b"x" * 60)
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 0
    _git(tmp_path, "add", ".github/payload.txt")
    assert check_size_budget.audit(str(tmp_path), quiet=True) == 1


def test_size_budget_does_not_dereference_symlinks(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    big = outside / "huge.bin"
    big.write_bytes(b"x" * 10_000)
    tree = tmp_path / "tree"
    (tree / "submissions" / "x").mkdir(parents=True)
    _tree(tree)
    (tree / "link.txt").symlink_to(big)
    (tree / "submissions" / "x" / "other.txt").symlink_to(big)
    (tree / "dirlink").symlink_to(outside)
    _git(tree, "add", "link.txt", "submissions/x/other.txt", "dirlink")
    monkeypatch.setattr(check_size_budget, "TREE_BUDGET_BYTES", 1000)
    monkeypatch.setattr(check_size_budget, "MAX_OTHER_FILE_BYTES", 1000)
    assert check_size_budget.audit(str(tree), quiet=True) == 0


def test_a_root_that_is_not_a_git_work_tree_fails_closed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "plain").mkdir()
    assert check_size_budget.audit(str(tmp_path / "plain")) == 2
    assert "could not list the tracked files" in capsys.readouterr().out


def test_caps_match_the_verifier():
    assert check_size_budget.MAX_CIRCUIT_FILE_BYTES == verify.MAX_CIRCUIT_BYTES
    assert check_size_budget.MAX_ENVELOPE_FILE_BYTES == verify.MAX_ENVELOPE_BYTES


def test_the_repository_is_within_budget():
    assert check_size_budget.audit(ROOT, quiet=True) == 0
