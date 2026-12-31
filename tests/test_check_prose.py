# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/test_check_prose.py
#   commit: 5473ce16bee63f1248f01898ee5fe70966eb61e5
#   adapted: pytest functions (no main() harness or fullboard marker), synthesis paths and ignored directories; code-revision tests dropped
"""Tests for verify/check_prose.py.

Fixtures are synthetic (written to a temp tree) so the suite does not depend on
which notes happen to be committed. That holds for the negative cases too:
asserting that a *real* note fails makes the suite depend on that note staying
broken, and repairing it turns the test red. The positive PR-body case runs
against the real repository, because the committed paths a submission PR cites
resolving is a property worth holding live.
"""

import pathlib
import subprocess
import sys

import pytest

import check_prose

# An organisation repository that is not listed as public, built at runtime so
# that no added line of this file names it (the check scans added lines too).
UNLISTED_REPO = "unitaryfoundation" + "/internal-notes"

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "verify" / "check_prose.py"


def problems_for(text, root, note_id=None):
    out = []
    check_prose.check_text(text, "t.md", str(root), out, note_id=note_id)
    return [why for _, why, _ in out]


def run(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)], cwd=cwd, capture_output=True, text=True, check=False
    )


def git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True, capture_output=True
    )


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "verify").mkdir()
    (tmp_path / "verify" / "frontier.py").write_text("")
    sub = tmp_path / "submissions" / "baseline-x"
    sub.mkdir(parents=True)
    (sub / "circuit.txt").write_text("")
    return tmp_path


# --- check_text ---------------------------------------------------------------


def test_path_that_exists_resolves(tree):
    assert problems_for("built with `verify/frontier.py`", tree) == []


def test_module_function_form_resolves(tree):
    assert problems_for("call `verify/frontier.levels`", tree) == []


def test_file_symbol_form_resolves(tree):
    assert problems_for("see `verify/frontier.py::levels`", tree) == []


def test_a_call_on_a_module_resolves_to_the_module(tree):
    assert problems_for("`verify/frontier.py::levels(entries, cell)`", tree) == []


def test_submission_directory_resolves(tree):
    assert problems_for("entry in `submissions/baseline-x/`, file `submissions/baseline-x/circuit.txt`", tree) == []


def test_missing_path_is_caught(tree):
    assert problems_for("synthesised with `tools/gridsynth_wrap.py`", tree) == ["path does not exist in this tree"]


def test_missing_path_is_allowed_when_an_external_source_is_named(tree):
    assert problems_for("synthesised with `tools/gridsynth_wrap.py` from https://github.com/org/repo", tree) == []


def test_pinned_external_artifact_passes(tree):
    assert problems_for("taken from github.com/org/repo @ 82fb695, `circuits/h2/trotter.qasm`", tree) == []


def test_repo_path_is_caught_even_with_an_external_source_named(tree):
    assert problems_for("built with `verify/missing.py`, see https://arxiv.org/abs/2607.14091", tree) == [
        "path does not exist in this tree"
    ]


def test_external_artifact_under_a_same_named_directory_still_passes(tree):
    assert problems_for("`suite/h2_terms.dat` from github.com/a/b @ 1234abc", tree) == []


@pytest.mark.parametrize(
    "cited",
    ["receipts/x.json", "build/out.txt", "_site/index.html", ".venv/bin/python", "verify/__pycache__/v.pyc"],
)
def test_gitignored_output_is_caught_even_with_an_external_source_named(tree, cited):
    assert problems_for(f"evidence in `{cited}` see https://example.com", tree) == [
        "gitignored working output cited as evidence"
    ]


def test_gitignored_output_is_caught_bare_and_even_when_it_exists(tree):
    (tree / "receipts").mkdir()
    (tree / "receipts" / "x.json").write_text("{}")
    assert problems_for("see receipts/x.json", tree) == ["gitignored working output cited as evidence"]


def test_root_gitignore_patterns_apply(tree):
    (tree / ".gitignore").write_text("# scratch\nscratch/\n*.tmp\nverify/local_*.py\n!keep.tmp\n")
    assert problems_for("see `scratch/run1/out.json`", tree) == ["gitignored working output cited as evidence"]
    assert problems_for("see `verify/x.tmp`", tree) == ["gitignored working output cited as evidence"]
    assert problems_for("see `verify/local_fit.py`", tree) == ["gitignored working output cited as evidence"]
    assert problems_for("see `verify/keep.tmp` from https://example.com", tree) == []


