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

    def __init__(self, runs, issues=(), log="", broken=()):
        self.runs, self.issues, self.log, self.broken = runs, list(issues), log, broken
        self.writes = []

    def __call__(self, *args, input_text=None):
        if "-X" in args:
            self.writes.append((args[args.index("-X") + 1], args[3], args[4:], input_text))
            return "{}"
        if args[:2] == ("run", "view"):
            assert args[2].isdigit() and args[3:] == ("--repo", REPO, "--log-failed")
            if "/logs" in self.broken:
                raise subprocess.CalledProcessError(1, "gh")
            return self.log
        url = args[1]
        if any(part in url for part in self.broken):
            raise subprocess.CalledProcessError(1, "gh")
        if m := re.search(r"/workflows/([\w-]+)\.yml/runs\?branch=main&event=(\w+)&", url):
            return json.dumps({"workflow_runs": self.runs.get(m[1], []) if m[2] == "push" else []})
        if "/issues?" in url:
            return json.dumps(self.issues)
        raise AssertionError(url)


@pytest.fixture
def github(monkeypatch):
    monkeypatch.setenv("REPO", REPO)

    def install(*args, **kwargs):
        fake = FakeGitHub(*args, **kwargs)
        monkeypatch.setattr(M, "gh", fake)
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
