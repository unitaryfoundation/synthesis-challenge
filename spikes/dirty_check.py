"""Exact check of a lookup with a borrowed (dirty) register and measured erasure, for the pilot of issue 471.

`verify/arithmetic.py` checks a dirty register by running each dirty bit as one more input bit, so its cost grows as
2^(k + d) and it caps k + d at 20. A published dirty-qubit lookup at 101,475 words of 32 bits borrows about 2,000
qubits. This checker instead keeps each dirty bit as a symbol z_0, ..., z_{d-1}. It also accepts the measured erasure
of `spikes/erasure.py`. It is research code for one pilot, not the verifier.

The ops, with the qubits named by index:

  X q, CNOT c t, AND a b t, AND_UNC a b t    as in verify/arithmetic.py
  Z a, CZ a b                                 a phase on the current values
  MX q                                        measure q in the X basis and reset it to 0; outcomes are numbered 0, 1, ...
  Z_IF a outcomes, CZ_IF a b outcomes         Z or CZ if the parity of the named outcomes is 1 (bit i names outcome i)

What is tracked. On the basis state |x>|z>|0> (address x, dirty value z, every other qubit 0), every qubit holds a
Boolean function of (x, z); no value ever depends on an outcome, as no op is conditioned on one except a phase. Such a
function has one algebraic normal form in z,

  f(x, z) = XOR over sets S of c_S(x) * prod_{i in S} z_i,

with each coefficient c_S a function of x alone. It is stored as {S: c_S}, S a bit mask over the dirty bits and c_S
one 2^k-bit integer over the addresses. The form is unique, so two values are equal exactly when their dicts are, and
a value is independent of z exactly when it has no S but the empty one. XOR adds the forms; AND multiplies them, with
z_i z_i = z_i (masks OR). On the lookups here the dirty values stay affine, one term per dirty bit they carry.

Phases. Measuring a qubit that holds f gives either outcome with probability 1/2 and leaves (-1)^(m f) on branch m.
A Z_IF or CZ_IF adds (-1)^(parity g). The phase of branch m on |x>|z> is therefore (-1)^(P_0(x, z) + sum_i m_i P_i(x,
z)), where P_0 collects the plain Z and CZ, and P_i what outcome i touches. This is kept as one bit matrix per set S:
row x, bit i is the coefficient of z^S in P_i. AND and AND_UNC leave no phase: Gidney's AND is exact on a clean
target, and AND_UNC's measured uncompute cancels its phase exactly when the target equals a AND b on every (x, z).

The check. On every address x and every dirty value z:

- every AND target is 0, and every AND_UNC target equals its AND;
- the address and dirty qubits come back as x and z, every clean qubit comes back to 0, and no address or dirty qubit
  is measured;
- each output bit is independent of z, and equals the table on the domain;
- P_0 and every P_i are constant in (x, z).

Then every branch m acts as V_m |x>|z>|0> = s_m |x>|z>|g(x)>, with one sign s_m for all (x, z). That is the lookup on
every state of the address, the dirty register and any outside system the dirty register is entangled with, by the
argument in the docstring of verify/arithmetic.py. It is the same check that verify/arithmetic.py makes by
enumeration, with the phase conditions of spikes/erasure.py added. tests/test_dirty_check_spike.py compares the two
on small circuits, and checks both against a dense state vector on tiny ones.

Cost. One dict per qubit, and one entry per set S that its value holds. Memory and time scale with the number of
(qubit, S) entries times 2^k / 8 bytes, not with 2^d.
"""

import numpy as np


def index_bits(k):
    """Bit i of the address over all 2^k addresses, as one 2^k-bit integer per bit (LSB first, as verify/arithmetic.py)."""
    size, out = 1 << k, []
    for i in range(k):
        h = 1 << i
        pat, width = ((1 << h) - 1) << h, 2 * h
        while width < size:
            pat |= pat << width
            width *= 2
        out.append(pat)
    return out


def _mul(a, b):
    """The product of two forms {S: c_S}."""
    if len(a) == 1 and len(b) == 1:
        (ma, ca), = a.items()
        (mb, cb), = b.items()
        c = ca & cb
        return {ma | mb: c} if c else {}
    out = {}
    for ma, ca in a.items():
        for mb, cb in b.items():
            c = ca & cb
            if c:
                m = ma | mb
                v = out.get(m, 0) ^ c
                if v:
                    out[m] = v
                else:
                    del out[m]
    return out


def _add_into(t, a):
    """t ^= a, in place."""
    for m, c in a.items():
        v = t.get(m, 0) ^ c
        if v:
            t[m] = v
        else:
            del t[m]


