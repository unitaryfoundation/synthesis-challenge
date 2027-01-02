"""Dirty-qubit lookups for the pilot of issue 471, each checked exactly by `spikes/dirty_check.py`.

The pilot's criteria are in fieldnotes/2027-01-02-dirty-qubit-lookup-pilot.md. The circuits, over N words of b bits with
blocks of lambda = 2^s words (address x = q lambda + r, r the low s bits):

- `select_copy`: SelectCopy of Motlagh and Pocrnic (arXiv:2605.20334), with b (lambda - 1) dirty qubits. Load f(q, 0)
  into the output and f(q, r) ^ f(q, 0) into dirty register r (unary iteration over q); copy dirty register r into
  the output under a one-hot iteration over r; unload the dirty registers; copy again. The output gets f(q, r) and
  every dirty register comes back. Paper: 2N/lambda + 2b(lambda - 1) + 2 lambda - 6 Toffolis.
- `select_copy_flags`: the same, with the one-hot flags of r computed once (`erasure.unary`, uncomputed by AND_UNC)
  and kept across both copies, so the iteration over r is paid once. This pilot's own variant; it needs lambda more
  clean qubits.
- `select_swap_dirty`: the earlier dirty-qubit SelectSwap (Low, Kliuchnikov and Schaeffer, arXiv:1812.00954), with
  b lambda dirty qubits: swap register r to the front, copy, swap back, load, swap, copy, swap back, unload.
  2N/lambda + 4b(lambda - 1) Toffolis.
- `clean`: the measured-erasure lookup of Berry et al. (arXiv:1902.02134) from `spikes/erasure.py`, no dirty qubits.

Every builder returns (n, inp, out, dirty, ops): the address register LSB first, the output LSB first (bit i of the
word in out[i]), and the dirty register. A Toffoli onto a qubit that is not clean is AND into a clean temporary, a
CNOT, and AND_UNC: one AND.

    python spikes/dirty_lookup.py [small,big,defects,swap] [OUT.json]   # the pilot's measurements; spikes/dirty_lookup_results.json
"""

import json
import math
import pathlib
import resource
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dirty_check  # noqa: E402
import erasure  # noqa: E402
import oracles  # noqa: E402


def _word(data, x):
    return data[x] if x < len(data) else 0


def _toffoli(a, b, t, tmp):
    return [("AND", a, b, tmp), ("CNOT", tmp, t), ("AND_UNC", a, b, tmp)]


def _layout(k, w, s, n_dirty_regs):
    """Address (MSB first: hi then lo), output, dirty registers, and the first free qubit."""
    addr = list(range(k))
    out = list(range(k, k + w))
    regs = [list(range(k + w + r * w, k + w + (r + 1) * w)) for r in range(n_dirty_regs)]
    return addr[:k - s], addr[k - s:], addr, out, regs, k + w + n_dirty_regs * w


def _loads(data, B, out, regs, with_out):
    """Leaf of the iteration over q: f(q, 0) into the output (if with_out), f(q, r) ^ f(q, 0) into dirty register r."""
    def leaf(c, j):
        base = _word(data, j * B)
        ops = [("CNOT", c, out[i]) for i in range(len(out)) if with_out and base >> i & 1]
        for r in range(1, B):
            v = _word(data, j * B + r) ^ base
            ops += [("CNOT", c, regs[r - 1][i]) for i in range(len(out)) if v >> i & 1]
        return ops
    return leaf


def select_copy(data, k, w, s):
    """SelectCopy (Motlagh and Pocrnic), lambda = 2^s >= 4, with dirty registers 1 .. lambda - 1."""
    B = 1 << s
    hi, lo, addr, out, regs, base = _layout(k, w, s, B - 1)
    nb = math.ceil(len(data) / B)
    work = list(range(base, base + max(len(hi), len(lo)) - 1))
    tmp = base + len(work)
    n = tmp + 1

    def copy_leaf(c, r):
        return [] if r == 0 else [op for i in range(w) for op in _toffoli(c, regs[r - 1][i], out[i], tmp)]

    copy = oracles.unary_iteration(lo, work, B, copy_leaf)
    ops = (oracles.unary_iteration(hi, work, nb, _loads(data, B, out, regs, True)) + copy
           + oracles.unary_iteration(hi, work, nb, _loads(data, B, out, regs, False)) + copy)
    dirty = [q for reg in regs for q in reg]
    return n, addr[::-1], out, dirty, ops


def select_copy_flags(data, k, w, s):
    """SelectCopy with the one-hot flags of r kept in lambda clean qubits over both copies."""
    B = 1 << s
    hi, lo, addr, out, regs, base = _layout(k, w, s, B - 1)
    nb = math.ceil(len(data) / B)
    flags = list(range(base, base + B))
    work = list(range(base + B, base + B + len(hi) - 1))
    tmp = base + B + len(work)
    n = tmp + 1
    encode, decode = erasure.unary(lo, flags)  # flags[r] = [low bits of x == r]
    copy = [op for r in range(1, B) for i in range(w) for op in _toffoli(flags[r], regs[r - 1][i], out[i], tmp)]
    ops = (encode + oracles.unary_iteration(hi, work, nb, _loads(data, B, out, regs, True)) + copy
           + oracles.unary_iteration(hi, work, nb, _loads(data, B, out, regs, False)) + copy + decode)
    dirty = [q for reg in regs for q in reg]
    return n, addr[::-1], out, dirty, ops


