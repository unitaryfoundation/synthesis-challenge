"""QROM tables and dirty (borrowed) registers in the arithmetic verifier (verify/arithmetic.py, issue 661)."""

import hashlib
import pathlib
import random
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "spikes"))
sys.path.insert(0, str(ROOT / "suite" / "generate"))

import arithmetic  # noqa: E402
import layout  # noqa: E402
import qrom_caps_bench as qb  # noqa: E402
import qrom_tables  # noqa: E402
import verify  # noqa: E402

RNG_TABLE = [5, 12, 0, 7, 15, 3, 9, 9, 1, 14, 6]  # 11 words of 4 bits over 4 address bits: a domain short of 2^4


def _text(t, n, inp, out, ops, dirty=()):
    return arithmetic.format_circuit(t["id"], n, inp, out, ops, dirty)


def _dirty_entry(table=RNG_TABLE, k=4, w=4, d=3, **kw):
    t = qb.task(table, k, w, d, **kw)
    n, inp, out, dirty, ops = qb.lookup_dirty(table, k, w, d)
    return t, n, inp, out, dirty, ops


# --- The format ---------------------------------------------------------------------------------------------------

def test_version_2_round_trips_and_has_one_spelling():
    ops = [("CNOT", 5, 3), ("AND", 0, 1, 6), ("AND_UNC", 0, 1, 6)]
    text = arithmetic.format_circuit("arithmetic.qrom-t", 7, [0, 1], [2, 3], ops, [4, 5])
    assert text.startswith("synthesis-arithmetic 2\ntask arithmetic.qrom-t\nqubits 7\ninput 0..1\noutput 2..3\n"
                           "dirty 4..5\nops\n")
    p = arithmetic.parse(text)
    assert (p["input"], p["output"], p["dirty"], p["ops"]) == ([0, 1], [2, 3], [4, 5], ops)
    assert arithmetic.format_circuit("arithmetic.qrom-t", 7, p["input"], p["output"], p["ops"], p["dirty"]) == text
    for old, new in (("dirty 4..5", "dirty 4 5"), ("dirty 4..5", "dirty  4..5"), ("dirty 4..5\n", ""),
                     ("dirty 4..5", "dirty 3..4"), ("dirty 4..5", "dirty 5..7"), ("dirty 4..5", "dirty 4 4")):
        with pytest.raises(arithmetic.Refused):
            arithmetic.parse(text.replace(old, new))


def test_version_1_files_parse_as_before_with_no_dirty_register():
    text = (ROOT / "submissions" / "baseline-arith-mod-mul-12b-win4" / "circuit.txt").read_text()
    p = arithmetic.parse(text)
    assert p["dirty"] == [] and text.startswith(arithmetic.MAGIC + "\n")
    assert arithmetic.format_circuit(p["task_id"], p["n_qubits"], p["input"], p["output"], p["ops"]) == text
    # A dirty register is never empty, so version 2 always has one and version 1 never does.
    with pytest.raises(arithmetic.Refused):
        arithmetic.parse(text.replace(arithmetic.MAGIC, arithmetic.DIRTY_MAGIC, 1))
    assert verify.parse_circuit_text(text.encode())["dirty"] == []


def test_each_task_takes_its_own_version():
    t, n, inp, out, dirty, ops = _dirty_entry()
    r = arithmetic.check_entry(_text(t, n, inp, out, ops), t)  # v1, no dirty register
    assert not r["passed"] and "dirty register width 0 != 3" in r["reason"] and arithmetic.DIRTY_MAGIC in r["reason"]
    v1_task = verify.load_task("arithmetic.mod-mul-12b")[0]
    text = arithmetic.format_circuit(v1_task["id"], 40, range(12), range(12, 24), [("X", 30)] * 2, [24])
    r = arithmetic.check_entry(text, v1_task)
    assert not r["passed"] and "dirty register width 1 != 0" in r["reason"]


# --- The check ----------------------------------------------------------------------------------------------------

def test_clean_and_dirty_lookups_pass_and_count_the_dirty_register_apart():
    t = qb.task(RNG_TABLE, 4, 4, 0)
    n, inp, out, ops = qb.lookup_clean(RNG_TABLE, 4, 4)
    r = arithmetic.check_entry(_text(t, n, inp, out, ops), t)
    assert r["passed"], r["reason"]
    assert r["resources"]["ancillas"] == 3 and r["error"]["domain_size"] == 11 and r["error"]["checked_inputs"] == 16
    t, n, inp, out, dirty, ops = _dirty_entry()
    r = arithmetic.check_entry(_text(t, n, inp, out, ops, dirty), t)
    assert r["passed"], r["reason"]
    assert r["resources"]["ancillas"] == 3  # the 3 borrowed qubits are not ancillas
    assert r["error"]["checked_inputs"] == 1 << 7 and r["arithmetic"]["dirty_bits"] == 3
    assert r["error"]["achieved_error"] == 0.0


