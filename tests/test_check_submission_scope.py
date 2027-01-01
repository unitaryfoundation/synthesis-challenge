# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/test_check_submission_scope.py
#   commit: 5473ce16bee63f1248f01898ee5fe70966eb61e5
#   adapted: synthesis paths; tests for code entries, circuit tiers, repro/, .dem, citations and rename cross-references dropped; immutability, one-directory and layout tests added
"""The submission scope check: one new submissions/<id>/ per PR, and never trusted code with it."""

import os
import pathlib
import subprocess

import pytest

import check_submission_scope as S

ENV = '{"submission_id": "x"}\n'
CIRCUIT = "synthesis-circuit 1\ntask t\nqubits 1\nH 0\n"


def _entry(sid, circuit=CIRCUIT):
    return {f"submissions/{sid}/submission.json": ENV, f"submissions/{sid}/circuit.txt": circuit}


BASE = {**_entry("baseline-a"), "verify/verify.py": "x = 1\n", "README.md": "# r\n"}


def _repo(tmp_path, base_files, change):
    """Build a repo with `base_files`, then apply `change`; return (root, base).

    `change` maps a path to its content, or to None to delete it. The base is
    returned as a commit SHA rather than a branch name, because both commits
    land on the same branch and a branch ref would point at the tip.
    """
    root = tmp_path / "repo"
    root.mkdir()

    def run(*a):
        return subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True)

    run("init", "-q", "-b", "work")
    run("config", "user.email", "t@example.com")
    run("config", "user.name", "t")
    for rel, content in base_files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    run("add", "-A")
    run("commit", "-q", "-m", "base")
    base = run("rev-parse", "HEAD").stdout.strip()
    for rel, content in change.items():
        p = root / rel
        if content is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
    run("add", "-A")
    run("commit", "-q", "-m", "change", "--allow-empty")
    return str(root), base


def _check(tmp_path, change, base_files=BASE):
    root, base = _repo(tmp_path, base_files, change)
    return S.main(["--root", root, "--base", base])


# -- classification of paths -------------------------------------------------


def test_trusted_code_is_critical_and_not_submission_data():
    for f in (
        "verify/verify.py",
        "verify/check_submission_scope.py",
        "schemas/submission.schema.json",
        "site/build.py",
        ".github/workflows/pr-checks.yml",
        ".githooks/pre-commit",
        "suite/tasks/MANIFEST.json",
        "conftest.py",
        "pyproject.toml",
        "uv.lock",
    ):
        assert S.is_critical(f) and not S.is_submission(f), f
    assert S.classify(["submissions/x/circuit.txt", ".githooks/pre-commit"]) == (1, [".githooks/pre-commit"])


def test_submission_data_is_not_critical():
    for f in ("submissions/x/circuit.txt", "submissions/x/submission.json", "submissions/README.md"):
        assert S.is_submission(f) and not S.is_critical(f), f
    assert not S.is_critical("README.md") and not S.is_critical("tests/test_verifier.py")


def test_the_surface_is_submissions_only():
    inside = ["submissions/x/circuit.txt", "submissions/x/submission.json"]
    assert S.outside_surface(inside) == []
    scratch = ["README.md", "tests/test_x.py", "baselines/baselines.py", "calibration/notes.txt"]
    assert S.outside_surface(inside + scratch) == scratch


def test_only_the_two_files_of_a_well_named_directory_are_placed_right():
    good = ["submissions/x-1/circuit.txt", "submissions/x-1/submission.json"]
    assert S.misplaced(good) == []
    bad = [
        "submissions/README.md",
        "submissions/x-1/notes.md",
        "submissions/x-1/sub/circuit.txt",
        "submissions/X-1/circuit.txt",
        "submissions/x_1/circuit.txt",
        "submissions/-x/circuit.txt",
        "submissions/" + "a" * 129 + "/circuit.txt",
    ]
    assert S.misplaced(bad) == bad


