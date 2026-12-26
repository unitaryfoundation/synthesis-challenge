# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: verify/test_check_pr_duplicates.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: fingerprints of the circuit files instead of code identities; base-branch, same-path and real-fetch tests added
"""The duplicate check: one circuit, one submission, across the board and the open PRs.

GitHub is faked here except in the last test, which fetches PR heads from a
local "origin" that serves refs/pull/<n>/head the way GitHub does.
"""

import hashlib
import json
import os
import random
import subprocess
import time

import check_pr_duplicates as D
import check_submission_tree
import layout
import pytest
import verify

A = b"synthesis-circuit 1\ntask t\nqubits 1\nH 0\n"
B = b"synthesis-circuit 1\ntask t\nqubits 1\nT 0\n"
C = b"synthesis-circuit 1\ntask t\nqubits 1\nS 0\n"


def fingerprint(data):
    return layout.duplicate_fingerprint({"circuit.txt": data}, ())


FP = {k: fingerprint(v) for k, v in {"A": A, "B": B, "C": C}.items()}


# One circuit in two orders: the gates on qubits 0, 1 and on 2, 3 commute, and each takes its runs along.
HEADER = b"synthesis-circuit 2\ntask t\nqubits 4\n"
LEFT, RIGHT, TAIL = b"0 HT\n1 s\nCNOT 0 1\n", b"3 X\nCZ 2 3\n", b"2 H\nCNOT 1 2\n0 T\n3 H\n"
ORDERED, SWAPPED = HEADER + LEFT + RIGHT + TAIL, HEADER + RIGHT + LEFT + TAIL


def test_the_fingerprint_ignores_only_the_order_of_disjoint_two_qubit_gates():
    assert ORDERED != SWAPPED
    assert fingerprint(SWAPPED) == fingerprint(ORDERED) == hashlib.sha256(ORDERED).hexdigest()
    for other in (HEADER + LEFT + TAIL + RIGHT, ORDERED.replace(b"HT", b"TH"), ORDERED.replace(b"task t", b"task u"),
                  ORDERED.replace(b"qubits 4", b"qubits 5"), ORDERED.replace(b"CNOT 1 2", b"CNOT 2 1")):
        assert fingerprint(other) != fingerprint(ORDERED), other


def _t_depth(gates, n):
    return verify.count_resources(n, 0, [(g[0], tuple(g[1:])) for g in gates])["t_depth"]


def test_scheduling_changes_t_depth_only_between_gates_that_share_a_qubit():
    """README.md, SUBMIT.md, FAQ.md and the Rules page state both halves, and which of them can be filed."""
    rng = random.Random(7)
    swaps = 0
    for _ in range(20):
        gates = []
        for _ in range(120):
            q, r = rng.sample(range(6), 2)
            name = rng.choice(["H", "T", "T", "Tdg", "CNOT", "CZ"])
            gates.append([name, q, r] if name in ("CNOT", "CZ") else [name, q])
        depth, same = _t_depth(gates, 6), fingerprint(verify.dumps_circuit("t", 6, gates).encode())
        for _ in range(400):
            i = rng.randrange(len(gates) - 1)
            if set(gates[i][1:]).isdisjoint(gates[i + 1][1:]):
                gates[i], gates[i + 1] = gates[i + 1], gates[i]
                swaps += 1
        # Disjoint qubits: the same T-depth, and a duplicate.
        assert _t_depth(gates, 6) == depth
        assert fingerprint(verify.dumps_circuit("t", 6, gates).encode()) == same
    assert swaps > 1000

    # A shared qubit: T commutes with the control of a CNOT, but moving it past changes the T-depth, and it is no duplicate.
    early, late = [["T", 0], ["CNOT", 0, 1], ["T", 1]], [["CNOT", 0, 1], ["T", 0], ["T", 1]]
    unitary = [verify.simulate_isometry(2, 2, [(g[0], tuple(g[1:])) for g in gates])[0] for gates in (early, late)]
    assert abs(unitary[0] - unitary[1]).max() < 1e-14
    assert (_t_depth(early, 2), _t_depth(late, 2)) == (2, 1)
    assert len({fingerprint(verify.dumps_circuit("t", 2, gates).encode()) for gates in (early, late)}) == 2


def test_the_fingerprint_order_is_the_fixed_order_of_dumps_circuit(monkeypatch):
    """What the standard-library check reorders line by line is what the verifier would write from the gates."""
    rng = random.Random(5)
    texts = []
    for _ in range(40):
        gates = []
        for _ in range(rng.randrange(80)):
            q, r = rng.sample(range(6), 2)
            name = rng.choice(["H", "S", "Tdg", "CNOT", "CZ"])
            gates.append([name, q, r] if name in ("CNOT", "CZ") else [name, q])
        texts.append((gates, verify.dumps_circuit("t", 6, gates).encode()))
    fixed = verify.FORMATS[verify.CLIFFORD_T]._replace(fixed_order=True)
    monkeypatch.setitem(verify.FORMATS, verify.CLIFFORD_T, fixed)
    for gates, text in texts:
        assert layout.reordered(text) == verify.dumps_circuit("t", 6, gates).encode()
    assert sum(layout.reordered(text) != text for _, text in texts) > 20


