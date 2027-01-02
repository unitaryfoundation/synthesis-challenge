"""Fast, offline pre-commit check for staged submission files.

Runs in well under a second under plain python3 (stdlib only, no numpy/scipy,
no network) on every commit when `.githooks/` is installed via
`python cli/synth.py hooks`.

For staged files under `submissions/`, checks:
  1. Only one `submissions/<id>/` directory is touched and paths are well-placed
     (`submission.json` and circuit files, see `layout.py`).
  2. Staged `submission.json` is valid UTF-8 and in canonical JSON format, with
     a pointer to `python cli/synth.py format`.
  3. Each staged circuit satisfies the strict canonical `synthesis-circuit 2`
     grammar, mixtures included (whether its task takes them is the verifier's check),
     and is at most 2 MB, the in-git cap of verify/check_added_blobs.py: a larger
     circuit is given by hash instead.

  4. No staged change deletes or edits a file that already exists on the base
     branch (`origin/main` by default): entries are never edited.

Commits that stage nothing under `submissions/` pass immediately, and so do
merge commits (a merge of main brings in other entries by design).
"""

import argparse
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import certified  # noqa: E402
import check_submission_scope as scope  # noqa: E402
import check_submissions_format as fmt  # noqa: E402
import layout  # noqa: E402
import mixtures  # noqa: E402

# Kept in sync with verify/verify.py so this hook stays stdlib-only and fast.
CIRCUIT_MAGIC = "synthesis-circuit 2"
RZ_MAGIC = "synthesis-circuit-rz 1"
MAX_CIRCUIT_BYTES = 8 * 1024 * 1024
# A block-encoding entry: a gate list, or a recipe of up to 16 MiB (verify/block_encoding.py, verify/be_recipe.py).
BLOCK_MAGIC, RECIPE_MAGIC = "synthesis-block-encoding 1", "synthesis-block-encoding-recipe 1"
MAX_RECIPE_BYTES = 16 * 1024 * 1024
# The in-git cap of a circuit, verify/check_added_blobs.py::MAX_CIRCUIT_BYTES (issue #484): apart from the two caps
# above, which say what the verifier reads, it says what a commit may add. A larger circuit is given by hash.
MAX_GIT_CIRCUIT_BYTES = 2_000_000
MAX_PARSED_GATES = 1_000_000
TASK_ID_RE = re.compile(r"[a-z0-9][a-z0-9.-]{0,199}")
_INDEX = r"(0|[1-9][0-9]{0,2})"
QUBITS_RE = re.compile(r"qubits " + _INDEX)
RUN_RE = layout.RUN_RE  # letters, and mixtures for the tasks that take them
RZ_TOKEN_RE = re.compile(r"[HSsXYZ]|R\([^()]{0,64}\)")
RZ_RUN_RE = re.compile(_INDEX + r" ((?:[HSsXYZ]|R\([^()]{0,64}\))+)")
ANGLE_RE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:e-?[0-9]+)?")
CLIFFORD_ANGLE_TOL = 1e-12
GATE_2Q_RE = re.compile(r"(CNOT|CZ) " + _INDEX + " " + _INDEX)
GATE_LETTER = {"H": "H", "S": "S", "Sdg": "s", "X": "X", "Y": "Y", "Z": "Z", "T": "T", "Tdg": "t"}
LETTER_GATE = {v: k for k, v in GATE_LETTER.items()}


def _git(root, *args, binary=False):
    return subprocess.run(
        ["git", "-C", root, *args],
        check=True,
        capture_output=True,
        text=not binary,
    ).stdout


def staged_submission_files(root):
    """Return (all_staged_subs, present_staged_subs) under submissions/, or None on git error."""
    try:
        all_out = _git(root, "diff", "--cached", "-z", "--name-only", "--no-renames", "--", "submissions/")
        live_out = _git(
            root, "diff", "--cached", "-z", "--name-only", "--no-renames", "--diff-filter=ACMRTUX", "--", "submissions/"
        )
    except Exception as e:
        print(f"pre-commit: could not inspect git index: {e}; failing closed")
        return None
    all_subs = [p for p in all_out.split("\0") if p]
    live_subs = [p for p in live_out.split("\0") if p]
    return all_subs, live_subs


def in_merge(root):
    """True while a merge is being concluded: its commit legitimately brings in other entries."""
    try:
        _git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD")
        return True
    except Exception:
        return False


