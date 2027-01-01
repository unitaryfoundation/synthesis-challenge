"""Post or update one diagnosis comment on a pull request after each pr-checks run.

Runs from .github/workflows/pr-diagnosis.yml on the default branch, under
workflow_run: it never checks out or executes the pull request's code. Its
inputs from the pull request are read through the GitHub API and treated as
data, since a pull request can change what its pr-checks run logs or uploads:

- after a failed run, the job log: the comment quotes the check summary and
  the error lines, with HTML, Markdown links and @mentions neutralised;
- after a passing run, the summaries verify/verify_changed.py wrote next to
  the receipts of the added entries, in the run's `receipts` artifact. Only
  ids, task names, known axis names and integers are read from them, and the
  comment gives each entry's figures on every ranked axis, the entries that
  match or beat it, and whether it would move the frontier, as of that run and
  marked provisional: levels are set on main in merge order.

A pull_request run uses the pull request's own copy of the workflow, so a
pull request that edits .github/ can upload any summary it likes. So the
figures are decided here, from the pull request's file list: a summary is
shown only for a submissions/<id>/ directory the pull request adds, and none
is shown at all when it changes anything under .github/, or when the list
cannot be read in full.

One comment per pull request, marked with MARKER, is edited in place on every
run. A passing run with no summary to show (no entry added, or figures held
back) marks an earlier comment resolved, and posts none.

Environment (from the workflow, never interpolated into a shell command):
GH_TOKEN, REPO, HEAD_SHA, HEAD_OWNER, HEAD_BRANCH, RUN_ID, CONCLUSION,
PULL_REQUESTS_JSON.
"""

import io
import json
import os
import re
import subprocess
import sys
import urllib.parse
import zipfile

import frontier

MARKER = "<!-- synthesis-pr-diagnosis -->"
MAX_LINES = 60
KEEP = re.compile(
    r"^(::error::|::warning::|"
    r"Repository checks:|"
    r"  [a-z ]+ +(ok|FAILED)\b|"
    r"FAILED\b|FAIL[: ]|TIMEOUT[: ]|ok    |"
    r"  - \S|"
    r"  (submissions/|PR body:|commit [0-9a-f]+ message:|notes/|fieldnotes/)|"
    r"Submission PR |Authorship mismatch:|Prose check failed:|"
    r"Submissions format check failed:|This PR adds files |"
    r"oversized submission file:|(submissions/|suite/|tree )exceeds budget:|"
    r"failing closed:|refused|error)"
)
ARTIFACT = "receipts"
MAX_ARTIFACT_BYTES = 1 << 20
MAX_SUMMARY_BYTES = 64 << 10
MAX_ENTRIES = 20
MAX_SIZES = 16
MAX_SHOWN = 20
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,127}")
_TARGET = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}")
MAX_PR_FILES = 3000  # the most the pull request files API lists
_SUMMARY_NAME = re.compile(r"([a-z0-9][a-z0-9-]{0,127})\.summary\.json")
_PROSE_ITEM = re.compile(r"^  (PR body:|notes/|fieldnotes/|commit [0-9a-f]+ message:|.+ \(added line\):)")


def gh(*args, input_text=None):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, input=input_text).stdout


def gh_bytes(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True).stdout


def neutralise(line: str) -> str:
    """Make a log line inert in a GitHub comment: no HTML, links, images or mentions."""
    line = re.sub(r"^\S+Z ", "", line)          # the log's timestamp
    line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    line = line.replace("@", "@​")          # a zero-width space stops a mention
    line = line.replace("](", "]​(").replace("`", "'")
    return line[:300]


def summary(log: str):
    out = []
    keep_detail = False
    for raw in log.splitlines():
        parts = raw.split("\t", 2)
        text = parts[-1] if len(parts) == 3 else raw
        text = re.sub(r"^\S+Z ", "", text)
        if keep_detail and text.startswith("    "):
            out.append(neutralise(text))
            keep_detail = False
            continue
        keep_detail = False
        if KEEP.match(text):
            out.append(neutralise(text))
            if _PROSE_ITEM.match(text):
                keep_detail = True
    # Several jobs can fail in one run: drop the passing lines first, so a long sweep
    # does not push out another job's failures.
    spare = len(out) - MAX_LINES
    if spare > 0:
        passing = [i for i, line in enumerate(out) if re.match(r"ok |  [a-z ]+ +ok\b", line)][:spare]
        out = [line for i, line in enumerate(out) if i not in set(passing)]
    return out[-MAX_LINES:]


