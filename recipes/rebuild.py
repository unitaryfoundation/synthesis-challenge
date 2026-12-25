"""Rebuild entries from their recipes and compare them with the committed circuits, byte for byte.

    uv run --frozen --group dev python recipes/rebuild.py [<id> ...]

A recipe is recipes/<id>.py for the entry submissions/<id>/. See recipes/README.md.
"""

import pathlib
import runpy
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "baselines"), str(ROOT / "verify")]
import baselines  # noqa: E402
import verify  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def recipe_ids():
    return sorted(p.stem for p in HERE.glob("*.py") if p.name != pathlib.Path(__file__).name)


def build(path):
    """(task, what the recipe at `path` builds): (n_qubits, gates), or a formula for a task checked by a bound."""
    recipe = runpy.run_path(str(path))
    task, _ = verify.load_task(recipe["TASK"])
    # A fresh synthesizer each time: its cache can make a word depend on the angles asked for before.
    return task, recipe["build"](task, baselines, baselines.GridSynth())


def dumps(task, built):
    """The text of circuit.txt for what a recipe built."""
    if isinstance(built, baselines.certified.Formula):  # a task checked by a bound
        return baselines.certified.dumps(task["id"], built)
    n_qubits, gates = built
    return verify.dumps_circuit(task["id"], n_qubits, gates)


def rebuild(sid):
    """The text of circuit.txt as the entry's recipe builds it."""
    return dumps(*build(HERE / f"{sid}.py"))


def matches(sid):
    return rebuild(sid).encode("ascii") == (ROOT / "submissions" / sid / verify.CIRCUIT_FILE).read_bytes()


def main(argv):
    unknown = sorted(set(argv) - set(recipe_ids()))
    if unknown:
        raise SystemExit(f"no recipe for {', '.join(unknown)}")
    failed = 0
    for sid in argv or recipe_ids():
        same = matches(sid)
        failed += not same
        print(f"{sid}: {'reproduced' if same else 'DIFFERS'}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
