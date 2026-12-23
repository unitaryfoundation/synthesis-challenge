"""The diagnosis commenter, the tree sweep and the drift check."""

import pathlib

import check_submission_tree as T
import check_upstream_drift as D
import pr_diagnosis_comment as P


def test_diagnosis_quotes_only_the_summary_and_neutralises_it():
    log = ("checks\tstep\t2026-12-19T10:00:00.1Z ::error::@someone said <script>x</script> [a](http://e)\n"
           "checks\tstep\t2026-12-19T10:00:00.2Z noise that is not a check line\n"
           "checks\tstep\t2026-12-19T10:00:00.3Z   duplicates           FAILED (exit 1)\n")
    lines = P.summary(log)
    assert len(lines) == 2
    assert "@​someone" in lines[0] and "<script>" not in lines[0] and "](" not in lines[0]
    body = P.render(lines, "a" * 40, "https://example.org/run")
    assert P.MARKER in body and "duplicates" in body
    assert "resolved" in P.render([], "b" * 40, "", resolved=True)


def test_diagnosis_captures_verifier_fail_and_check_reasons():
    log = (
        "checks\tverify\t2026-12-19T10:00:00.1Z FAIL  my-sub: error 2.3e-03 + margin 1.0e-10 > epsilon 1.0e-03\n"
        "checks\tverify\t2026-12-19T10:00:00.1Z TIMEOUT  my-sub: interrupted by time limit (infrastructure failure)\n"
        "checks\tchecks\t2026-12-19T10:00:00.2Z FAIL: the trusted validation stack drifted from its pin:\n"
        "checks\tchecks\t2026-12-19T10:00:00.3Z   - verify/verify.py: changed\n"
        "checks\tchecks\t2026-12-19T10:00:00.4Z Authorship mismatch: PR author must be listed\n"
        "checks\tchecks\t2026-12-19T10:00:00.5Z   submissions/my-sub: authors ['@alice'] do not include @bob\n"
        "checks\tchecks\t2026-12-19T10:00:00.6Z Prose check failed: the text points at things a reviewer cannot open.\n"
        "checks\tchecks\t2026-12-19T10:00:00.7Z   PR body: absolute local path\n"
        "checks\tchecks\t2026-12-19T10:00:00.8Z     /tmp/secret.py\n"
        "checks\tchecks\t2026-12-19T10:00:00.9Z     unrelated indented noise\n"
    )
    lines = P.summary(log)
    joined = "\n".join(lines)
    assert "FAIL  my-sub: error 2.3e-03" in joined
    assert "TIMEOUT  my-sub: interrupted by time limit" in joined
    assert "verify/verify.py: changed" in joined
    assert "submissions/my-sub: authors" in joined
    assert "/tmp/secret.py" in joined
    assert "unrelated indented noise" not in joined


def test_diagnosis_drops_passing_lines_before_failures():
    log = ("unit 1/3\trun\t2026-12-19T10:00:00.1Z FAILED tests/test_x.py::test_y - AssertionError\n"
           + "".join(f"sweep 2/3\tsweep\t2026-12-19T10:00:01.{i}Z ok    entry-{i}: T-count 1\n" for i in range(80))
           + "sweep 2/3\tsweep\t2026-12-19T10:00:02.1Z FAIL  entry-z: no\n")
    lines = P.summary(log)
    assert len(lines) == P.MAX_LINES and lines[0].startswith("FAILED tests/test_x.py") and lines[-1] == "FAIL  entry-z: no"


def test_diagnosis_existing_comment_handles_multiple_pages(monkeypatch):
    import json

    page1 = [{"id": i, "body": "noise", "user": {"login": "alice"}} for i in range(30)]
    page2 = [{"id": 99, "body": f"{P.MARKER}\nold", "user": {"login": "github-actions[bot]"}}]
    seen = []

    def fake_gh(*args, input_text=None):
        seen.append(args)
        assert "--paginate" in args and "--slurp" in args
        return json.dumps([page1, page2])

    monkeypatch.setattr(P, "gh", fake_gh)
    assert P.existing_comment("o/r", 7) == 99
    assert len(seen) == 1


def test_diagnosis_skips_stale_same_repo_run(monkeypatch):
    import json

    monkeypatch.setenv("REPO", "o/r")
    monkeypatch.setenv("HEAD_SHA", "oldsha00")
    monkeypatch.setenv("RUN_ID", "123")
    monkeypatch.setenv("CONCLUSION", "failure")
    monkeypatch.setenv("PULL_REQUESTS_JSON", json.dumps([{"number": 7}]))
    calls = []

    def fake_gh(*args, input_text=None):
        calls.append(args)
        assert args == ("api", "repos/o/r/pulls/7")
        return json.dumps({"head": {"sha": "newsha11"}})

    monkeypatch.setattr(P, "gh", fake_gh)
    assert P.main() == 0
    assert len(calls) == 1


