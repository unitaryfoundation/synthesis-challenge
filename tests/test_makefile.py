"""The Makefile's default goal prints help, and its read-only targets pass their options to cli/synth.py."""

import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def _stub(tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    (tmp_path / "cli").mkdir()
    (tmp_path / "cli" / "synth.py").write_text("import sys\nprint('ARGV:' + ' '.join(sys.argv[1:]))\n")


def _make(tmp_path, *args):
    return subprocess.run(["make", "-s", *args], cwd=tmp_path, capture_output=True, text=True, timeout=60)


def test_bare_make_prints_help_and_runs_nothing(tmp_path):
    _stub(tmp_path)
    proc = _make(tmp_path)
    assert proc.returncode == 0
    assert "ARGV:" not in proc.stdout
    for target in ("help", "tasks", "frontier", "targets", "recent", "negatives", "test", "verify", "preflight"):
        assert f"make {target}" in proc.stdout, target


@pytest.mark.parametrize("args, argv", [
    (["tasks"], "tasks"),
    (["tasks", "JSON=1"], "tasks --json"),
    (["frontier", "TASK=a.b"], "frontier a.b"),
    (["targets"], "targets"),
    (["targets", "TASK=a.b", "JSON=1"], "targets a.b --json"),
    (["recent", "LIMIT=3"], "recent --limit 3"),
    (["negatives"], "negatives"),
    (["negatives", "TASK=a.b"], "negatives --task a.b"),
])
def test_read_only_targets_forward_their_options(tmp_path, args, argv):
    _stub(tmp_path)
    proc = _make(tmp_path, *args, "PY=" + sys.executable)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip().split() == ["ARGV:" + argv.split()[0], *argv.split()[1:]]


def test_frontier_needs_a_task(tmp_path):
    _stub(tmp_path)
    proc = _make(tmp_path, "frontier", "PY=" + sys.executable)
    assert proc.returncode != 0
    assert "usage: make frontier TASK=" in proc.stdout


def test_a_missing_uv_stops_with_an_install_hint(tmp_path):
    _stub(tmp_path)
    make = shutil.which("make")
    bare = tmp_path / "bin"
    bare.mkdir()
    for tool in ("sh", "test"):
        found = shutil.which(tool)
        if found:
            (bare / tool).symlink_to(found)
    proc = subprocess.run([make, "-s", "tasks"], cwd=tmp_path, capture_output=True, text=True, timeout=60,
                          env={"PATH": str(bare)})
    assert proc.returncode != 0
    assert "uv is not installed" in proc.stderr and "astral.sh/uv" in proc.stderr