def test_the_receipt_of_a_dirty_task_states_what_was_proven():
    t, n, inp, out, dirty, ops = _dirty_entry()
    t = {**t, "role": "test", "target_qubits": 8, "system_qubits": 8, "controlled": False, "check": "arithmetic"}
    circuit = verify.parse_circuit_text(_text(t, n, inp, out, ops, dirty).encode())
    assert circuit["dirty"] == dirty
    rec = verify._arithmetic_receipt(circuit, t, verify.load_suite(), 0.0, submission_id="x", task_digest="0" * 64,
                                     manifest_sha256="0" * 64, artifact_sha256="0" * 64)
    assert rec["passed"] and "every value z of the dirty register" in rec["verification"]["statement"]


def test_tolerance_accepts_words_within_it():
    table = [3, 6, 9, 12]
    t = qb.task(table, 2, 4, 0, tolerance=1)
    n, inp, out, ops = qb.lookup_clean([v + 1 for v in table], 2, 4)
    r = arithmetic.check_entry(_text(t, n, inp, out, ops), t)
    assert r["passed"] and r["error"]["achieved_error"] == 1.0 and r["error"]["tolerance"] == 1
    n, inp, out, ops = qb.lookup_clean([v + 2 for v in table], 2, 4)
    assert "wrong output on input 0" in arithmetic.check_entry(_text(t, n, inp, out, ops), t)["reason"]


def test_a_dirty_qubit_left_flipped_on_some_input_fails():
    t, n, inp, out, dirty, ops = _dirty_entry()
    r = arithmetic.check_entry(_text(t, n, inp, out, ops + [("CNOT", inp[2], dirty[1])], dirty), t)
    assert not r["passed"] and r["reason"] == f"dirty qubit {dirty[1]} changed"


def test_an_and_unc_valid_only_on_dirty_zero_fails():
    t, n, inp, out, dirty, ops = _dirty_entry()
    a0, a1, z, t1, t2 = inp[0], inp[1], dirty[0], n, n + 1
    bad = [("AND", a0, a1, t1), ("AND", z, a0, t2), ("CNOT", t2, t1), ("AND_UNC", a0, a1, t1),
           ("CNOT", t2, t1), ("AND_UNC", z, a0, t2)]
    # With the dirty register read as clean (z = 0), it would pass: t2 stays 0 and t1 is a0 AND a1.
    assert not isinstance(arithmetic.run_bits(n + 2, bad, inp), str)
    r = arithmetic.check_entry(_text(t, n + 2, inp, out, ops + bad, dirty), t)
    assert not r["passed"] and "AND_UNC target" in r["reason"]


def test_dirty_dependent_garbage_on_an_ancilla_fails():
    t, n, inp, out, dirty, ops = _dirty_entry()
    bad = [("AND", dirty[0], inp[0], n)]
    assert arithmetic.run_bits(n + 1, bad, inp)[n] == 0  # clean when z = 0
    r = arithmetic.check_entry(_text(t, n + 1, inp, out, ops + bad, dirty), t)
    assert not r["passed"] and r["reason"] == f"ancilla qubit {n} not returned to 0"


def test_an_output_that_depends_on_the_dirty_register_fails_in_the_domain_or_not():
    t, n, inp, out, dirty, ops = _dirty_entry()
    r = arithmetic.check_entry(_text(t, n, inp, out, ops + [("CNOT", dirty[2], out[0])], dirty), t)
    assert not r["passed"] and "depends on the dirty register (address 0, dirty value 4)" in r["reason"]
    # Only on address 13, outside the domain 0..10: the output there is free, but not to depend on z.
    anc = list(range(n - 3, n))
    do, undo = qb._ladder(inp, anc, 13)
    extra = do + [("AND", anc[-1], dirty[0], n), ("CNOT", n, out[1]), ("AND_UNC", anc[-1], dirty[0], n)] + undo
    r = arithmetic.check_entry(_text(t, n + 1, inp, out, ops + extra, dirty), t)
    assert not r["passed"] and "address 13, dirty value 1" in r["reason"]
    # Without the dirty control, the same garbage out of the domain is allowed, as on the other tasks.
    extra = do + [("CNOT", anc[-1], out[1])] + undo
    assert arithmetic.check_entry(_text(t, n, inp, out, ops + extra, dirty), t)["passed"]


