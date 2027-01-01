"""Verify the submissions a pull request adds (or all submissions), with this checkout's verifier.

CI runs this from the trusted checkout of the base branch, with --root pointing
at the submitted tree, so the verifier, the suite and the caps that judge a
submission are the base branch's, never the pull request's.

    python verify/verify_changed.py --root ../submitted --base origin/main [--out-dir DIR]
    python verify/verify_changed.py --root . --all [--jobs N] [--shard K/N] [--out-dir DIR]
    python verify/verify_changed.py ... --heavy only

An entry of a task this checkout's suite marks "heavy_check" (FeMoco: about 20 minutes and 6.3 GB a check) is
left out by default (--heavy skip), and a line names it. CI verifies those entries in steps of their own, one at
a time, with --heavy only (pr-checks.yml, site.yml and reverify.yml; CONTRIBUTING.md, "Time budget").

A baseline that the change adds is not yet listed in the base branch's suite,
so its submission.json cannot be judged here. Its circuit is, if the base branch
knows the task; if not, the baseline is reported as deferred. Either way the
required `tests` check verifies the whole entry with --all under the change's own
suite, and check_submission_scope.py admits it only from a maintainer.

An added entry that an existing one matches or beats on every ranked figure
is valid, so it passes, with a warning. That covers a re-submission of a known
circuit with its gates reordered, padded or its ancillas relabelled: none of
these can improve on the original without moving the frontier.

Exit codes:
  0    every selected submission passes, or none was added
  1    a submission failed verification, or git cannot list the change (fails closed)
  124  verification was interrupted by a time limit (infrastructure failure, not an invalid entry)

Receipts go to --out-dir as <id>.receipt.json. For each added entry that passes,
except a new baseline judged on its circuit alone, <id>.summary.json goes next
to it: its figures on every ranked axis and the entries that match or beat it.
pr-checks.yml uploads the directory, and pr-diagnosis.yml posts the summaries.
"""

import argparse
import json
import os
import pathlib
import re
import signal
import subprocess
import sys

import frontier
import shards
import verify
import worker_pool

TIMEOUT_EXIT_CODE = 124


class _VerifyTimeout(BaseException):
    """Raised on SIGTERM/SIGALRM so a CI time limit is reported distinct from invalid entries."""


def added_submission_ids(root, base):
    """Ids of the submission directories the change adds. Raises ValueError for a stray file in submissions/."""
    out = subprocess.run(["git", "-C", str(root), "diff", "-z", "--name-only", "--no-renames", "--diff-filter=A",
                          f"{base}...HEAD", "--", "submissions/"],
                         capture_output=True, text=True, check=True).stdout
    paths = [p for p in out.split("\0") if p]
    stray = [p for p in paths if p.count("/") < 2]
    if stray:
        raise ValueError(f"a file directly in submissions/ belongs to no submission: {stray[0]!r}")
    return sorted({p.split("/")[1] for p in paths})


def all_submission_ids(root):
    """Ids of every submission directory under root/submissions/."""
    sub = pathlib.Path(root) / "submissions"
    if not sub.is_dir():
        return []
    ids = []
    for p in sorted(sub.iterdir()):
        if not p.is_dir():
            raise ValueError(f"a file directly in submissions/ belongs to no submission: {p.name!r}")
        ids.append(p.name)
    return ids


def sweep_cost(directory):
    """A rough relative cost of verifying a submission directory: circuit bytes times 2^qubits.

    For block-encoding circuits, use the `system` qubit count rather than total `qubits` (which
    includes block/ancilla qubits and would otherwise swamp the shard weights). It only balances
    the shards of --shard, so an unreadable file counts for its size, or nothing.
    """
    cost = 0
    try:  # an artifact given by hash counts for its declared size
        art = verify.layout.blob_artifact((pathlib.Path(directory) / verify.ENVELOPE_FILE).read_bytes())
        if art is not None and isinstance(art.get("size"), int):
            cost += art["size"]
    except OSError:
        pass
    for path in pathlib.Path(directory).glob("circuit*.txt"):
        try:
            with path.open("rb") as f:
                head = f.read(1000)
            sys_m = re.search(rb"^system (.+)$", head, re.M)
            if sys_m:
                n_qubits = len(sys_m[1].split())
            else:
                qubits = re.search(rb"^qubits ([0-9]+)$", head, re.M)
                n_qubits = int(qubits[1]) if qubits else 0
            cost += path.stat().st_size * 2 ** min(n_qubits, 20)
        except OSError:
            pass  # the verifier reports it
    return cost


