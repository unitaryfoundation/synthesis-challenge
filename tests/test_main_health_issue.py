"""The tracking issue for failures on main, against recorded-shape API answers."""

import json
import pathlib
import re
import subprocess

import pytest

import main_health_issue as M

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = "o/r"


def run(number, conclusion):
    return {"id": 1000 + number, "run_number": number, "conclusion": conclusion,
            "head_sha": f"{number:040x}", "created_at": f"2026-12-22T10:{number:02d}:00Z"}


class FakeGitHub:
    """Answers the script's reads and records its writes."""

    def __init__(self, runs, issues=(), log="", broken=(), main_sha=None, reverify_runs=()):
        self.runs, self.issues, self.log, self.broken = runs, list(issues), log, broken
        self.main_sha = main_sha or f"{99:040x}"
        self.reverify_runs = list(reverify_runs)
        self.writes = []

    def __call__(self, *args, input_text=None):
        if "-X" in args:
            self.writes.append((args[args.index("-X") + 1], args[3], args[4:], input_text))
            return "{}"
        url = args[1]
        if any(part in url for part in self.broken):
            raise subprocess.CalledProcessError(1, "gh")
        if re.search(r"/actions/runs/\d+/jobs\?", url):
            return json.dumps({"total_count": 2, "jobs": [
                {"id": 501, "conclusion": "success"},
                {"id": 502, "conclusion": "failure"},
            ]})
        if re.search(r"/commits/main$", url):
            return json.dumps({"sha": self.main_sha})
        if re.search(r"/workflows/reverify\.yml/runs\?branch=main&per_page=10$", url):
            return json.dumps({"workflow_runs": self.reverify_runs})
        if m := re.search(r"/workflows/([\w-]+)\.yml/runs\?branch=main&event=(\w+)&", url):
            return json.dumps({"workflow_runs": self.runs.get(m[1], []) if m[2] == "push" else []})
        if "/issues?" in url:
            return json.dumps(self.issues)
        raise AssertionError(url)

    def get_bytes(self, *args):
        url = args[1]
        if any(part in url for part in self.broken):
            raise subprocess.CalledProcessError(1, "gh")
        if re.search(r"/actions/jobs/\d+/logs$", url):
            return self.log.encode("utf-8") if isinstance(self.log, str) else self.log
        raise AssertionError(url)


@pytest.fixture
def github(monkeypatch):
    monkeypatch.setenv("REPO", REPO)

    def install(*args, **kwargs):
        fake = FakeGitHub(*args, **kwargs)
        monkeypatch.setattr(M, "gh", fake)
        monkeypatch.setattr(M, "gh_bytes", fake.get_bytes)
        return fake

    return install


def test_a_skipped_run_cannot_replace_a_pending_one():
    """A run skipped by the job's `if` still joins a workflow-level concurrency group, which keeps one pending run."""
    text = (ROOT / ".github" / "workflows" / "main-health.yml").read_text()
    assert "\nconcurrency:" not in text and "\n    concurrency:\n      group: main-health\n" in text


GREEN = {w: [run(1, "success")] for w in M.WORKFLOWS}
RED = {**GREEN, "pr-checks": [run(4, "failure"), run(3, "cancelled"), run(2, "failure"), run(1, "success")]}


def issue(number=7, login=M.BOT, body=M.MARKER, **extra):
    return {"number": number, "user": {"login": login}, "body": body, **extra}


def test_a_first_failure_opens_one_issue_naming_where_it_started(github):
    log = ("2026-12-22T10:00:00.1Z ok    submissions/a: fine\n"
           "2026-12-22T10:00:00.2Z FAILED tests/test_x.py::test_y - @someone <b>\n")
    fake = github(RED, log=log)
    assert M.main([]) == 0
    [(method, path, args, body)] = fake.writes
    assert (method, path) == ("POST", f"repos/{REPO}/issues") and f"title={M.TITLE}" in args
    assert body.startswith(M.MARKER)
    # The streak skips the cancelled run and stops at the last pass.
    assert "runs/1004" in body and "runs/1002" in body and "runs/1001" not in body
    assert "test_x.py::test_y" in body and "submissions/a: fine" not in body
    assert "@someone" not in body and "<b>" not in body
    assert "### hygiene" not in body


def test_a_continuing_failure_rewrites_the_open_issue(github):
    fake = github(RED, issues=[issue()])
    assert M.main([]) == 0
    [(method, path, _, body)] = fake.writes
    assert (method, path) == ("PATCH", f"repos/{REPO}/issues/7") and "### pr-checks" in body


