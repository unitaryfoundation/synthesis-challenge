"""Keep one tracking issue open while a workflow is failing on main.

Runs from .github/workflows/main-health.yml on the default branch, each time
one of WORKFLOWS completes on main. It does not trust the event for the
verdict: it reads the latest decided run of every workflow through the API and
acts on that, so a missed, repeated or out-of-order event corrects itself on
the next one.

  * something is failing, no issue open:  open one (watchers are notified);
  * something is failing, issue open:     rewrite its body in place;
  * nothing is failing, issue open:       comment and close it.

A cancelled or skipped run decides nothing and is passed over: quick merges
cancel each other's pr-checks runs. An API error stops the script with a
non-zero exit before it changes anything, so an unreadable state never closes
the issue. Job logs are quoted as data, neutralised as in
verify/pr_diagnosis_comment.py.

Environment: GH_TOKEN, REPO. With --dry-run it prints what it would do.
"""

import argparse
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pr_diagnosis_comment as diagnosis  # noqa: E402  the log summary and its neutraliser

MARKER = "<!-- synthesis-main-health -->"
TITLE = "main is failing its checks"
BOT = "github-actions[bot]"
# Workflow files under .github/workflows/ that judge main, in display order.
WORKFLOWS = ("pr-checks", "hygiene", "site")
# The events that run them on main. A fork's pull request can also come from a
# branch named main; its runs carry the pull_request event and are not read.
EVENTS = ("push", "workflow_dispatch")
FAILED = frozenset({"failure", "timed_out", "startup_failure"})
MAX_LOG_LINES = 15

gh = diagnosis.gh


def decided_runs(repo, workflow):
    """The workflow's completed runs on main that passed or failed, newest first."""
    runs = []
    for event in EVENTS:
        page = json.loads(gh("api", f"repos/{repo}/actions/workflows/{workflow}.yml/runs"
                                    f"?branch=main&event={event}&status=completed&per_page=50"))
        runs += page["workflow_runs"]
    runs = [r for r in runs if r["conclusion"] == "success" or r["conclusion"] in FAILED]
    return sorted(runs, key=lambda r: r["run_number"], reverse=True)


def failing_streak(runs):
    """(latest, first) failing runs of the current streak, or None when the latest run passed."""
    if not runs or runs[0]["conclusion"] == "success":
        return None
    first = runs[0]
    for run in runs:
        if run["conclusion"] == "success":
            break
        first = run
    return runs[0], first


def log_lines(repo, run_id):
    """The failed jobs' error lines. Best effort: a missing log must not hide the failure."""
    lines = []
    try:
        jobs = json.loads(gh("api", f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"))["jobs"]
        for job in jobs:
            if job["conclusion"] in FAILED:
                lines += diagnosis.summary(gh("api", f"repos/{repo}/actions/jobs/{job['id']}/logs"))
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
        print(f"could not read the log of run {run_id}: {e}")
    return [line for line in lines if not line.startswith("ok ")][-MAX_LOG_LINES:]


def render(repo, failing, logs):
    """The issue body. `failing` maps a workflow to its (latest, first) failing runs."""
    out = [MARKER, "The latest run of each workflow below failed on `main`. This issue is kept up to date by "
                   "`.github/workflows/main-health.yml`, and closes itself once they all pass.", ""]
    for workflow, (latest, first) in failing.items():
        def link(run):
            return f"[`{run['head_sha'][:7]}`](https://github.com/{repo}/commit/{run['head_sha']})"
        out.append(f"### {workflow}\n")
        out.append(f"- Latest failure: {link(latest)}, [run](https://github.com/{repo}/actions/runs/{latest['id']})")
        out.append(f"- Failing since: {link(first)}, {first['created_at']}, "
                   f"[run](https://github.com/{repo}/actions/runs/{first['id']})")
        if logs.get(workflow):
            out.append("\n```text\n" + "\n".join(logs[workflow]) + "\n```")
        out.append("")
    return "\n".join(out)


def open_issue(repo):
    """The number of the open tracking issue this workflow created, or None."""
    issues = json.loads(gh("api", f"repos/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100"))
    for issue in issues:
        if issue["user"]["login"] == BOT and MARKER in (issue.get("body") or "") and "pull_request" not in issue:
            return issue["number"]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print the action instead of taking it")
    args = ap.parse_args(argv)
    repo = os.environ["REPO"]

    runs = {w: decided_runs(repo, w) for w in WORKFLOWS}
    failing = {w: streak for w in WORKFLOWS if (streak := failing_streak(runs[w]))}
    issue = open_issue(repo)

    if failing:
        body = render(repo, failing, {w: log_lines(repo, latest["id"]) for w, (latest, _) in failing.items()})
        print(f"failing on main: {', '.join(failing)}; " + (f"updating #{issue}" if issue else "opening an issue"))
        if args.dry_run:
            print(body)
        elif issue:
            gh("api", "-X", "PATCH", f"repos/{repo}/issues/{issue}", "-F", "body=@-", input_text=body)
        else:
            gh("api", "-X", "POST", f"repos/{repo}/issues", "-f", f"title={TITLE}", "-F", "body=@-", input_text=body)
        return 0

    unknown = [w for w in WORKFLOWS if not runs[w]]
    if unknown:
        print(f"no decided run on main for {', '.join(unknown)}; leaving any open issue alone")
        return 0
    if not issue:
        print("main is passing; no issue open")
        return 0
    print(f"main is passing; closing #{issue}")
    if not args.dry_run:
        text = "Passing again on `main`: " + ", ".join(
            f"[{w}](https://github.com/{repo}/actions/runs/{runs[w][0]['id']})" for w in WORKFLOWS) + "."
        gh("api", "-X", "POST", f"repos/{repo}/issues/{issue}/comments", "-F", "body=@-", input_text=text)
        gh("api", "-X", "PATCH", f"repos/{repo}/issues/{issue}", "-f", "state=closed", "-f", "state_reason=completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
