"""The certified-blocks spike: it reproduces the verifier on one-term blocks, accepts correct block entries, and
refuses wrong blocks, dirty ancillas, overlapping blocks, blocks that do not match what they declare, and declared
parts that do not add up to H."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import certified_blocks as cb  # noqa: E402
import baselines as b  # noqa: E402
from verify import certified  # noqa: E402
import verify  # noqa: E402

SYNTH = b.GridSynth()
HEIS100 = "submissions/baseline-heisenberg-chain-100q-bm4-certified"
HUB100 = "submissions/baseline-hubbard-chain-100q-bm4-certified"


def small(model):
    task = cb.heisenberg_task(6, 0.4, eps=0.05) if model == "heisenberg" else cb.hubbard_task(6, 0.97, eps=0.05)
    return task, b.CERTIFIED_GROUPING[task["model"]]


def entry(model, steps=2, precision=1e-4, **kw):
    task, grouping = small(model)
    return task, cb.build(task, SYNTH, order=4, grouping=grouping, middle=2, steps=steps, precision=precision, **kw)


def replace_block(e, factor, index, blk):
    _, sys_q, anc_q = e.factors[factor][index]
    e.factors[factor][index] = (blk, sys_q, anc_q)
    return e


def first_with_ancilla(e):
    for k, f in enumerate(e.factors):
        for i, (blk, _, _) in enumerate(f):
            if blk.m:
                return k, i, blk
    raise AssertionError("no block with an ancilla")


@pytest.mark.parametrize("model", ["heisenberg", "hubbard"])
def test_one_term_blocks_reproduce_the_verifier(model):
    task, grouping = small(model)
    formula = b.certified_formula(task, SYNTH, order=4, grouping=grouping, middle=2, steps=2, precision=1e-3)
    ref = certified.certify(formula, task)
    e = cb.from_formula(formula)
    got = cb.certify(e, task)
    assert got["formula_bound"] == ref["formula_bound"]
    assert got["work"] == ref["work"]
    # The dense error of a one-term block is the word's error, to rounding, and each side has its own slack.
    assert abs(got["block_error"] - ref["word_error"]) < 1e-9
    want = certified.resources(formula, task["target_qubits"])
    assert cb.resources(e)["t_count"] == want["t_count"] and cb.resources(e)["t_depth"] == want["t_depth"]


@pytest.mark.parametrize("model", ["heisenberg", "hubbard"])
def test_a_correct_block_entry_passes_and_bounds_the_exact_error(model):
    task, e = entry(model, steps=3)
    ok, reason, cert = cb.check(e, task)
    assert ok, reason
    assert cert["ancillas"] == 3 and cert["max_leakage"] < 1e-3
    assert cert["certified_error"] >= cb.exact_error(e, task)
    plain = cb.build(task, SYNTH, order=4, grouping=small(model)[1], middle=2, steps=3, precision=1e-4,
                     construction="plain")
    assert cb.resources(e)["t_count"] < cb.resources(plain)["t_count"]
    assert cb.factor_operators(e) == cb.factor_operators(plain)


@pytest.mark.parametrize("model", ["heisenberg", "hubbard"])
def test_the_text_form_round_trips(model):
    task, e = entry(model)
    again = cb.parse(cb.dumps(task["id"], e))
    assert cb.resources(again) == cb.resources(e)
    assert cb.certify(again, task)["certified_error"] == cb.certify(e, task)["certified_error"]


@pytest.mark.parametrize("model", ["heisenberg", "hubbard"])
def test_a_wrong_block_is_refused(model):
    task, e = entry(model)
    k, i, blk = first_with_ancilla(e)
    gates = list(blk.gates)
    j = next(j for j, g in enumerate(gates) if g[0] == "T")
    gates[j] = ("Tdg", *gates[j][1:])
    ok, reason, cert = cb.check(replace_block(e, k, i, cb.Block(blk.n, blk.m, blk.terms, gates)), task)
    assert not ok and "certified error" in reason and cert["block_error"] > 0.1


@pytest.mark.parametrize("model", ["heisenberg", "hubbard"])
def test_a_dirty_ancilla_is_refused(model):
    task, e = entry(model, steps=3)
    k, i, blk = first_with_ancilla(e)
    # The ancilla is flipped at the end: the system part is right, the ancilla does not come back to |0>.
    flipped = cb.Block(blk.n, blk.m, blk.terms, [*blk.gates, ("X", blk.n)])
    ok, reason, cert = cb.check(replace_block(e, k, i, flipped), task)
    assert not ok and "dirty" in reason and cert["max_leakage"] > 0.99


def test_an_and_that_is_not_uncomputed_is_refused():
    task, e = entry("heisenberg", steps=3)
    k, i, blk = first_with_ancilla(e)
    # The bond block without the inverse of its AND: the phase is right on the system, the ancilla keeps the AND.
    kept = list(blk.gates)
    inverse = b._inverse(b._logical_and(0, 1, 2))
    j = max(j for j in range(len(kept)) if [list(g) for g in kept[j:j + len(inverse)]] == inverse)
    kept[j:j + len(inverse)] = []
    ok, reason, cert = cb.check(replace_block(e, k, i, cb.Block(blk.n, blk.m, blk.terms, kept)), task)
    assert not ok and "dirty" in reason and cert["max_leakage"] > 0.5


def test_an_ancilla_that_is_also_a_system_qubit_is_refused():
    task, e = entry("heisenberg")
    k, i, blk = first_with_ancilla(e)
    _, sys_q, _ = e.factors[k][i]
    e.factors[k][i] = (blk, sys_q, (sys_q[0],))
    ok, reason, _ = cb.check(e, task)
    assert not ok and "ancilla" in reason


def test_overlapping_blocks_in_a_factor_are_refused():
    task, e = entry("heisenberg")
    k, i, blk = first_with_ancilla(e)
    _, (a, c), anc = e.factors[k][i]
    e.factors[k].append((blk, (c, c + 1), (anc[0] + 1,)))  # shares qubit c, and XX on (a, c) does not commute
    ok, reason, _ = cb.check(e, task)
    assert not ok and "share system qubit" in reason


def test_overlapping_blocks_that_commute_are_the_existing_format():
    task, e = entry("heisenberg", steps=3)
    k, i, blk = first_with_ancilla(e)
    _, sys_q, anc = e.factors[k][i]
    half = [cb.Block(2, 0, [(p, c)], b.pauli_gadget(p, 2 * c, SYNTH, 1e-4)) for p, c in blk.terms]
    e.factors[k][i:i + 1] = [(h, sys_q, ()) for h in half]  # XX, YY and ZZ of one bond commute
    ok, reason, _ = cb.check(e, task)
    assert ok, reason


def test_a_block_that_is_exact_for_another_hamiltonian_is_refused():
    task, e = entry("hubbard")
    k, i, blk = first_with_ancilla(e)
    # A circuit that is right for the same terms at another coefficient, here the time of another factor.
    other = [(p, 1.5 * c) for p, c in blk.terms]
    built = (cb.hubbard_onsite_block if blk.n == 2 else
             (lambda t, s, p: cb.hubbard_hop_block(t, s, p, ancilla=True)))(dict(other) if blk.n == 2 else other,
                                                                          SYNTH, 1e-4)
    wrong = cb.Block(blk.n, blk.m, blk.terms, built.gates)
    assert cb.block_error(built)[0] < 1e-3 and cb.block_error(wrong)[0] > 0.01
    ok, reason, _ = cb.check(replace_block(e, k, i, wrong), task)
    assert not ok and "certified error" in reason


def test_declared_parts_that_do_not_add_up_to_h_are_refused():
    task, e = entry("heisenberg", steps=3)
    assert cb.check(e, task)[0]
    right = cb.certify(e, task)["formula_bound"]
    k, i, blk = first_with_ancilla(e)
    off = cb.heisenberg_bond_block({p: 1.2 * c for p, c in blk.terms}, SYNTH, 1e-4)  # right circuit, wrong part of H
    ok, reason, cert = cb.check(replace_block(e, k, i, off), task)
    assert cb.block_error(off)[0] < 1e-3
    assert not ok and cert["formula_bound"] > 5 * right
    task, e = entry("heisenberg", steps=3)
    k, i, _ = first_with_ancilla(e)
    del e.factors[k][i]
    assert not cb.check(e, task)[0]  # a bond left out of a factor stays in F(0) - H t / r


@pytest.mark.parametrize("sid", [HEIS100, HUB100])
def test_the_committed_100_qubit_entries_with_blocks(sid):
    """The committed entry with its bonds (and on-site terms) as blocks at its own precision, the rest its own words.

    Its factors are the committed ones, so its formula bound is the one the verifier passes, and its blocks add less
    error than the words they replace: so it passes. The bound itself takes minutes, and is run by the spike.
    """
    parsed = certified.parse((ROOT / sid / "circuit.txt").read_text(), sid)
    formula = parsed["formula"]
    recipe = json.loads((ROOT / sid / "submission.json").read_text())["recipe"]
    task, _ = verify.load_task(parsed["task_id"])
    e = cb.upgrade(formula, task["model"], SYNTH, recipe["rotation_precision"])
    cb.structure(e, task, max_ancillas=100)
    assert cb.factor_operators(e) == [{(x, z): c for x, z, c, _ in f} for f in formula.factors]
    words = sum(certified.word_error(w, c) + certified.word_slack(w) for f in formula.factors for _, _, c, w in f)
    blocks = cb.block_sum(e, {})
    assert blocks < words
    assert cb.resources(e)["t_count"] < 0.9 * certified.resources(formula, 100)["t_count"]
