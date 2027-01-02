"""Verifier for the arithmetic track.

Ranks reversible circuits over {X, CNOT, AND, AND_UNC} that compute a
fixed-point function, a modular arithmetic map or a table lookup (QROM) of a
basis-state input into a clean output register, with every ancilla returned
to 0 on every input.

Gate set:
  X q          NOT on qubit q
  CNOT c t     t ^= c
  AND a b t    t = a AND b; target t must be 0 on every input (Gidney 4-T AND)
  AND_UNC a b t  target t must equal a AND b on every input; t becomes 0

Because X and CNOT permute basis states, AND on a clean target produces
|a, b, ab> with no phase, and AND_UNC on a target holding f = ab produces
no phase (measurement outcome m cancels (-1)^(m f) (-1)^(m ab)), verifying
every basis input with bit-parallel Python integers is exact on superpositions.

Dirty registers. A task may pin `dirty_bits` = d > 0: the circuit then declares
a dirty register of d qubits (format `synthesis-arithmetic 2`, a `dirty` line
after `output`; a file without one stays `synthesis-arithmetic 1`, unchanged).
Dirty qubits are borrowed: they start in an arbitrary state, possibly
entangled with qubits outside the circuit, and must be given back unchanged.
The check runs the d dirty qubits as d more input bits, so it simulates all
M = 2^(k + d) basis patterns (x, z) of address and dirty value at once, with
the output register and every clean ancilla at 0, and requires on every one:
every AND target 0 and every AND_UNC target equal to its AND (dirty z = 1
patterns included), the input and dirty qubits back to x and z, every clean
ancilla back to 0, and each output bit independent of z (on every address, in
the domain or not), equal to the task's value on the domain.

Why that is exact on any state. Write s for the basis state of the circuit's
qubits, with output and ancillas 0 at the start. By induction over the ops,
on every such s the state before each op is one basis state s_i(s), a function
of s: X and CNOT permute basis states; AND, whose target is 0 on s_i(s) for
every s, maps it to the basis state with the target set to a AND b, with no
phase (Gidney's circuit is exact on a clean target); AND_UNC measures the
target in the X basis, with outcome m, and applies CZ^m to a, b. Its target
equals a AND b on s_i(s) for every s, so on any superposition sum_s c_s
|s_i(s)> the measurement gives each m with probability 1/2 whatever the c_s,
and the phase (-1)^(m (a AND b)) it leaves is undone by CZ^m on every term, so
the map is the same linear map for both outcomes. The circuit is then the
linear map V|x>|z>|0>|0> = |x>|z>|g(x)>|0>, for every address x and every
dirty value z, with g independent of z by the check. The z range over a basis
of the dirty register, so by linearity, for any state of the address, the
dirty register and any outside system E,

  V (sum_{x,z} c_{x,z} |x>|z>|e_{x,z}>_E) |0>|0> = sum_{x,z} c_{x,z} |x>|z>|e_{x,z}>_E |g(x)>|0>,

which is what borrowing asks: the dirty register and E come back as they
were, entangled or not, and g(x) is the table word on the domain. A g that
depended on z would entangle the output with the borrowed state, so the check
refuses it on every address; a dirty qubit restored on basis patterns alone
would not be enough without it. AND_UNC must hold on the z = 1 patterns too,
as those branches are present whenever the dirty state is. Each pattern is one
bit of a 2^(k + d)-bit Python integer per qubit, so no state is stored and the
check is exhaustive: tests/test_arithmetic_qrom.py runs random small circuits
on dense state vectors, with Gidney's AND and the measured uncompute gate by
gate and a dirty register entangled with an outside qubit, against the map above.

Scaling. Memory is one 2^(k + d)-bit integer per touched qubit, at most
max_qubits * 2^(k + d) / 8 bytes, and time is linear in the op count times
2^(k + d) / 64 machine words. `check_caps` refuses a task beyond
MAX_PATTERN_BITS of address and dirty bits, MAX_BITSET_BYTES of bitsets or
MAX_PATTERN_OPS of op-patterns, so no task can make the runner hold or do more.

QROM tasks (`function: "qrom"`): input_bits address bits, output_bits word
bits, a table of domain_size words (addresses 0..domain_size - 1), given
inline as `table` or as the SHA-256 of a pinned .npz (`table_sha256`, suite/
blobs.json, array `table`, read by verify/blobs.py without pickle), and an
integer `tolerance` in output units (0 for an exact lookup).

Zero external dependencies: exact integer bounds for rsqrt and mod_mul, and
50-digit pure-stdlib Decimal series for arcsin(e^(-z/2)). A blob-pinned table
is read with numpy.
"""