def test_recovery_comments_and_closes(github):
    fake = github(GREEN, issues=[issue()])
    assert M.main([]) == 0
    assert [w[:2] for w in fake.writes] == [("POST", f"repos/{REPO}/issues/7/comments"),
                                            ("PATCH", f"repos/{REPO}/issues/7")]
    assert "state=closed" in fake.writes[1][2]


@pytest.mark.parametrize("issues", [
    [],
    [issue(login="mallory")],          # someone else quoting the marker
    [issue(body="another bot issue")],
    [issue(pull_request={})],
])
def test_a_passing_main_touches_no_other_issue(github, issues):
    fake = github(GREEN, issues=issues)
    assert M.main([]) == 0
    assert fake.writes == []


def test_one_workflow_passing_does_not_close_while_another_fails(github):
    fake = github({**GREEN, "site": [run(2, "timed_out")]}, issues=[issue()])
    assert M.main([]) == 0
    assert [w[0] for w in fake.writes] == ["PATCH"] and "### site" in fake.writes[0][3]


@pytest.mark.parametrize("site", [[], [run(2, "cancelled"), run(1, "skipped")]])
def test_a_workflow_with_no_decided_run_does_not_block_closing(github, site):
    """A reverify that never ran kept issue 333 open after main was green again."""
    fake = github({**GREEN, "site": site}, issues=[issue()])
    assert M.main([]) == 0
    assert [w[:2] for w in fake.writes] == [("POST", f"repos/{REPO}/issues/7/comments"),
                                            ("PATCH", f"repos/{REPO}/issues/7")]
    assert "state=closed" in fake.writes[1][2]


@pytest.mark.parametrize("runs", [
    RED,
    {**RED, "reverify": []},
    {**GREEN, "reverify": [], "site": [run(3, "failure"), run(2, "cancelled"), run(1, "success")]},
])
def test_a_failing_workflow_keeps_the_issue_open(github, runs):
    fake = github(runs, issues=[issue()])
    assert M.main([]) == 0
    [(method, path, _, body)] = fake.writes
    assert (method, path) == ("PATCH", f"repos/{REPO}/issues/7")
    assert "### reverify" not in body


def test_the_closing_comment_links_only_workflows_with_a_decided_run(github):
    runs = {w: [run(n, "success")] for n, w in enumerate(M.WORKFLOWS, 1)}
    runs["reverify"] = [run(9, "cancelled")]
    fake = github(runs, issues=[issue()])
    assert M.main([]) == 0
    [(method, path, _, text), _] = fake.writes
    assert (method, path) == ("POST", f"repos/{REPO}/issues/7/comments")
    linked = re.findall(r"\[([\w-]+)\]\(https://github\.com/o/r/actions/runs/(\d+)\)", text)
    assert linked == [("pr-checks", "1001"), ("hygiene", "1002"), ("site", "1003")]
    assert "not counted: reverify." in text and "1009" not in text


def test_no_decided_run_anywhere_closes_nothing(github):
    fake = github({w: [run(1, "cancelled")] for w in M.WORKFLOWS}, issues=[issue()])
    assert M.main([]) == 0
    assert fake.writes == []


@pytest.mark.parametrize("broken", ["/workflows/site.yml", "/issues?"])
def test_an_api_error_changes_nothing(github, broken):
    fake = github(GREEN, issues=[issue()], broken=(broken,))
    with pytest.raises(subprocess.CalledProcessError):
        M.main([])
    assert fake.writes == []


def test_a_missing_log_still_reports_the_failure(github):
    fake = github(RED, broken=("/logs",))
    assert M.main([]) == 0
    assert "### pr-checks" in fake.writes[0][3] and "```" not in fake.writes[0][3]


def test_dry_run_writes_nothing(github, capsys):
    for runs, issues in ((RED, []), (GREEN, [issue()])):
        fake = github(runs, issues=issues)
        assert M.main(["--dry-run"]) == 0
        assert fake.writes == []
    assert "closing #7" in capsys.readouterr().out


def test_the_workflow_watches_the_workflows_the_script_reads():
    text = (ROOT / ".github" / "workflows" / "main-health.yml").read_text()
    watched = re.search(r"workflows: \[(.+)\]", text)[1].split(", ")
    assert tuple(watched) == M.WORKFLOWS
    for name in watched:  # workflow_run matches a workflow's name; the API call uses its file name
        assert (ROOT / ".github" / "workflows" / f"{name}.yml").read_text().startswith(f"name: {name}\n")