def test_every_committed_circuit_survives_reordering_and_no_two_are_equal():
    paths = sorted((verify.ROOT / "submissions").glob("*/circuit*.txt"))
    for path in paths:
        data = path.read_bytes()
        out = layout.reordered(data)
        assert sorted(out.split(b"\n")) == sorted(data.split(b"\n")) and layout.reordered(out) == out, path
        if len(data) < 20_000 and data.startswith(layout.CIRCUIT_MAGIC.encode() + b"\n"):
            circuit = verify.parse_circuit_text(out)
            same = verify.parse_circuit_text(data)
            count = [verify.count_resources(c["n_qubits"], 0, [(g[0], tuple(g[1:])) for g in c["gates"]])
                     for c in (circuit, same)]
            assert count[0] == count[1], path
    assert len({fingerprint(p.read_bytes()) for p in paths}) == len(paths)
    assert check_submission_tree.problems(verify.ROOT) == []


@pytest.mark.parametrize("raw", [
    b"", b"\n", b"\xff\x00" * 50, HEADER[:-1], b"synthesis-circuit 2\n", b"synthesis-circuit 2\n\n\n\n",
    SWAPPED[:-1], SWAPPED + b"\n", SWAPPED.replace(b"\n", b"\r\n"), SWAPPED + "0 \u0663\n".encode(),
    SWAPPED.replace(b"synthesis-circuit 2", b"synthesis-circuit 3"),
    SWAPPED.replace(b"synthesis-circuit 2", b"synthesis-circuit-rz 1"),
    b"synthesis-formula 1\n" + SWAPPED,
    HEADER + RIGHT + LEFT + b"CNOT 1 1\n", HEADER + RIGHT + LEFT + b"CZ 1 0\n",
    HEADER + RIGHT + LEFT + b"CNOT 1 " + b"9" * 5000 + b"\n",
    HEADER + b"0 HT\n" + RIGHT + LEFT,  # a run that is not directly before its gate
    HEADER + RIGHT + b"1 s\n0 HT\nCNOT 0 1\n",  # runs out of operand order
    HEADER + RIGHT + LEFT + b"1 H\n1 T\n",  # a run that is not maximal
    HEADER + RIGHT + LEFT + b"3 H\n0 T\n",  # an unsorted tail
], ids=range(20))
def test_bytes_the_parser_refuses_are_hashed_as_they_are(raw):
    """So nothing a PR can write crashes the check, or matches a circuit that is allowed to merge."""
    with pytest.raises(ValueError):
        verify.parse_circuit_text(raw)
    assert layout.reordered(raw) == raw and fingerprint(raw) == hashlib.sha256(raw).hexdigest()


def test_an_oversized_file_is_not_reordered(monkeypatch):
    monkeypatch.setattr(layout, "MAX_CIRCUIT_BYTES", len(SWAPPED))
    assert layout.reordered(SWAPPED) == ORDERED
    monkeypatch.setattr(layout, "MAX_CIRCUIT_BYTES", len(SWAPPED) - 1)
    assert layout.reordered(SWAPPED) == SWAPPED


