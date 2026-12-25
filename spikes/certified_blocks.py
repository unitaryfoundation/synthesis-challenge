"""Certified local blocks: a product formula whose factors are Clifford+T circuits on disjoint small blocks.

    python spikes/certified_blocks.py soundness                      the certified error against the exact error, 6 to 10 qubits
    python spikes/certified_blocks.py reproduce <submission id>      a committed 100-qubit entry, read as one-term blocks
    python spikes/certified_blocks.py upgrade <submission id>        the same entry with its bonds and sites as blocks
    python spikes/certified_blocks.py tune <task id> <formula> [--construction blocks|plain] [--ancillas K]
                                           [--middle M ...] [--json PATH]

For fieldnotes/2026-12-25-certified-blocks-pilot.md (issue 279). Not trusted code: nothing under verify/ imports it.

An entry is r copies of one step, a step is a list of factors, and a factor is a list of placements of blocks.
A block has n system qubits, m local ancillas, a declared Hamiltonian (Pauli strings on its n qubits with real
coefficients) and a Clifford+T gate list on its n + m qubits, system qubits first. A placement maps the block's
system qubits to distinct qubits of the task and its ancillas to ancilla qubits, numbered from the task's width.
Factor k stands for e^{-i B_k}, with B_k the sum of the declared Hamiltonians of its placements, mapped. A
one-term block whose circuit is the Clifford frame of its string around one word is an entry of
verify/certified.py as it stands.

What is computed, and nothing else trusted:

1. structure(): every block and placement is well formed, and within a factor two placements share a system qubit
   only if every declared string of one commutes with every declared string of the other (for one-term blocks this
   is the rule of verify/certified.py; blocks whose terms do not commute must be disjoint). Placements may share
   ancillas; they then run one after the other.
2. The formula bound of verify/certified.py (formula_bound, its rounding allowance included) on the factors B_k.
   Its theorem needs each factor to be exactly e^{-i B_k}; it never needs the terms of B_k to commute.
3. For each distinct block, its error: the phase-invariant spectral distance of its clean-ancilla isometry from
   e^{-i H_b} tensor |0^m>, by verify.simulate_isometry and verify.phase_invariant_isometry_error, plus
   block_slack(), an allowance for the rounding of both that is generous but not proven.

The certified error is r (formula bound + the sum over placements of block error + slack). T-count is r times the
T gates of the placements. T-depth follows the layout of verify/certified.py with blocks for terms: within a
factor, in order, a placement goes one layer after the last one that shares a qubit (system or ancilla) with it,
and a layer costs the largest T-depth (verify.count_resources) of its blocks.
"""

import argparse
import json
import math
import pathlib
import resource
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "verify"), str(ROOT / "baselines")]
from verify import certified  # noqa: E402
import verify  # noqa: E402
import baselines as b  # noqa: E402

MAGIC = "synthesis-blocks 1"
MAX_BLOCK_QUBITS = 12  # system qubits and ancillas of one block
EXPANSION = b.CERTIFIED_EXPANSION
GATES_1Q = {"H", "S", "Sdg", "X", "Y", "Z", "T", "Tdg"}
GATES_2Q = {"CNOT", "CZ"}
_PAULI = {"I": np.eye(2), "X": np.array([[0, 1], [1, 0]]), "Y": np.array([[0, -1j], [1j, 0]]),
          "Z": np.diag([1.0, -1.0])}


class Block:
    """n system qubits, m ancillas, declared terms ((local Pauli string, coefficient), ...) and gates."""

    def __init__(self, n, m, terms, gates):
        self.n, self.m = n, m
        self.terms = tuple((p, float(c)) for p, c in terms)
        self.gates = tuple(tuple(g) for g in gates)
        self.key = (n, m, self.terms, self.gates)

    def __eq__(self, other):
        return isinstance(other, Block) and self.key == other.key

    def __hash__(self):
        return hash(self.key)


class Entry:
    """steps, order, and factors: lists of (block, system qubits, ancilla qubits)."""

    def __init__(self, steps, order, factors):
        self.steps, self.order, self.factors = steps, order, factors

    def placements(self):
        return [p for f in self.factors for p in f]


# --- checks ---

