"""Which files a submission directory holds, and the fingerprint that identifies its circuits.

An entry for one task holds submission.json and circuit.txt. An entry for a
family holds submission.json and one circuit.<member>.txt for each member of
the family, such as circuit.8q.txt, where <member> is the label suite.json
gives it. The verifier checks that the members are exactly the family's; the
checks that run before it only know the shape.

Stdlib only: the pull-request checks import it before any environment is installed.
"""

import hashlib
import re

CIRCUIT_FILE = "circuit.txt"
ENVELOPE_FILE = "submission.json"
LABEL_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
_MEMBER_FILE_RE = re.compile(r"circuit\.(" + LABEL_RE.pattern + r")\.txt")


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
