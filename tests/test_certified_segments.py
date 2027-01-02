"""Formulas of segments ("synthesis-formula 3", issue 651): the format, the figures, and the bound's soundness.

The soundness tests build small circuits densely: the bound must be at least the exact spectral distance of the
ideal formula, the exact phase-invariant distance of the compiled circuit, and, with mixtures, a lower bound on half
the diamond distance of the averaged channel, in every seeded random case.
"""

import json
import math
import pathlib
import sys
from fractions import Fraction

import numpy as np
import pytest
import scipy.linalg

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import baselines as b  # noqa: E402
import certified  # noqa: E402
import certified_blocks as cb  # noqa: E402
import mixtures  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402
from test_certified import small_formula, small_task  # noqa: E402

SYNTH = b.GridSynth()
_GATES = {k: np.array(v, dtype=complex) for k, v in certified._GATE.items()}


def two_segments(task, first=(Fraction(1, 3), 2), second=(Fraction(2, 3), 1), precision=1e-4):
    """A formula of two segments from the baseline of each segment's own time."""
    segs = []
    for share, steps in (first, second):
        segs.append((share, small_formula(dict(task, t=task["t"] * float(share)), steps=steps, precision=precision)))
    return certified.Segmented(segs)


def block_task(ancillas=3, eps=0.05):
    task = cb.heisenberg_task(6, 0.4, eps=eps)
    task.update(max_ancillas=ancillas, check="bound", track="lattice-evolution", role="headline")
    return task


def block_entry(task, share, steps, ancillas=1, order=4, precision=1e-3):
    """The spike's entry of blocks for e^{-i H t share}, and its formula ("synthesis-formula 2")."""
    e = cb.build(dict(task, t=task["t"] * float(share)), SYNTH, order=order, grouping=b.CERTIFIED_GROUPING[task["model"]],
                 middle=2, steps=steps, precision=precision, ancillas=ancillas)
    f = cb.to_formula(e)
    return e, certified.parse(certified.dumps(task["id"], f), "v2")["formula"]


def block_segments(task, plan, **kw):
    """(the spike's entries, a Segmented with their blocks shared) for plan [(share, steps), ...]."""
    entries, blocks, segs = [], [], []
    for share, steps in plan:
        e, f = block_entry(task, share, steps, **kw)
        where = {}
        for k, blk in enumerate(f.blocks):
            if blk not in blocks:
                blocks.append(blk)
            where[k] = blocks.index(blk)
        placements = [[(where[k], s, a) for k, s, a in p] for p in f.placements]
        entries.append(e)
        segs.append((share, certified.Formula(f.steps, f.order, f.factors, blocks, placements)))
    text = certified.dumps(task["id"], certified.Segmented(segs, blocks))
    return entries, certified.parse(text, "test")["formula"]


def unrolled(formula):
    """The same circuit as one formula of one step: every step of every segment in file order."""
    factors, placements = [], []
    for _, seg in formula.segments:
        factors += [list(f) for f in seg.factors] * seg.steps
        placements += [list(p) for p in seg.placements] * seg.steps
    return certified.Formula(1, 1, factors, formula.blocks, placements)


# --- one segment is the formula it holds ---

def test_one_segment_of_share_one_is_judged_as_the_formula_it_holds():
    task = small_task()
    f = small_formula(task, steps=3, precision=1e-4)
    one = certified.Segmented([(Fraction(1), f)])
    assert certified.certify(one, task) == certified.certify(f, task)
    want, got = certified.resources(f, 6), certified.resources(one, 6)
    assert got.pop("segments") == 1 and got == want
    # With blocks ("synthesis-formula 2") too.
    btask = block_task()
    _, f2 = block_entry(btask, 1, 2)
    one = certified.Segmented([(Fraction(1), f2)], f2.blocks)
    assert certified.certify(one, btask) == certified.certify(f2, btask)
    want, got = certified.resources(f2, 6), certified.resources(one, 6)
    assert got.pop("segments") == 1 and got == want
    # But it is written as the formula it holds: one segment has that one spelling.
    with pytest.raises(ValueError, match="2 to 256 segments"):
        certified.parse(certified.dumps("small", certified.Segmented([(Fraction(1), f)])), "f")