def structure(entry, task, max_ancillas):
    """Refuse what is malformed, before any work. Raises ValueError."""
    n = task["target_qubits"]
    if not 1 <= entry.steps <= certified.MAX_STEPS or not 1 <= entry.order <= certified.MAX_ORDER:
        raise ValueError("steps or order out of range")
    terms = sum(len(blk.terms) for blk, _, _ in entry.placements())
    if terms > task["max_terms"]:
        raise ValueError(f"{terms} declared terms exceed the task's cap of {task['max_terms']}")
    checked, ancillas = set(), set()
    for k, factor in enumerate(entry.factors, start=1):
        if not factor:
            raise ValueError(f"factor {k} is empty")
        at = {}
        for i, (blk, sys_q, anc_q) in enumerate(factor):
            if blk not in checked:
                block_structure(blk)
                checked.add(blk)
            if len(sys_q) != blk.n or len(anc_q) != blk.m:
                raise ValueError(f"factor {k}: a placement maps {len(sys_q)} + {len(anc_q)} qubits, the block has "
                                 f"{blk.n} + {blk.m}")
            if len(set(sys_q)) != len(sys_q) or len(set(anc_q)) != len(anc_q):
                raise ValueError(f"factor {k}: a placement maps two block qubits to one qubit")
            if any(not 0 <= q < n for q in sys_q):
                raise ValueError(f"factor {k}: a system qubit is not below {n}")
            if any(not n <= q < n + max_ancillas for q in anc_q):
                raise ValueError(f"factor {k}: an ancilla is not in [{n}, {n + max_ancillas})")
            mine = [masks(p, sys_q) for p, _ in blk.terms]
            for j in sorted({j for q in sys_q for j in at.get(q, ())}):
                theirs = [masks(p, factor[j][1]) for p, _ in factor[j][0].terms]
                if any(certified._anticommute(*s, *o) for s in mine for o in theirs):
                    shared = min(set(sys_q) & set(factor[j][1]))
                    raise ValueError(f"factor {k}: blocks {j + 1} and {i + 1} share system qubit {shared} and their "
                                     "declared Hamiltonians do not commute")
            for q in sys_q:
                at.setdefault(q, []).append(i)
            ancillas |= set(anc_q)
    return len(ancillas)


def block_structure(blk):
    if blk.n < 1 or blk.m < 0 or blk.n + blk.m > MAX_BLOCK_QUBITS:
        raise ValueError(f"a block has {blk.n} system qubits and {blk.m} ancillas; at most {MAX_BLOCK_QUBITS} in all")
    seen = set()
    for p, c in blk.terms:
        if len(p) != blk.n or set(p) - set("IXYZ") or set(p) == {"I"}:
            raise ValueError(f"a block declares {p!r}, not a Pauli string on its {blk.n} qubits other than identity")
        if p in seen:
            raise ValueError(f"a block declares {p} twice")
        if not math.isfinite(c) or c == 0.0:
            raise ValueError("a declared coefficient must be finite and nonzero")
        seen.add(p)
    if not blk.terms:
        raise ValueError("a block declares no term")
    width = blk.n + blk.m
    for g in blk.gates:
        ok = (len(g) == 2 and g[0] in GATES_1Q and 0 <= g[1] < width) or \
             (len(g) == 3 and g[0] in GATES_2Q and 0 <= g[1] < width and 0 <= g[2] < width and g[1] != g[2])
        if not ok:
            raise ValueError(f"a block has the gate {list(g)}, not one of the gate set on its {width} qubits")


def local_unitary(blk):
    """e^{-i H_b} on the block's system qubits, qubit 0 the most significant bit as in verify.simulate_isometry."""
    H = np.zeros((1 << blk.n, 1 << blk.n), dtype=complex)
    for p, c in blk.terms:
        M = np.ones((1, 1))
        for ch in p:
            M = np.kron(M, _PAULI[ch])
        H += c * M
    w, V = np.linalg.eigh(H)
    return (V * np.exp(-1j * w)) @ V.conj().T


def block_slack(blk):
    """An allowance for the rounding of the dense simulation and of e^{-i H_b}: generous, not proven."""
    return 1e-12 + 1e-14 * (len(blk.gates) + sum(abs(c) for _, c in blk.terms) + 1)


