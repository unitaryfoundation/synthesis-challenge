"""A fermionic swap network: every pair of modes meets on neighbouring qubits, so no term needs a Jordan-Wigner string.

Kivlichan, McClean, Wiebe, Gidney, Aspuru-Guzik, Chan and Babbush, "Quantum simulation of electronic structure with
linear depth and connectivity", arXiv:1711.04789. Layers of fermionic swaps on alternate neighbouring pairs, n layers
for n modes, reverse the order of the modes and bring every pair together once. Where a pair meets, its hopping and
density terms run as one two-qubit block on neighbours. A second-order step runs the network forward for half the step,
applies the number terms with the modes reversed, and runs it backward for the other half, which puts the modes back.

It reads any Hamiltonian made of Jordan-Wigner hopping h (X Z..Z X + Y Z..Z Y), density v Z Z and number z Z terms,
such as the Hubbard tasks, and refuses any other. On a chain whose spins sit side by side the strings it removes are
short, so it saves CNOTs, not T gates; its use is as a layout to start from where strings are long, such as the
2x2 ring, or for a machine with neighbour-only links. The fermionic swaps are Cliffords and are never controlled:
on the |0> branch of a controlled task each step's forward and backward networks cancel.
"""

from . import formulas
from . import groups as grouping
from . import rotations

FOURTH_ORDER = 1 / (4 - 4 ** (1 / 3))  # Suzuki's weight: steps p, p, 1 - 4p, p, p of the second-order step


def fermionic_terms(task):
    """(couplings {(p, q): (h, v)} for p < q, numbers {p: z}): the terms of the task, but the conserved ones.

    h is the coefficient of both X_p Z..Z X_q and Y_p Z..Z Y_q, v that of Z_p Z_q, z that of Z_p. A string listed more
    than once counts with the sum of its coefficients, whatever its kind. ValueError if a term has any other form, or
    if a hopping's X and Y halves differ.
    """
    once, _ = grouping.partition(task)
    done = {p for p, _ in once}
    halves, density, numbers = {}, {}, {}
    for string, c in task["terms"]:
        if set(string) == {"I"} or string in done:
            continue
        at = [k for k, ch in enumerate(string) if ch != "I"]
        letters = "".join(string[k] for k in at)
        if letters == "Z":
            numbers[at[0]] = numbers.get(at[0], 0.0) + float(c)
        elif letters == "ZZ":
            density[(at[0], at[1])] = density.get((at[0], at[1]), 0.0) + float(c)
        elif (len(at) >= 2 and letters[0] == letters[-1] and letters[0] in "XY" and set(letters[1:-1]) <= {"Z"}
              and at == list(range(at[0], at[-1] + 1))):
            half = halves.setdefault((at[0], at[-1]), {})
            half[letters[0]] = half.get(letters[0], 0.0) + float(c)
        else:
            raise ValueError(f"{string} is not a Jordan-Wigner hopping, density or number term")
    couplings = {}
    for pair, h in halves.items():
        if set(h) != {"X", "Y"} or abs(h["X"] - h["Y"]) > 1e-12:
            raise ValueError(f"the hopping between modes {pair} needs equal X Z..Z X and Y Z..Z Y terms")
        couplings[pair] = (h["X"], 0.0)
    for pair, v in density.items():
        couplings[pair] = (couplings.get(pair, (0.0, 0.0))[0], v)
    return couplings, numbers


def network(n):
    """The layers of an odd-even transposition network on n modes: [[position, ...], ...], swapping (i, i + 1)."""
    return [list(range(k % 2, n - 1, 2)) for k in range(n)]


def forward_pass(n, couplings):
    """(operations, order): [("couple", position, (p, q)) or ("swap", position), ...] in time order, and the mode at
    each position afterwards. Each coupled pair is applied once, when it first meets; swaps after the last coupling are
    left out, since the backward pass would undo them at once."""
    order, ops, left = list(range(n)), [], set(couplings)
    for layer in network(n):
        for i in layer:
            pair = tuple(sorted(order[i:i + 2]))
            if pair in left:
                ops.append(("couple", i, pair))
                left.discard(pair)
            ops.append(("swap", i))
            order[i], order[i + 1] = order[i + 1], order[i]
    if left:
        raise AssertionError("the network missed a pair")  # never: an odd-even network reverses the order
    while ops and ops[-1][0] == "swap":
        i = ops.pop()[1]
        order[i], order[i + 1] = order[i + 1], order[i]
    return ops, order


def fermionic_swap(i, offset, backward=False):
    """SWAP then CZ on qubits i and i + 1: the exchange of two neighbouring Jordan-Wigner modes. Backward, the same
    unitary with its gates in mirror order, so that a pass and its mirror cancel gate by gate."""
    a, b = i + offset, i + 1 + offset
    gates = [["CNOT", a, b], ["CNOT", b, a], ["CNOT", a, b], ["CZ", a, b]]
    return gates[::-1] if backward else gates


def circuit(task, synth, *, steps, order=2, precision=None, layer=rotations.plain, ancillas=0):
    """`steps` second-order (or Suzuki fourth-order) steps of the swap network, for an uncontrolled or controlled task."""
    kw = formulas.options(task, layer=layer, ancillas=ancillas)
    couplings, numbers = fermionic_terms(task)
    n, offset = task["system_qubits"], kw.pop("offset")
    ops, middle = forward_pass(n, couplings)
    where = {mode: k for k, mode in enumerate(middle)}
    if order == 2:
        weights = [1.0]
    elif order == 4:
        weights = [FOURTH_ORDER, FOURTH_ORDER, 1 - 4 * FOURTH_ORDER, FOURTH_ORDER, FOURTH_ORDER]
    else:
        raise ValueError("order is 2 or 4")
    dt = float(task["t"]) / steps

    def couple(i, pair, time):
        h, v = couplings[pair]
        group = [(s, c) for s, c in (("XX", h), ("YY", h), ("ZZ", v)) if c]
        return formulas.exponential(group, time, synth, precision, offset=i + offset, **kw)

    gates = formulas.opening(task, synth, precision, offset=offset, **kw)
    for _ in range(steps):
        for w in weights:
            half = w * dt / 2
            for op in ops:
                gates += couple(op[1], op[2], half) if op[0] == "couple" else fermionic_swap(op[1], offset)
            for mode, z in sorted(numbers.items()):
                gates += formulas.exponential([("Z", z)], w * dt, synth, precision, offset=where[mode] + offset, **kw)
            for op in reversed(ops):
                gates += couple(op[1], op[2], half) if op[0] == "couple" else fermionic_swap(op[1], offset, True)
    return formulas.finish(task, gates, ancillas)

