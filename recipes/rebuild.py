"""Rebuild entries from their recipes and compare them with the committed circuits, byte for byte.

    uv run --frozen --group dev python recipes/rebuild.py [<id> ...]

A recipe is recipes/<id>.py for the entry submissions/<id>/. See recipes/README.md.
"""

import hashlib
import json
import pathlib
import runpy
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "baselines"), str(ROOT / "verify")]
import arithmetic  # noqa: E402
import baselines  # noqa: E402
import be_recipe  # noqa: E402
import block_encoding  # noqa: E402
import verify  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def recipe_ids():
    return sorted(p.stem for p in HERE.glob("*.py") if p.name != pathlib.Path(__file__).name)


def build(path):
    """(task, what the recipe at `path` builds).

    A recipe's `build(task, baselines, synth)` may return:
    - `(n_qubits, gates)` for a synthesis-circuit task;
    - a `baselines.certified.Formula` for a bound-checked task;
    - `("arithmetic", n_qubits, inp, out, ops)` for an arithmetic task;
    - `("block-encoding", circuit, declaration)` for a block-encoding gate list;
    - `("be-recipe", declaration, layout, data)` for a block-encoding recipe;
    - a canonical ASCII `str` already serialized for `circuit.txt`.
    """
    recipe = runpy.run_path(str(path))
    task, _ = verify.load_task(recipe["TASK"])
    # A fresh synthesizer each time: its cache can make a word depend on the angles asked for before.
    return task, recipe["build"](task, baselines, baselines.GridSynth())


def dumps(task, built):
    """The text of circuit.txt for what a recipe built."""
    if isinstance(built, str):
        return built
    if isinstance(built, baselines.certified.Formula):  # a task checked by a bound
        return baselines.certified.dumps(task["id"], built)
    if isinstance(built, tuple) and built:
        kind = built[0]
        if kind == "arithmetic":
            _, n_qubits, inp, out, ops = built
            return arithmetic.format_circuit(task["id"], n_qubits, inp, out, ops)
        if kind == "block-encoding":
            _, circuit, declaration = built
            return block_encoding.dumps(task["id"], circuit, declaration)
        if kind == "be-recipe":
            _, declaration, layout, data = built
            return be_recipe.dumps(task["id"], declaration, layout, data)
    n_qubits, gates = built
    return verify.dumps_circuit(task["id"], n_qubits, gates)


def rebuild(sid):
    """The text of circuit.txt as the entry's recipe builds it."""
    return dumps(*build(HERE / f"{sid}.py"))


def matches(sid):
    rebuilt = rebuild(sid).encode("ascii")
    sub_dir = ROOT / "submissions" / sid
    circuit_path = sub_dir / verify.CIRCUIT_FILE
    if circuit_path.is_file():
        return rebuilt == circuit_path.read_bytes()
    env_path = sub_dir / verify.ENVELOPE_FILE
    if env_path.is_file():
        env = json.loads(env_path.read_text(encoding="utf-8"))
        art = env.get("artifact") or {}
        if art.get("blob") and art.get("sha256"):
            return hashlib.sha256(rebuilt).hexdigest() == art["sha256"]
    return False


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
