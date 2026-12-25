"""The truncated Schwinger spike: its builder against the paper's own forms, and the groups it hands the bound."""

import itertools
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import build_suite  # noqa: E402
import schwinger_truncated as spike  # noqa: E402
import verify  # noqa: E402


@pytest.mark.parametrize("L", [4, 6, 8])
def test_eq5_at_lambda_one_is_the_papers_pauli_form(L):
    assert spike.without_identity(spike.electric_truncated(L, 1)) == spike.electric_eq6(L)


@pytest.mark.parametrize("L", [3, 4])
def test_untruncated_forms_agree_on_the_zero_charge_sector(L):
    trunc, cp, full = spike.electric_truncated(L, L), spike.electric_cp(L), spike.electric_full(L)
    for bits in itertools.product((0, 1), repeat=2 * L):
        if sum(bits) == L:
            assert spike.value(trunc, bits) == spike.value(cp, bits) == spike.value(full, bits)


def test_hundred_qubit_terms_and_groups():
    terms = spike.terms(spike.SITES)
    assert len(terms) == 540 and len({p for p, _ in terms}) == 540
    ranges = [max(q for q, ch in enumerate(p) if ch != "I") - min(q for q, ch in enumerate(p) if ch != "I")
              for p, _ in terms]
    assert max(ranges) == 3
    for grouping in spike.GROUPINGS:
        groups = spike.split_terms([(p, c) for p, c in terms], grouping)
        assert len(groups) == 3 and sum(map(len, groups)) == 540
        for g in groups:
            assert all(spike.baselines._commute(a, b) for (a, _), (b, _) in itertools.combinations(g, 2))


@pytest.mark.parametrize("L", [3, 4, 5, 50])
def test_the_suite_builder_reproduces_the_spike(L):
    """suite/generate/build_suite.py builds the task from its own copy of the spike's form: the same terms, in order."""
    assert [list(t) for t in build_suite.schwinger_truncated(L)] == spike.terms(L)


def test_the_task_file_holds_the_spikes_terms_and_time():
    task, _ = verify.load_task("lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3")
    assert task["model"] == "schwinger_truncated" and task["terms"] == spike.terms(spike.SITES) and len(task["terms"]) == 540
    assert task["lambda1_t"] == pytest.approx(78.60965, abs=5e-6)
    # the time is the spectral rule on the 10-qubit member, over the full space
    member = build_suite.schwinger_truncated(spike.FAMILY_SITES)
    evals = build_suite.eigh(build_suite.hamiltonian_matrix(10, member), eigvals_only=True)
    assert build_suite.spectral_rule_time(evals) == task["t"] == 0.38