def test_ignored_name_inside_another_word_is_not_ignored(tree):
    (tree / "verify" / "rebuild.py").write_text("")
    assert problems_for("see `verify/rebuild.py`", tree) == []


@pytest.mark.parametrize(
    "text", ["ran /Users/me/scratch/search.py", "see /home/me/x.py", "in /tmp/run/out.txt", "at C:\\work\\x.py"]
)
def test_absolute_local_path_is_caught(tree, text):
    assert "absolute local path" in problems_for(text, tree)


UNLISTED = "names a repository that is not listed as public"


@pytest.mark.parametrize("text", [f"as specified in {UNLISTED_REPO}",
                                  f"see https://github.com/{UNLISTED_REPO}/issues/1",
                                  f"cloned from {UNLISTED_REPO}.git"])
def test_unlisted_org_repository_is_caught(tree, text):
    assert problems_for(text, tree) == [UNLISTED]


@pytest.mark.parametrize("text", ["copied from unitaryfoundation/qldpc-challenge",
                                  "see https://github.com/unitaryfoundation/mitiq/pull/3",
                                  "on https://github.com/unitaryfoundation/synthesis-challenge."])
def test_public_org_repository_is_allowed(tree, text):
    assert problems_for(text, tree) == []


def test_other_owners_are_not_this_check(tree):
    assert problems_for("see someone/whatever for a related idea", tree) == []


def test_session_url_is_caught(tree):
    assert "session URL" in problems_for("https://claude.ai/code/session_01ABC", tree)


def test_scaffolding_is_caught(tree):
    assert "leftover scaffolding" in problems_for("Drafted by `synth submit`; edit before requesting review.", tree)


def test_unticked_checkbox_is_caught(tree):
    assert "leftover scaffolding" in problems_for("- [ ] verified", tree)


def test_arxiv_id_is_not_treated_as_a_path(tree):
    assert problems_for("see quant-ph/9601029 for the original", tree) == []


def test_placeholder_path_is_not_treated_as_a_path(tree):
    assert problems_for("writes `submissions/<id>/circuit.txt`", tree) == []


def test_repo_path_inside_a_backticked_command_is_caught(tree):
    assert problems_for("check it with `python3 verify/verify.py submissions/baseline-x/`", tree) == [
        "path does not exist in this tree"
    ]


def test_command_naming_existing_repo_paths_passes(tree):
    assert problems_for("run `uv run python verify/frontier.py submissions/baseline-x/`", tree) == []


def test_note_for_an_existing_submission_passes(tree):
    assert problems_for("How baseline-x was tuned.", tree, note_id="baseline-x") == []


def test_note_for_a_missing_submission_is_caught(tree):
    assert problems_for("How it was found.", tree, note_id="no-such-entry") == ["note names no submission"]


# --- CLI ------------------------------------------------------------------------


def test_sample_pr_body_passes_against_the_real_tree(tmp_path):
    body = tmp_path / "body.md"
    body.write_text(
        "Checked with `verify/verify.py` against `suite/suite.json`; the circuit is\n"
        "`submissions/baseline-h2-4q-commuting-groups/circuit.txt`.\n"
    )
    r = run("--files", "--body-file", body)
    assert r.returncode == 0, r.stdout
    assert "prose check ok" in r.stdout


TEMPLATE = ROOT / ".github" / "pull_request_template.md"

# What a contributor writes in place of each placeholder of the template.
TEMPLATE_FILLS = {
    "`<task or family id>`": "`molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3`",
    "`<circuit.txt | synthesis-formula 1/2 | block-encoding recipe | circuit.<member>.txt (family) | synthesis-arithmetic 1 | blob-pinned artifact>`": "`circuit.txt`",
    "<what you did, in a sentence or two>": "Second-order Trotter with commuting groups, synthesized with gridsynth.",
    "<your-github-login>": "octocat",
    "<T-count / T-depth / ancillas; α × T / T-depth / logical qubits; or AND-count / AND-depth / ancillas>": "T-count 120, T-depth 60, ancillas 0",
    "<none, or the model and tool, also recorded in provenance.agent_model and provenance.agent_harness>": "none",
}