WITHHELD = ("Figures are not posted for a pull request that changes `.github/`: its run uses its own workflow, "
            "so they could come from anywhere.")


def is_mirror_only(lines):
    """True when at least one FAIL line is present and every FAIL line is only waiting for repository blob mirroring."""
    fails = [line for line in lines if re.match(r"^\s*FAIL\b", line)]
    if not fails:
        return False
    return all("queued for repository mirroring" in f or "is not yet mirrored" in f for f in fails)


def render(lines, head_sha, run_url, resolved=False, note=""):
    if resolved:
        return (f"{MARKER}\n**Pull-request checks: passing** at `{head_sha[:7]}`. The earlier failures are resolved."
                + (f" {note}" if note else "") + "\n")
    body = "\n".join(lines) or "(no check summary found in the log; open the run for details)"
    if is_mirror_only(lines):
        return (f"{MARKER}\n**Circuit verified and passing — waiting on repository blob mirror "
                f"(maintainer/bot infrastructure, nothing to run locally)** at `{head_sha[:7]}`. "
                f"[The run]({run_url}) has the full log.\n\n```text\n{body}\n```\n")
    return (f"{MARKER}\n**Pull-request checks failed** at `{head_sha[:7]}`. "
            f"[The run]({run_url}) has the full log.\n\n```text\n{body}\n```\n\n"
            "Run `make preflight AUTHOR=<your login>` locally to reproduce. SUBMIT.md lists what each check refuses.\n")


def _count(x):
    return isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 10 ** 12


def parse_summary(sid: str, data):
    """One entry's summary, checked field by field, or None if anything in it is off.

    Only an id, a task or family id, the axis names frontier.py knows and
    integers get through, so nothing in it can format the comment.
    """
    if not isinstance(data, dict) or set(data) != {"submission_id", "target", "sizes", "matched_or_beaten_by"}:
        return None
    if data["submission_id"] != sid or not isinstance(data["target"], str) or not _TARGET.fullmatch(data["target"]):
        return None
    sizes, better = data["sizes"], data["matched_or_beaten_by"]
    if not isinstance(sizes, list) or not 1 <= len(sizes) <= MAX_SIZES:
        return None
    for s in sizes:
        if not isinstance(s, dict) or set(s) != {"size", "scored", "figures"}:
            return None
        if not (s["size"] is None or _count(s["size"])) or not isinstance(s["scored"], bool):
            return None
        figs = s["figures"]
        if not isinstance(figs, dict) or not figs or set(figs) != set(frontier.objectives(figs)):
            return None
        if not all(_count(v) for v in figs.values()):
            return None
    if not isinstance(better, list) or not all(isinstance(b, str) and _ID.fullmatch(b) for b in better):
        return None
    return data


def summaries_from_zip(data: bytes):
    """The checked summaries in an artifact's zip, in id order: [] if there is none, or anything is off."""
    if len(data) > MAX_ARTIFACT_BYTES:
        return []
    out = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for info in zf.infolist():
                m = _SUMMARY_NAME.fullmatch(info.filename)
                if not m:
                    continue  # the receipts themselves, and anything else, are not read
                if info.file_size > MAX_SUMMARY_BYTES or len(out) >= MAX_ENTRIES or m.group(1) in out:
                    return []
                with zf.open(info) as fh:
                    raw = fh.read(MAX_SUMMARY_BYTES + 1)
                item = None if len(raw) > MAX_SUMMARY_BYTES else parse_summary(m.group(1), json.loads(raw))
                if item is None:
                    print(f"{m.group(0)} in the {ARTIFACT} artifact is not a summary this script reads")
                    return []
                out[m.group(1)] = item
    except (zipfile.BadZipFile, ValueError, OSError, RuntimeError, NotImplementedError, EOFError) as e:
        print(f"the {ARTIFACT} artifact is not readable: {e}")
        return []
    return [out[k] for k in sorted(out)]


