"""What each task asks for: the "The problem" block at the top of every task and family page.

Two kinds of text live here, and both return HTML:

- Hand-written: PROBLEMS, one Problem per model of the suite. It says what the model is, what a qubit stands for, why
  anyone cares and where the difficulty is. It holds no figure of the board, and no figure of a task that the task
  file could contradict: tests expand the lattice formulas and compare them with the task files.
- Generated from the pinned task file and the board: term counts, caps, the pass condition, the worked example and the
  best figures so far.

The binding definitions are verify/verify.py and, for a task checked by a bound, verify/certified.py. This module only
puts them into words and equations.
"""

import dataclasses
import html
import math

import numpy as np

from site_render import REPO

# The sources a task description names, and where the task departs from them. The descriptions are in frozen task
# files, so a clarification can only be made here. {t} is the task's time.
_CHILDS = ("The couplings and the range of the field are those of <a href='{rel}references.html#childs2018toward'>Childs et "
           "al.</a> The rest differs: the paper puts the spins on a ring (periodic boundaries) and evolves them for t = n, "
           "the number of spins. Here the chain has open ends and t = {t}, so gate counts in the paper do not compare "
           "with these.")
_CHILDS_RING = ("This is the instance of <a href='{rel}references.html#childs2018toward'>Childs et al.</a> at n = 100: the "
                "ring, t = n and &epsilon; = 10<sup>&minus;3</sup> in the spectral norm. They average over random fields, and "
                "this task pins one draw. Their provable count for a fourth-order product formula is 1,010,829,937,718 T, "
                "by an error bound of 2018; no later provable T-count for this instance was found. The bound here, of the "
                "kind of <a href='{rel}references.html#childs2021theory'>Childs et al. (2021)</a>, is far tighter, and that "
                "is most of the gap to an entry's T-count, not better compilation. Their empirical counts, about 1.35 "
                "&times; 10<sup>9</sup> T at fourth order and 9.7 &times; 10<sup>8</sup> T for their best product formula, "
                "are below this task's baseline.")
_BEVERLAND = ("<a href='{rel}references.html#beverland2022assessing'>Beverland et al.</a> cost this problem class, a 2D "
              "transverse-field Ising model of 100 spins with a fourth-order formula. This is not their instance: they do "
              "not state J, g, t or the boundaries, and their error budget is a probability of failure that leaves out the "
              "Trotter error, so their counts do not compare with these.")
_CAMPBELL = ("<a href='{rel}references.html#campbell2022early'>Campbell</a> costs 2D Hubbard lattices for phase estimation "
             "and places the hard regime at 4 &lt; U/&tau; &lt; 12, where &tau; is the hopping; here U/&tau; = 4, at its lower "
             "edge. His counts are for estimating an energy, with another measure of error, so they do not compare with these.")
_BAY_SMIDT = ("<a href='{rel}references.html#baysmidt2025fault'>Bay-Smidt et al.</a> cost Hubbard models on hexagonal lattices "
              "for phase estimation, with U = 4 in their resource plots, as here. Their lattices are periodic and this one is "
              "open, and their counts are for estimating an energy, with another measure of error, so they do not compare with "
              "these.")
_ERICKSON = ("This is the kagome point of the MegaQuOp benchmark of <a href='{rel}references.html#erickson2026quantum'>Erickson "
             "et al.</a>, with their &tau; = &tau;' = 1 and U = 4, on their 48 sites, at t = {t}, the 128 steps of &delta;t = 0.1 "
             "of their circuit. Their lattice is periodic; this one is open, without the 15 bonds that cross an edge, because "
             "the Jordan&ndash;Wigner strings of those bonds put a single fourth-order step of the bound over any work cap "
             "the check can meet in time. Their 30,720 rotations are for the periodic lattice, with a heuristic Trotter "
             "error and a sampling overhead for the rotations, so they do not compare directly with these.")
_FARRELL = ("The Hamiltonian is that of <a href='{rel}references.html#farrell2024quantum'>Farrell et al.</a>, with their m = 0.5, "
            "g = 0.3 and the electric interaction truncated beyond one spatial site (their Eq. 6). They run it on 112 qubits, "
            "here 100, with a second-order formula for t = 1 to 14; here t = {t}, by the spectral rule on the 10-qubit member. "
            "Their truncation was derived for states of zero total charge, but the bound here certifies the operator on every "
            "state. They give no fault-tolerant count, so no figure of theirs compares.")
_DECKER = ("The model is of the class that <a href='{rel}references.html#decker2022many'>Decker et al.</a> study, and not their "
           "instance: they look at eigenstates, not at dynamics, and find localization only at a much stronger field than the one "
           "here. <a href='{rel}references.html#yoshioka2024hunting'>Yoshioka et al.</a> cost a relative on 6 &times; 6 sites, with "
           "a second kind of coupling and no field, for estimating a ground-state energy, so their counts do not compare with these.")
_SUN = ("This is the chain of <a href='{rel}references.html#sun2026quantum'>Sun et al.</a> as their Eq. S14 writes it, with "
        "their J, h<sub>x</sub>, h<sub>z</sub>, open ends, n = 100 and t = n / 2. Their main text calls h<sub>x</sub> the "
        "transverse field, while in Eq. S14 it lies along the coupling; the task follows Eq. S14. Their error target is an "
        "additive error of 0.1 or 0.01 on one observable from the state |0&hellip;0&#10217;, not &epsilon; in the spectral "
        "norm on every state, and they give no T-count, so their figures do not compare with these.")
_FARRELL_T14 = ("The Hamiltonian is that of <a href='{rel}references.html#farrell2024quantum'>Farrell et al.</a>, with their m = 0.5, "
                "g = 0.3 and the electric interaction truncated beyond one spatial site (their Eq. 6). They run it on 112 qubits, "
                "here 100, with a second-order formula for t = 1 to 14; here t = {t}, their longest evolution time. "
                "Their truncation was derived for states of zero total charge, but the bound here certifies the operator on every "
                "state. They give no fault-tolerant count, so no figure of theirs compares.")
_HARIPRAKASH = ("The field digitization follows <a href='{rel}references.html#hariprakash2024strategies'>Hariprakash et al.</a> "
                "(Eqs. 121 to 128) with the symmetric Fourier transform of <a href='{rel}references.html#klco2019digitization'>Klco and Savage</a>, "
                "open boundaries, m = 1 and &lambda; = 1. The time t = {t} is nine times the spectral rule's time so second-order "
                "formulas take 12 steps rather than one.")
_BUROV = ("The shifts and couplings are those of Table S1 of <a href='{rel}references.html#burov2026onestep'>Burov and "
          "Javerzac</a>, and the ten spins those of their Sec. III.2. They simulate the 16 spins of the molecule at 11.75 T, "
          "and their reduced ten-spin model drops the flip-flops of the weak proton couplings. Here every coupling among the ten "
          "spins is kept in full, the field is 1 T, one of the fields of their low-field runs, and t = {t} by the spectral rule, "
          "or {t} / 2&pi; ms, far shorter than their acquisition time. Their circuits ran on present-day superconducting qubits, without "
          "error correction, so no figure of theirs compares with these.")
_XU_SYK = ("The model is the sparse SYK model of <a href='{rel}references.html#xu2020sparse'>Xu et al.</a>, with "
           "couplings of one size and random signs, and this is one draw of it, not an instance of any paper. The "
           "fault-tolerant count of <a href='{rel}references.html#babbush2019quantum'>Babbush et al.</a> is for the dense "
           "model with Gaussian couplings, so it does not compare with these.")
SOURCE_NOTE = {"heisenberg_10q_obc_disordered": _CHILDS, "heisenberg_chain": _CHILDS, "heisenberg_ring": _CHILDS_RING,
               "tfim_grid": _BEVERLAND, "hubbard_grid": _CAMPBELL, "schwinger_truncated": _FARRELL,
               "schwinger_truncated_t14": _FARRELL_T14, "hubbard_honeycomb": _BAY_SMIDT, "hubbard_kagome_open": _ERICKSON,
               "heisenberg_grid": _DECKER,
               "heisenberg_grid_10x10": _DECKER, "ising_mixed_chain": _SUN, "phi4_2x4": _HARIPRAKASH,
               "nmr_difluoroheptane_10spin_1t": _BUROV, "sparse_syk_binary_10q": _XU_SYK}


def follows_spectral_rule(task):
    """Whether t is pi / (lambda_max - lambda_min) to two significant figures. None where the spectrum is not known."""
    spread_t = task.get("spectral_spread_t")
    if spread_t is None:
        return None
    return float(f"{math.pi * task['t'] / spread_t:.2g}") == task["t"]


def driven(task):
    """Whether the task's Hamiltonian changes with time, so that its target is a time-ordered exponential."""
    return task.get("target") == "time-ordered"


def terms(task):
    """The task's Pauli terms without the identity, and the identity's coefficient or None.

    A driven string counts once, at its amplitude: its coefficient is that times a cosine of the time.
    """
    rest = [(p, c) for p, c in task["terms"] if set(p) != {"I"}] + [(p, a) for p, a, _, _ in task.get("drive", [])]
    identity = [c for p, c in task["terms"] if set(p) == {"I"}]
    return rest, (identity[0] if identity else None)