def test_untouched_pull_request_template_is_refused():
    r = run("--files", "--body-file", TEMPLATE)
    assert r.returncode == 1, r.stdout
    assert "unfilled pull request template placeholder" in r.stdout


def test_filled_in_pull_request_template_passes(tmp_path):
    # The trap this guards against: a contributor who fills in every field and
    # keeps the template's guidance must not be refused for the guidance itself.
    body = TEMPLATE.read_text()
    for placeholder, fill in TEMPLATE_FILLS.items():
        assert placeholder in body, f"template no longer carries {placeholder!r}; update TEMPLATE_FILLS"
        body = body.replace(placeholder, fill)
    path = tmp_path / "body.md"
    path.write_text(body)
    r = run("--files", "--body-file", path)
    assert r.returncode == 0, r.stdout
    assert "prose check ok" in r.stdout


def test_dependabot_description_may_quote_scaffolding(tmp_path):
    quoted = "Release notes:\n<!-- raw HTML omitted -->\n- [ ] TODO upstream\n"
    body = tmp_path / "body.md"
    body.write_text(quoted)
    bot = ("--base", "HEAD", "--body-file", body, "--pr-author", "dependabot[bot]")
    r = run(*bot)
    assert r.returncode == 0, r.stdout
    r = run("--base", "HEAD", "--body-file", body, "--pr-author", "alice")
    assert r.returncode == 1 and "HTML comment left in the text" in r.stdout
    # Everything else still applies to the bot's description.
    body.write_text(quoted + f"See {UNLISTED_REPO}.\n")
    r = run(*bot)
    assert r.returncode == 1 and "not listed as public" in r.stdout


@pytest.mark.parametrize("placeholder", list(TEMPLATE_FILLS))
def test_each_unfilled_template_placeholder_is_caught(tmp_path, placeholder):
    body = TEMPLATE.read_text()
    for other, fill in TEMPLATE_FILLS.items():
        if other != placeholder:
            body = body.replace(other, fill)
    path = tmp_path / "body.md"
    path.write_text(body)
    r = run("--files", "--body-file", path)
    assert r.returncode == 1, r.stdout
    assert "unfilled pull request template placeholder" in r.stdout


@pytest.mark.parametrize("text", ["the verifier says `line 2: expected 'task <task id>'`",
                                  "each entry lives in `submissions/<id>/`",
                                  "the frontier takes `synth.py frontier <task id>`"])
def test_placeholders_outside_the_template_are_not_scaffolding(tree, text):
    assert problems_for(text, tree) == []


@pytest.mark.parametrize(
    "cited, why",
    [
        ("/Users/x/foo.py", "absolute local path"),
        ("receipts/x.json", "gitignored working output cited as evidence"),
    ],
)
def test_sample_pr_body_fails_against_the_real_tree(tmp_path, cited, why):
    body = tmp_path / "body.md"
    body.write_text(f"Checked with `verify/verify.py`; evidence in {cited}\n")
    r = run("--files", "--body-file", body)
    assert r.returncode == 1
    assert f"PR body: {why}" in r.stdout
    assert cited in r.stdout


def test_body_problem_is_labelled_and_points_at_the_pr_description(tmp_path):
    body = tmp_path / "body.md"
    body.write_text("Research note: `notes/no-such-entry.md`\n")
    r = run("--root", tmp_path, "--files", "--body-file", body)
    assert r.returncode == 1
    assert "PR body:" in r.stdout
    assert "editing the PR body" in r.stdout


def test_file_only_problem_does_not_blame_the_pr_body(tmp_path):
    note = tmp_path / "n.md"
    note.write_text("Built with `tools/gridsynth_wrap.py`\n")
    r = run("--root", tmp_path, "--files", note)
    assert r.returncode == 1
    assert "editing the PR body" not in r.stdout


def test_note_citing_gitignored_output_fails_end_to_end(tmp_path):
    (tmp_path / "submissions" / "baseline-x").mkdir(parents=True)
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "baseline-x.md").write_text("evidence in `receipts/run1/` see https://example.com\n")
    r = run("--root", tmp_path, "--files", "notes/baseline-x.md")
    assert r.returncode == 1
    assert "gitignored working output" in r.stdout


