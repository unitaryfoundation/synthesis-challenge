"""Board data: every submission re-verified and each task's levels replayed in merge order.

Nothing here trusts a figure a submission declares about itself. Each entry's
resources and verdict come from the trusted verifier, run on the committed
circuit; the envelope supplies only who submitted it, the declared method and
provenance, which the pages label as such.
"""

from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import tempfile
import warnings

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
import frontier  # noqa: E402
import layout  # noqa: E402
import frontmatter  # noqa: E402  the fieldnote parser the prose check binds authors with
import verify  # noqa: E402
import worker_pool  # noqa: E402

LEVELS = ("invalid", "valid", "record", "significant_record")
MAX_NOTE_BYTES = 32 * 1024
HEADROOM_RATIO = 0.98
CLEAN_ANCILLA_TOL = 1e-12

# Verified badges: every badge is computed solely from the trusted verifier's
# receipt, never from a self-reported envelope field. The board re-verifies
# every entry when it is built, so "passes the current verifier" is what
# `passed` already says and is not a badge.
BADGE_INFO = {
    "error-headroom": ("\u2264 0.98 \u03b5", "Verified error upper bound is at most 0.98 of \u03b5"),
    "zero-ancilla": ("0 ancillas", "Verified ancilla-free circuit"),
    "clean-ancilla": ("clean ancillas", "Ancillas uncomputed with verified leakage \u2264 10\u207b\u00b9\u00b2"),
}


# How far an entry's circuit can be traced to code, as exported in `source_status`. Only "recipe" is checked.
SOURCE_STATUS = {
    "recipe": "A script in this repository rebuilds the circuit byte for byte, and the tests check it",
    "declared-source": "The submitter names a public repository and a full commit. The board does not check that the "
                       "code is there or builds this circuit",
    "unpublished": "No recipe, and no public repository named with a full commit",
}
_PUBLIC_URL_RE = re.compile(r"https?://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+/[^\s\\]+")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def declared_source(envelope):
    """(repository, revision) as the submitter wrote them, None for a value that is missing or not text."""
    prov = envelope.get("provenance")
    prov = prov if isinstance(prov, dict) else {}
    return tuple(v if isinstance(v := prov.get(k), str) else None for k in ("source_repository", "source_revision"))


def source_status(e):
    """The key of SOURCE_STATUS for an entry. The tests rebuild every baseline and every recipe under recipes/.

    A declared source is judged by its form alone: a web address and a whole commit hash. Nothing is fetched.
    """
    if e["baseline"] or e.get("has_recipe"):
        return "recipe"
    repository, revision = declared_source(e["envelope"])
    pinned = _PUBLIC_URL_RE.fullmatch(repository or "") and _COMMIT_RE.fullmatch(revision or "")
    return "declared-source" if pinned else "unpublished"