import decimal
import functools
import math
import re

MAGIC = "synthesis-arithmetic 1"
DIRTY_MAGIC = "synthesis-arithmetic 2"  # the same file with a `dirty` register line after `output`
MAGICS = (MAGIC, DIRTY_MAGIC)
KIND = "arithmetic"
TRACK = "arithmetic"

ARITY = {"X": 1, "CNOT": 2, "AND": 3, "AND_UNC": 3}

# The verifier's own caps on a task (`check_caps`), whatever its file says: address plus dirty bits, the bitsets held
# (max_qubits bitsets of 2^(k + d) bits) and the op-patterns simulated (max_ops times 2^(k + d)). The four tasks of
# 2026 sit at 16 bits, 64 MiB and about 2^36.
MAX_PATTERN_BITS = 20
MAX_BITSET_BYTES = 1 << 30
MAX_PATTERN_OPS = 1 << 37

_TASK_RE = re.compile(r"^task ([a-z0-9][a-z0-9._-]*)$")
_QUBITS_RE = re.compile(r"^qubits ([1-9][0-9]*)$")
_INDEX_RE = re.compile(r"^(?:0|[1-9][0-9]*)$")
_RANGE_RE = re.compile(r"^(0|[1-9][0-9]*)\.\.(0|[1-9][0-9]*)$")


class Refused(ValueError):
    """Raised when an arithmetic entry is malformed or exceeds structural rules."""


def _parse_qubits_spec(label, line):
    if not line.startswith(f"{label} "):
        raise Refused(f"expected '{label} <lo>..<hi>' or qubit list, got {line!r}")
    rest = line[len(label) + 1:].strip()
    m = _RANGE_RE.fullmatch(rest)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        if hi < lo:
            raise Refused(f"{label}: empty range {lo}..{hi}")
        return list(range(lo, hi + 1))
    parts = rest.split()
    if not parts or not all(_INDEX_RE.fullmatch(p) for p in parts):
        raise Refused(f"{label}: invalid qubit list {rest!r}")
    qs = [int(p) for p in parts]
    if len(set(qs)) != len(qs):
        raise Refused(f"{label}: duplicate qubit")
    return qs


def _fmt(qs):
    """A register as the canonical text writes it: lo..hi for consecutive qubits, else the indices one space apart."""
    qs = [int(q) for q in qs]
    if qs == list(range(qs[0], qs[-1] + 1)):
        return f"{qs[0]}..{qs[-1]}"
    return " ".join(str(q) for q in qs)


def format_circuit(task_id, n_qubits, inp, out, ops, dirty=()):
    """Serialize an arithmetic circuit into canonical text: synthesis-arithmetic 1, or 2 with a dirty register."""
    dirty = list(dirty)
    lines = [
        DIRTY_MAGIC if dirty else MAGIC,
        f"task {task_id}",
        f"qubits {n_qubits}",
        f"input {_fmt(list(inp))}",
        f"output {_fmt(list(out))}",
        *([f"dirty {_fmt(dirty)}"] if dirty else []),
        "ops",
    ]
    for op in ops:
        lines.append(" ".join(str(x) for x in op))
    return "\n".join(lines) + "\n"