def test_an_and_onto_a_dirty_qubit_fails():
    t, n, inp, out, dirty, ops = _dirty_entry()
    r = arithmetic.check_entry(_text(t, n, inp, out, [("AND", inp[0], inp[1], dirty[0])] + ops, dirty), t)
    assert not r["passed"] and "AND target" in r["reason"]


def test_a_bad_qrom_spec_is_refused():
    base = qb.task(RNG_TABLE, 4, 4, 0)["spec"]
    for change in ({"table": RNG_TABLE + [1] * 6}, {"domain_size": 12}, {"table": [16] + RNG_TABLE[1:]},
                   {"table": [True] + RNG_TABLE[1:]}, {"table_sha256": "0" * 64}, {"domain_size": 0, "table": []}):
        with pytest.raises(ValueError):
            arithmetic.targets({"spec": {**base, **change}})
    with pytest.raises(ValueError):
        arithmetic.targets({"spec": {**base, "tolerance": -1}})


def test_a_blob_pinned_table_is_read_without_pickle(tmp_path, monkeypatch):
    import blobs
    words = [v for v in RNG_TABLE]
    path = tmp_path / "t.npz"
    path.write_bytes(qrom_tables.npz_bytes(words))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(blobs, "load", lambda s, role=None: blobs._npz_arrays(path) if s == sha else 1 / 0)
    arithmetic._blob_table.cache_clear()
    spec = {**qb.task(RNG_TABLE, 4, 4, 0)["spec"], "table_sha256": sha}
    del spec["table"]
    assert arithmetic.qrom_table(spec) == tuple(words)
    arithmetic._blob_table.cache_clear()


# --- Caps ---------------------------------------------------------------------------------------------------------

def test_caps_refuse_a_task_that_would_blow_up_the_runner():
    for tid in ("arithmetic.rsqrt-16b", "arithmetic.rsqrt-10b", "arithmetic.arcsin-16b", "arithmetic.mod-mul-12b"):
        assert arithmetic.check_caps(verify.load_task(tid)[0]) is None
    ok = qb.task([0] * 256, 8, 4, 12, max_ops=100_000, max_qubits=8192)
    assert arithmetic.check_caps(ok) is None
    for bad, word in ((qb.task([0] * 256, 8, 4, 13), "address and dirty bits"),
                      ({**ok, "max_qubits": 8193}, "bytes"), ({**ok, "max_ops": 1 << 18}, "op-patterns")):
        assert word in arithmetic.check_caps(bad)
        r = arithmetic.check_entry(_text(bad, 30, range(8), range(8, 12), [], range(12, bad["spec"]["dirty_bits"] + 12)),
                                   bad)
        assert not r["passed"] and word in r["reason"]


# --- The duplicate check ------------------------------------------------------------------------------------------

def test_the_duplicate_check_reorders_version_2_ops_on_disjoint_qubits_and_keeps_its_header():
    t, n, inp, out, dirty, ops = _dirty_entry()
    a = _text(t, n, inp, out, ops, dirty).encode()
    i = next(i for i in range(len(ops) - 1) if set(ops[i][1:]).isdisjoint(ops[i + 1][1:]))
    swapped = ops[:i] + [ops[i + 1], ops[i]] + ops[i + 2:]
    b = _text(t, n, inp, out, swapped, dirty).encode()
    assert a != b and layout.canonical(a) == layout.canonical(b)
    assert layout.canonical(a).split(b"\n")[:7] == a.split(b"\n")[:7]
    assert layout.canonical(layout.canonical(a)) == layout.canonical(a)
    other = _text(t, n + 1, inp, out, ops, dirty[:2] + [n]).encode()  # another dirty register: another circuit
    assert layout.canonical(other) != layout.canonical(a)
    assert arithmetic.check_entry(layout.canonical(b).decode(), t)["passed"]


