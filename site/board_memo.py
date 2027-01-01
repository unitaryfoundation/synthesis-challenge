"""The board's receipt memo: a receipt is reused only while nothing it depends on has changed.

The board re-verifies every entry when it is built. With a memo directory (site.yml keeps one in the Actions
cache) a receipt computed by an earlier build is served again when its key matches, and the key of an entry is
the SHA-256 of everything its receipt depends on, worked out from what verify/verify.py reads on that entry's
path (`dependencies`):

- the entry's own files, of which an artifact given by hash ("blob": true) is its SHA-256: the pinned file is
  checked against that hash before it is read;
- the runtime (Python, numpy, scipy, the machine) and every file of `site_data.memo_key_paths` that is not one of
  the verifier's files (uv.lock, pyproject.toml, .python-version);
- each verifier file whole (verify.VERIFIER_FILES), except four that are cut down to the part the entry reads:
  - suite/suite.json: the suite entry of the entry's own task, or of its family and of its members, whether its
    id is a baseline, whether its declared version and tags are accepted (or the whole lists when they are not),
    and every other key, except the ones no verifier module reads (UNREAD_SUITE_KEYS);
  - suite/tasks/MANIFEST.json: the entries of the entry's tasks, with the SHA-256 of each task file;
  - schemas/PINS.json: the one pin the verifier checks, that of the envelope schema (the schema of a block-encoding
    declaration is a verifier file whole; its pin, like that of suite/blobs.json's schema, is checked when the memo
    starts);
  - suite/blobs.json: the pins of the files kept outside git that the entry reads, its artifact if it gives it by
    hash and the data file of each of its tasks (verify/blobs.py);
  - verify/certified.py and verify/mixtures.py (PATH_MODULES), on a path that never runs them: only the names the
    other paths read from them. certified.py runs for a task checked by a bound and for a formula file; mixtures.py
    for those, for a task with mixtures and for a circuit file with a "{" in it. On a path that runs one, the
    top-level code reachable from every name any other verifier file reads from it (`verifier_reads`).

An entry that cannot be read that far (an unreadable envelope, an unknown family, a circuit without its task
line) depends on every verifier file whole, as every entry did before.

A receipt also records the suite version, the SHA-256 of MANIFEST.json and of every verifier file. Those can change
without changing the verdict, so a reused receipt gets the current values (`restamp`): it is then the receipt a
fresh run would give, its verify_seconds aside. tests/test_board_memo.py checks that against fresh runs for each
path, and that a change to each kind of input recomputes exactly the entries it can move; reverify.yml compares the
memo with its weekly fresh run (`audit`).

When verify.py starts reading a new key of suite.json, or a new name of certified.py or mixtures.py, the tests
fail until the lists here say whether the key or name is read on every path.
"""

import ast
import hashlib
import json
import math
import os
import pathlib
import platform
import re
import sys
import tempfile
from importlib.metadata import version

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
import envelope_schema  # noqa: E402
import layout  # noqa: E402
import verify  # noqa: E402

# 6: frontier.py sliced to names verify.py reads, certified.py/mixtures.py hashed by reachable top-level AST on
# formula paths, and runtime environment hashes Python/numpy/scipy/mpmath instead of whole uv.lock/pyproject.toml.
MEMO_FORMAT = 6
SUITE_FILE = "suite/suite.json"
MANIFEST_FILE = "suite/tasks/MANIFEST.json"
PINS_FILE = "schemas/PINS.json"
BLOBS_FILE = "suite/blobs.json"
SCHEMA_NAME = "submission.schema.json"
RUNTIME = ("python", "machine", "numpy", "scipy")
# Lockfile remains in memo_key_paths() so sweep_scope.py still triggers CI sweep/heavy checks,
# but is excluded from receipt memo keys so dev-only dependency bumps do not invalidate verified receipts.
ENV_EXCLUDED_FILES = frozenset({"uv.lock"})

