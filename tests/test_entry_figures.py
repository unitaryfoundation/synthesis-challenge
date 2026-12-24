"""cli/entry_figures.py: the stored figures are the checked ones, and are never served for changed files."""

import json
import shutil
import sys

import pytest
import verify

sys.path.insert(0, str(verify.ROOT / "cli"))
import entry_figures  # noqa: E402

SUBMISSIONS = verify.ROOT / "submissions"
TASK_ENTRY = "baseline-h2-4q-commuting-groups"
FAMILY = "lattice-evolution.hubbard-chain-t0.97-eps1e-3"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(entry_figures, "STORE", tmp_path / "build" / "entry-figures.json")
    return entry_figures.STORE


@pytest.fixture
def entry(tmp_path):
    return shutil.copytree(SUBMISSIONS / TASK_ENTRY, tmp_path / TASK_ENTRY)


@pytest.fixture
def checks(monkeypatch):
    """The ids that were checked rather than read from the store."""
    seen, real = [], entry_figures.structural_entry
    monkeypatch.setattr(entry_figures, "structural_entry", lambda d, *a: (seen.append(d.name), real(d, *a))[1])
    return seen


def test_a_second_run_reuses_the_same_figures(store, entry, checks):
    first = entry_figures.figures([entry], verify.load_suite())
    assert first[TASK_ENTRY]["resources"] == json.loads(json.dumps(first[TASK_ENTRY]["resources"]))
    assert entry_figures.figures([entry], verify.load_suite()) == first
    assert checks == [TASK_ENTRY]


def test_a_changed_file_is_checked_again_and_a_broken_one_drops_out(store, entry, checks):
    suite = verify.load_suite()
    entry_figures.figures([entry], suite)
    circuit = entry / "circuit.txt"
    circuit.write_text(circuit.read_text() + "0 T\n")
    assert entry_figures.figures([entry], suite) == {}
    assert entry_figures.figures([entry], suite) == {}  # the refusal is remembered too
    (entry / "extra.txt").write_text("x")
    entry_figures.figures([entry], suite)
    assert checks == [TASK_ENTRY] * 3


def test_a_changed_suite_or_task_is_checked_again(store, entry, checks, monkeypatch):
    suite, real = verify.load_suite(), verify.load_task
    entry_figures.figures([entry], suite)
    unlisted = entry_figures.figures([entry], {**suite, "baselines": []})
    assert unlisted.get(TASK_ENTRY, {}).get("baseline") is not True
    monkeypatch.setattr(verify, "load_task", lambda tid: ({**real(tid)[0], "max_gates": 1}, None))
    assert entry_figures.figures([entry], suite) == {}
    assert len(checks) == 3


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"cut off'])
def test_an_unreadable_store_is_ignored_and_replaced(store, entry, content):
    store.parent.mkdir()
    store.write_text(content)
    assert TASK_ENTRY in entry_figures.figures([entry], verify.load_suite())
    assert len(json.loads(store.read_text())) == 1


def test_a_store_that_cannot_be_written_changes_nothing(store, entry):
    store.parent.write_text("a file where the folder should be")
    assert TASK_ENTRY in entry_figures.figures([entry], verify.load_suite())


def test_an_entry_holding_a_symlink_is_never_stored(store, entry):
    (entry / "link").symlink_to(entry / "circuit.txt")
    entry_figures.figures([entry], verify.load_suite())
    assert not store.exists()


def test_entries_for_another_target_are_left_unread(store, checks):
    dirs = [SUBMISSIONS / TASK_ENTRY, next(d for d in sorted(SUBMISSIONS.iterdir())
                                           if entry_figures.declared_target(d) == FAMILY)]
    assert entry_figures.figures(dirs, verify.load_suite(), only={"another"}) == {}
    assert checks == []
    assert [entry_figures.declared_target(d) for d in dirs] == [verify.parse_circuit_text(
        (dirs[0] / "circuit.txt").read_bytes())["task_id"], FAMILY]


def test_parallel_and_serial_checks_agree(store, entry, monkeypatch):
    suite = verify.load_suite()
    tasks = {t["id"]: verify.load_task(t["id"])[0] for t in suite["tasks"]}
    serial = entry_figures._check([entry], suite, tasks)
    monkeypatch.setattr(entry_figures, "PARALLEL_FROM", 1)
    monkeypatch.setattr(entry_figures.os, "cpu_count", lambda: 2)
    assert entry_figures._check([entry] * 3, suite, tasks) == serial * 3
