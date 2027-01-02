"""The split of the tests and of the compatibility sweep over parallel CI jobs, and the check that joins them."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

import shards
import verify_changed

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github" / "workflows" / "pr-checks.yml").read_text()


def job(name):
    return re.split(r"\n  (?=[a-z]+:\n)", WORKFLOW.split(f"\n  {name}:\n", 1)[1], maxsplit=1)[0]


def matrix(name):
    cmd = {
        "unit": ["--mode", "unit", "--jobs", "1", "--target-seconds", "720", "--min-shards", "3", "--max-shards", "12"],
        "sweep": ["--mode", "sweep", "--jobs", "4", "--target-seconds", "360", "--min-shards", "3", "--max-shards", "12"],
        "heavy": ["--mode", "heavy", "--jobs", "1", "--min-shards", "2", "--max-shards", "6"],
    }[name]
    out = subprocess.run([sys.executable, str(ROOT / "verify" / "shards.py"), *cmd],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["shard"]


def collect(*args):
    """{node ids} pytest would run, from a fresh process: each CI job splits the tests on its own."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
                         cwd=ROOT, capture_output=True, text=True)
    ids = [line for line in out.stdout.splitlines() if "::" in line]
    assert out.returncode == 0 and len(ids) == len(set(ids)), out.stdout[-2000:] + out.stderr[-2000:]
    return set(ids)


@pytest.mark.parametrize("name", ["unit", "sweep", "heavy"])
def test_the_workflow_runs_every_shard_once(name):
    listed = matrix(name)
    assert listed == [f"{k}/{len(listed)}" for k in range(1, len(listed) + 1)]
    assert f"matrix: ${{{{ fromJSON(needs.scope.outputs.{name}_matrix) }}}}" in job(name)
    assert "--shard ${{ matrix.shard }}" in job(name) and "fail-fast: false" in job(name)


def test_shard_count_scales_to_budget_and_caps():
    weights = {f"t{i}": 200.0 for i in range(10)}
    n = shards.shard_count(weights, target_seconds=600.0, min_shards=2, max_shards=12)
    parts = shards.split(weights, n)
    assert max(sum(weights[k] for k in p) for p in parts) <= 600.0
    assert shards.shard_count(weights, target_seconds=1.0, min_shards=2, max_shards=5) == 5
    assert shards.shard_count({}, target_seconds=600.0, min_shards=2, max_shards=5) == 2


def test_every_test_runs_in_exactly_one_shard():
    listed = matrix("unit")
    with ThreadPoolExecutor(2) as pool:
        everything, *parts = pool.map(lambda a: collect(*a), [[], *(["--shard", s] for s in listed)])
    assert set().union(*parts) == everything and sum(map(len, parts)) == len(everything)
    # A file of tests that pytest does not collect (a wrong name or directory) would be in no shard.
    sources = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.py"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
    with_tests = {p for p in sources if p and (ROOT / p).is_file()
                  and re.search(r"^(def|class) [Tt]est", (ROOT / p).read_text(), re.M)}
    assert with_tests == {i.split("::")[0] for i in everything}


def test_the_measured_durations_only_name_what_exists():
    """A stale key does no harm to the split, but it no longer balances anything."""
    for key, seconds in json.loads((ROOT / "tests" / "durations.json").read_text()).items():
        path, _, test = key.partition("::")
        assert seconds > 0 and (ROOT / path).is_file(), key
        assert not test or f"def {test.split('[')[0]}(" in (ROOT / path).read_text(), key


def test_every_committed_submission_is_swept_in_exactly_one_shard(monkeypatch, capsys):
    monkeypatch.setattr(verify_changed.verify, "verify_submission_dir", lambda d, **kw: {"passed": False, "reason": "-"})
    swept = []
    # The sweep shards leave out the heavy tasks' entries, which the heavy jobs verify (--heavy only).
    for job_name, heavy in (("sweep", []), ("heavy", ["--heavy", "only"])):
        for s in matrix(job_name):
            verify_changed.main(["--root", str(ROOT), "--all", "--shard", s, *heavy])
            swept += re.findall(r"^FAIL  (\S+):", capsys.readouterr().out, re.M)
    assert sorted(swept) == verify_changed.all_submission_ids(ROOT)


def test_a_shard_with_a_failing_submission_fails(tmp_path, capsys):
    for sid in ("a", "b"):
        (tmp_path / "submissions" / sid).mkdir(parents=True)
    assert [verify_changed.main(["--root", str(tmp_path), "--all", "--shard", s]) for s in ("1/3", "2/3", "3/3")] \
        == [1, 1, 0]
    assert "nothing to verify" in capsys.readouterr().out


def test_the_split_is_complete_disjoint_balanced_and_independent_of_order():
    weights = {f"k{i}": (i * 7919) % 31 for i in range(100)}
    parts = shards.split(weights, 3)
    assert sorted(k for p in parts for k in p) == sorted(weights)
    totals = [sum(weights[k] for k in p) for p in parts]
    assert max(totals) - min(totals) <= max(weights.values())
    assert shards.split(dict(reversed(weights.items())), 3) == parts


@pytest.mark.parametrize("bad", ["0/3", "4/3", "1", "1/3/3", "a/b", "1/0", "-1/3", ""])
def test_a_malformed_shard_is_refused(bad):
    with pytest.raises(argparse.ArgumentTypeError):
        shards.shard_arg(bad)


