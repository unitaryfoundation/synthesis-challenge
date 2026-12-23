"""The split of the tests and of the compatibility sweep over parallel CI jobs, and the check that joins them."""

import argparse
from concurrent.futures import ThreadPoolExecutor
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
    return re.search(r"^        shard: \[(.+)\]$", job(name), re.M).group(1).split(", ")


def collect(*args):
    """{node ids} pytest would run, from a fresh process: each CI job splits the tests on its own."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
                         cwd=ROOT, capture_output=True, text=True)
    ids = [line for line in out.stdout.splitlines() if "::" in line]
    assert out.returncode == 0 and len(ids) == len(set(ids)), out.stdout[-2000:] + out.stderr[-2000:]
    return set(ids)


@pytest.mark.parametrize("name", ["unit", "sweep"])
def test_the_workflow_runs_every_shard_once(name):
    listed = matrix(name)
    assert listed == [f"{k}/{len(listed)}" for k in range(1, len(listed) + 1)]
    assert "--shard ${{ matrix.shard }}" in job(name) and "fail-fast: false" in job(name)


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
    for s in matrix("sweep"):
        verify_changed.main(["--root", str(ROOT), "--all", "--shard", s])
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
PASSING = {("true", "false", "success", "skipped", "skipped"),
           ("false", "false", "success", "success", "skipped"),
           ("false", "true", "success", "success", "success")}


def test_the_required_check_passes_only_when_every_job_did_its_part():
    text = job("tests")
    assert "    needs: [scope, unit, sweep]\n    if: always()\n" in text
    script = "\n".join(line[10:] for line in text.split("        run: |\n", 1)[1].splitlines())
    cases = [(d, t, s, u, w) for d in ("true", "false", "") for t in ("true", "false", "")
             for s in RESULTS for u in RESULTS for w in RESULTS]

    def verdict(case):
        env = dict(zip(("DATA_ONLY", "TRUSTED_CHANGED", "SCOPE", "UNIT", "SWEEP"), case), PATH=os.environ["PATH"])
        p = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
        assert (p.returncode == 0) != ("FAIL: the " in p.stdout), p.stdout + p.stderr
        return p.returncode == 0
    with ThreadPoolExecutor(4) as pool:
        assert {c for c, ok in zip(cases, pool.map(verdict, cases)) if ok} == PASSING