def test_a_scheduled_failure_is_read(monkeypatch):
    asked = []
    monkeypatch.setattr(M, "gh", lambda *a, **k: asked.append(a[1]) or json.dumps({"workflow_runs": []}))
    M.decided_runs(REPO, "reverify")
    assert any("event=schedule" in url for url in asked)
    text = (ROOT / ".github" / "workflows" / "main-health.yml").read_text()
    assert json.loads(re.search(r"fromJSON\('(\[.+?\])'\)", text)[1]) == list(M.EVENTS)


def test_log_lines_strips_ansi_sequences(github):
    ansi_log = (b"2026-12-29T05:48:39Z \x1b[31mFAILED tests/test_a.py::test_b - AssertionError\x1b[0m\n"
                b"2026-12-29T05:48:40Z \x1b[1;31m##[error]Process completed with exit code 1.\x1b[0m\n")
    github(RED, log=ansi_log)
    lines = M.log_lines(REPO, 1004)
    assert any("FAILED tests/test_a.py::test_b" in line for line in lines)
    assert all("\x1b" not in line for line in lines)


def test_reverify_auto_dispatches_once_per_new_main_sha(github):
    reverify_red = {**GREEN, "reverify": [run(2, "failure")]}
    new_sha = f"{42:040x}"
    fake = github(reverify_red, main_sha=new_sha)
    assert M.main([]) == 0
    assert [(m, p) for m, p, _, _ in fake.writes] == [
        ("POST", f"repos/{REPO}/actions/workflows/reverify.yml/dispatches"),
        ("POST", f"repos/{REPO}/issues"),
    ]
    assert f"<!-- reverify-auto-dispatch: {new_sha} " in fake.writes[1][3]

    # Running again with the marker present does not dispatch a second time.
    fake2 = github(reverify_red, issues=[issue(body=fake.writes[1][3])], main_sha=new_sha)
    assert M.main([]) == 0
    assert [(m, p) for m, p, _, _ in fake2.writes] == [("PATCH", f"repos/{REPO}/issues/7")]
    assert f"<!-- reverify-auto-dispatch: {new_sha} " in fake2.writes[0][3]


def test_reverify_does_not_dispatch_when_already_running_or_on_head(github):
    reverify_red = {**GREEN, "reverify": [run(2, "failure")]}
    new_sha = f"{42:040x}"
    other_sha = f"{99:040x}"
    # Already queued/running on another SHA still blocks dispatch.
    fake = github(reverify_red, main_sha=new_sha, reverify_runs=[{"head_sha": other_sha, "status": "in_progress"}])
    assert M.main([]) == 0
    assert all("dispatches" not in p for _, p, _, _ in fake.writes)

    # Latest failing reverify is already on HEAD.
    fake2 = github(reverify_red, main_sha=f"{2:040x}")
    assert M.main([]) == 0
    assert all("dispatches" not in p for _, p, _, _ in fake2.writes)


def test_reverify_respects_dispatch_cooldown(github):
    import datetime as dt
    reverify_red = {**GREEN, "reverify": [run(2, "failure")]}
    old_sha = f"{10:040x}"
    new_sha = f"{42:040x}"
    recent = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = f"{M.MARKER}\n<!-- reverify-auto-dispatch: {old_sha} {recent} -->"
    fake = github(reverify_red, issues=[issue(body=body)], main_sha=new_sha)
    assert M.main([]) == 0
    assert all("dispatches" not in p for _, p, _, _ in fake.writes)
    assert f"<!-- reverify-auto-dispatch: {old_sha} {recent} -->" in fake.writes[0][3]

    stale = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body2 = f"{M.MARKER}\n<!-- reverify-auto-dispatch: {old_sha} {stale} -->"
    fake2 = github(reverify_red, issues=[issue(body=body2)], main_sha=new_sha)
    assert M.main([]) == 0
    assert any("dispatches" in p for _, p, _, _ in fake2.writes)
    assert f"<!-- reverify-auto-dispatch: {new_sha} " in fake2.writes[1][3]


def test_reverify_dry_run_does_not_dispatch(github):
    reverify_red = {**GREEN, "reverify": [run(2, "failure")]}
    fake = github(reverify_red, main_sha=f"{42:040x}")
    assert M.main(["--dry-run"]) == 0
    assert fake.writes == []
