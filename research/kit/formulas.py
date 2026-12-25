"""Product formulas, and their circuit for any task the verifier simulates."""

import math

import baselines as b
import high_precision

from . import groups as grouping
from . import rotations

FORMULAS = high_precision.FORMULAS  # S2, S4, O4, BM4, S6, Y6, BM6, M8: (order, ramps, source)
symmetric_splitting = high_precision.splitting  # ramps from the first coefficients of a symmetric a_1 b_1 a_2 b_2 ...


def splitting(a, b):
    """The ramps of any two-group splitting exp(a_1 A) exp(b_1 B) exp(a_2 A) ..., symmetric or not."""
    if len(a) - len(b) not in (0, 1) or max(abs(math.fsum(a) - 1), abs(math.fsum(b) - 1)) > 1e-12:
        raise ValueError("a and b must each add up to 1, with as many a as b or one more")
    ramps, back = [], 0.0
    for x, y in zip(a, b):
        forth = x - back
        back = y - forth
        ramps += [forth, back]
    return ramps  # the last pass ends with the extra a, since both add up to 1


def schedule(n_groups, t, steps, formula):
    """[[group, time], ...] in time order, with neighbouring factors of one group merged.

    `formula` is a name from FORMULAS or a list of ramps: ramp j passes over the groups, forwards for even j and
    backwards for odd j, applying each for that share of the step. The shares add up to 1.
    """
    ramps = list(FORMULAS[formula][1] if isinstance(formula, str) else formula)
    if abs(math.fsum(ramps) - 1) > 1e-12:
        raise ValueError("the ramps of a formula must add up to 1")
    if len(ramps) % 2:
        ramps.append(0.0)  # so that every step starts forwards
    merged = []
    for k, dt in high_precision.factors(n_groups, t / steps, ramps * steps):
        if abs(dt) < 1e-14 * abs(t):
            continue
        if merged and merged[-1][0] == k:
            merged[-1][1] += dt
        else:
            merged.append([k, dt])
    return merged


def exponential(group, t, synth, precision, *, layer=rotations.plain, ancillas=(), offset=0, control=None):
    """exp(-i t sum of c P) for a commuting group, or its version controlled on `control`.

    The Clifford that diagonalises the group is never controlled: without the rotations it cancels against its inverse.
    `offset` is the circuit qubit of character 0 of the strings.
    """
    frame, images = grouping.diagonalise([p for p, _ in group])
    terms = [(q, 2.0 * c * t * sign) for (_, c), (sign, q) in zip(group, images)]
    terms.sort(key=lambda term: term[0].count("Z"))  # rotations on a qubit of their own first, in one layer
    gates = [[g[0], *(q + offset for q in g[1:])] for g in frame]
    undo = grouping.inverse(gates)
    for disjoint in b.disjoint_layers(terms):
        parity, turns = [], []
        for string, angle in disjoint:
            *others, last = [q + offset for q, ch in enumerate(string) if ch == "Z"]
            parity += [["CNOT", q, last] for q in others]
            turns.append((last, angle))
        core = (layer(turns, synth, precision, ancillas) if control is None
                else rotations.controlled(turns, control, synth, precision))
        gates += parity + core + parity[::-1]
    return gates + undo


def options(task, *, layer=rotations.plain, ancillas=0):
    """The keyword arguments of `exponential` for this task: offset, control, layer and ancillas."""
    if task.get("check") == "bound":
        raise ValueError("a task checked by a bound takes a formula, not a circuit: see certified_formula in baselines")
    controlled, n = bool(task["controlled"]), task["target_qubits"]
    if controlled and (ancillas or layer is not rotations.plain):
        raise ValueError("a controlled task uses rotations.controlled, without ancillas")
    return {"layer": layer, "ancillas": range(n, n + ancillas), "offset": int(controlled),
            "control": 0 if controlled else None}


def opening(task, synth, precision, **kw):
    """The gates every circuit starts with: the identity term's phase on the control, and the conserved terms once."""
    t, gates = float(task["t"]), []
    if task["controlled"]:  # the identity term is a phase of the |1> branch
        identity = math.fsum(c for p, c in task["terms"] if set(p) == {"I"})
        gates += rotations.plain([(0, -identity * t)], synth, precision)
    once, _ = grouping.partition(task)
    if once:
        gates += exponential(once, t, synth, precision, **kw)
    return gates


def finish(task, gates, ancillas=0):
    """The verifier's circuit of a gate list, after the kit's peephole pass, with exact rotations as RZ gates."""
    n = task["target_qubits"] + ancillas
    gates = b.peephole_circuit(n, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"task_id": task["id"], "n_qubits": n, "gates": gates}


def product(task, factors, synth, precision=None, *, layer=rotations.plain, ancillas=0):
    """The circuit of exp(-i dt_k G_k) for [(group G_k, dt_k), ...] in time order, after `opening`.

    Each G_k is a commuting list of (Pauli string, coefficient). The conserved single-qubit terms are in `opening`,
    so the factors must leave them out. Any schedule fits here: a formula's, a random sample's, a hand-made one.
    """
    kw = options(task, layer=layer, ancillas=ancillas)
    gates = opening(task, synth, precision, **kw)
    for group, dt in factors:
        gates += exponential(group, dt, synth, precision, **kw)
    return finish(task, gates, ancillas)


def circuit(task, synth, *, formula, steps, precision=None, groups=None, layer=rotations.plain, ancillas=0):
    """The circuit of `steps` steps of `formula`, for an uncontrolled or controlled task.

    `groups` replaces the greedy groups, as lists of (Pauli string, coefficient) in the order the formula takes them.
    Conserved single-qubit terms are applied once and are never part of `groups`. `layer` is one of
    the layouts in rotations.py; a controlled task has its own and takes no other.
    """
    options(task, layer=layer, ancillas=ancillas)  # refuses what does not fit before any work
    _, greedy = grouping.partition(task)
    groups = greedy if groups is None else groups
    factors = [(groups[k], dt) for k, dt in schedule(len(groups), float(task["t"]), steps, formula)]
    return product(task, factors, synth, precision, layer=layer, ancillas=ancillas)
