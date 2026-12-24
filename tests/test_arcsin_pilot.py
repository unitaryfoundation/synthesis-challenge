"""The second-function pilot: its builder, its independent simulator, and every figure the note quotes."""

import functools
import itertools
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import arcsin_pilot as pilot  # noqa: E402
import arith_pilot as ap  # noqa: E402


@pytest.mark.parametrize("name", ["asin", "rsqrt"])
def test_the_float_targets_agree_with_forty_digits(name):
    _, lo, hi, domain, _ = pilot.spec(name)
    want = pilot.precise_targets(name)
    assert [None if not d else (int(a), int(b)) for a, b, d in zip(lo, hi, domain)] == want
    if name == "asin":
        assert want[0] == (65535, 65537)  # the exact value at z = 0 is 2^16, one past the register


def test_the_rsqrt_task_is_the_first_pilots():
    _, lo, hi, domain, size = pilot.spec("rsqrt")
    lo0, hi0, dom0 = ap.rsqrt_spec()
    assert (domain == dom0).all() and (lo[domain] == lo0[domain]).all() and (hi[domain] == hi0[domain]).all()
    assert size == ap.N_DOMAIN


@functools.lru_cache(maxsize=None)
def small():
    return pilot.build("asin", 1, 18, 1, 9, mask=True, share=1)


def test_the_two_simulators_agree_and_both_refuse_each_kind_of_fault():
    c = small()
    assert pilot.check("asin", c) is None
    assert pilot.independent_check("asin", c.n, c.ops, c.out) == (*ap.figures(c.n, c.ops, 16, 16), 0)

    def both(ops):
        try:
            second = pilot.independent_check("asin", c.n, ops, c.out)[3] == 0
        except ValueError:
            second = False
        return ap.check(c.n, ops, 16, c.out, *pilot.spec("asin")[1:4]) is None, second
    onto = next(i for i, op in enumerate(c.ops) if op[0] == "CNOT" and op[2] == c.out[8])
    last = max(i for i, op in enumerate(c.ops) if op[0] == "AND_UNC")
    first = next(op for op in c.ops if op[0] == "AND")
    for bad in (c.ops[:onto] + c.ops[onto + 1:], c.ops[:last] + c.ops[last + 1:], [("X", first[3])] + c.ops,
                c.ops + [("X", 0)]):
        assert both(bad) == (False, False)


OPTIONS = [dict(share=share, mask=mask, joint=joint, **options)
           for (share, mask, joint), options in zip(
               itertools.product(pilot.SHARES, (False, True), (False, True)),
               itertools.cycle(pilot.BUILDS + [dict(mult="rows"), dict(mult="acc", fan=4)]))]


@pytest.mark.parametrize("options", OPTIONS, ids=str)
def test_every_option_of_the_builder_passes_on_both_functions(options):
    for name, config in (("asin", (1, 17, 2, 9)), ("rsqrt", (1, 18, 1, 9))):
        c = pilot.build(name, *config, **options)
        assert pilot.check(name, c) is None


@pytest.mark.parametrize("options", [dict(mask=True), dict(share="siblings", mult="rows", keep_arith=False),
                                     dict(mask=True, mult="acc", keep_lookup=False, keep_arith=False)], ids=str)
def test_degree_two_passes(options):
    c = pilot.build("asin", 2, 19, 1, 9, **options)
    assert pilot.check("asin", c) is None


def test_a_lookup_kept_in_part_and_shared_copies_trade_ancillas():
    """Keeping fewer levels costs ANDs and saves ancillas; one lane saves more ancillas and costs only depth."""
    seen = []
    for options in (dict(fan=32), dict(fan=32, keep_lookup=6), dict(fan=32, keep_lookup=6, lanes=8),
                    dict(fan=32, keep_lookup=6, lanes=1)):
        c = pilot.build("rsqrt", 1, 18, 1, 9, share=1, mult="rows", keep_arith=False, **options)
        assert pilot.check("rsqrt", c) is None
        seen.append(ap.figures(c.n, c.ops, 16, 16))
    kept, part, eight, one = seen
    assert kept[0] < part[0] and kept[2] > part[2]
    assert part[0] == eight[0] == one[0] and part[1] < eight[1] < one[1] and part[2] > eight[2] >= one[2]


def test_the_mask_leaves_out_products_that_are_zero_on_every_input():
    full, masked = (pilot.plan("asin", 1, 18, 1, 10, mask, False) for mask in (False, True))
    assert len(masked["products"][0]) < 0.75 * len(full["products"][0])
    assert not full["masked"] and len(masked["masked"]) >= 9


def test_fold_keeps_the_word_of_every_input():
    leaves = [(0, 0), (0, 1, 0), (0, 1, 1), (1, 0, 0, 0), (1, 0, 0, 1), (1, 0, 1), (1, 1)]
    for m in (1, 2):
        for levels in itertools.combinations(range(4), m):
            new, maps = pilot.fold(leaves, levels)
            for x in itertools.product((0, 1), repeat=4):
                rest = tuple(b for at, b in enumerate(x) if at not in levels)
                hit = [q for q in new if rest[:len(q)] == q]
                assert len(hit) == 1
                old = maps[int("".join(str(x[at]) for at in levels), 2)][hit[0]]
                assert x[:len(old)] == old


def test_a_slope_cap_is_kept():
    segs = pilot.segments("asin", 1, 17, 2, 8, False, False, 16)
    assert max(cs[1] for _, _, cs in segs) < 1 << 16
    assert max(cs[1] for _, _, cs in pilot.segments("asin", 1, 17, 2, 8, False, False)) >= 1 << 16


@pytest.mark.parametrize("name, s, want", pilot.LOOKUPS)
def test_the_function_as_a_lookup(name, s, want):
    c = pilot.lookup(name, s)
    assert pilot.check(name, c) is None
    assert ap.figures(c.n, c.ops, 16, 16) == want


@pytest.mark.parametrize("name, options, want", pilot.HEADLINES, ids=[f"{n}-{w}" for n, _, w in pilot.HEADLINES])
def test_the_figures_quoted_in_the_note(name, options, want):
    c = pilot.build(name, **options)
    assert pilot.check(name, c) is None
    assert ap.figures(c.n, c.ops, 16, 16) == want
    assert pilot.independent_check(name, c.n, c.ops, c.out) == (*want, 0)