# --- the format ---

def test_a_formula_of_segments_has_one_spelling():
    task = small_task()
    f = two_segments(task)
    text = certified.dumps("small", f)
    assert text.startswith("synthesis-formula 3\ntask small\nsegment 1/3\nsteps 2\norder 6\nfactor\n")
    parsed = certified.parse(text, "f")
    assert parsed["task_id"] == "small" and certified.dumps("small", parsed["formula"]) == text
    assert [s for s, _ in parsed["formula"].segments] == [Fraction(1, 3), Fraction(2, 3)]
    certified.structure(parsed["formula"], task)
    lines = text.split("\n")
    second = lines.index("segment 2/3")

    def edit(at, line):
        return "\n".join(lines[:at] + ([line] if line is not None else []) + lines[at + 1:])
    refused = {
        "a share not in lowest terms": (edit(0 + 2, "segment 2/6"), "lowest terms"),
        "a share with a leading zero": (edit(2, "segment 01/3"), "share of t"),
        "a share with a space": (edit(2, "segment 1/3 "), "share of t"),
        "a share as a decimal": (edit(2, "segment 0.5"), "share of t"),
        "a share of one": (edit(2, "segment 1/1"), "lowest terms"),
        "a share above one": (edit(2, "segment 4/3"), "lowest terms"),
        "an order above 8": (edit(4, "order 9"), "at most 8"),
        "no steps": (edit(3, "steps 0"), "steps <count>"),
        "no order line": (edit(4, None), "order <count>"),
        "an empty segment": ("\n".join(lines[:second + 3] + lines[second:]), "empty"),
        "an empty last segment": (text + "segment 1/3\nsteps 1\norder 1\n", "empty"),
        "no segment": ("\n".join(lines[:2] + lines[5:]), "segment <share>"),
        "a blank line": (text.replace("\nfactor\n", "\n\nfactor\n", 1), "expected"),
    }
    for name, (bad, match) in refused.items():
        if not bad.endswith("\n"):
            bad += "\n"
        with pytest.raises(ValueError, match=match):
            certified.parse(bad, "f")
        assert name


def test_the_shares_must_add_up_to_exactly_one():
    task = small_task()
    text = certified.dumps("small", two_segments(task, (Fraction(1, 2), 2), (Fraction(1, 2), 3)))
    certified.parse(text, "f")
    off = [
        "500000000000001/1000000000000000",  # 1e-15 too much
        "499999999999999/1000000000000000",  # 1e-15 too little
        "50000000000000001/100000000000000000",  # 1e-17 too much: in doubles the sum is exactly 1.0
    ]
    assert float(Fraction(off[2])) + 0.5 == 1.0
    for share in off:
        bad = text.replace("segment 1/2\nsteps 3", f"segment {share}\nsteps 3")
        assert bad != text
        with pytest.raises(ValueError, match="not exactly 1"):
            certified.parse(bad, "f")
    # Three thirds add up to one exactly.
    f = certified.parse(text, "f")["formula"]
    (_, a), (_, c) = f.segments
    third = certified.Segmented([(Fraction(1, 3), a), (Fraction(1, 3), c), (Fraction(1, 3), a)])
    certified.parse(certified.dumps("small", third), "f")


def test_two_adjacent_segments_with_one_step_size_are_one_segment():
    task = small_task()
    f = small_formula(dict(task, t=task["t"] / 2), steps=2, precision=1e-4)
    twice = certified.Segmented([(Fraction(1, 2), f), (Fraction(1, 2), f)])
    with pytest.raises(ValueError, match="as one segment"):
        certified.parse(certified.dumps("small", twice), "f")
    # Other orders, or the same step but a different step size, are different segments.
    g = certified.Formula(f.steps, f.order - 1, f.factors)
    certified.parse(certified.dumps("small", certified.Segmented([(Fraction(1, 2), f), (Fraction(1, 2), g)])), "f")
    h = certified.Formula(f.steps + 1, f.order, f.factors)
    certified.parse(certified.dumps("small", certified.Segmented([(Fraction(1, 2), f), (Fraction(1, 2), h)])), "f")
    # Apart, the same segment may come twice: a palindrome.
    k = small_formula(dict(task, t=task["t"] / 4), steps=2, precision=1e-4)
    certified.parse(certified.dumps("small", certified.Segmented(
        [(Fraction(1, 4), k), (Fraction(1, 2), f), (Fraction(1, 4), k)])), "f")