def test_the_id_rule_matches_the_verifiers():
    import re

    src = open(S.__file__.replace("check_submission_scope.py", "verify.py"), encoding="utf-8").read()
    m = re.search(r'SUBMISSION_ID_RE = re\.compile\((r"[^"]+")\)', src)
    assert m and m.group(1) == 'r"' + S.SUBMISSION_ID_RE.pattern + '"'


# -- whole-PR behaviour --------------------------------------------------------


def test_one_new_submission_passes(tmp_path, capsys):
    assert _check(tmp_path, _entry("alice-h2-1")) == 0
    assert "submissions/alice-h2-1/" in capsys.readouterr().out


def test_a_code_pr_without_submissions_is_not_a_submission(tmp_path):
    assert _check(tmp_path, {"verify/verify.py": "x = 2\n", "README.md": "# s\n"}) == 0


def test_a_submission_with_trusted_code_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "verify/verify.py": "x = 2\n"}) == 1
    out = capsys.readouterr().out
    assert "trusted code" in out and "verify/verify.py" in out


def test_a_submission_with_suite_data_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "suite/tasks/t.json": "{}"}) == 1
    assert "suite/tasks/t.json" in capsys.readouterr().out


def test_a_deleted_entry_counts_as_submission_data(tmp_path):
    """The shape a deletion-blind check would allow: a rule change plus its own counterexamples."""
    change = {p: None for p in _entry("baseline-a")}
    change["verify/verify.py"] = "x = 2\n"
    root, base = _repo(tmp_path, BASE, change)
    assert "submissions/baseline-a/circuit.txt" in S.changed_files(base, root)
    assert S.main(["--root", root, "--base", base]) == 1


def test_the_trust_boundary_message_wins_over_the_surface_message(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "verify/verify.py": "x = 2\n", "README.md": "# s\n"}) == 1
    out = capsys.readouterr().out
    assert "trusted code" in out and "outside the submission surface" not in out


def test_scratch_riding_on_a_submission_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "README.md": "# s\n", "notes/alice.md": "n\n"}) == 1
    out = capsys.readouterr().out
    assert "outside the submission surface" in out
    listed = out.split("Outside the surface:")[1]
    assert "README.md" in listed and "notes/alice.md" in listed
    assert "submissions/alice-h2-1" not in listed


def test_modifying_an_existing_submission_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {"submissions/baseline-a/circuit.txt": CIRCUIT + "H 0\n"}) == 1
    out = capsys.readouterr().out
    assert "a correction is a new submission" in out and "submissions/baseline-a/circuit.txt" in out


def test_deleting_an_existing_submission_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {p: None for p in _entry("baseline-a")}) == 1
    assert "modifies or deletes an existing submission" in capsys.readouterr().out


def test_renaming_a_submission_is_refused(tmp_path):
    change = {p: None for p in _entry("baseline-a")}
    change.update(_entry("baseline-b"))
    assert _check(tmp_path, change) == 1


def test_a_correction_as_a_new_submission_passes(tmp_path):
    assert _check(tmp_path, _entry("baseline-a-v2", CIRCUIT + "H 0\n")) == 0


def test_adding_a_file_to_an_existing_submission_is_refused(tmp_path, capsys):
    base = {"submissions/half/submission.json": ENV}
    assert _check(tmp_path, {"submissions/half/circuit.txt": CIRCUIT}, base_files=base) == 1
    assert "already exists" in capsys.readouterr().out


def test_two_new_submissions_are_refused(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), **_entry("alice-h2-2")}) == 1
    out = capsys.readouterr().out
    assert "more than one submission" in out
    assert "submissions/alice-h2-1/" in out and "submissions/alice-h2-2/" in out


def test_a_submission_missing_a_file_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {"submissions/alice-h2-1/circuit.txt": CIRCUIT}) == 1
    assert "must hold exactly" in capsys.readouterr().out


def test_an_extra_file_in_the_submission_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "submissions/alice-h2-1/README.md": "r\n"}) == 1
    assert "submissions/alice-h2-1/README.md" in capsys.readouterr().out


def test_a_nested_path_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {"submissions/alice-h2-1/alice-h2-1/circuit.txt": CIRCUIT}) == 1
    assert "Misplaced paths:" in capsys.readouterr().out


