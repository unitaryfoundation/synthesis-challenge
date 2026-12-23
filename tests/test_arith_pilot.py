"""Arithmetic pilot: the bit check, its phase argument against a statevector, and the circuits of the comparison."""

import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import arith_pilot as ap  # noqa: E402
import extsim  # noqa: E402


def small_product(n=2):
    """a * b for n-bit a and b, schoolbook, on the output register."""
    k, want = ap.product_spec(n, False)
    return ap.mult_schoolbook(n), want


def test_the_check_accepts_a_correct_circuit_and_refuses_each_kind_of_fault():
    c, want = small_product(2)
    assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
    # wrong output: one CNOT onto the output removed
    i = next(i for i, op in enumerate(c.ops) if op[0] == "CNOT" and op[2] in c.out)
    assert "wrong output" in ap.check(c.n, c.ops[:i] + c.ops[i + 1:], c.k, c.out, want, want)
    # dirty ancilla: the last AND_UNC, which clears a partial product, dropped
    j = max(i for i, op in enumerate(c.ops) if op[0] == "AND_UNC")
    assert "ancilla" in ap.check(c.n, c.ops[:j] + c.ops[j + 1:], c.k, c.out, want, want)
    # an AND onto a target that is not clean
    a, b, t = next(op for op in c.ops if op[0] == "AND")[1:]
    assert "not clean" in ap.check(c.n, [("CNOT", 0, t), ("AND", 1, 2, t)] + c.ops, c.k, c.out, want, want)
    # an AND_UNC whose target is not the AND of its controls
    assert "is not" in ap.check(c.n, [("CNOT", 0, t), ("AND_UNC", 1, 2, t)] + c.ops, c.k, c.out, want, want)
    # the input changed, and malformed or unknown ops
    assert ap.check(c.n, c.ops + [("X", 0)], c.k, c.out, want, want) == "input changed"
    for bad in [("AND", 0, 0, c.n - 1), ("CNOT", 0, c.n), ("T", 0), ("CNOT", 0)]:
        assert "malformed" in ap.check(c.n, [bad] + c.ops, c.k, c.out, want, want)
    # outside the domain any output is accepted, inside it is not
    wrong = want + 1
    assert ap.check(c.n, c.ops, c.k, c.out, wrong, wrong, np.zeros(len(want), bool)) is None
    assert ap.check(c.n, c.ops, c.k, c.out, wrong, wrong, np.ones(len(want), bool))


def test_the_phase_argument_against_a_statevector():
    """On every input with clean ancillas, the Clifford+T expansion maps |x>|0> to |x>|xy>|0> with amplitude 1."""
    c, want = small_product(2)
    n = c.n
    xs = np.arange(1 << c.k)
    cols = [sum(int(x >> q & 1) << (n - 1 - q) for q in range(c.k)) for x in xs]
    out = extsim.simulate(n, c.ops, inputs=cols)
    for col, x in enumerate(xs):
        target = cols[col] | sum(int(want[x] >> i & 1) << (n - 1 - q) for i, q in enumerate(c.out))
        assert abs(out[target, col] - 1) < 1e-9
        assert np.abs(out[:, col]).sum() == pytest.approx(1)
    # and the statevector refuses the AND_UNC that the bit check refuses
    a, b, t = next(op for op in c.ops if op[0] == "AND")[1:]
    bad = [("CNOT", 0, t), ("AND_UNC", 1, 2, t)]
    with pytest.raises(extsim.BranchError):
        extsim.simulate(n, bad, inputs=cols)
    assert ap.check(n, bad + c.ops, c.k, c.out, want, want)