def on_base(root, base, rel):
    """True if `rel` exists on `base`; False if not, or if `base` is unknown (no remote fetched yet)."""
    try:
        _git(root, "cat-file", "-e", f"{base}:{rel}")
        return True
    except Exception:
        return False


def staged_blob(root, rel):
    """Return staged bytes for `rel`, or None on git error."""
    try:
        return _git(root, "show", f":{rel}", binary=True)
    except Exception as e:
        print(f"pre-commit: could not read staged {rel}: {e}")
        return None


def _angle_problem(text):
    """None if `text` is a canonical RZ angle, else a reason (verify.parse_angle, without the hint)."""
    if not ANGLE_RE.fullmatch(text):
        return f"angle {text!r} is not a plain decimal number"
    theta = float(text)
    if not -math.pi < theta <= math.pi:
        return f"angle {text} is outside (-pi, pi]"
    if abs(math.remainder(theta, math.pi / 2)) <= CLIFFORD_ANGLE_TOL:
        return f"angle {text} is a multiple of pi/2 to within 1e-12: write it as a Clifford gate"
    return None if repr(theta) == text else f"angle {text} must be written {theta!r}"


def _mixture_problem(token):
    """None if `token` is a mixture in its one spelling, else a reason (verify/mixtures.py)."""
    try:
        mixtures.parse(token)
    except ValueError as e:
        return str(e)
    return None


def _dumps_canonical(magic, task_id, n_qubits, gates):
    pending = {}
    out = []  # (layer, smallest qubit, text), as in verify.dumps_circuit
    layer = [0] * n_qubits
    for g in gates:
        if len(g) == 2:
            pending.setdefault(g[1], []).append(g[0])
            continue
        name, a, b = g
        if name == "CZ" and a > b:
            a, b = b, a
        runs = "".join(f"{q} {''.join(pending.pop(q))}\n" for q in (a, b) if pending.get(q))
        layer[a] = layer[b] = max(layer[a], layer[b]) + 1
        out.append((layer[a], min(a, b), f"{runs}{name} {a} {b}\n"))
    if magic == RZ_MAGIC:
        out.sort(key=lambda block: block[:2])
    body = "".join(text for _, _, text in out)
    body += "".join(f"{q} {''.join(pending[q])}\n" for q in sorted(pending) if pending[q])
    return f"{magic}\ntask {task_id}\nqubits {n_qubits}\n{body}"


