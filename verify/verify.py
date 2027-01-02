"""Trusted static verifier (Tier 1) for the Synthesis Challenge.

A submission is DATA, never executable code: a directory submissions/<id>/
holding submission.json (the common envelope) and circuit.txt (the circuit,
one gate per line). The verifier:
  0. Reads both files strictly. circuit.txt must follow the grammar exactly
     (ASCII, LF, a three-line header, one gate per line, no blank lines,
     comments or stray spaces). Its SHA-256 identifies the file.
     submission.json is standard JSON only (no duplicate keys, NaN or Infinity,
     bounded nesting) and must name this directory, this task and this
     circuit's hash. Only regular files under the size caps are read. Every
     rejection, including an unknown task id, yields a receipt. An entry
     whose submission.json gives the circuit by hash ("blob": true) commits
     no circuit.txt: its bytes are the file suite/blobs.json pins under that
     hash, fetched and checked by verify/blobs.py (read_entry_circuit).
  1. Checks task manifest integrity (SHA-256). A manifest mismatch is a fault in
     trusted files, not in the submission, and raises.
  2. Parses and validates the submitted circuit strictly against the pinned
     unitary Clifford+T gate set, qubit bounds, and the task's gate-count cap.
     Any resource figures a submission declares are ignored.
  3. Computes exact integer FT resources (T-count, T-depth by the pinned counter
     definition: each qubit carries a counter, T/Tdg increments it,
     a two-qubit gate sets both counters to their maximum, gates are taken in
     submitted order; T-depth is the largest final counter),
     ancillas, Clifford/CNOT counts, total depth) on the raw circuit, plus the
     unranked two-qubit count and depth, Pauli layers (see pauli_layers),
     Toffoli-equivalents (T-count / 4, the measurement-assisted
     Toffoli cost; a unitary Toffoli costs 7 T) and block-level logical
     space-time volume (total qubits x T-count / 4, not qubits x depth).
  4. Evolves the 2^{n_target} clean-ancilla input columns |x>|0^{n_anc}> in
     IEEE-754 complex128. Monomial gates (everything but H) are tracked exactly
     as a permutation with phases in powers of e^{i pi/4}; only 1-qubit runs
     containing H touch the dense state.
  5. Evaluates the exact phase-invariant isometry spectral norm eps_op (which
     automatically penalizes ancilla uncomputation leakage), cross-checks
     empirical unitarity drift ||V^dag V - I||_2, and awards
     `numerically_checked` iff eps_op + m <= epsilon.

A task whose gate_set is "clifford+rz" is checked the same way over Clifford
gates and arbitrary RZ rotations, written in the "synthesis-circuit-rz 1" format
(see parse_circuit). There RZ(q, theta) = diag(e^{-i theta/2}, e^{i theta/2}) takes
the place of T: the ranked figures are the rotation count, the rotation depth
by the same counter rule, and the ancillas. An RZ is diagonal, so its angle is
carried as a phase next to the exact ones and folded in with them. No T-count is
reported, and the two gate sets are never ranked against each other.

A task with "mixtures": true admits mixed-unitary synthesis (verify/mixtures.py).
A run of its circuit may hold a mixture of single-qubit words, written
{n1:word1,n2:word2,...}, one word drawn afresh and independently each time the
circuit runs. Such a circuit is a channel, and is checked as one: the certificate
is B = d(W_hat) + sum_k delta_k, where W_hat is the circuit with mixture k
replaced by the polar factor W_k of its mean, d is the phase-invariant isometry
error above, and delta_k bounds half the diamond distance of mixture k's
averaged channel to W_k. B bounds half the diamond distance of the averaged
channel of the whole circuit, on inputs with clean ancillas, from the target
(see mixture_certificate). The ranked figures are the most any draw can have:
each mixture counts as its element with the most T gates. A mixture on any
other task is refused.

A family entry holds one circuit per member of a family listed in suite.json,
each checked exactly as above. It passes only if every member does, and its
receipt gives the worst figure on each axis at each size.

The margin m = max(floor, drift_factor * drift + per_gate * gates), pinned in
suite.json, is an empirical allowance for complex128 rounding, not a proven
bound on it. The reference unitary expm(-iHt) is cross-checked against an
eigendecomposition when the suite is built (agreement < 1e-12, recorded in
MANIFEST.json) but is not inside m. The check is therefore numerical,
not a machine-checked proof.

A task with "target": "time-ordered" has a Hamiltonian that changes with time, and its target is the
time-ordered exponential, from verify/time_ordered.py. Its truncation errors are bounded by proof and its
rounding by a stated estimate; the sum, recorded in the task file as target_error_bound when the suite is
built, is at least ten times below the floor of m. The circuit side is unchanged.
"""

import argparse
import hashlib
import json
import math
import pathlib
import os
import platform
import re
import stat
import time
from collections import namedtuple
from importlib.metadata import version

import numpy as np
# scipy is imported where it is used (target_unitary and the phase search): it takes about two seconds, and the
# CLI's subcommands that never simulate a circuit should not wait for it.

import be_recipe
import blas_threads
import arithmetic
import block_encoding
import blobs
import certified
import envelope_schema
import frontier
import layout
import mixtures
import time_ordered
from hamiltonian import hamiltonian_matrix

HERE = pathlib.Path(__file__).parent.resolve()
ROOT = HERE.parent
SUITE_DIR = ROOT / "suite"
TASKS_DIR = SUITE_DIR / "tasks"
CHALLENGE_ID = "ft.block-synthesis"
CIRCUIT_FILE = layout.CIRCUIT_FILE
ENVELOPE_FILE = layout.ENVELOPE_FILE
CIRCUIT_KIND = "synthesis-circuit"
FAMILY_KIND = "synthesis-circuit-family"
CLIFFORD_T = "clifford+t"  # a task without a gate_set uses this one
CLIFFORD_RZ = "clifford+rz"
RANKED_AXES = frontier.OBJECTIVES
CIRCUIT_MAGIC = layout.CIRCUIT_MAGIC
ALLOWED_1Q = {"H", "S", "Sdg", "X", "Y", "Z", "T", "Tdg"}
ALLOWED_2Q = {"CNOT", "CZ"}
ALLOWED_GATES = ALLOWED_1Q | ALLOWED_2Q
T_GATES = {"T", "Tdg"}


class Rz(float):
    """The name of an RZ gate in a parsed circuit: its angle, which is never equal to a gate's string name."""

    __slots__ = ()

    def __repr__(self):
        return f"RZ({float(self)!r})"


# An angle this close to a multiple of pi/2 is a Clifford gate and must be written as one.
CLIFFORD_ANGLE_TOL = 1e-12

MAX_CIRCUIT_BYTES = layout.MAX_CIRCUIT_BYTES
# A block-encoding recipe may take twice that (verify/be_recipe.py); every other circuit.txt keeps the cap above.
MAX_RECIPE_BYTES = be_recipe.MAX_FILE_BYTES
BLOCK_ENCODING_TRACK = "block-encoding"
ARITHMETIC_TRACK = "arithmetic"
ARITHMETIC_METHOD = "exhaustive-bit-parallel"
MAX_ENVELOPE_BYTES = 256 * 1024
# Submission ids are lowercase [a-z0-9-], so an id is also a safe directory name.
SUBMISSION_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,127}")
TASK_ID_RE = re.compile(r"[a-z0-9][a-z0-9.-]{0,199}")
# A GitHub handle with its "@": 1-39 letters, digits or single hyphens, no leading or trailing hyphen.
AUTHOR_RE = re.compile(r"@[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")
_INDEX = layout.INDEX
# One letter per single-qubit gate; a lowercase letter is the inverse of its capital.
GATE_LETTER = {"H": "H", "S": "S", "Sdg": "s", "X": "X", "Y": "Y", "Z": "Z", "T": "T", "Tdg": "t"}
LETTER_GATE = {v: k for k, v in GATE_LETTER.items()}
# Gates a parse may expand to before any task cap is known: above every task's
# gate cap, and small enough that a hostile file cannot make the parser build
# millions of gate objects.
MAX_PARSED_GATES = 1_000_000
QUBITS_RE = re.compile(r"qubits " + _INDEX)
RZ_TOKEN_RE = re.compile(r"[HSsXYZ]|R\([^()]{0,64}\)")
RZ_RUN_RE = re.compile(_INDEX + r" ((?:[HSsXYZ]|R\([^()]{0,64}\))+)")
ANGLE_RE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:e-?[0-9]+)?")


def angle_problem(theta):
    """Why a float is not an allowed RZ angle, or None. Angles lie in (-pi, pi], away from multiples of pi/2."""
    if not isinstance(theta, float) or not math.isfinite(theta):
        return "is not a finite float"
    if not -math.pi < theta <= math.pi:
        return "is outside (-pi, pi]"
    if abs(math.remainder(theta, math.pi / 2)) <= CLIFFORD_ANGLE_TOL:
        return "is a multiple of pi/2 to within 1e-12: write it as a Clifford gate, or leave it out if it is 0"
    return None


def parse_angle(text):
    """The angle of an RZ token, accepting only the shortest decimal that gives back the same double."""
    if not ANGLE_RE.fullmatch(text):
        raise ValueError(f"angle {text!r} is not a plain decimal number")
    theta = float(text)
    why = angle_problem(theta)
    if why:
        raise ValueError(f"angle {text} {why}")
    if repr(theta) != text:
        raise ValueError(f"angle {text} must be written {theta!r}, the shortest decimal for the same double")
    return theta


# One circuit format per gate set: its first line, run lines, tokens, and whether
# two-qubit gates on disjoint qubits have one fixed order.
Format = namedtuple("Format", "magic run_re tokens gates_1q fixed_order")
FORMATS = {
    CLIFFORD_T: Format(CIRCUIT_MAGIC, layout.RUN_RE, None, ALLOWED_1Q, False),
    CLIFFORD_RZ: Format("synthesis-circuit-rz 1", RZ_RUN_RE, RZ_TOKEN_RE, ALLOWED_1Q - T_GATES, True),
}


def task_gate_set(task: dict) -> str:
    gate_set = task.get("gate_set", CLIFFORD_T)
    if gate_set not in FORMATS:
        raise RuntimeError(f"{task.get('id')}: unknown gate set {gate_set!r}")
    return gate_set