def test_blocks_are_shared_by_the_segments_and_numbered_over_the_whole_file():
    task = block_task()
    _, f = block_segments(task, [(Fraction(1, 4), 1), (Fraction(3, 4), 2)])
    text = certified.dumps(task["id"], f)
    assert text.startswith("synthesis-formula 3\ntask heisenberg-chain-6q\nblock ")
    assert certified.parse(text, "f")["formula"].blocks == f.blocks
    certified.structure(f, task)
    # The blocks of the second segment are new ones: swap the numbers of the first two it places.
    first_new = min(b for _, seg in f.segments[1:] for p in seg.placements for b, _, _ in p)
    swapped = text.replace(f"place {first_new} ", "place X ").replace(f"place {first_new + 1} ", f"place {first_new} ")
    with pytest.raises(ValueError, match="order of its definition"):
        certified.parse(swapped.replace("place X ", f"place {first_new + 1} "), "f")
    # A block placed nowhere, or outside the ancilla range, is refused as for one formula.
    lines = text.split("\n")
    first = lines.index("segment 1/4")
    extra = "\n".join(lines[:first] + ["block 1 0", "term Z0 0.5", "gates T:0"] + lines[first:])
    with pytest.raises(ValueError, match="never placed"):
        certified.parse(extra, "f")
    with pytest.raises(ValueError, match="segment 1: .*ancilla"):
        certified.structure(f, dict(task, max_ancillas=0))


def test_the_caps_apply_per_segment_step_and_to_all_the_work():
    task = small_task()
    f = two_segments(task)
    terms = [seg.terms() for _, seg in f.segments]
    certified.structure(f, dict(task, max_terms=max(terms)))
    with pytest.raises(ValueError, match="segment 1: .*terms exceed"):
        certified.structure(f, dict(task, max_terms=max(terms) - 1))
    # max_work is one budget for all the segments.
    works = [certified.certify(seg, dict(task, t=task["t"] * float(s)))["work"] for s, seg in f.segments]
    assert certified.certify(f, task)["work"] == sum(works)
    certified.certify(f, dict(task, max_work=sum(works)))
    with pytest.raises(certified.WorkCap):
        certified.certify(f, dict(task, max_work=sum(works) - 1))
    # The steps of all segments add up to at most MAX_STEPS.
    text = certified.dumps("small", f).replace("steps 2\n", f"steps {certified.MAX_STEPS}\n", 1)
    with pytest.raises(ValueError, match="add up to at most"):
        certified.parse(text, "f")


# --- the figures ---

@pytest.mark.parametrize("kind", ["words", "blocks"])
def test_the_figures_are_those_of_the_unrolled_circuit(kind):
    if kind == "words":
        task = small_task()
        f = certified.parse(certified.dumps("small", two_segments(task)), "f")["formula"]
    else:
        task = block_task()
        _, f = block_segments(task, [(Fraction(1, 4), 2), (Fraction(3, 4), 3)])
    n = task["target_qubits"]
    res = certified.resources(f, n)
    flat = verify.count_resources(n, 0, unrolled(f))
    for key in ("t_count", "t_depth", "ancillas", "logical_qubits", "rotations", "total_gates",
                "toffoli_equivalents"):
        assert res[key] == flat[key], key
    assert res["t_count"] == sum(certified.resources(seg, n)["t_count"] for _, seg in f.segments)
    assert res["t_depth"] == sum(certified.resources(seg, n)["t_depth"] for _, seg in f.segments)
    assert res["steps"] == sum(seg.steps for _, seg in f.segments) and res["segments"] == 2
    assert res["terms"] == max(certified.resources(seg, n)["terms"] for _, seg in f.segments)
    if kind == "blocks":
        assert res["placements"] == flat["placements"] and res["block_gates"] == flat["block_gates"]