def passing_summaries(repo: str, run_id: str):
    """The summaries in the run's receipts artifact, or [] if there are none, or on any doubt."""
    try:
        listing = json.loads(gh("api", f"repos/{repo}/actions/runs/{run_id}/artifacts?name={ARTIFACT}"))
        found = [a for a in (listing.get("artifacts") or []) if isinstance(a, dict)
                 and a.get("name") == ARTIFACT and not a.get("expired") and _count(a.get("id"))]
        if len(found) != 1:
            return []
        size = found[0].get("size_in_bytes")
        if not _count(size) or size > MAX_ARTIFACT_BYTES:
            print(f"the {ARTIFACT} artifact has no size, or more than {MAX_ARTIFACT_BYTES} bytes; not read")
            return []
        data = gh_bytes("api", f"repos/{repo}/actions/artifacts/{found[0]['id']}/zip")
    except (subprocess.CalledProcessError, ValueError, AttributeError) as e:
        print(f"could not read the {ARTIFACT} artifact: {e}")
        return []
    return summaries_from_zip(data)


def _figures(size):
    label = "" if size["size"] is None else f"{size['size']} qubits{'' if size['scored'] else ' (not scored)'}: "
    figs = size["figures"]
    return label + ", ".join(f"{frontier.AXIS_NAME[a]} {figs[a]}" for a in frontier.objectives(figs))


def render_passing(items, head_sha, run_url, missing_notes=()):
    lines = [MARKER, f"**Pull-request checks: passing** at `{head_sha[:7]}`.", ""]
    missing_set = set(missing_notes)
    missing_frontier = []
    for s in items:
        lines.append(f"- **`{s['submission_id']}`** on `{s['target']}`: {'; '.join(map(_figures, s['sizes']))}.")
        better = s["matched_or_beaten_by"]
        if better:
            named = ", ".join(f"`{b}`" for b in better[:MAX_SHOWN])
            more = f" and {len(better) - MAX_SHOWN} more" if len(better) > MAX_SHOWN else ""
            lines.append(f"  Provisional: would not move the frontier. {named}{more} on `main` already "
                         "match or beat it on every ranked figure.")
        else:
            lines.append("  Provisional: would move the frontier. No entry on `main` matches or beats it "
                         "on every ranked figure.")
            if s["submission_id"] in missing_set:
                missing_frontier.append(s["submission_id"])
    if missing_frontier:
        ids = ", ".join(f"`notes/{sid}.md`" for sid in missing_frontier)
        lines += [
            "",
            f"**Frontier-moving entry without a write-up yet:** consider adding {ids} (from `notes/TEMPLATE.md`) "
            "to this PR branch. For large `unpublished` circuits that exceed the 32 KiB note cap, prefer committing "
            "a follow-up rebuild recipe (`recipes/<id>.py`) after merge or linking a pinned public builder repo.",
        ]
    lines += ["", f"As of [this run]({run_url}), from the verifier in its `checks` job. The frontier line is "
              "provisional: levels are set on `main` in merge order, so an entry merged first can change it. "
              "The board recomputes every figure on `main`.", ""]
    return "\n".join(lines)


def pr_changes(repo: str, pr: int):
    """(ids of the submissions/<id>/ directories the pull request adds, whether it touches .github/), or None.

    From the pull request files API, on main's side. None, so no figures, on any
    API error, unexpected answer, or a list that may be cut short at the API's cap.
    """
    try:
        pages = json.loads(gh("api", f"repos/{repo}/pulls/{pr}/files?per_page=100", "--paginate", "--slurp"))
    except (subprocess.CalledProcessError, ValueError) as e:
        print(f"could not list the files of PR #{pr}: {e}")
        return None
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        return None
    files = [f for page in pages for f in page]
    if len(files) >= MAX_PR_FILES or not all(isinstance(f, dict) and isinstance(f.get("filename"), str)
                                             for f in files):
        return None
    added, github = set(), False
    for f in files:
        for name in (f["filename"], f.get("previous_filename") or ""):
            github = github or name.startswith(".github/")
        parts = f["filename"].split("/")
        if f.get("status") == "added" and len(parts) == 3 and parts[0] == "submissions" and _ID.fullmatch(parts[1]):
            added.add(parts[1])
    return added, github


def verified_summaries(repo: str, pr: int, items):
    """(the summaries to show, a note to add): only for entries the pull request adds, none if it touches .github/."""
    changes = pr_changes(repo, pr)
    if changes is None:
        return [], ""
    added, github = changes
    if github:
        print(f"PR #{pr} changes .github/: its run's summaries are not shown")
        return [], WITHHELD
    dropped = sorted(s["submission_id"] for s in items if s["submission_id"] not in added)
    if dropped:
        print(f"summaries for entries PR #{pr} does not add are ignored: {', '.join(dropped)}")
    return [s for s in items if s["submission_id"] in added], ""