def select_swap_dirty(data, k, w, s):
    """Dirty-qubit SelectSwap (Low, Kliuchnikov and Schaeffer) with lambda = 2^s dirty registers of w bits."""
    B = 1 << s
    hi, lo, addr, out, regs, base = _layout(k, w, s, B)
    nb = math.ceil(len(data) / B)
    work = list(range(base, base + len(hi) - 1))
    tmp = base + len(work)
    n = tmp + 1

    def swaps(levels):
        ops = []
        for lev in levels:
            half = B >> (lev + 1)
            for r in range(half):
                for p, q in zip(regs[r], regs[r + half]):
                    ops += [("CNOT", q, p), *_toffoli(lo[lev], p, q, tmp), ("CNOT", q, p)]
        return ops

    fwd, back = swaps(range(s)), swaps(reversed(range(s)))
    copy = [("CNOT", regs[0][i], out[i]) for i in range(w)]

    def leaf(c, j):
        return [("CNOT", c, regs[r][i]) for r in range(B) for i in range(w) if _word(data, j * B + r) >> i & 1]

    load = oracles.unary_iteration(hi, work, nb, leaf)
    ops = fwd + copy + back + load + fwd + copy + back + load
    dirty = [q for reg in regs for q in reg]
    return n, addr[::-1], out, dirty, ops


def clean(data, k, w, s, s_erase):
    """The measured-erasure lookup of spikes/erasure.py (Berry et al.), in this file's conventions."""
    n, ops = erasure.lookup(data, k, w, s, s_erase)
    return n, list(range(k))[::-1], [k + w - 1 - i for i in range(w)], [], ops


def formula_select_copy(N, b, lam):
    return 2 * math.ceil(N / lam) + 2 * b * (lam - 1) + 2 * lam - 6


def formula_select_swap(N, b, lam):
    return 2 * math.ceil(N / lam) + 4 * b * (lam - 1)


def measure(name, build, data, k, w, args, formula=None):
    t0 = time.perf_counter()
    n, inp, out, dirty, ops = build(data, k, w, *args)
    built = time.perf_counter() - t0
    t0 = time.perf_counter()
    verdict = dirty_check.check(n, ops, inp, dirty, out, data)
    secs = time.perf_counter() - t0
    ands, depth, anc = dirty_check.figures(n, ops, k, w, len(dirty))
    row = {"construction": name, "words": len(data), "word_bits": w, "address_bits": k, "params": list(args),
           "passed": verdict is None, "reason": verdict, "and_count": ands, "and_depth": depth,
           "clean_ancillas": anc, "dirty_bits": len(dirty), "ops": len(ops), "formula": formula,
           "build_seconds": round(built, 1), "check_seconds": round(secs, 1),
           "max_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)}
    print(json.dumps(row), flush=True)
    return row


def run(which):
    rows = []
    N, b = 101_475, 32
    big = [int(x) for x in np.random.default_rng(55).integers(0, 1 << b, N)]
    if "small" in which:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "suite" / "generate"))
        import qrom_tables
        fem = qrom_tables.one_body_table(16)
        syn = [int(x) for x in np.random.default_rng(471).integers(0, 1 << 16, len(fem))]
        for label, tab in (("femoco-one-body", fem), ("pseudorandom", syn)):
            for s in (2, 3, 4):
                rows.append(measure(f"select_copy/{label}", select_copy, tab, 11, 16, (s,),
                                    formula_select_copy(len(tab), 16, 1 << s)))
            rows.append(measure(f"select_swap_dirty/{label}", select_swap_dirty, tab, 11, 16, (3,),
                                formula_select_swap(len(tab), 16, 8)))
            rows.append(measure(f"clean/{label}", clean, tab, 11, 16, (3, 5)))
    if "big" in which:
        rows.append(measure("clean", clean, big, 17, b, (6, 8)))
        for s in (5, 6):
            rows.append(measure("select_copy", select_copy, big, 17, b, (s,), formula_select_copy(N, b, 1 << s)))
            rows.append(measure("select_copy_flags", select_copy_flags, big, 17, b, (s,)))
    if "defects" in which:
        # At full size, three single defects of SelectCopy (lambda = 64), each of which the check must refuse.
        n, inp, out, dirty, ops = select_copy(big, 17, b, 6)
        tof = [i for i, op in enumerate(ops) if op[0] == "AND" and op[2] in dirty]
        unload = next(i for i in range(len(ops) // 2, len(ops)) if ops[i][0] == "CNOT" and ops[i][2] in dirty)
        cases = {"last copy Toffoli deleted": ops[:tof[-1]] + ops[tof[-1] + 3:],
                 "one unload CNOT deleted": ops[:unload] + ops[unload + 1:],
                 "a Z on a dirty qubit appended": ops + [("Z", dirty[-1])]}
        for label, bad in cases.items():
            verdict = dirty_check.check(n, bad, inp, dirty, out, big)
            print(json.dumps({"defect": label, "refused": verdict is not None, "reason": verdict}), flush=True)
            rows.append({"defect": label, "refused": verdict is not None, "reason": verdict})
    if "swap" in which:
        rows.append(measure("select_swap_dirty", select_swap_dirty, big, 17, b, (5,), formula_select_swap(N, b, 32)))
    return rows


if __name__ == "__main__":
    which = sys.argv[1].split(",") if len(sys.argv) > 1 else ["small", "big", "defects", "swap"]
    result = run(which)
    if len(sys.argv) > 2:
        pathlib.Path(sys.argv[2]).write_text(json.dumps(result, indent=1) + "\n")
