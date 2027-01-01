"""provenance.references: its shape in the envelope schema, refs.bib keys checked for new entries, and its links.

The entry page's rendering is tested in test_site_presentation.py; the `new` command's --reference and --note-file
options, and the missing-note warnings, here.
"""

import copy
import json
import pathlib
import subprocess
import sys

import pytest

import check_authorship
import envelope_schema as E
import references as R
from test_cli import gates, sandbox  # noqa: F401  fixtures
from test_verifier import SMOKE

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))
import synth  # noqa: E402

ENV = {"schema_version": "0.1.0", "challenge_id": "ft.block-synthesis", "challenge_version": "0.1.0-draft",
       "track_id": "t", "task_ids": ["x@0.1.0-draft"], "submission_id": "s", "authors": ["@a"],
       "artifact": {"kind": "synthesis-circuit", "path": "circuit.txt", "sha256": "a" * 64},
       "provenance": {"source_repository": "r", "source_revision": "v"},
       "training_regime": "general"}
GOOD = ["arXiv:2209.03478", "arXiv:2209.03478v2", "arXiv:quant-ph/0505030", "arXiv:math.DG/0211159",
        "doi:10.1073/pnas.1801723115", "doi:10.26421/QIC6.1-6", "childs2018toward"]
BAD = ["arxiv:2209.03478", "arXiv:2209.034", "arXiv:", "doi:10.1/x", "doi:10.1073/a b", "doi:10.1073/<x>",
       "https://arxiv.org/abs/2209.03478", "10.1073/pnas.1801723115", "2209.03478", "", "key with space",
       "a" * 65, "childs2018toward\n"]


def _with(refs):
    env = copy.deepcopy(ENV)
    env["provenance"]["references"] = refs
    return env


def test_an_envelope_without_references_still_passes_and_every_merged_entry_stays_valid():
    # The field is optional, so an envelope without it passes. A merged entry may use it: if it does, its
    # list must have the schema's shape and pass the check that new entries get (known refs.bib keys, no
    # repeats, at most 32 items).
    assert E.errors(ENV, E.load()) == []
    schema, keys = E.load(), R.bib_keys()
    for p in sorted((ROOT / "submissions").glob("*/submission.json")):
        env = json.loads(p.read_text())
        refs = env.get("provenance", {}).get("references")
        if refs is None:
            continue
        assert [m for m in E.errors(env, schema) if "references" in m] == [], p
        assert R.problem(refs, keys) is None, (p, R.problem(refs, keys))


@pytest.mark.parametrize("ref", GOOD)
def test_the_schema_and_the_check_accept_arxiv_ids_dois_and_keys(ref):
    assert E.errors(_with([ref]), E.load()) == []
    assert R.problem([ref], R.bib_keys()) is None


@pytest.mark.parametrize("ref", BAD)
def test_a_malformed_item_is_refused(ref):
    assert R.kind(ref) is None
    assert R.problem([ref], R.bib_keys()) is not None
    if not ref.endswith("\n"):  # the schema's $ lets a final newline through; the check does not
        assert any("$.provenance.references[0] does not match" in m for m in E.errors(_with([ref]), E.load()))


@pytest.mark.parametrize("refs, needle", [
    ([], "$.provenance.references needs at least 1"),
    ("arXiv:2209.03478", "$.provenance.references must be of type array"),
    ([5], "$.provenance.references[0] must be of type string"),
])
def test_the_schema_refuses_a_value_that_is_not_a_list_of_strings(refs, needle):
    assert any(needle in m for m in E.errors(_with(refs), E.load()))
    assert R.problem(refs, set()) is not None


def test_the_check_refuses_an_unknown_key_a_repeat_and_too_many_items():
    keys = R.bib_keys()
    assert "childs2018toward" in keys and len(keys) > 10
    assert "not a key of refs.bib" in R.problem(["arXiv:2209.03478", "nosuchkey2099"], keys)
    assert "twice" in R.problem(["arXiv:2209.03478", "childs2018toward", "arXiv:2209.03478"], keys)
    assert "at most" in R.problem([f"arXiv:2209.{n:05d}" for n in range(R.MAX_ITEMS + 1)], keys)


def test_hrefs():
    assert R.href("arXiv:quant-ph/0505030v1") == "https://arxiv.org/abs/quant-ph/0505030v1"
    assert R.href("doi:10.26421/QIC6.1-6") == "https://doi.org/10.26421/QIC6.1-6"
    assert R.href("childs2018toward", "../") == "../references.html#childs2018toward"
    with pytest.raises(ValueError):
        R.href("javascript:alert(1)")