def block_error(blk):
    """(distance of the block's clean-ancilla isometry from e^{-i H_b} tensor |0^m>, up to a phase; its leakage)."""
    gates = [(g[0], tuple(g[1:])) for g in blk.gates]
    S, idx, _ = verify.simulate_isometry(blk.n + blk.m, blk.n, gates)
    U = local_unitary(blk)
    e = verify.phase_invariant_isometry_error(S, idx, U)
    # Any phase gives an upper bound. The verifier's search works on a Gram form that loses digits when the error is
    # near 1e-8, so the phase of the overlap's trace, with the norm taken directly, is tried as well.
    W = np.zeros_like(S)
    W[idx, :] = U
    phase = np.trace(U.conj().T @ S[idx, :])
    phase = phase / abs(phase) if abs(phase) > 0 else 1.0
    direct = float(np.linalg.norm(S - phase * W, ord=2))
    return min(e["achieved_error"], direct), e["ancilla_leakage"]


def masks(p, qubits):
    x = sum(1 << q for ch, q in zip(p, qubits) if ch in "XY")
    z = sum(1 << q for ch, q in zip(p, qubits) if ch in "ZY")
    return x, z


def factor_operators(entry):
    """B_k as {(x, z): coefficient}, from the declared Hamiltonians of the placements."""
    out = []
    for factor in entry.factors:
        B = {}
        for blk, sys_q, _ in factor:
            for p, c in blk.terms:
                k = masks(p, sys_q)
                B[k] = B.get(k, 0.0) + c
        out.append(B)
    return out


def certify(entry, task, max_ancillas=10 ** 6):
    """structure(), then the certified error and what it is made of, with the time each part took."""
    t0 = time.perf_counter()
    ancillas = structure(entry, task, max_ancillas)
    errors = {}
    for blk, _, _ in entry.placements():
        if blk not in errors:
            errors[blk] = block_error(blk)
    blocks = math.fsum(errors[blk][0] + block_slack(blk) for blk, _, _ in entry.placements())
    t1 = time.perf_counter()
    work = certified._Work(task["max_work"])
    scale = 1.0 / entry.steps  # as certify() in verify/certified.py, so that the bound is the same to the last bit
    H = {k: c * scale for k, c in certified.hamiltonian(task).items()}
    try:
        bound = certified.formula_bound(factor_operators(entry), H, entry.order, work,
                                        certified.hamiltonian_error(task, entry.steps))
    except OverflowError:
        bound = math.inf
    t2 = time.perf_counter()
    total = entry.steps * (bound + blocks)
    return {"formula_bound": entry.steps * bound, "block_error": entry.steps * blocks,
            "certified_error": total if math.isfinite(total) else math.inf, "work": work.done,
            "passed": total <= task["epsilon"], "ancillas": ancillas, "distinct_blocks": len(errors),
            "max_leakage": max(e[1] for e in errors.values()),
            "block_seconds": t1 - t0, "bound_seconds": t2 - t1,
            "dense_entries": sum((1 << (blk.n + blk.m)) * (1 << blk.n) for blk in errors)}


def resources(entry):
    t_step = depth_step = 0
    cache = {}
    for factor in entry.factors:
        last, layers = {}, []
        for blk, sys_q, anc_q in factor:
            if blk not in cache:
                gates = [(g[0], tuple(g[1:])) for g in blk.gates]
                r = verify.count_resources(blk.n + blk.m, blk.m, gates)
                cache[blk] = (r["t_count"], r["t_depth"])
            t, d = cache[blk]
            t_step += t
            qubits = [*sys_q, *anc_q]
            layer = 1 + max((last.get(q, -1) for q in qubits), default=-1)
            for q in qubits:
                last[q] = layer
            if layer == len(layers):
                layers.append(0)
            layers[layer] = max(layers[layer], d)
        depth_step += sum(layers)
    return {"t_count": entry.steps * t_step, "t_depth": entry.steps * depth_step,
            "placements": entry.steps * len(entry.placements())}


def check(entry, task, max_ancillas=10 ** 6):
    """(passed, reason, certificate or None)."""
    try:
        cert = certify(entry, task, max_ancillas)
    except certified.WorkCap as e:
        return False, str(e), None
    except ValueError as e:
        return False, str(e), None
    if not cert["passed"]:
        reason = f"certified error {cert['certified_error']:.3e} > epsilon {task['epsilon']}"
        if cert["max_leakage"] > 1e-2:
            reason += f"; a block leaves its ancilla dirty (leakage {cert['max_leakage']:.3f})"
        return False, reason, cert
    return True, "", cert


# --- a text form, to measure its size ---