def existing_comment(repo, pr):
    pages = json.loads(gh("api", f"repos/{repo}/issues/{pr}/comments", "--paginate", "--slurp"))
    for page in pages:
        for c in page:
            if MARKER in (c.get("body") or "") and c.get("user", {}).get("login") == "github-actions[bot]":
                return c["id"]
    return None


def is_current_pr_head(repo: str, pr: int, head: str) -> bool:
    """True only if PR's current head SHA still matches the completed run's SHA."""
    try:
        info = json.loads(gh("api", f"repos/{repo}/pulls/{pr}"))
    except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
        print(f"could not verify current head for PR #{pr}: {e}")
        return False
    return isinstance(info, dict) and (info.get("head") or {}).get("sha") == head


def find_pr(repo: str, head: str, prs: list, head_owner: str = "", head_branch: str = ""):
    """The number of the open PR this workflow_run belongs to, or None.

    A same-repository run names its PR in the event's `pull_requests`. A fork's
    run carries an empty array, so it is looked up by the exact branch it came
    from: the open PR whose head is `<head_owner>:<head_branch>`, accepted only
    if that head is still the commit that ran. There is deliberately no lookup
    by commit alone (`/commits/{sha}/pulls`, or scanning open PRs for the SHA):
    anyone can push an existing commit to a fork and open a PR from it, and a
    SHA match would then move another PR's diagnosis comment. Any API error or
    unexpected answer means no PR, so no comment, rather than a wrong one.
    """
    if prs:
        return prs[0]["number"]
    if not (head_owner and head_branch):
        return None
    q = urllib.parse.quote(f"{head_owner}:{head_branch}", safe="")
    try:
        found = json.loads(gh("api", f"repos/{repo}/pulls?state=open&head={q}"))
    except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
        print(f"could not look up the pull request for {head_owner}:{head_branch}: {e}")
        return None
    if not isinstance(found, list):
        return None
    for item in found:
        if isinstance(item, dict) and (item.get("head") or {}).get("sha") == head \
                and isinstance(item.get("number"), int):
            return item["number"]
    return None


def main():
    repo, head = os.environ["REPO"], os.environ["HEAD_SHA"]
    run_id, conclusion = os.environ["RUN_ID"], os.environ["CONCLUSION"]
    prs = json.loads(os.environ.get("PULL_REQUESTS_JSON") or "[]")
    pr = find_pr(repo, head, prs, os.environ.get("HEAD_OWNER", ""), os.environ.get("HEAD_BRANCH", ""))
    if pr is None:
        print("no pull request for this run; nothing to do")
        return 0
    if prs and not is_current_pr_head(repo, pr, head):
        print(f"PR #{pr} has moved past {head[:7]}; skipping stale diagnosis")
        return 0
    run_url = f"https://github.com/{repo}/actions/runs/{run_id}"
    cid = existing_comment(repo, pr)
    if conclusion == "success":
        items, note = passing_summaries(repo, run_id), ""
        if items:
            items, note = verified_summaries(repo, pr, items)
        if not items:
            if cid:
                gh("api", "-X", "PATCH", f"repos/{repo}/issues/comments/{cid}", "-F", "body=@-",
                   input_text=render([], head, "", resolved=True, note=note))
            return 0
        body = render_passing(items, head, run_url, missing_notes=pr_missing_notes(repo, pr, items))
    else:
        log = gh("run", "view", run_id, "--repo", repo, "--log-failed")
        body = render(summary(log), head, run_url)
    if cid:
        gh("api", "-X", "PATCH", f"repos/{repo}/issues/comments/{cid}", "-F", "body=@-", input_text=body)
    else:
        gh("api", "-X", "POST", f"repos/{repo}/issues/{pr}/comments", "-F", "body=@-", input_text=body)
    return 0


def pr_missing_notes(repo: str, pr: int, items):
    """Submission ids from `items` lacking notes/<id>.md in the PR (best-effort; empty on API error)."""
    try:
        pages = json.loads(gh("api", f"repos/{repo}/pulls/{pr}/files?per_page=100", "--paginate", "--slurp"))
    except (subprocess.CalledProcessError, ValueError):
        return ()
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        return ()
    present = {
        f["filename"]
        for page in pages if isinstance(page, list)
        for f in page if isinstance(f, dict) and isinstance(f.get("filename"), str)
    }
    return tuple(s["submission_id"] for s in items if f"notes/{s['submission_id']}.md" not in present)


if __name__ == "__main__":
    sys.exit(main())