def parse(text):
    """Parse and structurally validate a synthesis-arithmetic 1 or 2 circuit string.

    Only the canonical spelling is accepted (`format_circuit`'s): every index in
    the form 0|[1-9][0-9]*, single spaces, a register as lo..hi when its qubits
    are consecutive, and one newline ending every line. So one circuit has one
    file, and the duplicate check, which compares files, sees a re-spelled copy.
    Version 2 has one more header line, `dirty <register>`, after `output`; a
    dirty register is never empty, so a circuit without one is always version 1.
    """
    if not text.endswith("\n"):
        raise Refused("the file must end with a newline")
    lines = text[:-1].split("\n")
    regs = ["input", "output"] + (["dirty"] if lines[0] == DIRTY_MAGIC else [])
    header = 4 + len(regs)
    if len(lines) < header:
        raise Refused(f"arithmetic entry needs at least {header} lines (header + ops)")
    if lines[0] not in MAGICS:
        raise Refused(f"line 1: expected {MAGIC!r}")
    mt = _TASK_RE.fullmatch(lines[1])
    if not mt:
        raise Refused("line 2: expected 'task <task id>'")
    mq = _QUBITS_RE.fullmatch(lines[2])
    if not mq:
        raise Refused("line 3: expected 'qubits <count>'")
    n_qubits = int(mq.group(1))
    qs_of = {label: _parse_qubits_spec(label, lines[3 + i]) for i, label in enumerate(regs)}
    inp, out, dirty = qs_of["input"], qs_of["output"], qs_of.get("dirty", [])
    if set(inp) & set(out):
        raise Refused("input and output registers overlap")
    if set(dirty) & (set(inp) | set(out)):
        raise Refused("the dirty register overlaps the input or output")
    if any(q < 0 or q >= n_qubits for q in inp + out + dirty):
        raise Refused("input, output or dirty qubit out of range" if dirty else "input or output qubit out of range")
    for i, label in enumerate(regs):
        if lines[3 + i] != f"{label} {_fmt(qs_of[label])}":
            raise Refused(f"{label}: write it as {label} {_fmt(qs_of[label])!r}, the canonical form")
    if lines[header - 1] != "ops":
        raise Refused(f"line {header}: expected 'ops'")
    ops = []
    for lineno, line in enumerate(lines[header:], start=header + 1):
        if not line:
            raise Refused(f"line {lineno}: unexpected blank line")
        parts = line.split(" ")
        gate = parts[0]
        arity = ARITY.get(gate)
        if arity is None or len(parts) != arity + 1:
            raise Refused(f"line {lineno}: malformed op {line!r}")
        if not all(_INDEX_RE.fullmatch(p) for p in parts[1:]):
            raise Refused(f"line {lineno}: qubit index must be a canonical non-negative integer in {line!r}")
        qs = tuple(int(p) for p in parts[1:])
        if any(q < 0 or q >= n_qubits for q in qs):
            raise Refused(f"line {lineno}: qubit out of range [0, {n_qubits})")
        if len(set(qs)) != len(qs):
            raise Refused(f"line {lineno}: repeated qubit in {line!r}")
        ops.append((gate, *qs))
    return {
        "kind": KIND,
        "task_id": mt.group(1),
        "n_qubits": n_qubits,
        "input": inp,
        "output": out,
        "dirty": dirty,
        "ops": ops,
        "text": text,
    }


def _decimal_pi(dps=60):
    """Machin's formula for pi using stdlib Decimal, rounded to the caller's context."""
    return +_machin_pi(dps)


@functools.lru_cache(maxsize=None)
def _machin_pi(dps):
    """pi to dps + 10 digits by Machin's formula; computed once per dps, as the series takes about a second."""
    def _arctan(x):
        x2 = x * x
        term = x
        total = term
        k = 1
        while term:
            term = -term * x2
            add = term / (2 * k + 1)
            if add == 0:
                break
            total += add
            k += 1
        return total

    with decimal.localcontext() as ctx:
        ctx.prec = dps + 10
        one = decimal.Decimal(1)
        pi = 4 * (4 * _arctan(one / 5) - _arctan(one / 239))
    return pi


def _decimal_asin(u, pi_half, eps=None):
    """asin(u) for u in [0, 1] using power series near 0 and identity near 1.

    Without `eps` the series runs until its term underflows to 0, which takes
    some 10^5 to 10^6 terms; with it, until the term is under `eps`.
    """
    one = decimal.Decimal(1)
    if u == 0:
        return decimal.Decimal(0)
    if u == 1:
        return pi_half
    # For u > 1/sqrt(2), use asin(u) = pi/2 - asin(sqrt(1 - u^2)) for fast convergence. The argument then is under
    # 1/sqrt(2), so it recurses once. (A cut at 0.7 recursed without end for u in (0.7, sqrt(0.51)), where
    # sqrt(1 - u^2) is over 0.7 too; the bounds of the four tasks never call it there.)
    if u * u > decimal.Decimal("0.5"):
        return pi_half - _decimal_asin((one - u * u).sqrt(), pi_half, eps)
    u2 = u * u
    term = u
    total = term
    k = 0
    while True:
        k += 1
        term = term * u2 * (2 * k - 1) * (2 * k - 1) / ((2 * k) * (2 * k + 1))
        if term == 0 or (eps is not None and term < eps):
            break
        total += term
    return total