def _support(v, size):
    if v & (v - 1) == 0:
        return np.array([v.bit_length() - 1])
    raw = np.frombuffer(v.to_bytes(size // 8 if size >= 8 else 1, "little"), dtype=np.uint8)
    return np.flatnonzero(np.unpackbits(raw, bitorder="little", count=size))


def check(n, ops, inp, dirty, out, table):
    """None if the circuit is the lookup of `table`, else the reason.

    `inp` is the address register (LSB first), `dirty` the borrowed register (qubit dirty[i] holds z_i), `out` the
    output register (LSB first), and `table` the words on addresses 0 .. len(table) - 1. Every other qubit is clean.
    """
    k = len(inp)
    size = 1 << k
    full = (1 << size) - 1
    if len(table) > size:
        return "table longer than the address space"
    if len(set(inp) | set(dirty) | set(out)) != len(inp) + len(dirty) + len(out):
        return "registers overlap"
    vals = [{} for _ in range(n)]
    for q, v in zip(inp, index_bits(k)):
        vals[q] = {0: v}
    for i, q in enumerate(dirty):
        vals[q] = {1 << i: full}
    protected = set(inp) | set(dirty)
    n_out = sum(op[0] == "MX" for op in ops)
    width = max(1, (n_out + 7) // 8)
    phase = {}  # S -> (size, width) bit matrix: row x, bit i = coefficient of z^S in P_i
    p0 = {}
    seen = 0

    def touch(form, mask_bytes=None, bit=None):
        for m, c in form.items():
            mat = phase.get(m)
            if mat is None:
                mat = phase[m] = np.zeros((size, width), dtype=np.uint8)
            rows = _support(c, size)
            if mask_bytes is None:
                mat[rows, bit >> 3] ^= np.uint8(1 << (bit & 7))
            else:
                mat[rows] ^= mask_bytes

    for i, op in enumerate(ops):
        name = op[0]
        if name == "X":
            t = vals[op[1]]
            v = t.get(0, 0) ^ full
            if v:
                t[0] = v
            else:
                t.pop(0, None)
        elif name == "CNOT":
            if op[1] == op[2]:
                return f"op {i}: CNOT onto its own control"
            _add_into(vals[op[2]], vals[op[1]])
        elif name == "AND":
            a, b, t = op[1:]
            if len({a, b, t}) != 3:
                return f"op {i}: AND needs three distinct qubits"
            if vals[t]:
                return f"op {i}: AND target {t} is not clean on every address and dirty value"
            vals[t] = _mul(vals[a], vals[b])
        elif name == "AND_UNC":
            a, b, t = op[1:]
            if len({a, b, t}) != 3:
                return f"op {i}: AND_UNC needs three distinct qubits"
            if vals[t] != _mul(vals[a], vals[b]):
                return f"op {i}: AND_UNC target {t} is not qubit {a} AND qubit {b} on every address and dirty value"
            vals[t] = {}
        elif name == "Z":
            _add_into(p0, vals[op[1]])
        elif name == "CZ":
            _add_into(p0, _mul(vals[op[1]], vals[op[2]]))
        elif name == "MX":
            q = op[1]
            if q in protected:
                return f"op {i}: {'address' if q in inp else 'dirty'} qubit {q} is measured"
            touch(vals[q], bit=seen)
            vals[q] = {}
            seen += 1
        elif name in ("Z_IF", "CZ_IF"):
            outcomes = op[-1]
            if outcomes >> seen:
                return f"op {i}: uses an outcome before it is measured"
            if outcomes:
                v = vals[op[1]] if name == "Z_IF" else _mul(vals[op[1]], vals[op[2]])
                touch(v, mask_bytes=np.frombuffer(outcomes.to_bytes(width, "little"), dtype=np.uint8))
        else:
            return f"op {i}: {name} is not supported here"

    for q, v in zip(inp, index_bits(k)):
        if vals[q] != {0: v}:
            return f"address qubit {q} changed"
    for j, q in enumerate(dirty):
        if vals[q] != {1 << j: full}:
            return f"dirty qubit {q} changed"
    io = set(inp) | set(dirty) | set(out)
    for q in range(n):
        if q not in io and vals[q]:
            return f"clean qubit {q} not returned to 0"
    for q in out:
        if any(m for m in vals[q]):
            return f"output qubit {q} depends on the dirty register"
    dom = (1 << len(table)) - 1
    words = np.array([int(v) for v in table], dtype=np.uint64)
    for j, q in enumerate(out):
        bits = ((words >> np.uint64(j)) & np.uint64(1)).astype(np.uint8)
        want = int.from_bytes(np.packbits(bits, bitorder="little").tobytes(), "little")
        if vals[q].get(0, 0) & dom != want:
            return "wrong table entry"
    if any(m for m in p0) or p0.get(0, 0) not in (0, full):
        return "phase that depends on the address or the dirty value"
    for m, mat in phase.items():
        if m and mat.any():
            return "phase on some outcomes that depends on the dirty value"
        if not m and (mat != mat[0]).any():
            return "phase on some outcomes that depends on the address"
    return None


def figures(n, ops, k, w, d):
    """(ANDs, AND depth, clean ancillas). AND depth by the rule of spikes/lookup_pilot.py."""
    import lookup_pilot

    return sum(op[0] == "AND" for op in ops), lookup_pilot.and_depth(ops, n), n - k - w - d