def test_an_uppercase_id_is_refused(tmp_path, capsys):
    assert _check(tmp_path, _entry("Alice-H2")) == 1
    assert "submissions/Alice-H2/circuit.txt" in capsys.readouterr().out


def test_a_file_directly_under_submissions_is_refused(tmp_path):
    assert _check(tmp_path, {"submissions/circuit.txt": CIRCUIT}) == 1


def test_a_symlinked_circuit_is_refused(tmp_path, capsys):
    root, base = _repo(tmp_path, BASE, {"submissions/alice-h2-1/submission.json": ENV})
    link = tmp_path / "repo" / "submissions" / "alice-h2-1" / "circuit.txt"
    link.symlink_to("../baseline-a/circuit.txt")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "link"], cwd=root, check=True
    )
    assert S.main(["--root", root, "--base", base]) == 1
    assert "regular" in capsys.readouterr().out


def test_an_unknown_base_fails_closed(tmp_path, capsys):
    root, _ = _repo(tmp_path, BASE, _entry("alice-h2-1"))
    assert S.main(["--root", root, "--base", "no-such-ref"]) == 1
    assert "failing closed" in capsys.readouterr().out


# -- classify mode ---------------------------------------------------------------


def test_classify_submission_only_is_tier_0():
    assert S.classify(["submissions/x/circuit.txt"]) == (0, [])


def test_classify_verify_change_is_tier_1():
    assert S.classify(["verify/verify.py"]) == (1, ["verify/verify.py"])


def test_classify_mode_exit_0(tmp_path):
    root, base = _repo(tmp_path, BASE, _entry("alice-h2-1"))
    assert S.main(["--root", root, "--base", base, "--classify"]) == 0


def test_classify_mode_tier_1_exit_0(tmp_path, capsys):
    root, base = _repo(tmp_path, BASE, {**_entry("alice-h2-1"), "verify/verify.py": "x = 2\n"})
    assert S.main(["--root", root, "--base", base, "--classify"]) == 0
    assert "tier: 1" in capsys.readouterr().out


@pytest.mark.parametrize("rel", ["submissions/\u00e9.txt", "submissions/\u00e9/circuit.txt", 'submissions/a"b/circuit.txt'])
def test_paths_git_would_quote_are_seen_and_refused(tmp_path, capsys, rel):
    assert _check(tmp_path, {rel: CIRCUIT}) == 1
    assert "no submission changed" not in capsys.readouterr().out


def test_matching_note_alongside_submission_passes(tmp_path):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "notes/alice-h2-1.md": "How I synthesized it.\n"}) == 0


def test_mismatched_note_alongside_submission_is_refused(tmp_path, capsys):
    assert _check(tmp_path, {**_entry("alice-h2-1"), "notes/other-entry.md": "Wrong id.\n"}) == 1
    out = capsys.readouterr().out
    assert "outside the submission surface" in out and "notes/other-entry.md" in out


def test_modifying_existing_note_in_submission_pr_is_refused(tmp_path, capsys):
    base = {**BASE, "notes/alice-h2-1.md": "old\n"}
    assert _check(tmp_path, {**_entry("alice-h2-1"), "notes/alice-h2-1.md": "new\n"}, base_files=base) == 1
    assert "modifies or deletes notes/alice-h2-1.md" in capsys.readouterr().out


def test_executable_note_alongside_submission_is_refused(tmp_path, capsys):
    root, base = _repo(tmp_path, BASE, _entry("alice-h2-1"))
    note = tmp_path / "repo" / "notes" / "alice-h2-1.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("hi\n")
    note.chmod(0o755)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "exec note"], cwd=root, check=True
    )
    assert S.main(["--root", root, "--base", base]) == 1
    assert "100644" in capsys.readouterr().out


# -- baselines that change together with the suite ---------------------------


def _suite(*baselines):
    return {"suite/suite.json": '{"baselines": [' + ", ".join(f'"{b}"' for b in baselines) + "]}\n"}


def _gone(sid):
    return dict.fromkeys(_entry(sid))