def test_template_is_exempt_and_bare_root_passes(tmp_path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "TEMPLATE.md").write_text("<!-- fill in --> TODO\n")
    r = run("--root", tmp_path, "--files", "notes/TEMPLATE.md")
    assert r.returncode == 0, r.stdout


def test_diff_with_no_notes_directories_passes(tmp_path):
    """notes/ and fieldnotes/ need not exist: a PR that adds neither has nothing to check."""
    git(tmp_path, "init", "-q")
    git(tmp_path, "symbolic-ref", "HEAD", "refs/heads/main")
    (tmp_path / "README.md").write_text("x\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "checkout", "-q", "-b", "feature")
    (tmp_path / "submissions" / "e").mkdir(parents=True)
    (tmp_path / "submissions" / "e" / "circuit.txt").write_text("x\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "add")
    r = run("--root", tmp_path, "--base", "main", "--pr-author", "t")
    assert r.returncode == 0, r.stdout
    assert "0 file(s) checked" in r.stdout
    r = run("--root", tmp_path, "--all")
    assert r.returncode == 0, r.stdout


def test_bad_base_fails_closed(tmp_path):
    git(tmp_path, "init", "-q")
    r = run("--root", tmp_path, "--base", "no-such-ref")
    assert r.returncode == 1
    assert "failing closed" in r.stdout


def test_all_sweeps_committed_prose_only_and_report_groups_by_target(tmp_path):
    git(tmp_path, "init", "-q")
    for entry in ("a", "b", "c"):
        (tmp_path / "submissions" / entry).mkdir(parents=True)
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "a.md").write_text("built with `verify/missing.py`\n")
    (tmp_path / "notes" / "b.md").write_text("clean\n")
    (tmp_path / "notes" / "c.md").write_text("uncommitted, with `verify/missing.py`\n")
    git(tmp_path, "add", "notes/a.md", "notes/b.md")
    git(tmp_path, "commit", "-q", "-m", "x")
    report = tmp_path / "report.md"
    r = run("--root", tmp_path, "--all", "--report", report)
    assert r.returncode == 1
    assert "notes/a.md" in r.stdout and "notes/c.md" not in r.stdout
    body = report.read_text()
    assert "over 2 committed" in body
    assert "1 problem(s) in 1 file(s)" in body
    assert "`verify/missing.py` in 1 file(s): `notes/a.md`" in body


# --- fieldnote attribution --------------------------------------------------------


def fieldnote_repo(tmp_path, text, modify=False, author="Alice", base_text='---\nauthor: "@someone"\n---\n\nold\n'):
    """Commit a fieldnote on a branch off main (on top of a base version if `modify`) and run the check.

    `text` None deletes the base version instead.
    """
    git(tmp_path, "init", "-q")
    git(tmp_path, "symbolic-ref", "HEAD", "refs/heads/main")
    (tmp_path / "README.md").write_text("x\n")
    if modify:
        (tmp_path / "fieldnotes").mkdir()
        (tmp_path / "fieldnotes" / "2026-12-01-x.md").write_text(base_text)
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "checkout", "-q", "-b", "feature")
    (tmp_path / "fieldnotes").mkdir(exist_ok=True)
    if text is None:
        (tmp_path / "fieldnotes" / "2026-12-01-x.md").unlink()
    else:
        (tmp_path / "fieldnotes" / "2026-12-01-x.md").write_text(text)
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "note")
    return run("--root", tmp_path, "--base", "main", "--pr-author", author)


def test_added_fieldnote_crediting_the_pr_author_passes(tmp_path):
    r = fieldnote_repo(tmp_path, '---\ntitle: x\nauthor: "@alice"\n---\n\nA finding.\n')
    assert r.returncode == 0, r.stdout


def test_added_fieldnote_crediting_someone_else_fails(tmp_path):
    r = fieldnote_repo(tmp_path, '---\nauthor: "@bob"\n---\n\nA finding.\n')
    assert r.returncode == 1
    assert "fieldnote author does not match the PR author" in r.stdout


def test_added_fieldnote_without_frontmatter_fails(tmp_path):
    r = fieldnote_repo(tmp_path, "A finding.\n")
    assert r.returncode == 1
    assert "fieldnote has no frontmatter" in r.stdout