@functools.lru_cache(maxsize=None)
def _rsqrt_bounds(k, wout, shift_bits, tol):
    """Exact integer bounds for |Y - 2^(wout + shift_bits) / sqrt(X)| <= tol on 2^(k-2) < X < 2^k."""
    size = 1 << k
    num2 = 1 << (2 * (wout + shift_bits))
    lo = [0] * size
    hi = [0] * size
    domain = [False] * size
    low_x = 1 << (k - 2)
    for x in range(low_x + 1, size):
        domain[x] = True
        # Exact floor(sqrt(num2 / x)) = isqrt(num2 // x)
        q = num2 // x
        r = num2 % x
        root = math.isqrt(q)
        exact_int = (root * root == q and r == 0)
        if exact_int:
            lo[x] = root - tol
            hi[x] = root + tol
        else:
            # root < 2^S / sqrt(x) < root + 1
            lo[x] = (root + 1) - tol
            hi[x] = root + tol
    return tuple(lo), tuple(hi), tuple(domain)


@functools.lru_cache(maxsize=None)
def _arcsin_bounds(k, wout, tol):
    """Exact bounds for |Y - 2^(wout+1)/pi * arcsin(e^(-X/2^13))| <= tol on 0 <= X < 2^k.

    Uses float64 for speed (~0.05 s for 2^16 inputs) and falls back to 50-digit
    stdlib Decimal whenever a value lies within 1e-8 of an integer boundary.
    """
    size = 1 << k
    lo = [0] * size
    hi = [0] * size
    domain = [True] * size
    fscale = float(1 << (wout + 1)) / math.pi
    scale = decimal.Decimal(1 << (wout + 1))
    denom_x = decimal.Decimal(1 << 13)
    pi = None
    pi_half = None
    factor = None
    for x in range(size):
        if x == 0:
            exact0 = 1 << wout
            lo[0] = exact0 - tol
            hi[0] = exact0 + tol
            continue
        vf = fscale * math.asin(math.exp(-x / 8192.0))
        if abs(vf - round(vf)) < 1e-8:
            with decimal.localcontext() as ctx:
                ctx.prec = 50
                if pi is None:
                    pi = _decimal_pi(50)
                    pi_half = pi / 2
                    factor = scale / pi
                u = (-decimal.Decimal(x) / denom_x).exp()
                val = factor * _decimal_asin(u, pi_half)
                lo[x] = math.ceil(val - tol)
                hi[x] = math.floor(val + tol)
        else:
            lo[x] = math.ceil(vf - tol)
            hi[x] = math.floor(vf + tol)
    return tuple(lo), tuple(hi), tuple(domain)


@functools.lru_cache(maxsize=None)
def _mod_mul_bounds(k, a, N):
    """Exact bounds for Y = (a * X) mod N on 0 <= X < N."""
    size = 1 << k
    lo = [0] * size
    hi = [0] * size
    domain = [False] * size
    for x in range(N):
        domain[x] = True
        v = (a * x) % N
        lo[x] = v
        hi[x] = v
    return tuple(lo), tuple(hi), tuple(domain)


@functools.lru_cache(maxsize=None)
def _blob_table(sha256):
    """The `table` array of a pinned .npz (suite/blobs.json), as a tuple of Python ints."""
    import blobs  # only here: the pins and numpy are needed by a blob-pinned table alone

    arrays = blobs.load(sha256, role="task-data")
    if set(arrays) != {"table"}:
        raise ValueError(f"table blob {sha256} must hold exactly one array, 'table', not {sorted(arrays)}")
    a = arrays["table"]
    if a.ndim != 1 or a.dtype.kind not in "iu":
        raise ValueError(f"table blob {sha256}: 'table' must be a 1-D integer array, not {a.dtype} {a.shape}")
    return tuple(int(v) for v in a.tolist())


def qrom_table(spec):
    """The words of a qrom task, one per address of its domain 0..domain_size - 1, checked against the spec."""
    k, w, n = spec["input_bits"], spec["output_bits"], spec["domain_size"]
    if ("table" in spec) == ("table_sha256" in spec):
        raise ValueError("a qrom spec gives exactly one of 'table' (inline) and 'table_sha256' (a pinned blob)")
    table = _blob_table(spec["table_sha256"]) if "table_sha256" in spec else tuple(spec["table"])
    if not (isinstance(n, int) and 1 <= n <= 1 << k) or len(table) != n:
        raise ValueError(f"a qrom table has domain_size words, 1 <= domain_size <= 2^input_bits; got {len(table)} "
                         f"words for domain_size {n!r}")
    if any(type(v) is not int or not 0 <= v < 1 << w for v in table):
        raise ValueError(f"every qrom word is an integer in [0, 2^{w})")
    return table