SUITE_BASE = {**BASE, **_suite("baseline-a"), **_entry("alice-entry", CIRCUIT + "T 0\n")}


def _maintainer(tmp_path, change, author="Boss"):
    root, base = _repo(tmp_path, SUITE_BASE, change)
    return S.main(["--root", root, "--base", base, "--author", author, "--maintainers", "boss,other"])


@pytest.mark.parametrize("change", [
    {**_suite("baseline-a", "baseline-b", "baseline-c"), **_entry("baseline-b"), **_entry("baseline-c"),
     "suite/tasks/new.json": "{}\n", "CONTRIBUTING.md": "x\n"},                                  # a new task
    {**_suite("baseline-b"), **_entry("baseline-b"), **_gone("baseline-a")},                       # a replaced one
    {**_suite("baseline-a", "baseline-b"), **_entry("baseline-b"), "submissions/baseline-a/circuit.txt": "new\n"},
])
def test_a_maintainer_may_change_baselines_with_the_suite(tmp_path, change, capsys):
    assert _maintainer(tmp_path, change) == 0
    assert "baselines changed with suite/suite.json" in capsys.readouterr().out


def test_only_a_maintainer_may_change_baselines_with_the_suite(tmp_path, capsys):
    assert _maintainer(tmp_path, {**_suite("baseline-a", "baseline-b"), **_entry("baseline-b")}, author="mallory") == 1
    assert "only a maintainer may change baselines" in capsys.readouterr().out


@pytest.mark.parametrize("change,why", [
    # An entry cannot ride along, be edited, or be relabelled as a baseline to get around immutability.
    ({**_suite("baseline-a", "baseline-b"), **_entry("baseline-b"), **_entry("bob-entry")}, "both untrusted"),
    ({**_suite("baseline-a", "alice-entry"), "submissions/alice-entry/circuit.txt": "x\n"}, "not a baseline"),
    ({**_suite("baseline-a", "alice-entry"), **_gone("alice-entry")}, "not a baseline"),
    ({**_suite("baseline-a", "alice-entry"), "submissions/alice-entry/circuit.txt": "x\n",
      **_gone("baseline-a")}, "not a baseline"),
    # The directory must be complete, or gone.
    ({**_suite("baseline-a", "baseline-b"), "submissions/baseline-b/circuit.txt": CIRCUIT}, "must hold exactly"),
    ({**_suite("baseline-a", "x"), "submissions/baseline-a/circuit.txt": None}, "must hold exactly"),
    ({**_suite(), "submissions/baseline-a/circuit.txt": "x\n"}, "whole directory must go"),
    ({"suite/suite.json": "[]\n", **_entry("baseline-b")}, "unreadable"),
    # A path that belongs to no submission is not a baseline.
    ({**_suite("baseline-a", "baseline-b"), **_entry("baseline-b"), "submissions/stray.txt": "x\n"}, "both untrusted"),
    # Without a suite change, a baseline is as immutable as any entry.
    ({"submissions/baseline-a/circuit.txt": "x\n"}, "modifies or deletes"),
    ({"submissions/baseline-a/circuit.txt": "x\n", "verify/verify.py": "y\n"}, "both untrusted"),
])
def test_what_a_baseline_change_may_not_do(tmp_path, change, why, capsys):
    assert _maintainer(tmp_path, change) == 1
    assert why in capsys.readouterr().out


def test_a_baseline_must_be_a_regular_file(tmp_path, capsys):
    root, base = _repo(tmp_path, SUITE_BASE, {**_suite("baseline-a", "baseline-b"), **_entry("baseline-b")})
    circuit = tmp_path / "repo" / "submissions" / "baseline-b" / "circuit.txt"
    circuit.unlink()
    circuit.symlink_to("../../README.md")
    subprocess.run(["git", "commit", "-qam", "link"], cwd=root, check=True)
    assert S.main(["--root", root, "--base", base, "--author", "boss", "--maintainers", "boss"]) == 1
    assert "regular, non-executable" in capsys.readouterr().out