def test_added_empty_fieldnote_fails(tmp_path):
    r = fieldnote_repo(tmp_path, "")
    assert r.returncode == 1
    assert "fieldnote has no frontmatter" in r.stdout


@pytest.mark.parametrize("block", [
    'author: "@alice"\nAuthor: "@victim"',   # first case-sensitive author line passes, the site took the last
    'author: "@alice"\nauthor: "@victim"',
    'Author: "@alice"',
    'author: "@alice"\n  author: "@victim"',
])
def test_repeated_or_case_variant_frontmatter_keys_fail(tmp_path, block):
    r = fieldnote_repo(tmp_path, f"---\n{block}\n---\n\nA finding.\n")
    assert r.returncode == 1
    assert "fieldnote frontmatter is ambiguous" in r.stdout


def test_ambiguous_frontmatter_fails_without_a_pr_author(tmp_path):
    (tmp_path / "fieldnotes").mkdir()
    (tmp_path / "fieldnotes" / "n.md").write_text('---\nauthor: "@a"\nAuthor: "@b"\n---\n\nx\n')
    r = run("--root", tmp_path, "--files", "fieldnotes/n.md")
    assert r.returncode == 1 and "repeated frontmatter key 'Author'" in r.stdout


def test_modified_fieldnote_by_its_author_passes(tmp_path):
    r = fieldnote_repo(tmp_path, '---\nauthor: "@someone"\n---\n\nold, typo fixed\n', modify=True, author="Someone")
    assert r.returncode == 0, r.stdout


def test_modified_fieldnote_by_a_non_author_fails(tmp_path):
    r = fieldnote_repo(tmp_path, '---\nauthor: "@someone"\n---\n\nold, typo fixed\n', modify=True)
    assert r.returncode == 1
    assert "fieldnote belongs to another author" in r.stdout and "@someone" in r.stdout


def test_modified_fieldnote_may_not_take_over_the_author_line(tmp_path):
    r = fieldnote_repo(tmp_path, '---\nauthor: "@alice"\n---\n\nmine now\n', modify=True)
    assert r.returncode == 1
    assert "fieldnote belongs to another author" in r.stdout


def test_modified_fieldnote_author_line_may_not_change(tmp_path):
    r = fieldnote_repo(tmp_path, '---\nauthor: "@bob"\n---\n\nold\n', modify=True, author="Someone")
    assert r.returncode == 1
    assert "fieldnote author line changed" in r.stdout


def test_deleted_fieldnote_by_a_non_author_fails(tmp_path):
    r = fieldnote_repo(tmp_path, None, modify=True)
    assert r.returncode == 1
    assert "deletes a note by @someone" in r.stdout


def test_deleted_fieldnote_by_its_author_passes(tmp_path):
    r = fieldnote_repo(tmp_path, None, modify=True, author="someone")
    assert r.returncode == 0, r.stdout


# --- the allow-list over added lines and commit messages ---

def _git_repo(tmp_path):
    import subprocess

    root = tmp_path / "repo"
    root.mkdir()

    def git(*a):
        subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.org")
    git("config", "user.name", "t")
    (root / "README.md").write_text("# r\n")
    git("add", "-A")
    git("commit", "-qm", "base")
    git("switch", "-qc", "pr")
    return root, git


def _run_diff_mode(root):
    return check_prose.main(["--root", str(root), "--base", "main"])


def test_added_line_naming_an_unlisted_repository_is_refused(tmp_path, capsys):
    root, git = _git_repo(tmp_path)
    (root / "verify").mkdir()
    (root / "verify" / "x.py").write_text(f"# copied from {UNLISTED_REPO}\nx = 1\n")
    git("add", "-A")
    git("commit", "-qm", "add x")
    assert _run_diff_mode(root) == 1
    out = capsys.readouterr().out
    assert "verify/x.py (added line)" in out and f"{UNLISTED_REPO}" in out


