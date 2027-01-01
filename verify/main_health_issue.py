"""Keep one tracking issue open while a workflow is failing on main.

Runs from .github/workflows/main-health.yml on the default branch, each time
one of WORKFLOWS completes on main. It does not trust the event for the
verdict: it reads the latest decided run of every workflow through the API and
acts on that, so a missed, repeated or out-of-order event corrects itself on
the next one.

  * something is failing, no issue open:  open one (watchers are notified);
  * something is failing, issue open:     rewrite its body in place;
  * nothing is failing, issue open:       comment and close it.

A workflow is failing when its latest decided run on main failed. A cancelled
or skipped run decides nothing and is passed over: quick merges cancel each
other's pr-checks runs. A workflow with no decided run on main at all, such as
a reverify that has not run yet, has no verdict: it can neither open nor keep
open an issue. So the issue closes when every workflow that has a decided run
passed in its latest one, and at least one workflow has one; with no decided
run anywhere nothing changes. Counting such a workflow as failing would keep the issue open
until a weekly or hand-started run happens, after every red-then-green episode.

The verdict is only as new as the API's list of runs. A run the list does not
show yet is not counted, whether its workflow has older runs or none, and the
next completed run of any watched workflow corrects it; pr-checks runs on
every push to main. An API error stops the script with a
non-zero exit before it changes anything, so an unreadable state never closes
the issue. Job logs are quoted as data, neutralised as in
verify/pr_diagnosis_comment.py.

Environment: GH_TOKEN, REPO. With --dry-run it prints what it would do.
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pr_diagnosis_comment as diagnosis  # noqa: E402  the log summary and its neutraliser

MARKER = "<!-- synthesis-main-health -->"
REVERIFY_DISPATCH_RE = re.compile(
    r"<!-- reverify-auto-dispatch: ([0-9a-f]{40})(?:\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z))? -->"
)
REVERIFY_DISPATCH_COOLDOWN = dt.timedelta(hours=6)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
TITLE = "main is failing its checks"
BOT = "github-actions[bot]"
# Workflow files under .github/workflows/ that judge main, in display order.
WORKFLOWS = ("pr-checks", "hygiene", "site", "reverify")
# The events that run them on main. A fork's pull request can also come from a
# branch named main; its runs carry the pull_request event and are not read.
EVENTS = ("push", "schedule", "workflow_dispatch")
FAILED = frozenset({"failure", "timed_out", "startup_failure"})
ACTIVE_STATUSES = frozenset({"queued", "in_progress", "requested"})
MAX_LOG_LINES = 15

gh = diagnosis.gh
gh_bytes = diagnosis.gh_bytes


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
    """The failed steps' error lines. Best effort: a missing log must not hide the failure."""
    lines = []
    try:
        # Fetch raw job logs via REST API (non-PTY) instead of `gh run view --log-failed`,
        # which exits 0 with empty output in some gh versions.
        jobs = []
        page = 1
        while True:
            data = json.loads(gh("api", f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100&page={page}"))
            batch = data.get("jobs", [])
            jobs.extend(batch)
            if len(batch) < 100 or len(jobs) >= data.get("total_count", len(jobs)):
                break
            page += 1
        failed_jobs = [j for j in jobs if j.get("conclusion") in FAILED]
        for job in failed_jobs:
            raw = gh_bytes("api", f"repos/{repo}/actions/jobs/{job['id']}/logs")
            text = ANSI_RE.sub("", raw.decode("utf-8", errors="replace"))
            lines.extend(diagnosis.summary(text))
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
        print(f"could not read the log of run {run_id}: {e}")
    return [line for line in lines if not line.startswith("ok ")][-MAX_LOG_LINES:]


def dispatched_info(body):
    """Return (sha, timestamp_str_or_None) from the last auto-dispatch marker, or (None, None)."""
    m = REVERIFY_DISPATCH_RE.search(body or "")
    if not m:
        return None, None
    return m.group(1), m.group(2)


def dispatched_sha(body):
    """Return the last auto-dispatched reverify SHA recorded in the issue body, or None."""
    return dispatched_info(body)[0]


def _format_dispatch_marker(info):
    sha, ts = info
    return f"<!-- reverify-auto-dispatch: {sha} {ts} -->" if ts else f"<!-- reverify-auto-dispatch: {sha} -->"


def maybe_dispatch_reverify(repo, latest_run, existing_body, dry_run=False, now=None):
    """Auto-dispatch reverify when failing on an older SHA, at most once per SHA and cooldown gap."""
    prior_sha, prior_ts = dispatched_info(existing_body)
    prior = (prior_sha, prior_ts) if prior_sha else None
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        main_sha = json.loads(gh("api", f"repos/{repo}/commits/main"))["sha"]
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
        print(f"could not read main HEAD SHA for reverify auto-dispatch: {e}")
        return prior
    if latest_run["head_sha"] == main_sha:
        return prior
    if prior_sha == main_sha:
        return prior
    if prior_ts:
        try:
            last = dt.datetime.strptime(prior_ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
            if now - last < REVERIFY_DISPATCH_COOLDOWN:
                return prior
        except ValueError:
            pass
    try:
        recent = json.loads(gh("api", f"repos/{repo}/actions/workflows/reverify.yml/runs?branch=main&per_page=10"))
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        print(f"could not check active reverify runs: {e}")
        return prior
    if any(r.get("status") in ACTIVE_STATUSES for r in recent.get("workflow_runs", [])):
        return prior
    print(f"auto-dispatching reverify on main ({main_sha[:7]}) after failure on {latest_run['head_sha'][:7]}")
    if not dry_run:
        try:
            gh("api", "-X", "POST", f"repos/{repo}/actions/workflows/reverify.yml/dispatches", "-f", "ref=main")
        except (subprocess.CalledProcessError, OSError) as e:
            print(f"could not dispatch reverify: {e}")
            return prior
    return main_sha, now.strftime("%Y-%m-%dT%H:%M:%SZ")


def render(repo, failing, logs, reverify_dispatched=None):
    """The issue body. `failing` maps a workflow to its (latest, first) failing runs."""
    out = [MARKER]
    if reverify_dispatched:
        if isinstance(reverify_dispatched, str):
            reverify_dispatched = (reverify_dispatched, None)
        out.append(_format_dispatch_marker(reverify_dispatched))
    out += ["The latest run of each workflow below failed on `main`. This issue is kept up to date by "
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


def open_issue_info(repo):
    """(number, body) of the open tracking issue this workflow created, or (None, '')."""
    issues = json.loads(gh("api", f"repos/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100"))
    for issue in issues:
        body = issue.get("body") or ""
        if issue["user"]["login"] == BOT and MARKER in body and "pull_request" not in issue:
            return issue["number"], body
    return None, ""


def open_issue(repo):
    """The number of the open tracking issue this workflow created, or None."""
    return open_issue_info(repo)[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print the action instead of taking it")
    args = ap.parse_args(argv)
    repo = os.environ["REPO"]

    runs = {w: decided_runs(repo, w) for w in WORKFLOWS}
    failing = {w: streak for w in WORKFLOWS if (streak := failing_streak(runs[w]))}
    issue, existing_body = open_issue_info(repo)

    if failing:
        reverify_dispatched = None
        if "reverify" in failing:
            reverify_dispatched = maybe_dispatch_reverify(repo, failing["reverify"][0], existing_body, dry_run=args.dry_run)
        body = render(repo, failing, {w: log_lines(repo, latest["id"]) for w, (latest, _) in failing.items()},
                      reverify_dispatched=reverify_dispatched)
        print(f"failing on main: {', '.join(failing)}; " + (f"updating #{issue}" if issue else "opening an issue"))
        if args.dry_run:
            print(body)
        elif issue:
            gh("api", "-X", "PATCH", f"repos/{repo}/issues/{issue}", "-F", "body=@-", input_text=body)
        else:
            gh("api", "-X", "POST", f"repos/{repo}/issues", "-f", f"title={TITLE}", "-F", "body=@-", input_text=body)
        return 0

    # Nothing is failing. A workflow with no decided run has no verdict and is left out.
    decided = [w for w in WORKFLOWS if runs[w]]
    unknown = [w for w in WORKFLOWS if not runs[w]]
    if unknown:
        print(f"no decided run on main for {', '.join(unknown)}; not counted")
    if not decided:
        print("no workflow has a decided run on main; leaving any open issue alone")
        return 0
    if not issue:
        print("main is passing; no issue open")
        return 0
    print(f"main is passing; closing #{issue}")
    if not args.dry_run:
        text = "Passing again on `main`: " + ", ".join(
            f"[{w}](https://github.com/{repo}/actions/runs/{runs[w][0]['id']})" for w in decided) + "."
        if unknown:
            text += f" No decided run on `main` yet, so not counted: {', '.join(unknown)}."
        gh("api", "-X", "POST", f"repos/{repo}/issues/{issue}/comments", "-F", "body=@-", input_text=text)
        gh("api", "-X", "PATCH", f"repos/{repo}/issues/{issue}", "-f", "state=closed", "-f", "state_reason=completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