# --- soundness ---

def _letters(n, x, z):
    return "".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n))


_ACTIONS = {}


def _action(n, letters):
    """(perm, phase) with P @ M == phase[:, None] * M[perm] for the Pauli string P, one entry in each row of P."""
    if (n, letters) not in _ACTIONS:
        P = hamiltonian_matrix(n, [(letters, 1.0)])
        perm = np.argmax(np.abs(P), axis=1)
        _ACTIONS[(n, letters)] = perm, P[np.arange(len(perm)), perm]
    return _ACTIONS[(n, letters)]


def _apply(n, letters, M):
    perm, phase = _action(n, letters)
    return phase[:, None] * M[perm]


def _rotate(n, x, z, c, M):
    """e^{-i c P} M = cos c M - i sin c P M, for a Pauli string P."""
    return math.cos(c) * M - 1j * math.sin(c) * _apply(n, _letters(n, x, z), M)


def _random_task(rng, n, mixed=False):
    terms = {}
    for _ in range(int(rng.integers(2 * n, 4 * n))):
        q = int(rng.integers(0, n))
        width = int(rng.integers(1, 4))
        s = ["I"] * n
        for k in range(q, min(n, q + width)):
            s[k] = "XYZ"[int(rng.integers(0, 3))]
        terms["".join(s)] = round(float(rng.uniform(-1, 1)), 6)
    t = float(rng.choice([0.4, 0.97, 0.3, 0.55]))
    return {"id": "random", "target_qubits": n, "system_qubits": n, "t": t, "epsilon": 1.0, "check": "bound",
            "terms": sorted(terms.items()), "max_terms": 5000, "max_work": 10 ** 8, "max_ancillas": 0,
            **({"mixtures": True} if mixed else {})}


def _groups(task, rng):
    """The task's terms in random order, gathered greedily into groups of commuting strings."""
    n = task["target_qubits"]
    items = []
    for p, c in task["terms"]:
        x = sum(1 << q for q, ch in enumerate(p) if ch in "XY")
        z = sum(1 << q for q, ch in enumerate(p) if ch in "ZY")
        items.append((x, z, c))
    rng.shuffle(items)
    groups = []
    for x, z, c in items:
        for g in groups:
            if not any(certified._anticommute(x, z, x2, z2) for x2, z2, _ in g):
                g.append((x, z, c))
                break
        else:
            groups.append([(x, z, c)])
    assert all((x | z) >> n == 0 for g in groups for x, z, _ in g)
    return groups


def _random_segments(task, rng, words):
    """A random schedule: 2 to 4 segments of random shares, steps, orders, group orders and formulas (Lie or Strang),
    sometimes with coefficients off by a little, with each rotation's word from `words`."""
    while True:
        weights = [int(rng.integers(1, 6)) for _ in range(int(rng.integers(2, 5)))]
        segs = []
        for w in weights:
            share = Fraction(w, sum(weights))
            steps = int(rng.integers(1, 4))
            groups = _groups(task, rng)
            dt = task["t"] * float(share) / steps
            noise = 1e-3 if rng.random() < 0.2 else 0.0
            if rng.random() < 0.5:
                schedule = [(g, 1.0) for g in groups]
            else:
                schedule = [(g, 0.5) for g in groups[:-1]] + [(groups[-1], 1.0)] + [(g, 0.5) for g in groups[-2::-1]]
            factors = []
            for g, f in schedule:
                factor = []
                for x, z, c in g:
                    v = c * dt * f * (1 + noise * float(rng.standard_normal()))
                    factor.append((x, z, v, words(v)))
                factors.append(factor)
            segs.append((share, certified.Formula(steps, int(rng.integers(1, 5)), factors)))
        try:
            return certified.parse(certified.dumps(task["id"], certified.Segmented(segs)), "random")["formula"]
        except ValueError as e:
            assert "as one segment" in str(e)