def _size(c):
    """A coefficient's size to two significant figures, never as a power of ten: 0.0007, 0.33, 1."""
    return f"{float(f'{c:.2g}'):.10f}".rstrip("0").rstrip(".")


def term_summary(tasks):
    """How many Pauli terms, and how large, over one task or the members of a family."""
    split = [terms(t) for t in tasks]
    counts = sorted({len(rest) for rest, _ in split})
    sizes = [abs(c) for rest, _ in split for _, c in rest]
    lo, hi = _size(min(sizes)), _size(max(sizes))
    many = f"{counts[0]}" if len(counts) == 1 else f"{counts[0]} to {counts[-1]}"
    identity = " and the identity" if all(i is not None for _, i in split) else ""
    return (f"{many} Pauli terms{identity}, with coefficients "
            + (f"of size {lo}" if lo == hi else f"from {lo} to {hi} in size"))


def qubit_order(task):
    if task.get("check") == "bound":
        return "Character k of a Pauli string in the task file, counted from 0, acts on qubit k."
    if task["controlled"]:
        return ("Qubit 0 is the control and the most significant bit. Character k of a Pauli string, counted from 0, acts on "
                "qubit k + 1.")
    return ("Qubit 0 is the most significant bit of a basis state's index. Character k of a Pauli string, counted from 0, "
            "acts on qubit k.")


EVOLUTION = "e<sup>&minus;iHt</sup>"
TIME_ORDERED = "&#x1D4AF; exp(&minus;i &int;<sub>0</sub><sup>t</sup> H(s) ds)"


def target(task):
    """The operator U an entry has to implement."""
    if driven(task):
        return TIME_ORDERED
    if task["controlled"]:
        return f"|0&#10217;&#10216;0| &otimes; I + |1&#10217;&#10216;1| &otimes; {EVOLUTION}"
    return EVOLUTION


def pass_condition(task):
    """The inequality an entry has to meet, and what its symbols mean."""
    if task.get("check") == "bound":
        return (f"<span class=eq>r &times; (b + w) &le; &epsilon; = {task['epsilon']}</span>, where r is the number of steps, "
                "b a proven bound on the error of one step of your product formula, and w the summed errors of the "
                "Clifford+T words and local blocks in that step, a block's error measured with its ancillas starting and "
                "ending in |0&#10217;. This implies that the whole circuit is within &epsilon; of e<sup>&minus;iHt</sup>, "
                "up to a global phase, for every input state"
                + (", with every ancilla back in |0&#10217;." if task["max_ancillas"] else "."))
    clean = task["max_ancillas"] > 0
    left, right = ("C (I &otimes; |0&#10217;)", "U &otimes; |0&#10217;") if clean else ("C", "U")
    return (f"<span class=eq>min<sub>&phi;</sub> &#8214;{left} &minus; e<sup>i&phi;</sup> {right}&#8214; + m &le; &epsilon; = "
            f"{task['epsilon']}</span>, where C is your circuit, U = {target(task)}"
            + (", |0&#10217; is the state its ancillas start and end in" if clean else "")
            + ", &#8214;&middot;&#8214; is the spectral norm (the worst case over input states), and m is the verifier's small "
              "allowance for rounding."
            + (f" &#x1D4AF; orders the evolution in time, and the verifier integrates it with a proven bound on the truncation and "
               f"a stated estimate of the rounding, together under {task['target_error_bound']:g}, far inside m."
               if driven(task) else ""))


def source_note(task, rel=""):
    """Where the model comes from and how the task departs from it, or an empty string."""
    return SOURCE_NOTE.get(task.get("model"), "").format(rel=rel, t=task["t"])


def lowest_energy(task):
    """The task file's reference energy, or an empty string. It is a sector's lowest energy, not always that of H."""
    energy, sector = task.get("ground_state_energy"), task.get("ground_state_sector", "full space")
    if energy is None:
        return ""
    where = "over all states" if sector == "full space" else f"among states with {sector.replace('Sz', 'S<sub>z</sub>')}"
    return f"{str(energy).replace('-', '&minus;')} {where}. For reference only: no check or rank uses it."


def evolution_times(board):
    """The Rules page's account of t: which tasks follow the spectral rule, and what the others use."""
    # A block-encoding task has no time: it asks for a block encoding, not an evolution.
    evolution = [tb["task"] for tb in board["tasks"].values() if "t" in tb["task"]]
    ruled = [t for t in evolution if follows_spectral_rule(t)]
    bound = [t for t in evolution if t.get("check") == "bound"]
    families = [fb["family"] for fb in board["families"].values()]
    out = [f"<p>{len(ruled)} of the {len(evolution)} single evolution tasks use t = &pi; / (&lambda;<sub>max</sub> &minus; &lambda;<sub>min</sub>), the extreme "
           "eigenvalues of H on the full qubit space, rounded to two significant figures. The eigenphases of "
           f"{EVOLUTION} then span half the unit circle.</p>"]
    if families:
        times = sorted({m["task"]["t"] for f in families for m in f["members"]})
        out.append("<p>The size families do not follow that rule. All members of a family share one time, so that its figures "
                   f"at two sizes differ only through the system: t = {' or '.join(map(str, times))}.</p>")
    if drives := [t for tb in board["tasks"].values() if driven(t := tb["task"])]:
        out.append("<p>Nor do the tasks whose Hamiltonian changes with time, which has no one spectrum: "
                   + _and([f"t = {t['t']} for the {DRIVEN_MODEL_NAME.get(t['model'], t['id'])}" for t in drives]) + ".</p>")
    if fixed := [t for tb in board["tasks"].values() if (t := tb["task"]).get("time_rule") == "fixed"]:
        out.append("<p>Nor do single tasks pinned to a longer fixed time: "
                   + _and([f"t = {t['t']} for the {FIXED_TIME_MODEL_NAME.get(t['model'], t['id'])}" for t in fixed]) + ".</p>")
    if bound:
        out.append("<p>Nor do the tasks checked by a bound, whose spectrum cannot be computed. Their times are "
                   + _and([f"t = {t['t']} for the {BOUND_MODEL_NAME.get(t['model'], t['id'])}" for t in bound])
                   + ".</p>")
    return "".join(out)


# What the Rules page calls each model whose Hamiltonian changes with time, after "the".
DRIVEN_MODEL_NAME = {
    "driven_heisenberg_chain": "driven Heisenberg chain, t = n as in the benchmark of Casares et al.",
}

# What the Rules page calls each single simulated model pinned to a fixed non-spectral time, after "the".
FIXED_TIME_MODEL_NAME = {
    "phi4_2x4": "lattice phi^4 chain, nine times the spectral rule's time",
}


# What the Rules page calls each model checked by a bound, after "the".
BOUND_MODEL_NAME = {
    "heisenberg_chain": "Heisenberg chain, as for its family",
    "hubbard_chain": "Hubbard chain, as for its family",
    "heisenberg_ring": "Heisenberg ring, the t = n of Childs et al.",
    "tfim_grid": "Ising lattice, as for the Heisenberg chain",
    "ising_mixed_chain": "mixed-field Ising chain, the t = n / 2 of Sun et al.",
    "heisenberg_grid": "Heisenberg lattice, as for the Heisenberg chain",
    "heisenberg_grid_10x10": "10 x 10 Heisenberg lattice, as for the Heisenberg chain",
    "hubbard_grid": "Hubbard lattice, as for the Hubbard chain",
    "hubbard_honeycomb": "Honeycomb Hubbard lattice, as for the Hubbard chain",
    "hubbard_kagome_open": "open kagome Hubbard lattice, the 128 steps of &delta;t = 0.1 of Erickson et al.",
    "schwinger_truncated": "Schwinger model, by the spectral rule on its 10-qubit member",
    "schwinger_truncated_t14": "Schwinger model at t = 14, the longest time of Farrell et al.",
}


# ---- The models, in words ----

UP, DOWN = "&uarr;", "&darr;"
_DAGGER = "<sup>&dagger;</sup>"


@dataclasses.dataclass(frozen=True)
class Problem:
    """The hand-written part of a model's block. Text may use {n}, a number of qubits or a range such as "4 to 10"."""

    lead: str  # one plain sentence, also on the home page's card
    formula: str  # H, as an equation
    qubits: str  # what a qubit's |0> and |1> stand for
    why: str
    difficulty: str
    kinds: tuple  # (is this Pauli string of the first kind, name of that kind, name of the others)
    symbols: str = ""  # what the formula's symbols mean
    pauli_rule: str = ""  # how the formula becomes Pauli strings, where that is not plain from it
    start: str = ""  # arguments of STARTER or, with --formula, of KIT_EXAMPLE, at which the first command passes
    example: object = None  # function of a task, returning a sentence
    bonds: tuple = ()  # the bonds between sites, where they are not a chain


def _hubbard_formula(where, U=2):
    return (f"H = &minus; &Sigma;<sub>{where}</sub> &Sigma;<sub>s = {UP}, {DOWN}</sub> (c{_DAGGER}<sub>i,s</sub> c<sub>j,s</sub> + "
            f"c{_DAGGER}<sub>j,s</sub> c<sub>i,s</sub>) + {U} &Sigma;<sub>i</sub> n<sub>i,{UP}</sub> n<sub>i,{DOWN}</sub>")


def _bond_list(bonds):
    return "bonds (i, j) = " + ", ".join(f"({i}, {j})" for i, j in bonds)