def test_one_pr_can_only_have_so_many_bytes_reordered(monkeypatch):
    blobs = {f"submissions/x-{i}/circuit.txt": SWAPPED for i in range(3)}
    fps = D.fingerprints(blobs, 2 * len(SWAPPED))
    assert list(fps.values()) == [fingerprint(ORDERED)] * 2 + [hashlib.sha256(SWAPPED).hexdigest()]
    assert set(D.fingerprints(blobs).values()) == {fingerprint(ORDERED)}
    seen = []
    monkeypatch.setattr(layout, "reordered", lambda data: seen.append(len(data)) or data)
    big = SWAPPED + b"CNOT 0 1\n" * (D.MAX_REORDERED_BYTES // 90)
    D.fingerprints({f"submissions/x-{i}/circuit.txt": big for i in range(40)}, D.MAX_REORDERED_BYTES)
    assert 0 < sum(seen) <= D.MAX_REORDERED_BYTES


def test_reordering_takes_time_in_proportion_to_the_file():
    """Two-qubit gates in sequence or in parallel, a tenth of the size cap each: well under a second."""
    parallel = b"".join(b"CNOT %d %d\n" % (q, q + 1) for q in range(998, -1, -2))
    for body in (b"CNOT 0 1\n", parallel, b"\n", b"0 H\n"):
        raw = HEADER + body * (layout.MAX_CIRCUIT_BYTES // 10 // len(body))
        start = time.perf_counter()
        layout.reordered(raw)
        assert time.perf_counter() - start < 10  # about 0.4 s; a quadratic step would take minutes


def test_only_submission_circuits_count():
    assert D.is_circuit("submissions/alice-h2-1/circuit.txt")
    for p in (
        "submissions/alice-h2-1/submission.json",
        "submissions/circuit.txt",
        "submissions/a/b/circuit.txt",
        "submissions/Alice/circuit.txt",
        "verify/circuit.txt",
    ):
        assert not D.is_circuit(p), p


def test_collisions_pair_identical_circuits_including_the_same_path():
    mine = {"submissions/x/circuit.txt": FP["A"]}
    found = D.collisions(
        mine,
        [
            (10, "submissions/y/circuit.txt", FP["A"]),
            (11, "submissions/x/circuit.txt", FP["A"]),
            (12, "submissions/z/circuit.txt", FP["B"]),
        ],
    )
    assert [(c["number"], c["other_path"]) for c in found] == [
        (10, "submissions/y/circuit.txt"),
        (11, "submissions/x/circuit.txt"),
    ]


def test_base_collisions_skip_the_prs_own_path():
    mine = {"submissions/x/circuit.txt": FP["A"]}
    assert D.base_collisions(mine, {FP["A"]: ["submissions/x/circuit.txt"]}) == []
    assert D.base_collisions(mine, {FP["A"]: ["submissions/b/circuit.txt"]}) == [
        ("submissions/x/circuit.txt", "submissions/b/circuit.txt")
    ]


def test_the_later_filing_is_refused_and_the_earlier_warned():
    found = [{"path": "submissions/x/circuit.txt", "number": 10, "other_path": "submissions/y/circuit.txt"}]
    code, lines = D.verdict(found, 20, {10: {"author": "a"}})
    assert code == 1 and lines[0].startswith("::error::") and "#10" in lines[0]
    found[0]["number"] = 30
    code, lines = D.verdict(found, 20, {30: {"author": "a"}})
    assert code == 0 and lines[0].startswith("::warning::") and "#30" in lines[0]
    assert D.verdict([], 20, {}) == (0, [])


def test_a_circuit_on_the_board_is_always_refused():
    code, lines = D.verdict([], 20, {}, [("submissions/x/circuit.txt", "submissions/b/circuit.txt")])
    assert code == 1 and lines[0].startswith("::error::") and "already on the board" in lines[0]


def _git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True
    ).stdout


def _write(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


@pytest.fixture
def repo(tmp_path):
    """Build a repo whose main holds baseline B and whose pr branch adds circuit A."""
    root = str(tmp_path / "repo")
    os.makedirs(root)
    _write(root, "submissions/baseline-b/circuit.txt", B)
    _write(root, "submissions/baseline-b/submission.json", b"{}\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "checkout", "-q", "-b", "pr")
    _write(root, "submissions/alice-1/circuit.txt", A)
    _write(root, "submissions/alice-1/submission.json", b"{}\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "pr")
    return root


def _fake_github(monkeypatch, prs, circuits):
    """Stand in for gh and the pull-ref fetch.

    `prs` maps PR number to {author, title}; `circuits` maps PR number to
    {circuit path: bytes}. Returns the numbers fetched and dropped.
    """
    calls = {"fetched": [], "dropped": []}
    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {n: p for n, p in prs.items() if n != exclude})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: sorted(circuits.get(n, {})))
    monkeypatch.setattr(D, "fetch_heads", lambda root, ns, repo=None: calls["fetched"].extend(ns))
    monkeypatch.setattr(D, "drop_heads", lambda root, ns: calls["dropped"].extend(ns))
    monkeypatch.setattr(D, "pr_circuit", lambda root, n, path: circuits[n][path])
    return calls


_ARGS = ["--base", "main", "--repo", "o/r", "--pr-number", "20"]


def test_main_refuses_the_later_pr(repo, monkeypatch, capsys):
    calls = _fake_github(
        monkeypatch,
        {10: {"author": "a", "title": "t"}, 30: {"author": "b", "title": "t"}},
        {10: {"submissions/bob-1/circuit.txt": A}, 30: {"submissions/carol-1/circuit.txt": C}},
    )
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "::error::submissions/alice-1/circuit.txt" in out and "#10" in out, out
    assert calls["fetched"] == [10, 30] and calls["dropped"] == [10, 30]


def test_main_warns_when_this_pr_is_the_earlier_filing(repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {30: {"author": "b", "title": "t"}}, {30: {"submissions/bob-1/circuit.txt": A}})
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 0 and "::warning::submissions/alice-1/circuit.txt" in out and "#30" in out, out


def test_main_passes_when_no_open_pr_carries_the_circuit(repo, monkeypatch, capsys):
    _fake_github(
        monkeypatch,
        {30: {"author": "b", "title": "t"}, 31: {"author": "c", "title": "t"}},
        {30: {"submissions/carol-1/circuit.txt": C}},
    )
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 0 and "no circuit of this PR matches" in out, out


def test_main_refuses_a_copy_of_a_circuit_on_the_base_branch(repo, monkeypatch, capsys):
    _write(repo, "submissions/alice-1/circuit.txt", B)
    _git(repo, "commit", "-q", "-am", "copy the baseline")
    _fake_github(monkeypatch, {}, {})
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "submissions/baseline-b/circuit.txt" in out and "already on the board" in out, out


def test_main_refuses_a_reordered_copy_on_the_base_branch_or_in_an_open_pr(repo, monkeypatch, capsys):
    _write(repo, "submissions/alice-1/circuit.txt", SWAPPED)
    _git(repo, "commit", "-q", "-am", "a circuit in another gate order")
    prs = {n: {"author": "a", "title": "t"} for n in (10, 30)}
    for number, code, level in ((10, 1, "error"), (30, 0, "warning")):
        _fake_github(monkeypatch, prs, {number: {"submissions/bob-1/circuit.txt": ORDERED}})
        rc = D.main(["--root", repo, *_ARGS])
        out = capsys.readouterr().out
        assert rc == code and f"::{level}::submissions/alice-1/circuit.txt is the same circuit as" in out, out
        assert "up to the order of two-qubit gates on disjoint qubits" in out and "identical" not in out

    _git(repo, "checkout", "-q", "main")
    _write(repo, "submissions/bob-1/circuit.txt", ORDERED)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "bob lands first")
    _git(repo, "checkout", "-q", "pr")
    _fake_github(monkeypatch, {}, {})
    assert D.main(["--root", repo, *_ARGS]) == 1
    assert "submissions/bob-1/circuit.txt, already on the board" in capsys.readouterr().out


def test_a_reordered_family_is_refused(repo, monkeypatch, capsys):
    """Each member may be in its own order; one member that differs makes another entry."""
    _git(repo, "rm", "-q", "-r", "submissions/alice-1")
    _write(repo, "submissions/alice-2/circuit.4q.txt", SWAPPED)
    _write(repo, "submissions/alice-2/circuit.5q.txt", ORDERED)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a family")
    prs = {10: {"author": "a", "title": "t"}}
    theirs = {"submissions/bob-1/circuit.4q.txt": ORDERED, "submissions/bob-1/circuit.5q.txt": SWAPPED}
    _fake_github(monkeypatch, prs, {10: theirs})
    assert D.main(["--root", repo, *_ARGS]) == 1
    out = capsys.readouterr().out
    assert "submissions/alice-2/ is the same circuit as submissions/bob-1/ in open PR #10" in out, out
    assert "at every scored size" in out
    _fake_github(monkeypatch, prs, {10: {**theirs, "submissions/bob-1/circuit.5q.txt": SWAPPED + b"\n"}})
    assert D.main(["--root", repo, *_ARGS]) == 0


def test_the_sweep_of_main_finds_a_reordered_copy(tmp_path):
    for name, data in (("a", ORDERED), ("b", SWAPPED), ("c", ORDERED.replace(b"HT", b"TH"))):
        _write(tmp_path, f"submissions/{name}/circuit.txt", data)
        _write(tmp_path, f"submissions/{name}/submission.json", b"{}\n")
    found = check_submission_tree.problems(tmp_path)
    assert len(found) == 1 and found[0].startswith(
        "submissions/b/circuit.txt: duplicate of submissions/a/circuit.txt: the same gates, up to the order"), found


def test_main_compares_with_the_base_tip_not_the_merge_base(repo, monkeypatch, capsys):
    """A copy merged to main after this PR branched is still caught."""
    _git(repo, "checkout", "-q", "main")
    _write(repo, "submissions/bob-1/circuit.txt", A)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "bob lands first")
    _git(repo, "checkout", "-q", "pr")
    _fake_github(monkeypatch, {}, {})
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "submissions/bob-1/circuit.txt" in out, out