def _target(task):
    n = task["target_qubits"]
    return scipy.linalg.expm(-1j * task["t"] * hamiltonian_matrix(n, task["terms"]))


def _exact_formula(formula, n):
    """The ideal circuit: every factor as the exact exponential of its operator."""
    U = np.eye(2 ** n, dtype=complex)
    for _, seg in formula.segments:
        step = np.eye(2 ** n, dtype=complex)
        for factor in seg.factors:  # its strings commute, so e^{-i B} is the product of their rotations
            for x, z, c, _ in factor:
                step = _rotate(n, x, z, c, step)
        U = np.linalg.matrix_power(step, seg.steps) @ U
    return U


def _gadget(n, x, z, word, M=None):
    """The term's word between the Clifford that maps Z on one qubit to its string P, applied to M (the identity by
    default). A word is a I + b Z + c X + d Y; the Clifford maps Z to P and X to a string Q on one qubit that
    anticommutes with P, and so Y = i X Z to i Q P (see test_certified)."""
    letters = _letters(n, x, z)
    q = next(i for i, ch in enumerate(letters) if ch != "I")
    Q = "I" * q + ("X" if letters[q] == "Z" else "Z") + "I" * (n - q - 1)
    W = _word_matrix(word)
    a, b_, c, d = (W[0, 0] + W[1, 1]) / 2, (W[0, 0] - W[1, 1]) / 2, (W[0, 1] + W[1, 0]) / 2, 1j * (W[0, 1] - W[1, 0]) / 2
    M = np.eye(2 ** n, dtype=complex) if M is None else M
    PM = _apply(n, letters, M)
    return a * M + b_ * PM + c * _apply(n, Q, M) + d * 1j * _apply(n, Q, PM)


def _phase_invariant(A, B):
    ph = np.sort(np.angle(np.linalg.eigvals(B.conj().T @ A)))
    arc = 2 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]]))))
    return 2 * math.sin(arc / 4)


def _word(v, precision):
    return "".join(verify.GATE_LETTER[g] for g in SYNTH.synthesize_rz(2 * v, precision))


CASES = [(seed, n) for seed, n in enumerate([4, 5, 6, 4, 5, 6, 4, 7] * 15 + [8, 8, 10, 10])]


@pytest.mark.parametrize("seed,n", CASES)
def test_the_formula_bound_of_random_segments_bounds_the_exact_formula(seed, n):
    """124 random schedules with exact rotations, on 4 to 10 qubits: the summed formula bound is at least the
    spectral distance of the ideal formula from e^{-iHt}."""
    rng = np.random.default_rng(1000 + seed)
    task = _random_task(rng, n)
    f = _random_segments(task, rng, lambda v: "-")
    cert = certified.certify(f, task)
    exact = float(np.linalg.norm(_exact_formula(f, n) - _target(task), 2))
    assert exact <= cert["formula_bound"], (seed, exact, cert["formula_bound"])
    # Each segment's part is the bound of that segment alone, for its own time, to the rounding of t share.
    alone = math.fsum(certified.certify(seg, dict(task, t=task["t"] * float(s)))["formula_bound"]
                      for s, seg in f.segments)
    assert cert["formula_bound"] == pytest.approx(alone, rel=1e-9)


@pytest.mark.parametrize("seed", range(20))
def test_the_certificate_of_random_segments_bounds_the_compiled_circuit(seed):
    """Words from gridsynth: the certified error is at least the phase-invariant distance of the whole circuit."""
    rng = np.random.default_rng(2000 + seed)
    n = [4, 5, 6, 4, 5, 6, 7, 8][seed % 8] if seed < 18 else 10
    task = _random_task(rng, n)
    precision = float(rng.choice([1e-2, 1e-3, 1e-4]))
    f = _random_segments(task, rng, lambda v: _word(v, precision))
    cert = certified.certify(f, task)
    U = np.eye(2 ** n, dtype=complex)
    for _, seg in f.segments:
        step = np.eye(2 ** n, dtype=complex)
        for factor in seg.factors:
            for x, z, _, word in factor:
                step = _gadget(n, x, z, word, step)
        U = np.linalg.matrix_power(step, seg.steps) @ U
    exact = _phase_invariant(U, _target(task))
    assert 0 < exact <= cert["certified_error"], (seed, exact, cert)