def _real(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def compute_badges(receipt: dict):
    """Return the verified badge slugs `receipt` proves, in BADGE_INFO order.

    error-headroom uses `numerical_upper_bound`, the figure pass/fail compares
    with epsilon (achieved error plus the numerical margin), so it means
    exactly "verified error <= 0.98 epsilon".

    A family entry earns only what all its circuits earn, scored or not:
    clean-ancilla when at least one uses ancillas and each that does is clean.
    """
    if not receipt.get("passed"):
        return []
    circuits = list(receipt["members"].values()) if "members" in receipt else [receipt]
    errors = [c.get("error") or {} for c in circuits]
    ancillas = [(c.get("resources") or {}).get("ancillas") for c in circuits]
    badges = []
    if circuits and all(_has_headroom(err) for err in errors):
        badges.append("error-headroom")
    if circuits and all(isinstance(a, int) and not isinstance(a, bool) for a in ancillas):
        if not any(ancillas):
            badges.append("zero-ancilla")
        elif all(a == 0 or _is_clean(err) for a, err in zip(ancillas, errors)):
            badges.append("clean-ancilla")
    return badges


def _has_headroom(err: dict) -> bool:
    eps, upper = err.get("epsilon_target"), err.get("numerical_upper_bound")
    return _real(eps) and _real(upper) and eps > 0 and upper <= HEADROOM_RATIO * eps


def _is_clean(err: dict) -> bool:
    leak = err.get("ancilla_leakage")
    return _real(leak) and leak <= CLEAN_ANCILLA_TOL


def _read_note_text(path: pathlib.Path):
    """Read a regular UTF-8 note under MAX_NOTE_BYTES, or None if absent/invalid."""
    raw = verify._read_regular(path, MAX_NOTE_BYTES, path.name)
    if isinstance(raw, str):
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _load_fieldnotes(root: pathlib.Path):
    """Load fieldnotes/*.md (regular files only), newest date/filename first.

    Frontmatter is read by verify/frontmatter.py, the parser the prose check
    binds the author line with. A note whose block that parser refuses (a
    repeated or case-variant key) is not rendered, so the board never credits
    an author the check did not see. A note without frontmatter shows no metadata.
    """
    fdir = root / "fieldnotes"
    if not fdir.is_dir() or fdir.is_symlink():
        return []
    items = []
    for p in sorted(fdir.glob("*.md"), reverse=True):
        if p.name in ("README.md", "TEMPLATE.md"):
            continue
        text = _read_note_text(p)
        if text is None:
            continue
        meta, body, problems = frontmatter.parse(text)
        if problems:
            continue
        meta = dict(meta or {})
        # Credit only a well-formed handle, written as the check reads it.
        login = frontmatter.author_login(meta)
        meta.pop("author", None)
        if login:
            meta["author"] = "@" + login
        items.append({"slug": p.stem, "path": f"fieldnotes/{p.name}", "meta": meta, "body": body})
    items.sort(key=lambda x: (x["meta"].get("date", ""), x["slug"]), reverse=True)
    return items


def _to_utc_z(iso_str: str) -> str:
    dt = datetime.fromisoformat(iso_str.strip())
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git_submission_history(root: pathlib.Path, rev: str = "HEAD"):
    """Return (order, times) from main's first-parent git history, as of `rev`.

    `order` is submission ids in the order their directories first appeared on
    this branch, oldest first. On main this is merge order: each submission
    arrives in its own merged PR. `times` maps each submission id to
    {"merged_at": ...}, the first-parent commit time on this branch as an
    ISO 8601 UTC Z string, clamped non-decreasing against clock skew.

    Only main's first-parent history counts, so a PR branch's own commit dates,
    which a contributor controls, never order or time anything. `merged_at` is
    surfaced on entry pages and in the exports, and plays no part in the
    levels, which are replayed in merge order alone, baselines included
    (see verify/frontier.py).
    Renames are not followed, so a moved directory counts from when it appeared
    under its name.

    Outside a git checkout (a test tree) both are empty and ids sort by name;
    a git failure inside a checkout fails the build. In a shallow clone the
    truncated history would give entries the boundary commit's time, so
    `times` is empty there and `merged_at` stays unset, as outside git.
    """
    if not (root / ".git").exists():
        return [], {}
    shallow = _git_is_shallow(root)
    out = subprocess.run(
        ["git", "-C", str(root), "log", "--first-parent", "--diff-merges=first-parent", "--no-renames",
         "--reverse", "--diff-filter=A", "--name-only", "--format=COMMIT %cI", rev, "--",
         "submissions/*/submission.json"],
        check=True, capture_output=True, text=True).stdout
    order = []
    times = {}
    cur_time = None
    prev_merged = None
    for line in out.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("COMMIT "):
            cur_time = _to_utc_z(s.split(" ", 1)[1])
            if prev_merged is not None and cur_time < prev_merged:
                cur_time = prev_merged
            prev_merged = cur_time
            continue
        parts = s.split("/")
        if len(parts) == 3 and parts[0] == "submissions" and parts[1] not in times:
            sid = parts[1]
            order.append(sid)
            times[sid] = {"merged_at": cur_time}
    return order, ({} if shallow else times)


def _git_is_shallow(root: pathlib.Path) -> bool:
    out = subprocess.run(["git", "-C", str(root), "rev-parse", "--is-shallow-repository"],
                         check=True, capture_output=True, text=True).stdout
    return out.strip() == "true"


def _git_added_order(root: pathlib.Path):
    order, _ = _git_submission_history(root)
    return order


def memo_key_paths():
    """The repository files a memoized receipt depends on, besides the entry's own: the inputs of its key.

    The verifier closure (also `evaluator_sha256`), the lockfile, which pins numpy and scipy,
    pyproject.toml, whose [tool.uv] table changes how uv installs them even under --frozen, and
    .python-version, which pins the Python. The key hashes every file of this list
    (`_memo_environment`), so the list and the key cannot disagree. `machine` is the runner's.
    pr-checks.yml runs the compatibility sweep only when a pull request changes one of these, or the
    suite (verify/sweep_scope.py).
    """
    return (*verify.VERIFIER_FILES, "uv.lock", "pyproject.toml", ".python-version")


def _memo_environment(root: pathlib.Path) -> dict:
    """What, beyond the entry's own files, can change a receipt: every file of memo_key_paths and the runtime.

    Each file is read from `root`, or from this checkout when `root` has none.
    """
    inputs = {}
    for rel in memo_key_paths():
        path = root / rel
        if not path.is_file():
            path = ROOT / rel
        inputs[rel] = verify.sha256_file(path) if path.is_file() else None
    return {
        "inputs_sha256": inputs,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "numpy": version("numpy"),
        "scipy": version("scipy"),
    }


def _receipt_cache_key(d: pathlib.Path, sid: str, vhashes: dict, menv: dict):
    """Content-addressed cache key for one submission directory, or None if not regular files.

    Returns (key, circuit_sha256), with the fingerprint of all its circuits for a family entry.
    A directory with any other file in it is not memoized: a stray file can change a family entry's verdict.
    """
    env = d / verify.ENVELOPE_FILE
    if d.is_symlink():
        return None
    files = sorted(d.iterdir())
    if layout.problem(p.name for p in files) or any(p.is_symlink() or not p.is_file() for p in files):
        return None
    circuit_sha = layout.fingerprint({p.name: verify.sha256_file(p) for p in files if p != env})
    payload = {
        "v": 3,
        "sid": sid,
        "circuit_sha256": circuit_sha,
        "envelope_sha256": verify.sha256_file(env),
        "evaluator_sha256": vhashes,
        "environment": menv,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest(), circuit_sha


def _read_cached_receipt(cache_path: pathlib.Path, *, circuit_sha: str, vhashes: dict, menv: dict):
    """A memoized receipt, or None unless it was computed for these exact inputs.

    The key already covers them; the receipt's own hashes and environment are
    checked as well, so a stale or misplaced memo file is never served.
    """
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "passed" not in data:
        return None
    if data.get("evaluator_sha256") != vhashes:
        return None
    if data.get("artifact_sha256") not in (None, circuit_sha):
        return None
    renv = data.get("environment")
    if renv is not None and any(renv.get(k) != menv[k] for k in ("python", "machine", "numpy", "scipy")):
        return None
    return data


def _write_cached_receipt(cache_path: pathlib.Path, receipt: dict):
    """Write one memo file whole or not at all: a temporary file, renamed into place once complete.

    The board job saves the memo even after a failed or timed-out build, so a write cut off midway
    (the runner's interrupt included) must leave neither a truncated receipt nor its temporary file.
    A failure to write is not an error: the receipt is just not memoized.
    """
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(cache_path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(receipt, fh, indent=1)  # key order is what the pages render
            fh.write("\n")
        os.replace(tmp_name, cache_path)
    except BaseException as exc:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        if not isinstance(exc, OSError):
            raise


def _verify_dir_worker(path_str: str):
    d = pathlib.Path(path_str)
    return d.name, verify.verify_submission_dir(d)


def _resolve_jobs(jobs) -> int:
    if jobs is None:
        return 1
    if jobs == 0:
        return max(1, os.cpu_count() or 1)
    return max(1, int(jobs))


def load_board(root=ROOT, *, cache_dir=None, jobs=None):
    """Verify every submission under `root` and replay each task's levels, in merge order.

    `cache_dir` (or `$SYNTH_BOARD_CACHE`) enables content-addressed receipt
    memoization keyed on each entry's files, every file of memo_key_paths (the
    trusted verifier closure, uv.lock, pyproject.toml and .python-version) and
    the Python, numpy and scipy versions.
    `jobs` controls multiprocessing (`1` = sequential, `0` = auto CPU count).
    """
    root = pathlib.Path(root)
    if cache_dir is None:
        env_cache = os.environ.get("SYNTH_BOARD_CACHE")
        cache_dir = pathlib.Path(env_cache) if env_cache else None
    else:
        cache_dir = pathlib.Path(cache_dir)

    suite = verify.load_suite()
    vhashes = verify.verifier_hashes()
    menv = _memo_environment(root) if cache_dir is not None else None
    baseline_ids = set(suite["baselines"])
    notes_dir = root / "notes"

    candidates = []
    for d in sorted((root / "submissions").glob("*/")):
        if not (d / verify.ENVELOPE_FILE).is_file():
            continue
        sid = d.name
        if not verify.SUBMISSION_ID_RE.fullmatch(sid):
            continue  # never mergeable, and its name would break links
        candidates.append((sid, d))

    receipts = {}
    cache_paths = {}
    to_verify = []
    for sid, d in candidates:
        if cache_dir is not None:
            keyed = _receipt_cache_key(d, sid, vhashes, menv)
            if keyed is not None:
                key, circuit_sha = keyed
                cp = cache_dir / f"{key}.json"
                cache_paths[sid] = cp
                hit = _read_cached_receipt(cp, circuit_sha=circuit_sha, vhashes=vhashes, menv=menv)
                if hit is not None:
                    receipts[sid] = hit
                    continue
        to_verify.append((sid, d))

    workers = _resolve_jobs(jobs)
    if workers > 1 and len(to_verify) > 1:
        for sid, receipt in worker_pool.map_in_processes(_verify_dir_worker, [str(d) for _, d in to_verify], workers):
            receipts[sid] = receipt
            if sid in cache_paths:
                _write_cached_receipt(cache_paths[sid], receipt)
    else:
        for sid, d in to_verify:
            receipt = verify.verify_submission_dir(d)
            receipts[sid] = receipt
            if sid in cache_paths:
                _write_cached_receipt(cache_paths[sid], receipt)

    entries = {}
    for sid, d in candidates:
        receipt = receipts[sid]
        raw = verify._read_regular(d / verify.ENVELOPE_FILE, verify.MAX_ENVELOPE_BYTES, verify.ENVELOPE_FILE)
        try:
            env = {} if isinstance(raw, str) else verify.parse_strict_json(raw)
        except (ValueError, RecursionError):
            env = {}
        env = env if isinstance(env, dict) else {}
        # A submission rejected before its task was loaded still belongs on that
        # task's page, as invalid: take the task it declares, if it is a known one.
        task_id = receipt.get("task_id")
        declared = env.get("task_ids")
        if task_id is None and isinstance(declared, list) and declared and isinstance(declared[0], str):
            task_id = declared[0].partition("@")[0]
        if task_id not in {t["id"] for t in suite["tasks"]}:
            task_id = None
        note_md = None
        if notes_dir.is_dir() and not notes_dir.is_symlink():
            note_md = _read_note_text(notes_dir / f"{sid}.md")
        family_id = receipt.get("family_id")
        entries[sid] = {
            "id": sid,
            "family_id": family_id if family_id in {f["id"] for f in suite.get("families", [])} else None,
            "receipt": receipt,
            "envelope": env,
            "baseline": sid in baseline_ids,
            "task_id": task_id,
            "badges": compute_badges(receipt),
            "note_md": note_md,
            # recipes/rebuild.py is the script that runs the recipes, not a recipe.
            "has_recipe": sid != "rebuild" and (root / "recipes" / f"{sid}.py").is_file(),
        }

    missing = sorted(s for s in baseline_ids if s not in entries or not entries[s]["receipt"].get("passed"))
    if missing:
        raise ValueError(f"baselines missing or failing verification: {missing}; the board would have no "
                         "significance frontier")
    git_order, git_times = _git_submission_history(root)
    order = {s: i for i, s in enumerate(git_order)}
    merged_ids = sorted((s for s in entries if not entries[s]["baseline"]),
                        key=lambda s: (order.get(s, len(order)), s))
    for i, sid in enumerate(merged_ids):
        entries[sid]["merge_index"] = i
        if sid in git_times:
            entries[sid]["merged_at"] = git_times[sid]["merged_at"]

    bar = suite["significance_bar"]

    def judge(key, value, max_ancillas):
        """Replay the entries of one task or family, set their levels, and return the board's lists."""
        bases = [entries[s] for s in sorted(baseline_ids) if s in entries and entries[s][key] == value]
        subs = [entries[s] for s in merged_ids if entries[s][key] == value]

        def as_entry(e):
            r = dict(e["receipt"])
            r["submission_id"] = e["id"]
            r["baseline"] = e["baseline"]
            return r

        # Merge order alone decides what each entry is measured against: a baseline judges only the entries
        # merged after it, and one with no place in git's history (outside a checkout) counts from the start.
        start, seq = frontier.merge_sequence([as_entry(e) for e in bases + subs], git_order)
        levels, sig_frontier = frontier.replay(start, seq, bar)
        listed = [as_entry(e) for e in bases + subs if e["receipt"].get("passed")]
        on_frontier = {e["submission_id"] for e in frontier.pareto_frontier(listed)}
        for e in bases:
            e["level"] = "record" if e["id"] in on_frontier else ("valid" if e["receipt"].get("passed")
                                                                  else "invalid")
            e["board_advancing"] = False
            e["significance"] = None
        for e in subs:
            lv = levels[e["id"]]
            e["level"] = lv["level"]
            e["board_advancing"] = lv["board_advancing"]
            e["significance"] = lv
        cells = frontier.cell_frontiers(listed, max_ancillas)
        return {
            "baselines": bases,
            "submissions": subs,
            "frontier": [e["submission_id"] for e in frontier.board_order(frontier.pareto_frontier(listed))],
            "cells": {k: [e["submission_id"] for e in v] for k, v in cells.items()},
            "significance_frontier": [e["submission_id"] for e in sig_frontier],
        }

    tasks, families = {}, {}
    for t in suite["tasks"]:
        task, _ = verify.load_task(t["id"])
        tasks[t["id"]] = {"id": t["id"], "task": task, "meta": t, **judge("task_id", t["id"], task["max_ancillas"])}
    for f in suite.get("families", []):
        family = verify.load_family(suite, f["id"])
        families[f["id"]] = {"id": f["id"], "family": family, **judge(
            "family_id", f["id"], max(m["task"]["max_ancillas"] for m in family["members"]))}
    stray = [s for s, e in entries.items() if e["task_id"] not in tasks and e["family_id"] not in families]
    for s in stray:
        entries[s]["level"] = "invalid"
        entries[s]["board_advancing"] = False
        entries[s]["significance"] = None
    fieldnotes = _load_fieldnotes(root)
    link_builds_on(entries)
    mark_first_with_tag(entries, merged_ids, load_confirmed_tags(entries))
    return {
        "suite": suite,
        "tasks": tasks,
        "families": families,
        "entries": entries,
        "merged_order": merged_ids,
        "fieldnotes": fieldnotes,
        "contributors": contributors(entries, merged_ids, fieldnotes),
    }


def _declared_tags(e):
    method = e["envelope"].get("method")
    tags = method.get("tags") if isinstance(method, dict) else None
    return [t for t in tags if isinstance(t, str)] if isinstance(tags, list) else []


def _came_before(a, b):
    """Whether entry `a` was on the board before entry `b`: a baseline, or merged earlier than `b`."""
    if a["baseline"]:
        return True
    return not b["baseline"] and a.get("merge_index") is not None and b.get("merge_index") is not None \
        and a["merge_index"] < b["merge_index"]


def declared_builds_on(env, sid):
    """The ids an envelope's optional `builds_on` field names: [] if it has none, or if the field is malformed.

    `builds_on` is a board-only field: the shared envelope schema allows it as an extra field and the verifier
    never reads it, so this is the one place it is checked. It must be a non-empty list of strings, each written
    like a submission id. A malformed field is ignored as a whole, with a warning, the way the board ignores any
    other malformed optional field: one entry's typo must not stop the board from building.
    """
    if "builds_on" not in env:
        return []
    value = env["builds_on"]
    if (isinstance(value, list) and value
            and all(isinstance(x, str) and verify.SUBMISSION_ID_RE.fullmatch(x) for x in value)):
        return value
    warnings.warn(f"{sid}: builds_on is ignored: it must be a non-empty list of entry ids, such as "
                  f"[\"some-entry-id\"], not {json.dumps(value)[:80]}", stacklevel=2)
    return []


def link_builds_on(entries):
    """Set each entry's `builds_on` and `built_on_by`: lists of entry ids, from the optional `builds_on` field.

    The submitter declares `builds_on`, and nothing checks the claim. The board keeps an id only if it names
    another entry that was on the board before this one (a baseline, or an entry merged earlier), so a link
    never points to an entry that did not exist yet. `built_on_by` is the same links read the other way, in
    merge order.
    """
    for e in entries.values():
        e["builds_on"], e["built_on_by"] = [], []
    for e in entries.values():
        for target in declared_builds_on(e["envelope"], e["id"]):
            if (target in entries and target != e["id"] and target not in e["builds_on"]
                    and _came_before(entries[target], e)):
                e["builds_on"].append(target)
    order = sorted(entries.values(), key=lambda x: (x.get("merge_index", -1), x["id"]))
    for e in order:
        for target in e["builds_on"]:
            entries[target]["built_on_by"].append(e["id"])


CONFIRMED_TAGS = pathlib.Path(__file__).resolve().parent / "confirmed_tags.json"


def load_confirmed_tags(entries, path=CONFIRMED_TAGS):
    """{entry id: tags a maintainer confirmed it uses}, from site/confirmed_tags.json, a trusted file.

    A confirmation names a merged entry and tags that entry declares. Anything else is a mistake in the file,
    so the build fails rather than show a mark nobody confirmed.
    """
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"confirmed": {}}
    confirmed = data.get("confirmed") if isinstance(data, dict) else None
    if not isinstance(confirmed, dict):
        raise ValueError(f"{path.name}: expected an object with a 'confirmed' object")
    for sid, tags in confirmed.items():
        if sid not in entries or entries[sid]["baseline"]:
            raise ValueError(f"{path.name}: {sid!r} is not a merged entry")
        if not isinstance(tags, list) or not tags or not set(tags) <= set(_declared_tags(entries[sid])):
            raise ValueError(f"{path.name}: {sid!r} must list tags its submission.json declares")
    return confirmed


def mark_first_with_tag(entries, merged_ids, confirmed):
    """Set each entry's `first_with_tags`: the method tags it was first to bring to its task or family.

    The mark goes to the first entry in merge order, among the valid ones on the same task or family, whose tag
    a maintainer has confirmed. A tag is the submitter's own word, so an unconfirmed one earns nothing, and a
    later confirmation of an earlier entry moves the mark to it. Baselines take no part. The mark is shown,
    never ranked.
    """
    for e in entries.values():
        e["first_with_tags"] = []
    seen = set()
    for sid in merged_ids:
        e = entries[sid]
        board = ("task", e["task_id"]) if e["task_id"] else ("family", e["family_id"])
        if board[1] is None or not e["receipt"].get("passed"):
            continue
        for tag in confirmed.get(sid, []):
            if (board, tag) not in seen:
                seen.add((board, tag))
                e["first_with_tags"].append(tag)


def contributors(entries, merged_ids, fieldnotes):
    """Everyone the board credits, keyed by lowercased handle, in alphabetical order. Never ranked.

    An entry credits its authors. A write-up in notes/ has no author line of its own: only an entry's authors
    may add one, so it credits them too. A fieldnote credits the handle on its author line, as the prose check
    read it. A handle is shown as the first entry in merge order writes it, since GitHub ignores case.
    """
    people = {}

    def person(handle):
        return people.setdefault(handle.lower(), {"handle": handle, "entries": [], "notes": [], "fieldnotes": []})

    in_order = merged_ids + sorted(s for s, e in entries.items() if e["baseline"])
    for sid in in_order:
        e = entries[sid]
        authors = e["envelope"].get("authors")
        for a in authors if isinstance(authors, list) else []:
            if isinstance(a, str) and verify.AUTHOR_RE.fullmatch(a.strip()):
                p = person(a.strip())
                if sid not in p["entries"]:
                    p["entries"].append(sid)
                    if e.get("note_md"):
                        p["notes"].append(sid)
    for fn in sorted(fieldnotes, key=lambda x: (x["meta"].get("date", ""), x["slug"])):
        if fn["meta"].get("author"):
            person(fn["meta"]["author"])["fieldnotes"].append(fn["slug"])
    return [people[k] for k in sorted(people)]


def leading_sizes(family_board):
    """{entry id: sizes where it is on that size's own frontier}, over the family's scored sizes.

    A family record can owe that level to one size, so the page says which. Ties lead together.
    """
    points = {e["id"]: frontier.scored_points(e["receipt"])
              for e in family_board["baselines"] + family_board["submissions"] if e["receipt"].get("passed")}
    out = {}
    for sid, mine in points.items():
        at = [n for n, v in mine.items() if not any(
            other[n] != v and frontier.weakly_dominates(other[n], v) for other in points.values())]
        if at:
            out[sid] = at
    return out


def best(task_board, axis):
    """The lowest value of a ranked axis among the task's passed entries, or None."""
    vals = [e["receipt"]["resources"][axis] for e in task_board["baselines"] + task_board["submissions"]
            if e["receipt"].get("passed")]
    return min(vals) if vals else None


def cheapest_reference(task_board, axes):
    """{axis: entry} for T-count and T-depth: the cheapest baseline or entry that declares the general regime.

    Only for a comparison beside the frontier: the regime is self-reported, so nothing ranked may read this.
    Ties go to the entry that is cheaper on the other axis, then to a baseline. Empty if there is no such entry.
    """
    pool = [e for e in task_board["baselines"] + task_board["submissions"] if e["receipt"].get("passed")
            and (e["baseline"] or e["envelope"].get("training_regime") == "general")]
    count, depth = axes[:2]
    return {a: min(pool, key=lambda e: (e["receipt"]["resources"][a], e["receipt"]["resources"][b]))
            for a, b in ((count, depth), (depth, count))} if pool else {}
