"""The shift-and-add design next to the multiplier and the lookup, at fewer output bits than the arcsine pilot."""

import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import arcsin_pilot as pilot  # noqa: E402
import arith_pilot as ap  # noqa: E402
import shift_pilot as shift  # noqa: E402


@pytest.fixture(autouse=True)
def width_of_16_restored():
    yield
    pilot.set_width(16)


def both(name, c):
    """The figures, after both simulators passed the circuit."""
    want = ap.figures(c.n, c.ops, 16, pilot.WOUT)
    assert pilot.check(name, c) is None
    assert pilot.independent_check(name, c.n, c.ops, c.out) == (*want, 0)
    return want


@pytest.mark.parametrize("name", ["asin", "rsqrt"])
def test_the_targets_at_ten_bits_agree_with_forty_digits(name):
    pilot.set_width(10)
    _, lo, hi, domain, _ = pilot.spec(name)
    assert [None if not d else (int(a), int(b)) for a, b, d in zip(lo, hi, domain)] == pilot.precise_targets(name)


@pytest.mark.parametrize("setting", [(2, 10, 1, False), (2, 10, 2, True), (1, 9, 3, False)], ids=str)
@pytest.mark.parametrize("options", [
    dict(), dict(share=1, keep_terms=False), dict(share="siblings", keep_lookup=6, spread=0),
    dict(share=2, keep_lookup=False, keep_terms=False, fold=True, spread=0), dict(fold=True)], ids=str)
def test_every_option_of_the_shift_builder_passes_on_both_functions(setting, options):
    for name in ("asin", "rsqrt"):
        pilot.set_width(8)
        both(name, shift.build_shift(name, *setting, **options))


@pytest.mark.parametrize("options", shift.FIRST["lookup"][::13], ids=str)
def test_the_lookup_of_merged_blocks_passes(options):
    pilot.set_width(8)
    both("asin", shift.build_lookup("asin", **options))


def test_the_multiplier_design_passes_at_ten_bits():
    pilot.set_width(10)
    both("asin", pilot.build("asin", 1, 11, 1, 10, mask=True, joint=True, share=1, fan=32, lanes=8))


def test_a_shift_circuit_with_a_fault_is_refused():
    pilot.set_width(8)
    c = shift.build_shift("asin", 2, 10, 2)
    onto = next(i for i, op in enumerate(c.ops) if op[0] == "CNOT" and op[2] == c.out[5])
    c.ops = c.ops[:onto] + c.ops[onto + 1:]
    assert pilot.check("asin", c) is not None
    assert pilot.independent_check("asin", c.n, c.ops, c.out)[3] > 0


def test_slopes_are_sums_of_signed_shifts():
    values, terms = shift.slopes(3, 12, 10)
    assert values == sorted(set(values)) and values[0] == 0
    for s, ts in list(zip(values, terms))[::97]:
        assert s == sum(g * 2.0 ** m for m, g in ts) and len(ts) <= 3
    assert any(g < 0 for ts in terms for _, g in ts)


def test_the_segments_cover_the_input_and_stay_in_the_tolerance():
    pilot.set_width(10)
    segs, used = shift.shift_plan("asin", 2, 11, 2, True)
    assert [s for s, *_ in segs] == list(np.cumsum([0] + [1 << l for _, l, _, _ in segs[:-1]]))
    assert sum(1 << l for _, l, _, _ in segs) == 1 << 16
    assert all(used[k, m] >= bits for _, bits, terms, _ in segs for k, m, _ in terms)
    plain = shift.shift_plan("asin", 2, 11, 2, False)
    assert len(used) + sum(used.values()) + len(segs) <= len(plain[1]) + sum(plain[1].values()) + len(plain[0])


def test_a_co_design_search_is_repeatable_and_its_flags_rebuild_the_circuit():
    pilot.set_width(8)
    start = shift.shift_plan("asin", 2, 10, 2, False)
    design = shift.CoDesign("asin", 2, 10, 2)
    segs, used = design.search(start, 0, 60)
    assert (segs, used) == shift.CoDesign("asin", 2, 10, 2).search(start, 0, 60)
    assert design.cost((segs, used)) <= design.cost(start)
    assert sum(1 << bits for _, bits, _, _ in segs) == 1 << 16
    flags = tuple(sorted((k, m, bits) for (k, m), bits in used.items()))
    both("asin", shift.make("codesign", "asin", (2, 10, 2, flags), dict(keep_terms=False, spread=0)))


def test_set_width_gives_the_old_task_back():
    pilot.set_width(10)
    pilot.set_width(16)
    c = pilot.build("rsqrt", 1, 18, 1, 9, share=1, fan=32)
    assert ap.figures(c.n, c.ops, 16, 16) == (257, 31, 317)


@pytest.mark.parametrize("name, bits, design, setting, options, want", shift.HEADLINES,
                         ids=[f"{n}-{b}-{w}" for n, b, *_, w in shift.HEADLINES])
def test_the_figures_quoted_in_the_note(name, bits, design, setting, options, want):
    pilot.set_width(bits)
    assert both(name, shift.make(design, name, setting, options)) == want