def test_version_2_reordering_never_turns_a_refused_file_into_an_accepted_one():
    t, n, inp, out, dirty, ops = _dirty_entry()
    data = _text(t, n, inp, out, ops[:40], dirty).encode()
    rng = random.Random(7)
    for _ in range(300):
        lines = data.split(b"\n")
        i = rng.randrange(3, len(lines) - 1)
        j = rng.randrange(len(lines[i]))
        lines[i] = lines[i][:j] + rng.choice([b"0", b"9", b" ", b"X", b"_", b"."]) + lines[i][j + 1:]
        bad = b"\n".join(lines)
        verdicts = []
        for text in (bad, layout.arithmetic_reordered(bad)):
            try:
                arithmetic.parse(text.decode())
                verdicts.append(True)
            except arithmetic.Refused:
                verdicts.append(False)
        assert verdicts[0] == verdicts[1], bad


def test_the_pre_commit_check_knows_version_2():
    import check_pre_commit
    t, n, inp, out, dirty, ops = _dirty_entry()
    text = _text(t, n, inp, out, ops, dirty)
    assert check_pre_commit.check_circuit_bytes(text.encode()) is None
    assert "canonical" in check_pre_commit.check_circuit_bytes(text.replace("dirty 8..10", "dirty 8 9 10").encode())


# --- Superpositions: dense state vectors, gate by gate --------------------------------------------------------------

_H = np.array([[1, 1], [1, -1]], dtype=complex) / np.sqrt(2)
_T = np.diag([1, np.exp(1j * np.pi / 4)])
_S = np.diag([1, 1j])


class Dense:
    """A state vector of n qubits (axis q is qubit q) run through the gates the arithmetic ops stand for: Gidney's
    4-T AND (arXiv:1709.06648, Fig. 3, exact only on a clean target) and the measured uncompute with its CZ fix-up."""

    def __init__(self, psi, rng):
        self.psi, self.rng = psi, rng

    def one(self, g, q):
        self.psi = np.moveaxis(np.tensordot(g, np.moveaxis(self.psi, q, 0), 1), 0, q)

    def cx(self, c, t):
        idx = [slice(None)] * self.psi.ndim
        idx[c] = 1
        sub = self.psi[tuple(idx)]
        self.psi[tuple(idx)] = np.flip(sub, axis=t if t < c else t - 1)

    def cz(self, a, b):
        idx = [slice(None)] * self.psi.ndim
        idx[a], idx[b] = 1, 1
        self.psi[tuple(idx)] *= -1

    def op(self, op):
        g, *q = op
        if g == "X":
            self.psi = np.flip(self.psi, axis=q[0]).copy()
        elif g == "CNOT":
            self.cx(*q)
        elif g == "AND":
            a, b, t = q
            for step in (("1", _H, t), ("1", _T, t), ("c", a, t), ("c", b, t), ("c", t, a), ("c", t, b),
                         ("1", _T.conj().T, a), ("1", _T.conj().T, b), ("1", _T, t), ("c", t, a), ("c", t, b),
                         ("1", _H, t), ("1", _S, t)):
                (self.one if step[0] == "1" else self.cx)(step[1], step[2])
        else:  # AND_UNC: measure t in the X basis, CZ(a, b) on outcome 1, reset t
            a, b, t = q
            self.one(_H, t)
            probs = [float(np.sum(np.abs(np.take(self.psi, m, axis=t)) ** 2)) for m in (0, 1)]
            self.probs.append(probs)
            m = self.rng.randrange(2)
            keep = np.zeros(2)
            keep[m] = 1
            shape = [1] * self.psi.ndim
            shape[t] = 2
            self.psi = self.psi * keep.reshape(shape) / np.sqrt(probs[m])
            if m:
                self.cz(a, b)
                self.psi = np.flip(self.psi, axis=t).copy()

    def run(self, ops):
        self.probs = []
        for op in ops:
            self.op(op)
        return self.psi