def dumps(task_id, entry):
    index, lines = {}, [MAGIC, f"task {task_id}", f"steps {entry.steps}", f"order {entry.order}"]
    for blk, _, _ in entry.placements():
        if blk not in index:
            index[blk] = len(index)
            lines.append(f"block {blk.n} {blk.m}")
            lines += [f"term {p} {c!r}" for p, c in blk.terms]
            lines.append("gates " + " ".join(":".join(map(str, g)) for g in blk.gates))
    for factor in entry.factors:
        lines.append("factor")
        lines += [f"place {index[blk]} {','.join(map(str, s))} {','.join(map(str, a)) or '-'}" for blk, s, a in factor]
    return "\n".join(lines) + "\n"


def parse(text):
    lines = text[:-1].split("\n")
    if lines[0] != MAGIC:
        raise ValueError(f"expected {MAGIC!r}")
    steps, order = int(lines[2].split()[1]), int(lines[3].split()[1])
    blocks, factors, cur = [], [], None
    for line in lines[4:]:
        head, *rest = line.split(" ")
        if head == "block":
            cur = [int(rest[0]), int(rest[1]), [], []]
            blocks.append(cur)
        elif head == "term":
            cur[2].append((rest[0], float(rest[1])))
        elif head == "gates":
            cur[3] = [[tok.split(":")[0], *map(int, tok.split(":")[1:])] for tok in rest if tok]
        elif head == "factor":
            if isinstance(blocks[-1], list):
                blocks = [Block(*x) if isinstance(x, list) else x for x in blocks]
            factors.append([])
        elif head == "place":
            factors[-1].append((blocks[int(rest[0])], tuple(map(int, rest[1].split(","))),
                                () if rest[2] == "-" else tuple(map(int, rest[2].split(",")))))
        else:
            raise ValueError(f"unexpected line {line[:40]!r}")
    return Entry(steps, order, factors)


# --- blocks ---

def rz_of(synth, precision):
    def rz(angle, q):
        return [[g, q] for g in synth.synthesize_rz(angle, precision)] if precision is not None else []
    return rz


def term_block(p, c, synth, precision):
    """One term c P as a one-term block on its support: the string's Clifford frame around one word."""
    support = [q for q, ch in enumerate(p) if ch != "I"]
    local = "".join(p[q] for q in support)
    gates = [] if precision is None else b.pauli_gadget(local, 2.0 * c, synth, precision)
    return Block(len(local), 0, [(local, c)], gates), tuple(support)


def word_block(x, z, c, word):
    """A term of a verify/certified.py formula, with its own word, as a one-term block."""
    support = [q for q in range((x | z).bit_length()) if (x | z) >> q & 1]
    local = "".join({(1, 0): "X", (1, 1): "Y", (0, 1): "Z"}[(x >> q & 1, z >> q & 1)] for q in support)
    frame = [g for i, ch in enumerate(local) for g in b._basis_in(ch, i)]
    chain = [["CNOT", i, i + 1] for i in range(len(local) - 1)]
    core = [[verify.LETTER_GATE[ch], len(local) - 1] for ch in word]
    back = [g for i, ch in enumerate(local) for g in b._basis_out(ch, i)]
    return Block(len(local), 0, [(local, c)], frame + chain + core + chain[::-1] + back), tuple(support)


def and_phase(phi, rz):
    """diag(1, 1, 1, e^{i phi}) on qubits 0 and 1, up to a phase: their AND on ancilla 2, Rz(phi) there, and back."""
    both = b._logical_and(0, 1, 2)
    return both + rz(phi, 2) + b._inverse(both)


def heisenberg_bond_block(cs, synth, precision):
    """c (XX + YY + ZZ) on two qubits with one ancilla: one rotation instead of three (b._bond_layer)."""
    c = cs["XX"]
    if not (cs["XX"] == cs["YY"] == cs["ZZ"]):
        raise ValueError("a bond block needs XX, YY and ZZ with one coefficient")
    gates = [] if precision is None else b._bond_layer([("XX", c), ("YY", c), ("ZZ", c)], 1.0, rz_of(synth, precision), [2])
    return Block(2, 1, [("XX", c), ("YY", c), ("ZZ", c)], gates)