def check_circuit_bytes(raw: bytes):
    """Return None if `raw` is a canonical file in either circuit format, else a reason string."""
    cap = MAX_RECIPE_BYTES if raw.startswith(RECIPE_MAGIC.encode() + b"\n") else MAX_CIRCUIT_BYTES
    if len(raw) > cap:
        return f"the file is {len(raw)} bytes, over the {cap}-byte cap"
    if not raw.isascii():
        return "the file must be ASCII"
    if b"\r" in raw:
        return "the file must use LF line endings"
    if not raw.endswith(b"\n"):
        return "the file must end with a newline"
    text = raw.decode("ascii")
    lines = text[:-1].split("\n")
    if len(lines) < 3:
        return "the file needs the three header lines"
    if lines[0] in ("synthesis-arithmetic 1", "synthesis-arithmetic 2"):
        import arithmetic
        try:
            arithmetic.parse(text)
        except arithmetic.Refused as e:
            return str(e)
        return None
    if lines[0] in (BLOCK_MAGIC, RECIPE_MAGIC):  # a block encoding: its grammar, where its parser can load
        try:
            import be_recipe
            import block_encoding
        except ImportError:  # numpy or mpmath missing: the pull-request checks parse it
            return None
        try:
            (block_encoding.parse if lines[0] == BLOCK_MAGIC else be_recipe.parse)(text)
        except block_encoding.Refused as e:
            return str(e)
        return None
    if lines[0] in certified.MAGICS:  # a formula, for a task that is checked by a bound
        try:
            certified.parse(text, "the file")
        except ValueError as e:
            return str(e)
        return None
    rz = lines[0] == RZ_MAGIC
    if lines[0] != CIRCUIT_MAGIC and not rz:
        return f"line 1: expected {CIRCUIT_MAGIC!r}, or {RZ_MAGIC!r} for a Clifford+Rz task"
    task_id = lines[1][5:] if lines[1].startswith("task ") else ""
    if not lines[1].startswith("task ") or not TASK_ID_RE.fullmatch(task_id):
        return "line 2: expected 'task <task id>'"
    m = QUBITS_RE.fullmatch(lines[2])
    if not m:
        return "line 3: expected 'qubits <count>'"
    n_qubits = int(m.group(1))
    gates = []
    for i, line in enumerate(lines[3:], start=4):
        g = (RZ_RUN_RE if rz else RUN_RE).fullmatch(line)
        if g:
            q = int(g.group(1))
            if q >= n_qubits:
                return f"line {i}: qubit {q} is not below the qubit count {n_qubits}"
            letters = (RZ_TOKEN_RE.findall(g.group(2)) if rz else
                       mixtures.RUN_TOKEN_RE.findall(g.group(2)) if "{" in g.group(2) else g.group(2))
            if len(gates) + len(letters) > MAX_PARSED_GATES:
                return f"line {i}: more than {MAX_PARSED_GATES} gates"
            why = next(filter(None, (_mixture_problem(c) if c[0] == "{" else _angle_problem(c[2:-1])
                                     for c in letters if len(c) > 1)), None)
            if why:
                return f"line {i}: {why}"
            gates.extend((c, q) for c in letters)
            continue
        g = GATE_2Q_RE.fullmatch(line)
        if g:
            a, b = int(g.group(2)), int(g.group(3))
            if a >= n_qubits or b >= n_qubits or a == b:
                return f"line {i}: invalid two-qubit targets ({a}, {b})"
            if len(gates) + 1 > MAX_PARSED_GATES:
                return f"line {i}: more than {MAX_PARSED_GATES} gates"
            gates.append((g.group(1), a, b))
            continue
        return f"line {i}: neither a run of pinned single-qubit gates nor a two-qubit gate: {line[:40]!r}"
    canonical = _dumps_canonical(lines[0], task_id, n_qubits, gates)
    if canonical != text:
        want = canonical.split("\n")
        i = next(k for k, (x, y) in enumerate(zip(lines + [""], want)) if x != y) + 1
        return f"line {i}: not in canonical form; expected {want[i - 1][:40]!r}"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fast pre-commit check for staged submission files.")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--base", default="origin/main", help="branch whose existing entries may not be edited")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    if in_merge(root):
        print("pre-commit: merge in progress; skipping the submission check")
        return 0

    staged = staged_submission_files(root)
    if staged is None:
        return 1
    all_subs, live_subs = staged
    if not all_subs:
        return 0

    problems = []
    bad = scope.misplaced(all_subs)
    if bad:
        for p in bad:
            problems.append(f"{p}: must be submissions/<id>/submission.json or submissions/<id>/circuit.txt "
                            "(circuit.<member>.txt for a family) with lowercase [a-z0-9-] id")

    ids = sorted({scope.submission_id(p) for p in all_subs if scope.submission_id(p)})
    if len(ids) > 1:
        problems.append("commit touches more than one submission directory: "
                        + ", ".join(f"submissions/{i}/" for i in ids)
                        + " (submit one per PR)")

    for rel in all_subs:
        if on_base(root, args.base, rel):
            problems.append(f"{rel}: already exists on {args.base}; entries are never edited or deleted, "
                            "add a new submissions/<id>/ instead")

    for rel in live_subs:
        name = os.path.basename(rel)
        if name != scope.ENVELOPE_FILE and not layout.is_circuit(name):
            continue
        raw = staged_blob(root, rel)
        if raw is None:
            problems.append(f"{rel}: could not read staged contents")
            continue
        if name == scope.ENVELOPE_FILE:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as e:
                problems.append(f"{rel}: not valid UTF-8 ({e})")
                continue
            why = fmt.check_text(text)
            if why:
                problems.append(f"{rel}: {why} — run `python cli/synth.py format` and re-stage")
        else:
            why = check_circuit_bytes(raw)
            if why:
                problems.append(f"{rel}: {why}")
            elif len(raw) > MAX_GIT_CIRCUIT_BYTES:
                problems.append(f"{rel}: {len(raw):,} bytes, over the {MAX_GIT_CIRCUIT_BYTES:,}-byte cap for a "
                                "committed circuit; a larger circuit is given by hash (SUBMIT.md, \"A circuit over 2 MB is given by hash\")")

    if problems:
        print("pre-commit check failed for staged submission files:")
        for msg in problems:
            print(f"  - {msg}")
        print("Fix and re-stage, or skip once with `git commit --no-verify`.")
        return 1
    print(f"pre-commit ok ({len(live_subs)} staged submission file(s) in submissions/{ids[0]}/)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
