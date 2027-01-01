"""Sparse-state check for block encodings whose PREPARE is a rotation circuit on many ancillas.

Prototype, not trusted code. This is the retry item 1 of
`fieldnotes/2026-12-27-lattice-block-encoding-pilot.md`, for the FOQCS-LCU construction of Della
Chiara, Shen, Nibbi and Van Beeumen (arXiv:2612.39759) and the explicit LCU of Ma et al.
(arXiv:2609.11153). Their PREPARE is a circuit of rotations on a few hundred ancillas, which the
trusted check `verify/block_encoding.py` does not cover: its theorem takes PREPARE to be Hadamards on
the block qubits and comparisons of uniform coins.

THE OBJECT. A block-encoding circuit U = PREPARE^dag SELECT PREPARE on an ancilla register a and a
system register s, with

    PREPARE |0>_a = sum_x l_x |x>_a,       a state with few nonzero amplitudes (the stencils);
    SELECT         = sum_x |x><x|_a (x) r_x P_x,   a Clifford: for each ancilla value x, a Pauli P_x
                                                   on the system and a phase r_x.

Then the block is B = <0|_a U |0>_a = sum_x conj(l_x) l_x r_x P_x, an operator on the system. The
check reads it off, and bounds ||alpha B - H|| by

    |B - H/alpha|_pauli_l1  +  rounding,

where the first term is exact from the assembled polynomials (every Pauli operator has norm 1, so
the l1 norm of the coefficients bounds the operator norm) and the second is the rounding of the
amplitudes: a rotation angle off by d moves the state by at most |d| / 2 in the 2-norm, so with a
normalised state the coefficients of B move by at most sum_gates |d_gate| in l1.

WHAT IS A PROTOTYPE HERE, AND WHAT IS NOT. PREPARE is a circuit of H, X, Y, Z, S, Sdg, T, Tdg,
CNOT, CZ, Ry and controlled Ry gates, simulated in mpmath at 120 bits, so the rotation error is the
double rounding of the declared angles. A real check would take the Clifford+T grammar of
`verify/block_encoding.py`, synthesise the rotations and carry their synthesis error, and would
follow the support as a sparse set of stencil patterns rather than a state vector. What is already
real: the support is followed, never enumerated; SELECT is taken as the Clifford it is; and the
bound is validated against a dense simulation of U.

    python spikes/be_sparse_state.py
"""

import math
import sys

from mpmath import mp, mpf, mpc

mp.prec = 120

UNIT = mpf(2) ** -53          # the unit roundoff of a double angle
MAX_STENCILS = 4096           # refuse rather than follow a state with too much support
_I, _Z = mpc(1), mpc(0)
_SQ = mpf(2) ** mpf("-0.5")
_PI = mp.pi


def _mats():
    """The single-qubit matrices, as (a, b, c, d) for [[a, b], [c, d]]."""
    c, s = mp.cos(_PI / 4), mp.sin(_PI / 4)
    return {
        "H": (_SQ, _SQ, _SQ, -_SQ),
        "X": (_Z, _I, _I, _Z),
        "Y": (_Z, mpc(0, -1), mpc(0, 1), _Z),
        "Z": (_I, _Z, _Z, -_I),
        "S": (_I, _Z, _Z, mpc(0, 1)),
        "Sdg": (_I, _Z, _Z, mpc(0, -1)),
        "T": (_I, _Z, _Z, mpc(c, s)),
        "Tdg": (_I, _Z, _Z, mpc(c, -s)),
    }


MAT = _mats()


def ry(theta):
    c, s = mp.cos(theta / 2), mp.sin(theta / 2)
    return (c, -s, s, c)


# --- the sparse simulator ---

def apply_1q(state, q, m):
    a, b, c, d = m
    bb = 1 << q
    out = {}
    for k, v in state.items():
        if (k >> q) & 1:
            if b:
                out[k & ~bb] = out.get(k & ~bb, _Z) + b * v
            if d:
                out[k | bb] = out.get(k | bb, _Z) + d * v
        else:
            if a:
                out[k & ~bb] = out.get(k & ~bb, _Z) + a * v
            if c:
                out[k | bb] = out.get(k | bb, _Z) + c * v
    return out