def _qrom_bounds(spec):
    """Bounds for |Y - table[X]| <= tolerance on the addresses 0 <= X < domain_size."""
    table, tol, size = qrom_table(spec), spec["tolerance"], 1 << spec["input_bits"]
    if type(tol) is not int or tol < 0:
        raise ValueError(f"a qrom tolerance is a non-negative integer in output units, not {tol!r}")
    lo, hi = [0] * size, [0] * size
    for x, v in enumerate(table):
        lo[x], hi[x] = v - tol, v + tol
    return tuple(lo), tuple(hi), tuple(x < len(table) for x in range(size))


# Inputs whose float64 error is within this of the largest are recomputed in 50-digit Decimal. float64 puts each
# error within about 1e-9 of the true one (the arcsin's slope near z = 0 is the worst case), so the true worst input
# is always among them, and the maximum, taken over the Decimal values, is the same on every platform.
_WORST_MARGIN = 1e-6


def _exact_value(spec, x, pi):
    """The task's real function at input x, as a 50-digit Decimal, in output units (the units of its tolerance)."""
    fn = spec["function"]
    D = decimal.Decimal
    if fn == "rsqrt":
        return (D(1 << (2 * (spec["output_bits"] + spec["shift_bits"]))) / D(x)).sqrt()
    if fn == "arcsin":
        if x == 0:
            return D(1 << spec["output_bits"])
        u = (-D(x) / D(1 << 13)).exp()
        # The terms fall below 10^-70, under a 50-digit ulp of any asin here (e^(-x/2^13) >= e^(-8) for x < 2^16).
        return D(1 << (spec["output_bits"] + 1)) / pi * _decimal_asin(u, pi / 2, D(10) ** -70)
    raise ValueError(f"no real-valued function {fn!r}")


def _float_value(spec, x):
    """The task's real function at input x in float64, for the screen of measured_error."""
    if spec["function"] == "rsqrt":
        return math.sqrt(float(1 << (2 * (spec["output_bits"] + spec["shift_bits"]))) / x)
    if x == 0:
        return float(1 << spec["output_bits"])
    return float(1 << (spec["output_bits"] + 1)) / math.pi * math.asin(math.exp(-x / 8192.0))


def measured_error(task, outputs):
    """The worst |y(x) - f(x)| over the domain, in the units of the task's tolerance, and an input attaining it.

    `outputs` is {x: y} for every input x of the domain. f is the task's function
    before rounding: 2^(w + shift) / sqrt(x) for rsqrt, 2^(w + 1) / pi * arcsin(e^(-x / 2^13))
    for arcsin, (a * x) mod N for mod_mul and table[x] for qrom, whose errors are exact integers.
    The real-valued ones are screened in float64 and the inputs near the
    largest recomputed in 50-digit Decimal (`_WORST_MARGIN`), so the figure is
    the true maximum rounded once to float64. Returns (error as a float, x), or
    (0.0, None) for an empty domain.
    """
    spec = task["spec"]
    if not outputs:
        return 0.0, None
    if spec["function"] == "mod_mul":
        a, n = spec["multiplier"], spec["modulus"]
        err, x = max((abs(y - (a * x) % n), -x) for x, y in outputs.items())
        return float(err), -x
    if spec["function"] == "qrom":
        table = qrom_table(spec)
        err, x = max((abs(y - table[x]), -x) for x, y in outputs.items())
        return float(err), -x
    screen = {x: abs(y - _float_value(spec, x)) for x, y in outputs.items()}
    top = max(screen.values())
    with decimal.localcontext() as ctx:
        ctx.prec = 50
        pi = _decimal_pi(50) if spec["function"] == "arcsin" else None
        err, x = max((abs(decimal.Decimal(outputs[x]) - _exact_value(spec, x, pi)), -x)
                     for x, e in screen.items() if e >= top - _WORST_MARGIN)
    return float(err), -x