def test_a_shard_of_the_added_submissions_is_refused(capsys):
    """The trusted verifier of the `checks` job must never judge only a part of a pull request."""
    with pytest.raises(SystemExit):
        verify_changed.main(["--root", ".", "--shard", "1/3"])
    assert "--shard needs --all" in capsys.readouterr().err


@pytest.mark.parametrize("budget, warned", [("900", False), ("-1", True)])
@pytest.mark.parametrize("verdict", [0, 1])
def test_a_sweep_over_its_time_budget_warns_and_keeps_its_verdict(tmp_path, budget, warned, verdict):
    script = "\n".join(line[10:] for line in job("sweep").split("        run: |\n", 1)[1].splitlines()
                       if line.startswith(" " * 10)).replace("${{ matrix.shard }}", "1/3")
    uv = tmp_path / "uv"
    uv.write_text(f'#!/bin/sh\n[ "$1" = sync ] || exit {verdict}\n')
    uv.chmod(0o755)
    env = {"PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "BUDGET_SECONDS": budget}
    p = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
    assert (p.returncode, "::warning::" in p.stdout) == (verdict, warned), p.stdout + p.stderr


RESULTS = ("success", "failure", "cancelled", "skipped")
FLAGS = ("true", "false", "")
# (data only, metadata only, sweep needed, scope, metadata, unit, sweep, heavy): a data-only pull request runs
# no test job, a metadata-only one runs only the metadata tests, any other runs the unit shards, and the heavy
# job runs exactly when the sweep does. Every other combination, a cancelled or skipped job included, fails.
PASSING = {("true", "false", "false", "success", "skipped", "skipped", "skipped", "skipped"),
           ("false", "true", "false", "success", "success", "skipped", "skipped", "skipped"),
           ("false", "false", "false", "success", "skipped", "success", "skipped", "skipped"),
           ("false", "false", "true", "success", "skipped", "success", "success", "success")}
NEEDED = ("DATA_ONLY", "METADATA_ONLY", "SWEEP_NEEDED", "SCOPE", "METADATA", "UNIT", "SWEEP", "HEAVY")


def _required_check_verdicts(script, cases, site_smoke="success", generated_docs=None):
    """Run the tests job's script once per case, each in a subshell of one bash process, and return which pass.

    The generated-docs job runs exactly when the unit shards do, so by default its result is the unit result.
    """
    driver = [f"check() {{\nset -e\n{script}\n}}", f"SITE_SMOKE={site_smoke}"]
    docs = f"GENERATED_DOCS='{generated_docs}'" if generated_docs else 'GENERATED_DOCS="$UNIT"'
    for case in cases:
        driver.append(" ".join(f"{k}='{v}'" for k, v in zip(NEEDED, case)) + f"; {docs}"
                      + '; out=$(check); rc=$?; case "$out" in *"FAIL: the "*) f=1 ;; *) f=0 ;; esac; echo "$rc $f"')
    p = subprocess.run(["bash", "-s"], input="\n".join(driver) + "\n", env={"PATH": os.environ["PATH"]},
                       capture_output=True, text=True)
    lines = p.stdout.split("\n")[:-1]
    assert p.returncode == 0 and len(lines) == len(cases), p.stdout[-2000:] + p.stderr
    verdicts = {}
    for case, line in zip(cases, lines):
        rc, failed = line.split()
        assert (rc == "0") != (failed == "1"), (case, line)  # a failing verdict always says which job failed
        verdicts[case] = rc == "0"
    return verdicts


def test_the_required_check_passes_only_when_every_job_did_its_part():
    text = job("tests")
    assert "    needs: [scope, metadata, unit, sweep, heavy, site-smoke, generated-docs]\n    if: always()\n" in text
    for name in NEEDED + ("SITE_SMOKE", "GENERATED_DOCS"):
        assert f"          {name}: ${{{{ " in text  # every needed job's result reaches the script
    script = "\n".join(line[10:] for line in text.split("        run: |\n", 1)[1].splitlines())
    cases = [(d, m, t, *r) for d in FLAGS for m in FLAGS for t in FLAGS
             for r in itertools.product(RESULTS, repeat=5)]
    verdicts = _required_check_verdicts(script, cases)
    assert {c for c, ok in verdicts.items() if ok} == PASSING
    assert not any(_required_check_verdicts(script, sorted(PASSING), site_smoke="failure").values())
    assert not any(_required_check_verdicts(script, sorted(PASSING), generated_docs="failure").values())


def test_sweep_cost_uses_system_qubits_for_block_encoding(tmp_path):
    """High-ancilla block-encoding circuits must not swamp sweep shard 1/3 with 2^total_qubits."""
    d_be = tmp_path / "be"
    d_be.mkdir()
    (d_be / "circuit.txt").write_text(
        "synthesis-block-encoding 1\n"
        "qubits 78\n"
        "system 15 16 17 18 19 20 21 22\n"
        "H 0\n"
    )
    d_sim = tmp_path / "sim"
    d_sim.mkdir()
    (d_sim / "circuit.txt").write_text("synthesis-circuit 2\nqubits 8\nH 0\n")
    be_cost = verify_changed.sweep_cost(d_be)
    sim_cost = verify_changed.sweep_cost(d_sim)
    assert be_cost < 10 * sim_cost
    # Also ensure 3-digit qubit counts are matched and capped.
    d_big = tmp_path / "big"
    d_big.mkdir()
    (d_big / "circuit.txt").write_text("synthesis-circuit 2\nqubits 163\nH 0\n")
    big_size = (d_big / "circuit.txt").stat().st_size
    assert verify_changed.sweep_cost(d_big) == big_size * 2 ** 20
