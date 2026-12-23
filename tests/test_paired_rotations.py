"""The pairing gadget of spikes/paired_rotations.py is the two rotations it replaces."""

import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import paired_rotations as pr  # noqa: E402
import verify  # noqa: E402

PRECISION = 1e-4


def rz(angle):
    return np.diag([np.exp(-0.5j * angle), np.exp(0.5j * angle)])


@pytest.mark.parametrize("a, c", [(0.3, 0.3), (0.3, -0.3), (-1.1, 1.1), (-0.07, -0.07)])
def test_a_pair_of_equal_rotations(a, c):
    gates = pr.rotation_layer([(0, a), (1, c)], pr.b.GridSynth(), PRECISION)
    V, _, _ = verify.simulate_isometry(2, 2, [(g[0], tuple(g[1:])) for g in gates])
    target = np.kron(rz(a), rz(c))  # qubit 0 is the leftmost factor
    assert verify.phase_invariant_isometry_error(V, list(range(4)), target)["achieved_error"] < 2 * PRECISION