def test_reverse_undoes_a_computation():
    n = 3
    k, want = ap.product_spec(n, False)
    c = ap.Circuit(2 * n, 2 * n)
    ap.bennett(c, lambda c: ap.wallace(c, c.inp[:n], c.inp[n:]))
    assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
    # without the undo, garbage is left behind
    half = c.ops[:len(c.ops) // 2 + n]
    assert ap.check(c.n, half, c.k, c.out, want, want) == "ancilla not returned to 0"


@pytest.mark.parametrize("n,m", [(1, 1), (1, 3), (3, 3), (2, 5), (4, 4)])
@pytest.mark.parametrize("keep", [False, True])
def test_the_adders(n, m, keep):
    c = ap.Circuit(n + m, 0)
    (ap.add_keep if keep else ap.add)(c, c.inp[:n], c.inp[n:])  # add_keep leaves garbage, and modifies a
    bits = ap.run_bits(c.n, c.ops, n + m)
    size = 1 << (n + m)
    x = np.arange(size)
    got = sum(ap.unpack(bits[q], size).astype(np.int64) << i for i, q in enumerate(c.inp[n:]))
    assert (got == ((x & ((1 << n) - 1)) + (x >> n)) % (1 << m)).all()
    assert sum(op[0] == "AND" for op in c.ops) == (m - 1 if m > 1 else 0)
    if not keep:
        assert all(bits[q] == 0 for q in range(n + m, c.n))


@pytest.mark.parametrize("n", [3, 4, 5])
def test_every_product_circuit_passes(n):
    k, want = ap.product_spec(n, False)
    for build in (ap.mult_schoolbook, ap.mult_wallace, ap.mult_karatsuba):
        c = build(n)
        assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
    k, want = ap.product_spec(n, True)
    for c in (ap.square_schoolbook(n), ap.square_rows_tight(n), ap.mult_wallace(n, True), ap.square_lookup(n, 0),
              ap.square_lookup(n, 2)):
        assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None


def test_the_counts_quoted_in_the_note_at_eight_bits():
    k, want = ap.product_spec(8, False)
    assert ap.figures(*_nk(ap.mult_schoolbook(8)), 16) == (120, 64, 16)
    k, want = ap.product_spec(8, True)
    c = ap.square_rows_tight(8)
    assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
    assert ap.figures(*_nk(c), 16)[0] < ap.figures(*_nk(ap.square_schoolbook(8)), 16)[0]


def _nk(c):
    return c.n, c.ops, c.k


def test_unary_prefix_selects_segments_of_different_sizes():
    c = ap.Circuit(4, 2)
    leaves = [(0,), (1, 0), (1, 1, 0), (1, 1, 1)]
    words = [1, 2, 3, 0]
    ap.unary_prefix(c, c.inp[::-1], leaves, lambda ctl, j: [("CNOT", ctl, c.out[i]) for i in range(2)
                                                            if words[j] >> i & 1])
    x = np.arange(16)
    want = np.where(x < 8, 1, np.where(x < 12, 2, np.where(x < 14, 3, 0)))
    assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None


def test_a_piecewise_polynomial_meets_the_tolerance_and_a_broken_one_does_not():
    spec = ap.rsqrt_spec()
    c, segs = ap.rsqrt_poly(2, 10, 20, 2)
    assert ap.check(c.n, c.ops, c.k, c.out, *spec) is None
    assert len(segs) == 48
    # tighter than the tolerance allows: one output step
    lo, hi, dom = spec
    assert ap.check(c.n, c.ops, c.k, c.out, lo + 1, hi - 1, dom)
    # a flipped coefficient bit is caught
    i = next(i for i, op in enumerate(c.ops) if op[0] == "CNOT" and i > 100)
    assert ap.check(c.n, c.ops[:i] + c.ops[i + 1:], c.k, c.out, *spec)


def test_the_spec_leaves_x_equal_one_out():
    lo, hi, dom = ap.rsqrt_spec()
    assert not dom[1 << 14] and dom[(1 << 14) + 1] and dom[-1] and not dom[:1 << 14].any()
    X = (1 << 14) + 1
    assert lo[X] <= 2 ** 23 / X ** 0.5 + 1 and hi[X] >= 2 ** 23 / X ** 0.5 - 1 and hi[X] < 1 << 16


def test_the_newton_and_adaptive_points_quoted_in_the_note():
    spec = ap.rsqrt_spec()
    c = ap.rsqrt_newton(14, 8, 20, 4, bias=2)
    assert ap.check(c.n, c.ops, c.k, c.out, *spec) is None
    assert ap.figures(c.n, c.ops, c.k, 16) == (12545, 9954, 553)
    segs = ap.adaptive_segments(1, 9, 20, 2)
    c, _ = ap.rsqrt_poly(1, 9, 20, 2, segs=segs)
    assert len(segs) == 137 and ap.check(c.n, c.ops, c.k, c.out, *spec) is None
    assert ap.figures(c.n, c.ops, c.k, 16) == (683, 593, 79)


def test_keeping_garbage_halves_the_count_and_costs_ancillas():
    spec = ap.rsqrt_spec()
    clean, _ = ap.rsqrt_poly(2, 10, 20, 2)
    kept, _ = ap.rsqrt_poly(2, 10, 20, 2, keep=True)
    assert ap.check(kept.n, kept.ops, kept.k, kept.out, *spec) is None
    a0, _, n0 = ap.figures(clean.n, clean.ops, clean.k, 16)
    a1, _, n1 = ap.figures(kept.n, kept.ops, kept.k, 16)
    assert a1 < 0.55 * a0 and n1 > 4 * n0


def test_the_timing_circuit_passes():
    dt, m, verdict = ap.worst_case_timing(10, 2000, 64)
    assert verdict is None and m >= 2000


def test_the_margin_test_for_criterion_two():
    pub = [(100, 100, 100, "p", "pass"), (90, 200, 50, "q", "pass"), (10, 10, 10, "bad", "fail")]
    new = [(96, 100, 100, "within 5%", "pass"), (100, 90, 104, "7% less depth", "pass"),
           (50, 50, 50, "much better", "fail")]
    assert [t[3] for t in ap.improvements(new, pub)] == ["7% less depth"]


def test_the_published_reference_and_the_tree_point_that_beats_it_on_depth():
    """The published construction (Sanders et al.: lookup-loaded coefficients on dyadic segments, schoolbook) with all
    garbage kept, and the same circuit with tree multipliers: 3% fewer ANDs, 7% less depth, 4 more ancillas."""
    spec = ap.rsqrt_spec()
    got = {}
    for mult in ("rows", "tree"):
        c, _ = ap.rsqrt_poly(2, 10, 20, 2, mult=mult, keep=True)
        assert ap.check(c.n, c.ops, c.k, c.out, *spec) is None
        got[mult] = ap.figures(c.n, c.ops, c.k, 16)
    assert got == {"rows": (447, 81, 561), "tree": (434, 75, 565)}
    c, _ = ap.rsqrt_poly(2, 10, 20, 2, keep="arith")
    assert ap.check(c.n, c.ops, c.k, c.out, *spec) is None


# ----------------------------------------------------------------------------------------------------------------
# The correction: constructions and figures the first published note missed


def rsqrt_figures(d, bits_v, F, guard, joint=False, **options):
    """Build one 1/sqrt(x) circuit, check it on all 2^16 inputs, and return its figures."""
    segs = ap.adaptive_segments(d, bits_v, F, guard, joint=joint)
    c, _ = ap.rsqrt_poly(d, bits_v, F, guard, segs=segs, joint=joint, **options)
    assert ap.check(c.n, c.ops, c.k, c.out, *ap.rsqrt_spec()) is None
    return ap.figures(c.n, c.ops, c.k, 16)


CLEAN, KEPT = dict(out_of_place=True), dict(keep=True, mult="tree", out_of_place=True)
JOINT = dict(out_of_place=True, joint=True)


@pytest.mark.parametrize("want,config,options", [
    # the first version's published construction, with F and guard tuned
    ((312, 108, 506), (1, 9, 18, 1), dict(keep=True)),
    ((373, 79, 484), (2, 10, 19, 1), dict(keep=True)),
    ((627, 554, 73), (1, 9, 19, 1), {}),
    # the strengthened baseline
    ((307, 42, 401), (1, 9, 18, 1), KEPT | dict(fan=8)),
    ((309, 69, 367), (1, 9, 18, 2), KEPT | dict(fan=2)),
    ((453, 213, 317), (1, 8, 18, 1), CLEAN | dict(keep="lookup", fan=8)),
    ((492, 378, 181), (1, 9, 17, 2), CLEAN | dict(mult="tree")),
    ((620, 557, 64), (1, 9, 17, 2), CLEAN),
    ((664, 515, 144), (2, 10, 18, 2), CLEAN | dict(keep="lookup", fan=1)),
    # the joint coefficient search
    ((298, 68, 359), (1, 9, 19, 0), KEPT | dict(fan=2, joint=True)),
    ((299, 73, 358), (1, 9, 18, 1), KEPT | dict(fan=2, joint=True)),
    ((502, 388, 179), (1, 9, 18, 0), JOINT | dict(keep="arith")),
    ((622, 567, 64), (1, 9, 18, 0), JOINT),
    ((594, 531, 64), (1, 9, 17, 2), JOINT),
    ((399, 190, 308), (2, 10, 18, 1), JOINT | dict(mult="tree")),
    ((593, 461, 140), (2, 10, 18, 1), JOINT | dict(keep="lookup", fan=1)),
    ((397, 191, 302), (2, 10, 17, 2), JOINT | dict(mult="tree")),
    ((584, 454, 137), (2, 10, 17, 2), JOINT | dict(keep="lookup", fan=1)),
])
def test_the_rsqrt_figures_quoted_in_the_note(want, config, options):
    assert rsqrt_figures(*config, **options) == want


def test_the_joint_search_fits_where_rounding_each_coefficient_misses():
    segs = ap.uniform_segments(10)
    assert ap.fit_poly(segs, 2, 18, 1, 10) is None
    assert ap.fit_poly(segs, 2, 18, 1, 10, joint=True) is not None


@pytest.mark.parametrize("fan", [1, 2, 8])
def test_split_nodes_select_the_segment_with_one_qubit_and_one_and_per_node(fan):
    leaves = [(0,), (1, 0), (1, 1, 0), (1, 1, 1)]
    words = [1, 2, 3, 0]
    c = ap.Circuit(4, 2)
    ap.bennett(c, lambda c: ap.load(c, c.inp[::-1], words, 2, leaves=leaves, fan=fan))
    x = np.arange(16)
    want = np.where(x < 8, 1, np.where(x < 12, 2, np.where(x < 14, 3, 0)))
    assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
    # two nodes below the root, two root qubits, a two-bit word; each of these levels has one node, so no copies
    assert ap.figures(c.n, c.ops, c.k, 2)[::2] == (2, 6)


@pytest.mark.parametrize("n,m,lo,w", [(3, 3, 0, 4), (2, 4, 1, 3), (3, 5, 2, 3), (4, 4, 1, 3)])
def test_the_out_of_place_adder(n, m, lo, w):
    c = ap.Circuit(n + m, w)
    ap.add_out(c, c.inp[:n], c.inp[n:], c.out, lo)
    x = np.arange(1 << (n + m))
    want = (((x & ((1 << n) - 1)) + (x >> n)) >> lo) & ((1 << w) - 1)
    assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
    assert sum(op[0] == "AND" for op in c.ops) == lo + w - 1


@pytest.mark.parametrize("n", range(3, 13))
def test_the_squarers_are_exact_and_leave_no_garbage(n):
    k, want = ap.product_spec(n, True)
    for fold, wide in [(False, False), (False, True), (True, False), (True, True)]:
        c = ap.square_inner(n, fold, wide)
        assert ap.check(c.n, c.ops, c.k, c.out, want, want) is None
        ands, depth, _ = ap.figures(c.n, c.ops, c.k, 2 * n)
        # Cho, Lee and Seo's count, and one or two fewer when folded
        assert ands == n * n - n - (2 - n % 2 if fold else 0)
        if wide and not fold:
            assert depth == 1 + n * (n - 1) // 2  # one layer of products, then the adders one after another


def test_the_squaring_figures_quoted_in_the_note():
    got = {(n, fold, wide): ap.figures(*_nk(ap.square_inner(n, fold, wide)), 2 * n)
           for n in (8, 12) for fold in (False, True) for wide in (False, True)}
    assert got == {(8, False, False): (56, 35, 14), (8, False, True): (56, 29, 73),
                   (8, True, False): (54, 38, 19), (8, True, True): (54, 27, 66),
                   (12, False, False): (132, 75, 22), (12, False, True): (132, 67, 181),
                   (12, True, False): (130, 82, 31), (12, True, True): (130, 65, 170)}
    # the pilot's first squarer loses to the published rows on every axis
    assert ap.figures(*_nk(ap.square_rows_tight(8)), 16) == (62, 57, 16)


def test_wins_needs_a_gain_with_no_loss_and_no_close_rival():
    old = [(100, 100, 100), (90, 120, 100)]
    assert ap.wins([(94, 100, 100)], old) == [((94, 100, 100), (100, 100, 100))]
    assert ap.wins([(94, 101, 100)], old) == []  # worse than each on some axis, if only slightly
    assert ap.wins([(96, 100, 100)], old) == []  # a 4% gain