def test_main_fails_closed_when_github_is_unreachable(repo, monkeypatch, capsys):
    def boom(repo, exclude):
        raise subprocess.CalledProcessError(1, ["gh"], stderr="HTTP 503")

    monkeypatch.setattr(D, "open_prs", boom)
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "did not run" in out and "HTTP 503" in out, out

    _write(repo, "submissions/alice-1/circuit.txt", B)
    _git(repo, "commit", "-q", "-am", "copy the baseline")
    assert D.main(["--root", repo, *_ARGS]) == 1


def test_main_fails_closed_when_the_open_pr_heads_cannot_be_fetched(repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {10: {"author": "a", "title": "t"}}, {10: {"submissions/a-1/circuit.txt": B}})

    def fail(root, ns, repo=None):
        raise subprocess.CalledProcessError(1, ["git"], stderr="fetch refused")

    monkeypatch.setattr(D, "fetch_heads", fail)
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "failing closed" in out and "fetch refused" in out, out


def test_main_fails_closed_when_an_open_prs_circuit_cannot_be_read(repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {10: {"author": "a", "title": "t"}}, {10: {"submissions/a-1/circuit.txt": B}})

    def unreadable(root, n, path):
        raise OSError("gone")

    monkeypatch.setattr(D, "pr_circuit", unreadable)
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "failing closed" in out, out