ROW = ((0, 1), (1, 2), (2, 3))
RING = (*ROW, (3, 0))
_HUBBARD_OPERATORS = "c<sub>i,s</sub> removes an electron of spin s from site i, c" + _DAGGER + " adds one, and n counts them."
_HUBBARD_RULE = ("A hop between qubits a &lt; b is "
                 "&minus;&frac12; (X<sub>a</sub> Z&hellip;Z X<sub>b</sub> + Y<sub>a</sub> Z&hellip;Z Y<sub>b</sub>), with a Z on "
                 "every qubit between them, and the repulsion on a site with qubits a and b is &frac12; (I &minus; Z<sub>a</sub> "
                 "&minus; Z<sub>b</sub> + Z<sub>a</sub> Z<sub>b</sub>).")
_HUBBARD_COUPLING_RULE = ("A hop between qubits a &lt; b is "
                          "&minus;&frac12; (X<sub>a</sub> Z&hellip;Z X<sub>b</sub> + Y<sub>a</sub> Z&hellip;Z Y<sub>b</sub>), with a Z "
                          "on every qubit between them, and the repulsion on a site with qubits a and b is (U/4) (I &minus; "
                          "Z<sub>a</sub> &minus; Z<sub>b</sub> + Z<sub>a</sub> Z<sub>b</sub>).")
_HUBBARD_QUBITS = ("Qubit 2i is \u201ca spin-up electron on site i\u201d and qubit 2i + 1 \u201ca spin-down electron on site i\u201d. "
                   "|1&#10217; means it is there.")
_HUBBARD_KINDS = (lambda p: "X" in p or "Y" in p, "for hopping", "for the repulsion")
_HUBBARD_GRID_SYMBOLS = (_HUBBARD_OPERATORS + " &#10216;i,j&#10217; runs over the pairs of neighbouring sites of a 10 &times; 5 "
                         "grid with open edges, each pair once with i &lt; j.")
_HUBBARD_HONEYCOMB_SYMBOLS = (_HUBBARD_OPERATORS + " &#10216;i,j&#10217; runs over the bonds of an open honeycomb lattice, each "
                              "once with i &lt; j. It is drawn as a brick wall on a 10 &times; 5 grid: every pair of neighbours "
                              "in a row is a bond, and the sites (r, c) and (r + 1, c) are one only where r + c is even.")
_HUBBARD_KAGOME_SYMBOLS = (_HUBBARD_OPERATORS + " &#10216;i,j&#10217; runs over the bonds of a 4 &times; 4 kagome lattice with "
                           "open edges, each once with i &lt; j. Each cell (a, b), a and b from 0 to 3, has three sites "
                           "(a, b, 0), (a, b, 1) and (a, b, 2), joined in an up triangle, and the down triangles join "
                           "(a, b, 1) to (a + 1, b, 0), (a, b, 2) to (a, b + 1, 0) and (a, b, 1) to (a + 1, b &minus; 1, 2) "
                           "wherever that cell exists. The source's lattice is periodic, with those bonds wrapping around; "
                           "here they stop at the edges.")
_HUBBARD_KAGOME_FORMULA = (f"H = &minus; &Sigma;<sub>&#10216;i,j&#10217;</sub> &Sigma;<sub>s = {UP}, {DOWN}</sub> (c{_DAGGER}<sub>i,s</sub> "
                           f"c<sub>j,s</sub> + c{_DAGGER}<sub>j,s</sub> c<sub>i,s</sub>) + 4 &Sigma;<sub>i</sub> "
                           f"(n<sub>i,{UP}</sub> &minus; &frac12;) (n<sub>i,{DOWN}</sub> &minus; &frac12;)")
_HUBBARD_KAGOME_RULE = ("A hop between qubits a &lt; b is "
                        "&minus;&frac12; (X<sub>a</sub> Z&hellip;Z X<sub>b</sub> + Y<sub>a</sub> Z&hellip;Z Y<sub>b</sub>), with a Z "
                        "on every qubit between them, and the repulsion on a site with qubits a and b is Z<sub>a</sub> "
                        "Z<sub>b</sub>: the &frac12; in each factor leaves no single Z and no identity.")
_HUBBARD_KAGOME_QUBITS = ("Site 12a + 3b + k is site k of cell (a, b). Qubit 2i is \u201ca spin-up electron on site i\u201d and "
                          "qubit 2i + 1 \u201ca spin-down electron on site i\u201d. |1&#10217; means it is there.")
_HUBBARD_GRID_RULE = ("A hop between qubits a &lt; b is "
                      "&minus;&frac12; (X<sub>a</sub> Z&hellip;Z X<sub>b</sub> + Y<sub>a</sub> Z&hellip;Z Y<sub>b</sub>), with a Z on "
                      "every qubit between them, and the repulsion on a site with qubits a and b is I &minus; Z<sub>a</sub> "
                      "&minus; Z<sub>b</sub> + Z<sub>a</sub> Z<sub>b</sub>.")
_HUBBARD_GRID_QUBITS = ("Site 5r + c is the site in row r and column c. Qubit 2i is \u201ca spin-up electron on site i\u201d and "
                        "qubit 2i + 1 \u201ca spin-down electron on site i\u201d. |1&#10217; means it is there.")
_HUBBARD_WHY = ("The Hubbard model is the simplest description of electrons that move and repel each other. In two dimensions, "
                "at sizes no classical method handles reliably, it is a leading candidate for a useful quantum simulation.")

_HEISENBERG = ("H = &Sigma;<sub>j = 0 .. n&minus;2</sub> (X<sub>j</sub> X<sub>j+1</sub> + Y<sub>j</sub> Y<sub>j+1</sub> + "
               "Z<sub>j</sub> Z<sub>j+1</sub>) + &Sigma;<sub>j = 0 .. n&minus;1</sub> h<sub>j</sub> Z<sub>j</sub>")
_HEISENBERG_FIELD = ("The field strengths h<sub>j</sub> were drawn at random between &minus;1 and 1 once, and are fixed numbers in "
                    "the task file.")
_HEISENBERG_QUBITS = "Qubit j is the spin at site j: |0&#10217; is up and |1&#10217; is down."
_HEISENBERG_KINDS = (lambda p: sum(ch != "I" for ch in p) == 2, "coupling neighbours", "for the field")
_HEISENBERG_WHY = ("Spin chains in a random field are a standard test bed for how, and whether, a quantum system reaches "
                   "thermal equilibrium. Classical simulation gets hard with a few dozen spins.")

_HEISENBERG_RING = ("H = &Sigma;<sub>j = 0 .. n&minus;1</sub> (X<sub>j</sub> X<sub>j+1</sub> + Y<sub>j</sub> Y<sub>j+1</sub> + "
                    "Z<sub>j</sub> Z<sub>j+1</sub>) + &Sigma;<sub>j = 0 .. n&minus;1</sub> h<sub>j</sub> Z<sub>j</sub>, with site n "
                    "the same as site 0")

_HEISENBERG_GRID = ("H = &Sigma;<sub>&#10216;a,b&#10217;</sub> (X<sub>a</sub> X<sub>b</sub> + Y<sub>a</sub> Y<sub>b</sub> + "
                    "Z<sub>a</sub> Z<sub>b</sub>) + &Sigma;<sub>a</sub> h<sub>a</sub> Z<sub>a</sub>")
_HEISENBERG_GRID_SYMBOLS = ("&#10216;a,b&#10217; runs over the pairs of neighbouring sites of a 6 &times; 6 grid with open edges, "
                            "each pair once. " + _HEISENBERG_FIELD.replace("<sub>j</sub>", "<sub>a</sub>"))
_HEISENBERG_GRID_QUBITS = "Qubit 6r + c is the spin in row r and column c: |0&#10217; is up and |1&#10217; is down."
_HEISENBERG_GRID_10X10_SYMBOLS = ("&#10216;a,b&#10217; runs over the pairs of neighbouring sites of a 10 &times; 10 grid with open edges, "
                                  "each pair once. " + _HEISENBERG_FIELD.replace("<sub>j</sub>", "<sub>a</sub>"))
_HEISENBERG_GRID_10X10_QUBITS = "Qubit 10r + c is the spin in row r and column c: |0&#10217; is up and |1&#10217; is down."

_TFIM = "H = &minus;&Sigma;<sub>&#10216;a,b&#10217;</sub> Z<sub>a</sub> Z<sub>b</sub> &minus; 3 &Sigma;<sub>a</sub> X<sub>a</sub>"
_TFIM_SYMBOLS = ("&#10216;a,b&#10217; runs over the pairs of neighbouring sites of a 10 &times; 10 grid with open edges, each "
                 "pair once. The coupling is J = 1 and the field g = 3, near the critical value of the 2D model.")
_TFIM_QUBITS = "Qubit 10r + c is the spin in row r and column c: |0&#10217; is up and |1&#10217; is down along Z."

_ISING_MIXED = ("H = 0.8 &Sigma;<sub>j = 0 .. n&minus;1</sub> X<sub>j</sub> + 0.9 &Sigma;<sub>j = 0 .. n&minus;1</sub> Z<sub>j</sub> + "
                "&Sigma;<sub>j = 0 .. n&minus;2</sub> X<sub>j</sub> X<sub>j+1</sub>")
