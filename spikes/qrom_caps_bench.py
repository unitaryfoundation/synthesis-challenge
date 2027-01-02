"""Reference QROM circuits for verify/arithmetic.py's "qrom" check, and a timing of that check (issue 661).

Two builders, both plain and far from optimal; they exist to exercise the check, not to rank:

- `lookup_clean`: for each address x of the domain, an AND ladder over the address bits (with X on the 0 bits)
  into k - 1 clean ancillas, a CNOT from its top into every output bit that table[x] sets, and the ladder undone
  with AND_UNC. (k - 1) ANDs per word.
- `lookup_dirty`: the same, but the first min(d, w) word bits go through the dirty register by the toggle trick:
  out ^= D; D ^= T(x); out ^= D; D ^= T(x). The output gets T(x) whatever D held, and D comes back. Twice the ANDs.

`bench` times `arithmetic.check_entry` on them for the FeMoco one-body table of suite/generate/qrom_tables.py, cut
to its first 2^k words for k < 11, at several dirty sizes, and on long CNOT/X circuits at k + d = 16, 18 and 20, for
the time per op at the verifier's cap. It prints one JSON object.

    python spikes/qrom_caps_bench.py [OUT.json]
"""

import json
import pathlib
import resource
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "suite" / "generate"))

import arithmetic  # noqa: E402


def _ladder(addr, anc, x):
    """Ops that set anc[-1] to [address == x] with X flips and ANDs, and the ops that undo them."""
    k = len(addr)
    flips = [("X", addr[i]) for i in range(k) if not (x >> i) & 1]
    ands = [("AND", addr[0], addr[1], anc[0])] + [("AND", anc[i - 1], addr[i + 1], anc[i]) for i in range(1, k - 1)]
    undo = [("AND_UNC", *op[1:]) for op in reversed(ands)]
    return flips + ands, undo + flips


def _lookup_xor(addr, anc, table, targets):
    """target[j] ^= bit j of table[x] on address x, for the j with targets[j] set."""
    ops = []
    for x, word in enumerate(table):
        bits = [t for j, t in enumerate(targets) if t is not None and (word >> j) & 1]
        if not bits:
            continue
        do, undo = _ladder(addr, anc, x)
        ops += do + [("CNOT", anc[-1], t) for t in bits] + undo
    return ops


def lookup_clean(table, k, w):
    """(n_qubits, input, output, ops) of the clean lookup. Qubits: address, output, then k - 1 ancillas."""
    addr, out = list(range(k)), list(range(k, k + w))
    anc = list(range(k + w, k + w + k - 1))
    return k + w + k - 1, addr, out, _lookup_xor(addr, anc, table, out)


def lookup_dirty(table, k, w, d):
    """(n_qubits, input, output, dirty, ops) of the lookup through the dirty register (toggle trick)."""
    addr, out = list(range(k)), list(range(k, k + w))
    dirty = list(range(k + w, k + w + d))
    anc = list(range(k + w + d, k + w + d + k - 1))
    m = min(d, w)
    via = [dirty[j] if j < m else None for j in range(w)]
    direct = [None if j < m else out[j] for j in range(w)]
    copy = [("CNOT", dirty[j], out[j]) for j in range(m)]
    ops = copy + _lookup_xor(addr, anc, table, via) + copy + _lookup_xor(addr, anc, table, via)
    ops += _lookup_xor(addr, anc, table, direct)
    return k + w + d + k - 1, addr, out, dirty, ops


def task(table, k, w, d, *, max_ops=10 ** 6, max_qubits=1024, tolerance=0):
    """A test task of function qrom (never on the board)."""
    return {"id": f"arithmetic.qrom-test-{k}a{d}d", "track": "arithmetic", "max_ops": max_ops, "max_qubits": max_qubits,
            "spec": {"function": "qrom", "input_bits": k, "output_bits": w, "dirty_bits": d,
                     "domain_size": len(table), "table": list(table), "tolerance": tolerance}}


def _timed(text, t):
    t0 = time.perf_counter()
    r = arithmetic.check_entry(text, t)
    return r, time.perf_counter() - t0


def bench():
    import qrom_tables

    full = qrom_tables.one_body_table(qrom_tables.TABLES["femoco-one-body-w16"]["word_bits"])
    w = 16
    rows = []
    for k in (8, 10, 11):
        table = full[: min(len(full), 1 << k)]
        for d in (0, 4, 8, 20 - k):
            if k + d > arithmetic.MAX_PATTERN_BITS or (rows and (k, d) in [(r["k"], r["d"]) for r in rows]):
                continue
            if d:
                n, inp, out, dirty, ops = lookup_dirty(table, k, w, d)
            else:
                (n, inp, out, ops), dirty = lookup_clean(table, k, w), []
            t = task(table, k, w, d)
            text = arithmetic.format_circuit(t["id"], n, inp, out, ops, dirty)
            r, secs = _timed(text, t)
            assert r["passed"], r["reason"]
            rows.append({"k": k, "d": d, "words": len(table), "ops": len(ops), "qubits": n,
                         "and_count": r["resources"]["and_count"], "seconds": round(secs, 3),
                         "us_per_op": round(1e6 * secs / len(ops), 3)})
            print(json.dumps(rows[-1]), file=sys.stderr, flush=True)
    per_op = []
    for bits in (16, 18, 20):
        k, d, n_ops = 8, bits - 8, 200_000
        # A long circuit of CNOTs and X on the address, dirty and output registers that ends where it began.
        half = [("CNOT", i % k, k + 16 + (i % d)) if i % 3 else ("X", k + (i % 16)) for i in range(n_ops // 2)]
        ops = half + half[::-1]
        t = task([0] * (1 << k), k, 16, d, max_ops=n_ops)
        text = arithmetic.format_circuit(t["id"], k + 16 + d, list(range(k)), list(range(k, k + 16)), ops,
                                         list(range(k + 16, k + 16 + d)))
        r, secs = _timed(text, t)
        assert r["passed"], r["reason"]
        per_op.append({"bits": bits, "ops": n_ops, "seconds": round(secs, 3), "us_per_op": round(1e6 * secs / n_ops, 3)})
        print(json.dumps(per_op[-1]), file=sys.stderr, flush=True)
    return {"lookups": rows, "per_op": per_op,
            "max_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
            "python": sys.version.split()[0]}


if __name__ == "__main__":
    result = bench()
    text = json.dumps(result, indent=1)
    print(text)
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[1]).write_text(text + "\n")
