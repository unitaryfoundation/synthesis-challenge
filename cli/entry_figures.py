"""The committed entries' ranked figures, for the commands that list or compare them.

Checking an entry's structure means parsing its whole circuit, which takes a second or two for the largest. So an entry
for another task is skipped on its header alone, the rest are checked in parallel, and each result is kept in
`build/entry-figures.json`. A result is stored under a hash of everything it depends on: the entry's files, the suite,
the tasks and the code. Any change to one of them means a fresh check, and the file can be deleted at any time.
"""

import concurrent.futures
import hashlib
import json
import os
import pathlib
import stat
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "verify"))
import verify  # noqa: E402

STORE = ROOT / "build" / "entry-figures.json"
STORE_LIMIT = 2000  # results kept, the most recently added ones
PARALLEL_FROM = 8  # entries to check before starting processes is worth it
MAX_PROCESSES = 4


def structural_entry(d, suite, tasks_by_id):
    """One entry's figures without simulating it, or None if the verifier would refuse it for its structure."""
    return _task_entry(d, suite, tasks_by_id) or verify.structural_family_entry(d, suite)


def _task_entry(d, suite, tasks_by_id):
    sid = d.name
    raw_env = verify._read_regular(d / verify.ENVELOPE_FILE, verify.MAX_ENVELOPE_BYTES, verify.ENVELOPE_FILE)
    raw = verify._read_regular(d / verify.CIRCUIT_FILE, verify.MAX_CIRCUIT_BYTES, verify.CIRCUIT_FILE)
    if isinstance(raw_env, str) or isinstance(raw, str):
        return None
    artifact = verify.sha256_bytes(raw)
    try:
        env = verify.parse_strict_json(raw_env)
        circuit = verify.parse_circuit_text(raw)
        task = tasks_by_id.get(circuit["task_id"])
        if task is None or verify.check_envelope(env, sid, circuit, artifact, suite):
            return None
        n_qubits, n_anc, parsed = verify.validate_circuit_structure(circuit, task, suite)
    except (ValueError, RecursionError):
        return None
    return {
        "submission_id": sid,
        "task_id": circuit["task_id"],
        "baseline": sid in suite["baselines"],
        "passed": True,
        "artifact_sha256": artifact,
        "resources": verify.count_resources(n_qubits, n_anc, parsed, verify.task_gate_set(task)),
    }


def declared_target(d):
    """The task or family an entry says it is for, from its headers alone, or None if they do not say."""
    raw_env = verify._read_regular(d / verify.ENVELOPE_FILE, verify.MAX_ENVELOPE_BYTES, verify.ENVELOPE_FILE)
    if isinstance(raw_env, bytes) and verify.is_family_envelope(raw_env):
        family = verify.parse_strict_json(raw_env).get("family_id")
        return family if isinstance(family, str) else None
    raw = verify._read_regular(d / verify.CIRCUIT_FILE, verify.MAX_CIRCUIT_BYTES, verify.CIRCUIT_FILE)
    lines = raw.split(b"\n", 2) if isinstance(raw, bytes) else []
    if len(lines) < 3 or not lines[1].startswith(b"task "):
        return None
    return lines[1][5:].decode("ascii", "replace")


def figures(dirs, suite, *, only=None):
    """{id: figures} of the entries in `dirs` that pass every check short of the error simulation.

    With `only`, a set of task and family ids, entries that declare another target are left out unread.
    """
    dirs = [d for d in dirs if only is None or declared_target(d) in (None, *only)]
    if not dirs:
        return {}
    tasks_by_id = {t["id"]: verify.load_task(t["id"])[0] for t in suite["tasks"]}
    context = _context(suite, tasks_by_id)
    keys = {d: _key(d, context) for d in dirs}
    stored = _load()
    found = {d: stored[k] for d, k in keys.items() if k in stored}
    missing = [d for d in dirs if d not in found]
    if missing:
        # Always, and on stderr: piped, in CI or for an agent, a silent wait of minutes would look like a hang.
        print(f"checking {len(missing)} entries; the next run reuses the results", file=sys.stderr, flush=True)
        fresh = dict(zip(missing, _check(missing, suite, tasks_by_id), strict=True))
        found.update(fresh)
        # Keyed on the files as they were before the check: if one changed meanwhile, keep nothing.
        _save({keys[d]: e for d, e in fresh.items() if keys[d] and _key(d, context) == keys[d]})
    return {d.name: found[d] for d in dirs if found[d]}


def _check(dirs, suite, tasks_by_id):
    processes = min(MAX_PROCESSES, os.cpu_count() or 1, len(dirs))
    if len(dirs) < PARALLEL_FROM or processes < 2:
        return [structural_entry(d, suite, tasks_by_id) for d in dirs]
    n = len(dirs)
    with concurrent.futures.ProcessPoolExecutor(processes) as pool:
        return list(pool.map(structural_entry, dirs, [suite] * n, [tasks_by_id] * n))


def _context(suite, tasks_by_id):
    """A hash of what a result depends on besides the entry itself."""
    members = {m["task_id"]: verify.load_task(m["task_id"])[0] for f in suite.get("families", []) for m in f["members"]}
    h = hashlib.sha256(json.dumps([suite, tasks_by_id, members], sort_keys=True).encode())
    for path in [pathlib.Path(__file__), *sorted((ROOT / "verify").glob("*.py"))]:
        h.update(f"\0{path.name}\0{hashlib.sha256(path.read_bytes()).hexdigest()}".encode())
    return h.hexdigest()


def _key(d, context):
    """A hash of the entry's id and files with `context`, or None if it holds anything but regular files."""
    h = hashlib.sha256(f"{context}\0{d.name}".encode())
    try:
        for path in sorted(d.iterdir()):
            st = path.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_size > max(verify.MAX_CIRCUIT_BYTES, verify.MAX_ENVELOPE_BYTES):
                return None
            h.update(f"\0{path.name}\0{hashlib.sha256(path.read_bytes()).hexdigest()}".encode())
    except OSError:
        return None
    return h.hexdigest()


def _load():
    try:
        stored = json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stored if isinstance(stored, dict) else {}


def _save(results):
    """Add `results` to the store. Failing to write only costs the next run its head start."""
    if not results:
        return
    kept = dict(list({**_load(), **results}.items())[-STORE_LIMIT:])
    tmp = None
    try:
        STORE.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=STORE.parent, prefix=STORE.name, delete=False, encoding="utf-8") as f:
            tmp = f.name
            json.dump(kept, f)
        os.replace(tmp, STORE)
    except OSError:
        if tmp:
            pathlib.Path(tmp).unlink(missing_ok=True)