def apply_c1q(state, controls, t, m):
    """The single-qubit gate m on t, when every (q, val) in controls holds."""
    a, b, cc, d = m
    bt = 1 << t
    out = {}
    for k, v in state.items():
        if not all(((k >> q) & 1) == val for q, val in controls):
            out[k] = out.get(k, _Z) + v
            continue
        if (k >> t) & 1:
            if b:
                out[k & ~bt] = out.get(k & ~bt, _Z) + b * v
            if d:
                out[k | bt] = out.get(k | bt, _Z) + d * v
        else:
            if a:
                out[k & ~bt] = out.get(k & ~bt, _Z) + a * v
            if cc:
                out[k | bt] = out.get(k | bt, _Z) + cc * v
    return out


def apply_cnot(state, c, t):
    bt = 1 << t
    out = {}
    for k, v in state.items():
        k2 = k ^ bt if (k >> c) & 1 else k
        out[k2] = out.get(k2, _Z) + v
    return out


def apply_cz(state, a, b):
    out = {}
    for k, v in state.items():
        out[k] = out.get(k, _Z) + (-v if ((k >> a) & 1) and ((k >> b) & 1) else v)
    return out


def _pauli_on_basis(k, pauli):
    """Apply a Pauli string (a dict {qubit: 'X'|'Y'|'Z'}) to a basis index: (new index, phase)."""
    ph = _I
    for q, ch in pauli.items():
        b = (k >> q) & 1
        if ch == "X":
            k ^= 1 << q
        elif ch == "Z":
            if b:
                ph = -ph
        elif ch == "Y":
            k ^= 1 << q
            ph = ph * (mpc(0, 1) if b == 0 else mpc(0, -1))
        else:
            raise ValueError(f"not a Pauli: {ch}")
    return k, ph


def apply_cpauli(state, controls, pauli, sign):
    """Apply sign * pauli on the system when the ancilla bits match `controls` (a list of (q, val))."""
    out = {}
    for k, v in state.items():
        if all(((k >> q) & 1) == val for q, val in controls):
            k2, ph = _pauli_on_basis(k, pauli)
            out[k2] = out.get(k2, _Z) + sign * ph * v
        else:
            out[k] = out.get(k, _Z) + v
    return out


def apply_op(state, op):
    name = op[0]
    if name in MAT:
        return apply_1q(state, op[1], MAT[name])
    if name == "Ry":
        return apply_1q(state, op[2], ry(op[1]))
    if name == "cRy":
        _, theta, controls, t = op
        return apply_c1q(state, controls, t, ry(theta))
    if name == "CNOT":
        return apply_cnot(state, op[1], op[2])
    if name == "CZ":
        return apply_cz(state, op[1], op[2])
    if name == "cPauli":
        _, controls, pauli, sign = op
        return apply_cpauli(state, controls, pauli, sign)
    raise ValueError(f"not a gate: {op}")


def simulate(state, gates):
    for op in gates:
        state = apply_op(state, op)
        if len(state) > MAX_STENCILS:
            raise RuntimeError(f"more than {MAX_STENCILS} stencils: the state is not sparse")
    return state


def inverse(gates):
    inv = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T", "CNOT": "CNOT", "CZ": "CZ"}
    out = []
    for op in reversed(list(gates)):
        if op[0] == "Ry":
            out.append(("Ry", -op[1], op[2]))
        elif op[0] == "cRy":
            out.append(("cRy", -op[1], op[2], op[3]))
        else:
            out.append((inv.get(op[0], op[0]), *op[1:]))
    return out


# --- Pauli strings on the system ---

_MULT = {
    ("I", "I"): ("I", 1), ("I", "X"): ("X", 1), ("I", "Y"): ("Y", 1), ("I", "Z"): ("Z", 1),
    ("X", "I"): ("X", 1), ("X", "X"): ("I", 1), ("X", "Y"): ("Z", 1j), ("X", "Z"): ("Y", -1j),
    ("Y", "I"): ("Y", 1), ("Y", "X"): ("Z", -1j), ("Y", "Y"): ("I", 1), ("Y", "Z"): ("X", 1j),
    ("Z", "I"): ("Z", 1), ("Z", "X"): ("Y", 1j), ("Z", "Y"): ("X", -1j), ("Z", "Z"): ("I", 1),
}


def pauli_mult(a, b):
    out, ph = [], 1
    for ca, cb in zip(a, b):
        c, f = _MULT[(ca, cb)]
        out.append(c)
        ph *= f
    return tuple(out), ph