def _superoperator(G):
    return np.kron(G, G.conj())  # row-major vec: vec(G rho G^dag) = (G kron conj G) vec(rho)


def _choi_distance(S, T, d):
    """Half the trace norm of the Choi matrix of S - T: a lower bound on half their diamond distance."""
    J = (S - T).reshape(d, d, d, d).transpose(0, 2, 1, 3).reshape(d * d, d * d) / d
    return 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh((J + J.conj().T) / 2))))


def _mixture(v, rng):
    words = sorted({_word(v, p) for p in (1e-1, 3e-2, 1e-2, 3e-3)})
    if len(words) < 2:
        return words[0]
    return mixtures.from_pairs([(int(rng.integers(1, 4)), w) for w in words])


@pytest.mark.parametrize("seed", range(12))
def test_the_certificate_of_random_segments_with_mixtures_bounds_the_averaged_channel(seed):
    """On 4 qubits the averaged channel is a 256 x 256 superoperator: each use of a term is the average of its
    elements' channels, and the segments compose. The certified error must be at least half the trace distance of
    the Choi matrices, which is at most half the diamond distance."""
    rng = np.random.default_rng(3000 + seed)
    n, d = 4, 16
    task = _random_task(rng, n, mixed=True)
    f = _random_segments(task, rng, lambda v: _mixture(v, rng) if rng.random() < 0.7 else _word(v, 1e-2))
    assert certified.has_mixtures(f)
    certified.structure(f, task)
    cert = certified.certify(f, task)
    S = np.eye(d * d, dtype=complex)
    for _, seg in f.segments:
        step = np.eye(d * d, dtype=complex)
        for factor in seg.factors:
            for x, z, _, word in factor:
                if isinstance(word, mixtures.Mixture):
                    use = sum(k / word.total * _superoperator(_gadget(n, x, z, w)) for k, w in word)
                else:
                    use = _superoperator(_gadget(n, x, z, word))
                step = use @ step
        S = np.linalg.matrix_power(step, seg.steps) @ S
    lower = _choi_distance(S, _superoperator(_target(task)), d)
    assert 0 < lower <= cert["certified_error"], (seed, lower, cert)


def test_the_subadditivity_of_half_the_diamond_distance_on_dense_channels():
    """The step of the proof for -mixed tasks, on random mixed-unitary channels of two qubits: D(A2 A1, B2 B1) <=
    D(A1, B1) + D(A2, B2), each D bounded above by the mixing lemma of verify/mixtures.py on one qubit and below by
    the Choi matrix, so the check is lower(composition) <= upper(1) + upper(2)."""
    rng = np.random.default_rng(7)
    for _ in range(40):
        uppers, pairs = [], []
        for _ in range(2):
            c = float(rng.uniform(-1, 1))
            mix = _mixture(c, rng)
            if not isinstance(mix, mixtures.Mixture):
                continue
            W = mixtures.rotation(c)
            uppers.append(mixtures.delta(W, mix) + mixtures.slack(mix))
            Wm = np.array([[W[0], W[1]], [W[2], W[3]]])
            A = sum(k / mix.total * _superoperator(_word_matrix(w)) for k, w in mix)
            pairs.append((A, _superoperator(Wm)))
        if len(pairs) < 2:
            continue
        (A1, B1), (A2, B2) = pairs
        assert _choi_distance(A2 @ A1, B2 @ B1, 2) <= sum(uppers)
        for (A, B), u in zip(pairs, uppers):
            assert _choi_distance(A, B, 2) <= u


def _word_matrix(word):
    M = np.eye(2, dtype=complex)
    for letter in word:
        M = _GATES[letter] @ M
    return M


