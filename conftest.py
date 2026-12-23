"""Put the repository's script directories on the import path for the tests, and split them over CI runners."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
for sub in ("verify", "baselines", "suite/generate", "tests", "site"):
    sys.path.insert(0, str(ROOT / sub))

import shards  # noqa: E402

DURATIONS = ROOT / "tests" / "durations.json"


def pytest_addoption(parser):
    parser.addoption("--shard", type=shards.shard_arg, metavar="K/N",
                     help="run only part K of the N parts the tests are split into")


def shard_units(nodeids, seconds):
    """({nodeid: unit}, {unit: seconds}): a test listed in `seconds` is a unit of its own, the rest of a file is one.

    Keeping a file together lets its tests share their module fixtures.
    """
    unit = {i: i if i in seconds else i.split("::", 1)[0] for i in nodeids}
    return unit, {u: seconds.get(u, 1.0) for u in unit.values()}


def pytest_collection_modifyitems(config, items):
    shard = config.getoption("--shard")
    if shard is None:
        return
    k, n = shard
    unit, weights = shard_units([item.nodeid for item in items], json.loads(DURATIONS.read_text()))
    mine = shards.split(weights, n)[k - 1]
    config.hook.pytest_deselected(items=[item for item in items if unit[item.nodeid] not in mine])
    items[:] = [item for item in items if unit[item.nodeid] in mine]