def hubbard_onsite_block(cs, synth, precision):
    """a (Z_up + Z_down) - a Z_up Z_down = -a + 4 a |11><11| (with a < 0 here): one rotation on the AND."""
    a, zz = cs["ZI"], cs["ZZ"]
    if not (cs["IZ"] == a and zz == -a):
        raise ValueError("an on-site block needs Z, Z and -ZZ with one size")
    gates = [] if precision is None else and_phase(-4.0 * zz, rz_of(synth, precision))
    return Block(2, 1, [("ZI", a), ("IZ", a), ("ZZ", zz)], gates)


def hubbard_hop_block(terms, synth, precision, ancilla):
    """The hops of both spins on one bond (four qubits): a CZ and two Givens frames leave four equal rotations,
    three of which become two on a full adder with one ancilla (b._hopping_layer, b._equal_rotations)."""
    m = 1 if ancilla else 0
    gates = [] if precision is None else b._hopping_layer(terms, 1.0, rz_of(synth, precision), [4] if ancilla else ())
    return Block(4, m, terms, gates)


def block_key(model, p):
    """The qubits of the block a term goes into: its bond, or for Hubbard its site or the bond of two sites."""
    support = [q for q, ch in enumerate(p) if ch != "I"]
    if model == "heisenberg_chain":
        return tuple(support) if len(support) == 2 else (support[0],)
    lo = 2 * (support[0] // 2)
    return (lo, lo + 1) if support[-1] <= lo + 1 else (lo, lo + 1, lo + 2, lo + 3)


def factor_blocks(model, terms, synth, precision, construction):
    """[(block, system qubits)] for one factor, given as [(global Pauli string, coefficient)]."""
    if construction == "plain":
        return [term_block(p, c, synth, precision) for p, c in terms]
    groups = {}
    for p, c in terms:
        key = block_key(model, p)
        groups.setdefault(key, {})["".join(p[q] for q in key)] = c
    out = []
    for key, cs in sorted(groups.items()):
        if model == "heisenberg_chain" and len(key) == 2:
            out.append((heisenberg_bond_block(cs, synth, precision), key))
        elif model == "hubbard_chain" and len(key) == 2:
            out.append((hubbard_onsite_block(cs, synth, precision), key))
        elif model == "hubbard_chain" and len(key) == 4:
            out.append((hubbard_hop_block(sorted(cs.items()), synth, precision, ancilla=True), key))
        else:  # a field term: one word
            (p, c), = cs.items()
            blk, local = term_block(p, c, synth, precision)
            out.append((blk, tuple(key[i] for i in local)))
    return out


def build(task, synth, *, order, grouping, middle, steps, precision, construction="blocks", ancillas=None):
    """The factors of b.certified_formula (same groups, middle group and formula), compiled as blocks.

    Each factor's blocks that need an ancilla take ancillas n, n + 1, ... in turn; with `ancillas` set, they cycle
    through that many, and blocks that share one run one after the other.
    """
    n = task["target_qubits"]
    groups = b.certified_groups(task, grouping, middle)
    factors = []
    for k, dt in b.suzuki_schedule(len(groups), task["t"] / steps, 1, order):
        placed, used = [], 0
        for blk, sys_q in factor_blocks(task["model"], [(p, c * dt) for p, c in groups[k]], synth, precision,
                                        construction):
            anc = tuple(n + (used + j) % (ancillas or 10 ** 9) for j in range(blk.m))
            used += blk.m
            placed.append((blk, sys_q, anc))
        factors.append(placed)
    return Entry(steps, EXPANSION, factors)


# --- tuning ---

def rows_for(task, order, grouping, middle, construction):
    unit = build(task, None, order=order, grouping=grouping, middle=middle, steps=1, precision=None,
                 construction=construction)
    H = certified.hamiltonian(task)
    t0 = time.perf_counter()
    work = certified._Work(task["max_work"])
    rows = certified.formula_rows(factor_operators(unit), H, EXPANSION, work)
    return rows, work.done, time.perf_counter() - t0


def bound_at(rows, steps):
    return math.fsum(c / (m + 1) / steps ** (m + 1) for m, c in enumerate(rows)) * (1.0 + certified.ROUNDING)


def block_sum(entry, cache):
    total = 0.0
    for blk, _, _ in entry.placements():
        if blk not in cache:
            cache[blk] = block_error(blk)[0] + block_slack(blk)
        total += cache[blk]
    return total


def words_per_step(entry):
    """Rotation words a step holds, counted from the circuits built with exact rotations as markers."""
    return sum(1 for blk, _, _ in entry.placements() for g in blk.gates if g[0] == "ROTATION")


class Marker:
    def synthesize_rz(self, theta, precision):
        return ("ROTATION",)


def tune(task, order, grouping, *, construction="blocks", ancillas=None, middles=None, log=print, rows_cache=None):
    """The cheapest (entry, recipe) by T-count, then T-depth, certified within 0.98 epsilon by the rows' bound."""
    synth, limit, candidates = b.GridSynth(), b.MAX_ERROR_OVER_EPSILON * task["epsilon"], []
    middles = range(len(b.certified_groups(task, grouping, 0))) if middles is None else middles
    for middle in middles:
        cached = (rows_cache or {}).get((str(order), middle))
        rows, work, seconds = cached if cached else rows_for(task, order, grouping, middle, construction)
        if rows_cache is not None:
            rows_cache[(str(order), middle)] = (rows, work, seconds)
        log(f"  middle={middle}: rows in {seconds:.0f} s, {work:,} units")
        words = words_per_step(build(task, Marker(), order=order, grouping=grouping, middle=middle, steps=1,
                                     precision=0.0, construction=construction))
        first = None
        for steps in range(1, 1000):
            room = limit / steps - bound_at(rows, steps)
            if room <= 0.05 * limit / steps:
                continue
            first = first or steps
            candidates.append((steps * words * (3.0 * math.log2(words / room) + 4.0), middle, steps, room, words))
            if steps >= first + 6:
                break
        log(f"  middle={middle}: fewest steps {first}, {words} words a step")
    best = None
    for _, middle, steps, room, words in sorted(candidates)[:3]:
        lo = math.log10(room / words)
        hi, found, cache = lo + 0.8, None, {}
        for i in range(6):
            mid = lo if i == 0 else 0.5 * (lo + hi)
            e = build(task, synth, order=order, grouping=grouping, middle=middle, steps=steps, precision=10.0 ** mid,
                      construction=construction, ancillas=ancillas)
            if block_sum(e, cache) <= room:
                lo, found = mid, (e, 10.0 ** mid)
            else:
                hi = mid
        if found is None:
            continue
        res = resources(found[0])
        log(f"  middle={middle} steps={steps}: precision {found[1]:.3e}, T={res['t_count']:,} D={res['t_depth']:,}")
        cost = (res["t_count"], res["t_depth"])
        if best is None or cost < best[0]:
            best = (cost, found[0], {"order": order, "grouping": grouping, "middle": middle, "steps": steps,
                                     "precision": found[1], "construction": construction, "ancillas": ancillas})
    return best and best[1:]


# --- small chains, for the soundness check ---

def heisenberg_task(n, t, seed=7, eps=1e-3):
    h = np.random.default_rng(seed).uniform(-1, 1, n)
    terms = [("I" * q + g + g + "I" * (n - q - 2), 1.0) for q in range(n - 1) for g in "XYZ"]
    terms += [("I" * q + "Z" + "I" * (n - q - 1), round(float(h[q]), 6)) for q in range(n)]
    return {"id": f"heisenberg-chain-{n}q", "model": "heisenberg_chain", "target_qubits": n, "t": t, "epsilon": eps,
            "terms": terms, "max_terms": 20000, "max_work": 10 ** 9, "controlled": False}


def hubbard_task(n, t, eps=1e-3):
    terms, sites = {}, n // 2
    for i in range(sites - 1):
        for spin in (0, 1):
            a, c = 2 * i + spin, 2 * i + spin + 2
            for op in "XY":
                s = ["I"] * n
                s[a] = s[c] = op
                s[a + 1] = "Z"
                terms["".join(s)] = -0.5
    for i in range(sites):
        for qs, c in (((2 * i,), -0.5), ((2 * i + 1,), -0.5), ((2 * i, 2 * i + 1), 0.5)):
            s = ["I"] * n
            for q in qs:
                s[q] = "Z"
            terms["".join(s)] = c
    return {"id": f"hubbard-chain-{n}q", "model": "hubbard_chain", "target_qubits": n, "t": t, "epsilon": eps,
            "terms": [("I" * n, sites * 0.5)] + list(terms.items()), "max_terms": 20000, "max_work": 10 ** 9,
            "controlled": False}


def assemble(entry, n):
    """The whole circuit, every step, factor and placement in order, on n system qubits and the ancillas."""
    gates, width = [], n
    for _ in range(entry.steps):
        for factor in entry.factors:
            for blk, sys_q, anc_q in factor:
                where = [*sys_q, *anc_q]
                width = max(width, 1 + max(where))
                gates += [(g[0], tuple(where[q] for q in g[1:])) for g in blk.gates]
    return width, gates


def exact_error(entry, task):
    """The clean-ancilla, phase-invariant distance of the whole circuit from e^{-iHt}, densely."""
    n = task["target_qubits"]
    width, gates = assemble(entry, n)
    S, idx, _ = verify.simulate_isometry(width, n, gates)
    H = np.zeros((1 << n, 1 << n), dtype=complex)
    for p, c in task["terms"]:
        M = np.ones((1, 1))
        for ch in p:
            M = np.kron(M, _PAULI[ch])
        H += c * M
    w, V = np.linalg.eigh(H)
    U = (V * np.exp(-1j * task["t"] * w)) @ V.conj().T
    return verify.phase_invariant_isometry_error(S, idx, U)["achieved_error"]


# (model, qubits, ancillas or None for one per block, step counts, precisions): the dense check of the whole circuit
# grows as 2^(qubits + ancillas) x 2^qubits, so the larger chains share fewer ancillas and try fewer cases.
SMALL = [("heisenberg", 6, None, (1, 2, 3), (1e-2, 1e-3, 1e-4)), ("heisenberg", 8, 2, (1, 2, 3), (1e-2, 1e-4)),
         ("heisenberg", 10, 1, (1, 2), (1e-2, 1e-4)),
         ("hubbard", 6, None, (1, 2, 3), (1e-2, 1e-3, 1e-4)), ("hubbard", 8, 2, (1, 2, 3), (1e-2, 1e-4)),
         ("hubbard", 10, 1, (1, 2), (1e-2, 1e-4))]


def soundness(log=print, cases=SMALL):
    rows = []
    synth = b.GridSynth()
    for model, n, anc, steps_list, precisions in cases:
        task = heisenberg_task(n, 0.4) if model == "heisenberg" else hubbard_task(n, 0.97)
        grouping = b.CERTIFIED_GROUPING[task["model"]]
        for order in (4, b.BM4):
            for steps in steps_list:
                for precision in precisions:
                    e = build(task, synth, order=order, grouping=grouping, middle=2, steps=steps, precision=precision,
                              ancillas=anc)
                    cert = certify(e, task)
                    exact = exact_error(e, task)
                    rows.append({"model": model, "n": n, "ancillas": cert["ancillas"], "order": str(order),
                                 "steps": steps, "precision": precision, "certified": cert["certified_error"],
                                 "formula_bound": cert["formula_bound"], "blocks": cert["block_error"],
                                 "exact": exact, "ratio": cert["certified_error"] / exact})
                    log(f"{model} {n}q +{cert['ancillas']} anc {order} r={steps} delta={precision:g}: certified "
                        f"{cert['certified_error']:.3e} (bound {cert['formula_bound']:.2e}, blocks "
                        f"{cert['block_error']:.2e}) exact {exact:.3e} ratio {rows[-1]['ratio']:.2f}", flush=True)
                    if cert["certified_error"] < exact:
                        log("  VIOLATION: the certified error is below the exact error", flush=True)
    return rows


# --- the committed entries ---

def from_formula(formula):
    """A verify/certified.py formula as an entry of one-term blocks with the same words."""
    return Entry(formula.steps, formula.order,
                 [[(*word_block(x, z, c, w), ()) for x, z, c, w in f] for f in formula.factors])


def upgrade(formula, model, synth, precision, n_qubits=100):
    """A verify/certified.py formula with each bond (Heisenberg) or site and bond (Hubbard) of a factor as one block,
    built at `precision`; a term that is left alone keeps its own word. The factors stay the same."""
    factors = []
    for f in formula.factors:
        groups = {}
        for x, z, c, w in f:
            p = "".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n_qubits))
            groups.setdefault(block_key(model, p), []).append((p, (x, z, c, w)))
        placed, used = [], 0
        for key, members in sorted(groups.items()):
            if len(key) > 1:
                (blk, sys_q), = factor_blocks(model, [(p, v[2]) for p, v in members], synth, precision, "blocks")
            else:
                (_, v), = members
                blk, sys_q = word_block(*v)
            placed.append((blk, sys_q, tuple(range(n_qubits + used, n_qubits + used + blk.m))))
            used += blk.m
        factors.append(placed)
    return Entry(formula.steps, formula.order, factors)