def _random_circuit(rng, k, w, d, n_anc):
    """C, a copy of values into the output (plain CNOTs or the dirty toggle), then C undone with AND_UNC.

    C's ANDs take fresh ancillas as targets, so the check holds every AND clean; their controls are address, dirty
    or earlier ancilla qubits, so the undo's AND_UNC run on the dirty = 1 patterns too."""
    addr, out = list(range(k)), list(range(k, k + w))
    dirty = list(range(k + w, k + w + d))
    anc = list(range(k + w + d, k + w + d + n_anc))
    fresh, live, c = list(anc), list(addr) + list(dirty), []
    for _ in range(rng.randrange(2, 10)):
        r = rng.random()
        if r < 0.45 and fresh:
            a, b = rng.sample(live, 2)
            t = fresh.pop(0)
            c.append(("AND", a, b, t))
            live.append(t)
        elif r < 0.8:
            src, dst = rng.sample(live, 2)
            c.append(("CNOT", src, dst))
        else:
            c.append(("X", rng.choice(live)))
    values = [q for q in live if q not in dirty]
    copy = []
    for o in out:
        for _ in range(rng.randrange(0, 3)):
            v = rng.choice(values)
            if rng.random() < 0.5:
                z = rng.choice(dirty)
                if z != v:
                    copy += [("CNOT", z, o), ("CNOT", v, z), ("CNOT", z, o), ("CNOT", v, z)]
                    continue
            copy.append(("CNOT", v, o))
    undo = [("AND_UNC", *op[1:]) if op[0] == "AND" else op for op in reversed(c)]
    return k + w + d + n_anc, addr, out, dirty, c + copy + undo


def _table_of(n, inp, out, dirty, ops, k):
    """The words the circuit writes on the dirty = 0 patterns."""
    b = arithmetic.run_bits(n, ops, inp + dirty)
    return [sum(((b[q] >> x) & 1) << j for j, q in enumerate(out)) for x in range(1 << k)]


def _dense_check(n, inp, out, dirty, ops, table, rng):
    """Run a random superposition of address, dirty register and an outside qubit E entangled with it through the
    gates; compare with |x>|z>|e>|table[x]>|0>. Returns (max amplitude error, AND_UNC outcome probabilities)."""
    k, d = len(inp), len(dirty)
    nn = n + 1  # qubit n is E
    c = np.array([complex(rng.gauss(0, 1), rng.gauss(0, 1)) for _ in range(1 << (k + d + 1))])
    c /= np.linalg.norm(c)
    psi, ideal = np.zeros([2] * nn, complex), np.zeros([2] * nn, complex)
    for idx, amp in enumerate(c):
        x, z, e = idx & ((1 << k) - 1), (idx >> k) & ((1 << d) - 1), idx >> (k + d)
        bits = [0] * nn
        for i, q in enumerate(inp):
            bits[q] = (x >> i) & 1
        for i, q in enumerate(dirty):
            bits[q] = (z >> i) & 1
        bits[n] = e
        psi[tuple(bits)] = amp
        for j, q in enumerate(out):
            bits[q] = (table[x] >> j) & 1
        ideal[tuple(bits)] = amp
    got = Dense(psi, rng)
    final = got.run(ops)
    return float(np.max(np.abs(final - ideal))), got.probs


def test_the_gidney_and_is_exact_on_a_clean_target_only():
    for a in (0, 1):
        for b in (0, 1):
            for t in (0, 1):
                psi = np.zeros([2, 2, 2], complex)
                psi[a, b, t] = 1
                out = Dense(psi, random.Random(0)).run([("AND", 0, 1, 2)])
                want = np.zeros([2, 2, 2], complex)
                want[a, b, t ^ (a & b)] = 1
                assert np.allclose(out, want) == (t == 0)


def test_accepted_dirty_circuits_are_exact_on_superposed_and_entangled_dirty_states():
    """The proof in verify/arithmetic.py, tested: every circuit the check accepts maps a random superposition of
    address and dirty values, with the dirty register entangled with an outside qubit, to the ideal state, gate by
    gate, whatever the AND_UNC outcomes; each outcome has probability 1/2."""
    rng = random.Random(661)
    accepted = dirty_controlled = 0
    for trial in range(400):
        k, w, d = rng.choice([(2, 2, 2), (2, 1, 3), (3, 2, 1), (2, 2, 1)])
        n, inp, out, dirty, ops = _random_circuit(rng, k, w, d, rng.randrange(2, 4))
        table = _table_of(n, inp, out, dirty, ops, k)
        t = qb.task(table, k, w, d)
        r = arithmetic.check_entry(_text(t, n, inp, out, ops, dirty), t)
        if not r["passed"]:
            assert "depends on the dirty register" in r["reason"], r["reason"]
            continue
        accepted += 1
        dirty_controlled += any(op[0] == "AND_UNC" and set(op[1:3]) & set(dirty) for op in ops)
        for _ in range(2):
            err, probs = _dense_check(n, inp, out, dirty, ops, table, rng)
            assert err < 1e-9, (trial, ops)
            assert all(abs(p - 0.5) < 1e-9 for pr in probs for p in pr), probs
    assert accepted >= 60 and dirty_controlled >= 20, (accepted, dirty_controlled)


