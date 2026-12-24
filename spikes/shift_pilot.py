"""Third step of the arithmetic pilot (issue 205): arcsin(e^(-z/2)) and 1/sqrt(x) at 10 and 16 bits.

  mult     a lookup loads slope and intercept, and a truncated product evaluates the line: `build` of
           `spikes/arcsin_pilot.py`, with every option of that file
  shift    no multiplier: each slope is a sum of at most four signed powers of two. The lookup loads one flag for
           each shift that a digit can take, the flag gates that shifted copy of the input, and one adder per digit
           does the rest. This is the slope multiplexing of Ahammad et al. (arXiv:2612.14542), rebuilt with
           unequal segments and with measured AND uncomputation in place of their measured resets
  lookup   no line at all: one word for every dyadic block of inputs that share an accepted value

All three use the same lookup, with the same options, and the same last step. The gate set, the check and the ranked
figures are those of `spikes/arith_pilot.py`. The ideas under test are sibling sharing (share="siblings") and
co-design, a search that picks the shifts first and lets them decide the segments (`CoDesign`).

Options of `build_shift` that `arcsin_pilot.build` does not have:

  palette      drop shifts from the set that the fit may use while that lowers the count of flags and gated bits
  keep_terms   keep the gated copies and the adders' carries, or clear each digit's before the next one
  fold         gate the copies of one digit on one work qubit each time instead of keeping a qubit for every gate
  spread       layers for the ANDs that one flag gates, by copies of the flag; 0 is no copies

Run: uv run --frozen --group dev python spikes/shift_pilot.py {headline,sweep,refine,search,report}
"""

import argparse
import bisect
import functools
import itertools
import json
import pathlib
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import arcsin_pilot as pilot  # noqa: E402
import arith_pilot as ap  # noqa: E402

K = pilot.K


# ----------------------------------------------------------------------------------------------------------------
# Slopes made of shifts


@functools.lru_cache(maxsize=None)
def slopes(digits, F, b):
    """Every sum of at most `digits` signed powers of two, no two of them adjacent, that is not negative: the sorted
    values in units of 2^-F per input step, and the (shift, sign) pairs of each."""
    seen = {0.0: ()}
    for k in range(1, digits + 1):
        for at in itertools.combinations(range(1 - b, F), k):
            if any(y - x < 2 for x, y in zip(at, at[1:])):
                continue
            for signs in itertools.product((1, -1), repeat=k):
                s = sum(g * 2.0 ** m for g, m in zip(signs, at))
                if s > 0:
                    seen.setdefault(s, tuple(zip(at, signs)))
    values = sorted(seen)
    return values, [seen[s] for s in values]


def shifted(v, m):
    return v << m if m >= 0 else v >> -m


def seats(terms, digits, used, bits):
    """Gives every (shift, sign) of a slope one of the circuit's `digits` registers, so that the flags and gates not
    yet there cost least. Returns (that cost, the terms as (register, shift, sign))."""
    def cost(k, m):
        return max(0, bits - used.get((k, m), 0)) + ((k, m) not in used)
    return min((sum(cost(k, m) for k, (m, _) in zip(where, terms)), tuple((k, *t) for k, t in zip(where, terms)))
               for where in itertools.permutations(range(digits), len(terms)))