_ISING_MIXED_SYMBOLS = ("The coupling is J = 1, the field along the coupling h<sub>x</sub> = 0.8 and the field across it "
                        "h<sub>z</sub> = 0.9. The chain has open ends.")
_ISING_MIXED_QUBITS = "Qubit j is the spin at site j: |0&#10217; is up and |1&#10217; is down along Z."

_SCHWINGER = ("H = (m/2) &Sigma;<sub>j</sub> (&minus;1)<sup>j</sup> Z<sub>j</sub> + &frac14; &Sigma;<sub>j = 0 .. n&minus;2</sub> "
              "(X<sub>j</sub> X<sub>j+1</sub> + Y<sub>j</sub> Y<sub>j+1</sub>) + H<sub>E</sub>")
_SCHWINGER_SYMBOLS = ("The mass is m = 0.5 and the coupling g = 0.3. H<sub>E</sub> is the energy of the electric field that the "
                      "charges Q<sub>j</sub> = &minus;&frac12; (Z<sub>j</sub> + (&minus;1)<sup>j</sup>) set up, times g<sup>2</sup>/2, "
                      "rewritten for states of zero total charge and with the interaction between spatial sites more than one "
                      "apart dropped. What is left is a sum of Z<sub>j</sub> and Z<sub>j</sub> Z<sub>k</sub> terms with |j &minus; "
                      "k| &le; 3, whose sizes grow towards the two ends. The identity is dropped.")
_SCHWINGER_QUBITS = ("Qubit j is staggered site j, and spatial site k is the pair of qubits 2k and 2k + 1. An even qubit holds "
                     "charge &minus;1 in |0&#10217; and none in |1&#10217;; an odd qubit none in |0&#10217; and +1 in |1&#10217;.")

_MOLECULE = "H = &Sigma;<sub>k</sub> c<sub>k</sub> P<sub>k</sub>"
_MOLECULE_SYMBOLS = ("Each P<sub>k</sub> is a string of Pauli matrices, and the numbers c<sub>k</sub>, in hartree, come from a "
                     "chemistry calculation.")
_MOLECULE_KINDS = (lambda p: set(p) <= {"I", "Z"}, "made of Z only", "with X and Y in them")
_MOLECULE_WHY = ("An estimate of a molecule's energy runs this evolution many times over, so whatever it costs once is "
                 "multiplied.")


def _probability(p):
    return f"{p:.3f}"