def test_submission_provenance_naming_an_unlisted_repository_is_refused(tmp_path, capsys):
    root, git = _git_repo(tmp_path)
    d = root / "submissions" / "entry"
    d.mkdir(parents=True)
    (d / "submission.json").write_text('{"provenance": {"source_repository": '
                                       f'"https://github.com/{UNLISTED_REPO}"}}}}\n')
    git("add", "-A")
    git("commit", "-qm", "add entry")
    assert _run_diff_mode(root) == 1
    assert "submissions/entry/submission.json (added line)" in capsys.readouterr().out


def test_commit_message_naming_an_unlisted_repository_is_refused(tmp_path, capsys):
    root, git = _git_repo(tmp_path)
    (root / "a.md").write_text("plain\n")
    git("add", "-A")
    git("commit", "-qm", f"Port the check from {UNLISTED_REPO}")
    assert _run_diff_mode(root) == 1
    out = capsys.readouterr().out
    assert "message" in out and f"{UNLISTED_REPO}" in out


def test_public_names_other_owners_and_circuits_pass(tmp_path, capsys):
    root, git = _git_repo(tmp_path)
    (root / "a.md").write_text("Copied from unitaryfoundation/qldpc-challenge; see someone/private-thing.\n")
    d = root / "submissions" / "entry"
    d.mkdir(parents=True)
    (d / "circuit.txt").write_text(f"synthesis-circuit 1\n{UNLISTED_REPO}\n")
    git("add", "-A")
    git("commit", "-qm", "Copy from unitaryfoundation/qldpc-challenge")
    assert _run_diff_mode(root) == 0, capsys.readouterr().out


def test_lines_already_on_the_base_are_not_rescanned(tmp_path, capsys):
    root, git = _git_repo(tmp_path)
    git("switch", "-q", "main")
    (root / "old.md").write_text(f"from {UNLISTED_REPO}\n")
    git("add", "-A")
    git("commit", "-qm", "old")
    git("switch", "-q", "pr")
    git("merge", "-q", "main", "-m", "merge main")
    (root / "new.md").write_text("fresh\n")
    git("add", "-A")
    git("commit", "-qm", "new")
    # The base is main's tip: only the PR's own lines and commits count.
    assert _run_diff_mode(root) == 0, capsys.readouterr().out


def test_an_unknown_base_fails_closed_for_the_line_scan(tmp_path, capsys):
    root, git = _git_repo(tmp_path)
    assert check_prose.main(["--root", str(root), "--base", "no-such-ref"]) == 1


def test_a_bare_private_name_is_caught_by_its_hash(tree, monkeypatch):
    import hashlib

    fake = "secret-" + "project"
    monkeypatch.setattr(check_prose, "PRIVATE_NAME_SHA256",
                        frozenset({hashlib.sha256(fake.encode()).hexdigest()}))
    assert problems_for(f"as specified in {fake}, section 4", tree) == ["names a repository that is not listed as public"]
    assert problems_for(f"see {fake.upper()}.", tree) == ["names a repository that is not listed as public"]
    assert problems_for(f"see {fake}-mirror and my-{fake}", tree) == []


def test_the_private_name_hashes_are_well_formed():
    assert all(len(h) == 64 and int(h, 16) >= 0 for h in check_prose.PRIVATE_NAME_SHA256)


# Built at runtime, so no added line of this file carries the reference itself.
@pytest.mark.parametrize("text", ["see internal-notes" + "#18 for the plan", "tracked in Some-Repo" + "#4."])
def test_bare_issue_reference_to_an_unlisted_repository_is_refused(tree, text):
    assert problems_for(text, tree) == ["names a repository that is not listed as public"]


@pytest.mark.parametrize("text", ["fixed in qldpc-challenge#12067", "see unitaryfoundation/mitiq#3", "C# code",
                                  "PR #4 and issue #18 here", "see https://github.com/quantumlib/Cirq/pull/1",
                                  "compared run" + "#1 with experiment" + "#2"])
def test_listed_and_local_references_pass(tree, text):
    assert problems_for(text, tree) == []



def test_a_github_merge_line_names_a_branch_not_a_repository():
    import check_prose as C
    org = "unitary" + "foundation"  # built at runtime, so this file names no repository itself
    line = f"Merge pull request #14 from {org}/claude/workflows\n\nAdd the workflows"
    assert C.unlisted_repositories(line)  # read raw, the owner and branch look like a repository
    cleaned = C.GITHUB_MERGE_LINE.sub(r"\1<owner>/\2", line)
    assert C.unlisted_repositories(cleaned) == []
    assert "claude/workflows" in cleaned  # the branch text is still there to scan
    # A repository named anywhere else in the message is still caught.
    named = cleaned + f"\nSee {org}/some-private-repo for details."
    assert C.unlisted_repositories(C.GITHUB_MERGE_LINE.sub(r"\1<owner>/\2", named))