def test_a_circuit_refused_for_its_dirty_uncompute_is_wrong_on_superpositions():
    """The AND_UNC that holds only when z = 0: on a dirty register in superposition the gates do not give the map the
    check would have claimed with the dirty register read as clean."""
    k, w, d = 2, 1, 1
    a0, a1, o, z, t1, t2 = 0, 1, 2, 3, 4, 5
    ops = [("AND", a0, a1, t1), ("AND", z, a0, t2), ("CNOT", t2, t1), ("CNOT", t1, o), ("AND_UNC", a0, a1, t1),
           ("CNOT", t2, t1), ("AND_UNC", z, a0, t2)]
    t = qb.task([0, 0, 0, 1], k, w, d)
    assert not arithmetic.check_entry(_text(t, 6, [a0, a1], [o], ops, [z]), t)["passed"]
    rng = random.Random(1)
    errs = [_dense_check(6, [a0, a1], [o], [z], ops, [0, 0, 0, 1], rng)[0] for _ in range(4)]
    assert max(errs) > 0.05


# --- The table generator ------------------------------------------------------------------------------------------

def test_quantization_is_sign_magnitude_with_ties_to_even():
    assert qrom_tables.quantize([1.0, -1.0, 0.5, -0.0], 4) == [7, 15, 4, 0]  # 0.5 * 7 = 3.5 goes to 4
    assert qrom_tables.quantize([7.0, 0.5, 1.5, 2.5, -3.5, -0.25], 4) == [7, 0, 2, 2, 8 | 4, 0]  # -0.25: no sign


def test_the_generator_reproduces_the_pinned_femoco_table():
    import blobs
    try:
        words = qrom_tables.one_body_table(16)
    except blobs.BlobError as e:  # offline, with the FeMoco file not cached
        pytest.skip(str(e))
    assert len(words) == 54 * 55 // 2 and all(0 <= v < 1 << 16 for v in words)
    data = qrom_tables.npz_bytes(words)
    assert hashlib.sha256(data).hexdigest() == qrom_tables.TABLES["femoco-one-body-w16"]["sha256"]
    assert qrom_tables.npz_bytes(words) == data


def test_a_femoco_prefix_checks_through_the_dirty_register():
    import blobs
    try:
        words = qrom_tables.one_body_table(16)[:64]
    except blobs.BlobError as e:
        pytest.skip(str(e))
    t, n, inp, out, dirty, ops = _dirty_entry(words, 6, 16, 4)
    r = arithmetic.check_entry(_text(t, n, inp, out, ops, dirty), t)
    assert r["passed"], r["reason"]


# --- Tooling ------------------------------------------------------------------------------------------------------

def test_synth_new_writes_a_dirty_qrom_entry(tmp_path, monkeypatch, capsys):
    """`synth.py new --arithmetic` on a qrom task with a dirty register, a test task that is never on the board."""
    import json
    sys.path.insert(0, str(ROOT / "cli"))
    import synth

    base, _ = verify.load_task("arithmetic.mod-mul-12b")
    t, n, inp, out, dirty, ops = _dirty_entry()
    task = {**base, **{k: v for k, v in t.items() if k != "spec"}, "spec": t["spec"], "target_qubits": 8}
    real = verify.load_task
    monkeypatch.setattr(verify, "load_task", lambda tid: (task, "0" * 64) if tid == task["id"] else real(tid))
    suite = verify.load_suite()
    suite = {**suite, "tasks": [*suite["tasks"], {k: v for k, v in task.items() if k != "spec"}]}
    monkeypatch.setattr(verify, "load_suite", lambda *a, **kw: suite)
    (tmp_path / "submissions").mkdir()
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    src = tmp_path / "q.json"
    src.write_text(json.dumps({"qubits": n, "input": inp, "output": out, "dirty": dirty, "ops": [list(o) for o in ops]}))
    argv = ["new", task["id"], "qrom-entry", "--arithmetic", str(src), "--author", "someone", "--method", "toggle",
            "--training-regime", "general", "--tag", "qrom-lookup"]
    assert synth.main(argv) == 0
    d = tmp_path / "submissions" / "qrom-entry"
    assert (d / "circuit.txt").read_text() == _text(task, n, inp, out, ops, dirty)
    r = verify.verify_submission_dir(d)
    assert r["passed"], r["reason"]
    assert r["arithmetic"]["dirty_bits"] == 3 and r["resources"]["ancillas"] == 3