def _hopping_example(task):
    found = basis_probabilities(task, "1" + "0" * (task["system_qubits"] - 1))
    at = {state.index("1") // 2: p for state, p in found.items()}
    parts = [f"on site {i} with {_probability(p)}" for i, p in sorted(at.items()) if i and p >= 0.0005]
    return (f"One electron starts on site 0. {_control_on(task)}After the evolution it is still there with probability "
            f"{_probability(at[0])}, {_and(parts)}.")


def _spin_example(task):
    found = basis_probabilities(task, "1" + "0" * (task["system_qubits"] - 1))
    at = {state.index("1"): p for state, p in found.items()}
    parts = [f"at site {i} with {_probability(p)}" for i, p in sorted(at.items()) if i and p >= 0.0005]
    return (f"All spins start up except the one at site 0. After the evolution the flipped spin is still there with "
            f"probability {_probability(at[0])}, {_and(parts)}.")


def _driven_spin_example(task):
    """As _spin_example, from a column of the verifier's own time-ordered target."""
    import verify
    n = task["system_qubits"]
    column = np.abs(np.asarray(verify.target_unitary(task))[:, 1 << (n - 1)]) ** 2
    at = {q: float(column[1 << (n - 1 - q)]) for q in range(n)}
    parts = [f"at site {i} with {_probability(p)}" for i, p in sorted(at.items()) if i and p >= 0.0005]
    return (f"All spins start up except the one at site 0. After the drive the flipped spin is still there with "
            f"probability {_probability(at[0])}, {_and(parts)}.")


def _molecule_example(electrons, where):
    def example(task):
        n = task["system_qubits"]
        start = "1" * electrons + "0" * (n - electrons)
        found = basis_probabilities(task, start)
        other = max((s for s in found if s != start), key=found.get)
        return (f"{where}, |{start}&#10217;. {_control_on(task)}After the evolution they are still there with probability "
                f"{found[start]:.4f}. The next most likely state is |{other}&#10217;, with {found[other]:.4f}.")
    return example


def _phi4_example(task):
    start = "01100111"
    found = basis_probabilities(task, start)
    other = max((s for s in found if s != start), key=lambda s: (found[s], int(s, 2)))
    return (f"Sites 0 and 1 start at field indices 6 and 7, |{start}&#10217;. After the evolution the state is still there with "
            f"probability {found[start]:.4f}. The next most likely state is |{other}&#10217;, with {found[other]:.4f}.")


def _nmr_example(task):
    start = "0000100000"  # the proton on qubit 4 flipped, strongly coupled to the one on qubit 5
    found = basis_probabilities(task, start)
    other = max((x for x in found if x != start), key=lambda x: (found[x], int(x, 2)))
    return (f"All spins start up but the proton on qubit 4, |{start}&#10217;, which is strongly coupled to the one on qubit "
            f"5. After the evolution the state is still there with probability {found[start]:.4f}. The next most likely "
            f"state is |{other}&#10217;, with {found[other]:.4f}.")


def _control_on(task):
    return "The control is on. " if task["controlled"] else ""


def _and(parts):
    return " and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)


PROBLEMS = {
    "h2_sto3g_jw": Problem(
        lead="Simulate the two electrons of a hydrogen molecule. The smallest task, and the place to start.",
        formula=_MOLECULE, symbols=_MOLECULE_SYMBOLS,
        qubits="Qubits 0 and 1 are the molecule's lower orbital, holding a spin-up and a spin-down electron. Qubits 2 and 3 "
               "are the upper orbital. |1&#10217; means the electron is there.",
        why="It is for learning the workflow. Entries are checked and listed like any other, but none is a significant record.",
        difficulty="Little. Four qubits are few enough to compile the matrix directly, without using that it comes from a "
                   "Hamiltonian, so a result here says little about simulating larger ones.",
        kinds=_MOLECULE_KINDS, start="--steps 12 --precision 1e-5",
        example=_molecule_example(2, "Both electrons start in the lower orbital")),
    "h4_chain_sto3g_jw": Problem(
        lead="Simulate the four electrons of a row of four hydrogen atoms.",
        formula=_MOLECULE, symbols=_MOLECULE_SYMBOLS,
        qubits="Qubit 2p is \u201ca spin-up electron in orbital p\u201d and qubit 2p + 1 \u201ca spin-down electron in orbital p\u201d, "
               "for the four molecular orbitals in order of energy. |1&#10217; means it is there.",
        why=_MOLECULE_WHY,
        difficulty="There are many terms, of very different sizes, and the cost is the number of rotations. Two ideas have "
                   "paid off: applying the smallest terms less often, and diagonalising groups of commuting terms so that "
                   "their rotations run side by side.",
        kinds=_MOLECULE_KINDS, start="--formula S4 --steps 1 --precision 1e-6",
        example=_molecule_example(4, "The four electrons start in the two lowest orbitals")),
    "lih_sto3g_fc_2e4o_jw": Problem(
        lead="Simulate the two bonding electrons of lithium hydride, switched on and off by a control qubit.",
        formula=_MOLECULE, symbols=_MOLECULE_SYMBOLS,
        qubits="Qubit 0 is the control. Behind it, qubit 2p + 1 is \u201ca spin-up electron in orbital p\u201d and qubit 2p + 2 "
               "\u201ca spin-down electron in orbital p\u201d, for the four orbitals the task keeps. |1&#10217; means it is there.",
        why="This is the step that phase estimation, the standard way to read out an energy, repeats. " + _MOLECULE_WHY,
        difficulty="H is nearly diagonal, so one step of a product formula is enough, and what matters is how that step is "
                   "arranged: a group at its centre is applied once, a group at its edges twice. Controlled rotations queue "
                   "on the control qubit, so T-depth depends on how they are scheduled.",
        kinds=_MOLECULE_KINDS, start="--formula S2 --steps 1 --precision 1e-5",
        example=_molecule_example(2, "Both electrons start in the lowest orbital")),
    "n2_stretched_sto3g_6e6o_jw_tapered": Problem(
        lead="Simulate the six electrons of the triple bond of a nitrogen molecule that is being pulled apart.",
        formula=_MOLECULE, symbols=_MOLECULE_SYMBOLS,
        qubits="Qubit 2p is \u201ca spin-up electron in orbital p\u201d and qubit 2p + 1 \u201ca spin-down electron in orbital p\u201d, "
               "for the five lowest of the six orbitals the task keeps. |1&#10217; means it is there. The sixth orbital needs no "
               "qubits: H never changes whether the number of spin-up electrons is odd, and the task fixes it to be odd, and the "
               "same for spin down. So the sixth orbital holds an electron of a spin exactly when the other five hold an even "
               "number of them.",
        why="With the bond stretched, no single arrangement of the electrons describes the molecule, and the approximations that "
            "work for ordinary molecules break down. That is where a quantum computer could help chemistry. " + _MOLECULE_WHY,
        difficulty="Two groups of commuting terms carry nearly all of H: the terms made of Z only, and those that exchange or "
                   "move pairs of electrons. They do not commute with each other. The other terms are small but many, so how "
                   "seldom they can be applied matters. Terms of equal size are common, which lets rotations share gates.",
        kinds=_MOLECULE_KINDS, start="--formula S2 --steps 4 --precision 1e-5 --largest-first",
        example=_molecule_example(6, "The six electrons start in the three lowest orbitals")),
    "beh2_stretched_sto3g_fc_4e5o_jw": Problem(
        lead="Simulate the four bonding electrons of a beryllium hydride molecule whose two bonds are stretched.",
        formula=_MOLECULE, symbols=_MOLECULE_SYMBOLS,
        qubits="Qubit 2p is \u201ca spin-up electron in orbital p\u201d and qubit 2p + 1 \u201ca spin-down electron in orbital p\u201d, "
               "for the five orbitals the task keeps, in order of energy. |1&#10217; means it is there.",
        why="Stretching a molecule's bonds is where the simplest approximations begin to fail, here only mildly. " + _MOLECULE_WHY,
        difficulty="One step of a second-order formula is nearly accurate enough as it stands, so the ranking rests on that step: "
                   "in which order the groups of commuting terms come, which decides whether one step is enough, and how "
                   "their rotations share gates and run side by side. Terms of equal size are common, because the two pi "
                   "orbitals are alike.",
        kinds=_MOLECULE_KINDS, start="--formula S2 --steps 2 --precision 1e-5 --largest-first",
        example=_molecule_example(4, "The four electrons start in the two lowest orbitals")),
    "hubbard_2x2_jw": Problem(
        lead="Simulate electrons that hop around a ring of four sites and repel each other when two share a site.",
        formula=_hubbard_formula(_bond_list(RING)), symbols=_HUBBARD_OPERATORS, pauli_rule=_HUBBARD_RULE, bonds=RING,
        qubits=_HUBBARD_QUBITS,
        why=_HUBBARD_WHY + " A 2x2 lattice is only a ring of four, so nothing here is truly two-dimensional.",
        difficulty="Hopping and repulsion do not commute. The hopping alone is easy: a Fourier transform for fermions "
                   "diagonalises all of it at once, and methods that use this go far beyond ones that treat the terms as "
                   "unrelated Pauli strings.",
        kinds=_HUBBARD_KINDS, start="--steps 8 --precision 1e-6", example=_hopping_example),
    "hubbard_1x4_jw": Problem(
        lead="Simulate electrons that hop along a row of four sites, switched on and off by a control qubit.",
        formula=_hubbard_formula(_bond_list(ROW)), symbols=_HUBBARD_OPERATORS, bonds=ROW,
        pauli_rule=_HUBBARD_RULE + " Here a and b are positions in a Pauli string, which does not count the control.",
        qubits="Qubit 0 is the control. Behind it, qubit 2i + 1 is \u201ca spin-up electron on site i\u201d and qubit 2i + 2 \u201ca "
               "spin-down electron on site i\u201d. |1&#10217; means it is there.",
        why="This is the step that phase estimation, the standard way to read out an energy, repeats. " + _HUBBARD_WHY,
        difficulty="Hopping and repulsion do not commute, and controlled rotations queue on the control qubit. The row has "
                   "open ends, so the Fourier transform that solves the hopping on a ring does not carry over as it stands.",
        kinds=_HUBBARD_KINDS, start="--steps 8 --precision 1e-6", example=_hopping_example),
    "hubbard_chain": Problem(
        lead="Simulate electrons that hop along a row of {sites} sites and repel each other when two share a site.",
        formula=_hubbard_formula("i = 0 .. n/2&minus;2, j = i + 1"), symbols=_HUBBARD_OPERATORS + " There are n/2 sites.",
        pauli_rule=_HUBBARD_RULE,
        qubits=_HUBBARD_QUBITS, why=_HUBBARD_WHY,
        difficulty="Hopping and repulsion do not commute, and neither do hops that share a site, so a circuit alternates "
                   "between them in many short steps. The time is several times that of the single Hubbard tasks at 8 "
                   "qubits, which favours formulas of higher order.",
        kinds=_HUBBARD_KINDS, start="--formula S4 --steps 5 --precision 3e-6", example=_hopping_example),
    "hubbard_chain_couplings": Problem(
        lead="Simulate electrons that hop along a row of {sites} sites and repel each other when two share a site, at three "
             "strengths of the repulsion.",
        formula=_hubbard_formula("i = 0 .. n/2&minus;2, j = i + 1", U="U"),
        symbols=_HUBBARD_OPERATORS + " There are n/2 sites. The repulsion U is 2, 4 or 6: each size has one member for each "
                                     "value, and a member's task file says which.",
        pauli_rule=_HUBBARD_COUPLING_RULE,
        qubits=_HUBBARD_QUBITS,
        why=_HUBBARD_WHY + " U = 2 is the coupling of the board's other Hubbard chain, 4 is the chain's band width and the "
                           "coupling of the 10 &times; 5 lattice, and 6 is above the band width.",
        difficulty="Hopping and repulsion do not commute, and neither do hops that share a site, so a circuit alternates "
                   "between them in many short steps. The part of the error that comes from the repulsion grows with U, so "
                   "the same formula needs more steps at a larger U, and a formula fitted to one coupling has to pass at the "
                   "other two as well.",
        kinds=_HUBBARD_KINDS, start="--formula S4 --steps 5 --precision 3e-6", example=_hopping_example),
    "heisenberg_10q_obc_disordered": Problem(
        lead="Simulate a row of {n} spins, each coupled to its neighbours and to a random magnetic field of its own.",
        formula=_HEISENBERG, symbols=_HEISENBERG_FIELD, qubits=_HEISENBERG_QUBITS, why=_HEISENBERG_WHY,
        difficulty="Neighbouring couplings do not commute, and the random field leaves no symmetry between sites to use. No "
                   "ancillas are allowed, so gates can run in parallel only through the circuit's own layout. Term order and "
                   "the order of the formula are the main choices.",
        kinds=_HEISENBERG_KINDS, start="--steps 6 --precision 1e-6", example=_spin_example),
    "heisenberg_chain": Problem(
        lead="Simulate a row of {n} spins, each coupled to its neighbours and to a random magnetic field of its own.",
        formula=_HEISENBERG, symbols=_HEISENBERG_FIELD, qubits=_HEISENBERG_QUBITS, why=_HEISENBERG_WHY,
        difficulty="Neighbouring couplings do not commute, so a circuit alternates between even and odd bonds in many short "
                   "steps. The random field leaves no symmetry between sites to use.",
        kinds=_HEISENBERG_KINDS, start="--formula S4 --steps 5 --precision 3e-6", example=_spin_example),
    "driven_heisenberg_chain": Problem(
        lead="Simulate a row of {n} spins, each coupled to its neighbours, while a magnetic field on each spin swings back "
             "and forth at a frequency of its own.",
        formula=("H(t) = (1/4n) [&Sigma;<sub>j = 0 .. n&minus;2</sub> (X<sub>j</sub> X<sub>j+1</sub> + Y<sub>j</sub> "
                 "Y<sub>j+1</sub> + Z<sub>j</sub> Z<sub>j+1</sub>) + &Sigma;<sub>j = 0 .. n&minus;1</sub> "
                 "cos(&phi;<sub>j</sub> + &omega;<sub>j</sub> t) Z<sub>j</sub>]"),
        symbols=("The phases are &phi;<sub>j</sub> = 2&pi;j/n and the frequencies &omega;<sub>j</sub> = 1 + j/(n&minus;1), "
                 "from 1 to 2. The task file lists the couplings as Pauli terms and each field as [string, amplitude, phase, "
                 "frequency]."),
        qubits=_HEISENBERG_QUBITS,
        why=("Driven systems are where a Hamiltonian changes with time: a spin chain under a pulsed or oscillating field, "
             "atoms in a laser, a molecule in light. Their evolution is a time-ordered exponential, which product formulas "
             "can only approximate by sampling H at chosen times."),
        difficulty=("The couplings do not commute with each other or with the field, and the field changes during a step. A "
                    "formula has to decide where in time to sample H, and how: at midpoints, at Gauss nodes, or in weighted "
                    "sums as commutator-free Magnus operators do. In the pilot, a fourth-order commutator-free Magnus operator "
                    "with second-order sweeps inside took half the T gates of the best time-dependent Suzuki circuit. No "
                    "ancillas are allowed."),
        kinds=_HEISENBERG_KINDS, start="--order 4 --steps 7 --precision 6.7982e-06 --dry-run", example=_driven_spin_example),
    "heisenberg_ring": Problem(
        lead="Simulate a ring of {n} spins, each coupled to its neighbours and to a random magnetic field of its own, for "
             "as long as a published estimate did.",
        formula=_HEISENBERG_RING, symbols=_HEISENBERG_FIELD, qubits=_HEISENBERG_QUBITS,
        why=_HEISENBERG_WHY + " This instance is the one Childs et al. costed in the search for a first useful quantum "
                              "simulation, so an entry's T-count can be set beside theirs.",
        difficulty="Neighbouring couplings do not commute. The ring has an even number of sites, so its bonds still split "
                   "into two groups of disjoint ones: the bond that closes it goes with the odd bonds. The time is 250 times "
                   "that of the chain, so a step is repeated thousands of times, and both the formula and the words have to "
                   "be accurate.",
        kinds=_HEISENBERG_KINDS),
    "heisenberg_grid": Problem(
        lead="Simulate a 6 by 6 grid of spins, each coupled to its neighbours and to a random magnetic field of its own.",
        formula=_HEISENBERG_GRID, symbols=_HEISENBERG_GRID_SYMBOLS, qubits=_HEISENBERG_GRID_QUBITS,
        why="Many magnetic materials are made of layers of spins that couple to their neighbours, and this is the simplest model "
            "of such a layer, here in a random field. The classical methods that work well on a chain of spins lose much of "
            "their reach in two dimensions.",
        difficulty="Couplings that share a site do not commute. Grouped by letter, a step has three groups: XX, YY, and ZZ with "
                   "the field. Grouped by bond it has five: four colours of disjoint bonds, and the field. The bound fits the "
                   "work cap only when it is expanded to the formula's own order, 4, and it is loose: on grids of 8 and 9 "
                   "spins it came out more than a hundred times the true error.",
        kinds=_HEISENBERG_KINDS),
    "heisenberg_grid_10x10": Problem(
        lead="Simulate a 10 by 10 grid of spins, each coupled to its neighbours and to a random magnetic field of its own.",
        formula=_HEISENBERG_GRID, symbols=_HEISENBERG_GRID_10X10_SYMBOLS, qubits=_HEISENBERG_GRID_10X10_QUBITS,
        why="Many magnetic materials are made of layers of spins that couple to their neighbours, and this is the simplest model "
            "of such a layer at 100 spins, well beyond exact classical simulation, here in the pinned random field of the 100-qubit chain.",
        difficulty="Couplings that share a site do not commute. Grouped by letter, a step has three groups: XX, YY, and ZZ with "
                   "the field. Grouped by bond it has five: four colours of disjoint bonds, and the field. With a work cap of "
                   "180 million units (inside the 300 s runner budget), both groupings fit at expansion order 4.",
        kinds=_HEISENBERG_KINDS),
    "tfim_grid": Problem(
        lead="Simulate a 10 by 10 grid of spins, each coupled to its neighbours along Z and turned by a field along X.",
        formula=_TFIM, symbols=_TFIM_SYMBOLS, qubits=_TFIM_QUBITS,
        why="The transverse-field Ising model is the plainest model of a quantum phase transition, and published estimates "
            "of what a fault-tolerant computer needs use it in two dimensions at this size. Near the critical field its "
            "dynamics are hard for classical methods.",
        difficulty="The couplings commute with each other, and so do the fields, so a step has only two groups. The two do "
                   "not commute. All rotations of a group have the same angle, so one word serves a whole group: what is "
                   "left to choose is the formula, the number of steps and the precision of the words.",
        kinds=(lambda p: "Z" in p, "coupling neighbours", "for the field")),
    "ising_mixed_chain": Problem(
        lead="Simulate a chain of {n} spins, each coupled to its neighbours along X and turned by fields along X and Z, for a long time.",
        formula=_ISING_MIXED, symbols=_ISING_MIXED_SYMBOLS, qubits=_ISING_MIXED_QUBITS,
        why="With fields both along and across its coupling, the Ising chain is no longer solvable: it thermalises and "
            "entangles fast, and a published estimate puts the point where a fault-tolerant computer overtakes tensor "
            "networks for its dynamics at about this size and time.",
        difficulty="The couplings and the X fields commute, and so do the Z fields, so a step has only two groups. The two do "
                   "not commute. A factor has at most two angles, so one word serves many rotations: what is left to choose "
                   "is the formula, the number of steps and the precision of the words. The time is long, so a step is "
                   "repeated thousands of times.",
        kinds=(lambda p: "X" in p, "along the coupling", "for the Z field")),
    "hubbard_grid": Problem(
        lead="Simulate electrons that hop on a 10 by 5 grid of sites and repel each other when two share a site.",
        formula=_hubbard_formula("&#10216;i,j&#10217;", U=4), symbols=_HUBBARD_GRID_SYMBOLS, pauli_rule=_HUBBARD_GRID_RULE,
        qubits=_HUBBARD_GRID_QUBITS,
        why=_HUBBARD_WHY + " This is the board's first Hubbard lattice that is truly two-dimensional, with a repulsion twice "
                           "that of its other Hubbard tasks.",
        difficulty="Hops that share a site do not commute, and the hopping does not commute with the repulsion. The bonds fall "
                   "into four colours of disjoint ones, so a step has five groups. A hop between rows has a Jordan-Wigner "
                   "string over the nine qubits between its ends, so the hops of one colour overlap on qubits although they "
                   "commute, and the layout runs them one after another. The bound fits the work cap only when it is "
                   "expanded to the formula's own order, 4.",
        kinds=_HUBBARD_KINDS),
    "hubbard_honeycomb": Problem(
        lead="Simulate electrons that hop on a honeycomb lattice of 50 sites and repel each other when two share a site.",
        formula=_hubbard_formula("&#10216;i,j&#10217;", U=4), symbols=_HUBBARD_HONEYCOMB_SYMBOLS, pauli_rule=_HUBBARD_GRID_RULE,
        qubits=_HUBBARD_GRID_QUBITS,
        why=_HUBBARD_WHY + " The honeycomb is the lattice of graphene, where each site has at most three neighbours.",
        difficulty="Hops that share a site do not commute, and the hopping does not commute with the repulsion. The bonds fall "
                   "into three colours of disjoint ones, so a step has four groups. A hop between rows has a Jordan-Wigner "
                   "string over the nine qubits between its ends, so the hops of that colour overlap on qubits although they "
                   "commute. The bound takes about a third of the work it takes on the 10 by 5 grid, which leaves room for "
                   "formulas with more factors.",
        kinds=_HUBBARD_KINDS),
    "hubbard_kagome_open": Problem(
        lead="Simulate electrons that hop on a kagome lattice of 48 sites with open edges and repel each other when two share "
             "a site.",
        formula=_HUBBARD_KAGOME_FORMULA, symbols=_HUBBARD_KAGOME_SYMBOLS, pauli_rule=_HUBBARD_KAGOME_RULE,
        qubits=_HUBBARD_KAGOME_QUBITS,
        why=_HUBBARD_WHY + " The kagome lattice, of triangles that share corners, frustrates the electrons' spins, and "
                           "this 48-site instance is a published benchmark for early fault-tolerant machines.",
        difficulty="Hops that share a site do not commute, and the hopping does not commute with the repulsion. The bonds fall "
                   "into six types of disjoint ones, so a step has seven groups. Hops between rows of cells carry "
                   "Jordan-Wigner strings over up to 21 qubits, so the hops of one type overlap on qubits although they "
                   "commute. The bound fits the work cap only when it is expanded to the formula's own order, 4, and the "
                   "error bound then asks for about a thousand steps.",
        kinds=_HUBBARD_KINDS),
    "schwinger_truncated": Problem(
        lead="Simulate electrons, positrons and the electric field between them on a line of {n} staggered sites.",
        formula=_SCHWINGER, symbols=_SCHWINGER_SYMBOLS, qubits=_SCHWINGER_QUBITS,
        why="The Schwinger model, quantum electrodynamics in one dimension, is the standard test bed for simulating gauge "
            "theories: like the strong force, it confines charges and creates pairs of particles. This truncated form was "
            "run on 112 qubits of a quantum computer, and at this size it is out of reach of exact classical simulation.",
        difficulty="Neighbouring hops do not commute, and the electric energy does not commute with the hops. The hops from "
                   "an even qubit, those from an odd one, and every Z and ZZ term make three groups. The electric terms "
                   "reach three qubits apart and change size along the line, so a step has many different angles. The bound "
                   "fits the work cap only when it is expanded to the formula's own order, 4.",
        kinds=(lambda p: "X" in p or "Y" in p, "for hopping", "for the mass and the electric field")),
    "schwinger_truncated_t14": Problem(
        lead="Simulate electrons, positrons and the electric field between them on a line of {n} staggered sites out to t = 14.",
        formula=_SCHWINGER, symbols=_SCHWINGER_SYMBOLS, qubits=_SCHWINGER_QUBITS,
        why="The Schwinger model, quantum electrodynamics in one dimension, is the standard test bed for simulating gauge "
            "theories: like the strong force, it confines charges and creates pairs of particles. This truncated form was "
            "run on 112 qubits out to t = 14, and at this size it is out of reach of exact classical simulation.",
        difficulty="Neighbouring hops do not commute, and the electric energy does not commute with the hops. The hops from "
                   "an even qubit, those from an odd one, and every Z and ZZ term make three groups. At t = 14 with a "
                   "work cap of 120 million, fourth-order formulas expand to order 5 and take hundreds of steps, so "
                   "formula choice and rotation synthesis both weigh heavily.",
        kinds=(lambda p: "X" in p or "Y" in p, "for hopping", "for the mass and the electric field")),
    "phi4_2x4": Problem(
        lead="Simulate a bosonic scalar &phi;<sup>4</sup> field on two coupled sites, four qubits per site.",
        formula="H = &Sigma;<sub>i=0,1</sub> [ &frac12;&pi;<sub>i</sub><sup>2</sup> + &frac12;m&phi;<sub>i</sub><sup>2</sup> "
                "+ (&lambda;/24)&phi;<sub>i</sub><sup>4</sup> ] + &frac12;(&phi;<sub>1</sub> &minus; &phi;<sub>0</sub>)<sup>2</sup>",
        symbols="m = 1, &lambda; = 1; &phi;<sub>i</sub> is diagonal on 16 field levels and &pi;<sub>i</sub> is its Fourier conjugate",
        qubits="Qubits 0 to 3 encode the field index at site 0 in binary (qubit 0 most significant), and qubits 4 to 7 encode site 1.",
        why="Bosonic scalar field theory is the standard model for simulating continuous fields on a lattice. Unlike spin and "
            "fermionic Hamiltonians, its kinetic term is diagonal in the momentum basis reached by a per-site quantum Fourier transform.",
        difficulty="Compiling the 83 Pauli strings directly treats the kinetic energy as 64 non-commuting X/Y strings. A "
                   "split-operator step diagonalises the kinetic energy with a 4-qubit QFT on each site, and merging the "
                   "single-qubit phases of the QFT into neighbouring diagonal layers cuts T-count further. Pairing equal "
                   "rotations across the two sites and arithmetic phase synthesis with up to four ancillas leave wide room.",
        kinds=(lambda p: "X" in p or "Y" in p, "for the kinetic energy", "for the potential and link"),
        example=_phi4_example),
    "nmr_difluoroheptane_10spin_1t": Problem(
        lead="Simulate the ten nuclear spins of a fluorinated molecule, anti-3,5-difluoroheptane, as an NMR spectrometer "
             "at 1 tesla sees them.",
        formula=("H = 2&pi; [&Sigma;<sub>i</sub> &nu;<sub>i</sub> I<sup>z</sup><sub>i</sub> + &Sigma;<sub>H&ndash;H, "
                 "F&ndash;F</sub> J<sub>ij</sub> <b>I</b><sub>i</sub>&middot;<b>I</b><sub>j</sub> + &Sigma;<sub>F&ndash;H</sub> "
                 "J<sub>ij</sub> I<sup>z</sup><sub>i</sub> I<sup>z</sup><sub>j</sub>]"),
        symbols=("I = &sigma;/2 for each spin. &nu;<sub>i</sub> is the offset of spin i in its isotope's rotating frame: 0 for "
                 "the two fluorines, and from &minus;35 to +95 Hz for the protons at 1 T. J<sub>ij</sub> is the coupling, from "
                 "1.2 to 50 Hz. The coefficients are frequencies in kHz, H / h, so the task's t is 2&pi; &times; 1 kHz times the physical "
                 "time: t = 7.3 is 1.16 ms."),
        pauli_rule=("With I = &sigma;/2, an offset &nu; I<sup>z</sup> is the term (&nu;/2) Z and a coupling J <b>I</b>&middot;"
                    "<b>I</b> the three terms (J/4)(XX + YY + ZZ), with &nu; and J in kHz."),
        qubits=("Qubits 0 to 9 are the spins of atoms 8, 9, 10, 11, 12, 13, 17, 18, 19 and 20 as SPINACH numbers them. "
                "Qubits 2 and 7 are the two fluorines and the others protons. |0&#10217; is a spin up along the field and "
                "|1&#10217; down."),
        why=("An NMR spectrum of strongly coupled spins is costly to compute classically, since the state space doubles with "
             "every spin, and simulating it is one of the proposed uses of a quantum computer. Burov and Javerzac computed "
             "this molecule's spectrum on superconducting qubits."),
        difficulty=("At 1 T the proton offsets are no larger than the couplings, so no term dominates, and the two outer "
                    "CH<sub>2</sub> pairs are strongly coupled. The best circuits known take three second-order steps. The "
                    "molecule's symmetry gives many terms of equal size, so grouping commuting terms and pairing equal "
                    "rotations separate the methods. No ancillas are allowed. Evolving each strongly coupled pair exactly "
                    "costs more at this field, because the error lies in the couplings between the pairs and the other spins."),
        kinds=(lambda p: sum(ch != "I" for ch in p) == 2, "coupling two spins", "for the offsets"),
        example=_nmr_example),
    "sparse_syk_binary_10q": Problem(
        lead="Simulate twenty Majorana fermions that interact four at a time, through a few random couplings of one size.",
        formula="H = &Sigma;<sub>(a,b,c,d)</sub> J<sub>abcd</sub> &chi;<sub>a</sub> &chi;<sub>b</sub> &chi;<sub>c</sub> &chi;<sub>d</sub>",
        symbols=("The sum runs over 80 of the 4,845 quartets a &lt; b &lt; c &lt; d of the 20 Majorana operators, four per "
                 "Majorana, drawn at random. Each J<sub>abcd</sub> is &plusmn;&sigma; with a random sign, where &sigma;<sup>2</sup> "
                 "= (6 / 20<sup>3</sup>) (4845 / 80). {&chi;<sub>a</sub>, &chi;<sub>b</sub>} = 2&delta;<sub>ab</sub>."),
        pauli_rule=("Jordan&ndash;Wigner: &chi;<sub>2q</sub> = Z&hellip;Z X<sub>q</sub> and &chi;<sub>2q+1</sub> = Z&hellip;Z "
                    "Y<sub>q</sub>, so each quartet is a single Pauli string with coefficient &plusmn;&sigma;."),
        qubits="Qubit q holds the fermion mode of Majoranas 2q and 2q + 1: |0&#10217; is empty and |1&#10217; filled.",
        why=("The SYK model is a solvable model of strongly interacting fermions that scrambles information as fast as "
             "quantum mechanics allows, and a toy model of a black hole. Its sparse form keeps that behaviour with few "
             "couplings, so it is a natural early target for quantum simulation."),
        difficulty=("The terms are long strings that mostly do not commute. All couplings have one size, so many "
                    "rotations of a step share an angle: pairing equal rotations by parity takes about a third off the "
                    "T-count, while diagonalising commuting groups into parallel layers without pairing gives the lower "
                    "T-depth. The best circuits known take one step of a fourth-order formula. No ancillas are allowed."),
        kinds=(lambda p: sum(ch != "I" for ch in p) <= 4, "on at most four qubits", "on more")),
}

BOUND_DIFFICULTY = (" Here the bound counts, not the true error, so a good entry is one whose error can be proven small. The "
                    "caps also limit how far the bound can be expanded.")


def bonds(problem, sites):
    return problem.bonds or tuple((i, i + 1) for i in range(sites - 1))


def lead(tasks, family=False):
    """One plain sentence on what the task simulates, with a second on how it is judged if that is unusual, or None."""
    problem = PROBLEMS.get(tasks[0].get("model", ""))
    if problem is None:
        return None
    sizes = sorted({t["system_qubits"] for t in tasks})
    show = lambda ns: f"{ns[0]}" if len(ns) == 1 else f"{ns[0]} to {ns[-1]}"  # noqa: E731
    text = problem.lead.format(n=show(sizes), sites=show([n // 2 for n in sizes]))
    if family:
        text += " One method has to work at every size."
    elif tasks[0].get("check") == "bound":
        text += " This is too large for the exact check, so a proven bound checks the error."
    return text


# ---- Generated from the task file ----

def basis_probabilities(task, start):
    """{basis state: probability} after e^{-iHt} on one basis state, over the states H can reach from it.

    Exact to rounding. It works in the space spanned by those states, so a single electron or flipped spin is cheap at
    any size.
    """
    n = task["system_qubits"]
    strings = [(sum(1 << (n - 1 - q) for q, ch in enumerate(p) if ch in "XY"),
                sum(1 << (n - 1 - q) for q, ch in enumerate(p) if ch in "ZY"), c * 1j ** p.count("Y")) for p, c in task["terms"]]

    def column(state):
        out = {}
        for flips, signs, c in strings:
            out[state ^ flips] = out.get(state ^ flips, 0) + (-c if (state & signs).bit_count() % 2 else c)
        return {s: v for s, v in out.items() if abs(v) > 1e-14}

    first = int(start, 2)
    columns, queue = {}, [first]
    while queue:
        state = queue.pop()
        if state not in columns:
            columns[state] = column(state)
            queue.extend(columns[state])
    index = {s: i for i, s in enumerate(columns)}
    H = np.zeros((len(index), len(index)), dtype=complex)
    for s, col in columns.items():
        for r, v in col.items():
            H[index[r], index[s]] = v
    w, v = np.linalg.eigh(H)
    amplitude = (v * np.exp(-1j * w * task["t"])) @ v[index[first]].conj()
    return {format(s, f"0{n}b"): float(abs(amplitude[i]) ** 2) for s, i in index.items()}


def _term_kinds(task, problem):
    is_first, first, others = problem.kinds
    rest, _ = terms(task)
    k = sum(is_first(p) for p, _ in rest)
    return f"{k} {first} and {len(rest) - k} {others}"


def identity_note(task):
    """Why the identity term matters on a controlled task, with the phase it is worth here."""
    _, c = terms(task)
    if not task["controlled"] or c is None:
        return ""
    phase = f"{-c * task['t']:.2f}".replace("-", "&minus;")
    return (f"H's identity term, {f'{c:.4g}'.replace('-', '&minus;')} &times; I, only adds a global phase to {EVOLUTION}, and "
            "nothing can detect that. Behind a control it adds the phase to one branch and not the other, which can be "
            f"detected: {phase} radians here. A circuit that leaves it out fails.")


def limits(tasks, max_total_qubits):
    """The caps and the reason for each."""
    task = tasks[0]
    if task.get("check") == "bound":
        anc = task.get("max_ancillas", 0)
        anc_text = "No ancillas." if anc == 0 else f"At most {anc} ancilla{'' if anc == 1 else 's'} for local blocks."
        return (f"{anc_text} At most {task['max_terms']:,} terms in a step and {task['max_work']:,} units of work for the "
                "bound, so that the check finishes in time.")
    largest = max(t["target_qubits"] for t in tasks)
    k = task["max_ancillas"]
    ancillas = "No ancillas" if k == 0 else "At most 1 ancilla" if k == 1 else f"At most {k} ancillas"
    if k and max(t["target_qubits"] + t["max_ancillas"] for t in tasks) == max_total_qubits:
        ancillas += (f": the verifier simulates up to {max_total_qubits} qubits, and "
                     + (f"the largest member uses {largest}" if len(tasks) > 1 else f"the target uses {largest}"))
    fewer = sorted({(t["system_qubits"], t["max_ancillas"]) for t in tasks if t["max_ancillas"] != k})
    if fewer:  # members whose ancilla cap is lower, as calibrated for their verification time
        ancillas += " (" + _and([f"{a} at {n} qubits" for n, a in fewer]) + ", where a dense op costs the verifier most)"
    caps = sorted({c for t in tasks for c in ([t["max_dense_ops"]] if isinstance(t["max_dense_ops"], int) else t["max_dense_ops"])})
    dense = f"{caps[0]:,}" if len(caps) == 1 else f"{caps[0]:,} to {caps[-1]:,}"
    return (f"{ancillas}. At most {task['max_gates']:,} gates and {dense} <a class=term href='../rules.html#dense-op'>dense "
            f"ops</a>{'' if len(caps) == 1 else ' (by ' + ('size and ' if len(tasks) > 1 else '') + 'number of ancillas)'}, so that any legal circuit can be "
            "simulated in time. None of these caps is about hardware.")


# Shown to the reader, never run or opened from here: trusted code does not reach into research/.
RUN_STARTER = "uv run --frozen python starter/example_trotter.py"
RUN_KIT_EXAMPLE = "uv run --frozen --group dev python research/example.py"
RUN_DRIVEN = "uv run --frozen --group dev python baselines/driven.py"


def first_command(tasks, family=None, worked_entry=None):
    """(what it does, the command), or None. It passes the check, and is only a place to start.

    tests/test_site_problems.py runs every one of them when SYNTH_FIRST_COMMANDS is set.
    """
    problem = PROBLEMS.get(tasks[0].get("model", ""))
    if problem is None:
        return None
    if tasks[0].get("check") == "bound":
        if worked_entry is None:
            return None
        return ("Check a finished entry, whose <code>circuit.txt</code> shows the format:",
                f"uv run --frozen python cli/synth.py verify {worked_entry}")
    member = next(m for m in family["members"] if m["scored"]) if family else None
    task_id, out = (member["task_id"], member["label"]) if family else (tasks[0]["id"], "gates")
    if driven(tasks[0]):
        head = RUN_DRIVEN, f"--task {task_id}"
    elif "--formula" in problem.start:
        head = RUN_KIT_EXAMPLE, task_id
    else:
        head = RUN_STARTER, f"--task {task_id}"
    line = " \\\n  ".join((*head, f"{problem.start} --out {out}.json"))
    return (f"Build a circuit that passes for one member, {member['label']}. An entry needs one for every member:" if family else
            "Build a circuit that passes, as a place to start:"), line


def term_list(task):
    """Every Pauli term, as the task file writes it, or as an entry does where the strings are long."""
    def name(p):
        if task.get("check") != "bound":
            return p
        return "".join(f"{ch}{q}" for q, ch in enumerate(p) if ch != "I") or "I"
    lines = "\n".join([f"{name(p)} {c!r}" for p, c in task["terms"]]
                      + [f"{p} {a!r} cos({ph!r} + {w!r} t)" for p, a, ph, w in task.get("drive", [])])
    return f"<pre class=terms tabindex=0 role=region aria-label='Pauli terms'>{lines}</pre>"


def ask(tasks, family=False):
    """What to build, in one or two sentences."""
    task = tasks[0]
    goal = "Use as few T gates, as little T-depth and as few ancillas as you can."
    if task.get("check") == "bound":
        bound_goal = goal if task.get("max_ancillas", 0) > 0 else "Use as few T gates and as little T-depth as you can."
        return (f"Write a product formula for U = {EVOLUTION} with t = {task['t']}: the rotations of one step, how often to "
                f"repeat it, and a Clifford+T word for each rotation. {bound_goal}")
    each = "For every member below, build" if family else "Build"
    return f"{each} a Clifford+T circuit for U = {target(task)} with t = {task['t']}. {goal}"


# The rows of "The problem" that block() folds into one disclosure: why the task matters and where it comes from.
FOLDED = ("Why it matters", "Where it comes from", "Why this instance", "Where it is hard", "Read more")


def block(tasks, *, max_total_qubits, best="", related="", family=None, worked_entry=None, rel="../", picture="",
          purpose=()):
    """The "The problem" section. `best` and `related` are HTML from the board; `family` is given on a family's page.

    `picture` is the drawing of site_pictures, shown above the facts, and `purpose` the rows of site_purpose: where the
    model comes from and why this instance follow "Why it matters", and the reading list follows "Where it is hard".
    Those background rows (FOLDED) are folded into one disclosure under the facts, so that the figures come sooner; they
    stay in the page.
    """
    purpose = dict(purpose)
    task, problem = tasks[0], PROBLEMS.get(tasks[0].get("model", ""))
    bound = task.get("check") == "bound"
    rows = []
    if problem:
        n = max(t["system_qubits"] for t in tasks)
        largest = [t for t in tasks if t["system_qubits"] == n]
        size = f"At {n} qubits: " if family else ""
        rows.append(("Hamiltonian", f"<span class=eq>{problem.formula}</span>. {problem.symbols + ' ' if problem.symbols else ''}"
                     f"{size}{term_summary(largest)}: {_term_kinds(largest[0], problem)}."))
        rows.append(("Qubits", problem.qubits))
    else:
        rows.append(("Hamiltonian", term_summary(tasks) + "."))
    rows.append(("Correct when", ("every member's circuit meets " if family else "") + pass_condition(task)
                 + (f" <a href='{rel}rules.html#checked-by-a-bound'>How the bound works</a>." if bound else "")))
    if note := identity_note(task):
        rows.append(("The identity", note))
    rows.append(("Limits", limits(tasks, max_total_qubits)))
    if best:
        rows.append(("Best so far", best))
    if problem and problem.example and not bound:
        member = next(m["task"] for m in family["members"] if m["scored"]) if family else task
        text = problem.example(member)
        rows.append(("Example", f"With {member['system_qubits']} qubits, {text[0].lower()}{text[1:]}" if family else text))
    if problem:
        rows.append(("Why it matters", problem.why + (
            " The figures here are certificates at a size that matters." if bound else
            " The instances are small, so their T-counts do not carry over to useful sizes." if family else
            " The instance is small, so its T-counts do not carry over to useful sizes.")))
        rows.extend((name, purpose[name]) for name in ("Where it comes from", "Why this instance") if name in purpose)
        rows.append(("Where it is hard", problem.difficulty + (BOUND_DIFFICULTY if bound else "")))
        rows.extend((name, purpose[name]) for name in ("Read more",) if name in purpose)
    if related:
        rows.append(("Not to confuse with", related))
    def facts(rows):
        return "<dl class=facts>" + "".join(f"<dt>{name}</dt><dd>{text}</dd>" for name, text in rows) + "</dl>"

    folded = [r for r in rows if r[0] in FOLDED]
    out = [f"<section class=problem><h2 id=problem>The problem</h2><p>{ask(tasks, bool(family))} <a href='#{'cost' if family else 'frontier'}'>"
           f"Go straight to the {'costs' if family else 'frontier'}</a>.</p>{picture}"
           + facts([r for r in rows if r[0] not in FOLDED])
           + (f"<details class=more id=background><summary>Background and sources: "
              f"{_and([{'Read more': 'further reading'}.get(name, name.lower()) for name, _ in folded])}</summary>{facts(folded)}</details>" if folded else "")]
    in_a_clone = ""
    if command := first_command(tasks, family, worked_entry):
        what, line = command
        out.append(f"<p><b>First command.</b> {what}</p><pre class=command tabindex=0>{html.escape(line)}</pre>")
        in_a_clone = "Run it in a clone of the repository, after <code>uv sync --frozen --group dev</code>. It can take a few minutes. "
    anchor, words = (("#entries-for-a-task-checked-by-a-bound", "The entry format") if bound else
                     ("#family-entries", "How to file a family entry") if family else ("", "How to submit"))
    out.append(f"<p class=hint>{in_a_clone}<a href='{REPO}/SUBMIT.md{anchor}'>{words}</a> &middot; "
               f"<a href='{REPO}/TRACKS.md'>What each task tests</a></p>")
    return "".join(out)
