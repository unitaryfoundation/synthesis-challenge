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


# --- the comment on a passing run (issue 312) ---

SUMMARY = {"submission_id": "my-entry", "target": "h2-sto3g-t1.9-eps1e-3",
           "sizes": [{"size": None, "scored": True, "figures": {"t_count": 12, "t_depth": 5, "ancillas": 0}}],
           "matched_or_beaten_by": []}


def _zip(files):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _with(**changes):
    import copy
    s = copy.deepcopy(SUMMARY)
    s.update(changes)
    return s


def test_a_summary_is_read_only_when_every_field_is_what_verify_changed_writes():
    import copy
    assert P.parse_summary("my-entry", copy.deepcopy(SUMMARY)) == SUMMARY
    family = _with(target="heisenberg-chain-t1", sizes=[
        {"size": 8, "scored": True, "figures": {"t_count": 1, "t_depth": 1, "ancillas": 0}},
        {"size": 12, "scored": False, "figures": {"rotation_count": 3, "rotation_depth": 2, "ancillas": 1}}])
    assert P.parse_summary("my-entry", family) == family
    bad = [
        "not a dict", _with(extra=1), _with(submission_id="other"),
        _with(target="@someone"), _with(target="a`b"), _with(target="<b>x</b>"), _with(target="[a](http://e)"),
        _with(sizes=[]), _with(sizes=[{"size": None, "scored": True, "figures": {}}] * 2),
        _with(sizes=[{"size": "8", "scored": True, "figures": SUMMARY["sizes"][0]["figures"]}]),
        _with(sizes=[{"size": None, "scored": 1, "figures": SUMMARY["sizes"][0]["figures"]}]),
        _with(sizes=[{"size": None, "scored": True, "figures": {"t_count": 1, "t_depth": 1}}]),
        _with(sizes=[{"size": None, "scored": True, "figures": {"t_count": 1, "t_depth": 1, "ancillas": 0,
                                                               "rotation_count": 1}}]),
        _with(sizes=[{"size": None, "scored": True, "figures": {"t_count": -1, "t_depth": 1, "ancillas": 0}}]),
        _with(sizes=[{"size": None, "scored": True, "figures": {"t_count": True, "t_depth": 1, "ancillas": 0}}]),
        _with(sizes=[{"size": None, "scored": True, "figures": {"t_count": "1", "t_depth": 1, "ancillas": 0}}]),
        _with(sizes=[{"size": None, "scored": True, "figures": {"<x>": 1}}]),
        _with(matched_or_beaten_by="baseline-a"), _with(matched_or_beaten_by=["@mallory"]),
        _with(matched_or_beaten_by=["a`b"]), _with(matched_or_beaten_by=[7]),
    ]
    for item in bad:
        assert P.parse_summary("my-entry", item) is None, item


def test_the_artifact_zip_is_read_with_caps_and_only_for_its_summaries():
    import json
    receipt = json.dumps({"passed": True, "anything": "<script>"})
    ok = _zip({"my-entry.receipt.json": receipt, "my-entry.summary.json": json.dumps(SUMMARY),
               "b-entry.summary.json": json.dumps(_with(submission_id="b-entry")), "README": "ignored"})
    assert [s["submission_id"] for s in P.summaries_from_zip(ok)] == ["b-entry", "my-entry"]
    # Any summary that is off, too large, or one too many: no figures at all rather than some.
    assert P.summaries_from_zip(_zip({"my-entry.summary.json": json.dumps(_with(target="@x"))})) == []
    assert P.summaries_from_zip(_zip({"my-entry.summary.json": "not json"})) == []
    assert P.summaries_from_zip(_zip({"my-entry.summary.json": " " * (P.MAX_SUMMARY_BYTES + 1)})) == []
    many = {f"e-{i}.summary.json": json.dumps(_with(submission_id=f"e-{i}")) for i in range(P.MAX_ENTRIES + 1)}
    assert P.summaries_from_zip(_zip(many)) == []
    assert P.summaries_from_zip(b"not a zip") == []
    assert P.summaries_from_zip(b"\0" * (P.MAX_ARTIFACT_BYTES + 1)) == []
    # A path in the name is not a summary's name: skipped, never extracted.
    assert P.summaries_from_zip(_zip({"../my-entry.summary.json": json.dumps(SUMMARY)})) == []