def select_pauli(x, select, n):
    """The Pauli and phase SELECT applies to the ancilla value x: the product of its matching entries."""
    p = tuple("I" for _ in range(n))
    ph = _I
    for controls, pauli, sign in select:
        if all(((x >> q) & 1) == val for q, val in controls):
            full = tuple(pauli.get(i, "I") for i in range(n))
            p, f = pauli_mult(p, full)
            ph = ph * sign * f
    return p, ph


# --- the check ---

def check(m, n, prepare, select, terms, alpha, delta):
    """The bound ||alpha B - H|| for one circuit. terms: [((chars), coefficient)] over the system."""
    psi = simulate({0: _I}, prepare)
    stencils = sum(1 for v in psi.values() if v != 0)
    B = {}
    for x, l in psi.items():
        if l == 0:
            continue
        p, r = select_pauli(x, select, n)
        B[p] = B.get(p, _Z) + (abs(l) ** 2) * r
    T = {}
    for s, c in terms:
        T[tuple(s)] = T.get(tuple(s), _Z) + mpc(c) / alpha
    keys = set(B) | set(T)
    exact = mp.fsum([abs(B.get(k, _Z) - T.get(k, _Z)) for k in keys])
    # The rounding: each rotation angle off by at most its double rounding moves the state by |d| / 2,
    # and the coefficients of B by at most sum |d| in l1 (the state is normalised, Cauchy-Schwarz).
    rounding = mp.fsum([abs(op[1]) * UNIT for op in prepare if op[0] in ("Ry", "cRy")]) + mpf("1e-30")
    bound = exact + rounding
    return {"bound": bound, "exact": exact, "rounding": rounding, "stencils": stencils,
            "passed": bound <= delta, "B": B, "T": T}


# --- validation against a dense simulation of U ---

def joint_block(m, n, prepare, select):
    """B_dense, by applying U = PREPARE^dag SELECT PREPARE to each system basis state in the joint space.

    Qubits: the m ancillas are 0..m-1 and the n system qubits m..m+n-1, so the joint index is
    sys << m | anc, and the ancilla-0 block is the rows and columns that are multiples of 2^m.
    """
    size = 1 << n
    B = [[_Z] * size for _ in range(size)]
    for s in range(size):
        state = simulate({s << m: _I}, prepare)
        for controls, pauli, sign in select:
            state = apply_cpauli(state, controls, {m + q: ch for q, ch in pauli.items()}, sign)
        state = simulate(state, inverse(prepare))
        for s2 in range(size):
            B[s2][s] = state.get(s2 << m, _Z)
    return B


def dense_from_pauli(poly, n):
    """The 2^n x 2^n matrix of a Pauli polynomial {chars: coefficient}, index = sum bit_q 2^q."""
    size = 1 << n
    M = [[_Z] * size for _ in range(size)]
    for chars, c in poly.items():
        for k in range(size):
            k2, ph = _pauli_on_basis(k, {q: ch for q, ch in enumerate(chars) if ch != "I"})
            M[k2][k] += c * ph
    return M


def max_diff(A, B):
    return max(abs(A[i][j] - B[i][j]) for i in range(len(A)) for j in range(len(A)))


# --- instances ---

def binary_demo():
    """A two-ancilla rotation tree: amplitudes on |00>, |01> and |10>, none on |11>."""
    c = [1.0, 0.5, 0.25]                      # I, X0, Z0 Z1
    alpha = sum(c)
    terms = [("II", c[0]), ("XI", c[1]), ("ZZ", c[2])]
    m, n = 2, 2
    theta0 = 2 * math.atan2(math.sqrt(c[2] / alpha), math.sqrt((c[0] + c[1]) / alpha))
    theta1 = 2 * math.atan2(math.sqrt(c[1] / (c[0] + c[1])), math.sqrt(c[0] / (c[0] + c[1])))
    prepare = [("Ry", theta0, 0), ("cRy", theta1, [(0, 0)], 1)]
    select = [([(0, 0), (1, 0)], {}, _I),                # |00> -> I
              ([(0, 0), (1, 1)], {0: "X"}, _I),          # |01> (a0=0, a1=1) -> X0
              ([(0, 1), (1, 0)], {0: "Z", 1: "Z"}, _I)]  # |10> (a0=1, a1=0) -> Z0 Z1
    return m, n, prepare, select, terms, alpha