def test_starter_dir_is_repo_relative_even_with_external_source(tree):
    (tree / "starter").mkdir()
    (tree / "starter" / "example_trotter.py").write_text("")
    assert problems_for("see `starter/example_trotter.py` and https://example.com", tree) == []
    assert problems_for("see `starter/missing.py` and https://example.com", tree) == [
        "path does not exist in this tree"
    ]


def test_fieldnote_index_files_pass_pr_author_and_all_checks(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "symbolic-ref", "HEAD", "refs/heads/main")
    (tmp_path / "README.md").write_text("x\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "checkout", "-q", "-b", "docs")
    (tmp_path / "fieldnotes").mkdir()
    (tmp_path / "fieldnotes" / "README.md").write_text("# Fieldnotes\n\nDated notes.\n")
    (tmp_path / "fieldnotes" / "TEMPLATE.md").write_text(
        '---\ntitle: "Example"\ndate: 2026-01-01\nauthor: "@your-handle"\ntask: "<task-id>"\n---\n\n'
        "<!-- fill in -->\n"
    )
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "add fieldnote templates")
    r = run("--root", tmp_path, "--base", "main", "--pr-author", "alice")
    assert r.returncode == 0, r.stdout
    r_all = run("--root", tmp_path, "--all")
    assert r_all.returncode == 0, r_all.stdout


# --- fieldnote filenames and tasks ------------------------------------------------


def _fieldnote_tree(tmp_path, files, *args):
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (tmp_path / "suite").mkdir()
    (tmp_path / "suite" / "suite.json").write_text('{"tasks": [{"id": "t.one"}, {"id": "t.two"}]}')
    git("add", "-A")
    git("commit", "-qm", "base")
    git("switch", "-qc", "pr")
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git("add", "-A")
    git("commit", "-qm", "change")
    return run("--root", tmp_path, *(args or ("--base", "main")))


NOTE = '---\nauthor: "@a"\ntask: "%s"\n---\n\nx\n'


@pytest.mark.parametrize("rel", ["fieldnotes/undated.md", "fieldnotes/2026-12-01-Upper.md", "fieldnotes/2026-12-01-x.txt",
                                 "fieldnotes/sub/2026-12-01-x.md", "fieldnotes/2026-12-01-.md"])
@pytest.mark.parametrize("args", [(), ("--all",)])
def test_a_fieldnote_the_site_would_not_show_is_refused(tmp_path, rel, args):
    r = _fieldnote_tree(tmp_path, {rel: NOTE % "t.one"}, *args)
    assert r.returncode == 1 and "not a fieldnote filename" in r.stdout and rel in r.stdout


@pytest.mark.parametrize("task,bad", [("t.one", None), ("t.one, t.two", None), ("", None), ("t.one, t.three", "t.three")])
def test_fieldnote_tasks_must_exist(tmp_path, task, bad):
    r = _fieldnote_tree(tmp_path, {"fieldnotes/2026-12-01-x.md": NOTE % task})
    assert r.returncode == (1 if bad else 0), r.stdout
    assert bad is None or ("unknown task" in r.stdout and bad in r.stdout)


def test_a_fieldnote_task_that_cannot_be_checked_is_refused(tmp_path):
    change = {"suite/suite.json": "[]\n", "fieldnotes/2026-12-01-x.md": NOTE % "t.one"}
    r = _fieldnote_tree(tmp_path, change)
    assert r.returncode == 1 and "cannot check the fieldnote's task" in r.stdout


def test_the_sweep_accepts_a_retired_task(tmp_path):
    assert _fieldnote_tree(tmp_path, {"fieldnotes/2026-12-01-x.md": NOTE % "t.old"}, "--all").returncode == 0


def test_the_fieldnote_name_is_the_one_the_workflow_treats_as_data():
    import check_prose
    root = pathlib.Path(__file__).resolve().parent.parent
    text = (root / ".github" / "workflows" / "pr-checks.yml").read_text()
    assert check_prose.FIELDNOTE_NAME.pattern + "$" in text