def deferred_baselines(root, ids):
    """The ids among `ids` that the submitted suite.json lists as baselines and this checkout's does not."""
    try:
        listed = json.loads((pathlib.Path(root) / "suite" / "suite.json").read_text(encoding="utf-8"))["baselines"]
        new = {i for i in listed if isinstance(i, str)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()  # no readable suite in the change: nothing is deferred, everything is verified
    return (new - set(verify.load_suite()["baselines"])) & set(ids)


def known_task_circuit(directory):
    """(circuit, sha256) of a submission whose task this checkout knows, or None if it cannot tell."""
    directory = pathlib.Path(directory)
    raw_env = verify._read_regular(directory / verify.ENVELOPE_FILE, verify.MAX_ENVELOPE_BYTES, verify.ENVELOPE_FILE)
    try:
        # circuit.txt, or the artifact the envelope gives by hash if this checkout's suite/blobs.json pins it
        raw = (verify._read_regular(directory / verify.CIRCUIT_FILE, verify.MAX_RECIPE_BYTES, verify.CIRCUIT_FILE)
               if isinstance(raw_env, str) else verify.read_entry_circuit(directory, raw_env))
    except verify.blobs.BlobError:
        return None
    if isinstance(raw, str):
        return None
    try:
        circuit = verify.parse_circuit_text(raw)
        verify.load_task(circuit["task_id"])
    except ValueError:
        return None
    return circuit, verify.sha256_bytes(raw)


def matched_or_beaten_by(receipt, submissions_dir):
    """Ids of the other entries in `submissions_dir` at least as good as `receipt` on every ranked figure."""
    if "sizes" in receipt:
        return _families_matching_or_beating(receipt, submissions_dir)
    task, _ = verify.load_task(receipt["task_id"])
    suite, mine, found = verify.load_suite(), frontier.vector(receipt), []
    for path in sorted(pathlib.Path(submissions_dir).glob(f"*/{verify.CIRCUIT_FILE}")):
        if path.parent.name == receipt["submission_id"]:
            continue
        try:
            circuit = verify.parse_circuit_text(path.read_bytes())
            if circuit["task_id"] != task["id"]:
                continue
            resources = verify.count_resources(*verify.validate_circuit_structure(circuit, task, suite),
                                               verify.task_gate_set(task))
        except (OSError, ValueError):
            continue  # not an entry this verifier accepts, so nothing to compare with
        if frontier.weakly_dominates(frontier.vector({"resources": resources}), mine):
            found.append(path.parent.name)
    return found


def pr_summary(receipt, better):
    """What the pull request's comment shows of a passed receipt: its figures at each size, and `better`."""
    sizes = receipt["sizes"] if "sizes" in receipt else [{"size": None, "scored": True,
                                                           "resources": receipt["resources"]}]
    return {
        "submission_id": receipt["submission_id"],
        "target": receipt["family_id"] if "sizes" in receipt else receipt["task_id"],
        "sizes": [{"size": s["size"], "scored": bool(s["scored"]),
                   "figures": {a: s["resources"][a] for a in frontier.objectives(s["resources"])}} for s in sizes],
        "matched_or_beaten_by": list(better),
    }


def _families_matching_or_beating(receipt, submissions_dir):
    suite, mine, found = verify.load_suite(), frontier.vector(receipt), []
    for path in sorted(p for p in pathlib.Path(submissions_dir).glob("*/") if p.name != receipt["submission_id"]):
        entry = verify.structural_family_entry(path, suite)
        if (entry and entry["family_id"] == receipt["family_id"]
                and frontier.weakly_dominates(frontier.vector(entry), mine)):
            found.append(path.name)
    return found


def _receipts(root, ids, jobs, circuits, check, **kw):
    """Yield (id, receipt) in order; with more than one job, verified in parallel processes.

    `circuits` maps the ids judged on their circuit alone to known_task_circuit's answer.
    `check` raises _VerifyTimeout once a time limit has been signalled; the parallel sweep polls it.
    """
    dirs = [root / "submissions" / sid for sid in ids]
    if jobs == 1:
        for sid, d in zip(ids, dirs):
            if sid in circuits:
                circuit, sha256 = circuits[sid]
                yield sid, verify.verify_circuit(circuit, submission_id=sid, artifact_sha256=sha256)
            else:
                yield sid, verify.verify_submission_dir(d, **kw)
        return
    yield from zip(ids, worker_pool.map_in_processes(verify.verify_submission_dir, dirs, jobs, check))


def _install_timeout_handlers(timeout_seconds, deferred):
    """Make SIGTERM and the time limit raise _VerifyTimeout.

    The signal handler raises it itself, or with `deferred` leaves that to the returned `check`: raising inside the
    worker pool's code can deadlock it (see worker_pool.map_in_processes).
    """
    received = []

    def check():
        if received:
            raise _VerifyTimeout(f"interrupted by signal {received[0]}")

    def _on_signal(signum, _frame):
        # Ignore further signals first: `timeout` signals the child and then its
        # process group, and `uv run` forwards, so a second SIGTERM is normal and
        # must not interrupt the except/finally blocks that report the timeout.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if hasattr(signal, "SIGALRM"):
            signal.signal(signal.SIGALRM, signal.SIG_IGN)
        received.append(signum)
        if not deferred:
            check()

    prev_term = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, _on_signal)
    prev_alrm = None
    if timeout_seconds is not None and hasattr(signal, "SIGALRM"):
        prev_alrm = signal.getsignal(signal.SIGALRM)
        signal.signal(signal.SIGALRM, _on_signal)
        signal.setitimer(signal.ITIMER_REAL, float(timeout_seconds))
    return prev_term, prev_alrm, check