def test_main_fails_closed_when_a_prs_files_cannot_be_listed(repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {10: {"author": "a", "title": "t"}}, {})

    def fail(repo, n):
        raise subprocess.CalledProcessError(1, ["gh"], stderr="HTTP 404")

    monkeypatch.setattr(D, "pr_circuits", fail)
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "could not list the files of #10" in out, out


def test_main_has_nothing_to_compare_without_a_changed_circuit(repo, monkeypatch, capsys):
    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: pytest.fail("gh must not be called"))
    rc = D.main(["--root", repo, "--base", "HEAD", "--repo", "o/r", "--pr-number", "20"])
    assert rc == 0 and "nothing to compare" in capsys.readouterr().out


def test_main_fails_closed_on_an_unknown_base(repo, capsys):
    assert D.main(["--root", repo, "--base", "no-such-ref", "--repo", "o/r", "--pr-number", "20"]) == 1
    assert "failing closed" in capsys.readouterr().out


def test_main_needs_a_repository(repo, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    assert D.main(["--root", repo, "--base", "main", "--pr-number", "20"]) == 2


def test_local_preflight_pr_number_zero_refuses_any_open_pr_duplicate(repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {1: {"author": "a", "title": "t"}}, {1: {"submissions/bob-1/circuit.txt": A}})
    rc = D.main(["--root", repo, "--base", "main", "--repo", "o/r", "--pr-number", "0"])
    out = capsys.readouterr().out
    assert rc == 1 and "::error::submissions/alice-1/circuit.txt" in out and "#1" in out, out


def test_fetch_remote_handles_forks_and_upstream(repo):
    _git(repo, "remote", "add", "origin", "https://github.com/someone/synthesis-challenge.git")
    assert D.fetch_remote(repo, "unitaryfoundation/synthesis-challenge") == (
        "https://github.com/unitaryfoundation/synthesis-challenge.git"
    )
    _git(repo, "remote", "add", "upstream", "git@github.com:unitaryfoundation/synthesis-challenge.git")
    assert D.fetch_remote(repo, "unitaryfoundation/synthesis-challenge") == "upstream"


def test_fetch_and_read_real_pull_refs(repo, tmp_path, monkeypatch, capsys):
    """The git plumbing end to end: an origin serving refs/pull/<n>/head, gh faked."""
    origin = str(tmp_path / "origin")
    _git(str(tmp_path), "clone", "-q", "--bare", repo, origin)
    other = str(tmp_path / "other")
    _git(str(tmp_path), "clone", "-q", origin, other)
    _git(other, "checkout", "-q", "-b", "bob", "origin/main")
    _write(other, "submissions/bob-1/circuit.txt", A)
    _git(other, "add", "-A")
    _git(other, "commit", "-q", "-m", "bob")
    _git(other, "push", "-q", "origin", "HEAD:refs/pull/10/head")
    _git(repo, "remote", "add", "origin", origin)

    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {10: {"author": "bob", "title": "t"}})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: ["submissions/bob-1/circuit.txt"])
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and "#10 by bob" in out, out
    refs = _git(repo, "for-each-ref", "refs/pr-dup/").decode()
    assert refs == "", "fetched heads are removed again"


def test_a_submodule_in_place_of_a_circuit_blocks_nobody_else(repo, tmp_path, monkeypatch, capsys):
    """An open PR can put a submodule at a circuit's path. It is skipped; that PR's other circuits still count."""
    origin = str(tmp_path / "origin")
    _git(str(tmp_path), "clone", "-q", "--bare", repo, origin)
    other = str(tmp_path / "other")
    _git(str(tmp_path), "clone", "-q", origin, other)
    _git(other, "checkout", "-q", "-b", "bob", "origin/main")
    _git(other, "update-index", "--add", "--cacheinfo", "160000," + "1" * 40 + ",submissions/bob-1/circuit.txt")
    _git(other, "commit", "-q", "-m", "a submodule")
    _git(other, "push", "-q", "origin", "HEAD:refs/pull/10/head")
    _git(repo, "remote", "add", "origin", origin)

    paths = ["submissions/bob-1/circuit.txt"]
    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {10: {"author": "bob", "title": "t"}})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: paths)
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 0 and "no circuit of this PR matches" in out, out

    _write(other, "submissions/bob-2/circuit.txt", A)
    _git(other, "add", "submissions/bob-2")
    _git(other, "commit", "-q", "-m", "a copy")
    _git(other, "push", "-q", "origin", "HEAD:refs/pull/10/head")
    paths.append("submissions/bob-2/circuit.txt")
    assert D.main(["--root", repo, *_ARGS]) == 1
    assert "#10 by bob" in capsys.readouterr().out