def test_diagnosis_find_pr_same_repo_run_uses_the_event():
    def no_gh(*args, input_text=None):
        raise AssertionError("no API call expected")

    P.gh, saved = no_gh, P.gh
    try:
        assert P.find_pr("o/r", "abc", [{"number": 12}], "alice", "fix/x") == 12
    finally:
        P.gh = saved


def test_diagnosis_find_pr_fork_run_matches_its_exact_branch_and_head(monkeypatch):
    import json

    calls = []
    # Two open PRs share head "abc": #61 from mallory (opened later, so listed first by
    # GitHub) and #50 from alice. Only the branch the run came from may be chosen.
    by_head = {
        "alice%3Afix%2Fx": [{"number": 50, "head": {"sha": "abc"}}],
        "mallory%3Acopy": [{"number": 61, "head": {"sha": "abc"}}],
        "alice%3Amoved": [{"number": 70, "head": {"sha": "newer"}}],
    }

    def fake_gh(*args, input_text=None):
        calls.append(args)
        assert args[0] == "api" and "/pulls?state=open&head=" in args[1], args
        return json.dumps(by_head.get(args[1].split("head=")[1], []))

    monkeypatch.setattr(P, "gh", fake_gh)
    assert P.find_pr("o/r", "abc", [], "alice", "fix/x") == 50
    assert P.find_pr("o/r", "abc", [], "mallory", "copy") == 61
    # The branch has moved on since the run: its PR is no longer at the commit that ran.
    assert P.find_pr("o/r", "abc", [], "alice", "moved") is None
    # No open PR from that branch (closed, or never opened).
    assert P.find_pr("o/r", "abc", [], "alice", "gone") is None
    # Exactly one query per lookup, and never by commit alone.
    assert len(calls) == 4 and not any("/commits/" in c[1] for c in calls)


def test_diagnosis_find_pr_without_head_or_on_bad_answers_is_none(monkeypatch):
    import subprocess

    def boom(*args, input_text=None):
        raise AssertionError("no API call expected")

    monkeypatch.setattr(P, "gh", boom)
    assert P.find_pr("o/r", "abc", [], "", "fix/x") is None
    assert P.find_pr("o/r", "abc", [], "alice", "") is None

    for answer in ("not json", '{"message": "Not Found"}', '[1, "x", {"head": null}]',
                   '[{"number": "50", "head": {"sha": "abc"}}]'):
        monkeypatch.setattr(P, "gh", lambda *a, input_text=None, answer=answer: answer)
        assert P.find_pr("o/r", "abc", [], "alice", "fix/x") is None, answer

    def http_error(*args, input_text=None):
        raise subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(P, "gh", http_error)
    assert P.find_pr("o/r", "abc", [], "alice", "fix/x") is None


def test_tree_sweep_finds_strays_symlinks_and_duplicates(tmp_path):
    s = tmp_path / "submissions"
    (s / "good").mkdir(parents=True)
    (s / "good" / "circuit.txt").write_text("circuit-a\n")
    (s / "good" / "submission.json").write_text("{}")
    assert T.problems(tmp_path) == []
    (s / "dup").mkdir()
    (s / "dup" / "circuit.txt").write_text("circuit-a\n")
    (s / "dup" / "submission.json").write_text("{}")
    (s / "linked").mkdir()
    (s / "linked" / "circuit.txt").symlink_to(s / "good" / "circuit.txt")
    (s / "linked" / "submission.json").write_text("{}")
    (s / "bad").mkdir()
    (s / "bad" / "circuit.txt").write_text("circuit-b\n")
    (s / "bad" / "notes.md").write_text("x")
    (s / "loose.txt").write_text("x")
    found = T.problems(tmp_path)
    assert any("bad" in f and "unexpected" in f and "missing" in f for f in found)
    assert any("loose.txt" in f for f in found)
    assert any("linked/circuit.txt" in f and "symlink" in f for f in found)
    assert any("good/circuit.txt" in f and "duplicate" in f for f in found)


def test_drift_check_finds_headers_and_reports_changes(tmp_path, monkeypatch):
    f = tmp_path / "verify" / "copied.py"
    f.parent.mkdir()
    f.write_text("# Provenance: copied from unitaryfoundation/qldpc-challenge\n#   path: verify/x.py\n"
                 "#   commit: " + "1" * 40 + "\n#   adapted: nothing\n")
    assert [c[0] for c in D.copied_files(tmp_path)] == ["verify/copied.py"]
    monkeypatch.setattr(D, "fetch", lambda repo, ref, path: b"old" if ref != "HEAD" else b"new")
    assert D.main(["--root", str(tmp_path)]) == 1
    monkeypatch.setattr(D, "fetch", lambda repo, ref, path: b"same")
    assert D.main(["--root", str(tmp_path)]) == 0


def test_every_copied_file_in_this_tree_has_a_parsable_header():
    root = pathlib.Path(__file__).resolve().parent.parent
    found = {c[0] for c in D.copied_files(root)}
    for p in root.rglob("*.py"):
        if ".venv" in p.parts:
            continue
        if p.read_text(errors="replace").startswith("# Provenance: copied from"):
            assert p.relative_to(root).as_posix() in found, p
