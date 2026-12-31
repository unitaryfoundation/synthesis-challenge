"""The synth CLI: it writes a submission the verifier and the format check accept, and refuses bad ids."""

import json
import math
import os
import pathlib
import subprocess
import sys

import pytest

import baselines
import frontier
import verify
from test_verifier import SMOKE

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))
import synth  # noqa: E402


@pytest.fixture
def gates(tmp_path):
    task, _ = verify.load_task(SMOKE)
    c = baselines.build_trotter_circuit(task, baselines.GridSynth(), steps=12, precision=1e-5,
                                        variant="trotter2-gridsynth", submission_id="x")
    p = tmp_path / "gates.json"
    p.write_text(json.dumps(c["gates"]))
    return p


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    (tmp_path / "submissions").mkdir()
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    return tmp_path


def test_new_writes_a_valid_canonical_submission(sandbox, gates, capsys):
    rc = synth.main(["new", SMOKE, "cli-entry", "--gates", str(gates), "--author", "someone", "--method", "trial", "--training-regime", "general",
                     "--tag", "trotter-product", "--agent-model", "Claude Opus 5.5", "--agent-harness", "a tool"])
    assert rc == 0 and "passed" in capsys.readouterr().out
    d = sandbox / "submissions" / "cli-entry"
    env = json.loads((d / "submission.json").read_text())
    assert (d / "submission.json").read_text() == json.dumps(env, indent=1, ensure_ascii=False) + "\n"
    assert env["authors"] == ["@someone"] and env["provenance"]["agent_model"] == "Claude Opus 5.5"
    assert verify.verify_submission_dir(d)["passed"]


def test_training_regime_is_required_by_new_and_warned_about_by_verify(sandbox, gates, monkeypatch, capsys):
    argv = ["new", SMOKE, "no-regime", "--gates", str(gates), "--author", "a", "--method", "m", "--tag", "trotter-product"]
    with pytest.raises(SystemExit):
        synth.main(argv)
    assert "--training-regime" in capsys.readouterr().err
    assert synth.main([*argv, "--training-regime", "general"]) == 0
    capsys.readouterr()
    assert synth.main(["verify", "no-regime", "--json"]) == 0
    out, err = capsys.readouterr()
    assert "warning" not in err and json.loads(out)["warnings"] == []
    p = sandbox / "submissions" / "no-regime" / "submission.json"
    env = json.loads(p.read_text())
    del env["training_regime"]
    p.write_text(json.dumps(env, indent=1) + "\n")
    assert synth.main(["verify", "no-regime", "--json"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out)["passed"] and "does not declare training_regime" in err
    assert [w for w in json.loads(out)["warnings"] if "training_regime" in w] and "warning" not in out.split("{")[0]
    # An entry that fails has a bigger problem, so only its reason is reported.
    real = verify.verify_submission_dir
    monkeypatch.setattr(verify, "verify_submission_dir",
                        lambda d, **kw: {**real(d, **kw), "passed": False, "reason": "no"})
    assert synth.main(["verify", "no-regime", "--json"]) == 1
    out, err = capsys.readouterr()
    assert json.loads(out)["warnings"] == [] and "training_regime" not in err


def test_a_baseline_gets_no_training_regime_warning(capsys):
    sid = "baseline-h2-4q-commuting-groups"
    assert "training_regime" not in json.loads((ROOT / "submissions" / sid / "submission.json").read_text())
    assert synth.main(["verify", sid, "--json"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out)["warnings"] == [] and "training_regime" not in err


def test_new_rejects_bad_attribution_or_failing_circuit_without_writing(sandbox, tmp_path, gates, capsys):
    rc = synth.main(["new", SMOKE, "bad-model", "--gates", str(gates), "--author", "someone", "--method", "trial", "--training-regime", "general",
                     "--tag", "trotter-product", "--agent-model", "a model"])
    assert rc == 1 and "version" in capsys.readouterr().out
    assert not (sandbox / "submissions" / "bad-model").exists()

    empty = tmp_path / "empty.json"
    empty.write_text("[]")
    rc = synth.main(["new", SMOKE, "bad-circuit", "--gates", str(empty), "--author", "someone", "--method", "trial", "--training-regime", "general",
                     "--tag", "trotter-product"])
    assert rc == 1 and "FAILED:" in capsys.readouterr().out
    assert not (sandbox / "submissions" / "bad-circuit").exists()


def test_new_refuses_baseline_ids_existing_entries_and_bad_ids(sandbox, gates):
    base = verify.load_suite()["baselines"][0]
    for sid in (base, "Bad_Id"):
        with pytest.raises(SystemExit):
            synth.main(["new", SMOKE, sid, "--gates", str(gates), "--author", "a", "--method", "m", "--training-regime", "general"])
    (sandbox / "submissions" / "taken").mkdir()
    with pytest.raises(SystemExit):
        synth.main(["new", SMOKE, "taken", "--gates", str(gates), "--author", "a", "--method", "m", "--training-regime", "general"])


def test_preflight_refuses_uncommitted_submissions(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q", "-b", "main"], check=True)
    (tmp_path / "submissions" / "uncommitted").mkdir(parents=True)
    (tmp_path / "submissions" / "uncommitted" / "circuit.txt").write_text("x\n")
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    rc = synth.main(["preflight", "--offline"])
    out = capsys.readouterr().out
    assert rc == 1 and "uncommitted or untracked" in out


def test_preflight_runs_the_checks_ci_runs():
    import run_pr_checks
    names = [n for n, _, _ in run_pr_checks.plan(type("A", (), {"root": ".", "base": "origin/main", "author": "a",
                                                                "pr_number": 0, "repo": "r", "body_file": "b"})())]
    assert {"submission scope", "submission format", "validator integrity"} <= set(names)


def test_pre_push_hook_runs_the_offline_preflight():
    hook = (ROOT / ".githooks" / "pre-push").read_text()
    assert "cli/synth.py preflight --offline" in hook
    assert subprocess.run(["sh", "-n", str(ROOT / ".githooks" / "pre-push")]).returncode == 0


def test_pre_commit_hook_syntax_and_executable():
    import os
    hook = ROOT / ".githooks" / "pre-commit"
    assert "verify/check_pre_commit.py" in hook.read_text()
    assert os.access(hook, os.X_OK)
    assert subprocess.run(["sh", "-n", str(hook)]).returncode == 0


def test_pre_commit_passes_and_fails_commits(tmp_path):
    import check_pre_commit

    def git(*a, check=True):
        return subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.org", *a],
            check=check, capture_output=True, text=True,
        )

    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "init")
    good_circuit = verify.dumps_circuit(SMOKE, 4, [["H", 0], ["CNOT", 0, 1], ["T", 1]])
    good_env = json.dumps({"submission_id": "a", "authors": ["@alice"]}, indent=1, ensure_ascii=False) + "\n"

    # Non-submission file passes immediately.
    (tmp_path / "README.md").write_text("hi\n")
    git("add", "README.md")
    assert check_pre_commit.main(["--root", str(tmp_path)]) == 0
    git("commit", "-q", "-m", "docs")

    # Passing submission commit.
    sub = tmp_path / "submissions" / "entry-ok"
    sub.mkdir(parents=True)
    (sub / "circuit.txt").write_text(good_circuit)
    (sub / "submission.json").write_text(good_env)
    git("add", "submissions/entry-ok")
    assert check_pre_commit.main(["--root", str(tmp_path)]) == 0
    git("commit", "-q", "-m", "good sub")

    # Non-canonical submission.json fails with format pointer.
    sub2 = tmp_path / "submissions" / "entry-bad-json"
    sub2.mkdir(parents=True)
    (sub2 / "circuit.txt").write_text(good_circuit)
    (sub2 / "submission.json").write_text('{"submission_id":"x"}\n')
    git("add", "submissions/entry-bad-json")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "verify" / "check_pre_commit.py"), "--root", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 1 and "python cli/synth.py format" in proc.stdout

    # Malformed circuit.txt fails.
    (sub2 / "submission.json").write_text(good_env)
    (sub2 / "circuit.txt").write_text("synthesis-circuit 2\ntask bad\nqubits 2\nBADGATE 0\n")
    git("add", "submissions/entry-bad-json")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "verify" / "check_pre_commit.py"), "--root", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 1 and "circuit.txt" in proc.stdout

    # Staging two submission directories in one commit fails.
    (sub2 / "circuit.txt").write_text(good_circuit)
    sub3 = tmp_path / "submissions" / "entry-second"
    sub3.mkdir(parents=True)
    (sub3 / "circuit.txt").write_text(good_circuit)
    (sub3 / "submission.json").write_text(good_env)
    git("add", "submissions/entry-bad-json", "submissions/entry-second")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "verify" / "check_pre_commit.py"), "--root", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 1 and "more than one submission directory" in proc.stdout