# A verifier module that only some paths run, with every name verify.py reads from it on the others: certified.py
# is read on every path for its magic line, the kind of a parsed formula and the class of one, mixtures.py for the
# class of a mixture. On a path that does not run the module, the key holds those names' values, not the file.
PATH_MODULES = {
    "verify/certified.py": ("MAGIC", "MAGICS", "KIND", "Formula"),
    "verify/mixtures.py": ("Mixture",),
}
# Names verify/verify.py reads from modules that are always imported but whose other code (e.g. frontier.replay)
# never runs inside verification.
ALWAYS_SLICED_MODULES = {
    "verify/frontier.py": ("OBJECTIVES", "AXES", "ARITHMETIC_AXES", "BLOCK_AXES", "AXIS_NAME", "objectives"),
}
# Modules held, on a path that runs them, by the top-level code reachable from the names the other verifier files
# read from them (`verifier_reads`), so an edit to a helper nothing calls keeps every key.
REACHABLE_MODULES = ("verify/certified.py", "verify/mixtures.py")

# Top-level keys of suite.json that no verifier module reads: they describe the suite to people and to the board.
# A key not listed here, a new one included, is in every key whole.
UNREAD_SUITE_KEYS = frozenset({
    "status", "gate_set", "epsilon", "identity_floor_factor", "significance_bar", "significance_bar_status",
    "tracks", "smoke_task", "dense_op_caps_status", "baselines_status", "evolution_time_rule", "error_space",
    "method_tags_status",
})
# Keys the key holds only in part (_suite_view). tasks_manifest_sha256 is replaced by the manifest entries of the
# entry's tasks; load_board checks the pin itself, on every task, every build.
NARROWED_SUITE_KEYS = frozenset({"tasks", "families", "baselines", "version", "compatible_versions", "method_tags",
                                 "tasks_manifest_sha256"})

_SAFE_TASK_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,199}")
_MISSING = object()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(obj) -> str:
    return _sha(json.dumps(obj, sort_keys=True).encode("utf-8"))


def reachable_source_digest(source: str, roots) -> str | None:
    """SHA-256 of the AST of top-level statements and definitions reachable from `roots`.

    Uncalled top-level helper functions/classes are excluded so adding or editing dead helpers does not bust
    receipt memos. Returns None on SyntaxError so callers fall back to the whole-file hash.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    defs = {}
    always = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defs.setdefault(node.name, []).append(node)
        else:
            always.append(node)
    root_set = set(roots)
    reachable_nodes = list(always)
    seen_defs = set()
    queue = [name for name in root_set if name in defs]
    for node in always:
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and sub.id in defs:
                queue.append(sub.id)
    while queue:
        name = queue.pop()
        if name in seen_defs:
            continue
        seen_defs.add(name)
        for dnode in defs.get(name, ()):
            reachable_nodes.append(dnode)
            for sub in ast.walk(dnode):
                if isinstance(sub, ast.Name) and sub.id in defs and sub.id not in seen_defs:
                    queue.append(sub.id)
    # Preserve source order for determinism.
    reachable_ids = {id(n) for n in reachable_nodes}
    ordered = [ast.dump(n, include_attributes=False) for n in tree.body if id(n) in reachable_ids]
    return _digest(ordered)


def _named_ast_digest(source: str, names) -> str | None:
    """SHA-256 of the AST of top-level assignments and defs whose names are reachable from `names`."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    by_name = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            by_name.setdefault(node.name, []).append(node)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    by_name.setdefault(t.id, []).append(node)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            by_name.setdefault(node.target.id, []).append(node)
    seen = set()
    queue = [n for n in names if n in by_name]
    picked_ids = set()
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        seen.add(name)
        for node in by_name.get(name, ()):
            picked_ids.add(id(node))
            for sub in ast.walk(node):
                if isinstance(sub, ast.Name) and sub.id in by_name and sub.id not in seen:
                    queue.append(sub.id)
    ordered = [ast.dump(n, include_attributes=False) for n in tree.body if id(n) in picked_ids]
    return _digest(ordered)