def _restore_timeout_handlers(prev_term, prev_alrm, timeout_seconds):
    if timeout_seconds is not None and hasattr(signal, "SIGALRM"):
        signal.setitimer(signal.ITIMER_REAL, 0.0)
        if prev_alrm is not None:
            signal.signal(signal.SIGALRM, prev_alrm)
    signal.signal(signal.SIGTERM, prev_term)


def _unmirrored_reason(directory):
    """Reason string if `directory` is a contributor 'blob': true entry not yet mirrored to this repo's release."""
    env_path = pathlib.Path(directory) / verify.ENVELOPE_FILE
    try:
        art = verify.layout.blob_artifact(env_path.read_bytes())
    except OSError:
        return None
    if art is None or art.get("sha256") in verify.blob_pins():
        return None
    release = verify.blobs.default_release(verify.SUITE_DIR / "blobs.json")
    try:
        entry, _ = verify.blobs.artifact_pin(
            art, release, max_uncompressed=verify.MAX_RECIPE_BYTES,
            min_uncompressed=verify.blobs.MIN_CONTRIBUTOR_BLOB_BYTES,
        )
    except ValueError as e:
        return str(e)
    if verify.blobs.check_mirror_exists(entry):
        return None
    return (f"artifact {entry['name']} passed verification from its source URL and is queued for repository "
            f"mirroring to {entry['url']}; a maintainer runs the mirror-blob workflow, which re-runs these checks "
            "once it is mirrored (no author action needed)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True, help="the submitted tree")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--all", action="store_true", help="verify every submission under --root/submissions/")
    ap.add_argument("--jobs", type=int, default=1, help="with --all: parallel processes (0 = one per CPU)")
    ap.add_argument("--shard", type=shards.shard_arg, metavar="K/N",
                    help="with --all: verify only part K of the N parts the submissions are split into")
    ap.add_argument("--out-dir", help="write each receipt here")
    ap.add_argument("--heavy", choices=("skip", "only", "include"), default="skip",
                    help="entries of the tasks suite.json marks heavy_check: left out (default), alone, or with the rest")
    ap.add_argument("--timeout-seconds", type=float, default=None,
                    help="optional wall-clock timeout; exits 124 as an infrastructure timeout")
    args = ap.parse_args(argv)
    if args.jobs < 0 or (args.jobs != 1 and not args.all):
        ap.error("--jobs takes 0 or more, and needs --all")
    if args.shard and not args.all:
        ap.error("--shard needs --all")
    jobs = args.jobs or os.cpu_count() or 1
    root = pathlib.Path(args.root).resolve()
    try:
        ids = all_submission_ids(root) if args.all else added_submission_ids(root, args.base)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        print(f"FAIL: cannot list the submissions to verify; failing closed ({e})")
        return 1
    if args.heavy != "include":
        heavy = verify.heavy_task_ids()
        is_heavy = {sid: verify.entry_task_id(root / "submissions" / sid) in heavy for sid in ids}
        if args.heavy == "skip":
            for sid in ids:
                if is_heavy[sid]:
                    print(f"skip  {sid}: an entry of a heavy task, verified on its own with --heavy only", flush=True)
        ids = [sid for sid in ids if is_heavy[sid] == (args.heavy == "only")]
    if args.shard:
        k, n = args.shard
        mine = shards.split({sid: sweep_cost(root / "submissions" / sid) for sid in ids}, n)[k - 1]
        print(f"shard {k}/{n}: {len(mine)} of {len(ids)} submissions", flush=True)
        ids = [sid for sid in ids if sid in mine]
    if not ids:
        print("no submission added: nothing to verify")
        return 0
    circuits = {}
    if not args.all:
        for sid in sorted(deferred_baselines(root, ids)):
            found = known_task_circuit(root / "submissions" / sid)
            if found:
                circuits[sid] = found
                continue
            print(f"defer {sid}: a new baseline whose task or circuit this checkout cannot read; "
                  "the tests job verifies it")
            ids.remove(sid)
        if not ids:
            return 0
    kw = {} if args.all else {"new_entry": True}
    failed = 0
    done, current = 0, ids[0]
    jobs = min(jobs, len(ids))
    prev_term, prev_alrm, check = _install_timeout_handlers(args.timeout_seconds, deferred=jobs > 1)
    try:
        for n, (sid, res) in enumerate(_receipts(root, ids, jobs, circuits, check, **kw), 1):
            done, current = n, ids[min(n, len(ids) - 1)]  # the one a timeout from here on interrupts
            out = pathlib.Path(args.out_dir) if args.out_dir else None
            if out:
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{sid}.receipt.json").write_text(json.dumps(res, indent=1) + "\n")
            if res["passed"]:
                print(f"ok    {sid}: {verify.figures(res)}"
                      + (" (a new baseline: circuit only, the tests job checks its submission.json)"
                         if sid in circuits else ""), flush=True)
                if not args.all and sid not in circuits:
                    mirror_why = _unmirrored_reason(root / "submissions" / sid)
                    if mirror_why:
                        failed += 1
                        print(f"FAIL  {sid}: {mirror_why}", flush=True)
                better = [] if args.all or sid in circuits else matched_or_beaten_by(res, verify.ROOT / "submissions")
                if out and not args.all and sid not in circuits:
                    (out / f"{sid}.summary.json").write_text(json.dumps(pr_summary(res, better), indent=1) + "\n")
                if better:
                    print(f"::warning::{sid} is valid but would not move the frontier: {', '.join(better)} already "
                          "match or beat it on T-count, T-depth and ancillas", flush=True)
            else:
                failed += 1
                print(f"FAIL  {sid}: {res['reason']}", flush=True)
    except _VerifyTimeout as e:
        what = current if jobs == 1 else f"parallel sweep, {len(ids) - done} of {len(ids)} not reported"
        print(f"TIMEOUT  {what}: interrupted by time limit ({e}); "
              "infrastructure failure, not an invalid entry", flush=True)
        return TIMEOUT_EXIT_CODE
    finally:
        _restore_timeout_handlers(prev_term, prev_alrm, args.timeout_seconds)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