def test_fetching_pr_heads_keeps_a_full_clone_complete(repo, tmp_path, monkeypatch, capsys):
    """A local preflight sees its own open PR among the others. Fetching that head
    must not graft a shallow boundary onto the checked-out branch's own commit."""
    origin = str(tmp_path / "origin")
    _git(str(tmp_path), "clone", "-q", "--bare", repo, origin)
    _git(origin, "update-ref", "refs/pull/10/head", "refs/heads/pr")
    _git(repo, "remote", "add", "origin", "file://" + origin)
    _git(repo, "fetch", "-q", "origin")

    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {10: {"author": "alice", "title": "t"}})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: ["submissions/alice-1/circuit.txt"])
    D.main(["--root", repo, *_ARGS])
    capsys.readouterr()
    assert _git(repo, "rev-parse", "--is-shallow-repository").decode().strip() == "false"
    assert _git(repo, "merge-base", "origin/main", "HEAD").strip(), "history to the base is intact"


def test_a_shallow_clone_still_reads_the_pr_heads(repo, tmp_path, monkeypatch, capsys):
    origin = str(tmp_path / "origin")
    _git(str(tmp_path), "clone", "-q", "--bare", repo, origin)
    _git(origin, "update-ref", "refs/pull/10/head", "refs/heads/pr")
    work = str(tmp_path / "work")
    _git(str(tmp_path), "clone", "-q", "--depth=1", "-b", "main", "file://" + origin, work)
    _git(work, "checkout", "-q", "-b", "mine")
    _write(work, "submissions/carol-1/circuit.txt", A)
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", "carol")
    assert _git(work, "rev-parse", "--is-shallow-repository").decode().strip() == "true"

    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {10: {"author": "alice", "title": "t"}})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: ["submissions/alice-1/circuit.txt"])
    rc = D.main(["--root", work, "--base", "origin/main", "--repo", "o/r", "--pr-number", "20"])
    out = capsys.readouterr().out
    assert rc == 1 and "#10 by alice" in out, out


def test_a_depth_two_clone_keeps_its_history_when_its_own_head_is_fetched(repo, tmp_path, monkeypatch, capsys):
    """The case a depth-only fix misses: a shallow clone deep enough to reach the
    base, whose own HEAD is the open PR head being fetched. A --depth=1 fetch
    into that clone would make HEAD a shallow boundary and lose the merge base."""
    # Three commits, so that a depth-2 clone of the PR branch is shallow but reaches main.
    src = str(tmp_path / "src")
    _git(str(tmp_path), "clone", "-q", repo, src)
    _git(src, "checkout", "-q", "main")
    _write(src, "README", b"older\n")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "older")
    _write(src, "submissions/baseline-b/submission.json", b"{ }\n")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "main")
    _git(src, "checkout", "-q", "-B", "pr")
    _write(src, "submissions/alice-1/circuit.txt", A)
    _write(src, "submissions/alice-1/submission.json", b"{}\n")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "pr")
    origin = str(tmp_path / "origin")
    _git(str(tmp_path), "clone", "-q", "--bare", src, origin)
    _git(origin, "update-ref", "refs/heads/main", _git(src, "rev-parse", "main").decode().strip())
    _git(origin, "update-ref", "refs/pull/10/head", "refs/heads/pr")
    work = str(tmp_path / "work")
    _git(str(tmp_path), "clone", "-q", "--depth=2", "--no-single-branch", "file://" + origin, work)
    _git(work, "checkout", "-q", "pr")
    assert _git(work, "rev-parse", "--is-shallow-repository").decode().strip() == "true"
    assert _git(work, "rev-parse", "origin/main").strip() == _git(work, "rev-parse", "HEAD~1").strip()
    shallow_before = open(os.path.join(work, ".git", "shallow")).read()

    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {10: {"author": "alice", "title": "t"}})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: ["submissions/alice-1/circuit.txt"])
    D.main(["--root", work, "--base", "origin/main", "--repo", "o/r", "--pr-number", "20"])
    capsys.readouterr()
    assert open(os.path.join(work, ".git", "shallow")).read() == shallow_before
    assert _git(work, "merge-base", "origin/main", "HEAD").strip(), "history to the base is intact"