def reproduce(sid, log=print):
    sub = ROOT / "submissions" / sid
    parsed = certified.parse((sub / "circuit.txt").read_text(), sid)
    task, _ = verify.load_task(parsed["task_id"])
    formula = parsed["formula"]
    t0 = time.perf_counter()
    ref = certified.certify(formula, task)
    t_ref = time.perf_counter() - t0
    entry = from_formula(formula)
    cert = certify(entry, task)
    out = {"submission": sid, "verifier": ref, "verifier_seconds": t_ref, "spike": cert,
           "verifier_resources": certified.resources(formula, task["target_qubits"]), "spike_resources": resources(entry)}
    log(json.dumps(out, indent=1, default=str))
    return out


def upgraded(sid, log=print):
    """A committed entry with its bonds (and sites) as blocks at its own steps and precision, certified in full."""
    sub = ROOT / "submissions" / sid
    parsed = certified.parse((sub / "circuit.txt").read_text(), sid)
    task, _ = verify.load_task(parsed["task_id"])
    recipe = json.loads((sub / "submission.json").read_text()).get("recipe", {})
    # The entry's own rotation precision, or for an entry without a recipe the largest error of its words.
    precision = recipe.get("rotation_precision") or max(certified.word_error(w, c) for f in parsed["formula"].factors
                                                        for _, _, c, w in f)
    entry = upgrade(parsed["formula"], task["model"], b.GridSynth(), precision, task["target_qubits"])
    cert = certify(entry, task)
    out = {"submission": sid, "spike": cert, "resources": resources(entry), "bytes": len(dumps(task["id"], entry)),
           "committed_resources": certified.resources(parsed["formula"], task["target_qubits"]),
           "peak_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024}
    log(json.dumps(out, indent=1, default=str))
    return out


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["soundness", "reproduce", "upgrade", "tune"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--construction", default="blocks", choices=["blocks", "plain"])
    ap.add_argument("--ancillas", type=int, default=None)
    ap.add_argument("--middle", type=int, action="append")
    ap.add_argument("--json")
    ap.add_argument("--rows", help="a JSON file that keeps the bound's rows between runs")
    a = ap.parse_args(argv)
    if a.command == "soundness":
        rows = soundness(log=print)
        bad = [r for r in rows if r["certified"] < r["exact"]]
        print(f"{len(rows)} cases, {len(bad)} violations; certified / exact from "
              f"{min(r['ratio'] for r in rows):.2f} to {max(r['ratio'] for r in rows):.2f}")
        result = rows
    elif a.command == "reproduce":
        result = [reproduce(sid) for sid in a.args]
    elif a.command == "upgrade":
        result = [upgraded(sid) for sid in a.args]
    else:
        task_id, formula = a.args
        order = int(formula) if formula.isdigit() else formula
        task, _ = verify.load_task(task_id)
        grouping = b.CERTIFIED_GROUPING[task["model"]]
        print(f"{task_id}: {order}, {a.construction}, ancillas {a.ancillas}", flush=True)
        store = pathlib.Path(a.rows) if a.rows else None
        saved = json.loads(store.read_text()) if store and store.exists() else {}
        rows_cache = {tuple(json.loads(k)): v for k, v in saved.get(task_id, {}).items()}
        entry, recipe = tune(task, order, grouping, construction=a.construction, ancillas=a.ancillas,
                             middles=a.middle, log=lambda s: print(s, flush=True), rows_cache=rows_cache)
        if store:
            saved = json.loads(store.read_text()) if store.exists() else {}
            saved[task_id] = {json.dumps(list(k)): v for k, v in rows_cache.items()}
            store.write_text(json.dumps(saved, indent=1) + "\n")
        cert = certify(entry, task)
        res = resources(entry)
        text = dumps(task_id, entry)
        assert resources(parse(text)) == res
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        result = {"task": task_id, "recipe": recipe, "certificate": cert, "resources": res, "bytes": len(text),
                  "peak_mb": peak}
        print(json.dumps(result, indent=1, default=str), flush=True)
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(result, indent=1, default=str) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