INV_S2 = 1.0 / math.sqrt(2.0)
G1Q = {
    "H": np.array([[INV_S2, INV_S2], [INV_S2, -INV_S2]], dtype=np.complex128),
    "S": np.array([[1.0, 0.0], [0.0, 1j]], dtype=np.complex128),
    "Sdg": np.array([[1.0, 0.0], [0.0, -1j]], dtype=np.complex128),
    "X": np.array([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128),
    "Y": np.array([[0.0, -1j], [1j, 0.0]], dtype=np.complex128),
    "Z": np.array([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128),
    "T": np.array([[1.0, 0.0], [0.0, np.exp(1j * math.pi / 4.0)]], dtype=np.complex128),
    "Tdg": np.array([[1.0, 0.0], [0.0, np.exp(-1j * math.pi / 4.0)]], dtype=np.complex128),
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    return sha256_bytes(pathlib.Path(path).read_bytes())


VERIFIER_FILES = (
    "verify/verify.py",
    "verify/blas_threads.py",
    "verify/certified.py",
    "verify/arithmetic.py",
    "verify/block_encoding.py",
    "verify/be_recipe.py",
    "verify/be_staged.py",
    "verify/local_blocks.py",
    "verify/hamiltonian.py",
    "verify/frontier.py",
    "verify/layout.py",
    "verify/mixtures.py",
    "verify/time_ordered.py",
    "verify/envelope_schema.py",
    "verify/blobs.py",
    "schemas/submission.schema.json",
    "schemas/block_encoding_declaration.schema.json",  # a block-encoding entry's declaration (block_encoding.py)
    "schemas/PINS.json",
    "suite/suite.json",
    "suite/tasks/MANIFEST.json",
    "suite/blobs.json",
)


def verifier_hashes():
    """SHA-256 of every file whose content can change a verdict, keyed by repository path."""
    return {f: sha256_file(ROOT / f) for f in VERIFIER_FILES}


def load_suite():
    return json.loads((SUITE_DIR / "suite.json").read_text())


def heavy_task_ids(suite=None):
    """The tasks suite.json marks "heavy_check": true, whose check takes tens of minutes and gigabytes (FeMoco).

    Their entries are verified apart, one at a time, by a dedicated CI step with its own time limit
    (verify_changed.py --heavy only; CONTRIBUTING.md, "Time budget"), never inside the shared time budgets of
    the unit tests, the sweep shards or the pull-request verification of other entries.
    """
    suite = load_suite() if suite is None else suite
    return {t["id"] for t in suite["tasks"] if t.get("heavy_check") is True}


def entry_task_id(directory):
    """The task id a submission directory's envelope names first, or None if it cannot be read."""
    raw = _read_regular(pathlib.Path(directory) / ENVELOPE_FILE, MAX_ENVELOPE_BYTES, ENVELOPE_FILE)
    try:
        env = None if isinstance(raw, str) else parse_strict_json(raw)
        tid = env["task_ids"][0]
    except (ValueError, RecursionError, KeyError, IndexError, TypeError):
        return None
    return tid.partition("@")[0] if isinstance(tid, str) else None


def load_task(tid: str):
    """Load a task after checking the pin chain suite.json -> MANIFEST.json -> task file.

    suite.json records MANIFEST.json's SHA-256 and MANIFEST.json records each
    task file's, so a task file cannot change, even together with its
    MANIFEST entry, without also changing suite.json, which every receipt
    hashes. A broken link is a fault in trusted files and raises.

    A task may name a data file by its SHA-256, "data_sha256", which must be pinned in suite/blobs.json; the
    task file pins the hash, so the chain reaches the data too (`task_data`). A task without "terms" takes them
    from that file, except a block-encoding task, whose data file holds its integrals (`block_encoding_target`).
    """
    manifest_path = TASKS_DIR / "MANIFEST.json"
    manifest_digest = sha256_file(manifest_path)
    if manifest_digest != load_suite().get("tasks_manifest_sha256"):
        raise RuntimeError("MANIFEST.json: digest does not match tasks_manifest_sha256 in suite.json")
    manifest = json.loads(manifest_path.read_text())
    if tid not in manifest["tasks"]:
        raise ValueError(f"unknown task id: {tid}")
    tpath = TASKS_DIR / f"{tid}.json"
    if sha256_file(tpath) != manifest["tasks"][tid]["sha256"]:
        raise RuntimeError(f"{tid}.json: digest does not match MANIFEST.json")
    task = json.loads(tpath.read_text())
    if "data_sha256" in task:
        blobs.pin(task["data_sha256"], blob_pins(), role="task-data")  # a hash suite/blobs.json lacks is a fault
        if "terms" not in task and task.get("track") != "block-encoding":
            task["terms"] = _terms_from_data(task)
    return task, manifest_digest


def blob_pins():
    """{SHA-256: pin} of the files kept outside git, from suite/blobs.json (verify/blobs.py)."""
    return blobs.load_pins(SUITE_DIR / "blobs.json")


def task_data(task: dict):
    """The content of the file a task names by its SHA-256 in "data_sha256", in place of a path in the repository.

    The file is pinned in suite/blobs.json and fetched by verify/blobs.py, which checks its size and SHA-256 before
    it is read: {name: read-only array} for an .npz, the parsed object for JSON. None for a task that names none.
    A file that cannot be had raises blobs.BlobError, a RuntimeError: a fault of the store, never a verdict.
    """
    sha = task.get("data_sha256")
    return None if sha is None else blobs.load(sha, blob_pins(), role="task-data")


def _terms_from_data(task: dict):
    """The Pauli terms of a task that gives them in its data file, a JSON object {"terms": [[pauli, coeff], ...]}."""
    data = task_data(task)
    terms = data.get("terms") if isinstance(data, dict) else None
    if (not isinstance(terms, list) or not terms
            or not all(isinstance(t, list) and len(t) == 2 and isinstance(t[0], str)
                       and len(t[0]) == task["system_qubits"] and set(t[0]) <= set("IXYZ")
                       and isinstance(t[1], (int, float)) and not isinstance(t[1], bool) for t in terms)):
        raise RuntimeError(f"{task['id']}: its data file {task['data_sha256']} gives no terms: a task without "
                           "\"terms\" gives them as {\"terms\": [[Pauli string, coefficient], ...]} in its data file")
    return terms


def load_family(suite: dict, family_id):
    """A family from suite.json with its member tasks loaded, or ValueError if there is none of that id.

    Each member of the result adds "task", the pinned task, to the label, size
    and scored flag suite.json gives it. A malformed family is a fault in
    trusted files and raises RuntimeError.

    A family's status is "draft" or "open", and "open" if it gives none. A draft
    takes no entries except baselines. Once a family is open its members never
    change: an entry holds one circuit per member, so any change would make every
    earlier entry invalid. A changed family is a new family with a new id, and
    the old one stays for as long as an entry names it.
    """
    meta = next((f for f in suite.get("families", []) if f["id"] == family_id), None)
    if meta is None:
        raise ValueError(f"unknown family id: {family_id!r}")

    def fault(why):
        return RuntimeError(f"suite.json: family {family_id}: {why}")

    members, scored_at, gate_sets = [], {}, set()
    for m in meta["members"]:
        if not layout.LABEL_RE.fullmatch(m["label"]):
            raise fault(f"bad member label {m['label']!r}")
        if not isinstance(m["scored"], bool) or scored_at.setdefault(m["size"], m["scored"]) != m["scored"]:
            raise fault(f"scored must be true or false, and the same for every member of size {m['size']}")
        task, _ = load_task(m["task_id"])
        if task["system_qubits"] != m["size"]:
            raise fault(f"member {m['label']} has {task['system_qubits']} system qubits, not {m['size']}")
        if task["track"] != meta["track"]:
            raise fault(f"member {m['label']} is on track {task['track']}")
        gate_sets.add(task_gate_set(task))
        members.append({**m, "task": task})
    if len(gate_sets) > 1:
        raise fault("its members use different gate sets")
    singles = {t["id"] for t in suite.get("tasks", [])}
    ids, labels = [m["task_id"] for m in members], [m["label"] for m in members]
    if len(members) < 2 or len(set(ids)) != len(ids) or len(set(labels)) != len(labels) or singles & set(ids):
        raise fault("needs at least two members, with distinct labels and tasks that are not tasks of their own")
    if not any(scored_at.values()):
        raise fault("no size is scored")
    status = meta.get("status", "open")
    if status not in ("draft", "open"):
        raise fault(f"status must be draft or open, not {status!r}")
    return {**meta, "status": status, "members": members}


def family_sizes(family: dict, resources: dict):
    """The figures a family entry is ranked on, from {member label: resources}, in ascending size.

    At each size every axis is the worst over that size's members, so a circuit
    cannot win on one lucky member.
    """
    out = []
    axes = frontier.objectives(next(iter(resources.values())))
    for size in sorted({m["size"] for m in family["members"]}):
        here = [m for m in family["members"] if m["size"] == size]
        out.append({"size": size, "scored": here[0]["scored"], "members": [m["label"] for m in here],
                    "resources": {a: max(resources[m["label"]][a] for m in here) for a in axes}})
    return out


def _reject_duplicate_keys(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key {k!r}")
        obj[k] = v
    return obj


def _reject_constant(name):
    raise ValueError(f"non-standard JSON constant {name}")


def _finite_float(text):
    x = float(text)
    if not math.isfinite(x):
        raise ValueError(f"non-finite JSON number {text}")
    return x


def parse_strict_json(raw: bytes, what: str = ENVELOPE_FILE, max_bytes: int = MAX_ENVELOPE_BYTES):
    """Parse bytes as strict JSON with an object at the top. Raises ValueError with a reason."""
    if len(raw) > max_bytes:
        raise ValueError(f"{what} is {len(raw)} bytes, over the {max_bytes}-byte cap")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{what} is not valid UTF-8") from None
    try:
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_constant, parse_float=_finite_float)
    except RecursionError:
        raise ValueError(f"{what} is nested too deeply") from None
    except ValueError as e:
        raise ValueError(f"{what} is not valid JSON: {e}") from None
    if not isinstance(obj, dict):
        raise ValueError(f"{what} must be a JSON object")
    return obj


def parse_circuit_text(raw: bytes, what: str = CIRCUIT_FILE):
    """Parse circuit.txt, accepting only its one canonical spelling.

    The body has two kinds of line. A run line "<q> <letters>" is a maximal run
    of single-qubit gates on qubit q, one letter per gate in order (H S s X Y Z
    T t, lowercase for the inverse). A gate line "CNOT c t" or "CZ a b" is a
    two-qubit gate; CZ, being symmetric, lists the smaller qubit first. Each
    run sits directly before the next two-qubit gate on its qubit, in that
    gate's operand order; runs with no later two-qubit gate come last, in
    ascending qubit order. Two-qubit gates keep their submitted order; where
    two on disjoint qubits are swapped, the texts differ but the duplicate check
    counts them as one circuit (layout.duplicate_fingerprint).

    Single-qubit gates on different qubits commute, and T-depth, the dense-op
    count and every other resource figure depend only on each qubit's own gate
    sequence and the order of the two-qubit gates. So the canonical placement
    loses nothing, and circuits that differ only in how those gates interleave
    have the same text.

    The first line may instead be "synthesis-circuit-rz 1", the format of tasks
    over Clifford+Rz. There a run has no T, and holds rotations written
    R(<angle>), such as "3 HR(0.25)H". The angle obeys angle_problem and is the
    shortest decimal that gives back the same double. Two-qubit gates on
    disjoint qubits commute too, so this format also fixes their order: by layer
    (one more than the last layer that touches either qubit), then by smallest
    qubit. Every figure depends only on the order of gates that share a qubit,
    so this loses nothing either.

    A file is accepted only if writing back what was
    parsed reproduces it byte for byte, so no second spelling can exist.

    A run of a Clifford+T circuit may hold mixtures, each one token
    {count:word,...} in the one spelling verify/mixtures.py accepts, such as
    "3 H{1:T,1:t}S". The format is the same; only the tasks with "mixtures":
    true take a circuit that holds one (validate_circuit_structure).

    Returns {"task_id", "n_qubits", "gates", "gate_set"} with gates as [name, q],
    [name, q0, q1], ["RZ", q, angle] or ["MIX", q, mixtures.Mixture]. Raises ValueError naming the first
    offending line, or `what` when the file as a whole is at fault. The gate cap
    and the dense-op cap are checked later, against the task.
    """
    cap = circuit_cap(raw)
    if len(raw) > cap:
        raise ValueError(f"{what} is {len(raw)} bytes, over the {cap}-byte cap")
    if not raw.isascii():
        raise ValueError(f"{what} must be ASCII")
    if b"\r" in raw:
        raise ValueError(f"{what} must use LF line endings")
    if not raw.endswith(b"\n"):
        raise ValueError(f"{what} must end with a newline")
    text = raw.decode("ascii")
    lines = text[:-1].split("\n")
    if lines[0] in certified.MAGICS:  # a formula, for a task that is checked by a bound
        return certified.parse(text, what)
    if lines[0] in arithmetic.MAGICS:
        return arithmetic.parse(text)
    if lines[0] in (block_encoding.MAGIC, be_recipe.MAGIC):  # a block-encoding entry: its grammar now, its check later
        if len(lines) < 2 or not lines[1].startswith("task ") or not TASK_ID_RE.fullmatch(lines[1][5:]):
            raise ValueError("line 2: expected 'task <task id>'")
        (block_encoding.parse if lines[0] == block_encoding.MAGIC else be_recipe.parse)(text)  # Refused is a ValueError
        return {"kind": block_encoding.KIND, "task_id": lines[1][5:], "text": text,
                "form": "recipe" if lines[0] == be_recipe.MAGIC else "gates"}
    if len(lines) < 3:
        raise ValueError(f"{what} needs the three header lines")
    gate_set = next((k for k, f in FORMATS.items() if f.magic == lines[0]), None)
    if gate_set is None:
        raise ValueError(f"line 1: expected {CIRCUIT_MAGIC!r}, or {FORMATS[CLIFFORD_RZ].magic!r} for a Clifford+Rz task")
    fmt = FORMATS[gate_set]
    if not lines[1].startswith("task ") or not TASK_ID_RE.fullmatch(lines[1][5:]):
        raise ValueError("line 2: expected 'task <task id>'")
    m = QUBITS_RE.fullmatch(lines[2])
    if not m:
        raise ValueError("line 3: expected 'qubits <count>'")
    n_qubits = int(m.group(1))
    gates = []
    for i, line in enumerate(lines[3:], start=4):
        g = fmt.run_re.fullmatch(line)
        if g:
            q = int(g.group(1))
            if q >= n_qubits:
                raise ValueError(f"line {i}: qubit {q} is not below the qubit count {n_qubits}")
            text_run = g.group(2)
            run = (fmt.tokens.findall(text_run) if fmt.tokens
                   else mixtures.RUN_TOKEN_RE.findall(text_run) if "{" in text_run else text_run)
            if len(gates) + len(run) > MAX_PARSED_GATES:
                raise ValueError(f"line {i}: more than {MAX_PARSED_GATES} gates")
            try:
                gates.extend([LETTER_GATE[c], q] if len(c) == 1 else ["MIX", q, mixtures.parse(c)] if c[0] == "{"
                             else ["RZ", q, parse_angle(c[2:-1])] for c in run)
            except ValueError as e:
                raise ValueError(f"line {i}: {e}") from None
            continue
        g = layout.GATE_2Q_RE.fullmatch(line)
        if g:
            a, b = int(g.group(2)), int(g.group(3))
            if a >= n_qubits or b >= n_qubits or a == b:
                raise ValueError(f"line {i}: invalid two-qubit targets ({a}, {b})")
            if len(gates) + 1 > MAX_PARSED_GATES:
                raise ValueError(f"line {i}: more than {MAX_PARSED_GATES} gates")
            gates.append([g.group(1), a, b])
            continue
        raise ValueError(f"line {i}: neither a run of pinned single-qubit gates nor a two-qubit gate: {line[:40]!r}")
    canonical = dumps_circuit(lines[1][5:], n_qubits, gates, gate_set)
    if canonical != text:
        want = canonical.split("\n")
        i = next(k for k, (x, y) in enumerate(zip(lines + [""], want)) if x != y) + 1
        raise ValueError(f"line {i}: not in canonical form (each run is maximal and sits directly before the next "
                         "two-qubit gate on its qubit, in operand order, with the rest last by qubit; CZ lists the "
                         "smaller qubit first" + ("; two-qubit gates are ordered by layer, then by smallest qubit"
                                                  if fmt.fixed_order else "")
                         + f"); expected {want[i - 1][:40]!r}")
    return {"task_id": lines[1][5:], "n_qubits": n_qubits, "gates": gates, "gate_set": gate_set}


def circuit_cap(raw: bytes) -> int:
    """The byte cap of a circuit.txt: 16 MiB for a block-encoding recipe, 8 MiB for anything else."""
    return MAX_RECIPE_BYTES if raw.startswith(be_recipe.MAGIC.encode() + b"\n") else MAX_CIRCUIT_BYTES


def _is_index(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def dumps_circuit(task_id: str, n_qubits: int, gates, gate_set: str = CLIFFORD_T) -> str:
    """The canonical circuit.txt for a gate list. Raises ValueError on a malformed gate.

    The text may order commuting gates differently from `gates` (see
    parse_circuit_text); the unitary and every resource figure are the same.
    """
    fmt = FORMATS[gate_set]
    if not (isinstance(task_id, str) and TASK_ID_RE.fullmatch(task_id)) or not _is_index(n_qubits):
        raise ValueError("dumps_circuit: malformed task id or qubit count")
    pending = {}
    out = []  # (qubit, qubit, lines) for each two-qubit gate and the runs before it
    for g in gates:
        if g[0] == "RZ" and gate_set == CLIFFORD_RZ:
            if len(g) != 3 or not _is_index(g[1]) or g[1] >= n_qubits or angle_problem(g[2]):
                raise ValueError(f"dumps_circuit: malformed gate {g!r}"
                                 + (f": the angle {angle_problem(g[2])}" if len(g) == 3 and angle_problem(g[2]) else ""))
            pending.setdefault(g[1], []).append(f"R({float(g[2])!r})")
            continue
        if g[0] == "MIX" and gate_set == CLIFFORD_T:
            if len(g) != 3 or not _is_index(g[1]) or g[1] >= n_qubits:
                raise ValueError(f"dumps_circuit: malformed gate {g!r}: expected [\"MIX\", q, [[count, word], ...]]")
            try:
                mix = g[2] if isinstance(g[2], mixtures.Mixture) else mixtures.from_pairs(g[2])
            except ValueError as e:
                raise ValueError(f"dumps_circuit: malformed mixture on qubit {g[1]}: {e}") from None
            pending.setdefault(g[1], []).append(mixtures.dumps(mix))
            continue
        name, qs = g[0], list(g[1:])
        arity = 1 if name in fmt.gates_1q else 2 if name in ALLOWED_2Q else 0
        if len(qs) != arity or not all(_is_index(q) and q < n_qubits for q in qs) or len(set(qs)) != len(qs):
            raise ValueError(f"dumps_circuit: malformed gate {g!r}")
        if arity == 1:
            pending.setdefault(qs[0], []).append(GATE_LETTER[name])
            continue
        a, b = qs
        if name == "CZ" and a > b:
            a, b = b, a
        lines = [f"{q} {''.join(pending.pop(q))}\n" for q in (a, b) if pending.get(q)]
        out.append((a, b, "".join(lines) + f"{name} {a} {b}\n"))
    body = layout.layer_order(out) if fmt.fixed_order else "".join(text for _, _, text in out)
    body += "".join(f"{q} {''.join(pending[q])}\n" for q in sorted(pending) if pending[q])
    return f"{fmt.magic}\ntask {task_id}\nqubits {n_qubits}\n{body}"


def task_sha256(tid: str) -> str:
    return sha256_file(TASKS_DIR / f"{tid}.json")


def validate_circuit_structure(circuit: dict, task: dict, suite: dict):
    """Strict structural validation. Returns (n_total_qubits, n_ancillas, gates) or raises ValueError."""
    if not isinstance(circuit, dict):
        raise ValueError("circuit artifact must be a JSON object")
    by_arith, is_arith = task.get("track") == ARITHMETIC_TRACK, circuit.get("kind") == arithmetic.KIND
    if by_arith != is_arith:
        raise ValueError(f"{task['id']} takes an arithmetic circuit ({arithmetic.MAGIC!r})"
                         if by_arith else f"{task['id']} takes a circuit, not an arithmetic entry")
    if by_arith:
        if circuit.get("task_id") != task["id"]:
            raise ValueError(f"task_id mismatch: got {circuit.get('task_id')!r}, want {task['id']!r}")
        return None, None, circuit
    by_blocks, is_block = task.get("track") == BLOCK_ENCODING_TRACK, circuit.get("kind") == block_encoding.KIND
    if by_blocks != is_block:
        raise ValueError(f"{task['id']} takes a block encoding ({block_encoding.MAGIC!r} or {be_recipe.MAGIC!r})"
                         if by_blocks else f"{task['id']} takes a circuit, not a block encoding")
    if by_blocks:
        if circuit.get("task_id") != task["id"]:
            raise ValueError(f"task_id mismatch: got {circuit.get('task_id')!r}, want {task['id']!r}")
        return None, None, circuit
    by_bound, is_formula = task.get("check") == "bound", circuit.get("kind") == certified.KIND
    if by_bound != is_formula:
        raise ValueError(f"{task['id']} takes a formula ({certified.MAGIC!r}), not a circuit" if by_bound
                         else f"{task['id']} takes a circuit, not a formula")
    if by_bound:
        if circuit.get("task_id") != task["id"]:
            raise ValueError(f"task_id mismatch: got {circuit.get('task_id')!r}, want {task['id']!r}")
        certified.structure(circuit["formula"], task)
        return task["target_qubits"], 0, circuit["formula"]
    for req in ("task_id", "n_qubits", "gates"):
        if req not in circuit:
            raise ValueError(f"missing required field: {req}")
    if circuit["task_id"] != task["id"]:
        raise ValueError(f"task_id mismatch: got {circuit['task_id']!r}, want {task['id']!r}")
    gate_set = task_gate_set(task)
    if circuit.get("gate_set", gate_set) != gate_set:
        raise ValueError(f"the circuit is written over {circuit['gate_set']}, but the task is over {gate_set}")
    allowed_1q = FORMATS[gate_set].gates_1q
    mixed = bool(task.get("mixtures"))
    allowed = sorted(allowed_1q | ALLOWED_2Q) + (["RZ"] if gate_set == CLIFFORD_RZ else []) + (["MIX"] if mixed else [])
    n_qubits = circuit["n_qubits"]
    if not isinstance(n_qubits, int) or isinstance(n_qubits, bool):
        raise ValueError("n_qubits must be an integer")
    n_tgt = task["target_qubits"]
    max_anc = task["max_ancillas"]
    if n_qubits < n_tgt:
        raise ValueError(f"n_qubits={n_qubits} < target_qubits={n_tgt}")
    n_anc = n_qubits - n_tgt
    if n_anc > max_anc:
        raise ValueError(f"ancillas={n_anc} exceeds max_ancillas={max_anc}")
    if n_qubits > suite["max_total_qubits"]:
        raise ValueError(f"n_qubits={n_qubits} exceeds suite cap {suite['max_total_qubits']}")

    gates = circuit["gates"]
    if not isinstance(gates, list):
        raise ValueError("gates must be a list")
    if len(gates) > task["max_gates"]:
        raise ValueError(f"gate count {len(gates)} exceeds the task's gate cap {task['max_gates']}")
    if not mixed and any(isinstance(g, (list, tuple)) and g[:1] in (["MIX"], ("MIX",)) for g in gates):
        raise ValueError(f"{task['id']} does not admit mixtures: its circuit must be one unitary, and mixtures are "
                         "accepted only on the tasks marked for them")

    parsed = []
    for idx, g in enumerate(gates):
        if not isinstance(g, (list, tuple)) or len(g) not in (2, 3):
            raise ValueError(f"gate[{idx}]: expected [name, q] or [name, q0, q1]")
        name = g[0]
        if not isinstance(name, str) or name not in allowed:
            raise ValueError(f"gate[{idx}]: forbidden gate {name!r} (allowed: {allowed})")
        if name == "MIX":
            if len(g) != 3 or not _is_index(g[1]) or g[1] >= n_qubits or not isinstance(g[2], mixtures.Mixture):
                raise ValueError(f"gate[{idx}]: expected [\"MIX\", q, mixture]")
            parsed.append((g[2], (g[1],)))
        elif name == "RZ":
            if len(g) != 3 or not _is_index(g[1]) or g[1] >= n_qubits:
                raise ValueError(f"gate[{idx}]: expected [\"RZ\", q, angle]")
            if angle_problem(g[2]):
                raise ValueError(f"gate[{idx}]: angle {g[2]!r} {angle_problem(g[2])}")
            parsed.append((Rz(g[2]), (g[1],)))
        elif name in allowed_1q:
            if len(g) != 2:
                raise ValueError(f"gate[{idx}]: 1q gate {name} takes 1 qubit")
            q = g[1]
            if not isinstance(q, int) or isinstance(q, bool) or not (0 <= q < n_qubits):
                raise ValueError(f"gate[{idx}]: invalid qubit {q!r}")
            parsed.append((name, (q,)))
        else:
            if len(g) != 3:
                raise ValueError(f"gate[{idx}]: 2q gate {name} takes 2 qubits")
            q0, q1 = g[1], g[2]
            if (not isinstance(q0, int) or isinstance(q0, bool) or
                not isinstance(q1, int) or isinstance(q1, bool) or
                not (0 <= q0 < n_qubits) or not (0 <= q1 < n_qubits) or q0 == q1):
                raise ValueError(f"gate[{idx}]: invalid 2q targets ({q0!r}, {q1!r})")
            parsed.append((name, (q0, q1)))
    if mixed:
        # A mixture's elements are all read, so every letter of every element counts towards the gate cap.
        letters = len(parsed) + sum(name.letters - 1 for name, _ in parsed if isinstance(name, mixtures.Mixture))
        if letters > task["max_gates"]:
            raise ValueError(f"gate count {letters}, every element of every mixture counted, exceeds the task's gate cap "
                             f"{task['max_gates']}")
    dense_ops = count_dense_ops(n_qubits, parsed)
    cap = dense_op_cap(task, n_anc)
    if dense_ops > cap:
        with_anc = f" with {n_anc} ancillas" if isinstance(task["max_dense_ops"], list) else ""
        raise ValueError(f"dense-op count {dense_ops} exceeds the task's dense-op cap {cap}{with_anc}")
    return n_qubits, n_anc, parsed


def dense_op_cap(task: dict, n_anc: int) -> int:
    """The task's cap on dense ops for a circuit with `n_anc` ancillas.

    max_dense_ops is one number, or a list with a cap for 0, 1, ... up to
    max_ancillas ancillas: a dense op costs twice as much with each ancilla, so
    one number would have to assume that every circuit uses them all.
    """
    cap = task["max_dense_ops"]
    return cap[n_anc] if isinstance(cap, list) else cap


def count_dense_ops(n_qubits: int, gates) -> int:
    """Number of dense ops: maximal runs of 1-qubit gates on one qubit,
    with no two-qubit gate on that qubit in between, that contain at least one H or a mixture."""
    has_h = [False] * n_qubits
    count = 0
    for name, qs in gates:
        if len(qs) == 1:
            if name == "H" or isinstance(name, mixtures.Mixture):
                has_h[qs[0]] = True
        else:
            for q in qs:
                count += has_h[q]
                has_h[q] = False
    return count + sum(has_h)


def pauli_layers(n_qubits: int, gates) -> int:
    """Layers of mutually commuting rotations in the Pauli-based form of the circuit (arXiv:1808.02892).

    Pulling every Clifford to the end turns each T into a pi/8 rotation about a
    Pauli, and each RZ into a rotation by its own angle. In submitted order, each rotation goes one layer after the last
    earlier one it anticommutes with. Unranked: it assumes measurement and
    feed-forward, which the gate set does not have.

    Paulis are 2n-bit integers, x bits above z bits; signs do not affect
    commutation. `basis` is a linear basis of the rotations so far in which the
    vectors labelled j or later span every rotation in layer j or later. A
    Pauli anticommutes with one of those rotations exactly when it
    anticommutes with one of those vectors, so at most 2n vectors are examined
    per T gate and the cost is linear in the gate count.
    """
    n = n_qubits
    low = (1 << n) - 1
    X = [1 << (n + q) for q in range(n)]  # images of X_q and Z_q under the Cliffords so far
    Z = [1 << q for q in range(n)]
    basis = [None] * (2 * n)  # by leading bit: (label, vector, vector with x and z swapped)
    layers = 0
    for name, qs in gates:
        q = qs[0]
        if name in T_GATES or isinstance(name, Rz):
            v = Z[q]
            layer = 1 + max((b[0] for b in basis if b and (v & b[2]).bit_count() & 1), default=0)
            layers = max(layers, layer)
            while v:  # insert v, keeping the vector with the later label at each leading bit
                lead = v.bit_length() - 1
                held = basis[lead]
                if held is None:
                    basis[lead] = (layer, v, (v >> n) | ((v & low) << n))
                    break
                if layer > held[0]:
                    basis[lead] = (layer, v, (v >> n) | ((v & low) << n))
                    layer = held[0]
                v ^= held[1]
        elif name == "H":
            X[q], Z[q] = Z[q], X[q]
        elif name in ("S", "Sdg"):
            X[q] ^= Z[q]
        elif name == "CNOT":
            X[q] ^= X[qs[1]]
            Z[qs[1]] ^= Z[q]
        elif name == "CZ":
            X[q] ^= Z[qs[1]]
            X[qs[1]] ^= Z[q]
    return layers


def count_resources(n_qubits: int, n_ancillas: int, gates, gate_set: str = CLIFFORD_T):
    """Exact integer resource counts, pinned-definition T-depth (or rotation depth) and total depth."""
    if isinstance(gates, certified.Formula):
        return certified.resources(gates, n_qubits)
    mixed = [name for name, _ in gates if isinstance(name, mixtures.Mixture)]
    if mixed:
        # Every figure is that of one draw: each mixture holds its element with the most T gates. Each counter of the
        # T-depth rule only adds a run's T gates and takes maxima, so it never falls when a run gains T gates: this
        # draw has the largest T-count and the largest T-depth of all.
        res = count_resources(n_qubits, n_ancillas, worst_draw(gates), gate_set)
        res["mixtures"] = len(mixed)
        res["mean_t_count"] = res["t_count"] - math.fsum(m.max_t - m.mean_t() for m in mixed)
        return res
    t_count = 0
    clifford_1q = 0
    cnot_count = 0
    cz_count = 0
    # Per-qubit DAG layers for total depth and T-depth
    depth_q = [0] * n_qubits
    t_depth_q = [0] * n_qubits
    depth_2q = [0] * n_qubits

    for name, qs in gates:
        if len(qs) == 1:
            q = qs[0]
            depth_q[q] += 1
            if name in T_GATES or isinstance(name, Rz):
                t_count += 1
                t_depth_q[q] += 1
            else:
                clifford_1q += 1
        else:
            q0, q1 = qs
            d = max(depth_q[q0], depth_q[q1]) + 1
            depth_q[q0] = depth_q[q1] = d
            td = max(t_depth_q[q0], t_depth_q[q1])
            t_depth_q[q0] = t_depth_q[q1] = td
            depth_2q[q0] = depth_2q[q1] = max(depth_2q[q0], depth_2q[q1]) + 1
            if name == "CNOT":
                cnot_count += 1
            else:
                cz_count += 1

    count, depth, _ = frontier.AXES[gate_set]
    res = {
        count: t_count,
        depth: max(t_depth_q, default=0),
        "ancillas": n_ancillas,
        "logical_qubits": n_qubits,
        "clifford_count": clifford_1q + cnot_count + cz_count,
        "cnot_count": cnot_count,
        "cz_count": cz_count,
        # Reported, never ranked: the Clifford cost that the ranked axes leave out.
        "two_qubit_count": cnot_count + cz_count,
        "two_qubit_depth": max(depth_2q, default=0),
        "pauli_layers": pauli_layers(n_qubits, gates),
        "total_gates": len(gates),
        "circuit_depth": max(depth_q, default=0),
    }
    if gate_set == CLIFFORD_T:
        # Reported in resource-estimation units, never ranked. Four T gates
        # count as one Toffoli: the measurement-assisted cost, although this
        # gate set is unitary only (a unitary Toffoli costs 7 T). The
        # "space-time volume" is total qubits x T-count / 4, not qubits x depth.
        # Both values are multiples of 0.25 well below 2**53, so the float is exact.
        res["toffoli_equivalents"] = t_count / 4
        res["logical_spacetime_volume"] = n_qubits * t_count / 4
    return res


def worst_draw(gates):
    """The gate list with each mixture replaced by its element with the most T gates (mixtures.Mixture.worst)."""
    out = []
    for name, qs in gates:
        if isinstance(name, mixtures.Mixture):
            out += [(LETTER_GATE[ch], qs) for ch in name.worst]
        else:
            out.append((name, qs))
    return out


class Polar:
    """A unitary 2x2 gate in a run: the polar factor that stands for a mixture in W_hat (mixture_certificate)."""

    __slots__ = ("matrix",)

    def __init__(self, matrix):
        self.matrix = matrix


def mixture_polar(mixture):
    """The polar factor of the mean of a mixture's elements, each phased to the first element (any phase is sound)."""
    first = mixtures.matrix(mixture[0][1])
    total = mixture.total
    mean = np.zeros((2, 2), dtype=np.complex128)
    for n, word in mixture:
        mean += (n / total) * np.array(mixtures.aligned(first, mixtures.matrix(word))).reshape(2, 2)
    X, _, Yh = np.linalg.svd(mean)
    return X @ Yh


def mixture_certificate(gates):
    """(gates of W_hat, sum of delta_k, sum of their slack, gates of the longest draw) for a circuit with mixtures.

    Write the circuit's averaged channel as D_K M_K ... D_1 M_1 D_0, with D the fixed unitary parts and M_k the
    channel of mixture k on its qubit. Replace each M_k by its polar factor W_k: each replacement moves half the
    diamond distance by at most delta_k (verify/mixtures.py), since the D are channels of diamond norm 1, so
    composing is subadditive, and a tensor product with the identity on the other qubits changes no diamond norm.
    What is left is the unitary W_hat, and half the diamond distance between two isometries is at most their
    phase-invariant spectral distance, which is what phase_invariant_isometry_error gives: on inputs with clean
    ancillas, B = d(W_hat) + sum_k delta_k bounds half the diamond distance of the averaged channel from the target.
    Any unitary W_k would do; the polar factor of the mean only makes the bound small. Each element is a unitary on
    one qubit, so it needs no ancilla of its own: whether the ancillas come back clean is part of d(W_hat).
    """
    hat, deltas, slacks, longest = [], [], [], 0
    cache = {}
    for name, qs in gates:
        if not isinstance(name, mixtures.Mixture):
            hat.append((name, qs))
            longest += 1
            continue
        if name not in cache:
            W = mixture_polar(name)
            cache[name] = (W, mixtures.delta(tuple(complex(x) for x in W.ravel()), name), mixtures.slack(name))
        W, d, sl = cache[name]
        hat.append((Polar(W), qs))
        deltas.append(d)
        slacks.append(sl)
        longest += name.longest
    return hat, math.fsum(deltas), math.fsum(slacks), longest


# Monomial gates map each basis state to one basis state times a power of
# w = e^{i pi/4}. They are tracked exactly, as an index permutation and integer
# phases mod 8, and never touch the dense state. Each entry: (flip, h0, h1) for
# one qubit: flip the bit or not; phase exponent when the bit was 0 / 1.
MONOMIAL_1Q = {
    "X": (1, 0, 0), "Y": (1, 2, 6), "Z": (0, 0, 4),
    "S": (0, 0, 2), "Sdg": (0, 0, 6), "T": (0, 0, 1), "Tdg": (0, 0, 7),
}
OMEGA = np.exp(1j * np.pi / 4.0 * np.arange(8))


def fuse_1q_runs(n_qubits: int, gates):
    """Group consecutive 1-qubit gates on each qubit into runs, in a valid order.

    Returns ops: ("RUN", q, [names in time order]) or (name, q0, q1) for 2-qubit gates.
    """
    pending = [[] for _ in range(n_qubits)]
    ops = []

    def flush(q):
        if pending[q]:
            ops.append(("RUN", q, pending[q]))
            pending[q] = []

    for name, qs in gates:
        if len(qs) == 1:
            pending[qs[0]].append(name)
        else:
            q0, q1 = qs
            flush(q0)
            flush(q1)
            ops.append((name, q0, q1))
    for q in range(n_qubits):
        flush(q)
    return ops


def simulate_isometry(n_qubits: int, n_tgt: int, gates):
    """Evolve the 2^{n_tgt} basis columns |x> tensor |0^{n_anc}> (big-endian: target qubits 0..n_tgt-1).

    The logical state is L = M S, where S is the dense (2^n x 2^n_tgt) array and
    M is a pending monomial operator M|r> = w^{k[r]} |perm[r]>, kept exactly in
    integers. CNOT, CZ and 1-qubit runs without H only update (perm, k). An RZ
    adds to a second phase per row, `angle`, a float in radians. A run
    containing H, or a Polar gate (mixture_certificate), first folds M into S with
    one gather pass, then applies its fused 2x2 matrix with one batched matmul. The number of such dense ops is
    the cost that matters at 12 qubits; it is returned with the fused-op count.
    """
    n_anc = n_qubits - n_tgt
    dim_tgt = 1 << n_tgt
    dim_tot = 1 << n_qubits
    S = np.zeros((dim_tot, dim_tgt), dtype=np.complex128)
    idx = np.arange(dim_tgt) << n_anc
    S[idx, np.arange(dim_tgt)] = 1.0
    buf = np.empty_like(S)
    scratch = np.empty(S.size // 2, dtype=np.complex128)

    rows = np.arange(dim_tot, dtype=np.int64)
    perm = rows.copy()
    k = np.zeros(dim_tot, dtype=np.int64)
    angle = np.zeros(dim_tot)
    perm_dirty = phase_dirty = angle_dirty = False
    shift = [n_qubits - 1 - q for q in range(n_qubits)]
    row = np.dtype((np.void, dim_tgt * 16))  # one row of S as a single item, for fast row gathers

    def flush():
        """Fold the pending monomial into S: S'[perm[r]] = w^{k[r]} S[r]."""
        nonlocal S, buf, perm, k, angle, perm_dirty, phase_dirty, angle_dirty
        if perm_dirty:
            inv = np.empty_like(perm)
            inv[perm] = rows
            np.take(S.view(row).reshape(-1), inv, out=buf.view(row).reshape(-1))
            S, buf = buf, S
            kk = k[inv] & 7
            if angle_dirty:
                angle = angle[inv]
        else:
            kk = k & 7
        if phase_dirty and kk.any():
            S *= OMEGA[kk][:, None]
        if angle_dirty:
            S *= np.exp(1j * angle)[:, None]
            angle = np.zeros(dim_tot)
        perm = rows.copy()
        k = np.zeros(dim_tot, dtype=np.int64)
        perm_dirty = phase_dirty = angle_dirty = False

    ops = fuse_1q_runs(n_qubits, gates)
    polar = any(isinstance(name, Polar) for name, _ in gates)
    dense_ops = 0
    for op in ops:
        kind = op[0]
        if kind == "RUN":
            _, q, names = op
            s = shift[q]
            if "H" not in names and not (polar and any(isinstance(n, Polar) for n in names)):
                for name in names:
                    if isinstance(name, Rz):
                        angle += name * (((perm >> s) & 1) - 0.5)
                        angle_dirty = True
                        continue
                    flip, h0, h1 = MONOMIAL_1Q[name]
                    if h0 or h1:
                        k += h0 + (h1 - h0) * ((perm >> s) & 1)
                        phase_dirty = True
                    if flip:
                        perm ^= 1 << s
                        perm_dirty = True
                continue
            flush()
            U = np.eye(2, dtype=np.complex128)
            for name in names:
                U = (np.diag(np.exp([-0.5j * name, 0.5j * name])) if isinstance(name, Rz)
                     else name.matrix if isinstance(name, Polar) else G1Q[name]) @ U
            # Explicit two-term combination into preallocated arrays: numpy's batched
            # matmul has shapes here that are 10-100x slower than this.
            view = S.reshape(1 << q, 2, (dim_tot >> (q + 1)) * dim_tgt)
            out = buf.reshape(view.shape)
            a, b = view[:, 0, :], view[:, 1, :]
            o0, o1 = out[:, 0, :], out[:, 1, :]
            t = scratch.reshape(a.shape)
            np.multiply(a, U[0, 0], out=o0)
            np.multiply(b, U[0, 1], out=t)
            o0 += t
            np.multiply(a, U[1, 0], out=o1)
            np.multiply(b, U[1, 1], out=t)
            o1 += t
            S, buf = buf, S
            dense_ops += 1
        elif kind == "CNOT":
            _, c, t = op
            perm ^= ((perm >> shift[c]) & 1) << shift[t]
            perm_dirty = True
        else:  # CZ
            _, a, b = op
            k += 4 * ((perm >> shift[a]) & (perm >> shift[b]) & 1)
            phase_dirty = True
    flush()
    return S, idx, {"fused_ops": len(ops), "dense_ops": dense_ops}


_TARGET_UNITARY_CACHE = {}


@blas_threads.one_thread(scipy=True)  # scipy's OpenBLAS too: expm runs on it
def target_unitary(task: dict) -> np.ndarray:
    """Build exact target unitary U_target (with qubit 0 as control when controlled=True).

    A task with "target": "time-ordered" has a drive, and its target is the time-ordered exponential of
    verify/time_ordered.py, within the task's target_error_bound; every other task's is expm(-iHt).

    Cached in-process by exact Hamiltonian parameters (system_qubits, controlled,
    t, terms, and the drive and integrator) as a read-only array so batch verification
    computes the target once per task.
    """
    driven = task.get("target") == "time-ordered"
    if driven != ("drive" in task) or task.get("target", "time-ordered") != "time-ordered":
        raise ValueError(f"{task['id']}: a drive goes with \"target\": \"time-ordered\", and only with it")
    key = (
        int(task["system_qubits"]),
        bool(task["controlled"]),
        float(task["t"]),
        tuple((p, float(c)) for p, c in task["terms"]),
        json.dumps([task.get("drive"), task.get("integrator")]),
    )
    cached = _TARGET_UNITARY_CACHE.get(key)
    if cached is not None:
        return cached
    if driven:
        if task["controlled"]:
            raise ValueError(f"{task['id']}: a driven task is uncontrolled")
        U, _ = time_ordered.propagator(task)
        U.setflags(write=False)
        _TARGET_UNITARY_CACHE[key] = U
        return U
    H = hamiltonian_matrix(task["system_qubits"], task["terms"])
    from scipy.linalg import expm

    U = expm(-1j * H * task["t"])
    if task["controlled"]:
        dim_sys = 1 << task["system_qubits"]
        U_ctrl = np.eye(2 * dim_sys, dtype=np.complex128)
        U_ctrl[dim_sys:, dim_sys:] = U
        U = U_ctrl
    U.setflags(write=False)
    _TARGET_UNITARY_CACHE[key] = U
    return U


# Allowance for floating-point error in the eigenvalues behind the lower bound;
# a circuit is rejected on the lower bound alone only when it clears epsilon by this.
LOWER_BOUND_SLACK = 1e-9


def phase_invariant_isometry_error(V_mat: np.ndarray, idx: np.ndarray, U_tgt: np.ndarray,
                                   accept_below=None, reject_above=None):
    """Exact phase-invariant spectral norm min_phi ||V - e^{i phi} (U_tgt tensor |0^anc>)||_2.

    Uses the exact Hermitian identity on the 2^{n_tgt} x 2^{n_tgt} overlap matrix
    M = U_tgt^dag U_sub:
        (V - e^{i phi} W)^dag (V - e^{i phi} W) = V^dag V + I - e^{-i phi} M - e^{i phi} M^dag.
    Also returns empirical unitarity drift ||V^dag V - I||_2 and max ancilla leakage.
    """
    dim_tgt = U_tgt.shape[0]
    I_tgt = np.eye(dim_tgt, dtype=np.complex128)
    gram = V_mat.conj().T @ V_mat
    unitarity_drift = float(np.linalg.norm(gram - I_tgt, ord=2))

    U_sub = V_mat[idx, :]
    if V_mat.shape[0] == dim_tgt:
        ancilla_leakage = 0.0
    else:
        mask = np.ones(V_mat.shape[0], dtype=bool)
        mask[idx] = False
        V_leak = V_mat[mask, :]
        # Exact operator norm ||V_leak||_2 via smaller Gram matrix (dim_tgt x dim_tgt)
        leak_gram = V_leak.conj().T @ V_leak
        leak_gram = 0.5 * (leak_gram + leak_gram.conj().T)
        ancilla_leakage = float(math.sqrt(max(0.0, float(np.linalg.eigvalsh(leak_gram)[-1]))))

    M = U_tgt.conj().T @ U_sub
    base_term = gram + I_tgt  # = 2I up to floating-point unitarity drift

    from scipy.optimize import minimize_scalar

    def err_at(phi: float) -> float:
        phase = complex(math.cos(phi), -math.sin(phi))
        A = base_term - phase * M - phase.conjugate() * M.conj().T
        # Symmetrize numerically before eigvalsh
        A = 0.5 * (A + A.conj().T)
        lam_max = float(np.linalg.eigvalsh(A)[-1])
        return math.sqrt(max(0.0, lam_max))

    # Any phase gives an upper bound on the phase-invariant error, and the
    # bound below holds from beneath, so the search only decides how tight
    # the verdict's margin is, never whether it is sound.
    #
    # Lower bound, valid for every phase phi: W^dag (V - e^{i phi} W) = M - e^{i phi} I,
    # whose norm is at least its spectral radius max_j |mu_j - e^{i phi}|. That is at
    # least max_j |1 - |mu_j|| and at least half the diameter of {mu_j} (triangle
    # inequality). The leaked component of V is untouched by the phase, so the
    # leakage is a lower bound too.
    mu_all = np.linalg.eigvals(M)
    diam = float(np.max(np.abs(mu_all[:, None] - mu_all[None, :]))) if mu_all.size > 1 else 0.0
    lower = max(ancilla_leakage, float(np.max(np.abs(1.0 - np.abs(mu_all)))), 0.5 * diam)

    # Upper bound: for a near-unitary M the optimal phase is the midpoint of the
    # shortest arc holding M's eigenphases; refine it with a short bounded search,
    # unless the lower bound already settles a failure.
    settled_fail = reject_above is not None and lower - LOWER_BOUND_SLACK > reject_above
    phase_search = "eigenphase"
    best_phi, best_err = 0.0, err_at(0.0)
    mu = mu_all[np.abs(mu_all) > 0.5]
    arc = (-math.pi, math.pi)
    if mu.size:
        ph = np.sort(np.mod(np.angle(mu), 2.0 * math.pi))
        gaps = np.diff(np.concatenate([ph, [ph[0] + 2.0 * math.pi]]))
        j = int(np.argmax(gaps))
        start = float(ph[(j + 1) % ph.size])
        width = 2.0 * math.pi - float(gaps[j])
        phi_c = math.remainder(start + 0.5 * width, 2.0 * math.pi)
        arc = (phi_c - 0.5 * width - 1e-3, phi_c + 0.5 * width + 1e-3)
        cands = [(phi_c, err_at(phi_c))]
        if not settled_fail:
            opt = minimize_scalar(err_at, bounds=(phi_c - 1e-4, phi_c + 1e-4), method="bounded",
                                  options={"xatol": 1e-12, "maxiter": 12})
            cands.append((float(opt.x), float(opt.fun)))
        for phi, val in cands:
            if val < best_err:
                best_phi, best_err = phi, val

    # Search further only when the verdict is not already settled from both sides:
    # the upper bound has not cleared `accept_below` and the lower bound has not
    # exceeded `reject_above`. The search is confined to the eigenphase arc, where
    # the optimum lies for a near-normal M, plus a coarse sweep of the full circle.
    undecided = (accept_below is None or best_err > accept_below) and not settled_fail
    if undecided:
        phase_search = "extended"
        grid = list(np.linspace(arc[0], arc[1], 9)) + list(np.linspace(-math.pi, math.pi, 8, endpoint=False))
        g_phi = min(grid, key=err_at)
        step = max((arc[1] - arc[0]) / 8.0, 1e-3)
        opt = minimize_scalar(err_at, bounds=(g_phi - step, g_phi + step), method="bounded",
                              options={"xatol": 1e-11, "maxiter": 30})
        for phi, val in ((g_phi, err_at(g_phi)), (float(opt.x), float(opt.fun))):
            if val < best_err:
                best_phi, best_err = phi, val
    elif settled_fail:
        phase_search = "lower-bound"
    opt_phi = best_phi
    # The search above uses the Gram form, whose entries are about 2 and cancel
    # down to about eps^2, so it loses digits near the threshold. The reported
    # error is the spectral norm of V - e^{i phi} W itself, at the chosen phase.
    W = np.zeros_like(V_mat)
    W[idx, :] = U_tgt
    direct = float(np.linalg.norm(V_mat - complex(math.cos(opt_phi), math.sin(opt_phi)) * W, ord=2))
    return {
        "achieved_error": direct,
        "gram_error": best_err,
        "optimal_global_phase": opt_phi,
        "unitarity_drift": unitarity_drift,
        "ancilla_leakage": ancilla_leakage,
        "phase_search": phase_search,
        "lower_bound": lower,
    }


GATE_SET_NAME = {CLIFFORD_T: "Clifford+T", CLIFFORD_RZ: "Clifford+Rz"}


def method_text(gate_set):
    return f"exact {GATE_SET_NAME[gate_set]} dense clean-ancilla isometry spectral norm"


def _rejection(reason, t0, *, task=None, submission_id=None, manifest_sha256=None, artifact_sha256=None):
    """Receipt for a submission rejected before simulation."""
    suite = load_suite()
    return {
        "schema_version": "0.1.0",
        "challenge_id": CHALLENGE_ID,
        "suite_version": suite["version"],
        "track_id": task["track"] if task else None,
        "task_id": task["id"] if task else None,
        "task_role": task.get("role") if task else None,
        "submission_id": submission_id,
        "artifact_sha256": artifact_sha256,
        "manifest_sha256": manifest_sha256,
        "task_sha256": task_sha256(task["id"]) if task and (TASKS_DIR / f"{task['id']}.json").exists() else None,
        "evaluator_sha256": verifier_hashes(),
        "verification": {"tier": "static", "method": BOUND_METHOD if task and task.get("check") == "bound"
                         else method_text(task_gate_set(task) if task else CLIFFORD_T)},
        "passed": False,
        "evidence": [],
        "reason": reason,
        "verify_seconds": round(time.perf_counter() - t0, 4),
    }


def _read_regular(path, cap, what):
    """Bytes of a regular file under `cap`, or a rejection reason (str)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return f"{what} is missing"
    if not stat.S_ISREG(st.st_mode):
        return f"{what} must be a regular file, not a symlink, FIFO or device"
    if st.st_size > cap:
        return f"{what} is {st.st_size} bytes, over the {cap}-byte cap"
    try:
        return pathlib.Path(path).read_bytes()
    except OSError as e:
        return f"{what} cannot be read ({e.strerror or e})"


def verify_circuit_bytes(raw: bytes, *, submission_id=None):
    """Verify circuit.txt bytes. Every defect yields a rejection receipt."""
    t0 = time.perf_counter()
    if len(raw) > circuit_cap(raw):
        return _rejection(f"{CIRCUIT_FILE} is {len(raw)} bytes, over the {circuit_cap(raw)}-byte cap", t0)
    artifact = sha256_bytes(raw)
    try:
        circuit = parse_circuit_text(raw)
    except ValueError as e:
        return _rejection(str(e), t0, artifact_sha256=artifact)
    return verify_circuit(circuit, submission_id=submission_id, artifact_sha256=artifact)


def verify_circuit_file(path, *, submission_id=None):
    """Verify a circuit.txt file on its own (local use; CI verifies whole submissions)."""
    raw = _read_regular(path, MAX_RECIPE_BYTES, CIRCUIT_FILE)
    if isinstance(raw, str):
        return _rejection(raw, time.perf_counter())
    return verify_circuit_bytes(raw, submission_id=submission_id)


def accepted_suite_versions(suite: dict):
    """Suite versions accepted in submission envelopes, current version first.

    The version labels the rules an entry is judged by, not the set of tasks:
    adding a task, family or track leaves it as it is, and it is bumped only
    when something existing changes (CONTRIBUTING.md, "Suite versions"). An
    entry, new or merged, may name the current version or any prior one listed
    under `compatible_versions`; what pins the task is its id and the SHA-256 of
    its file under suite/tasks/, which the receipt records. A new entry may not
    name a version older than its task's file (`layout.entry_floor`).

    `compatible_versions` must be absent or a list of non-empty strings; anything
    else is a fault in trusted data and raises ValueError, rather than being
    read character by character (a string) or by its keys (a dict).
    """
    current = suite.get("version")
    if not isinstance(current, str) or not current:
        raise ValueError("suite.json: version must be a non-empty string")
    compatible = suite.get("compatible_versions", [])
    if not isinstance(compatible, list) or not all(isinstance(v, str) and v for v in compatible):
        raise ValueError("suite.json: compatible_versions must be a list of version strings, "
                         f"such as [\"0.1.0-draft\"], not {compatible!r}")
    extra = [v for v in dict.fromkeys(compatible) if v != current]
    return (current, *extra)


def check_envelope(env: dict, sub_id: str, circuit: dict, artifact_sha256: str, suite: dict, *,
                   new_entry: bool = False):
    """Cross-check the submission.json of a single-task entry. Returns a reason or None."""
    task_id = circuit["task_id"]
    meta = next((t for t in suite.get("tasks", []) if t.get("id") == task_id), None)
    return _envelope_problem(env, sub_id, suite, [task_id], "the task this circuit names", meta,
                             {"kind": CIRCUIT_KIND, "path": CIRCUIT_FILE, "sha256": artifact_sha256},
                             new_entry)


def check_family_envelope(env: dict, sub_id: str, family: dict, hashes: dict, suite: dict, *,
                          new_entry: bool = False):
    """Cross-check the submission.json of a family entry. Returns a reason or None.

    `hashes` maps each member's circuit file to its SHA-256.
    """
    return _envelope_problem(env, sub_id, suite, [m["task_id"] for m in family["members"]],
                             "the family's members in order", family, family_artifact(hashes),
                             new_entry)


def family_artifact(hashes: dict):
    """The artifact field of a family entry: every circuit file's SHA-256, and one fingerprint for them all."""
    return {"kind": FAMILY_KIND, "path": ".", "sha256": layout.fingerprint(hashes),
            "files": {name: hashes[name] for name in sorted(hashes)}}


def _envelope_problem(env, sub_id, suite, task_ids, task_ids_are, meta, artifact, new_entry):
    """The checks both kinds of entry share. `meta` is the task or family in suite.json, or None if unknown.

    The whole envelope is first validated against the vendored common schema
    (schemas/submission.schema.json, pinned in schemas/PINS.json); these checks
    add what the schema cannot express.
    """
    problems = envelope_schema.errors(env, envelope_schema.load())
    if problems:
        return "submission.json does not match the envelope schema: " + "; ".join(problems[:5])
    if env.get("submission_id") != sub_id:
        return f"submission_id {env.get('submission_id')!r} must equal the directory name {sub_id!r}"
    if env.get("challenge_id") != CHALLENGE_ID:
        return f"challenge_id must be {CHALLENGE_ID!r}"
    authors = env.get("authors")
    if (not isinstance(authors, list) or not authors
            or not all(isinstance(a, str) and AUTHOR_RE.fullmatch(a) for a in authors)):
        return "authors must be a non-empty list of GitHub handles written with their @, such as \"@octocat\""
    if (env.get("baseline") is True) != (sub_id in suite.get("baselines", [])):
        return "baseline must be true exactly for the submission ids listed under baselines in suite.json"
    allowed_versions = accepted_suite_versions(suite)
    env_version = env.get("challenge_version")
    if env_version not in allowed_versions:
        if len(allowed_versions) == 1:
            return f"challenge_version must be {allowed_versions[0]!r}"
        return f"challenge_version must be one of {list(allowed_versions)!r}"
    want_tasks = [f"{tid}@{env_version}" for tid in task_ids]
    if env.get("task_ids") != want_tasks:
        return f"task_ids must be {want_tasks!r}, {task_ids_are} at suite version {env_version!r}"
    if meta is None:
        return f"unknown task {task_ids[0]!r}"
    # A new entry names a version at which its task file was the one it is verified on. A merged entry keeps the
    # version it was made at, and is verified on the current file like every entry.
    floor = layout.entry_floor(meta)
    if new_entry and floor is not None and layout.version_key(env_version) < layout.version_key(floor):
        return (f"challenge_version {env_version!r} is older than {meta['id']}'s task file, which is that of suite "
                f"version {floor!r}: name {floor!r} or a later accepted version, such as the current "
                f"{allowed_versions[0]!r}")
    want_track = meta["track"]
    if env.get("track_id") != want_track:
        return f"track_id {env.get('track_id')!r} must match the task's track {want_track!r}"
    method = env.get("method")
    vocab = suite.get("method_tags", {})
    if not isinstance(method, dict) or not isinstance(method.get("name"), str) or not method["name"].strip():
        return "method must be an object with a non-empty name"
    tags = method.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(x, str) and x in vocab for x in tags):
        return f"method.tags must be a list of tags from method_tags in suite.json: {sorted(vocab)}"
    art = env.get("artifact")
    if not isinstance(art, dict) or art.get("path") != artifact["path"] or art.get("kind") != artifact["kind"]:
        return f"artifact must be {{'kind': {artifact['kind']!r}, 'path': {artifact['path']!r}, ...}}"
    if art.get("files") != artifact.get("files") and "files" in artifact:
        return "artifact.files must give the SHA-256 of each member's circuit file, and nothing else"
    if art.get("sha256") != artifact["sha256"]:
        return "artifact.sha256 does not match " + ("the circuit files" if "files" in artifact else CIRCUIT_FILE)
    return None


def is_family_envelope(raw_env: bytes) -> bool:
    """Whether submission.json says the entry is for a family. Unreadable JSON does not."""
    try:
        art = parse_strict_json(raw_env).get("artifact")
    except ValueError:
        return False
    return isinstance(art, dict) and art.get("kind") == FAMILY_KIND


def read_family_entry(path, sub_id: str, env: dict, suite: dict, *, new_entry: bool = False):
    """Read a family entry and check everything short of its circuits' caps and error.

    Returns (family, {member label: circuit}, {circuit file: SHA-256}). Raises
    ValueError with the reason if the entry is refused.
    """
    path = pathlib.Path(path)
    family = load_family(suite, env.get("family_id"))
    if new_entry and family["status"] == "draft" and sub_id not in suite.get("baselines", []):
        raise ValueError(f"{family['id']} is a draft: its members and caps can still change, so it takes no entries yet")
    want = {layout.member_file(m["label"]) for m in family["members"]}
    held = {p.name for p in path.iterdir()} - {ENVELOPE_FILE}
    if held != want:
        raise ValueError(f"a {family['id']} entry has one circuit file per member; "
                         f"missing {sorted(want - held)}, unexpected {sorted(held - want)}")
    circuits, hashes = {}, {}
    for m in family["members"]:
        name = layout.member_file(m["label"])
        raw = _read_regular(path / name, MAX_CIRCUIT_BYTES, name)
        if isinstance(raw, str):
            raise ValueError(raw)
        try:
            circuit = parse_circuit_text(raw, "the file")
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from None
        if circuit["task_id"] != m["task_id"]:
            raise ValueError(f"{name}: the circuit names task {circuit['task_id']!r}, "
                             f"but member {m['label']} is {m['task_id']!r}")
        circuits[m["label"]], hashes[name] = circuit, sha256_bytes(raw)
    reason = check_family_envelope(env, sub_id, family, hashes, suite,
                                   new_entry=new_entry)
    if reason:
        raise ValueError(reason)
    return family, circuits, hashes


def structural_family_entry(path, suite: dict):
    """A family entry's ranked figures without simulating it, or None if it is not a well-formed family entry.

    The caps and the envelope are checked, the error is not.
    """
    path = pathlib.Path(path)
    raw_env = _read_regular(path / ENVELOPE_FILE, MAX_ENVELOPE_BYTES, ENVELOPE_FILE)
    if isinstance(raw_env, str) or not is_family_envelope(raw_env):
        return None
    try:
        family, circuits, hashes = read_family_entry(path, path.name, parse_strict_json(raw_env), suite)
        resources = {m["label"]: count_resources(*validate_circuit_structure(circuits[m["label"]], m["task"], suite),
                                                   task_gate_set(m["task"]))
                     for m in family["members"]}
    except (OSError, ValueError):
        return None
    return {"submission_id": path.name, "family_id": family["id"], "task_role": family["role"], "passed": True,
            "baseline": path.name in suite.get("baselines", []), "artifact_sha256": layout.fingerprint(hashes),
            "sizes": family_sizes(family, resources)}


def _verify_family_dir(path, sub_id, env, t0, new_entry):
    """Verify a family entry. Every member is checked, so the receipt names each one that fails."""
    suite = load_suite()
    try:
        family, circuits, hashes = read_family_entry(path, sub_id, env, suite,
                                                     new_entry=new_entry)
    except ValueError as e:
        fid = env.get("family_id")
        return {**_rejection(str(e), t0, submission_id=sub_id), "family_id": fid if isinstance(fid, str) else None}
    members = {}
    for m in family["members"]:
        r = verify_circuit(circuits[m["label"]], submission_id=sub_id,
                           artifact_sha256=hashes[layout.member_file(m["label"])])
        members[m["label"]] = {"size": m["size"], "scored": m["scored"],
                               **{k: r.get(k) for k in ("task_id", "task_sha256", "artifact_sha256", "passed", "reason",
                                                        "evidence", "resources", "error", "fused_ops", "dense_ops",
                                                        "verify_seconds")}}
    failed = [f"member {label}: {r['reason']}" for label, r in members.items() if not r["passed"]]
    res = _rejection("; ".join(failed) or None, t0, submission_id=sub_id, artifact_sha256=layout.fingerprint(hashes),
                     manifest_sha256=sha256_file(TASKS_DIR / "MANIFEST.json"))
    res.update({
        "track_id": family["track"],
        "task_role": family["role"],
        "family_id": family["id"],
        "verification": {"tier": "static", "method": method_text(task_gate_set(family["members"][0]["task"]))},
        "environment": _environment(),
        "passed": not failed,
        # Only what every member earned.
        "evidence": [x for x in next(iter(members.values()))["evidence"]
                     if all(x in r["evidence"] for r in members.values())],
        "members": members,
        "baseline": sub_id in suite.get("baselines", []),
    })
    if not failed:
        res["sizes"] = family_sizes(family, {label: r["resources"] for label, r in members.items()})
    return res


def figures(receipt: dict) -> str:
    """The ranked figures and the error of a passed receipt, on one line."""
    res = receipt["resources"] if "sizes" not in receipt else receipt["sizes"][0]["resources"]
    line = ", ".join(f"{frontier.AXIS_NAME[a]} {{{a}}}" for a in frontier.objectives(res))
    if "sizes" not in receipt:
        return (line.format(**receipt["resources"])
                + f", error {receipt['error']['achieved_error']:.3e} on {receipt['task_id']}")
    worst = max(m["error"]["achieved_error"] for m in receipt["members"].values())
    return ("; ".join(f"{s['size']} qubits{'' if s['scored'] else ' (not scored)'}: " + line.format(**s["resources"])
                      for s in receipt["sizes"]) + f"; largest error {worst:.3e} on {receipt['family_id']}")


def _environment():
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "numpy": version("numpy"),
        "scipy": version("scipy"),
    }


def read_entry_circuit(path, raw_env: bytes, *, allow_upstream: bool = False):
    """The circuit bytes of a single-task entry, or a rejection reason (str).

    They are its circuit.txt, or, when submission.json gives the artifact by hash ({"kind": ..., "path":
    "circuit.txt", "sha256": ..., "size": ..., "blob": true, ...}, see layout.blob_artifact):
      1. if `sha256` is pinned in suite/blobs.json as an artifact (task baselines), fetch that pinned file;
      2. otherwise validate the contributor envelope's artifact fields (`url` on github.com releases, optional
         `encoding: "gzip"` with `compressed_sha256`/`compressed_size`, optional `tag`) and read mirror-first from this
         repository's release. Only when `allow_upstream=True` (PR checks before mirror-before-merge) may a 404 on the
         mirror fall back to the contributor's `artifact.url`.

    Such an entry commits submission.json alone. A missing or failing store asset raises blobs.BlobError, a fault of
    the store rather than of the entry; malformed envelope fields or bad gzip/hash mismatch return a rejection string.
    """
    path = pathlib.Path(path)
    art = layout.blob_artifact(raw_env)
    if art is None:
        return _read_regular(path / CIRCUIT_FILE, MAX_RECIPE_BYTES, CIRCUIT_FILE)  # parse_circuit_text applies the cap
    why = layout.problem((p.name for p in path.iterdir()), blob=True)
    if why:
        return f"the submission directory {why}"
    sha, size = art.get("sha256"), art.get("size")
    pins = blob_pins()
    pin = pins.get(sha) if isinstance(sha, str) else None
    if pin is not None:
        if pin["role"] != "artifact":
            return f"the blob {sha} is pinned as {pin['role']!r}, not 'artifact'"
        if pin["format"] != "text":
            return f"the artifact {sha} is pinned in format {pin['format']!r}; a circuit file is text"
        if isinstance(size, bool) or size != pin["size"]:
            return f"artifact.size must be {pin['size']}, the size suite/blobs.json pins for {sha}"
        # The larger cap, a block-encoding recipe's; parse_circuit_text then holds a gate list to MAX_CIRCUIT_BYTES.
        if pin["size"] > MAX_RECIPE_BYTES:
            return f"the artifact {sha} is {pin['size']} bytes, over the {MAX_RECIPE_BYTES}-byte cap of a circuit file"
        return blobs.read_bytes(sha, pins, role="artifact")
    if "url" not in art:
        return (f"artifact.sha256 {sha!r} is not listed in suite/blobs.json as an artifact; a contributor artifact "
                "given by hash must include artifact.url pointing to a GitHub release asset (issue #484)")
    release = blobs.default_release(SUITE_DIR / "blobs.json")
    try:
        entry, upstream = blobs.artifact_pin(
            art, release, max_uncompressed=MAX_RECIPE_BYTES, min_uncompressed=blobs.MIN_CONTRIBUTOR_BLOB_BYTES,
        )
    except ValueError as e:
        return str(e)
    try:
        return blobs.read_artifact_bytes(
            entry,
            upstream_url=upstream if allow_upstream else None,
            max_uncompressed=MAX_RECIPE_BYTES,
        )
    except ValueError as e:
        return str(e)


@blas_threads.one_thread  # receipts do not depend on the cores (verify/blas_threads.py)
def verify_submission_dir(path, *, new_entry: bool = False, allow_upstream: bool | None = None):
    """Verify submissions/<id>/: the envelope, the circuit or circuits, and that they agree."""
    t0 = time.perf_counter()
    path = pathlib.Path(path)
    try:
        # The directory and the one holding it (submissions/) must both be real:
        # a symlink at either level would let one id verify as another.
        for p in (path, path.absolute().parent):
            if not stat.S_ISDIR(os.lstat(p).st_mode):
                return _rejection("the submission must be a real directory, not a symlink or a file, "
                                  "inside a real directory", t0)
    except FileNotFoundError:
        return _rejection("the submission directory is missing", t0)
    sub_id = path.absolute().name
    if not SUBMISSION_ID_RE.fullmatch(sub_id):
        return _rejection("the submission directory name must be 1-128 characters of [a-z0-9-], "
                          "starting with a letter or digit", t0)
    raw_env = _read_regular(path / ENVELOPE_FILE, MAX_ENVELOPE_BYTES, ENVELOPE_FILE)
    if isinstance(raw_env, str):
        return _rejection(raw_env, t0, submission_id=sub_id)
    if is_family_envelope(raw_env):
        return _verify_family_dir(path, sub_id, parse_strict_json(raw_env), t0, new_entry)
    raw = read_entry_circuit(path, raw_env, allow_upstream=new_entry if allow_upstream is None else allow_upstream)
    if isinstance(raw, str):
        return _rejection(raw, t0, submission_id=sub_id)
    artifact = sha256_bytes(raw)
    try:
        env = parse_strict_json(raw_env)
        circuit = parse_circuit_text(raw)
    except ValueError as e:
        return _rejection(str(e), t0, submission_id=sub_id, artifact_sha256=artifact)
    reason = check_envelope(env, sub_id, circuit, artifact, load_suite(),
                            new_entry=new_entry)
    if reason:
        return _rejection(reason, t0, submission_id=sub_id, artifact_sha256=artifact)
    res = verify_circuit(circuit, submission_id=sub_id, artifact_sha256=artifact)
    # Baseline status comes from the trusted suite, never from the envelope.
    res["baseline"] = sub_id in load_suite().get("baselines", [])
    return res


BOUND_METHOD = "provable commutator bound in the Pauli norm, plus the exact error of every Clifford+T word"
PATCH_METHOD = ("provable commutator bound in the Pauli norm, its rows in the patch norm over the task's windows, plus "
                "the exact error of every Clifford+T word")
BLOCK_METHOD = (", plus the error of every local block, its clean-ancilla isometry simulated densely and compared with "
                "the exponential of its declared terms, with a proven rounding allowance")
SEGMENT_METHOD = (", for each segment of t in turn, summed over the segments by the triangle inequality (subadditivity "
                  "of half the diamond distance with mixtures)")


def _certified_receipt(formula, task, suite, t0, *, submission_id, task_digest, manifest_sha256, artifact_sha256):
    """The receipt of a formula for a task that is checked by a bound (verify/certified.py)."""
    try:
        cert = certified.certify(formula, task)
    except certified.WorkCap as e:
        return _rejection(str(e), t0, task=task, submission_id=submission_id, manifest_sha256=manifest_sha256,
                          artifact_sha256=artifact_sha256)
    passed = cert["certified_error"] <= task["epsilon"]
    mixed = certified.has_mixtures(formula)
    blocks = formula.has_blocks()
    statement = (
        "the averaged channel of the declared product formula, with each rotation compiled as its declared "
        "Clifford+T word or drawn from its mixture afresh and independently on every use, is within epsilon "
        "of the pinned target unitary in half the diamond norm, by a commutator bound computed in doubles "
        "with an allowance that bounds its rounding error, given round-to-nearest arithmetic and a cos and "
        "sin within an ulp, plus each term's bound; one fixed draw has no guarantee" if mixed else
        "the declared product formula, with each rotation compiled as its declared Clifford+T word, is within "
        "epsilon of the pinned target unitary in the phase-invariant spectral norm, by a commutator bound "
        "computed in doubles with an allowance that bounds its rounding error, given round-to-nearest "
        "arithmetic and a cos and sin within an ulp")
    if blocks:
        statement = statement.replace(
            "with each rotation compiled as its declared Clifford+T word",
            "with each rotation compiled as its declared Clifford+T word and each block as its declared Clifford+T "
            "gates on its qubits and ancillas").replace(
            "of the pinned target unitary in", "of the pinned target unitary, on inputs with every ancilla in |0> "
            "and with them back in |0>, in") + (
            ", plus each block's distance from the exponential of its declared terms, computed densely with a "
            "proven rounding allowance")
    segmented = isinstance(formula, certified.Segmented)
    if segmented:
        statement = statement.replace("the declared product formula", "the declared product formula of "
                                      f"{len(formula.segments)} segments applied in file order, each for its share of "
                                      "t,", 1)
    return {
        "schema_version": "0.1.0",
        "challenge_id": CHALLENGE_ID,
        "suite_version": suite["version"],
        "track_id": task["track"],
        "task_id": task["id"],
        "task_role": task.get("role"),
        "submission_id": submission_id,
        "artifact_sha256": artifact_sha256,
        "manifest_sha256": manifest_sha256,
        "task_sha256": task_digest,
        "evaluator_sha256": verifier_hashes(),
        "verification": {
            "tier": "static",
            "method": ((PATCH_METHOD if task.get("patch_windows") else BOUND_METHOD)
                       + (", or a bound on the half diamond distance of each mixture" if mixed else "")
                       + (BLOCK_METHOD if blocks else "") + (SEGMENT_METHOD if segmented else "")),
            "statement": None if not passed else statement,
        },
        "environment": _environment(),
        "passed": passed,
        "reason": None if passed else (f"certified error {cert['certified_error']:.6e} (formula bound "
                                       f"{cert['formula_bound']:.3e} + words {cert['word_error']:.3e}"
                                       + (f" + blocks {cert['block_error']:.3e}" if blocks else "")
                                       + f") > epsilon {task['epsilon']:.6e}"),
        "evidence": ["structurally_valid"] + (["correctness_checked", "bound_checked"] if passed else []),
        "resources": certified.resources(formula, task["target_qubits"]),
        "error": {
            "epsilon_target": task["epsilon"],
            # An upper bound, not the error: the board shows it as certified.
            "achieved_error": cert["certified_error"],
            "certified": True,
            **({"averaged_channel": True} if mixed else {}),
            "formula_bound": cert["formula_bound"],
            "word_error": cert["word_error"],
            **({"block_error": cert["block_error"], "largest_block_error": cert["largest_block_error"]}
               if blocks else {}),
        },
        "bound_work": cert["work"],
        "verify_seconds": round(time.perf_counter() - t0, 4),
    }


BLOCK_ENCODING_METHOD = ("exact structural check of the block: every label's operator derived from the gates, compared "
                         "with the task's Hamiltonian plus the declared shift coefficient by coefficient, with a proven "
                         "rounding bound and an mpmath recheck")


def eightfold_index(n):
    """The pairs pq (p >= q) and the quartets of the unique (pq|rs) of n orbitals, pq >= rs, in their stored order."""
    p, q = np.tril_indices(n)
    a, b = np.tril_indices(len(p))
    return p, q, a, b


def eightfold(values, n):
    """The (pq|rs) tensor of n orbitals from its unique values, stored with pq >= rs, p >= q and r >= s (row-major
    lower triangles), each value written to its 8 places."""
    p, q, a, b = eightfold_index(n)
    if values.shape != (len(a),):
        raise RuntimeError(f"{len(values)} unique two-body integrals, not {len(a)} for {n} orbitals")
    g = np.zeros((n,) * 4)
    P, Q, R, S = p[a], q[a], p[b], q[b]
    for i, j, k, l in ((P, Q, R, S), (Q, P, R, S), (P, Q, S, R), (Q, P, S, R)):
        g[i, j, k, l] = values
        g[k, l, i, j] = values
    return g


def _pauli_masks(p):
    x_mask = 0
    z_mask = 0
    for q, ch in enumerate(p):
        if ch in "XY":
            x_mask |= 1 << q
        if ch in "ZY":
            z_mask |= 1 << q
    return x_mask, z_mask


def _masks_to_pauli(x_mask, z_mask, n):
    out = []
    for q in range(n):
        xb = (x_mask >> q) & 1
        zb = (z_mask >> q) & 1
        out.append("Y" if xb and zb else "X" if xb else "Z" if zb else "I")
    return "".join(out)


def _canonical_pauli_terms(pairs, n, tid):
    """Validate and combine Pauli terms canonically, sorted by (x_mask, z_mask)."""
    combined = {}
    for p, c in pairs:
        if not isinstance(p, str) or len(p) != n or any(ch not in "IXYZ" for ch in p):
            raise RuntimeError(f"{tid}: invalid Pauli string {p!r} for {n} system qubits")
        val = float(c)
        if not math.isfinite(val):
            raise RuntimeError(f"{tid}: non-finite coefficient {c!r} for Pauli {p!r}")
        key = _pauli_masks(p)
        combined[key] = combined.get(key, 0.0) + val
    return [(_masks_to_pauli(xm, zm, n), c) for (xm, zm), c in sorted(combined.items()) if c != 0.0]


def block_encoding_target(task: dict):
    """The task's Hamiltonian as `block_encoding.Integrals` or canonical Pauli strings [(P, c), ...].

    Supports:
    - "integrals": inline one_body/two_body chemistry integrals;
    - "integrals-data": pinned .npz blob of one_body and two_body_unique;
    - "paulis": inline "terms" list of [pauli_string, coeff] on task["system_qubits"];
    - "paulis-data": pinned .npz blob of int64 x_mask/z_mask and float64 coeff arrays.
    """
    t = task["target"]
    form = t["form"]
    if form == "paulis":
        return _canonical_pauli_terms(t["terms"], task["system_qubits"], task["id"])
    if form == "paulis-data":
        n = task["system_qubits"]
        if n > 63:
            raise RuntimeError(f"{task['id']}: paulis-data int64 masks support at most 63 system qubits (got {n})")
        z = task_data(task)
        if not isinstance(z, dict) or not {"x_mask", "z_mask", "coeff"} <= set(z):
            raise RuntimeError(f"{task['id']}: its data file holds no x_mask, z_mask and coeff")
        xm = np.asarray(z["x_mask"], dtype=np.int64)
        zm = np.asarray(z["z_mask"], dtype=np.int64)
        co = np.asarray(z["coeff"], dtype=float)
        if not (xm.ndim == zm.ndim == co.ndim == 1 and len(xm) == len(zm) == len(co)):
            raise RuntimeError(f"{task['id']}: paulis-data arrays must be 1D of equal length")
        pairs = [(_masks_to_pauli(int(x), int(z_), n), float(c)) for x, z_, c in zip(xm, zm, co)]
        return _canonical_pauli_terms(pairs, n, task["id"])
    n = t["orbitals"]
    if form == "integrals":
        h, g = np.array(t["one_body"], dtype=float), np.array(t["two_body"], dtype=float).reshape((n,) * 4)
    elif form == "integrals-data":
        z = task_data(task)
        if not isinstance(z, dict) or not {"one_body", "two_body_unique"} <= set(z):
            raise RuntimeError(f"{task['id']}: its data file holds no one_body and two_body_unique")
        h, g = np.array(z["one_body"], dtype=float), eightfold(np.array(z["two_body_unique"], dtype=float), n)
    else:
        raise RuntimeError(f"unknown target form {form!r}")
    if h.shape != (n, n) or g.shape != (n,) * 4 or 2 * n != task["system_qubits"]:
        raise RuntimeError(f"{task['id']}: the target's integrals have the wrong shape")
    return block_encoding.Integrals(h, g, t.get("constant", 0.0), traceless=t.get("traceless", True))


def _arithmetic_receipt(circuit, task, suite, t0, *, submission_id, task_digest, manifest_sha256, artifact_sha256):
    """The receipt of an arithmetic entry (verify/arithmetic.py)."""
    r = arithmetic.check_entry(circuit["text"], task)
    if "resources" not in r:
        return _rejection(r["reason"], t0, task=task, submission_id=submission_id, manifest_sha256=manifest_sha256,
                          artifact_sha256=artifact_sha256)
    passed = r["passed"]
    return {
        "schema_version": "0.1.0",
        "challenge_id": CHALLENGE_ID,
        "suite_version": suite["version"],
        "track_id": task["track"],
        "task_id": task["id"],
        "task_role": task.get("role"),
        "submission_id": submission_id,
        "artifact_sha256": artifact_sha256,
        "manifest_sha256": manifest_sha256,
        "task_sha256": task_digest,
        "evaluator_sha256": verifier_hashes(),
        "verification": {
            "tier": "static",
            "method": ARITHMETIC_METHOD,
            "statement": None if not passed else (
                "on every basis-state input in the domain, the circuit maps |x>|0> to |x>|y(x)>|0> with y(x) inside "
                "the pinned tolerance, clean AND targets, exact measured AND_UNC targets, and every ancilla returned "
                "to 0 on all 2^k inputs, checked exhaustively by bit-parallel simulation") if not task["spec"].get(
                "dirty_bits") else (
                "on every address x and every value z of the dirty register, the circuit maps |x>|z>|0>|0> to "
                "|x>|z>|g(x)>|0> with g independent of z and g(x) inside the pinned tolerance on the domain, clean "
                "AND targets and exact measured AND_UNC targets, checked exhaustively on all 2^(k+d) patterns by "
                "bit-parallel simulation; by linearity the dirty register comes back in whatever state it was lent"),
        },
        "environment": _environment(),
        "passed": passed,
        "reason": r["reason"],
        "evidence": ["structurally_valid"] + (["correctness_checked"] if passed else []),
        "resources": r["resources"],
        "error": r.get("error", {"tolerance": task["spec"].get("tolerance", 0), "certified": False}),
        "arithmetic": r.get("arithmetic"),
        "verify_seconds": round(time.perf_counter() - t0, 4),
    }


def _block_encoding_receipt(circuit, task, suite, t0, *, submission_id, task_digest, manifest_sha256, artifact_sha256):
    """The receipt of a block-encoding entry (verify/block_encoding.py, recipes staged by verify/be_staged.py)."""
    r = block_encoding.check_entry(circuit["text"], task, block_encoding_target(task))
    if "resources" not in r:
        return _rejection(r["reason"], t0, task=task, submission_id=submission_id, manifest_sha256=manifest_sha256,
                          artifact_sha256=artifact_sha256)
    passed = r["passed"]
    err = r["error"]
    return {
        "schema_version": "0.1.0",
        "challenge_id": CHALLENGE_ID,
        "suite_version": suite["version"],
        "track_id": task["track"],
        "task_id": task["id"],
        "task_role": task.get("role"),
        "submission_id": submission_id,
        "artifact_sha256": artifact_sha256,
        "manifest_sha256": manifest_sha256,
        "task_sha256": task_digest,
        "evaluator_sha256": verifier_hashes(),
        "verification": {
            "tier": "static",
            "method": BLOCK_ENCODING_METHOD,
            "statement": None if not passed else (
                "with every qubit outside the system in 0, in and out, the block B of the circuit satisfies "
                "||alpha B - A|| <= delta in the spectral norm on the full system space, A the task's Hamiltonian plus "
                "the declared shift, and the leakage out of the block is at most delta; proven from the gates, with a "
                "rounding bound given round-to-nearest arithmetic, a correctly rounded square root and a cos and sin "
                "within an ulp, and rechecked in mpmath"),
        },
        "environment": _environment(),
        "passed": passed,
        "reason": r["reason"],
        "evidence": ["structurally_valid"] + (["correctness_checked", "bound_checked"] if passed else []),
        "resources": r["resources"],
        "error": {
            "delta_target": task["delta"],
            # An upper bound, not the error: the board shows it as certified.
            "achieved_error": err["bound"],
            "certified": True,
            **{k: err[k] for k in ("leakage", "operator_error", "word_error", "pg_error", "rounding", "form",
                                   "mpmath_recheck")},
        },
        "block_encoding": {k: r[k] for k in ("entry_form", "check", "built_sha256", "declared", "structure")},
        "verify_seconds": round(time.perf_counter() - t0, 4),
    }


MIXTURE_METHOD = (", with each mixture replaced by the polar factor of its mean, plus a bound on each mixture's half "
                  "diamond distance to it")
MIXTURE_STATEMENT = (
    "the averaged channel of the circuit, with every mixture drawn afresh and independently each time it runs, is "
    "within epsilon of the pinned target unitary in half the diamond norm on inputs with clean ancillas, by the bound "
    "d(W_hat) + sum of the mixtures' terms, with d computed in complex128 with an empirical numerical margin (not a "
    "proven rounding bound); one fixed draw has no guarantee")


@blas_threads.one_thread  # receipts do not depend on the cores (verify/blas_threads.py)
def verify_circuit(circuit: dict, *, submission_id=None, task=None, U_tgt=None, manifest_sha256=None,
                   artifact_sha256=None):
    """Run full Tier 1 static verification on a parsed circuit. Returns a result envelope.

    `circuit` is {"task_id", "n_qubits", "gates"} as parse_circuit_text returns
    it. submission_id defaults to the dictionary's own "submission_id" key, or
    "unnamed". artifact_sha256 is the SHA-256 of circuit.txt when the circuit
    came from a file.
    """
    t0 = time.perf_counter()
    suite = load_suite()
    if not isinstance(circuit, dict):
        return _rejection("the circuit must be a mapping of task_id, n_qubits and gates", t0,
                          artifact_sha256=artifact_sha256)
    reject = lambda reason, **kw: _rejection(reason, t0, artifact_sha256=artifact_sha256, **kw)  # noqa: E731

    if submission_id is None:
        submission_id = circuit.get("submission_id", "unnamed")
    if not isinstance(submission_id, str) or not SUBMISSION_ID_RE.fullmatch(submission_id):
        return reject("submission_id must be 1-128 characters of [a-z0-9-], starting with a letter or digit")
    if task is None:
        tid = circuit.get("task_id")
        if not isinstance(tid, str) or not tid:
            return reject("missing task_id", submission_id=submission_id)
        try:
            task, manifest_sha256 = load_task(tid)
        except ValueError as e:
            return reject(str(e), submission_id=submission_id)

    task_digest = task_sha256(task["id"]) if (TASKS_DIR / f"{task['id']}.json").exists() else None
    try:
        n_qubits, n_anc, gates = validate_circuit_structure(circuit, task, suite)
    except ValueError as e:
        return reject(str(e), task=task, submission_id=submission_id, manifest_sha256=manifest_sha256)

    if task.get("track") == ARITHMETIC_TRACK:
        return _arithmetic_receipt(gates, task, suite, t0, submission_id=submission_id, task_digest=task_digest,
                                   manifest_sha256=manifest_sha256, artifact_sha256=artifact_sha256)
    if task.get("track") == BLOCK_ENCODING_TRACK:
        return _block_encoding_receipt(gates, task, suite, t0, submission_id=submission_id, task_digest=task_digest,
                                       manifest_sha256=manifest_sha256, artifact_sha256=artifact_sha256)
    if isinstance(gates, certified.Formula):
        return _certified_receipt(gates, task, suite, t0, submission_id=submission_id, task_digest=task_digest,
                                  manifest_sha256=manifest_sha256, artifact_sha256=artifact_sha256)
    gate_set = task_gate_set(task)
    resources = count_resources(n_qubits, n_anc, gates, gate_set)
    mixed = "mixtures" in resources
    noise = noise_slack = 0.0
    longest = resources["total_gates"]
    if mixed:
        gates, noise, noise_slack, longest = mixture_certificate(gates)
    V_mat, idx, sim_cost = simulate_isometry(n_qubits, task["target_qubits"], gates)
    if U_tgt is None:
        U_tgt = target_unitary(task)
    # The fast phase search is accepted only with room for the numerical margin;
    # otherwise the exhaustive search runs, so a near-threshold verdict never
    # depends on the shortcut. That holds while the largest possible margin stays
    # below (1 - 0.999) * epsilon; test_fast_path_room_covers_the_largest_margin
    # pins it for every task, so moving the margin constants or the caps past it
    # fails the tests.
    # On a circuit with mixtures, the part they take is known before the search: d(W_hat) has only what is left.
    err_info = phase_invariant_isometry_error(V_mat, idx, U_tgt, accept_below=0.999 * task["epsilon"] - noise,
                                              reject_above=task["epsilon"] - noise)

    m = suite["numerical_margin"]
    # With mixtures, the margin is that of the longest circuit a draw can give, plus the slack of every delta_k.
    margin = max(m["floor"], m["drift_factor"] * err_info["unitarity_drift"] + m["per_gate"] * longest) + noise_slack
    achieved = err_info["achieved_error"] + noise
    numerical_upper = achieved + margin
    unitary_ok = err_info["unitarity_drift"] <= suite["numerical_unitarity_tol"]
    tol_ok = numerical_upper <= task["epsilon"]
    passed = unitary_ok and tol_ok

    evidence = ["structurally_valid"]
    reason = None
    if not unitary_ok:
        reason = f"unitarity drift {err_info['unitarity_drift']:.3e} exceeds {suite['numerical_unitarity_tol']:.1e}"
    elif not tol_ok:
        reason = ((f"certificate {achieved:.6e} (circuit of polar factors {err_info['achieved_error']:.3e} + mixtures "
                   f"{noise:.3e})" if mixed else f"error {err_info['achieved_error']:.6e}")
                  + f" + margin {margin:.2e} = {numerical_upper:.6e} > epsilon {task['epsilon']:.6e}")
    else:
        evidence += ["correctness_checked", "numerically_checked"]

    return {
        "schema_version": "0.1.0",
        "challenge_id": CHALLENGE_ID,
        "suite_version": suite["version"],
        "track_id": task["track"],
        "task_id": task["id"],
        "task_role": task.get("role"),
        "submission_id": submission_id,
        "artifact_sha256": artifact_sha256,
        "manifest_sha256": manifest_sha256,
        "task_sha256": task_digest,
        "evaluator_sha256": verifier_hashes(),
        "verification": {
            "tier": "static",
            "method": method_text(gate_set) + (MIXTURE_METHOD if mixed else ""),
            "statement": (None if not passed else MIXTURE_STATEMENT if mixed else
                f"circuit over the pinned {GATE_SET_NAME[gate_set]} gate set implements the pinned target unitary "
                "within epsilon in the phase-invariant clean-ancilla isometry norm, computed in "
                "complex128 with an empirical numerical margin (not a proven rounding bound)"
            ),
        },
        "environment": _environment(),
        "passed": passed,
        "reason": reason,
        "evidence": evidence,
        "resources": resources,
        "error": {
            "epsilon_target": task["epsilon"],
            "achieved_error": achieved,
            **({"averaged_channel": True, "polar_circuit_error": err_info["achieved_error"], "mixture_error": noise}
               if mixed else {}),
            "numerical_margin": margin,
            "numerical_upper_bound": numerical_upper,
            "unitarity_drift": err_info["unitarity_drift"],
            "ancilla_leakage": err_info["ancilla_leakage"],
            "optimal_global_phase": err_info["optimal_global_phase"],
            "phase_search": err_info["phase_search"],
            # A bound from below on the unitary's error; for a channel it bounds only the circuit of polar factors.
            **({} if mixed else {"numerical_lower_bound": err_info["lower_bound"]}),
        },
        "fused_ops": sim_cost["fused_ops"],
        "dense_ops": sim_cost["dense_ops"],
        "verify_seconds": round(time.perf_counter() - t0, 4),
    }


def main():
    ap = argparse.ArgumentParser(description="Verify a submission directory, or a circuit.txt on its own.")
    ap.add_argument("path", help="submissions/<id>/ directory, or a circuit.txt file")
    ap.add_argument("--out", help="Optional path to write verification receipt JSON")
    args = ap.parse_args()

    p = pathlib.Path(args.path)
    res = verify_submission_dir(p) if p.is_dir() else verify_circuit_file(p)
    text = json.dumps(res, indent=1) + "\n"
    if args.out:
        pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(args.out).write_text(text)
    else:
        print(text)
    raise SystemExit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
