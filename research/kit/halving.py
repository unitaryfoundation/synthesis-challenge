"""Controlled product formulas with the rotations of the uncontrolled ones (Simon and Love, arXiv:2511.13855).

A symmetric formula is a palindrome of group factors. Its first half runs uncontrolled and its second half
"directionally controlled": each rotation is conjugated by a CNOT from the control, so it runs forwards when the
control is 1 and backwards when it is 0. On 0 the second half undoes the first, exactly when the rotations are exact;
on 1 the whole formula runs. One rotation word per rotation of the uncontrolled formula, instead of the two of a
textbook controlled rotation. A factor in the middle of the palindrome is either split in two (`middle="split"`, the
paper's figure) or applied once as a controlled factor from `rotations.controlled` (`middle="controlled"`).

`per_step=True` controls each step on its own, as the paper's figure draws it; `per_step=False` applies the same
construction to the whole circuit, which is one palindrome too, so only one factor sits in the middle. Qubit 0 is the
control and character k of a Pauli string acts on qubit k + 1, as in the rest of the kit.
"""

import math

import baselines as b

from . import formulas, rotations
from . import groups as grouping

PLAIN, DIRECTIONAL, CONTROLLED = "plain", "directional", "controlled"


def directional(turns, control, synth, precision):
    """Rz(angle) on each qubit when `control` is 1 and Rz(-angle) when it is 0, from one word each.

    The word W approximates Rz(-angle), and CNOT W CNOT is X W X on the 1 branch, which approximates Rz(angle).
    """
    cnots = [["CNOT", control, q] for q, _ in turns]
    return cnots + rotations.plain([(q, -angle) for q, angle in turns], synth, precision) + cnots


def exponential(group, t, synth, precision, mode, *, offset=1, control=0):
    """exp(-i t sum of c P) for a commuting group: uncontrolled, directional, or controlled on `control`."""
    if mode == CONTROLLED:
        return formulas.exponential(group, t, synth, precision, offset=offset, control=control)
    frame, images = grouping.diagonalise([p for p, _ in group])
    terms = [(q, 2.0 * c * t * sign) for (_, c), (sign, q) in zip(group, images)]
    terms.sort(key=lambda term: term[0].count("Z"))
    gates = [[g[0], *(q + offset for q in g[1:])] for g in frame]
    undo = grouping.inverse(gates)
    for disjoint in b.disjoint_layers(terms):
        parity, turns = [], []
        for string, angle in disjoint:
            *others, last = [q + offset for q, ch in enumerate(string) if ch == "Z"]
            parity += [["CNOT", q, last] for q in others]
            turns.append((last, angle))
        core = (rotations.plain(turns, synth, precision) if mode == PLAIN
                else directional(turns, control, synth, precision))
        gates += parity + core + parity[::-1]
    return gates + undo


def split(factors, middle="split"):
    """[(group, time, mode)] for a palindrome of (group, time) factors in time order."""
    factors = [(k, float(dt)) for k, dt in factors]
    m = len(factors)
    for (k, dt), (k2, dt2) in zip(factors, reversed(factors)):
        if k != k2 or not math.isclose(dt, dt2, rel_tol=1e-12, abs_tol=1e-15):
            raise ValueError("the factors are not a palindrome, so their halves are not inverse to each other")
    half = factors[: m // 2]
    out = [(k, dt, PLAIN) for k, dt in half]
    if m % 2:
        k, dt = factors[m // 2]
        out += ([(k, dt / 2, PLAIN), (k, dt / 2, DIRECTIONAL)] if middle == "split" else [(k, dt, CONTROLLED)])
    return out + [(k, dt, DIRECTIONAL) for k, dt in reversed(half)]


def plan(n_groups, t, steps, formula, *, per_step=False, middle="split"):
    """The factors of the circuit, [(group, time, mode)], before the terms applied once."""
    if per_step:
        one = formulas.schedule(n_groups, t / steps, 1, formula)
        return [f for _ in range(steps) for f in split(one, middle)]
    return split(formulas.schedule(n_groups, t, steps, formula), middle)


def count(plan_):
    """How many factors of each mode, a proxy for the rotation words."""
    out = {PLAIN: 0, DIRECTIONAL: 0, CONTROLLED: 0}
    for _, _, mode in plan_:
        out[mode] += 1
    return out


def circuit(task, synth, *, formula, steps, precision=None, groups=None, per_step=False, middle="split"):
    """The controlled circuit of `steps` steps of a symmetric `formula`, built as above, for a controlled task.

    The conserved single-qubit terms, if any, wrap the circuit: half of them uncontrolled at the start and half
    directional at the end, so that they too cancel on the 0 branch. The identity term is a phase on the control.
    """
    if not task["controlled"]:
        raise ValueError("the construction is for a controlled task")
    t, n = float(task["t"]), task["target_qubits"]
    once, greedy = grouping.partition(task)
    groups = greedy if groups is None else groups
    identity = math.fsum(c for p, c in task["terms"] if set(p) == {"I"})
    gates = rotations.plain([(0, -identity * t)], synth, precision)
    factors = plan(len(groups), t, steps, formula, per_step=per_step, middle=middle)
    if once:
        factors = [("once", t / 2, PLAIN)] + factors + [("once", t / 2, DIRECTIONAL)]
    for k, dt, mode in factors:
        gates += exponential(once if k == "once" else groups[k], dt, synth, precision, mode)
    gates = b.peephole_circuit(n, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"task_id": task["id"], "n_qubits": n, "gates": gates}
