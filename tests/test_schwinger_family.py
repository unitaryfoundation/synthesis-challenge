"""The small Schwinger family pilot: the instance built a second way, the tasks, the figures compared and the stored rows."""

import itertools
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import schwinger_family as fam  # noqa: E402

st, baselines, verify = fam.st, fam.baselines, fam.verify


def nonzero(op):
    return {k: v for k, v in op.items() if v}


@pytest.mark.parametrize("L", [3, 4, 5, 6, 7])
def test_eq2_without_far_products_is_the_builders_form_at_every_truncation(L):
    for lam in range(1, L + 1):
        assert fam.block_truncated(L, lam) == nonzero(st.electric_truncated(L, lam))


@pytest.mark.parametrize("L", [4, 6, 8])
def test_the_second_construction_is_the_papers_pauli_form_for_even_sizes(L):
    assert st.without_identity(fam.block_truncated(L, 1)) == st.electric_eq6(L)


def test_the_second_construction_does_not_use_the_builders_odd_branch():
    """It drops whole products of staggered charges; a truncation by staggered distance would differ."""
    form = fam.eq2_form(5)
    assert all(form[j][k] == form[k][j] for j, k in itertools.product(range(10), repeat=2))
    assert all(form[j][k] == 0 for j in range(5) for k in range(5, 10))  # the two halves are decoupled
    by_distance = {}
    for (j, k) in itertools.product(range(10), repeat=2):
        if abs(j - k) <= 3:
            by_distance[(j, k)] = form[j][k]
    kept = sum(1 for j, k in itertools.product(range(10), repeat=2) if abs(j // 2 - k // 2) <= 1 and form[j][k])
    assert kept != sum(1 for v in by_distance.values() if v)


def test_a_wrong_limit_in_the_odd_form_is_noticed():
    wrong = nonzero(st._lin((1, st.electric_truncated(5, 1)), (-1, fam._central_terms(5, 1))))
    assert wrong != fam.block_truncated(5, 1)
    assert fam.block_truncated(5, 1) != fam.block_truncated(5, 2)


@pytest.mark.parametrize("L", [3, 4, 5])
def test_the_diagonal_part_is_cp_symmetric(L):
    d = fam.diagonal_part(L)
    assert fam.cp_image(d, 2 * L) == d
    assert fam.cp_image({frozenset([0]): 1}, 2 * L) == {frozenset([2 * L - 1]): -1}


def test_check_passes():
    assert fam.check(log=lambda line: None)


@pytest.mark.parametrize("size", fam.SIZES)
def test_members_carry_the_caps_of_the_chain_families_and_commuting_groups(size):
    task = fam.family_task(size)
    for name in fam.CHAINS:
        member = next(m for m in verify.load_family(verify.load_suite(), fam.CHAINS[name][0])["members"]
                      if m["size"] == size)
        assert [task[k] for k in ("max_ancillas", "max_gates", "max_dense_ops")] == \
               [member[k] for k in ("max_ancillas", "max_gates", "max_dense_ops")]
    assert task["t"] == fam.T_SHARED and len(task["terms"]) == {6: 22, 8: 34, 10: 44}[size]
    for grouping, names in fam.GROUPS.items():
        groups = fam.groups_of(task, grouping)
        assert len(groups) == 3 and sum(map(len, groups)) == len(task["terms"])
        for g in groups:
            assert all(baselines._commute(a, b) for (a, _), (b, _) in itertools.combinations(g, 2))
        assert fam.groups_of(task, grouping, names[::-1]) == groups[::-1]


def test_words_counts_distinct_angles_and_partners_factor_by_factor():
    groups = [[("ZI", 1.0), ("IZ", -1.0)], [("XX", 0.5), ("YY", 0.25)]]
    # One second-order step: the first group for half the time, the second for all of it, the first again.
    assert fam.step_angles(groups, 1.0, 2) == [[0.5, 0.5], [0.5, 0.25], [0.5, 0.5]]
    assert fam.words(groups, 1.0, 2) == (2, 6, 4)
    assert fam.rotations(groups, 1.0, 2, 3) == 2 * 4 + 2 * 3


def test_twenty_percent_either_way():
    assert fam.differs(1.21, 1.0) and fam.differs(1.0, 1.21) and not fam.differs(1.19, 1.0) and not fam.differs(5, 5)


def test_chain_figures_are_those_of_the_committed_baselines():
    c = fam.load()["chains"]
    sid = "baseline-hubbard-chain-bm4-even-odd-hopping-2-ancillas"
    assert fam.chain_entry(ROOT / "submissions" / sid) == c["hubbard"][sid]  # counted again from the committed circuits
    assert fam.chain_figure(c["heisenberg"], 8, "o4", baselines.BOND_BLOCKS, None) == 12196
    assert fam.chain_figure(c["hubbard"], 10, "bm4", "even-odd-hopping", 2, "t_depth") == 3882
    levers = fam.chain_levers(10)
    assert levers["heisenberg"]["M1"] == pytest.approx(15502 / 21700)
    assert levers["hubbard"]["M4-T"] == pytest.approx(21562 / 29276) and levers["hubbard"]["M2"] == 1.0
    assert levers["hubbard"]["M3"] == 5


def test_stored_rows_passed_within_the_caps():
    rows = fam.load()["rows"]
    assert rows
    for key, row in rows.items():
        t, size, formula, grouping, tail = key.split("/")
        size, ancillas = int(size[:-1]), int(tail.rsplit("-", 1)[1])
        assert row["order"] == fam.load()["orders"]["/".join((t, f"{size}q", formula, grouping))]["order"]
        if not row["passed"]:
            continue
        cap = fam.DENSE_OP_CAPS[size]
        assert row["ancillas"] == ancillas <= fam.MAX_ANCILLAS and row["gates"] <= fam.MAX_GATES
        assert row["dense_ops"] <= (cap[ancillas] if isinstance(cap, list) else cap)
        assert row["error"] <= row["error_upper"] <= fam.EPS


def test_a_stored_six_qubit_baseline_rebuilds_to_the_same_figures():
    key = "t0.38/6q/4/even-odd-diagonal/plain-0"
    stored, again = fam.load()["rows"][key], fam.rebuild(key, log=lambda line: None)
    assert again["passed"] and [again[k] for k in ("t_count", "t_depth", "dense_ops")] == \
        [stored[k] for k in ("t_count", "t_depth", "dense_ops")]
    assert again["error"] == pytest.approx(stored["error"], rel=1e-6)