def test_check_authorship_refuses_an_unknown_refs_bib_key_in_an_added_entry(tmp_path):
    (tmp_path / "refs.bib").write_text("@article{known2020,\n  title = {T},\n}\n")
    sub = tmp_path / "submissions" / "e"
    sub.mkdir(parents=True)
    env = _with(["known2020", "arXiv:2209.03478"])
    env["authors"] = ["@bob"]
    (sub / "submission.json").write_text(json.dumps(env))
    ok, why = check_authorship.check_submission(str(sub), "bob", set(), root=str(tmp_path))
    assert why is None and ok
    env["provenance"]["references"] = ["known2020", "childs2018toward"]
    (sub / "submission.json").write_text(json.dumps(env))
    ok, why = check_authorship.check_submission(str(sub), "bob", set(), root=str(tmp_path))
    assert ok is None and "'childs2018toward' is not a key of refs.bib" in why
    assert check_authorship.main(["--author", "bob", "--root", str(tmp_path), str(sub)]) == 1


# ---- cli/synth.py new: --reference, --note-file and the missing-note warning ----

def _new(sid, gates, *extra):  # noqa: F811
    return synth.main(["new", SMOKE, sid, "--gates", str(gates), "--author", "a", "--method", "m",
                       "--tag", "trotter-product", "--training-regime", "general", *extra])


def test_new_writes_references_and_refuses_an_unknown_key(sandbox, gates, capsys):  # noqa: F811
    assert _new("with-refs", gates, "--reference", "arXiv:2209.03478", "--reference", "childs2018toward") == 0
    env = json.loads((sandbox / "submissions" / "with-refs" / "submission.json").read_text())
    assert env["provenance"]["references"] == ["arXiv:2209.03478", "childs2018toward"]
    assert _new("no-refs", gates) == 0
    assert "references" not in json.loads((sandbox / "submissions" / "no-refs" / "submission.json").read_text())[
        "provenance"]
    capsys.readouterr()
    assert _new("bad-ref", gates, "--reference", "nosuchkey2099") == 1
    assert "'nosuchkey2099' is not a key of refs.bib" in capsys.readouterr().out
    assert not (sandbox / "submissions" / "bad-ref").exists()


def test_new_warns_about_a_missing_note_and_copies_one_given(sandbox, gates, tmp_path, capsys):  # noqa: F811
    assert _new("no-note", gates) == 0
    out, err = capsys.readouterr()
    assert "passed" in out and "warning: no notes/no-note.md" in err and "--note-file" in err
    assert _new("no-note-json", gates, "--json") == 0
    assert json.loads(capsys.readouterr().out)["warnings"] == [synth.missing_note_warning("no-note-json")]

    note = tmp_path / "write-up.md"
    note.write_text("# How\n\nFourth-order Suzuki.\n", encoding="utf-8")
    assert _new("with-note", gates, "--note-file", str(note)) == 0
    assert "warning" not in capsys.readouterr().err
    assert (sandbox / "notes" / "with-note.md").read_text() == note.read_text()

    # A note already in notes/<id>.md is enough; --note-file never overwrites it.
    (sandbox / "notes" / "has-note.md").write_text("mine\n")
    assert _new("has-note", gates) == 0
    assert "warning" not in capsys.readouterr().err
    (sandbox / "notes" / "has-note-2.md").write_text("mine\n")
    with pytest.raises(SystemExit, match="already exists"):
        _new("has-note-2", gates, "--note-file", str(note))

    # A dry run writes no note; an empty, oversized or non-UTF-8 note is refused before anything is written.
    assert _new("dry-note", gates, "--note-file", str(note), "--dry-run") == 0
    assert not (sandbox / "notes" / "dry-note.md").exists()
    for name, data in (("empty.md", b" \n"), ("big.md", b"x" * (32 * 1024 + 1)), ("latin.md", b"caf\xe9\n")):
        (tmp_path / name).write_bytes(data)
        with pytest.raises(SystemExit):
            _new("bad-note", gates, "--note-file", str(tmp_path / name))
        assert not (sandbox / "submissions" / "bad-note").exists()


def test_preflight_lists_added_entries_without_a_note_as_warnings(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.org")
    git("config", "user.name", "t")
    (tmp_path / "README").write_text("x\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    for sid, env in (("plain", {}), ("noted", {}), ("base-line", {"baseline": True})):
        (tmp_path / "submissions" / sid).mkdir(parents=True)
        (tmp_path / "submissions" / sid / "submission.json").write_text(json.dumps(env))
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "noted.md").write_text("n\n")
    git("checkout", "-q", "-b", "entry")
    git("add", ".")
    git("commit", "-q", "-m", "entries")
    assert synth.missing_notes(tmp_path, "main") == [synth.missing_note_warning("plain")]
    assert synth.missing_notes(tmp_path, "no-such-ref") == []