# --- a new note says how to rebuild its entry --------------------------------------

REPRO_NOTE = "# x\n\n## Approach\n\nTrotter.\n\n## Reproduction\n\n- 12 steps, precision 1e-4.\n"
BARE_NOTE = "# x\n\n## Approach\n\nTrotter, 12 steps.\n"


def _note_repo(tmp_path, head, base=None, rename=False):
    """A repo whose `pr` branch adds notes/e.md (or edits the one `base` puts on main), then the check in diff mode."""
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    for sid in ("e", "f"):
        (tmp_path / "submissions" / sid).mkdir(parents=True)
        (tmp_path / "submissions" / sid / "circuit.txt").write_text("x\n")
    if base is not None:
        (tmp_path / "notes").mkdir()
        (tmp_path / "notes" / "e.md").write_text(base)
    git("add", "-A")
    git("commit", "-qm", "base")
    git("switch", "-qc", "pr")
    (tmp_path / "notes").mkdir(exist_ok=True)
    if rename:
        git("mv", "notes/e.md", "notes/f.md")
    (tmp_path / "notes" / ("f.md" if rename else "e.md")).write_text(head)
    git("add", "-A")
    git("commit", "-qm", "note")
    return run("--root", tmp_path, "--base", "main")


@pytest.mark.parametrize("heading", ["## Reproduction", "## Reproducibility", "## Key parameters and reproducibility",
                                     "### How to reproduce", "## REPRODUCTION"])
def test_a_new_note_with_a_reproduction_section_passes(heading):
    assert check_prose.missing_reproduction(f"# x\n\n{heading}\n\n12 steps.\n") is None


@pytest.mark.parametrize("text,why", [
    (BARE_NOTE, "no \"## Reproduction\" section"),
    ("# x\n\n## Reproduction\n\n## Results\n\nT-count 40.\n", "section is empty"),
    ("# x\n\n## Reproduction\n", "section is empty"),
    ("# x\n\nWe reproduce the paper.\n", "no \"## Reproduction\" section"),  # prose, not a heading
    ("# x\n\n```\n## Reproduction\nsteps\n```\n", "no \"## Reproduction\" section"),  # inside a fence
    ("##### Reproduction\n\nsteps\n", "no \"## Reproduction\" section"),  # the site renders no level-5 heading
])
def test_a_note_without_a_usable_reproduction_section_is_named(text, why):
    assert why in check_prose.missing_reproduction(text)


def test_the_template_has_the_reproduction_section_it_asks_for():
    text = (ROOT / "notes" / "TEMPLATE.md").read_text()
    assert check_prose.missing_reproduction(text) is None
    for heading in ("Approach", "What was searched", "Dead ends", "Tools and compute", "Reproduction",
                    "Results and tradeoffs"):
        assert f"\n## {heading}\n" in text


def test_an_added_note_without_reproduction_is_refused(tmp_path):
    r = _note_repo(tmp_path, BARE_NOTE)
    assert r.returncode == 1
    assert "notes/e.md: new note does not say how to rebuild the entry" in r.stdout
    assert "notes/TEMPLATE.md" in r.stdout


def test_an_added_note_with_reproduction_passes(tmp_path):
    r = _note_repo(tmp_path, REPRO_NOTE)
    assert r.returncode == 0, r.stdout


def test_an_edit_to_a_note_already_on_the_base_is_not_held_to_it(tmp_path):
    r = _note_repo(tmp_path, BARE_NOTE + "\nA typo fixed.\n", base=BARE_NOTE)
    assert r.returncode == 0, r.stdout


def test_a_note_renamed_to_a_new_id_counts_as_added(tmp_path):
    r = _note_repo(tmp_path, BARE_NOTE, base=BARE_NOTE, rename=True)
    assert r.returncode == 1 and "notes/f.md: new note" in r.stdout


def test_the_sweep_and_explicit_files_do_not_apply_the_rule(tmp_path):
    _note_repo(tmp_path, BARE_NOTE)
    assert run("--root", tmp_path, "--all").returncode == 0
    assert run("--root", tmp_path, "--files", "notes/e.md").returncode == 0