def targets(task):
    """Return (lo, hi, domain) tuples for an arithmetic task."""
    spec = task["spec"]
    fn = spec["function"]
    k = spec["input_bits"]
    if fn == "rsqrt":
        return _rsqrt_bounds(k, spec["output_bits"], spec["shift_bits"], spec["tolerance"])
    if fn == "arcsin":
        return _arcsin_bounds(k, spec["output_bits"], spec["tolerance"])
    if fn == "mod_mul":
        return _mod_mul_bounds(k, spec["multiplier"], spec["modulus"])
    if fn == "qrom":
        return _qrom_bounds(spec)
    raise ValueError(f"unknown arithmetic function: {fn!r}")


def index_bits(k):
    """Bit i of the input, over all 2^k inputs, as one 2^k-bit integer per bit (LSB first)."""
    size, out = 1 << k, []
    for i in range(k):
        h = 1 << i
        pat, width = ((1 << h) - 1) << h, 2 * h
        while width < size:
            pat |= pat << width
            width *= 2
        out.append(pat)
    return out


def run_bits(n_qubits, ops, inp):
    """Simulate all 2^k patterns of the k qubits `inp` (the input, then any dirty qubits) in parallel, every other
    qubit starting at 0. Returns qubit bitsets or an error string."""
    k = len(inp)
    full_mask = (1 << (1 << k)) - 1
    b = [0] * n_qubits
    for idx_val, q in zip(index_bits(k), inp):
        b[q] = idx_val
    for i, op in enumerate(ops):
        gate = op[0]
        if gate == "X":
            q = op[1]
            b[q] = (~b[q]) & full_mask
        elif gate == "CNOT":
            c, t = op[1], op[2]
            b[t] ^= b[c]
        elif gate == "AND":
            a, bq, t = op[1], op[2], op[3]
            if b[t]:
                return f"op {i}: AND target {t} is not clean on every input"
            b[t] = b[a] & b[bq]
        else:  # AND_UNC
            a, bq, t = op[1], op[2], op[3]
            if b[t] != (b[a] & b[bq]):
                return f"op {i}: AND_UNC target {t} does not equal qubit {a} AND qubit {bq} on every input"
            b[t] = 0
    return b


def figures(n_qubits, ops, k, w, d=0):
    """Return (and_count, and_depth, ancillas).

    An AND places its three qubits one layer past the latest of them; a CNOT or
    AND_UNC brings its qubits to the latest of theirs. X is free. Ancillas are
    the clean qubits beyond the k input, w output and d dirty (borrowed) ones.
    """
    layer = [0] * n_qubits
    ands = 0
    for op in ops:
        gate = op[0]
        if gate == "X":
            continue
        qs = op[1:]
        at = max(layer[q] for q in qs)
        if gate == "AND":
            ands += 1
            at += 1
        for q in qs:
            layer[q] = at
    return ands, (max(layer) if layer else 0), n_qubits - k - w - d


def check_caps(task):
    """None if the task is within the verifier's own caps (MAX_PATTERN_BITS, MAX_BITSET_BYTES, MAX_PATTERN_OPS),
    else the reason. The check simulates 2^(k + d) patterns: at most max_qubits bitsets of that many bits, and
    max_ops ops on each."""
    spec = task["spec"]
    bits = spec["input_bits"] + spec.get("dirty_bits", 0)
    if bits > MAX_PATTERN_BITS:
        return f"task has {bits} address and dirty bits, over the verifier's cap of {MAX_PATTERN_BITS}"
    if task["max_qubits"] << bits > 8 * MAX_BITSET_BYTES:
        return f"task's max_qubits x 2^{bits} patterns is over the verifier's cap of {MAX_BITSET_BYTES} bytes"
    if task["max_ops"] << bits > MAX_PATTERN_OPS:
        return f"task's max_ops x 2^{bits} patterns is over the verifier's cap of {MAX_PATTERN_OPS} op-patterns"
    return None


def _dirty_dependence(b, out, k, d):
    """None if every output bitset is the same for every dirty value, else (qubit, address, dirty value) of the first
    pattern where one differs. Pattern p holds address p mod 2^k and dirty value p >> k."""
    size = 1 << k
    block = (1 << size) - 1
    for q in out:
        rep = b[q] & block
        for i in range(d):
            rep |= rep << (size << i)
        diff = b[q] ^ rep
        if diff:
            p = (diff & -diff).bit_length() - 1
            return q, p & (size - 1), p >> k
    return None


