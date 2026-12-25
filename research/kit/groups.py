"""Commuting groups of Pauli terms, and one Clifford that turns a whole group into products of Z."""

import baselines as b

commuting_groups = b.commuting_groups  # greedy, in the order given
split_terms = b.split_terms  # by a rule: "pauli-type", "even-odd" or "even-odd-hopping"
inverse = b._inverse
_CONSERVED = {}


def conserved(task):
    """The conserved single-qubit terms of baselines.conserved_single_qubit_terms, kept per Hamiltonian: the check
    takes a dense commutator, which is slow at 10 qubits."""
    key = (task["system_qubits"], tuple((p, float(c)) for p, c in task["terms"]))
    if key not in _CONSERVED:
        _CONSERVED[key] = b.conserved_single_qubit_terms(task)
    return list(_CONSERVED[key])


def partition(task):
    """(terms to apply once, commuting groups of the rest), each a list of (Pauli string, coefficient).

    Greedy in task-file order. Of three groups the smallest goes second, because a symmetric formula applies
    that one most often. The rule reads only the terms, so it leaves an entry "general".
    """
    once = conserved(task)
    done = {p for p, _ in once}
    groups = commuting_groups([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done])
    if len(groups) == 3:
        groups.insert(1, groups.pop(min(range(3), key=lambda k: len(groups[k]))))
    return once, groups


def diagonalise(strings):
    """(C, images): Clifford gates C, and for each string P the (sign, Z string Q) with C P C^dag = sign Q.

    So exp(-i x P) is C, then exp(-i x sign Q), then C^dag. The strings must commute. A string independent of those
    before it becomes Z on a qubit of its own, so the rotations of an independent set all run in parallel
    (the idea of van den Berg and Temme, arXiv:2003.13599). The Clifford comes from plain elimination,
    one string at a time, and is not optimised for CNOTs.
    """
    if not all(b._commute(p, q) for i, p in enumerate(strings) for q in strings[:i]):
        raise ValueError("the strings of a group must commute")
    n = len(strings[0])
    rows = [[[ch in "XY" for ch in p], [ch in "YZ" for ch in p], 1] for p in strings]  # x bits, z bits, sign
    gates, used = [], set()

    def apply(name, *qs):
        gates.append([name, *qs])
        for row in rows:
            x, z, _ = row
            q = qs[-1]
            if name == "H":  # X <-> Z, Y -> -Y
                flip = x[q] and z[q]
                x[q], z[q] = z[q], x[q]
            elif name == "S":  # X -> Y, Y -> -X
                flip = x[q] and z[q]
                z[q] ^= x[q]
            else:  # CNOT
                c = qs[0]
                flip = x[c] and z[q] and x[q] == z[c]
                x[q] ^= x[c]
                z[c] ^= z[q]
            row[2] *= -1 if flip else 1

    for row in rows:
        # On the used qubits this string is already I or Z, because it commutes with the Z of each of them.
        free = [q for q in range(n) if q not in used and (row[0][q] or row[1][q])]
        if not free:
            continue  # a product of earlier strings
        for q in free:
            if row[0][q]:
                if row[1][q]:
                    apply("S", q)
                apply("H", q)
        pivot = free[-1]
        for q in range(n):
            if q != pivot and row[1][q]:
                apply("CNOT", q, pivot)
        used.add(pivot)
    return gates, [(s, "".join("Z" if v else "I" for v in z)) for _, z, s in rows]