# -- the workflow's trusted_changed flag (issue 253) ---------------------------

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _scope_step():
    """The shell script of pr-checks.yml's 'classify changed paths' step."""
    lines = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "id: scope")
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run + 1]) - len(lines[run + 1].lstrip())
    body = []
    for line in lines[run + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:])
    return "\n".join(body) + "\n"


def _workflow_flags(tmp_path, change):
    """Run the step on a PR that makes `change`, as GitHub would, and return the outputs it writes."""
    files = {**BASE, "verify/check_submission_scope.py": (ROOT / "verify/check_submission_scope.py").read_text(),
             "verify/layout.py": (ROOT / "verify/layout.py").read_text()}
    root, base = _repo(tmp_path, files, change)
    subprocess.run(["git", "update-ref", "refs/remotes/origin/main", base], cwd=root, check=True)
    out, summary = tmp_path / "output", tmp_path / "summary"
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "EVENT": "pull_request", "BASE": "main",
           "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(summary)}
    subprocess.run(["bash", "-e", "-c", _scope_step()], cwd=root, env=env, check=True, capture_output=True)
    return dict(line.split("=", 1) for line in out.read_text().split())


@pytest.mark.parametrize("path", [*(p + "x.txt" for p in S.CRITICAL_PREFIXES), *sorted(S.CRITICAL_FILES),
                                  "README.md", "tests/test_x.py", "research/x.md", "cli/synth.py"])
def test_the_workflow_flags_exactly_the_paths_the_scope_check_calls_trusted(tmp_path, path):
    """trusted_changed gates the sweep; tests/test_sweep_scope.py checks which of these run it."""
    flags = _workflow_flags(tmp_path, {path: "changed\n"})
    want_slow = "true" if (
        path.startswith(("baselines/", "verify/", "suite/"))
        or path in ("tests/test_verifier.py", "tests/test_family_baselines.py", "conftest.py")
    ) else "false"
    assert flags == {
        "data_only": "false",
        "metadata_only": "false",
        "trusted_changed": "true" if S.is_critical(path) else "false",
        "slow_baselines": want_slow,
    }


def test_a_submission_alone_is_data_only_in_the_workflow(tmp_path):
    assert _workflow_flags(tmp_path, _entry("alice-1")) == {
        "data_only": "true",
        "metadata_only": "false",
        "trusted_changed": "false",
        "slow_baselines": "false",
    }


def test_confirmed_tags_alone_is_metadata_only_in_the_workflow(tmp_path):
    assert _workflow_flags(tmp_path, {"site/confirmed_tags.json": "{}\n"}) == {
        "data_only": "false",
        "metadata_only": "true",
        "trusted_changed": "false",
        "slow_baselines": "false",
    }


def test_trusted_changed_prints_the_tier(tmp_path, capsys):
    root, base = _repo(tmp_path, BASE, {"site/build.py": "x\n"})
    assert S.main(["--root", root, "--base", base, "--trusted-changed"]) == 0
    assert capsys.readouterr().out == "true\n"
    (tmp_path / "again").mkdir()
    root, base = _repo(tmp_path / "again", BASE, {"README.md": "# s\n"})
    assert S.main(["--root", root, "--base", base, "--trusted-changed"]) == 0
    assert capsys.readouterr().out == "false\n"


def test_an_entry_whose_artifact_is_given_by_hash_holds_its_envelope_alone(tmp_path):
    """"blob": true (layout.blob_artifact): submission.json alone; the verifier checks suite/blobs.json pins it."""
    blob_env = '{"artifact": {"kind": "synthesis-circuit", "path": "circuit.txt", "sha256": "%s", "blob": true}}\n' % (
        "a" * 64)
    for n in "123":
        (tmp_path / n).mkdir()
    assert _check(tmp_path / "1", {"submissions/new/submission.json": blob_env}) == 0
    assert _check(tmp_path / "2", {"submissions/new/submission.json": blob_env,
                                   "submissions/new/circuit.txt": CIRCUIT}) == 1
    assert _check(tmp_path / "3", {"submissions/new/submission.json": ENV}) == 1