def test_tasks_and_frontier_commands(capsys):
    assert synth.main(["tasks", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["tasks"]) == len(verify.load_suite()["tasks"])
    smoke_row = next(r for r in data["tasks"] if r["task_id"] == SMOKE)
    assert smoke_row["entries"] >= 1 and smoke_row["best_t_count"] > 0

    assert synth.main(["frontier", SMOKE, "--json"]) == 0
    fr = json.loads(capsys.readouterr().out)
    assert fr["task_id"] == SMOKE and fr["frontier"] and "0" in fr["cells"]


def test_qasm_import_valid_and_invalid(tmp_path, capsys):
    import qasm_import

    qasm = """
    // Clifford+T Bell + phase example
    OPENQASM 2.0;
    include "qelib1.inc";
    qreg q[2];
    qreg anc[1];
    creg c[2];
    h q[0];
    cx q[0], q[1];
    t q[1];
    tdg anc[0];
    s q[0];
    sdg q[1];
    cz q[0], anc[0];
    barrier q, anc;
    x q;
    """
    n_q, gates = qasm_import.parse_qasm2(qasm)
    assert n_q == 3
    assert gates == [
        ["H", 0], ["CNOT", 0, 1], ["T", 1], ["Tdg", 2],
        ["S", 0], ["Sdg", 1], ["CZ", 0, 2], ["X", 0], ["X", 1],
    ]

    qpath = tmp_path / "circ.qasm"
    qpath.write_text(qasm)
    out_json = tmp_path / "gates.json"
    assert synth.main(["import-qasm", str(qpath), "--out", str(out_json)]) == 0
    assert json.loads(out_json.read_text()) == gates

    for bad in (
        "OPENQASM 2.0;\nqreg q[1];\nrz(0.5) q[0];\n",
        "OPENQASM 2.0;\nqreg q[2];\nmeasure q[0] -> c[0];\n",
        "OPENQASM 2.0;\nqreg q[3];\nccx q[0], q[1], q[2];\n",
        "OPENQASM 2.0;\nqreg q[2];\ncx q[0], q[0];\n",
    ):
        with pytest.raises(ValueError):
            qasm_import.parse_qasm2(bad)


def test_new_dry_run_json_training_regime_and_qasm(sandbox, tmp_path, gates, capsys):
    # --dry-run + --json + --training-regime verifies and compares without writing.
    rc = synth.main([
        "new", SMOKE, "dry-entry", "--gates", str(gates), "--author", "@alice",
        "--method", "trial", "--tag", "trotter-product",
        "--training-regime", "general", "--dry-run", "--json",
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True and out["written"] is False and out["dry_run"] is True
    assert out["frontier"]["board_advancing"] is True
    assert not (sandbox / "submissions" / "dry-entry").exists()

    # Write via --qasm with --training-regime.
    gate_list = json.loads(gates.read_text())
    qasm_lines = ["OPENQASM 2.0;", 'include "qelib1.inc";', "qreg q[4];"]
    op_map = {"H": "h", "S": "s", "Sdg": "sdg", "X": "x", "Y": "y", "Z": "z",
              "T": "t", "Tdg": "tdg", "CNOT": "cx", "CZ": "cz"}
    for g in gate_list:
        if len(g) == 2:
            qasm_lines.append(f"{op_map[g[0]]} q[{g[1]}];")
        else:
            qasm_lines.append(f"{op_map[g[0]]} q[{g[1]}], q[{g[2]}];")
    qasm_file = tmp_path / "smoke.qasm"
    qasm_file.write_text("\n".join(qasm_lines) + "\n")

    rc = synth.main([
        "new", SMOKE, "qasm-entry", "--qasm", str(qasm_file), "--author", "@alice",
        "--method", "from qasm", "--tag", "trotter-product",
        "--training-regime", "instance_specific",
    ])
    assert rc == 0
    text = capsys.readouterr().out
    assert "passed:" in text and "frontier:" in text
    env = json.loads((sandbox / "submissions" / "qasm-entry" / "submission.json").read_text())
    assert env["training_regime"] == "instance_specific"

    # A byte-identical second entry is flagged as a duplicate, not a co-record.
    rc = synth.main([
        "new", SMOKE, "qasm-tie", "--qasm", str(qasm_file), "--author", "@alice",
        "--method", "tie", "--training-regime", "general", "--tag", "trotter-product", "--dry-run", "--json",
    ])
    assert rc == 0
    tie_out = json.loads(capsys.readouterr().out)
    assert tie_out["frontier"]["status"] == "duplicate"
    assert "qasm-entry" in tie_out["frontier"]["ties"]


def test_starter_example_trotter_runs_end_to_end(tmp_path):
    out_gates = tmp_path / "h2_gates.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "starter" / "example_trotter.py"),
         "--steps", "12", "--precision", "1e-5", "--out", str(out_gates)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Passed:    yes" in proc.stdout and "Frontier:" in proc.stdout
    assert out_gates.is_file() and len(json.loads(out_gates.read_text())) > 0



def _git_in(root):
    def git(*a):
        return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", *a],
                              check=True, capture_output=True, text=True)
    return git


def test_frontier_counts_only_committed_entries_that_pass_structural_checks(tmp_path, gates, monkeypatch):
    import shutil
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    (tmp_path / "submissions").mkdir()
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    assert synth.main(["new", SMOKE, "real-entry", "--gates", str(gates), "--author", "a", "--method", "m", "--training-regime", "general"]) == 0
    git("add", "-A")
    git("commit", "-q", "-m", "real")
    # A gate-free circuit with a bogus envelope, committed, and a valid-looking copy left untracked.
    bogus = tmp_path / "submissions" / "bogus"
    bogus.mkdir()
    (bogus / "circuit.txt").write_text(verify.dumps_circuit(SMOKE, 4, []))
    (bogus / "submission.json").write_text("{}\n")
    git("add", "-A")
    git("commit", "-q", "-m", "bogus")
    shutil.copytree(tmp_path / "submissions" / "real-entry", tmp_path / "submissions" / "untracked-copy")
    ids = [e["submission_id"] for e in synth._scan_task_entries(tmp_path, SMOKE)[SMOKE]]
    assert ids == ["real-entry"]


def test_new_flags_duplicates_and_dry_run_refuses_existing_ids(sandbox, gates, capsys):
    assert synth.main(["new", SMOKE, "first", "--gates", str(gates), "--author", "a", "--method", "m", "--training-regime", "general"]) == 0
    capsys.readouterr()
    rc = synth.main(["new", SMOKE, "second", "--gates", str(gates), "--author", "a", "--method", "m", "--training-regime", "general",
                     "--dry-run", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["frontier"]["status"] == "duplicate" and out["frontier"]["ties"] == ["first"]
    assert "authoritative" in out["frontier"]["note"]
    with pytest.raises(SystemExit):
        synth.main(["new", SMOKE, "first", "--gates", str(gates), "--author", "a", "--method", "m", "--training-regime", "general", "--dry-run"])


def test_new_reports_unreadable_input_without_a_traceback(sandbox, tmp_path):
    with pytest.raises(SystemExit) as e:
        synth.main(["new", SMOKE, "x", "--qasm", str(tmp_path / "missing.qasm"), "--author", "a", "--method", "m", "--training-regime", "general"])
    assert "cannot read" in str(e.value)


def test_pre_commit_refuses_edits_and_deletions_of_base_entries_but_not_merges(tmp_path):
    import check_pre_commit
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    sub = tmp_path / "submissions" / "on-main"
    sub.mkdir(parents=True)
    circuit = verify.dumps_circuit(SMOKE, 4, [["H", 0], ["CNOT", 0, 1], ["T", 1]])
    env = json.dumps({"submission_id": "on-main"}, indent=1) + "\n"
    (sub / "circuit.txt").write_text(circuit)
    (sub / "submission.json").write_text(env)
    git("add", "-A")
    git("commit", "-q", "-m", "entry")
    args = ["--root", str(tmp_path), "--base", "main"]

    git("rm", "-q", "submissions/on-main/circuit.txt")
    assert check_pre_commit.main(args) == 1
    git("reset", "-q", "--hard")

    (sub / "circuit.txt").write_text(verify.dumps_circuit(SMOKE, 4, [["T", 1]]))
    git("add", "-A")
    assert check_pre_commit.main(args) == 1
    git("reset", "-q", "--hard")

    # A merge that brings in other entries is not this hook's business.
    git("checkout", "-q", "-b", "mine")
    mine = tmp_path / "submissions" / "mine"
    mine.mkdir()
    (mine / "circuit.txt").write_text(circuit)
    (mine / "submission.json").write_text(env)
    git("add", "-A")
    git("commit", "-q", "-m", "mine")
    git("checkout", "-q", "main")
    other = tmp_path / "submissions" / "other"
    other.mkdir()
    (other / "circuit.txt").write_text(circuit)
    (other / "submission.json").write_text(env)
    git("add", "-A")
    git("commit", "-q", "-m", "other")
    git("checkout", "-q", "mine")
    git("merge", "-q", "--no-commit", "--no-ff", "main")
    assert check_pre_commit.main(["--root", str(tmp_path), "--base", "origin/main"]) == 0


def test_pre_commit_grammar_agrees_with_the_verifier_on_baselines_and_mutations():
    import check_pre_commit
    # One circuit of each family baseline is enough: its members differ in their gates, not their grammar.
    for sid in verify.load_suite()["baselines"]:
        if verify.layout.blob_artifact((ROOT / "submissions" / sid / "submission.json").read_bytes()) is not None:
            continue  # its artifact is given by hash and never committed (FeMoco)
        path = min((ROOT / "submissions" / sid).glob("circuit*.txt"))
        raw = path.read_bytes()
        assert check_pre_commit.check_circuit_bytes(raw) is None, sid
        lines = raw.split(b"\n")
        mutations = [raw + b"\n", raw.rstrip(b"\n"), raw.replace(b"\n", b"\r\n", 1),
                     b"\n".join(lines[:2] + [b"qubits 01"] + lines[3:]),
                     b"\n".join(lines[:3] + [b"0 HH", b"0 H"] + lines[3:])]
        for m in mutations:
            try:
                verify.parse_circuit_text(m)
                ok = True
            except ValueError:
                ok = False
            assert (check_pre_commit.check_circuit_bytes(m) is None) == ok, (sid, m[:60])


def test_default_upstream_remote_and_base_ref_layouts(tmp_path):
    # Direct clone: origin points to the challenge repo (HTTPS or SSH).
    direct = tmp_path / "direct"
    direct.mkdir()
    git_d = _git_in(direct)
    git_d("init", "-q", "-b", "main")
    git_d("remote", "add", "origin", "https://github.com/unitaryfoundation/synthesis-challenge.git")
    assert synth.default_upstream_remote(direct) == "origin"
    assert synth.default_base_ref(direct) == "origin/main"

    # Fork clone: origin points to contributor fork, upstream points to challenge repo.
    fork = tmp_path / "fork"
    fork.mkdir()
    git_f = _git_in(fork)
    git_f("init", "-q", "-b", "main")
    git_f("remote", "add", "origin", "git@github.com:alice/synthesis-challenge.git")
    assert synth.default_upstream_remote(fork) == "origin"  # fallback when no upstream remote exists
    git_f("remote", "add", "upstream", "git@github.com:unitaryfoundation/synthesis-challenge.git")
    assert synth.default_upstream_remote(fork) == "upstream"
    assert synth.default_base_ref(fork) == "upstream/main"

    # Custom remote name pointing to the challenge repo.
    custom = tmp_path / "custom"
    custom.mkdir()
    git_c = _git_in(custom)
    git_c("init", "-q", "-b", "main")
    git_c("remote", "add", "origin", "https://github.com/alice/synthesis-challenge")
    git_c("remote", "add", "uf", "https://github.com/unitaryfoundation/synthesis-challenge")
    assert synth.default_upstream_remote(custom) == "uf"
    assert synth.default_base_ref(custom) == "uf/main"


def test_format_and_preflight_use_detected_base_and_honor_override(tmp_path, monkeypatch):
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    git("remote", "add", "origin", "https://github.com/alice/synthesis-challenge.git")
    git("remote", "add", "upstream", "https://github.com/unitaryfoundation/synthesis-challenge.git")
    monkeypatch.setattr(synth, "ROOT", tmp_path)

    seen_cmds = []

    class _FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, *a, **kw):
        if cmd[:2] == ["git", "-C"]:
            return orig_run(cmd, *a, **kw)
        seen_cmds.append(cmd)
        return _FakeProc()

    orig_run = subprocess.run
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert synth.main(["format"]) == 0
    assert "--base" in seen_cmds[-1] and seen_cmds[-1][seen_cmds[-1].index("--base") + 1] == "upstream/main"

    assert synth.main(["format", "--base", "custom/main"]) == 0
    assert seen_cmds[-1][seen_cmds[-1].index("--base") + 1] == "custom/main"

    seen_cmds.clear()
    assert synth.main(["preflight", "--offline"]) == 0
    assert seen_cmds and all(cmd[cmd.index("--base") + 1] == "upstream/main" for cmd in seen_cmds if "--base" in cmd)

    seen_cmds.clear()
    assert synth.main(["preflight", "--offline", "--base", "origin/main"]) == 0
    assert seen_cmds and all(cmd[cmd.index("--base") + 1] == "origin/main" for cmd in seen_cmds if "--base" in cmd)


def test_starter_example_trotter_supports_controlled_tasks(tmp_path):
    out_gates = tmp_path / "hubbard_ctrl_gates.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "starter" / "example_trotter.py"),
         "--task", "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3",
         "--steps", "8", "--precision", "1e-6", "--out", str(out_gates)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Passed:    yes" in proc.stdout and "Frontier:" in proc.stdout
    gates = json.loads(out_gates.read_text())
    assert len(gates) > 0 and any(0 in g[1:] for g in gates)

def test_trailing_slash_remote_url_matches_the_repo():
    assert synth._remote_matches_repo("https://github.com/unitaryfoundation/synthesis-challenge/", synth.REPO)
    assert synth._remote_matches_repo("https://github.com/unitaryfoundation/synthesis-challenge.git/", synth.REPO)


def test_unfetched_upstream_falls_back_to_origin_main_with_a_note(tmp_path, capsys):
    # A fork clone that has just run `git remote add upstream`: upstream/main does not exist yet.
    # The offline pre-push hook must not fail every push on the missing ref.
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "base")
    git("remote", "add", "origin", "https://github.com/alice/synthesis-challenge.git")
    git("remote", "add", "upstream", "https://github.com/unitaryfoundation/synthesis-challenge.git")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    assert synth.default_base_ref(tmp_path) == "origin/main"
    err = capsys.readouterr().err
    assert "upstream/main has not been fetched" in err and "git fetch upstream main" in err

    # Once fetched, upstream/main is used, with no note.
    git("update-ref", "refs/remotes/upstream/main", "HEAD")
    assert synth.default_base_ref(tmp_path) == "upstream/main"
    assert capsys.readouterr().err == ""


def test_make_preflight_stops_when_the_fetch_fails(tmp_path):
    # A fork clone whose upstream cannot be fetched: make must stop at the fetch, not go on to run the
    # checks against a stale base. A stub cli/synth.py names the remote and records whether preflight ran.
    import shutil
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    (tmp_path / "cli").mkdir()
    (tmp_path / "cli" / "synth.py").write_text(
        "def default_upstream_remote():\n    return 'upstream'\n"
        "if __name__ == '__main__':\n    print('PREFLIGHT RAN')\n"
    )
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    git("remote", "add", "upstream", str(tmp_path / "missing"))
    proc = subprocess.run(["make", "-s", "preflight", "AUTHOR=alice", "PY=" + sys.executable],
                          cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc.returncode != 0
    assert "PREFLIGHT RAN" not in proc.stdout

    # An explicit BASE on an unfetchable remote stops too; a local branch name is not fetched.
    proc = subprocess.run(["make", "-s", "preflight", "AUTHOR=alice", "BASE=upstream/main", "PY=" + sys.executable],
                          cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc.returncode != 0 and "PREFLIGHT RAN" not in proc.stdout
    proc = subprocess.run(["make", "-s", "preflight", "AUTHOR=alice", "BASE=feature/x", "PY=" + sys.executable],
                          cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "PREFLIGHT RAN" in proc.stdout


def test_preflight_pr_number_flag_and_auto_detection(tmp_path, monkeypatch, capsys):
    import run_pr_checks

    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    monkeypatch.setattr(synth, "ROOT", tmp_path)

    seen_pr_check_args = []
    seen_gh_calls = []
    gh_reply = {"returncode": 0, "stdout": json.dumps(
        {"number": 58, "state": "OPEN", "url": f"https://github.com/{synth.REPO}/pull/58"})}

    class _FakeProc:
        def __init__(self, rc=0, stdout=""):
            self.returncode = rc
            self.stdout = stdout
            self.stderr = ""

    orig_run = subprocess.run

    def fake_run(cmd, *a, **kw):
        if cmd[:2] == ["git", "-C"]:
            return orig_run(cmd, *a, **kw)
        if cmd[:1] == ["gh"]:
            seen_gh_calls.append(cmd)
            return _FakeProc(gh_reply["returncode"], gh_reply["stdout"])
        return _FakeProc(0, "")

    def fake_checks(argv):
        seen_pr_check_args.append(list(argv))
        return 0

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(run_pr_checks, "main", fake_checks)

    # 1. Explicit --pr-number forwards directly and skips gh auto-detection.
    assert synth.main(["preflight", "--author", "alice", "--base", "main", "--pr-number", "42"]) == 0
    assert not seen_gh_calls
    args = seen_pr_check_args[-1]
    assert args[args.index("--pr-number") + 1] == "42"

    # 2. Omitting --pr-number auto-detects an open PR via gh and prints a note.
    capsys.readouterr()
    assert synth.main(["preflight", "--author", "alice", "--base", "main"]) == 0
    assert len(seen_gh_calls) == 1
    assert "excluding open PR #58" in capsys.readouterr().out
    args = seen_pr_check_args[-1]
    assert args[args.index("--pr-number") + 1] == "58"

    # 3. Closed/merged PRs or gh errors fall back cleanly to 0.
    for reply in ({"returncode": 0, "stdout": json.dumps({"number": 58, "state": "MERGED"})},
                  {"returncode": 1, "stdout": ""},
                  {"returncode": 0, "stdout": "not-json"}):
        gh_reply.update(reply)
        capsys.readouterr()
        assert synth.main(["preflight", "--author", "alice", "--base", "main"]) == 0
        assert "excluding open PR" not in capsys.readouterr().out
        args = seen_pr_check_args[-1]
        assert args[args.index("--pr-number") + 1] == "0"

    # 4. --offline never calls gh.
    seen_gh_calls.clear()
    assert synth.main(["preflight", "--offline", "--base", "main"]) == 0
    assert not seen_gh_calls

    # 5. Negative --pr-number is rejected.
    with pytest.raises(SystemExit):
        synth.main(["preflight", "--author", "alice", "--base", "main", "--pr-number", "-1"])


def test_make_preflight_forwards_pr_number(tmp_path):
    import shutil
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    (tmp_path / "cli").mkdir()
    (tmp_path / "cli" / "synth.py").write_text(
        "import sys\n"
        "def default_upstream_remote():\n    return 'origin'\n"
        "if __name__ == '__main__':\n    print('ARGV:' + ' '.join(sys.argv[1:]))\n"
    )
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    proc = subprocess.run(["make", "-s", "preflight", "AUTHOR=alice", "BASE=main", "PR=73", "PY=" + sys.executable],
                          cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0
    assert "ARGV:preflight --author alice --base main --pr-number 73" in proc.stdout

    proc2 = subprocess.run(["make", "-s", "preflight", "AUTHOR=alice", "BASE=main", "PY=" + sys.executable],
                           cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc2.returncode == 0
    assert "--pr-number" not in proc2.stdout

    # PR from the environment (as some CI systems export) is not forwarded; only the command line counts.
    proc3 = subprocess.run(["make", "-s", "preflight", "AUTHOR=alice", "BASE=main", "PY=" + sys.executable],
                           cwd=tmp_path, capture_output=True, text=True, timeout=60, env={**os.environ, "PR": "7"})
    assert proc3.returncode == 0
    assert "--pr-number" not in proc3.stdout



def _gh_pr_view_stub(monkeypatch, reply=None, exc=None):
    """Replace subprocess.run for `gh pr view`; return the list of (cmd, kwargs) calls seen."""
    calls = []

    class _Proc:
        returncode = 0
        stderr = ""

    def fake_run(cmd, *a, **kw):
        calls.append((cmd, kw))
        if exc is not None:
            raise exc
        proc = _Proc()
        proc.stdout = json.dumps(reply)
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


def test_detect_open_pr_number_runs_gh_in_the_repo_root_with_a_timeout(tmp_path, monkeypatch):
    url = f"https://github.com/{synth.REPO}/pull/58"
    calls = _gh_pr_view_stub(monkeypatch, {"number": 58, "state": "OPEN", "url": url})
    assert synth._detect_open_pr_number(tmp_path) == 58
    (cmd, kw), = calls
    assert cmd[:3] == ["gh", "pr", "view"] and "url" in cmd[-1].split(",")
    assert kw["cwd"] == str(tmp_path)
    assert kw["stdin"] is subprocess.DEVNULL
    assert kw["timeout"] and kw["timeout"] > 0


@pytest.mark.parametrize("reply", [
    {"number": True, "state": "OPEN", "url": f"https://github.com/{synth.REPO}/pull/1"},
    {"number": 58, "state": "OPEN"},
    {"number": 58, "state": "OPEN", "url": None},
    {"number": 58, "state": "OPEN", "url": "https://github.com/someone/synthesis-challenge/pull/58"},
    {"number": 58, "state": "OPEN", "url": f"https://github.com/{synth.REPO}-fork/pull/58"},
    {"number": 58, "state": "OPEN", "url": f"https://github.com/{synth.REPO}/pull/59"},
    {"number": 58, "state": "OPEN", "url": f"https://example.com/{synth.REPO}/pull/58"},
])
def test_detect_open_pr_number_rejects_bools_and_other_repositories(tmp_path, monkeypatch, reply):
    _gh_pr_view_stub(monkeypatch, reply)
    assert synth._detect_open_pr_number(tmp_path) == 0


def test_detect_open_pr_number_treats_a_timeout_as_not_detected(tmp_path, monkeypatch):
    _gh_pr_view_stub(monkeypatch, exc=subprocess.TimeoutExpired(["gh"], 10))
    assert synth._detect_open_pr_number(tmp_path) == 0


def test_preflight_points_at_pr_number_when_detection_fails_and_duplicates_fail(tmp_path, monkeypatch, capsys):
    import run_pr_checks

    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    monkeypatch.setattr(synth, "_detect_open_pr_number", lambda root: 0)
    orig_run = subprocess.run

    class _Proc:
        returncode = 0
        stdout = stderr = ""

    monkeypatch.setattr(subprocess, "run",
                        lambda cmd, *a, **kw: orig_run(cmd, *a, **kw) if cmd[:2] == ["git", "-C"] else _Proc())
    summary = {"duplicates": "ok"}

    def fake_checks(argv):
        print("\nRepository checks:")
        print(f"  duplicates  {summary['duplicates']}")
        return 0 if summary["duplicates"] == "ok" else 1

    monkeypatch.setattr(run_pr_checks, "main", fake_checks)
    hint = "rerun with PR=<N> (make) or --pr-number <N>"

    assert synth.main(["preflight", "--author", "alice", "--base", "main"]) == 0
    assert hint not in capsys.readouterr().out

    summary["duplicates"] = "FAILED (exit 1)"
    assert synth.main(["preflight", "--author", "alice", "--base", "main"]) == 1
    out = capsys.readouterr().out
    assert "duplicates  FAILED" in out and hint in out

    # An explicit --pr-number means the contributor already chose; no hint.
    assert synth.main(["preflight", "--author", "alice", "--base", "main", "--pr-number", "0"]) == 1
    assert hint not in capsys.readouterr().out


def _point(sid, t, d, anc, **kw):
    return {"submission_id": sid, "passed": True, "resources": {"t_count": t, "t_depth": d, "ancillas": anc}, **kw}


def test_targets_agree_with_the_rules():
    """Every corner of a `significant` box clears the bar, and one step past it does not."""
    import frontier
    old, fan = _point("old", 1001, 501, 0), _point("fan", 1001, 301, 2)
    rival = _point("rival", 940, 510, 0)  # on the frontier, not on the significance frontier
    cells = synth.targets([old, fan, rival], [old, fan], 2, "0.05")
    assert [len(cells[k]["significant"]) for k in (0, 1, 2)] == [2, 2, 4]
    for k, cell in cells.items():
        for box in cell["significant"]:
            witness = [p for p in (old, fan) if p["submission_id"] == box["witness"]]
            t, d = box["max_t_count"], box["max_t_depth"]
            assert box["axis"] in frontier.significance_verdict(_point("x", t, d, k), witness, "0.05")["advances_by"]
            for worse in ((t + 1, d), (t, d + 1)):
                got = frontier.significance_verdict(_point("x", *worse, k), witness, "0.05")["advances_by"]
                assert box["axis"] not in got
            assert box["sure"] == frontier.board_advancing(_point("x", t, d, k), [old, fan, rival])
    assert not all(b["sure"] for b in cells[0]["significant"])


def test_targets_command(capsys):
    assert synth.main(["targets", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [t["task_id"] for t in data["tasks"]] == [t["id"] for t in verify.load_suite()["tasks"]]
    for t in data["tasks"]:
        assert all(cell["advance"] for cell in t["cells"].values())
        if t["task_id"].startswith(("block-encoding.", "arithmetic.")):
            # Sparse budget cells at each count an entry uses, the fewest first.
            assert all(int(k) > 0 for k in t["cells"]) and list(t["cells"]) == sorted(t["cells"], key=int)
            assert any(cell["significant"] for cell in t["cells"].values()) == (t["role"] == "scored")
            continue
        assert bool(t["cells"]["0"]["significant"]) == (t["role"] == "scored")
    h4 = next(t for t in data["tasks"] if t["task_id"] == "block-encoding.h4-chain-sto3g-8q-delta1e-2")
    box = next(c for c in h4["cells"].values() if c["significant"])["significant"][0]
    assert box["axis"] == "alpha_x_t" and isinstance(box["max_alpha_x_t"], float)
    assert synth.main(["targets", SMOKE]) == 0
    assert "to move the frontier" in capsys.readouterr().out


def _fieldnote(root, name, front, body):
    (root / "fieldnotes").mkdir(exist_ok=True)
    (root / "fieldnotes" / name).write_text(f"---\nauthor: \"@someone\"\n{front}\n---\n\n{body}\n")


def test_recent_lists_what_main_merged_newest_first(tmp_path, gates, monkeypatch, capsys):
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")

    def entry(sid):
        assert synth.main(["new", SMOKE, sid, "--gates", str(gates), "--author", "a", "--method", f"how {sid}",
                           "--training-regime", "general"]) == 0
        git("add", "-A")
        git("commit", "-q", "-m", sid)

    def recent(*argv):
        capsys.readouterr()
        assert synth.main(["recent", *argv, "--json"]) == 0
        return json.loads(capsys.readouterr().out)

    # Ids sort against the merge order, so sorting by name would show.
    entry("z-first")
    _fieldnote(tmp_path, "2026-01-01-old.md", "title: Old\ndate: 2026-01-01", "x")
    _fieldnote(tmp_path, "2026-01-02-new.md", f"title: New\ndate: 2026-01-02\ntask: {SMOKE}", "x")
    entry("m-second")
    git("switch", "-q", "-c", "work")
    entry("unmerged")
    git("switch", "-q", "main")
    entry("a-third")
    git("update-ref", "refs/remotes/origin/main", "main")
    git("switch", "-q", "work")
    git("merge", "-q", "--no-edit", "main")
    _fieldnote(tmp_path, "2026-01-03-untracked.md", "title: Untracked\ndate: 2026-01-03", "x")

    data = recent()
    # The branch's own entry is not merged, and the merge of main keeps main's order.
    assert [s["submission_id"] for s in data["submissions"]] == ["a-third", "m-second", "z-first"]
    row = data["submissions"][0]
    assert row["task_id"] == SMOKE and row["method"] == "how a-third" and row["training_regime"] == "general"
    assert row["t_count"] > 0 and row["merged_at"].endswith("Z") and row["baseline"] is False
    assert [n["title"] for n in data["fieldnotes"]] == ["New", "Old"]
    assert data["fieldnotes"][0]["tasks"] == [SMOKE]
    limited = recent("--limit", "1")
    assert [s["submission_id"] for s in limited["submissions"]] == ["a-third"] and len(limited["fieldnotes"]) == 1
    assert synth.main(["recent"]) == 0
    out = capsys.readouterr().out
    assert out.index("a-third") < out.index("m-second") < out.index("New") and "how a-third (general)" in out
    for bad in ("0", "-1", "x"):
        with pytest.raises(SystemExit):
            synth.main(["recent", "--limit", bad])


def test_recent_warns_when_the_history_is_not_reliable(tmp_path, gates, monkeypatch, capsys):
    def recent(root):
        monkeypatch.setattr(synth, "ROOT", root)
        capsys.readouterr()
        assert synth.main(["recent", "--json"]) == 0
        out, err = capsys.readouterr()
        data = json.loads(out)
        # A cold check of the entries also says so on stderr, piped or not.
        assert [line.removeprefix("warning: ") for line in err.splitlines()
                if not line.endswith("the next run reuses the results")] == data["warnings"]
        return data

    full = tmp_path / "full"
    full.mkdir()
    monkeypatch.setattr(synth, "ROOT", full)
    git = _git_in(full)
    git("init", "-q", "-b", "main")
    assert synth.main(["new", SMOKE, "an-entry", "--gates", str(gates), "--author", "a", "--method", "m",
                       "--training-regime", "general"]) == 0
    git("add", "-A")
    git("commit", "-q", "-m", "entry")
    git("commit", "-q", "--allow-empty", "-m", "later")
    # No upstream main to read: HEAD may hold entries nobody merged.
    (warning,) = recent(full)["warnings"]
    assert "HEAD" in warning
    git("update-ref", "refs/remotes/origin/main", "main")
    assert recent(full)["warnings"] == []

    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", full.as_uri(), str(shallow)], check=True)
    data = recent(shallow)
    assert len(data["warnings"]) == 1 and "shallow" in data["warnings"][0]
    assert [s["merged_at"] for s in data["submissions"]] == [None]
    assert synth.main(["recent"]) == 0
    assert "  date unknown  an-entry" in capsys.readouterr().out


def test_recent_shows_a_family_entry_at_every_size(monkeypatch, capsys):
    import site_data
    sid = "baseline-hubbard-chain-suzuki4-even-odd-hopping-parallel"
    monkeypatch.setattr(site_data, "_git_submission_history", lambda root, rev: (["retired-entry", sid], {}))
    assert synth.main(["recent", "--json"]) == 0
    (row,) = json.loads(capsys.readouterr().out)["submissions"]
    assert row["family_id"] == "lattice-evolution.hubbard-chain-t0.97-eps1e-3" and "task_id" not in row
    assert [s["size"] for s in row["sizes"]] == [4, 6, 8, 10] and row["baseline"] and row["merged_at"] is None


def test_negatives_filters_by_task_and_reads_the_sections(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    family = verify.load_suite()["families"][0]
    member = family["members"][0]["task_id"]
    body = ("## Outcome\n\nIt lost.\n\n```\n## not a heading\n```\n\n### Detail\n\nBy a lot.\n\n"
            "## What would make a retry worthwhile\n\nA new idea.\n\n## Links\n\nnone")
    _fieldnote(tmp_path, "2026-01-01-smoke.md", f"title: Smoke\ndate: 2026-01-01\ntask: {SMOKE}", body)
    _fieldnote(tmp_path, "2026-01-02-family.md", f"title: Family\ndate: 2026-01-02\ntask: {family['id']}", "Text.")
    _fieldnote(tmp_path, "2026-01-03-member.md", f"title: Member\ndate: 2026-01-03\ntask: {member}", "Text.")
    _fieldnote(tmp_path, "2026-01-04-suite.md", "title: Suite\ndate: 2026-01-04", "Text.")

    def titles(*argv):
        assert synth.main(["negatives", *argv, "--json"]) == 0
        return [n["title"] for n in json.loads(capsys.readouterr().out)["fieldnotes"]]

    assert titles() == ["Suite", "Member", "Family", "Smoke"]
    # Notes on the task come first, then those on the whole suite, however new they are.
    assert titles("--task", SMOKE) == ["Smoke", "Suite"]
    assert titles("--task", family["id"]) == ["Member", "Family", "Suite"]
    assert titles("--task", member) == ["Member", "Family", "Suite"]
    assert titles("--task", family["members"][1]["task_id"]) == ["Family", "Suite"]
    with pytest.raises(SystemExit, match="unknown task or family id"):
        synth.main(["negatives", "--task", "no-such-task"])

    assert synth.main(["negatives", "--task", SMOKE, "--json"]) == 0
    smoke, suite = json.loads(capsys.readouterr().out)["fieldnotes"]
    assert smoke["outcome"].startswith("It lost.") and "## not a heading" in smoke["outcome"]
    assert smoke["outcome"].endswith("By a lot.") and smoke["retry"] == "A new idea."
    assert smoke["date"] == "2026-01-01" and smoke["tasks"] == [SMOKE] and smoke["author"] == "@someone"
    assert suite["outcome"] is None and suite["retry"] is None
    assert synth.main(["negatives"]) == 0
    out = capsys.readouterr().out
    assert "It lost." in out and "A new idea." in out and "no such section" in out


def test_negatives_covers_every_committed_fieldnote(capsys):
    assert synth.main(["negatives", "--json"]) == 0
    listed = {n["path"] for n in json.loads(capsys.readouterr().out)["fieldnotes"]}
    committed = {f"fieldnotes/{p.name}" for p in (ROOT / "fieldnotes").glob("2*.md")}
    assert listed == committed


NEW_FLAGS = ["--author", "a", "--method", "m", "--training-regime", "general", "--tag", "trotter-product", "--dry-run"]


@pytest.mark.parametrize("argv", [
    ["frontier", "no-such-task"],
    ["targets", "no-such-task"],
    ["new", "no-such-task", "bad-task", "--gates", "unread.json", *NEW_FLAGS],
], ids=lambda argv: argv[0])
def test_an_unknown_task_id_exits_with_one_line(sandbox, argv):
    with pytest.raises(SystemExit) as e:
        synth.main(argv)
    assert e.value.code == "unknown task id: no-such-task (see `synth.py tasks`)"


@pytest.mark.parametrize("gate_list, message", [
    ([["H"]], "gate 0 is ['H'], expected a name and its qubits"),
    ([["H", 0], []], "gate 1 is [], expected a name and its qubits"),
    ([[]], "gate 0 is [], expected a name and its qubits"),
    (["H", 0], "gate 0 is 'H', expected a name and its qubits"),
    ([["H", 0], 7], "gate 1 is 7, expected a name and its qubits"),
    ([[0, 1]], "gate 0 is [0, 1], expected a name and its qubits"),
    ([["H", "a"]], "gate 0 is ['H', 'a'], expected its qubits as integers"),
    ([["H", "0"]], "gate 0 is ['H', '0'], expected its qubits as integers"),
    ([["CNOT", 0, -1]], "gate 0 is ['CNOT', 0, -1], expected its qubits as integers"),
    ({}, "expected a list of gates"),
    ({"gates": [["H", 0]]}, "expected a list of gates"),
    ([["FOO", 0]], "malformed gate ['FOO', 0]"),
    ([["CNOT", 0, 0]], "malformed gate ['CNOT', 0, 0]"),
], ids=repr)
def test_new_names_a_malformed_gate_in_one_line(sandbox, tmp_path, gate_list, message):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(gate_list))
    with pytest.raises(SystemExit) as e:
        synth.main(["new", SMOKE, "bad-gates", "--gates", str(p), *NEW_FLAGS])
    assert isinstance(e.value.code, str) and SMOKE in e.value.code
    assert message in e.value.code and "\n" not in e.value.code
    assert not list((sandbox / "submissions").iterdir())


@pytest.mark.parametrize("gate", [["H", 1000000000], ["CNOT", 0, 999], "past the last"], ids=repr)
def test_new_names_a_qubit_past_the_task_and_its_ancillas(sandbox, tmp_path, gate):
    # An index past the task's qubits plus max_ancillas once passed the shape check and failed in the
    # verifier on a line of the generated circuit (`expected 'qubits <count>'`) that the user never wrote.
    task = verify.load_task(SMOKE)[0]
    n_max = task["target_qubits"] + task["max_ancillas"]
    if gate == "past the last":
        gate = ["H", n_max]
    p = tmp_path / "bad.json"
    p.write_text(json.dumps([["H", 0], gate]))
    with pytest.raises(SystemExit) as e:
        synth.main(["new", SMOKE, "bad-gates", "--gates", str(p), *NEW_FLAGS])
    assert e.value.code == (f"malformed gate list for {SMOKE}: gate 1 is {gate!r}, but the task allows "
                            f"qubits 0 to {n_max - 1} (its target qubits plus max_ancillas)")
    assert not list((sandbox / "submissions").iterdir())


def _check_rz(tmp_path, capsys, gates, task_id=SMOKE):
    """(exit code, result) of check-rz --json on a gate list."""
    p = tmp_path / "rz.json"
    p.write_text(json.dumps(gates))
    rc = synth.main(["check-rz", task_id, "--gates", str(p), "--json"])
    return rc, json.loads(capsys.readouterr().out)


def _formula(task, steps=12):
    c = baselines.build_trotter_circuit(task, baselines.ExactRz(), steps=steps, precision=None,
                                        variant="trotter2-gridsynth")
    return [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in c["gates"]]


@pytest.fixture
def controlled_smoke(monkeypatch):
    """The smoke task with a control on qubit 0, so that a relative phase matters on a small task."""
    real = verify.load_task
    task = {**real(SMOKE)[0], "controlled": True, "target_qubits": 5}
    monkeypatch.setattr(verify, "load_task", lambda tid: (task, real(tid)[1]) if tid == SMOKE else real(tid))
    return task


def test_check_rz_measures_the_formula_and_predicts_the_synthesized_circuit(tmp_path, gates, capsys):
    task, _ = verify.load_task(SMOKE)
    formula = _formula(task)
    rc, r = _check_rz(tmp_path, capsys, formula)
    assert rc == 0 and r["within_epsilon"] is True and r["hint"] is None
    assert not {"passed", "receipt", "resources"} & set(r)
    assert r["left_for_synthesis"] == pytest.approx(r["epsilon"] - r["error"], abs=1e-9)
    assert r["left_per_rotation"] == pytest.approx(r["left_for_synthesis"] / r["rotations_to_synthesize"])
    # The gates fixture is the same formula with every rotation synthesized to 1e-5.
    done = verify.verify_circuit({"task_id": SMOKE, "n_qubits": 4, "gates": json.loads(gates.read_text())})
    assert abs(done["error"]["achieved_error"] - r["error"]) <= 1e-5 * r["rotations_to_synthesize"]
    assert done["dense_ops"] == r["dense_ops_after_synthesis"]

    p = tmp_path / "rz.json"
    assert synth.main(["check-rz", SMOKE, "--gates", str(p)]) == 0
    out = capsys.readouterr().out
    assert "within epsilon" in out and "not a submission check" in out and "passed" not in out
    rc, r = _check_rz(tmp_path, capsys, _formula(task, steps=1))
    assert rc == 1 and r["within_epsilon"] is False and r["left_per_rotation"] is None


def test_check_rz_takes_family_members_and_names_them_for_a_family(tmp_path, capsys):
    member = "lattice-evolution.heisenberg-chain-4q-t0.4-eps1e-3"
    task, _ = verify.load_task(member)
    c = baselines.build_suzuki_circuit(task, baselines.ExactRz(), order=4, grouping="even-odd", steps=4)
    rc, r = _check_rz(tmp_path, capsys, c["gates"], member)
    assert rc == 0 and r["task_id"] == member
    with pytest.raises(SystemExit, match=member):
        _check_rz(tmp_path, capsys, c["gates"], "lattice-evolution.heisenberg-chain-t0.4-eps1e-3")


def test_check_rz_finds_a_reversed_qubit_order(tmp_path, capsys):
    task, _ = verify.load_task(SMOKE)
    formula = [[g[0], 3 - g[1], g[2]] if g[0] == "RZ" else [g[0], *(3 - q for q in g[1:])] for g in _formula(task)]
    rc, r = _check_rz(tmp_path, capsys, formula)
    assert rc == 1 and r["error"] > 100 * r["epsilon"] and "reverse order" in r["hint"]


def test_check_rz_finds_a_wrong_relative_phase_on_a_controlled_task(tmp_path, capsys, controlled_smoke):
    formula = _formula(controlled_smoke)
    rc, right = _check_rz(tmp_path, capsys, formula)
    assert rc == 0 and right["within_epsilon"]
    identity = sum(c for p, c in controlled_smoke["terms"] if set(p) == {"I"})
    # Undo the identity term: without a control this would be a global phase.
    rc, r = _check_rz(tmp_path, capsys, formula + [["RZ", 0, identity * controlled_smoke["t"]]])
    assert rc == 1 and r["error"] > 50 * r["epsilon"] and "identity term" in r["hint"]
    # An arbitrary phase is reported as an error, without a made-up cause.
    rc, r = _check_rz(tmp_path, capsys, formula + [["RZ", 0, 0.5]])
    assert rc == 1 and r["error"] > 100 * r["epsilon"] and r["hint"] is None
    order = [0, 4, 3, 2, 1]
    system_reversed = [["RZ", order[g[1]], g[2]] if g[0] == "RZ" else [g[0], *(order[q] for q in g[1:])] for g in formula]
    rc, r = _check_rz(tmp_path, capsys, system_reversed)
    assert rc == 1 and "system qubits are in reverse order" in r["hint"]


def test_check_rz_normalises_angles_and_t_gates_exactly(tmp_path, capsys, controlled_smoke):
    """Out-of-range angles, Clifford angles and T gates leave the circuit the same up to a global phase."""
    formula = _formula(controlled_smoke)
    _, want = _check_rz(tmp_path, capsys, formula)
    odd = [["RZ", g[1], g[2] + 6 * math.pi] if g[0] == "RZ" else g for g in formula]
    odd += [["T", 0], ["RZ", 0, -math.pi / 4], ["S", 1], ["RZ", 1, 3 * math.pi / 2], ["RZ", 2, 0], ["RZ", 2, -math.pi],
            ["Z", 2], ["Tdg", 3], ["RZ", 3, 9 * math.pi / 4]]
    rc, got = _check_rz(tmp_path, capsys, odd)
    assert rc == 0 and got["error"] == pytest.approx(want["error"], abs=1e-10)
    assert got["rotations_to_synthesize"] == want["rotations_to_synthesize"] and got["t_gates"] == want["t_gates"] + 4


@pytest.mark.parametrize("bad, says", [
    ([["RZ", 0, float("nan")]], "not an angle"), ([["RZ", 0, True]], "not an angle"), ([["RZ", 0, "pi"]], "not an angle"),
    ([["RZ", 0]], "gate[0]"), ([["H", 0], ["RX", 0, 0.3]], "gate[1]"), ([["CNOT", 1, 1]], "gate[0]"),
    ([[]], "gate[0]"), ([3], "gate[0]"), ({}, "list of gates"), ([["H", 9]], "max_ancillas")])
def test_check_rz_refuses_what_it_cannot_read(tmp_path, capsys, bad, says):
    rc, r = _check_rz(tmp_path, capsys, bad)
    assert rc == 1 and r["within_epsilon"] is None and says in r["reason"]


def test_rz_is_read_from_qasm_for_check_rz_only(sandbox, tmp_path, capsys):
    import qasm_import

    head = "OPENQASM 2.0;\nqreg q[4];\n"
    text = head + "rz(-3*pi/8) q[1];\nrz(2.5e-1) q[0];\nh q[2];\n"
    assert qasm_import.parse_qasm2(text, rotations=True) == (4, [["RZ", 1, -3 * math.pi / 8], ["RZ", 0, 0.25], ["H", 2]])
    for bad in ("rz(theta) q[0];", "rz(1/0) q[0];", "rz(__import__) q[0];", "rz(2**9) q[0];", "rz() q[0];",
                "rx(0.3) q[0];", "rz q[0];"):
        with pytest.raises(ValueError, match="line 3"):
            qasm_import.parse_qasm2(head + bad, rotations=True)

    qasm, gate_list = tmp_path / "rz.qasm", tmp_path / "rz.json"
    qasm.write_text(text)
    gate_list.write_text(json.dumps([["RZ", 0, 0.3]]))
    assert synth.main(["check-rz", SMOKE, "--qasm", str(qasm), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["rotations_to_synthesize"] == 2
    # Nothing that leads to a submission accepts it.
    assert synth.main(["import-qasm", str(qasm)]) == 1
    for src in (["--qasm", str(qasm)], ["--gates", str(gate_list)]):
        with pytest.raises(SystemExit, match="synthesize"):
            synth.main(["new", SMOKE, "rz-entry", *src, "--author", "a", "--method", "m", "--training-regime", "general"])
    assert not (sandbox / "submissions" / "rz-entry").exists()
    circuit = {"task_id": SMOKE, "n_qubits": 4, "gates": [["RZ", 0, 0.3]]}
    assert "forbidden gate 'RZ'" in verify.verify_circuit(circuit)["reason"]


def test_check_rz_refuses_a_task_checked_by_a_bound(tmp_path, capsys):
    rc, r = _check_rz(tmp_path, capsys, [["RZ", 0, 0.3]], "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3")
    assert rc == 1 and r["within_epsilon"] is None and "takes a formula" in r["reason"]


def test_history_replays_like_the_board_on_the_committed_entries(monkeypatch, capsys):
    """Every committed entry gets the level, flag, witness and merge place that the board's own load_board gives it.

    The board's receipts come from the same structural figures, so the test compares the replay and the merge order,
    not the error simulation, which the sweep covers.
    """
    import entry_figures
    import site_data
    monkeypatch.setattr(synth, "_merged_rev", lambda root: "HEAD")  # the board reads HEAD as well
    assert synth.main(["history", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    suite = verify.load_suite()
    assert [h["target_id"] for h in data["targets"]] == ([t["id"] for t in suite["tasks"]]
                                                         + [f["id"] for f in suite["families"]])
    roles = {t["id"]: t["role"] for t in suite["tasks"]}
    figures = entry_figures.figures(synth._committed_dirs(ROOT), suite)
    monkeypatch.setattr(site_data.verify, "verify_submission_dir",
                        lambda d: {"task_role": roles.get(figures[d.name].get("task_id")), **figures[d.name]})
    board = site_data.load_board(ROOT)
    seen = set()
    for h in data["targets"]:
        tb = (board["families"] if h["kind"] == "family" else board["tasks"])[h["target_id"]]
        assert h["summary"]["frontier"] == tb["frontier"]
        assert set(h["summary"]["significance_frontier"]) == set(tb["significance_frontier"])
        assert [r["submission_id"] for r in h["entries"]] == [e["id"] for e in tb["baselines"] + tb["submissions"]]
        for r in h["entries"]:
            e = board["entries"][r["submission_id"]]
            sig = e["significance"] or {}
            assert (r["level"], r["board_advancing"], r["witness"], r["advances_by"]) == \
                (e["level"], e["board_advancing"], sig.get("significance_witness"), sig.get("advances_by", []))
            assert r["merge_index"] == e.get("merge_index")
            assert r["training_regime"] == e["envelope"].get("training_regime")
            seen.add(r["submission_id"])
        s = h["summary"]
        assert s["significant_records"] == sum(r["level"] == "significant_record" for r in h["entries"])
        if h["kind"] == "task":
            axes = synth._axes(verify.load_task(h["target_id"])[0])
            general = [e for e in tb["submissions"] if e["envelope"].get("training_regime") == "general"]
            for key, pool in (("cheapest_baseline", {"baselines": tb["baselines"], "submissions": []}),
                              ("cheapest_general", {"baselines": [], "submissions": general})):
                want = {a: e["id"] for a, e in site_data.cheapest_reference(pool, axes).items()}
                assert {a: p["submission_id"] for a, p in s[key].items()} == want
    assert seen == set(figures)


# The suite's baselines when issue 273 was decided. A baseline added later is left out of the comparison below,
# so that test keeps checking the one change that decision made, whatever baselines come after it.
BASELINES_AT_273 = frozenset("baseline-" + s for s in (
    "h2-4q-commuting-groups", "h2-4q-parity-ancillas", "h4-chain-8q-multirate", "heisenberg-10q-commuting-groups",
    "heisenberg-chain-100q-bm4-certified", "heisenberg-chain-100q-suzuki4-certified",
    "heisenberg-chain-bm4-bond-blocks", "heisenberg-chain-bm4-even-odd-1-ancilla",
    "heisenberg-chain-bm4-even-odd-2-ancillas", "heisenberg-chain-o4-bond-blocks",
    "heisenberg-chain-suzuki4-bond-blocks", "heisenberg-chain-suzuki4-even-odd-1-ancilla",
    "heisenberg-chain-suzuki4-even-odd-2-ancillas", "heisenberg-chain-suzuki4-even-odd-parallel",
    "heisenberg-chain-suzuki4-pauli-type", "hubbard-1x4-8q-ancilla-fanout", "hubbard-1x4-8q-commuting-groups",
    "hubbard-1x4-8q-term-ordered", "hubbard-2x2-8q-commuting-groups", "hubbard-2x2-8q-term-ordered",
    "hubbard-chain-100q-bm4-certified", "hubbard-chain-100q-suzuki4-certified",
    "hubbard-chain-bm4-even-odd-hopping-1-ancilla", "hubbard-chain-bm4-even-odd-hopping-2-ancillas",
    "hubbard-chain-bm4-even-odd-hopping-parallel", "hubbard-chain-suzuki4-even-odd-hopping-1-ancilla",
    "hubbard-chain-suzuki4-even-odd-hopping-2-ancillas", "hubbard-chain-suzuki4-even-odd-hopping-parallel",
    "lih-8q-ancilla-fanout", "lih-8q-commuting-groups", "n2-stretched-10q-layered", "n2-stretched-10q-layered-1-ancilla",
    "n2-stretched-10q-layered-pairs", "n2-stretched-10q-layered-pairs-1-ancilla"))


def test_baselines_in_merge_order_change_one_level_on_the_committed_entries():
    """Issue 273: replaying with baselines in merge order changes exactly one committed entry's level.

    Every committed entry is replayed both ways: with each baseline joining at its merge place, as the board does,
    and with every baseline there from the start, as before. Only heisenberg-chain-o4-paired-rotations, merged
    (PR 214) seven minutes before baseline-heisenberg-chain-o4-bond-blocks (PR 209), differs: it is a significant
    record against the BM4 baseline, where the O4 one had made it a record.
    """
    suite = verify.load_suite()
    order, _ = synth._site_data()._git_submission_history(ROOT)
    if not order:
        pytest.skip("needs main's git history")
    targets = {t["id"]: t["role"] for t in suite["tasks"]} | {f["id"]: f["role"] for f in suite["families"]}
    changed, compared = {}, 0
    for target, entries in synth._by_target(ROOT, suite, list(targets)).items():
        entries = [{**e, "task_role": targets[target]} for e in entries
                   if not e["baseline"] or e["submission_id"] in BASELINES_AT_273]
        start, merged = frontier.merge_sequence(entries, order)
        now, _ = frontier.replay(start, merged, suite["significance_bar"])
        before, _ = frontier.replay(sorted((e for e in entries if e["baseline"]), key=lambda e: e["submission_id"]),
                                    [e for e in merged if not e["baseline"]], suite["significance_bar"])
        assert now.keys() == before.keys()
        compared += len(now)
        changed |= {sid: (before[sid], now[sid]) for sid in now if before[sid] != now[sid]}
    assert compared == len([d for d in synth._committed_dirs(ROOT) if d.name not in suite["baselines"]])
    assert set(changed) == {"heisenberg-chain-o4-paired-rotations"}
    old, new = changed["heisenberg-chain-o4-paired-rotations"]
    # It was a record when this was decided; a later entry that beats it would make it valid, both ways alike.
    assert old["level"] != "significant_record" and old["significance_witness"] is None
    assert new["level"] == "significant_record" and old["board_advancing"] == new["board_advancing"]
    assert new["significance_witness"] == "baseline-heisenberg-chain-bm4-bond-blocks"
    assert order.index("heisenberg-chain-o4-paired-rotations") < order.index("baseline-heisenberg-chain-o4-bond-blocks")


def test_history_text_unknown_ids_and_a_what_if_replay(capsys):
    task = "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3"
    assert synth.main(["history", task]) == 0
    out = capsys.readouterr().out
    assert task in out and "significant records" in out and "frontier:" in out and "cheapest baseline:" in out
    with pytest.raises(SystemExit, match="unknown task or family id"):
        synth.main(["history", "no-such-task"])
    with pytest.raises(SystemExit, match="baseline ids only"):
        synth.main(["history", task, "--without", "not-a-baseline"])
    assert synth.main(["history", task, "--json"]) == 0
    (full,) = json.loads(capsys.readouterr().out)["targets"]
    gone = next(r["submission_id"] for r in full["entries"] if r["baseline"])
    assert synth.main(["history", task, "--without", gone, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    (what_if,) = data["targets"]
    assert what_if["without"] == [gone] and "what-if" in data["note"]
    assert gone not in [r["submission_id"] for r in what_if["entries"]]
    assert [r["submission_id"] for r in what_if["entries"] if not r["baseline"]] == \
        [r["submission_id"] for r in full["entries"] if not r["baseline"]]


_SMOKE_RECIPE = '''"""Rebuilds the smoke entry of the test."""

TASK = {task!r}


def build(task, b, synth):
    c = b.build_trotter_circuit(task, synth, steps=12, precision=1e-5, variant="trotter2-gridsynth", submission_id="x")
    return c["n_qubits"], c["gates"]
'''


def test_start_copies_the_best_frontier_recipe_and_checks_that_it_reproduces(tmp_path, gates, monkeypatch, capsys):
    root = tmp_path / "repo"
    (root / "recipes").mkdir(parents=True)
    monkeypatch.setattr(synth, "ROOT", root)
    git = _git_in(root)
    git("init", "-q", "-b", "main")
    for sid in ("with-recipe", "no-recipe"):
        assert synth.main(["new", SMOKE, sid, "--gates", str(gates), "--author", "a", "--method", f"how {sid}",
                           "--training-regime", "general"]) == 0
    (root / "recipes" / "with-recipe.py").write_text(_SMOKE_RECIPE.format(task=SMOKE))
    (root / "notes").mkdir()
    (root / "notes" / "no-recipe.md").write_text("How it was built.\n")
    git("add", "-A")
    git("commit", "-q", "-m", "entries")
    capsys.readouterr()

    work = tmp_path / "work"
    assert synth.main(["start", SMOKE, str(work)]) == 0
    out = capsys.readouterr().out
    assert "reproduced with-recipe byte for byte" in out and "dry run" in out
    assert sorted(p.name for p in work.iterdir()) == ["README.md", "build.py", "gates.json", "recipe.py"]
    assert (work / "recipe.py").read_text() == (root / "recipes" / "with-recipe.py").read_text()
    readme = (work / "README.md").read_text()
    assert "submissions/with-recipe/" in readme and "how with-recipe" in readme and "--gates" in readme
    assert not (root / "submissions" / "with-recipe" / "gates.json").exists()

    # build.py runs on its own and writes the gate list `new` takes; the copy is a duplicate until it changes.
    (work / "gates.json").unlink()
    subprocess.run([sys.executable, str(work / "build.py")], check=True, capture_output=True)
    assert synth.main(["new", SMOKE, "my-entry", "--gates", str(work / "gates.json"), "--author", "a",
                       "--method", "m", "--training-regime", "general", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "duplicate: byte-identical to" in out and "with-recipe" in out

    with pytest.raises(SystemExit, match="not an empty folder"):
        synth.main(["start", SMOKE, str(work)])
    with pytest.raises(SystemExit, match="no recipe under recipes/; notes/no-recipe.md"):
        synth.main(["start", SMOKE, "no-recipe", str(tmp_path / "other")])
    with pytest.raises(SystemExit, match="not a committed entry"):
        synth.main(["start", SMOKE, "nothing-here", str(tmp_path / "other")])
    with pytest.raises(SystemExit, match="usage"):
        synth.main(["start", SMOKE, "a", "b", "c"])
    with pytest.raises(SystemExit, match="single tasks"):
        synth.main(["start", "lattice-evolution.hubbard-chain-t0.97-eps1e-3", str(tmp_path / "other")])

    # A recipe that no longer reproduces its entry is reported, not trusted.
    (root / "recipes" / "with-recipe.py").write_text(_SMOKE_RECIPE.format(task=SMOKE).replace("steps=12", "steps=13"))
    assert synth.main(["start", SMOKE, "with-recipe", str(tmp_path / "stale")]) == 1
    assert "does not rebuild submissions/with-recipe/circuit.txt" in capsys.readouterr().out
    assert synth.main(["start", SMOKE, "with-recipe", str(tmp_path / "copy-only"), "--no-check"]) == 0
    assert not (tmp_path / "copy-only" / "gates.json").exists()


def test_start_says_so_when_no_frontier_entry_has_a_recipe(tmp_path, gates, monkeypatch, capsys):
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    git = _git_in(tmp_path)
    git("init", "-q", "-b", "main")
    assert synth.main(["new", SMOKE, "bare", "--gates", str(gates), "--author", "a", "--method", "m",
                       "--training-regime", "general"]) == 0
    git("add", "-A")
    git("commit", "-q", "-m", "entry")
    capsys.readouterr()
    assert synth.main(["start", SMOKE, str(tmp_path / "work")]) == 1
    out = capsys.readouterr().out
    assert "No frontier entry" in out and "bare" in out and "no note" in out
    assert not (tmp_path / "work").exists()


def test_recipe_input_round_trips_a_formula(tmp_path):
    import certified
    task, _ = verify.load_task("lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3")
    text = (ROOT / "submissions" / "baseline-heisenberg-chain-100q-bm4-certified" / "circuit.txt").read_text()
    name, data = synth.recipe_input(certified.parse(text, "circuit.txt")["formula"])
    path = tmp_path / name
    path.write_text(json.dumps(data))
    assert name == "formula.json" and synth._input_text(task, path) == text


@pytest.fixture
def submit_repo(tmp_path, gates, monkeypatch):
    """A checkout whose origin is this repository, with an entry written but not committed on main.

    Every step of `submit` that changes something goes through synth._run, which the tests replace. As a second
    guard, a push to GitHub from here would go to a path that does not exist.
    """
    import shutil
    root = tmp_path / "repo"
    (root / ".github").mkdir(parents=True)
    shutil.copy(ROOT / ".github" / "pull_request_template.md", root / ".github")
    monkeypatch.setattr(synth, "ROOT", root)
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'url.file:///nonexistent/.pushinsteadof'='https://github.com/'")
    monkeypatch.setattr(synth, "_gh_login", lambda: "someone")
    git = _git_in(root)
    git("init", "-q", "-b", "main")
    git("remote", "add", "origin", f"https://github.com/{synth.REPO}.git")
    (root / "README.md").write_text("x\n")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    git("update-ref", "refs/remotes/origin/main", "main")
    assert synth.main(["new", SMOKE, "my-entry", "--gates", str(gates), "--author", "someone", "--method", "a trial",
                       "--tag", "trotter-product", "--training-regime", "general", "--agent-model", "Claude Opus 5.5",
                       "--agent-harness", "Claude Code"]) == 0
    (root / "notes").mkdir()
    (root / "notes" / "my-entry.md").write_text("How.\n")
    calls = []

    def fake_run(cmd):
        cmd = [str(c) for c in cmd]
        calls.append(cmd)
        if cmd[:3] == ["gh", "pr", "create"]:  # the file is gone once submit returns
            cmd.append(pathlib.Path(cmd[cmd.index("--body-file") + 1]).read_text())
        return fake_run.fail.get("preflight" if "preflight" in cmd else cmd[1], 0)
    fake_run.fail = {}
    monkeypatch.setattr(synth, "_run", fake_run)
    return root, git, calls, fake_run


def _steps(calls):
    return [" ".join(c[1:3]) if c[0] == "git" else ("preflight" if "preflight" in c else " ".join(c[:3]))
            for c in calls]


def test_submit_is_a_dry_run_unless_told_yes(submit_repo, capsys):
    import check_prose
    root, git, calls, _ = submit_repo
    capsys.readouterr()
    assert synth.main(["submit", "my-entry"]) == 0
    out = capsys.readouterr().out
    assert calls == [] and "Dry run: nothing was changed" in out
    assert "git switch -c submit-my-entry" in out and "gh pr create" in out and "git push -u origin" in out
    body = out[out.index("**Task or family:**"):out.index("Dry run")].strip() + "\n"
    assert f"**Task or family:** `{SMOKE}`" in body and "a trial (tags: trotter-product; training regime: general)" in body
    assert "**Artifact kind:** `synthesis-circuit`" in body
    assert "`make preflight AUTHOR=someone` passed, and the verifier reports T-count " in body
    assert "**AI assistance:** Claude Opus 5.5 via Claude Code" in body
    assert not any(rx.search(body) for _, rx in check_prose.SCAFFOLDING)
    assert git("status", "--porcelain").stdout.count("??") == 2  # nothing was committed


def test_submit_yes_branches_commits_checks_pushes_and_opens_in_that_order(submit_repo, capsys):
    root, git, calls, fake = submit_repo
    assert synth.main(["submit", "my-entry", "--yes"]) == 0
    assert _steps(calls) == ["fetch -q", "switch -c", "add --", "commit -q", "preflight", "push -u", "gh pr create"]
    paths = ["submissions/my-entry/", "notes/my-entry.md"]
    assert calls[1][-1] == "submit-my-entry" and calls[2][-2:] == paths and calls[3][-2:] == paths
    assert calls[4][calls[4].index("--author") + 1] == "someone" and "--body" in calls[4]
    assert calls[5] == ["git", "push", "-u", "origin", "submit-my-entry"]
    pr = calls[6]
    assert pr[pr.index("--repo") + 1] == synth.REPO and pr[pr.index("--head") + 1] == "submit-my-entry"
    assert pr[pr.index("--base") + 1] == "main" and pr[-1].startswith("**Task or family:**")
    assert pr[-1] == calls[4][calls[4].index("--body") + 1]  # preflight checked the very description it opens
    assert not any("--force" in c or "-f" in c for c in calls)

    calls.clear()
    fake.fail["preflight"] = 1
    assert synth.main(["submit", "my-entry", "--yes"]) == 1
    assert _steps(calls)[-1] == "preflight" and "FAILED" in capsys.readouterr().out


def test_submit_refuses_what_the_checks_would_refuse(submit_repo, capsys):
    root, git, calls, _ = submit_repo
    with pytest.raises(SystemExit, match="not among the authors"):
        synth.main(["submit", "my-entry", "--author", "somebody-else"])
    with pytest.raises(SystemExit, match="no entry submissions/nothing/"):
        synth.main(["submit", "nothing"])
    (root / "README.md").write_text("changed\n")
    with pytest.raises(SystemExit, match="uncommitted changes outside the entry"):
        synth.main(["submit", "my-entry"])
    git("checkout", "--", "README.md")
    git("branch", "submit-my-entry")
    with pytest.raises(SystemExit, match="already exists"):
        synth.main(["submit", "my-entry"])
    assert synth.main(["submit", "my-entry", "--branch", "other-name"]) == 0
    assert "git switch -c other-name" in capsys.readouterr().out
    assert calls == []


def test_submit_from_a_fork_and_from_a_branch_with_the_entry_committed(submit_repo, capsys):
    root, git, calls, _ = submit_repo
    git("remote", "set-url", "origin", "git@github.com:someone/synthesis-challenge.git")
    with pytest.raises(SystemExit, match="add this repository as upstream"):
        synth.main(["submit", "my-entry"])
    git("remote", "add", "upstream", f"https://github.com/{synth.REPO}.git")
    git("update-ref", "refs/remotes/upstream/main", "main")
    git("switch", "-q", "-c", "my-work")
    git("add", "-A")
    git("commit", "-q", "-m", "Submit my-entry")
    with pytest.raises(SystemExit, match="--branch names the branch to create"):
        synth.main(["submit", "my-entry", "--branch", "x"])
    assert synth.main(["submit", "my-entry", "--yes"]) == 0
    assert _steps(calls) == ["fetch -q", "preflight", "push -u", "gh pr create"]
    assert calls[0][-2:] == ["upstream", "main"] and calls[1][calls[1].index("--base") + 1] == "upstream/main"
    assert calls[2] == ["git", "push", "-u", "origin", "my-work"]
    assert calls[3][calls[3].index("--head") + 1] == "someone:my-work"
    assert calls[3][calls[3].index("--repo") + 1] == synth.REPO


def test_pr_body_fills_each_label_and_keeps_an_unknown_one():
    template = "Intro <...>.\n\n**Task:** `<task id>`\n\n**New field:** <something>\n"
    assert synth.pr_body(template, {"Task": "`t`"}) == "**Task:** `t`\n\n**New field:** <something>\n"
    assert synth._github_repo("https://github.com/a-b/c.d.git") == "a-b/c.d"
    assert synth._github_repo("git@github.com:a/b") == "a/b" and synth._github_repo("https://gitlab.com/a/b") is None


_NO_SCIPY = """
import subprocess, sys
sys.path.insert(0, "cli")
import synth
real = subprocess.run
# Neither set the hooks nor rewrite a file: what is measured is what this process imports.
subprocess.run = lambda cmd, *a, **k: (subprocess.CompletedProcess(cmd, 0) if "core.hooksPath" in cmd or "--fix" in cmd
                                       else real(cmd, *a, **k))
for argv in sys.argv[1:]:
    synth.main(argv.split())
    assert not [m for m in sys.modules if m.split(".")[0] == "scipy"], argv
print("no scipy")
"""


def test_the_subcommands_that_never_simulate_do_not_import_scipy():
    """scipy takes seconds to import, and only verifying a circuit needs it (issue 255)."""
    proc = subprocess.run([sys.executable, "-c", _NO_SCIPY, "hooks", "format", f"frontier {SMOKE}"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0 and proc.stdout.endswith("no scipy\n"), proc.stdout[-2000:] + proc.stderr[-2000:]


def test_a_cold_check_says_so_when_piped(tmp_path, monkeypatch, capsys):
    import entry_figures
    monkeypatch.setattr(entry_figures, "STORE", tmp_path / "entry-figures.json")
    monkeypatch.setattr(sys.stderr, "isatty", lambda: False)
    dirs = sorted(d for d in (ROOT / "submissions").iterdir() if d.name.startswith("baseline-h2"))[:2]
    entry_figures.figures(dirs, verify.load_suite())
    assert "checking 2 entries; the next run reuses the results" in capsys.readouterr().err


ARITH = "arithmetic.mod-mul-12b"


def test_every_command_reads_the_arithmetic_tasks(capsys):
    """The commands an agent runs first walk every task, the arithmetic ones too (vprusso's review of #519)."""
    assert synth.main(["tasks", "--json"]) == 0
    rows = {r["task_id"]: r for r in json.loads(capsys.readouterr().out)["tasks"]}
    arith = [t["id"] for t in verify.load_suite()["tasks"] if t["track"] == "arithmetic"]
    assert len(arith) == 4
    for tid in arith:
        assert rows[tid]["best_and_count"] > 0 and rows[tid]["best_and_depth"] > 0 and rows[tid]["frontier_size"] >= 1
    assert synth.main(["tasks"]) == 0
    assert "arithmetic.rsqrt-10b" in capsys.readouterr().out
    for tid in arith:
        assert synth.main(["frontier", tid, "--json"]) == 0
        fr = json.loads(capsys.readouterr().out)["frontier"]
        assert fr and all({"and_count", "and_depth", "ancillas"} <= set(e) for e in fr)
        assert synth.main(["history", tid, "--json"]) == 0
        capsys.readouterr()
    assert synth.main(["verify", "baseline-arith-mod-mul-12b-win4", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["passed"]


def test_arithmetic_targets_are_eps_dominance_boxes(capsys):
    """On the arithmetic track a box is at or under its witness on all three axes and the bar under it on one, and
    every corner of a box marked sure is a significant record against the significance points."""
    assert synth.main(["targets", "arithmetic.rsqrt-10b", "--json"]) == 0
    cells = json.loads(capsys.readouterr().out)["tasks"][0]["cells"]
    points = synth.significance_points("arithmetic.rsqrt-10b", synth._scan_task_entries(
        ROOT, task_id="arithmetic.rsqrt-10b")["arithmetic.rsqrt-10b"])
    by_id = {p["submission_id"]: frontier.vector(p) for p in points}
    seen = 0
    for cell in cells.values():
        for box in cell["significant"]:
            w = by_id[box["witness"]]
            corner = (box["max_and_count"], box["max_and_depth"], box["max_ancillas"])
            assert all(c <= x for c, x in zip(corner, w)) and sum(c < x for c, x in zip(corner, w)) == 1
            cand = {"submission_id": "x", "passed": True,
                    "resources": dict(zip(frontier.ARITHMETIC_AXES, corner))}
            verdict = frontier.significance_verdict(cand, points, "0.05")
            if box["sure"]:
                assert verdict["is_significant"], box
                seen += 1
    assert seen
    assert synth.main(["targets", "arithmetic.rsqrt-10b"]) == 0
    assert "anc<=" in capsys.readouterr().out


def test_new_writes_an_arithmetic_entry(sandbox, tmp_path, capsys):
    import arithmetic
    task, _ = verify.load_task(ARITH)
    parsed = arithmetic.parse((ROOT / "submissions" / "baseline-arith-mod-mul-12b-win4" / "circuit.txt").read_text())
    src = tmp_path / "arith.json"
    ops = [list(op) for op in parsed["ops"]]
    src.write_text(json.dumps({"qubits": parsed["n_qubits"], "input": parsed["input"], "output": parsed["output"],
                               "ops": ops}))
    argv = ["new", ARITH, "arith-entry", "--arithmetic", str(src), "--author", "someone", "--method", "windowed",
            "--training-regime", "general", "--tag", "qrom-lookup"]
    assert synth.main(argv) == 0
    d = sandbox / "submissions" / "arith-entry"
    assert (d / "circuit.txt").read_text() == parsed["text"]
    assert verify.verify_submission_dir(d)["passed"]
    capsys.readouterr()
    # A gate list is no arithmetic entry, and --arithmetic is for the arithmetic track only.
    with pytest.raises(SystemExit, match="arithmetic task"):
        synth.main(["new", ARITH, "arith-2", "--gates", str(src), "--author", "a", "--method", "m",
                    "--training-regime", "general"])
    with pytest.raises(SystemExit, match="not an arithmetic task"):
        synth.main(["new", SMOKE, "arith-3", "--arithmetic", str(src), "--author", "a", "--method", "m",
                    "--training-regime", "general"])