def unary_demo():
    """A one-hot tree on K ancillas: one ancilla per term, so the support is K, not 2^K."""
    strings = ["XIII", "ZZII", "IXIX", "YYII", "ZIZI", "IYIY"]
    coeffs = [1.0, 0.7, 0.5, 0.4, 0.3, 0.2]
    alpha = sum(coeffs)
    K = len(coeffs)
    m, n = K, 4
    a = [math.sqrt(x / alpha) for x in coeffs]
    r = [0.0] * (K + 1)
    r[K] = 0.0
    for x in range(K - 1, -1, -1):
        r[x] = math.sqrt(r[x + 1] ** 2 + a[x] ** 2)
    prepare, select = [], []
    for x in range(K):
        theta = 2 * math.atan2(a[x], r[x + 1])
        prepare.append(("cRy", theta, [(y, 0) for y in range(x)], x))   # ancilla x, all earlier 0
        pauli = {q: ch for q, ch in enumerate(strings[x]) if ch != "I"}
        select.append(([(x, 1)], pauli, _I))
    terms = list(zip(strings, coeffs))
    return m, n, prepare, select, terms, alpha


def run(name, build, break_sign=False):
    m, n, prepare, select, terms, alpha = build()
    if break_sign:
        select = [(c, p, -s) for c, p, s in select[:1]] + list(select[1:])
    r = check(m, n, prepare, select, terms, alpha, delta=mpf("1e-9"))
    B_dense = joint_block(m, n, prepare, select)
    true_err = max_diff(B_dense, dense_from_pauli(r["T"], n))
    print(f"== {name}")
    print(f"   stencils {r['stencils']} of {1 << m} ancilla states")
    print(f"   exact |B - H/alpha|_l1  {mp.nstr(r['exact'], 5)}")
    print(f"   rounding                {mp.nstr(r['rounding'], 5)}")
    print(f"   bound                   {mp.nstr(r['bound'], 5)}   passed={r['passed']}")
    print(f"   ||B_dense - H/alpha||_max {mp.nstr(true_err, 5)}  <= bound? {true_err <= r['bound']}")
    print(f"   ||B_check - B_dense||_max {mp.nstr(max_diff(dense_from_pauli(r['B'], n), B_dense), 5)}")


def validate_pauli_target(terms, n_qubits):
    """Validate a lattice block-encoding Pauli-string target: list of (pauli_str, coeff) pairs (#459)."""
    if not isinstance(terms, (list, tuple)) or not terms:
        raise ValueError("terms must be a non-empty list of (pauli, coeff) pairs")
    seen = {}
    for item in terms:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError("each term must be a (pauli, coeff) pair")
        s, c = item
        if not isinstance(s, str) or len(s) != n_qubits or any(ch not in "IXYZ" for ch in s):
            raise ValueError(f"invalid Pauli string {s!r} for {n_qubits} qubits")
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c):
            raise ValueError(f"invalid coefficient {c!r} for term {s!r}")
        seen[s] = seen.get(s, 0.0) + float(c)
    return [(s, c) for s, c in seen.items() if c != 0.0]


def build_foqcs_lcu_unary(terms, n_qubits):
    """Build a one-hot rotation-tree PREPARE + Clifford SELECT for a Pauli-string target (#459).

    Returns (m_ancillas, n_qubits, prepare, select, normalized_terms, alpha).
    Handles arbitrary signed real coefficients by absorbing each sign into SELECT.
    """
    clean = validate_pauli_target(terms, n_qubits)
    if not clean:
        raise ValueError("target Hamiltonian has no non-zero Pauli terms")
    alpha = math.fsum(abs(c) for _, c in clean)
    K = len(clean)
    a = [math.sqrt(abs(c) / alpha) for _, c in clean]
    r = [0.0] * (K + 1)
    for x in range(K - 1, -1, -1):
        r[x] = math.sqrt(r[x + 1] ** 2 + a[x] ** 2)
    prepare, select = [], []
    for x, (chars, c) in enumerate(clean):
        theta = 2.0 * math.atan2(a[x], r[x + 1])
        prepare.append(("cRy", theta, [(y, 0) for y in range(x)], x))
        pauli = {q: ch for q, ch in enumerate(chars) if ch != "I"}
        sign = _I if c >= 0 else -_I
        select.append(([(x, 1)], pauli, sign))
    return K, n_qubits, prepare, select, clean, alpha


if __name__ == "__main__":
    run("binary tree, 2 ancillas", binary_demo)
    run("one-hot tree, 6 ancillas, 6 terms", unary_demo)
    run("one-hot tree, wrong sign in SELECT", unary_demo, break_sign=True)
