"""Which files a submission directory holds, and the fingerprint that says when two entries hold the same circuits.

An entry for one task holds submission.json and circuit.txt. An entry for a
family holds submission.json and one circuit.<member>.txt for each member of
the family, such as circuit.8q.txt, where <member> is the label suite.json
gives it. The verifier checks that the members are exactly the family's; the
checks that run before it only know the shape.

Stdlib only: the pull-request checks import it before any environment is installed.
"""

import hashlib
import json
import re

CIRCUIT_FILE = "circuit.txt"
ENVELOPE_FILE = "submission.json"
LABEL_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
_MEMBER_FILE_RE = re.compile(r"circuit\.(" + LABEL_RE.pattern + r")\.txt")

# The lines of a Clifford+T circuit file. verify.py parses with the same patterns.
CIRCUIT_MAGIC = "synthesis-circuit 2"
MAX_CIRCUIT_BYTES = 8 * 1024 * 1024  # a circuit at the 400k gate cap takes about 4.5 MB
INDEX = r"(0|[1-9][0-9]{0,2})"
# A run may hold mixtures, {count:word,...}, which only the tasks with "mixtures": true accept (verify/mixtures.py).
RUN_RE = re.compile(INDEX + r" ((?:[HSsXYZTt]|\{[0-9:,HSsXYZTt-]{1,1000000}\})+)")
GATE_2Q_RE = re.compile(r"(CNOT|CZ) " + INDEX + " " + INDEX)


def member_file(label):
    """The file name of a family member's circuit."""
    return f"circuit.{label}.txt"


def is_member_file(name):
    return _MEMBER_FILE_RE.fullmatch(name) is not None


def is_circuit(name):
    """Whether `name` is the file name of a circuit, in either kind of entry."""
    return name == CIRCUIT_FILE or is_member_file(name)


def problem(names):
    """None if `names` are the files of a well-formed submission directory, else a reason."""
    names = set(names)
    circuits = names - {ENVELOPE_FILE}
    if ENVELOPE_FILE in names and (circuits == {CIRCUIT_FILE}
                                   or (len(circuits) > 1 and all(is_member_file(n) for n in circuits))):
        return None
    return (f"must hold exactly {ENVELOPE_FILE} and {CIRCUIT_FILE}, or for a family {ENVELOPE_FILE} and one "
            "circuit.<member>.txt per member")


def fingerprint(hashes):
    """One SHA-256 for an entry's circuits, from {file name: SHA-256 of the file}.

    For circuit.txt alone it is the file's own SHA-256. For a family it is the
    SHA-256 of what `sha256sum circuit.*.txt` prints, sorted by file name.
    """
    if set(hashes) == {CIRCUIT_FILE}:
        return hashes[CIRCUIT_FILE]
    listing = "".join(f"{hashes[n]}  {n}\n" for n in sorted(hashes))
    return hashlib.sha256(listing.encode("ascii")).hexdigest()


def unscored_tasks(suite_file):
    """The task ids of the family members suite.json does not score. A tree without a suite has none."""
    try:
        with open(suite_file, encoding="utf-8") as f:
            suite = json.load(f)
    except FileNotFoundError:
        return frozenset()
    return frozenset(m["task_id"] for f in suite.get("families", []) for m in f["members"] if not m["scored"])


def layer_order(blocks):
    """The text of two-qubit gates in one fixed order, from (qubit, qubit, text) for each gate in circuit order.

    The order is by layer (one more than the last layer that touches either
    qubit), then by smallest qubit. Gates of one layer are on disjoint qubits,
    so gates that share a qubit keep their order, and two lists that differ only
    by swapping gates on disjoint qubits give the same text. `text` is the gate's
    line with the single-qubit runs before it, which move along with it.
    """
    layer, out = {}, []
    for a, b, text in blocks:
        layer[a] = layer[b] = n = max(layer.get(a, 0), layer.get(b, 0)) + 1
        out.append((n, min(a, b), text))
    out.sort(key=lambda block: block[:2])
    return "".join(text for _, _, text in out)


def reordered(data):
    """A Clifford+T circuit file with its two-qubit gates in layer_order; any other bytes unchanged.

    The bytes may come from an open pull request that nothing has checked yet,
    so this never raises. It reorders only lines that are placed as the parser
    in verify.py requires, where each run belongs to the gate after it. Bytes
    that are too long, not ASCII, off the grammar or under another first line
    come back as they are: the parser refuses them or, as for
    synthesis-circuit-rz, allows only one order anyway. Reordering changes
    neither the header nor whether the parser accepts a file, so a file it
    refuses never comes out equal to one it accepts.
    """
    if (len(data) > MAX_CIRCUIT_BYTES or not data.startswith(CIRCUIT_MAGIC.encode() + b"\n")
            or not data.endswith(b"\n") or not data.isascii()):
        return data
    lines = data.decode("ascii")[:-1].split("\n")
    blocks, runs = [], {}  # runs: {qubit: line} since the last two-qubit gate
    for line in lines[3:]:
        m = RUN_RE.fullmatch(line)
        if m:
            q = int(m.group(1))
            if q in runs:
                return data
            runs[q] = line + "\n"
            continue
        m = GATE_2Q_RE.fullmatch(line)
        if not m:
            return data
        a, b = int(m.group(2)), int(m.group(3))
        if a == b or (m.group(1) == "CZ" and a > b) or list(runs) != [q for q in (a, b) if q in runs]:
            return data
        blocks.append((a, b, "".join(runs.values()) + line + "\n"))
        runs = {}
    if list(runs) != sorted(runs):
        return data
    return ("\n".join(lines[:3]) + "\n" + layer_order(blocks) + "".join(runs.values())).encode("ascii")


def same_circuit(family):
    """How entries with one duplicate_fingerprint match, for a refusal."""
    return ("the same gates" + (" at every scored size" if family else "")
            + ", up to the order of two-qubit gates on disjoint qubits")


def duplicate_fingerprint(circuits, unscored, reorder=True):
    """The fingerprint two entries share when one is a duplicate of the other, from {file name: bytes}.

    Circuits for the tasks in `unscored` are left out: they never rank, so
    changing one does not make a new entry. The task is read from the circuit's
    second line; one that names the wrong task is refused by the verifier.

    The order of two-qubit gates on disjoint qubits does not count (see
    `reordered`), so this is not always the SHA-256 of the file, which is what
    receipts and submission.json record. Without `reorder` the bytes are hashed
    as they are.
    """
    scored = {n: d for n, d in circuits.items()
              if d.split(b"\n", 2)[1:2] not in [[b"task " + t.encode()] for t in unscored]}
    return fingerprint({n: hashlib.sha256(reordered(d) if reorder else d).hexdigest()
                        for n, d in (scored or circuits).items()})