@pytest.mark.parametrize("plan", [((1, 3), 1, (2, 3), 3), ((1, 4), 2, (3, 4), 1)])
def test_the_certificate_of_segments_with_blocks_bounds_the_whole_circuit(plan):
    """Blocks with an ancilla shared across segments: the whole circuit, simulated as an isometry with its ancilla
    starting and ending in |0>, is within the certified error of e^{-iHt}."""
    task = block_task(eps=1.0)
    (p, q), r1, (u, w), r2 = plan
    entries, f = block_segments(task, [(Fraction(p, q), r1), (Fraction(u, w), r2)], ancillas=1, order=b.BM4)
    certified.structure(f, task)
    cert = certified.certify(f, task)
    whole = cb.Entry(1, 1, [factor for e in entries for _ in range(e.steps) for factor in e.factors])
    exact = cb.exact_error(whole, task)
    assert 0 < exact <= cert["certified_error"]
    assert cert["block_error"] > 0 and cert["largest_block_error"] > 0
    assert cert["certified_error"] >= cert["formula_bound"] + cert["word_error"] + cert["block_error"] - 1e-15


# --- the receipt and the command line ---

def test_a_formula_of_segments_gets_a_receipt():
    task = block_task(eps=1.0)
    _, f = block_segments(task, [(Fraction(1, 4), 1), (Fraction(3, 4), 2)])
    text = certified.dumps(task["id"], f)
    circuit = verify.parse_circuit_text(text.encode())
    receipt = verify.verify_circuit(circuit, submission_id="segments-test", task=task)
    assert receipt["passed"], receipt["reason"]
    assert receipt["resources"]["segments"] == 2 and receipt["resources"]["ancillas"] == 1
    assert "segment" in receipt["verification"]["method"]
    assert "2 segments applied in file order" in receipt["verification"]["statement"]
    assert receipt["error"]["achieved_error"] == certified.certify(f, task)["certified_error"]
    tight = dict(task, epsilon=receipt["error"]["achieved_error"] / 2)
    fail = verify.verify_circuit(circuit, submission_id="segments-test", task=tight)
    assert not fail["passed"] and "blocks" in fail["reason"]


def test_the_receipt_of_a_formula_without_segments_is_unchanged():
    task = block_task(eps=1.0)
    _, seg = block_entry(task, 1, 2)
    text = certified.dumps(task["id"], seg)
    assert text.startswith("synthesis-formula 2\n")
    receipt = verify.verify_circuit(verify.parse_circuit_text(text.encode()), submission_id="x", task=task)
    assert "segment" not in receipt["verification"]["method"] and "segment" not in receipt["verification"]["statement"]
    assert "segments" not in receipt["resources"]


@pytest.mark.parametrize("kind", ["words", "blocks"])
def test_the_cli_writes_the_one_spelling_of_a_formula_of_segments(tmp_path, kind):
    sys.path.insert(0, str(ROOT / "cli"))
    import synth
    if kind == "words":
        task = small_task()
        f = two_segments(task)
    else:
        task = block_task()
        _, f = block_segments(task, [(Fraction(1, 4), 1), (Fraction(3, 4), 2)])
    text = certified.dumps(task["id"], f)
    name, data = synth.recipe_input(f)
    assert name == "formula.json" and set(data) == ({"segments", "blocks"} if kind == "blocks" else {"segments"})
    path = tmp_path / name
    path.write_text(json.dumps(data))
    assert synth._input_text(task, path) == text
    # A share in any exact spelling Fraction reads: the file writes it in lowest terms.
    data["segments"][0]["share"] = "0.25" if kind == "blocks" else "2/6"
    path.write_text(json.dumps(data))
    assert synth._input_text(task, path) == text
    data["segments"][0]["share"] = 0.25
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit, match="share"):
        synth._input_text(task, path)
    data["segments"][0]["share"] = "1/5"
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit, match="not exactly 1"):
        synth._input_text(task, path)
    data["segments"][0].pop("share")
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit, match="formula_input.schema.json"):
        synth._input_text(task, path)


def test_the_pre_commit_hook_reads_the_grammar():
    import check_pre_commit
    text = certified.dumps("small", two_segments(small_task()))
    assert check_pre_commit.check_circuit_bytes(text.encode()) is None
    assert "not exactly 1" in check_pre_commit.check_circuit_bytes(
        text.replace("segment 2/3", "segment 1/3").encode())