def test_the_callers_repository_is_left_untouched(repo, tmp_path, monkeypatch, capsys):
    """No refs, objects or shallow file are added to the checkout, even when git's
    hook variables point at it, and the throwaway repository is deleted."""
    origin = str(tmp_path / "origin")
    _git(str(tmp_path), "clone", "-q", "--bare", repo, origin)
    other = str(tmp_path / "other")
    _git(str(tmp_path), "clone", "-q", origin, other)
    _git(other, "checkout", "-q", "-b", "bob", "origin/main")
    _write(other, "submissions/bob-1/circuit.txt", C)
    _git(other, "add", "-A")
    _git(other, "commit", "-q", "-m", "bob")
    _git(other, "push", "-q", "origin", "HEAD:refs/pull/10/head")
    _git(repo, "remote", "add", "origin", origin)

    def state():
        refs = _git(repo, "for-each-ref", "--format=%(refname) %(objectname)").decode()
        objects = _git(repo, "count-objects", "-v").decode()
        return refs, objects, os.path.exists(os.path.join(repo, ".git", "shallow"))

    before = state()
    stores = []
    real_mkdtemp = D.tempfile.mkdtemp
    monkeypatch.setattr(D.tempfile, "mkdtemp", lambda **kw: stores.append(real_mkdtemp(**kw)) or stores[-1])
    monkeypatch.setenv("GIT_DIR", os.path.join(repo, ".git"))
    monkeypatch.setattr(D, "open_prs", lambda repo, exclude: {10: {"author": "bob", "title": "t"}})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: ["submissions/bob-1/circuit.txt"])
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 0, out
    monkeypatch.delenv("GIT_DIR")
    assert state() == before
    assert stores and not any(os.path.exists(s) for s in stores), "the throwaway repository is deleted"


def test_main_refuses_an_oversized_circuit_without_reading_it(repo, monkeypatch, capsys):
    """The working tree's circuit is a sparse file of a gibibyte: refused at the verifier's cap, at once."""
    _fake_github(monkeypatch, {}, {})
    with open(os.path.join(repo, "submissions/alice-1/circuit.txt"), "r+b") as f:
        f.truncate(2 ** 30)
    started = time.monotonic()
    rc = D.main(["--root", repo, *_ARGS])
    out = capsys.readouterr().out
    assert rc == 1 and f"over the verifier's {layout.MAX_CIRCUIT_BYTES}-byte cap" in out, out
    assert time.monotonic() - started < 5


def test_main_refuses_a_circuit_that_is_a_symlink(repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {}, {})
    path = os.path.join(repo, "submissions/alice-1/circuit.txt")
    os.replace(path, path + ".real")
    os.symlink("circuit.txt.real", path)
    assert D.main(["--root", repo, *_ARGS]) == 1
    assert "could not read submissions/alice-1/circuit.txt" in capsys.readouterr().out


def test_read_capped_reads_at_most_the_cap(tmp_path):
    (tmp_path / "c").write_bytes(b"x" * 100)
    assert D.read_capped(str(tmp_path / "c"), 100) == b"x" * 100
    with pytest.raises(OSError, match="cap"):
        D.read_capped(str(tmp_path / "c"), 99)


# --- an entry on a -mixed task that repeats an entry on its parent task ---

PARENT, MIXED = "lattice-evolution.p-4q", "lattice-evolution.p-4q-mixed"
ON_PARENT = ORDERED.replace(b"task t", b"task " + PARENT.encode())
ON_MIXED = SWAPPED.replace(b"task t", b"task " + MIXED.encode())  # the same gates, two of them in another order
A_MIXTURE = ON_MIXED.replace(b"3 X\n", b"3 {1:X,1:Z}\n")


def _envelope(*logins):
    return (json.dumps({"authors": [f"@{a}" for a in logins]}) + "\n").encode()


@pytest.fixture
def mixed_repo(tmp_path, monkeypatch):
    """main holds alice's entry on the parent task; the pr branch adds bob's copy of it on the -mixed task."""
    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps({"tasks": [{"id": PARENT}, {"id": MIXED, "mixtures": True,
                                                                "mixed_variant_of": PARENT}]}))
    monkeypatch.setattr(D, "SUITE_FILE", str(suite))
    root = str(tmp_path / "repo")
    os.makedirs(root)
    _write(root, "submissions/alice-p/circuit.txt", ON_PARENT)
    _write(root, "submissions/alice-p/submission.json", _envelope("Alice"))
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "checkout", "-q", "-b", "pr")
    _write(root, "submissions/bob-m/circuit.txt", ON_MIXED)
    _write(root, "submissions/bob-m/submission.json", _envelope("bob"))
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "pr")
    return root


def _amend(root, circuit=None, envelope=None):
    if circuit is not None:
        _write(root, "submissions/bob-m/circuit.txt", circuit)
    if envelope is not None:
        _write(root, "submissions/bob-m/submission.json", envelope)
    _git(root, "commit", "-q", "-am", "amend")


def test_the_mixed_tasks_and_their_parents_come_from_the_suite():
    parents = D.mixed_parents()
    assert len(parents) == 7 and all(k == v + "-mixed" for k, v in parents.items())
    assert D.as_parent(b"synthesis-formula 1\ntask " + next(iter(parents)).encode() + b"\nsteps 1\n", parents) == (
        b"synthesis-formula 1\ntask " + parents[next(iter(parents))].encode() + b"\nsteps 1\n")
    for data in (ON_PARENT, b"", b"synthesis-circuit 2\n", b"x\ntask \xff\n", b"x\ntask " + MIXED.encode()):
        assert D.as_parent(data, {MIXED: PARENT}) is None, data
    assert D.as_parent(ON_MIXED, {MIXED: PARENT}) == SWAPPED.replace(b"task t", b"task " + PARENT.encode())


