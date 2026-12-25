"""Clifford+T words for rotations, and the ways to lay out several rotations on distinct qubits.

A layer function takes [(qubit, angle), ...], a synthesizer, a precision and a list of clean ancillas, and returns gates
for the product of Rz(angle) = exp(-i angle Z / 2). With `ExactRz` in place of `GridSynth` every
layer is plain RZ gates, which gives the formula's own error.
"""

import functools
import math

import baselines as b
import paired_rotations

GridSynth, ExactRz = b.GridSynth, b.ExactRz


def t_count(gates):
    return sum(g[0] in ("T", "Tdg") for g in gates)


@functools.lru_cache(maxsize=None)
def axis_word(axis, precision):
    """V, in time order, with V^dag Z V within `precision` of axis.sigma, for a unit vector `axis`.

    A meet-in-the-middle search on the Bloch sphere (baselines/axis_words.py). Only the axis is fixed, so V needs
    about 2 log2(1/precision) T gates where a gridsynth rotation needs 3. It takes seconds per axis at 1e-5, far longer
    below that, and up to 200 MB. Words are kept, so equal angles cost one search.
    """
    return b._axis_word(axis, None, precision)


def plain(rotations, synth, precision, ancillas=()):
    """One word per rotation."""
    return [[g, q] for q, angle in rotations for g in synth.synthesize_rz(angle, precision)]


def paired(rotations, synth, precision, ancillas=()):
    """Two rotations of equal size as one parity-controlled gate: about 4 log2(1/precision) T gates instead of 6."""
    return paired_rotations.rotation_layer(rotations, synth, precision)


def hamming_weight(rotations, synth, precision, ancillas=()):
    """Three rotations of equal size as two, through a full adder and one clean ancilla (arXiv:1902.10673).

    The adder and its inverse cost 8 T gates, so a set of rotations is shared only when that saves T gates.
    """
    if not ancillas:
        raise ValueError("Hamming-weight phasing needs a clean ancilla")
    if isinstance(synth, ExactRz):
        return plain(rotations, synth, precision)
    sizes, out = {}, []
    for q, angle in rotations:
        angle = math.remainder(angle, 2 * math.pi)
        sizes.setdefault(round(abs(angle), 12), []).append((q, angle))
    for same in sizes.values():
        shared = b._equal_rotations(same, lambda x, q: plain([(q, x)], synth, precision), list(ancillas))
        out += min(shared, plain(same, synth, precision), key=t_count)
    return out


def controlled(rotations, control, synth, precision):
    """Rz(angle) on each qubit when `control` is 1, and exactly nothing when it is 0.

    On 1 each is X V^dag Z V, with V^dag Z V = cos(angle/2) X - sin(angle/2) Y. That is two axis words instead of the two
    half rotations of the textbook circuit, so a third fewer T gates. In time order it is V, CZ, V^dag, CNOT with V
    from the meet-in-the-middle search of axis_word: the controlled-rotation synthesis that the `-mitm` entries name.
    """
    cnots = [["CNOT", control, q] for q, _ in rotations]
    if isinstance(synth, ExactRz):
        half = [(q, angle / 2) for q, angle in rotations]
        return plain(half, synth, None) + cnots + plain([(q, -x) for q, x in half], synth, None) + cnots
    words = [(q, axis_word((math.cos(angle / 2), -math.sin(angle / 2), 0.0), precision)) for q, angle in rotations]
    return ([[g, q] for q, v in words for g in v] + [["CZ", control, q] for q, _ in rotations]
            + [[g, q] for q, v in words for g in b._inverse_word(v)] + cnots)