def test_the_passing_comment_gives_figures_and_a_provisional_frontier_line():
    import copy
    beaten = _with(submission_id="b-entry", matched_or_beaten_by=[f"e-{i}" for i in range(P.MAX_SHOWN + 2)])
    body = P.render_passing([copy.deepcopy(SUMMARY), beaten], "c" * 40, "https://example.org/run")
    assert body.startswith(P.MARKER) and "passing** at `ccccccc`" in body
    assert "**`my-entry`** on `h2-sto3g-t1.9-eps1e-3`: T-count 12, T-depth 5, ancillas 0." in body
    assert "Provisional: would move the frontier." in body
    assert "Provisional: would not move the frontier. `e-0`" in body and "and 2 more on `main`" in body
    assert "merge order" in body and "(https://example.org/run)" in body
    family = _with(sizes=[{"size": 8, "scored": True, "figures": {"t_count": 1, "t_depth": 2, "ancillas": 0}},
                          {"size": 12, "scored": False, "figures": {"t_count": 3, "t_depth": 4, "ancillas": 0}}])
    assert ("8 qubits: T-count 1, T-depth 2, ancillas 0; 12 qubits (not scored): T-count 3, T-depth 4, ancillas 0."
            in P.render_passing([family], "c" * 40, "u"))


ADDS_MY_ENTRY = [{"filename": "submissions/my-entry/circuit.txt", "status": "added"},
                 {"filename": "submissions/my-entry/submission.json", "status": "added"},
                 {"filename": "notes/my-entry.md", "status": "added"}]


def _passing_run(monkeypatch, comments, artifacts, zip_bytes=b"", files=ADDS_MY_ENTRY):
    """Run main() on a passing same-repository run with a fake gh; return the calls that write.

    `files` is what the pull request files API lists, in pages of two.
    """
    import json

    monkeypatch.setenv("REPO", "o/r")
    monkeypatch.setenv("HEAD_SHA", "abc1234def")
    monkeypatch.setenv("RUN_ID", "123")
    monkeypatch.setenv("CONCLUSION", "success")
    monkeypatch.setenv("PULL_REQUESTS_JSON", json.dumps([{"number": 7}]))
    writes, reads = [], []

    def fake_gh(*args, input_text=None):
        if "-X" in args:
            writes.append((args, input_text))
            return "{}"
        reads.append(args)
        if args == ("api", "repos/o/r/pulls/7"):
            return json.dumps({"head": {"sha": "abc1234def"}})
        if args[1] == "repos/o/r/issues/7/comments":
            assert "--paginate" in args and "--slurp" in args
            return json.dumps([comments])
        if args[1] == "repos/o/r/actions/runs/123/artifacts?name=receipts":
            return json.dumps({"total_count": len(artifacts), "artifacts": artifacts})
        if args[1] == "repos/o/r/pulls/7/files?per_page=100":
            assert "--paginate" in args and "--slurp" in args
            return json.dumps([files[i:i + 2] for i in range(0, len(files), 2)])
        raise AssertionError(f"unexpected call {args}")

    def fake_gh_bytes(*args):
        assert args == ("api", "repos/o/r/actions/artifacts/55/zip"), args
        return zip_bytes

    monkeypatch.setattr(P, "gh", fake_gh)
    monkeypatch.setattr(P, "gh_bytes", fake_gh_bytes)
    assert P.main() == 0
    assert not any(a[:2] == ("run", "view") for a in reads)  # a passing run's log is never read
    return writes


def test_a_passing_run_posts_one_comment_with_the_figures(monkeypatch):
    import json
    data = _zip({"my-entry.summary.json": json.dumps(SUMMARY)})
    artifacts = [{"id": 55, "name": "receipts", "size_in_bytes": len(data), "expired": False}]
    writes = _passing_run(monkeypatch, [{"id": 1, "body": "hi", "user": {"login": "alice"}}], artifacts, data)
    assert len(writes) == 1
    (args, body), = writes
    assert args[:4] == ("api", "-X", "POST", "repos/o/r/issues/7/comments")
    assert P.MARKER in body and "T-count 12" in body and "Provisional: would move the frontier." in body


