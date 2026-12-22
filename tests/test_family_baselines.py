"""Family baselines: tuned one member at a time, written from the printed recipes, and rebuilt byte for byte."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "baselines")]
import baselines  # noqa: E402
import verify  # noqa: E402

FID = "lattice-evolution.hubbard-chain-t0.97-eps1e-3"


@pytest.fixture
def small_family(monkeypatch):
    """The Hubbard draft family, cut to its two smallest members to keep this quick."""
    suite = verify.load_suite()
    family = next(f for f in suite["families"] if f["id"] == FID)
    family = {**family, "members": [{**m, "scored": True} for m in family["members"][:2]]}
    sid = "baseline-hubbard-chain-suzuki4-even-odd-hopping"
    suite = {**suite, "families": [family], "baselines": [*suite["baselines"], sid]}
    monkeypatch.setattr(verify, "load_suite", lambda: suite)
    return sid


def test_recipes_from_separate_runs_make_one_baseline(small_family, tmp_path, monkeypatch, capsys):
    logs = [tmp_path / "4q.log", tmp_path / "6q.log"]
    baselines.run_family(FID, [4], None, "x", ["4q"], out=tmp_path)
    logs[0].write_text(capsys.readouterr().out)
    # What the same command printed for 6q, which takes longer to tune.
    logs[1].write_text("RECIPE " + json.dumps({"family": FID, "order": 4, "grouping": "even-odd-hopping", "6q": {
        "steps": 3, "rotation_precision": 1.2576302937294422e-05}}) + "\n")
    assert not (tmp_path / small_family).exists()

    baselines.family_from_recipes(FID, logs[:1], "0" * 40, out=tmp_path)
    assert "no recipe for 6q" in capsys.readouterr().out and not (tmp_path / small_family).exists()

    baselines.family_from_recipes(FID, logs, "0" * 40, out=tmp_path)
    d = tmp_path / small_family
    receipt = verify.verify_submission_dir(d)
    assert receipt["passed"] and receipt["baseline"], receipt["reason"]
    limit = baselines.MAX_ERROR_OVER_EPSILON * verify.load_suite()["epsilon"]
    assert all(m["error"]["achieved_error"] <= limit for m in receipt["members"].values())
    # The figures the tuner printed are the verifier's.
    res = receipt["members"]["4q"]["resources"]
    assert f"T={res['t_count']} D={res['t_depth']}" in logs[0].read_text()

    monkeypatch.setattr(baselines, "SUBMISSIONS", tmp_path)
    baselines.rebuild([small_family])
    env = json.loads((d / verify.ENVELOPE_FILE).read_text())
    env["recipe"]["members"]["4q"]["steps"] += 1
    (d / verify.ENVELOPE_FILE).write_text(json.dumps(env))
    with pytest.raises(SystemExit, match="no longer reproduce"):
        baselines.rebuild([small_family])
