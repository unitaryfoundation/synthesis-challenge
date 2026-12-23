"""Lookup pilot: the depth convention, and every circuit of the comparison passes the exact check."""

import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import erasure  # noqa: E402
import lookup_pilot as lp  # noqa: E402

DATA = [int(x) for x in np.random.default_rng(3).integers(0, 1 << 4, 200)]  # 200 words: not a power of two
K, W = 8, 4


def test_the_depth_convention():
    # Two ANDs on disjoint qubits share a layer; a CNOT joins their counters, so a third AND is one deeper.
    assert lp.and_depth([("AND", 0, 1, 2), ("AND", 3, 4, 5)], 6) == 1
    assert lp.and_depth([("AND", 0, 1, 2), ("AND", 3, 4, 5), ("CNOT", 2, 5), ("AND", 0, 5, 6)], 7) == 2
    # A conditioned Z waits for the outcome it names, not for one it does not.
    ops = [("AND", 0, 1, 2), ("AND", 2, 3, 4), ("MX", 4), ("MX", 5), ("Z_IF", 6, 0b10), ("AND", 6, 7, 8)]
    assert lp.and_depth(ops, 9) == 2
    assert lp.and_depth([*ops[:4], ("Z_IF", 6, 0b01), ("AND", 6, 7, 8)], 9) == 3
    with pytest.raises(ValueError):
        lp.and_depth([("T", 0)], 1)


@pytest.mark.parametrize("s,p,s_erase", [(2, 1, 3), (2, 3, 3), (3, 2, 4), (1, 4, 2)])
def test_parallel_lookups_pass_and_keep_the_count(s, p, s_erase):
    n, ops = lp.parallel_lookup(DATA, K, W, s, p, s_erase)
    assert erasure.check(n, ops, K, {}, erasure.register(DATA, K, W)) is None
    n0, ops0 = erasure.lookup(DATA, K, W, s, s_erase)
    ands, depth, anc = lp.figures(n, ops, K, W)
    ands0, depth0, anc0 = lp.figures(n0, ops0, K, W)
    assert ands <= ands0 + 2 ** p and depth < depth0 and anc > anc0


def test_a_broken_parallel_lookup_is_refused():
    n, ops = lp.parallel_lookup(DATA, K, W, 2, 2, 3)
    want = erasure.register(DATA, K, W)
    i = next(i for i, op in enumerate(ops) if op[0] == "CZ_IF")
    assert erasure.check(n, [*ops[:i], (*ops[i][:-1], ops[i][-1] ^ 1), *ops[i + 1:]], K, {}, want)
    j = next(i for i, op in enumerate(ops) if op[0] == "CNOT" and op[2] >= K + W and op[1] >= K + W)
    assert erasure.check(n, ops[:j] + ops[j + 1:], K, {}, want)


def test_the_frontier_drops_only_dominated_points():
    pts = [(5, 5, 5, "a"), (5, 5, 6, "b"), (4, 9, 9, "c"), (5, 5, 5, "d")]
    assert sorted(p[3] for p in lp.frontier(pts)) == ["a", "c", "d"]


@pytest.mark.parametrize("s,p,s_erase,pe", [(2, 1, 3, 1), (2, 2, 2, 3), (3, 2, 3, 2)])
def test_a_parallel_fixup_passes_and_lowers_depth(s, p, s_erase, pe):
    n, ops = lp.parallel_lookup(DATA, K, W, s, p, s_erase, pe)
    assert erasure.check(n, ops, K, {}, erasure.register(DATA, K, W)) is None
    n0, ops0 = lp.parallel_lookup(DATA, K, W, s, p, s_erase)
    ands, depth, _ = lp.figures(n, ops, K, W)
    ands0, depth0, _ = lp.figures(n0, ops0, K, W)
    assert ands <= ands0 + 2 ** pe and depth < depth0


def test_linear_structure_shrinks_the_lookup_to_its_rank():
    # Bit 0 (the most significant) is the XOR of bits 2 and 3, and bit 1 is always 0: rank 2 of 4.
    dep = [(((x >> 1 ^ x) & 1) << 3) | (x & 3) for x in DATA]
    n, ops, rank = lp.compressed_lookup(dep, K, W, 2, 3)
    assert rank == 2
    assert erasure.check(n, ops, K, {}, erasure.register(dep, K, W)) is None
    n0, ops0 = erasure.lookup(dep, K, W, 2, 3)
    assert erasure.ands(ops) < erasure.ands(ops0)
    assert lp.compressed_lookup(DATA, K, W, 2, 3)[2] == W  # random words: full rank, nothing to gain
    broken = [op for op in ops if op != ops[-1]]
    assert erasure.check(n, broken, K, {}, erasure.register(dep, K, W))


def test_linear_basis():
    pivots, combo = lp.linear_basis([0b011, 0b101, 0b110, 0b000, 0b011])
    assert pivots == [0, 1]
    assert combo == [{0}, {1}, {0, 1}, set(), {0}]
