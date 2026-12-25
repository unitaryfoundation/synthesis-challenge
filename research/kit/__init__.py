"""Building blocks for challenge circuits. Untrusted: verify/ and site/ never import this package.

    groups     commuting groups of Pauli terms, and one Clifford that diagonalises a group
    rotations  Clifford+T words for Rz and controlled Rz, and layers of Rz: plain, paired, or phased through ancillas
    formulas   Suzuki, optimised and custom splittings, and the circuit of a formula for any simulated task
    errors     the verifier's error, fast enough to call in a loop
    randomised one fixed sample of qDRIFT or of a stochastically sparsified formula, with its seed
    swaps      a fermionic swap network, for Jordan-Wigner Hamiltonians of hopping, density and number terms
    phases     phase folding: rotations on one parity merged before synthesis
    ncf        Non-Clifford Fusion (arXiv:2510.13573): rotations of anticommuting strings merged onto one qubit
    halving    controlled symmetric formulas with one word per uncontrolled rotation (arXiv:2511.13855)

Most of it wraps baselines/baselines.py and spikes/, which stay where they are because entries pin
them by commit. A circuit is the verifier's {"task_id", "n_qubits", "gates"}. Qubit 0 is the most significant bit;
in a controlled task it is the control, and character k of a Pauli string acts on qubit k + 1.
research/AUTORESEARCH.md says how to go from here to an entry.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT / d) for d in ("verify", "baselines", "spikes")) if p not in sys.path]

from . import errors, formulas, groups, halving, ncf, phases, randomised, rotations, swaps  # noqa: E402

__all__ = ["errors", "formulas", "groups", "halving", "ncf", "phases", "randomised", "rotations", "swaps"]