def verifier_reads(rel, root=None):
    """The names the other verifier files read from the module `rel`, or None when the scan cannot tell.

    A read is `<module>.<name>` or `from <module> import <name>`, in any verifier file but the module itself (its own
    calls are followed by `reachable_source_digest`). The scan gives up, and the module is then in every key whole,
    when a verifier file does not parse, imports the module under another name or with `*`, or uses the module
    object other than to read a name from it (passed to getattr, bound to another name, ...).
    """
    root = pathlib.Path(root or verify.ROOT)
    stem = pathlib.Path(rel).stem
    reads = set()
    for other in verify.VERIFIER_FILES:
        if other == rel or not other.endswith(".py"):
            continue
        try:
            tree = ast.parse((root / other).read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            return None
        attr_values = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == stem:
                attr_values.add(id(node.value))
                reads.add(node.attr)
            elif isinstance(node, ast.Import):
                if any(a.name == stem and a.asname not in (None, stem) for a in node.names):
                    return None
            elif isinstance(node, ast.ImportFrom):
                if node.module == stem and not node.level:
                    for a in node.names:
                        if a.name == "*":
                            return None
                        reads.add(a.name)
                elif any(a.name == stem and a.asname not in (None, stem) for a in node.names):
                    return None
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == stem and id(node) not in attr_values:
                return None
    return tuple(sorted(reads))


def environment(root, key_paths) -> dict:
    """The runtime and every file of `key_paths` that is not a verifier file or excluded lockfile."""
    inputs = {}
    for rel in key_paths:
        if rel in verify.VERIFIER_FILES or rel in ENV_EXCLUDED_FILES:
            continue
        path = pathlib.Path(root) / rel
        if not path.is_file():
            path = ROOT / rel
        inputs[rel] = verify.sha256_file(path) if path.is_file() else None
    return {"inputs_sha256": inputs, "python": platform.python_version(), "machine": platform.machine(),
            "numpy": version("numpy"), "scipy": version("scipy"), "mpmath": version("mpmath")}


def legacy_environment(root, key_paths) -> dict:
    """The environment of the format-3 key, which hashed every file of `key_paths`."""
    inputs = {}
    for rel in key_paths:
        path = pathlib.Path(root) / rel
        if not path.is_file():
            path = ROOT / rel
        inputs[rel] = verify.sha256_file(path) if path.is_file() else None
    env = environment(root, ())
    env["inputs_sha256"] = inputs
    return env


def module_is_inert(source: str) -> bool:
    """Whether importing a module only defines names: no statement at its top level that could act on anything else.

    A docstring, imports of the standard library or of the verifier's own modules other than verify.py, function
    and class definitions, and assignments to plain names. A module with anything else is in every key whole.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    for i, node in enumerate(tree.body):
        if isinstance(node, ast.Expr) and i == 0 and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if any(n.split(".")[0] in ("verify", "site_data", "board_memo") for n in names):
                return False
            continue
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
            continue
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            continue
        return False
    return True


def interface(module, names):
    """The values of `names` in `module` as the key holds them, or None if one is neither a constant nor a class.

    A constant is None, a string, a number, a bool or a tuple of strings.

    A class is held by its bases and its metaclass: all the other paths do with one is isinstance.
    """
    out = {}
    for name in names:
        obj = getattr(module, name, _MISSING)
        if obj is _MISSING:
            out[name] = ["missing"]
        elif isinstance(obj, type):
            out[name] = ["class", [f"{c.__module__}.{c.__qualname__}" for c in obj.__mro__],
                         f"{type(obj).__module__}.{type(obj).__qualname__}"]
        elif obj is None or isinstance(obj, (str, int, float, bool)):
            out[name] = ["value", repr(obj)]
        elif isinstance(obj, tuple) and all(isinstance(x, str) for x in obj):  # certified.MAGICS
            out[name] = ["value", repr(obj)]
        else:
            return None
    return out


class Context:
    """What every entry's key is read from, loaded once per build."""

    def __init__(self, root, suite, key_paths):
        self.suite = suite
        self.vhashes = verify.verifier_hashes()
        self.environment = environment(root, key_paths)
        self.legacy_environment = legacy_environment(root, key_paths)
        manifest_path = verify.TASKS_DIR / "MANIFEST.json"
        self.manifest_sha256 = verify.sha256_file(manifest_path)
        self.manifest_tasks = json.loads(manifest_path.read_text()).get("tasks", {})
        self.pins = json.loads((verify.ROOT / PINS_FILE).read_text())
        try:  # {sha256: pin}; a pin file that cannot be read this way puts every entry's key on the whole file
            blobs_doc = json.loads((verify.SUITE_DIR / "blobs.json").read_text())
            self.blob_pins = {b["sha256"]: b for b in blobs_doc["blobs"]}
        except (OSError, ValueError, KeyError, TypeError):
            self.blob_pins = None
        try:
            self.accepted_versions = verify.accepted_suite_versions(suite)
        except ValueError:
            self.accepted_versions = None
        # A module whose names cannot be held, or that does more than define them, is in every key whole.
        self.interfaces = {}
        for rel, names in PATH_MODULES.items():
            module = sys.modules.get(pathlib.Path(rel).stem)
            source = (verify.ROOT / rel).read_text(encoding="utf-8")
            iface = interface(module, names) if module is not None else None
            if rel in verify.VERIFIER_FILES and iface is not None and module_is_inert(source):
                self.interfaces[rel] = iface
        self.always_slices = {}
        for rel, names in ALWAYS_SLICED_MODULES.items():
            if rel not in verify.VERIFIER_FILES:
                continue
            source = (verify.ROOT / rel).read_text(encoding="utf-8")
            if module_is_inert(source):
                digest = _named_ast_digest(source, names)
                if digest is not None:
                    self.always_slices[rel] = digest
        self.reachable_digests = {}
        for rel in REACHABLE_MODULES:
            roots = verifier_reads(rel) if rel in verify.VERIFIER_FILES else None
            if roots is None:
                continue
            source = (verify.ROOT / rel).read_text(encoding="utf-8")
            digest = reachable_source_digest(source, roots)
            if digest is not None:
                self.reachable_digests[rel] = digest
        self.whole = {f: self.vhashes[f] for f in verify.VERIFIER_FILES}


def _read_entry(d: pathlib.Path):
    """{file name: bytes} of a submission directory, or None if it is not made of regular files in the known layout.

    A directory with any other file in it is not memoized: a stray file can change a family entry's verdict.
    """
    if d.is_symlink():
        return None
    files = sorted(d.iterdir())
    if any(p.is_symlink() or not p.is_file() for p in files):
        return None
    env = d / verify.ENVELOPE_FILE
    blob = env in files and layout.blob_artifact(env.read_bytes()) is not None
    if layout.problem((p.name for p in files), blob=blob):
        return None
    return {p.name: p.read_bytes() for p in files}


def _scope(sid, env_raw, circuits, ctx, blob=None):
    """What the entry reads beyond its own files: its tasks, its family and the paths it takes. None if unclear."""
    try:
        env = verify.parse_strict_json(env_raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(env, dict):
        return None
    family_id = None
    if verify.is_family_envelope(env_raw):
        family_id = env.get("family_id")
        meta = [f for f in ctx.suite.get("families", []) if isinstance(f, dict) and f.get("id") == family_id]
        if not isinstance(family_id, str) or not meta:
            return None
        try:
            task_ids = [m["task_id"] for m in meta[0]["members"]]
        except (KeyError, TypeError):
            return None
    elif blob is not None:
        # The task is named inside the pinned file, which the key does not read: it takes the envelope's. A file
        # that names another task is refused on its task_ids, by a reason that depends only on the two.
        named = env.get("task_ids")
        if not isinstance(named, list) or len(named) != 1 or not isinstance(named[0], str):
            return None
        task_ids = [named[0].partition("@")[0]]
    else:
        lines = circuits.get(verify.CIRCUIT_FILE, b"").split(b"\n", 2)
        if len(lines) < 3 or not lines[1].startswith(b"task "):
            return None
        task_ids = [lines[1][5:].decode("ascii", "replace")]
    tasks, bound, mixed = {}, False, False
    read_blobs = {blob["sha256"]} if blob is not None and isinstance(blob.get("sha256"), str) else set()
    for tid in task_ids:
        if not isinstance(tid, str) or not _SAFE_TASK_ID.fullmatch(tid):
            return None
        path = verify.TASKS_DIR / f"{tid}.json"
        raw = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        try:
            task = json.loads(raw) if raw is not None else {}
        except ValueError:
            return None
        if not isinstance(task, dict):
            return None
        tasks[tid] = {"manifest": ctx.manifest_tasks.get(tid), "sha256": _sha(raw) if raw is not None else None}
        if isinstance(task.get("data_sha256"), str):
            read_blobs.add(task["data_sha256"])
        bound |= task.get("check") == "bound"
        mixed |= bool(task.get("mixtures"))
    # Either formula format (synthesis-formula 1, or 2 with local blocks) runs certified.py, on any task.
    magics = tuple(m.encode("ascii") + b"\n" for m in verify.certified.MAGICS)
    certified = bound or any(c.startswith(magics) for c in circuits.values())
    return {"env": env, "task_ids": task_ids, "family_id": family_id, "tasks": tasks, "blobs": sorted(read_blobs),
            "runs": {"verify/certified.py": certified,
                     # certified.py imports mixtures.py, and parses the mixtures of a formula with it
                     "verify/mixtures.py": certified or mixed or any(b"{" in c for c in circuits.values())}}


def _suite_view(sid, scope, ctx):
    """The part of suite.json the entry's receipt reads: see the module docstring."""
    suite = ctx.suite
    view = {k: v for k, v in suite.items() if k not in UNREAD_SUITE_KEYS and k not in NARROWED_SUITE_KEYS}
    ids = set(scope["task_ids"])
    # A single entry reads its task's entry; a family entry reads whether any member is also a task of its own.
    view["tasks"] = [t for t in suite.get("tasks", []) if isinstance(t, dict) and t.get("id") in ids]
    view["families"] = (None if scope["family_id"] is None else
                        [f for f in suite.get("families", []) if isinstance(f, dict) and f.get("id") == scope["family_id"]])
    baselines = suite.get("baselines", [])
    view["baselines"] = sid in baselines if isinstance(baselines, list) else baselines
    env = scope["env"]
    declared = env.get("challenge_version")
    if ctx.accepted_versions is not None and isinstance(declared, str) and declared in ctx.accepted_versions:
        view["version"] = ["accepts", declared]
    else:  # the reason names the versions accepted
        view["version"] = [suite.get("version"), suite.get("compatible_versions")]
    vocab = suite.get("method_tags", {})
    method = env.get("method")
    tags = method.get("tags", []) if isinstance(method, dict) else None
    if isinstance(vocab, dict) and isinstance(tags, list) and all(isinstance(x, str) and x in vocab for x in tags):
        view["method_tags"] = ["accepts", sorted(set(tags))]
    else:  # the reason names the tags accepted
        view["method_tags"] = vocab
    return view


def dependencies(d, sid, ctx):
    """(key, circuit SHA-256, the inputs the key hashes) for one submission directory, or None if not memoized."""
    files = _read_entry(pathlib.Path(d))
    if files is None:
        return None
    env_raw = files.pop(verify.ENVELOPE_FILE)
    blob = layout.blob_artifact(env_raw)
    if blob is not None:
        if not isinstance(blob.get("sha256"), str):
            return None
        circuit_sha = blob["sha256"]
    else:
        circuit_sha = layout.fingerprint({name: _sha(data) for name, data in files.items()})
    scope = _scope(sid, env_raw, files, ctx, blob)
    if scope is None:
        verifier = {"whole": ctx.whole}
    else:
        verifier = {}
        for f in verify.VERIFIER_FILES:
            if f == SUITE_FILE:
                verifier[f] = _suite_view(sid, scope, ctx)
            elif f == MANIFEST_FILE:
                verifier[f] = scope["tasks"]
            elif f == PINS_FILE:
                verifier[f] = ["pin", ctx.pins.get(SCHEMA_NAME)]
            elif f == BLOBS_FILE and ctx.blob_pins is not None:
                verifier[f] = ["pins", {sha: ctx.blob_pins.get(sha) for sha in scope["blobs"]}]
            elif f in ctx.interfaces and not scope["runs"].get(f, True):
                verifier[f] = ["interface", ctx.interfaces[f]]
            elif f in ctx.always_slices:
                verifier[f] = ["slice", ctx.always_slices[f]]
            elif f in ctx.reachable_digests:
                verifier[f] = ["reachable", ctx.reachable_digests[f]]
            else:
                verifier[f] = ctx.vhashes[f]
    deps = {"memo": MEMO_FORMAT, "sid": sid, "circuit_sha256": circuit_sha, "envelope_sha256": _sha(env_raw),
            "environment": ctx.environment, "verifier": verifier}
    return _digest(deps), circuit_sha, deps


def legacy_key(d, sid, ctx):
    """The format-3 key, which hashed every verifier file whole: a memo saved before format 4 is still served once."""
    files = _read_entry(pathlib.Path(d))
    if files is None:
        return None
    env_raw = files.pop(verify.ENVELOPE_FILE)
    payload = {"v": 3, "sid": sid, "circuit_sha256": layout.fingerprint({n: _sha(b) for n, b in files.items()}),
               "envelope_sha256": _sha(env_raw), "evaluator_sha256": ctx.vhashes,
               "environment": ctx.legacy_environment}
    return _digest(payload)


def _runtime_matches(receipt, ctx):
    renv = receipt.get("environment")
    return renv is None or (isinstance(renv, dict) and all(renv.get(k) == ctx.environment[k] for k in RUNTIME))


def restamp(receipt, ctx):
    """A reused receipt with the current suite version and SHA-256s: the receipt a fresh run would give."""
    out = dict(receipt)
    if "suite_version" in out:
        out["suite_version"] = ctx.suite["version"]
    if "evaluator_sha256" in out:
        out["evaluator_sha256"] = dict(ctx.vhashes)
    if out.get("manifest_sha256") is not None:
        out["manifest_sha256"] = ctx.manifest_sha256
    return out


def read(cache_path, deps, circuit_sha, ctx):
    """The memoized receipt for `deps`, restamped, or None unless the file holds one computed for exactly these.

    The key already covers them. The file's own copy of the inputs, and the receipt's own hashes of every verifier
    file the key holds whole, are checked as well, so a stale or misplaced memo file is never served.
    """
    try:
        data = json.loads(pathlib.Path(cache_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("memo") != MEMO_FORMAT or data.get("deps") != deps:
        return None
    receipt = data.get("receipt")
    if not isinstance(receipt, dict) or "passed" not in receipt:
        return None
    recorded = receipt.get("evaluator_sha256")
    whole = deps["verifier"].get("whole") or {f: h for f, h in deps["verifier"].items() if isinstance(h, str)}
    if not isinstance(recorded, dict) or any(recorded.get(f) != h for f, h in whole.items()):
        return None
    if receipt.get("artifact_sha256") not in (None, circuit_sha) or not _runtime_matches(receipt, ctx):
        return None
    return restamp(receipt, ctx)


def read_legacy(cache_path, circuit_sha, ctx):
    """A format-3 memo file's receipt if it was computed with every input as it is now, else None."""
    try:
        data = json.loads(pathlib.Path(cache_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "passed" not in data or data.get("evaluator_sha256") != ctx.vhashes:
        return None
    if data.get("artifact_sha256") not in (None, circuit_sha) or not _runtime_matches(data, ctx):
        return None
    if data.get("suite_version") not in (None, ctx.suite["version"]):
        return None
    return data


def write(cache_path, deps, receipt):
    """Write one memo file whole or not at all: a temporary file, renamed into place once complete.

    The board job saves the memo even after a failed or timed-out build, so a write cut off midway
    (the runner's interrupt included) must leave neither a truncated file nor its temporary file.
    A failure to write is not an error: the receipt is just not memoized.
    """
    cache_path = pathlib.Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(cache_path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            # key order is what the pages render
            json.dump({"memo": MEMO_FORMAT, "deps": deps, "receipt": receipt}, fh, indent=1)
            fh.write("\n")
        os.replace(tmp_name, cache_path)
    except BaseException as exc:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        if not isinstance(exc, OSError):
            raise


class Memo:
    """The receipt memo of one build, in `cache_dir`.

    `cold` reads nothing from it and writes every receipt afresh. `prune` deletes, once the build has every
    receipt, each memo file it neither read nor wrote, so the directory the Actions cache keeps does not grow.
    """

    def __init__(self, cache_dir, root, suite, key_paths, *, cold=False):
        self.dir = pathlib.Path(cache_dir)
        self.cold = cold
        self.ctx = Context(root, suite, key_paths)
        self.used = set()
        self.pending = {}
        self.stats = {"reused": 0, "adopted": 0, "computed": 0}
        # The pins the key does not hold are checked here, since a reused receipt skips the verifier's own check:
        # the envelope schema's, the block-encoding declaration schema's, and the pin file of the files kept outside
        # git with its schema's.
        envelope_schema.load()
        envelope_schema.load("block_encoding_declaration.schema.json")
        verify.blob_pins()

    def lookup(self, sid, d):
        """The memoized receipt of one entry, or None; either way a receipt passed to store() is memoized for it."""
        keyed = dependencies(d, sid, self.ctx)
        if keyed is None:
            return None
        key, circuit_sha, deps = keyed
        path = self.dir / f"{key}.json"
        self.pending[sid] = (path, deps)
        if self.cold:
            return None
        hit = read(path, deps, circuit_sha, self.ctx)
        if hit is not None:
            self.used.add(path.name)
            self.stats["reused"] += 1
            return hit
        old = legacy_key(d, sid, self.ctx)
        hit = read_legacy(self.dir / f"{old}.json", circuit_sha, self.ctx) if old else None
        if hit is not None:
            self.store(sid, hit)
            self.stats["adopted"] += 1
            return hit
        return None

    def store(self, sid, receipt):
        if sid not in self.pending:
            return
        path, deps = self.pending.pop(sid)
        write(path, deps, receipt)
        self.used.add(path.name)

    def note_computed(self):
        self.stats["computed"] += 1

    def prune(self):
        """Delete every memo file this build did not use. Returns how many."""
        removed = 0
        if not self.dir.is_dir():
            return 0
        for p in self.dir.iterdir():
            if p.name not in self.used and p.suffix == ".json" and p.is_file() and not p.is_symlink():
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed


# Two receipts' float figures of one error block (achieved_error, its bounds and margin, the drift, the leakage, the
# phase) are the same when they differ by at most FLOAT_TOL times the larger of the two and the block's epsilon_target:
# 1e-9 at epsilon 1e-3. They are computed in floating point, and their last bits change with the processor, whose
# kernels OpenBLAS and numpy pick (issue #429). Across the board's builds of 27 December 2026 on GitHub's runners, with
# the same verifier code, they moved by up to 2.0e-8 times epsilon: the unitarity drift of a 10-qubit entry went from
# 2.41e-11 to 2.62e-11, and the margin, ten times the drift, with it. A passing entry's drift is at most
# numerical_unitarity_tol (1e-10), so its margin cannot move by more than 1e-9 = FLOAT_TOL * epsilon; and the smallest
# gap between a merged entry's numerical_upper_bound and its epsilon, 2.2e-6, is some 2000 times the tolerance. Every
# other field is compared exactly, the verdict (`passed`) and every integer figure among them, so a change that moves
# an entry across epsilon or changes its counts is always found.
FLOAT_TOL = 1e-6
# Certified local-block formulas multiply each block's proven error bound (from LAPACK eigh) by the step count and the
# number of occurrences on the lattice (e.g. 4240 steps across 100 qubits), so cross-runner last-bit drift in eigh can
# reach a few times 1e-6 * epsilon (2.2e-9 on ring100-paired-singlets in reverify run 52459315552).
BLOCK_FLOAT_TOL = 1e-5
# A block-encoding receipt's error block has its delta_target in place of an epsilon_target, and the same rule.
EXACT_ERROR_KEYS = frozenset({"epsilon_target", "delta_target"})


def _same(a, b, path="", scale=None, tol=FLOAT_TOL):
    """Where two receipts differ, verify_seconds aside. Floats of an error block are compared within FLOAT_TOL
    (BLOCK_FLOAT_TOL for local-block certified receipts) of the larger of their size and its epsilon (`scale`, set on
    entering a block with an epsilon_target or delta_target and inherited by nested dicts); every other value exactly,
    type included."""
    if isinstance(a, dict) and isinstance(b, dict):
        key = "epsilon_target" if "epsilon_target" in a else "delta_target"
        eps = a.get(key)
        inner = eps if isinstance(eps, float) and eps == b.get(key) else scale
        inner_tol = BLOCK_FLOAT_TOL if "block_error" in a and "block_error" in b else tol
        out = []
        for k in sorted(set(a) | set(b)):
            if k == "verify_seconds":
                continue
            if k not in a or k not in b:
                out.append(f"{path}/{k}: only in one")
            else:
                out += _same(a[k], b[k], f"{path}/{k}", None if k in EXACT_ERROR_KEYS else inner, inner_tol)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: lengths {len(a)} and {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in _same(x, y, f"{path}/{i}", scale, tol)]
    if scale is not None and type(a) is float and type(b) is float and math.isfinite(a) and math.isfinite(b):
        ok = abs(a - b) <= tol * max(abs(a), abs(b), scale)
        return [] if ok else [f"{path}: {a!r} and {b!r}"]
    return [] if a == b and type(a) is type(b) else [f"{path}: {a!r} and {b!r}"]


def audit(cache_dir, receipts_dir, root, suite, key_paths):
    """Compare each receipt the memo would serve now with a fresh one. Returns (compared, [(id, differences)]).

    `receipts_dir` holds <id>.receipt.json for each entry, as verify/verify_changed.py --all writes them.
    """
    memo = Memo(cache_dir, root, suite, key_paths)
    compared, bad = 0, []
    for fresh_path in sorted(pathlib.Path(receipts_dir).glob("*.receipt.json")):
        sid = fresh_path.name[: -len(".receipt.json")]
        d = pathlib.Path(root) / "submissions" / sid
        if not d.is_dir():
            continue
        hit = memo.lookup(sid, d)
        memo.pending.pop(sid, None)  # an audit writes nothing
        if hit is None:
            continue
        compared += 1
        diff = _same(hit, json.loads(fresh_path.read_text(encoding="utf-8")))
        if diff:
            bad.append((sid, diff))
    return compared, bad


def main(argv=None):
    import argparse
    sys.path.insert(0, str(ROOT / "site"))
    import site_data

    ap = argparse.ArgumentParser(description="Check that every receipt the board's memo would serve equals a fresh one.")
    ap.add_argument("--cache-dir", required=True, help="the memo directory")
    ap.add_argument("--receipts", required=True, help="fresh receipts, <id>.receipt.json, from verify_changed.py --all")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args(argv)
    if not pathlib.Path(args.cache_dir).is_dir():
        print(f"no memo at {args.cache_dir}: nothing to compare")
        return 0
    compared, bad = audit(args.cache_dir, args.receipts, args.root, verify.load_suite(), site_data.memo_key_paths())
    for sid, diff in bad:
        print(f"MISMATCH {sid}: " + "; ".join(diff[:8]))
    print(f"compared {compared} memoized receipts with fresh ones: {len(bad)} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