def check_entry(text, task):
    """Verify a synthesis-arithmetic 1 or 2 entry against `task`. Returns a receipt dict payload."""
    try:
        parsed = parse(text)
    except Refused as e:
        return {"passed": False, "reason": str(e)}

    spec = task["spec"]
    k = spec["input_bits"]
    w = spec["output_bits"]
    d = spec.get("dirty_bits", 0)
    max_ops = task["max_ops"]
    max_qubits = task["max_qubits"]
    over = check_caps(task)
    if over:
        return {"passed": False, "reason": over}

    if parsed["task_id"] != task["id"]:
        return {"passed": False, "reason": f"task_id mismatch: got {parsed['task_id']!r}, want {task['id']!r}"}
    if parsed["n_qubits"] > max_qubits:
        return {"passed": False, "reason": f"qubits {parsed['n_qubits']} exceeds max_qubits {max_qubits}"}
    if len(parsed["ops"]) > max_ops:
        return {"passed": False, "reason": f"ops {len(parsed['ops'])} exceeds max_ops {max_ops}"}
    if len(parsed["input"]) != k:
        return {"passed": False, "reason": f"input width {len(parsed['input'])} != {k}"}
    if len(parsed["output"]) != w:
        return {"passed": False, "reason": f"output width {len(parsed['output'])} != {w}"}
    if len(parsed["dirty"]) != d:
        return {"passed": False, "reason": f"dirty register width {len(parsed['dirty'])} != {d}: this task takes "
                + (f"{DIRTY_MAGIC!r} with a dirty register of {d} qubits" if d else f"{MAGIC!r}, with no dirty register")}

    n_qubits = parsed["n_qubits"]
    inp = parsed["input"]
    out = parsed["output"]
    dirty = parsed["dirty"]
    ops = parsed["ops"]

    and_count, and_depth, ancillas = figures(n_qubits, ops, k, w, d)
    resources = {
        "and_count": and_count,
        "and_depth": and_depth,
        "ancillas": ancillas,
    }

    # The dirty qubits are simulated as input bits k..k+d-1: pattern p has address p mod 2^k and dirty value p >> k.
    b = run_bits(n_qubits, ops, inp + dirty)
    if isinstance(b, str):
        return {"passed": False, "reason": b, "resources": resources}

    expected_inp = index_bits(k + d)
    for i, (idx_val, q) in enumerate(zip(expected_inp, inp + dirty)):
        if b[q] != idx_val:
            return {"passed": False, "reason": f"{'input' if i < k else 'dirty'} qubit {q} changed",
                    "resources": resources}

    io_set = set(inp) | set(out) | set(dirty)
    for q in range(n_qubits):
        if q not in io_set and b[q] != 0:
            return {"passed": False, "reason": f"ancilla qubit {q} not returned to 0", "resources": resources}

    if d:
        dep = _dirty_dependence(b, out, k, d)
        if dep:
            return {"passed": False, "reason": f"output qubit {dep[0]} depends on the dirty register (address "
                    f"{dep[1]}, dirty value {dep[2]}), so it would entangle the output with the borrowed state",
                    "resources": resources}

    lo, hi, domain = targets(task)
    size = 1 << k
    outputs = {}
    for x in range(size):
        if not domain[x]:
            continue
        y = 0
        for bit_pos, q in enumerate(out):
            if (b[q] >> x) & 1:
                y |= 1 << bit_pos
        outputs[x] = y
        if not (lo[x] <= y <= hi[x]):
            return {
                "passed": False,
                "reason": f"wrong output on input {x}: got {y}, accepted [{lo[x]}, {hi[x]}]",
                "resources": resources,
            }

    achieved, worst = measured_error(task, outputs)
    return {
        "passed": True,
        "reason": "verified exhaustively on all inputs" + (" and dirty values" if d else ""),
        "resources": resources,
        "error": {
            "achieved_error": achieved,
            "worst_input": worst,
            "tolerance": spec.get("tolerance", 0),
            "domain_size": sum(domain),
            "checked_inputs": size << d,
            "certified": True,
        },
        "arithmetic": {
            "function": spec["function"],
            "input_bits": k,
            "output_bits": w,
            **({"dirty_bits": d} if d else {}),
            "op_count": len(ops),
            "qubits": n_qubits,
        },
    }