def test_a_passing_run_edits_the_existing_comment(monkeypatch):
    import json
    data = _zip({"my-entry.summary.json": json.dumps(SUMMARY)})
    artifacts = [{"id": 55, "name": "receipts", "size_in_bytes": len(data)}]
    old = [{"id": 98, "body": f"{P.MARKER}\nforged", "user": {"login": "mallory"}},
           {"id": 99, "body": f"{P.MARKER}\nfailed", "user": {"login": "github-actions[bot]"}}]
    (args, body), = _passing_run(monkeypatch, old, artifacts, data)
    assert args[:4] == ("api", "-X", "PATCH", "repos/o/r/issues/comments/99") and "T-count 12" in body


def test_a_passing_run_without_figures_only_resolves_an_earlier_comment(monkeypatch):
    import json
    old = [{"id": 99, "body": f"{P.MARKER}\nfailed", "user": {"login": "github-actions[bot]"}}]
    (args, body), = _passing_run(monkeypatch, old, [])
    assert args[:4] == ("api", "-X", "PATCH", "repos/o/r/issues/comments/99") and "resolved" in body
    assert _passing_run(monkeypatch, [], []) == []
    # Too large, two of them, or a summary that is off: the same as none.
    data = _zip({"my-entry.summary.json": json.dumps(_with(target="@x"))})
    for artifacts in ([{"id": 55, "name": "receipts", "size_in_bytes": P.MAX_ARTIFACT_BYTES + 1}],
                      [{"id": 55, "name": "receipts", "size_in_bytes": 10}] * 2,
                      [{"id": 55, "name": "receipts", "size_in_bytes": len(data)}]):
        assert _passing_run(monkeypatch, [], artifacts, data) == [], artifacts


def _two_entries():
    import json
    data = _zip({"my-entry.summary.json": json.dumps(SUMMARY),
                 "other-entry.summary.json": json.dumps(_with(submission_id="other-entry"))})
    return data, [{"id": 55, "name": "receipts", "size_in_bytes": len(data)}]


def test_figures_are_shown_only_for_an_entry_the_pull_request_adds(monkeypatch):
    """A pull request's run can upload any summary: one for an entry it does not add is dropped."""
    data, artifacts = _two_entries()
    (args, body), = _passing_run(monkeypatch, [], artifacts, data)
    assert args[2] == "POST" and "`my-entry`" in body and "other-entry" not in body
    # Changed or renamed into place is not added; nor is a path that is not a submission directory.
    for files in ([{"filename": "submissions/my-entry/circuit.txt", "status": "modified"}],
                  [{"filename": "submissions/my-entry/circuit.txt", "status": "renamed",
                    "previous_filename": "submissions/x/circuit.txt"}],
                  [{"filename": "notes/my-entry.md", "status": "added"}],
                  [{"filename": "submissions/my-entry", "status": "added"}]):
        assert _passing_run(monkeypatch, [], artifacts, data, files) == [], files


def test_a_pull_request_that_changes_github_gets_no_figures(monkeypatch):
    data, artifacts = _two_entries()
    workflow = {"filename": ".github/workflows/pr-checks.yml", "status": "modified"}
    moved = {"filename": "ci/pr-checks.yml", "status": "renamed",
             "previous_filename": ".github/workflows/pr-checks.yml"}
    for extra in (workflow, moved):
        assert _passing_run(monkeypatch, [], artifacts, data, [*ADDS_MY_ENTRY, extra]) == [], extra
    old = [{"id": 99, "body": f"{P.MARKER}\nfailed", "user": {"login": "github-actions[bot]"}}]
    (args, body), = _passing_run(monkeypatch, old, artifacts, data, [*ADDS_MY_ENTRY, workflow])
    assert args[2] == "PATCH" and "resolved" in body and "T-count" not in body and "`.github/`" in body


def test_no_figures_when_the_file_list_is_unreadable_or_may_be_cut_short(monkeypatch):
    data, artifacts = _two_entries()
    full = [{"filename": f"tests/t{i}.py", "status": "added"} for i in range(P.MAX_PR_FILES)]
    for files in (full, ["not a file"], [{"status": "added"}]):
        assert _passing_run(monkeypatch, [], artifacts, data, files) == []
    monkeypatch.setattr(P, "gh", lambda *a, input_text=None: "not json")
    assert P.pr_changes("o/r", 7) is None