def segments(name, guard, b, digits, banned=frozenset(), most=480):
    """[(start, log2 of the size, terms, constant)] over Xc, and {(register, shift): bits gated}. A segment that no
    allowed slope fits is split in two; among those that do fit, the one with the cheapest new flags is taken."""
    exact, lo, hi, domain, size = pilot.spec(name)
    F, unit = pilot.WOUT + guard, 1 << guard
    X = (1 << K) - 1 - np.arange(1 << K)
    keep = domain[X]
    low = np.where(keep, np.maximum(lo[X], 0) * unit, -1 << 40)
    high = np.where(keep, (np.minimum(hi[X], (1 << pilot.WOUT) - 1) + 1) * unit - 1, 1 << 40)
    f = exact[X] * unit
    values, terms = slopes(digits, F, b)
    used, out, todo = {}, [], [(j << b, b) for j in reversed(range(size >> b))]
    while todo:
        if len(out) + len(todo) > most:
            return None
        start, bits = todo.pop()
        n = 1 << bits
        v, best = np.arange(n), None
        some = np.unique(np.linspace(0, n - 1, 33).astype(int))  # a quick no for most slopes
        near = bisect.bisect_left(values, (f[start + n - 1] - f[start]) / max(1, n - 1))
        for q in sorted({0, *range(max(0, near - 40), min(len(values), near + 40))}) if bits else [0]:
            if any(m in banned for m, _ in terms[q]):
                continue
            for pick in (some, v):
                p = sum((g * shifted(pick, m) for m, g in terms[q]), np.zeros(len(pick), dtype=np.int64))
                a, z = int((low[start + pick] - p).max()), int((high[start + pick] - p).min())
                if a > z:
                    break
            else:
                cost, placed = seats(terms[q], digits, used, bits)
                if best is None or (cost, a - z) < best[0]:
                    best = (cost, a - z), placed, (a + z) // 2 if keep[start:start + n].any() else 0
        if best is None:
            if bits == 0:
                return None
            todo += [(start + n // 2, bits - 1), (start, bits - 1)]
            continue
        for k, m, _ in best[1]:
            used[k, m] = max(used.get((k, m), 0), bits)
        out.append((start, bits, *best[1:]))
    return out, used


@functools.lru_cache(maxsize=None)
def shift_plan(name, guard, b, digits, palette):
    got = segments(name, guard, b, digits)

    def cost(got):
        return len(got[0]) + sum(got[1].values()) + len(got[1])
    while palette and got is not None:
        for m in sorted({m for _, m in got[1]}, key=lambda m: sum(l for (_, s), l in got[1].items() if s == m)):
            gone = palette_banned(got, digits, b, guard) | {m}
            new = segments(name, guard, b, digits, gone, most=len(got[0]) + 40)
            if new is not None and cost(new) < cost(got):
                got = new
                break
        else:
            break
    return got


def palette_banned(got, digits, b, guard):
    """The shifts that a plan does not use."""
    return frozenset(range(1 - b, pilot.WOUT + guard)) - {m for _, m in got[1]}


@functools.lru_cache(maxsize=4)
def co_plan(name, guard, b, digits, flags):
    return CoDesign(name, guard, b, digits).segments({(k, m): bits for k, m, bits in flags}, 600)


class CoDesign:
    """The idea under test: choose the flags first and let them decide the segments, by simulated annealing.

    A state is {(register, shift): most input bits it may gate}. A segment is kept whole when some slope made of
    these flags fits it, and is split in two when none does. The cost is the segments, the gated bits and, for every
    register in use, one adder: about the ANDs of a circuit that keeps its garbage."""

    def __init__(self, name, guard, b, digits):
        exact, lo, hi, domain, self.size = pilot.spec(name)
        self.guard, self.b, self.digits, self.F, unit = guard, b, digits, pilot.WOUT + guard, 1 << guard
        X = (1 << K) - 1 - np.arange(1 << K)
        self.keep = domain[X]
        self.low = np.where(self.keep, np.maximum(lo[X], 0) * unit, -1 << 40)
        self.high = np.where(self.keep, (np.minimum(hi[X], (1 << pilot.WOUT) - 1) + 1) * unit - 1, 1 << 40)
        self.ranges, self.fits = {}, {}

    def slope_range(self, start, bits):
        """Bounds on the slopes that can fit, from pairs of inputs; the truncation of each digit loses under 1."""
        if (start, bits) not in self.ranges:
            at = np.unique(np.linspace(0, (1 << bits) - 1, 17).astype(int))
            low, high = self.low[start + at].astype(float), self.high[start + at].astype(float)
            i, j = np.triu_indices(len(at), 1)
            gap = at[j] - at[i]
            self.ranges[start, bits] = (((low[j] - high[i] - self.digits) / gap).max(initial=-1e18),
                                        ((high[j] - low[i] + self.digits) / gap).min(initial=1e18))
        return self.ranges[start, bits]

    def constant(self, start, bits, terms):
        """The middle one of the constants with which these (shift, sign) terms fit the segment, or None."""
        key = start, bits, terms
        if key not in self.fits:
            v, a, z = np.arange(1 << bits), 0, 0
            for pick in ((v[::max(1, len(v) // 16)], v) if bits else (v,)):
                p = sum((g * shifted(pick, m) for m, g in terms), np.zeros(len(pick), dtype=np.int64))
                a, z = int((self.low[start + pick] - p).max()), int((self.high[start + pick] - p).min())
                if a > z:
                    break
            real = self.keep[start:start + len(v)].any()
            self.fits[key] = None if a > z else (a + z) // 2 if real else 0
        return self.fits[key]

    def segments(self, state, most):
        """The plan that a state decides, in the form of `segments`, or None past `most` segments."""
        slopes = {}
        choices = [[None] + [(m, g) for (r, m) in state if r == k for g in (1, -1)] for k in range(self.digits)]
        for pick in itertools.product(*choices):
            terms = tuple((k, *t) for k, t in enumerate(pick) if t)
            s = sum(g * 2.0 ** m for _, m, g in terms)
            if s >= 0 and (s not in slopes or len(terms) < len(slopes[s])):
                slopes[s] = terms
        values = sorted(slopes)
        out, used, todo = [], {}, [(j << self.b, self.b) for j in reversed(range(self.size >> self.b))]
        while todo:
            if len(out) + len(todo) > most:
                return None
            start, bits = todo.pop()
            found, (a, z) = None, self.slope_range(start, bits)
            for s in values[bisect.bisect_left(values, a):bisect.bisect_right(values, z)] if bits else [0.0]:
                terms = slopes[s]
                if all(state[k, m] >= bits for k, m, _ in terms):
                    c = self.constant(start, bits, tuple((m, g) for _, m, g in terms))
                    if c is not None and (found is None or len(terms) < len(found[0])):
                        found = terms, c
            if found is None:
                if bits == 0:
                    return None
                todo += [(start + (1 << bits - 1), bits - 1), (start, bits - 1)]
                continue
            for k, m, _ in found[0]:
                used[k, m] = max(used.get((k, m), 0), bits)
            out.append((start, bits, *found))
        return out, used

    def cost(self, plan):
        segs, used = plan
        gates = sum(0 <= i + m < self.F for (_, m), bits in used.items() for i in range(bits))
        return len(segs) + gates + self.F * len({k for k, _ in used})

    def reduce(self, start):
        """Greedy palette reduction, as Ahammad et al. do it, for the baseline: from the flags of `start`, with the
        same choice of slopes as `search`, drop the flag whose loss helps most until none helps."""
        here = self.segments(dict(start[1]), 600) or start
        while True:
            trials = [self.segments({key: bits for key, bits in here[1].items() if key != gone}, len(here[0]) + 60)
                      for gone in sorted(here[1])]
            best = min((t for t in trials if t), key=self.cost, default=None)
            if best is None or self.cost(best) >= self.cost(here):
                return here
            here = best

    def search(self, start, seed, steps, heat=3.0):
        """The best plan of one annealing run from the plan `start`; the same seed gives the same plan."""
        rng = np.random.default_rng(seed)
        here = best = self.segments(dict(start[1]), 600) or start
        for step in range(steps):
            state = dict(here[1])
            keys = sorted(state)
            move = rng.integers(5)
            if move == 0 and len(keys) > 1:
                del state[keys[rng.integers(len(keys))]]
            elif move == 1:
                state[int(rng.integers(self.digits)), int(rng.integers(1 - self.b, self.guard + 5))] = int(
                    rng.integers(1, self.b + 1))
            elif keys:
                k, m = keys[rng.integers(len(keys))]
                bits = state[k, m]
                if move == 2:
                    state[k, m] = max(1, bits - 1)
                elif move == 3:
                    state[k, m] = min(self.b, bits + 1)
                else:
                    del state[k, m]
                    state[k, max(1 - self.b, m + int(rng.choice((-1, 1))))] = bits
            new = self.segments(state, len(best[0]) + 60)
            if new is None:
                continue
            worse = self.cost(new) - self.cost(here)
            if worse <= 0 or rng.random() < np.exp(-worse / (heat * (1 - step / steps) + 1e-9)):
                here = new
                if self.cost(here) < self.cost(best):
                    best = here
        return best


def build_shift(name, guard, b, digits, palette=False, share=0, keep_lookup=True, keep_terms=True, fold=False,
                fan=32, lanes=8, spread=1, got=None):
    got = got or shift_plan(name, guard, b, digits, palette)
    if got is None:
        return None
    segs, used = got
    F = pilot.WOUT + guard
    gates = {}  # register: column: the (shift, input bit) that can land there
    for (k, m), bits in sorted(used.items()):
        for i in range(bits):
            if 0 <= i + m < F:
                gates.setdefault(k, {}).setdefault(i + m, []).append((m, i))
    flags = {key: np.zeros(len(segs), dtype=int) for key in used if any(
        0 <= i + key[1] < F for i in range(used[key]))}
    minus = {k: np.zeros(len(segs), dtype=int) for k in gates}
    const = np.zeros(len(segs), dtype=np.int64)
    for j, (start, bits, terms, c) in enumerate(segs):
        for k, m, sign in terms:
            if (k, m) not in flags:
                continue
            flags[k, m][j] = 1
            # the gate also sees input bits above this segment's own, which are the same all over it
            c -= sign * shifted(start & (1 << used[k, m]) - 1, m)
            if sign < 0:  # -t is t with its columns flipped, less the sum of those columns
                minus[k][j] = 1
                c -= sum(1 << w for w in gates[k])
        const[j] = c % (1 << F)
    fields = [(0, w, const >> w & 1) for w in range(F)] + [(("flag", k), m, x) for (k, m), x in flags.items()]
    fields += [("minus", k, x) for k, x in minus.items()]
    fields = [f for f in fields if f[2].any()]
    c = ap.Circuit(K, pilot.WOUT)
    ap.complement(c)
    load = pilot.load(c, dict(segs=[(s, 1 << l, None) for s, l, _, _ in segs], fields=fields), keep_lookup, fan,
                      share, lanes)
    held = {w: [load[0, w]] for w in range(F) if (0, w) in load}

    def gated(k):
        """The shifted copy of digit k, by column, negated where the lookup says so."""
        at, bits, pairs, targets = gates[k], {}, [], []
        if fold:
            for w, terms in at.items():
                bits[w] = c.alloc(1)[0]
                if len(terms) == 1:
                    pairs.append((c.inp[terms[0][1]], load[("flag", k), terms[0][0]]))
                    targets.append(bits[w])
            pilot.with_copies(c, pairs, targets, spread)
            work = c.alloc(1)[0]
            for w, terms in at.items():
                for m, i in terms if len(terms) > 1 else ():
                    pair = c.inp[i], load[("flag", k), m]
                    c.ops += [("AND", *pair, work), ("CNOT", work, bits[w]), ("AND_UNC", *pair, work)]
            c.release([work])
        else:
            mine = {w: c.alloc(len(terms)) for w, terms in at.items()}
            for w, terms in at.items():
                pairs += [(c.inp[i], load[("flag", k), m]) for m, i in terms]
                targets += mine[w]
            pilot.with_copies(c, pairs, targets, spread)
            for w, qs in mine.items():
                pilot.xor(c, qs[1:], qs[0])
                bits[w] = qs[0]
        if ("minus", k) in load:
            c.ops += [("CNOT", load["minus", k], q) for q in bits.values()]
        return bits, targets

    order = sorted(gates, key=lambda k: len(gates[k]))
    if keep_terms:
        cols = held
        for k in order:
            for w, q in gated(k)[0].items():
                cols.setdefault(w, []).append(q)
        cols = pilot.compress(c, cols, F)
    else:
        total = [held[w][0] if w in held else c.alloc(1)[0] for w in range(F)]
        for k in order[:-1]:
            start = len(c.ops)
            bits, targets = gated(k)
            first, last = min(bits), max(bits)
            gaps = {w: c.alloc(1)[0] for w in range(first, last + 1) if w not in bits}
            end = len(c.ops)
            ap.add(c, [{**bits, **gaps}[w] for w in range(first, last + 1)], total[first:])
            c.ops += ap.reverse(c.ops[start:end])
            c.release([*set(targets) | set(bits.values()), *gaps.values()])
        cols = {w: [q] for w, q in enumerate(total)}
        for k in order[-1:]:
            for w, q in gated(k)[0].items():
                cols[w].append(q)
    pilot.ripple(c, cols, F, c.out, guard)
    c.ops += ap.reverse(c.ops[:c.mark])
    return c


def build_lookup(name, share=0, keep_lookup=True, fan=32, lanes=8):
    """One word per block of `arcsin_pilot.words_and_leaves`, with the options of the other designs' lookups."""
    found = sorted((sum(bit << K - 1 - at for at, bit in enumerate(leaf)), 1 << K - len(leaf), word)
                   for leaf, word in pilot.words_and_leaves(name))
    words = np.array([w for _, _, w in found])
    c = ap.Circuit(K, pilot.WOUT)
    ap.complement(c)
    load = pilot.load(c, dict(segs=found, fields=[(0, j, words >> j & 1) for j in range(pilot.WOUT)]), keep_lookup, fan,
                      share, lanes)
    c.mark = len(c.ops)
    c.ops += [("CNOT", load[0, j], c.out[j]) for j in range(pilot.WOUT)]
    c.ops += ap.reverse(c.ops[:c.mark])
    return c


# ----------------------------------------------------------------------------------------------------------------
# The sweep. A setting fixes the coefficients; the options fix the circuit. The first pass builds every setting in a
# few ways, the second rebuilds those near their own design's frontier in every way.

KEEPS = (True, 12, 10, 9, 8, 7, 6, 5, 4, False)
SHARES = (0, 1, 2, "siblings")
FIRST = {
    "shift": [dict(share=share, **o) for share in (0, 1, "siblings") for o in (
        dict(), dict(keep_lookup=8, keep_terms=False),
        dict(keep_lookup=False, keep_terms=False, fold=True, spread=0))],
    "mult": [dict(share=share, fan=32, lanes=8, **o) for share in (0, 1, "siblings") for o in (
        dict(mult="tree"), dict(mult="rows", keep_lookup=8, keep_arith=False),
        dict(mult="acc", keep_lookup=False, keep_arith=False))],
    "lookup": [dict(share=share, keep_lookup=keep, lanes=lanes)
               for share in SHARES for keep in KEEPS for lanes in (1, 8)],
}
SECOND = {
    "shift": [dict(keep_lookup=keep, keep_terms=terms, fold=fold, spread=spread) for keep in KEEPS
              for terms, fold in ((True, False), (False, False), (False, True)) for spread in (0, 1)],
    "mult": [dict(mult=mult, keep_lookup=keep, keep_arith=mult == "tree", fan=32, lanes=8)
             for mult in ("tree", "rows", "acc") for keep in KEEPS],
}


def grid(design, name, bits):
    """The settings of one design: the positional arguments of its builder after `name`."""
    if design == "lookup":
        return [()]
    if design == "shift" and bits == 16:  # only a look: `arcsin_pilot.py` has the multiplier design at this width
        return [(guard, b, digits, True) for digits in (4, 5) for guard in (1, 2, 3) for b in (8, 9, 10)]
    if bits == 16:
        return []
    if design == "shift":
        return [(guard, b, digits, palette) for digits in (1, 2, 3, 4) for guard in (0, 1, 2, 3)
                for b in (8, 9, 10, 11, 12, 13) for palette in (False, True)]
    caps = (3, 2, 1, 0, -1) if name == "asin" else ()  # slopes of at most 2^cap output steps per input step
    out = [(1, bits + g, guard, b, mask, True, cap) for g in range(4) for guard in range(4)
           for b in (8, 9, 10, 11, 12, 13) for mask in (False, True) for cap in [0] + [x + b + g for x in caps]]
    return out + [(2, bits + g, guard, b, mask, False, 0) for g in (1, 2, 3) for guard in (1, 2) for b in (10, 11, 12)
                  for mask in (False, True)]


def make(design, name, setting, options):
    if design == "lookup":
        return build_lookup(name, **options)
    if design == "shift":
        return build_shift(name, *setting, **options)
    if design in ("reduced", "codesign"):  # the flags are part of the setting: rebuilding needs no search
        *setting, flags = setting
        return build_shift(name, *setting, got=co_plan(name, *setting, flags), **options)
    *setting, cap = setting
    return pilot.build(name, *setting, cap=cap, **options)


def search(folder, name, bits, seconds, part, parts, steps=1500):
    """The third pass, on 27 settings of the shift design: the baseline's greedy palette reduction from two starting
    plans (runs "a" and "b"), and an annealing run for each of two seeds. At 16 bits, run "c" anneals from the
    plan that run "b" starts from. All are built in every way of the second pass."""
    pilot.set_width(bits)
    here = pathlib.Path(folder) / f"{name}-{bits}" / "third"
    here.mkdir(parents=True, exist_ok=True)
    jobs = [(guard, b, digits, seed) for seed in ("a", "b", 0, 1) for digits in (3, 2, 4) for guard in (2, 1, 3)
            for b in (12, 13, 11)]
    if bits == 16:  # slower, so fewer, and most of them for the baseline
        most = [(3, 9, 4), (2, 9, 4), (3, 10, 4), (3, 9, 5)]
        jobs = [(*setting, seed) for seed, settings in (
            ("a", most + [(2, 8, 5), (2, 10, 5), (2, 8, 4), (3, 8, 4), (2, 10, 4), (2, 9, 5)]), ("b", most),
            (0, most[:2]), ("c", [(3, 9, 5), (3, 9, 4)])) for setting in settings]
    t0, left = time.time(), 0
    for guard, b, digits, seed in jobs[part::parts]:
        path = here / f"{guard}_{b}_{digits}_{seed}.json"
        if path.exists():
            continue
        if time.time() - t0 > seconds:
            left += 1
            continue
        start, design = shift_plan(name, guard, b, digits, seed in ("b", "c")), CoDesign(name, guard, b, digits)
        kind = "reduced" if seed in ("a", "b") else "codesign"
        plan = start and (design.reduce(start) if kind == "reduced" else
                          design.search(start, 0 if seed == "c" else seed, steps))
        rows, flags = [], plan and tuple(sorted((k, m, bits) for (k, m), bits in plan[1].items()))
        for o in [dict(share=share, **o) for share in (0, 1) for o in SECOND["shift"]] if plan else []:
            c = make(kind, name, (guard, b, digits, flags), o)
            rows.append([*ap.figures(c.n, c.ops, K, bits), o])
        path.write_text(json.dumps([dict(design=kind, setting=(guard, b, digits, flags), rows=rows)]))
    print(f"part {part}: {left} of {len(jobs)} runs left" if left else f"part {part}: done", flush=True)


def read(folder, name, bits, passes=("first", "second", "third")):
    """Every circuit built, as (ANDs, AND depth, ancillas, design, setting, options)."""
    rows = []
    for which in passes:
        for path in sorted((pathlib.Path(folder) / f"{name}-{bits}" / which).glob("*.json")):
            for part in json.loads(path.read_text()):
                rows += [(*r[:3], part["design"], as_tuple(part["setting"]), r[3]) for r in part["rows"]]
    return rows


def as_tuple(x):
    return tuple(map(as_tuple, x)) if isinstance(x, list) else x


def near(rows):
    """{(design, setting): shares} of the circuits within 2% of the frontier of their design, with or without sibling
    sharing, in ANDs and depth, and 10% in ancillas."""
    out = {}
    for design, sibling in itertools.product(("shift", "mult"), (False, True)):
        mine = [r for r in rows if r[3] == design and (r[5]["share"] == "siblings") == sibling]
        edge = np.array([r[:3] for r in pilot.front(mine)]) * (1.02, 1.02, 1.1)
        for r in mine:
            if (np.array(r[:3]) <= edge).all(axis=1).any():
                out.setdefault((design, r[4]), set()).add(r[5]["share"])
    return out


def sweep(folder, name, bits, seconds, part, parts, second=False):
    """Work through one pass for at most `seconds`, skipping what is saved already."""
    pilot.set_width(bits)
    if second:
        jobs = [(design, setting, [dict(share=s, **o) for s in SHARES if s in shares or s == 2 and 1 in shares
                                   for o in SECOND[design]])
                for (design, setting), shares in sorted(near(read(folder, name, bits, ["first"])).items(), key=str)]
    else:
        jobs = [(design, setting, FIRST[design]) for design in FIRST for setting in grid(design, name, bits)]
    here = pathlib.Path(folder) / f"{name}-{bits}" / ("second" if second else "first")
    here.mkdir(parents=True, exist_ok=True)
    t0, left = time.time(), 0
    for design, setting, options in jobs[part::parts]:
        path = here / ("_".join([design, *map(str, setting)]) + ".json")
        if path.exists():
            continue
        if time.time() - t0 > seconds:
            left += 1
            continue
        rows = []
        for o in options:
            c = make(design, name, setting, o)
            if c is None:
                break
            rows.append([*ap.figures(c.n, c.ops, K, bits), o])
        path.write_text(json.dumps([dict(design=design, setting=setting, rows=rows)]))
    print(f"part {part}: {left} of {len(jobs)} settings left" if left else f"part {part}: done", flush=True)


def label(row):  # a "shift" row whose setting ends in a tuple of flags is one of the reduced ones
    return f"{row[3]} {row[4]} " + " ".join(f"{k}={v}" for k, v in row[5].items())


def report(folder, name, bits, others=None):
    """The joint frontier by design, the wins of each published design over the other two, and those of sibling
    sharing over all three."""
    rows = [(*r[:3], "shift" if r[3] == "reduced" else r[3], *r[4:]) for r in read(folder, name, bits)]
    for which in ("second", "third") if others else ():  # the 16-bit multiplier circuits of `arcsin_pilot.py`
        rows += [(*r[:3], "mult", r[3], dict(share=r[4], **pilot.REFINED[r[5]]))
                 for r in pilot.read(pathlib.Path(others) / which, name)]
    published = [r for r in rows if r[5]["share"] != "siblings" and r[3] != "codesign"]
    print(f"{name}, {bits} output bits: {len(rows)} circuits")
    for title, some in (("published", published), ("with both ideas", rows)):
        joint = pilot.front(some)
        print(f"  {title}: {len(joint)} frontier points, " + ", ".join(
            f"{sum(r[3] == design for r in joint)} {design}" for design in (*FIRST, "codesign"))
            + f"; {sum(r[5]['share'] == 'siblings' for r in joint)} with sibling sharing")
        for r in joint:
            print(f"    {r[:3]}  {label(r)}")

    def wins(title, new, old):
        pairs = ap.wins(pilot.front(new), pilot.front(old))
        best = sorted(max(1 - p[i] / q[i] for i in range(3)) for p, q in pairs)
        print(f"  {title}: {len(pairs)} wins" + (f", best axis {100 * best[0]:.1f}% to {100 * best[-1]:.1f}%, median "
                                                 f"{100 * np.median(best):.1f}%" if best else ""))
        for p, q in pairs:
            print(f"    {p[:3]} against {q[:3]}: {pilot.gain(p, q)}  {label(p)}")
    for design in FIRST:
        wins(f"{design} against the other two", [r for r in published if r[3] == design],
             [r for r in published if r[3] != design])
    wins("sibling sharing against all published", [r for r in rows if r[3] != "codesign"], published)
    wins("co-design against all published", [r for r in rows if r[3] == "codesign"], published)
    wins("both against all published", rows, published)


# Every circuit the note quotes: function, output bits, design, setting, options, (ANDs, AND depth, ancillas).
HEADLINES = [
    ("asin", 10, "reduced",
     (2, 13, 3,
      ((0, -7, 12), (0, -5, 8), (0, 0, 7), (1, -8, 12), (1, -5, 11), (1, -4, 10), (1, -1, 8), (1, 5, 1), (2, -6, 11),
       (2, -3, 10), (2, -2, 9), (2, 2, 5))),
     {"share": 0, "keep_lookup": True, "keep_terms": True, "fold": False, "spread": 1}, (150, 29, 187)),
    ("asin", 10, "reduced",
     (2, 13, 4,
      ((0, -7, 12), (0, 0, 7), (0, 5, 1), (1, -8, 12), (1, -5, 11), (1, -4, 10), (2, -6, 11), (2, -3, 8), (3, -3, 9),
       (3, -1, 8), (3, 1, 6), (3, 3, 2))),
     {"share": 0, "keep_lookup": 10, "keep_terms": True, "fold": False, "spread": 1}, (160, 41, 174)),
    ("asin", 10, "reduced",
     (1, 11, 3,
      ((0, -9, 11), (0, -7, 8), (0, -4, 10), (0, -3, 8), (1, -8, 11), (1, -7, 10), (1, -2, 8), (1, -1, 7), (1, 2, 3),
       (1, 4, 1), (2, -6, 11), (2, -5, 10), (2, 0, 6))),
     {"share": 0, "keep_lookup": True, "keep_terms": True, "fold": False, "spread": 1}, (183, 27, 212)),
    ("asin", 10, "reduced",
     (2, 12, 3,
      ((0, -7, 12), (0, -5, 6), (0, -1, 8), (0, 0, 7), (1, -5, 11), (1, -4, 10), (1, 1, 6), (2, -3, 10), (2, -2, 9),
       (2, 2, 4))),
     {"share": 0, "keep_lookup": False, "keep_terms": True, "fold": False, "spread": 1}, (229, 163, 106)),
    ("asin", 10, "reduced",
     (2, 12, 3,
      ((0, -7, 12), (0, -5, 6), (0, -1, 8), (0, 0, 7), (1, -5, 11), (1, -4, 10), (1, 1, 6), (2, -3, 10), (2, -2, 9),
       (2, 2, 4))),
     {"share": 0, "keep_lookup": 4, "keep_terms": False, "fold": False, "spread": 0}, (283, 183, 72)),
    ("asin", 10, "reduced",
     (1, 13, 2,
      ((0, -9, 13), (0, -7, 8), (0, -5, 10), (0, -4, 9), (0, -1, 7), (0, 0, 5), (1, -7, 11), (1, -3, 9), (1, -2, 8),
       (1, 1, 4))),
     {"share": 0, "keep_lookup": False, "keep_terms": False, "fold": True, "spread": 0}, (450, 448, 39)),
    ("asin", 10, "mult", (1, 12, 0, 11, True, True, 14), {"share": 0, "fan": 32, "lanes": 8, "mult": "tree"},
     (211, 33, 249)),
    ("asin", 10, "mult", (1, 12, 0, 11, True, True, 15),
     {"share": 0, "fan": 32, "lanes": 8, "mult": "rows", "keep_lookup": 8, "keep_arith": False}, (352, 191, 124)),
    ("asin", 10, "mult", (1, 11, 1, 11, False, True, 12),
     {"share": 0, "mult": "rows", "keep_lookup": False, "keep_arith": False, "fan": 32, "lanes": 8}, (486, 355, 58)),
    ("asin", 10, "mult", (1, 11, 1, 11, False, True, 13),
     {"share": 0, "fan": 32, "lanes": 8, "mult": "acc", "keep_lookup": False, "keep_arith": False}, (537, 396, 48)),
    ("asin", 10, "lookup", (), {"share": 2, "keep_lookup": True, "lanes": 8}, (343, 24, 389)),
    ("asin", 10, "lookup", (), {"share": 0, "keep_lookup": False, "lanes": 1}, (1822, 1822, 25)),
    ("asin", 10, "codesign",
     (2, 13, 3,
      ((0, -7, 11), (0, -2, 9), (0, 0, 7), (1, -5, 11), (1, -1, 8), (2, -8, 12), (2, -4, 10), (2, -3, 9), (2, 2, 4))),
     {"share": 0, "keep_lookup": 12, "keep_terms": True, "fold": False, "spread": 1}, (152, 38, 166)),
    ("asin", 10, "codesign",
     (1, 13, 3,
      ((0, -8, 11), (0, -7, 10), (0, -3, 8), (0, -2, 7), (1, -6, 11), (1, -5, 10), (1, -1, 6), (2, -9, 12), (2, -4, 9),
       (2, 0, 5), (2, 2, 2))),
     {"share": 0, "keep_lookup": True, "keep_terms": True, "fold": False, "spread": 1}, (170, 27, 197)),
    ("asin", 10, "codesign",
     (2, 13, 3,
      ((0, -7, 11), (0, -2, 9), (0, 0, 7), (1, -5, 11), (1, -1, 8), (2, -8, 12), (2, -4, 10), (2, -3, 9), (2, 2, 4))),
     {"share": 0, "keep_lookup": False, "keep_terms": True, "fold": False, "spread": 1}, (216, 155, 100)),
    ("asin", 10, "codesign",
     (3, 13, 3,
      ((0, -6, 11), (0, -4, 11), (0, 0, 8), (0, 1, 7), (1, -6, 11), (1, -2, 10), (1, 3, 4), (2, -8, 12), (2, -3, 10),
       (2, -1, 9), (2, 2, 6))),
     {"share": 0, "keep_lookup": False, "keep_terms": False, "fold": False, "spread": 0}, (279, 171, 66)),
    ("rsqrt", 10, "reduced",
     (2, 11, 4, ((0, -9, 11), (0, -7, 11), (0, -6, 11), (1, -8, 11), (1, -5, 11), (3, -4, 11))),
     {"share": 0, "keep_lookup": 9, "keep_terms": True, "fold": False, "spread": 1}, (84, 23, 106)),
    ("rsqrt", 10, "reduced",
     (2, 11, 4, ((0, -9, 11), (0, -7, 11), (0, -6, 11), (1, -8, 11), (1, -5, 11), (3, -4, 11))),
     {"share": 0, "keep_lookup": False, "keep_terms": True, "fold": False, "spread": 1}, (118, 83, 70)),
    ("rsqrt", 10, "reduced",
     (2, 12, 3, ((0, -7, 12), (0, -6, 12), (1, -9, 12), (1, -4, 11), (2, -8, 11), (2, -5, 12))),
     {"share": 0, "keep_lookup": 4, "keep_terms": False, "fold": False, "spread": 0}, (156, 101, 56)),
    ("rsqrt", 10, "reduced",
     (2, 11, 4, ((0, -9, 11), (0, -7, 11), (0, -6, 11), (1, -8, 11), (1, -5, 11), (3, -4, 11))),
     {"share": 0, "keep_lookup": False, "keep_terms": False, "fold": False, "spread": 0}, (170, 128, 42)),
    ("rsqrt", 10, "shift", (1, 12, 3, True),
     {"share": 0, "keep_lookup": False, "keep_terms": False, "fold": False, "spread": 0}, (220, 181, 39)),
    ("rsqrt", 10, "mult", (1, 11, 1, 10, False, True, 0), {"share": 1, "fan": 32, "lanes": 8, "mult": "tree"},
     (85, 22, 119)),
    ("rsqrt", 10, "mult", (1, 11, 1, 11, False, True, 0), {"share": 0, "fan": 32, "lanes": 8, "mult": "tree"},
     (89, 21, 109)),
    ("rsqrt", 10, "mult", (1, 11, 1, 10, False, True, 0),
     {"share": 0, "mult": "tree", "keep_lookup": 4, "keep_arith": True, "fan": 32, "lanes": 8}, (133, 94, 76)),
    ("rsqrt", 10, "mult", (1, 10, 3, 11, True, True, 0),
     {"share": 0, "mult": "rows", "keep_lookup": 5, "keep_arith": False, "fan": 32, "lanes": 8}, (172, 103, 63)),
    ("rsqrt", 10, "mult", (1, 12, 0, 11, True, True, 0),
     {"share": 0, "mult": "rows", "keep_lookup": False, "keep_arith": False, "fan": 32, "lanes": 8}, (182, 136, 45)),
    ("rsqrt", 10, "mult", (1, 11, 1, 10, False, True, 0),
     {"share": 0, "mult": "rows", "keep_lookup": False, "keep_arith": False, "fan": 32, "lanes": 8}, (189, 159, 36)),
    ("rsqrt", 10, "lookup", (), {"share": 2, "keep_lookup": True, "lanes": 8}, (176, 15, 216)),
    ("rsqrt", 10, "lookup", (), {"share": 0, "keep_lookup": False, "lanes": 1}, (1014, 1014, 20)),
    ("asin", 16, "reduced",
     (3, 9, 5,
      ((0, -5, 9), (0, -4, 9), (0, 1, 7), (0, 7, 5), (0, 8, 3), (1, -3, 9), (1, -2, 9), (1, 9, 2), (2, -1, 9),
       (2, 0, 9), (2, 1, 7), (2, 10, 1), (3, 2, 8), (3, 3, 8), (3, 4, 7), (4, 1, 8), (4, 5, 7), (4, 6, 6))),
     {"share": 1, "keep_lookup": True, "keep_terms": True, "fold": False, "spread": 1}, (409, 44, 495)),
    ("asin", 16, "reduced",
     (3, 9, 5,
      ((0, -5, 9), (0, -4, 9), (0, 1, 7), (0, 7, 5), (0, 8, 3), (1, -3, 9), (1, -2, 9), (1, 9, 2), (2, -1, 9),
       (2, 0, 9), (2, 1, 7), (2, 10, 1), (3, 2, 8), (3, 3, 8), (3, 4, 7), (4, 1, 8), (4, 5, 7), (4, 6, 6))),
     {"share": 1, "keep_lookup": 12, "keep_terms": True, "fold": False, "spread": 1}, (466, 77, 438)),
    ("asin", 16, "reduced",
     (2, 9, 5,
      ((0, -7, 9), (0, -6, 9), (0, 4, 7), (0, 5, 6), (1, -5, 9), (1, -4, 9), (1, 1, 8), (1, 6, 1), (1, 7, 3),
       (2, -3, 9), (2, -2, 9), (2, 2, 8), (2, 8, 2), (3, -8, 9), (3, -1, 9), (3, 0, 7), (3, 2, 7), (3, 11, 1),
       (4, 0, 9), (4, 1, 8), (4, 3, 7), (4, 6, 5), (4, 9, 1))),
     {"share": 1, "keep_lookup": 12, "keep_terms": True, "fold": False, "spread": 1}, (490, 75, 464)),
    ("asin", 16, "reduced",
     (3, 9, 5,
      ((0, -5, 9), (0, -4, 9), (0, 1, 7), (0, 7, 5), (0, 8, 3), (1, -3, 9), (1, -2, 9), (1, 9, 2), (2, -1, 9),
       (2, 0, 9), (2, 1, 7), (2, 10, 1), (3, 2, 8), (3, 3, 8), (3, 4, 7), (4, 1, 8), (4, 5, 7), (4, 6, 6))),
     {"share": 1, "keep_lookup": 6, "keep_terms": True, "fold": False, "spread": 1}, (588, 315, 316)),
    ("asin", 16, "reduced",
     (3, 9, 5,
      ((0, -5, 9), (0, -4, 9), (0, 1, 7), (0, 7, 5), (0, 8, 3), (1, -3, 9), (1, -2, 9), (1, 9, 2), (2, -1, 9),
       (2, 0, 9), (2, 1, 7), (2, 10, 1), (3, 2, 8), (3, 3, 8), (3, 4, 7), (4, 1, 8), (4, 5, 7), (4, 6, 6))),
     {"share": 1, "keep_lookup": False, "keep_terms": False, "fold": False, "spread": 0}, (830, 575, 132)),
    ("asin", 16, "reduced",
     (3, 10, 4,
      ((0, -5, 10), (0, -4, 10), (0, -2, 6), (0, 2, 7), (0, 7, 5), (0, 8, 3), (1, -3, 10), (1, -2, 9), (1, 1, 9),
       (1, 5, 7), (1, 6, 6), (2, -1, 10), (2, 0, 9), (2, 1, 8), (2, 9, 2), (3, 2, 8), (3, 3, 8), (3, 4, 7),
       (3, 10, 1))),
     {"share": 0, "keep_lookup": 5, "keep_terms": False, "fold": False, "spread": 0}, (1024, 805, 128)),
    ("asin", 16, "mult", (1, 18, 1, 9, True, True, 18),
     {"share": 1, "mult": "tree", "fan": 32, "keep_lookup": True, "keep_arith": True}, (452, 39, 542)),
    ("asin", 16, "mult", (1, 16, 3, 8, True, True, 15),
     {"share": 2, "mult": "tree", "fan": 32, "keep_lookup": 11, "keep_arith": True}, (560, 77, 461)),
    ("asin", 16, "mult", (1, 18, 1, 9, True, True, 17),
     {"share": 1, "mult": "tree", "fan": 32, "keep_lookup": 6, "keep_arith": True}, (653, 335, 351)),
    ("asin", 16, "mult", (1, 18, 1, 9, True, True, 18),
     {"share": 1, "mult": "rows", "fan": 32, "keep_lookup": False, "keep_arith": False, "lanes": 8}, (875, 626, 139)),
    ("asin", 16, "mult", (1, 16, 3, 8, True, True, 14),
     {"share": 1, "mult": "rows", "fan": 32, "keep_lookup": False, "keep_arith": False, "lanes": 8}, (943, 730, 118)),
    ("asin", 16, "mult", (1, 17, 2, 9, True, True, 17),
     {"share": 0, "mult": "rows", "fan": 32, "keep_lookup": False, "keep_arith": False}, (1096, 923, 85)),
    ("asin", 16, "codesign",
     (3, 9, 5,
      ((0, -5, 9), (0, -4, 9), (0, 4, 7), (0, 6, 5), (0, 10, 1), (1, -3, 9), (1, -2, 9), (1, 2, 7), (1, 9, 2),
       (2, -1, 9), (2, 0, 9), (2, 7, 4), (3, 3, 8), (3, 5, 7), (4, 1, 9), (4, 2, 8), (4, 6, 6))),
     {"share": 0, "keep_lookup": False, "keep_terms": False, "fold": False, "spread": 0}, (1048, 874, 81)),
]


def headline(part=0, parts=1):
    for name, bits, design, setting, options, want in HEADLINES[part::parts]:
        pilot.set_width(bits)
        c = make(design, name, setting, options)
        verdict = pilot.check(name, c) or "pass"
        second = pilot.independent_check(name, c.n, c.ops, c.out)
        print(f"{name}, {bits} bits, {design} {want}: {verdict}; second simulator {second[:3]}, "
              f"{second[3]} wrong outputs", flush=True)
        assert verdict == "pass" and second == (*want, 0) and ap.figures(c.n, c.ops, K, bits) == want


if __name__ == "__main__":
    ps = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ps.add_argument("what", choices=["headline", "sweep", "refine", "search", "report"])
    ps.add_argument("--name", default="asin", choices=["asin", "rsqrt"])
    ps.add_argument("--bits", type=int, default=10)
    ps.add_argument("--folder", default="shift-sweep")
    ps.add_argument("--others", help="for a report at 16 bits: the folder of the sweep of arcsin_pilot.py")
    ps.add_argument("--seconds", type=float, default=55)
    ps.add_argument("--part", type=int, default=0)
    ps.add_argument("--parts", type=int, default=1)
    a = ps.parse_args()
    if a.what in ("sweep", "refine"):
        sweep(a.folder, a.name, a.bits, a.seconds, a.part, a.parts, a.what == "refine")
    elif a.what == "search":
        search(a.folder, a.name, a.bits, a.seconds, a.part, a.parts)
    elif a.what == "headline":
        headline(a.part, a.parts)
    elif a.what == "report":
        report(a.folder, a.name, a.bits, a.others)