def test_a_copy_of_another_authors_parent_entry_is_refused(mixed_repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {}, {})
    assert D.main(["--root", mixed_repo, *_ARGS]) == 1
    out = capsys.readouterr().out
    assert ("::error::submissions/bob-m/circuit.txt is the same circuit as submissions/alice-p/circuit.txt, on the "
            "parent task on the board, by other authors") in out, out
    assert "up to the order of two-qubit gates on disjoint qubits" in out
    # A co-author does not make it the parent's authors' own.
    _amend(mixed_repo, envelope=_envelope("alice", "bob"))
    assert D.main(["--root", mixed_repo, *_ARGS]) == 1
    capsys.readouterr()


def test_the_same_authors_may_file_their_parent_entry_on_the_mixed_task(mixed_repo, monkeypatch, capsys):
    _amend(mixed_repo, envelope=_envelope("alice"))
    _fake_github(monkeypatch, {}, {})
    assert D.main(["--root", mixed_repo, *_ARGS]) == 0
    assert "no circuit of this PR matches" in capsys.readouterr().out


def test_a_real_mixture_or_another_circuit_is_no_copy(mixed_repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {}, {})
    for circuit in (A_MIXTURE, ON_MIXED.replace(b"HT", b"TH")):
        _amend(mixed_repo, circuit=circuit)
        assert D.main(["--root", mixed_repo, *_ARGS]) == 0
        assert "no circuit of this PR matches" in capsys.readouterr().out


def test_only_the_mixed_task_and_its_own_parent_are_compared(mixed_repo, monkeypatch, capsys):
    _fake_github(monkeypatch, {}, {})
    other = "lattice-evolution.q-4q-mixed"
    monkeypatch.setattr(D, "mixed_parents", lambda: {MIXED: PARENT, other: "lattice-evolution.q-4q"})
    _amend(mixed_repo, circuit=ON_MIXED.replace(MIXED.encode(), other.encode()))
    assert D.main(["--root", mixed_repo, *_ARGS]) == 0
    # And never the other way: an entry on the parent task is not compared with the -mixed task's.
    monkeypatch.setattr(D, "mixed_parents", lambda: {})
    _amend(mixed_repo, circuit=ON_MIXED)
    assert D.main(["--root", mixed_repo, *_ARGS]) == 0
    capsys.readouterr()


def test_a_copy_of_a_parent_entry_in_an_open_pr_is_refused_when_later(mixed_repo, monkeypatch, capsys):
    _git(mixed_repo, "rm", "-q", "-r", "submissions/alice-p")
    _git(mixed_repo, "commit", "-q", "-m", "not on main")
    _git(mixed_repo, "checkout", "-q", "main")
    _git(mixed_repo, "rm", "-q", "-r", "submissions/alice-p")
    _git(mixed_repo, "commit", "-q", "-m", "not on main")
    _git(mixed_repo, "checkout", "-q", "pr")
    theirs = {"submissions/carol-p/circuit.txt": ON_PARENT, "submissions/carol-p/submission.json": _envelope("carol")}
    prs = {n: {"author": "carol", "title": "t"} for n in (10, 30)}
    for number, code, level in ((10, 1, "error"), (30, 0, "warning")):
        _fake_github(monkeypatch, prs, {number: theirs})
        monkeypatch.setattr(D, "pr_circuits", lambda repo, n, number=number: (
            ["submissions/carol-p/circuit.txt"] if n == number else []))
        rc = D.main(["--root", mixed_repo, *_ARGS])
        out = capsys.readouterr().out
        assert rc == code and (f"::{level}::submissions/bob-m/circuit.txt is the same circuit as "
                               f"submissions/carol-p/circuit.txt, on the parent task in open PR #{number}") in out, out
    # Carol's own copy, from her open PR, is hers to file.
    _amend(mixed_repo, envelope=_envelope("carol"))
    _fake_github(monkeypatch, prs, {10: theirs})
    monkeypatch.setattr(D, "pr_circuits", lambda repo, n: ["submissions/carol-p/circuit.txt"] if n == 10 else [])
    assert D.main(["--root", mixed_repo, *_ARGS]) == 0
    capsys.readouterr()


def test_authors_are_read_leniently_and_compared_as_logins():
    assert D.authors(_envelope("Alice", "bob")) == {"alice", "bob"}
    for bad in (b"", b"[]", b"{}", b'{"authors": 3}', b"\xff"):
        assert D.authors(bad) == frozenset(), bad
    assert D.same_authors(frozenset({"alice"}), frozenset({"alice", "bob"}))
    assert not D.same_authors(frozenset({"alice", "carol"}), frozenset({"alice", "bob"}))
    assert not D.same_authors(frozenset(), frozenset())
