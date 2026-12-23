"""What a task asks for, generated from its pinned task file, so that no figure on a page can go stale.

Everything here returns HTML. The binding definitions are verify/verify.py and, for a task checked by a bound,
verify/certified.py; these functions only put them into words and equations.
"""

import math

# The sources a task description names, and where the task departs from them. The descriptions are in frozen task
# files, so a clarification can only be made here. {t} is the task's time.
_CHILDS = ("The couplings and the range of the field are those of <a href='{rel}references.html#childs2018toward'>Childs et "
           "al.</a> The rest differs: the paper puts the spins on a ring (periodic boundaries) and evolves them for t = n, "
           "the number of spins. Here the chain has open ends and t = {t}, so gate counts in the paper do not compare "
           "with these.")
SOURCE_NOTE = {"heisenberg_10q_obc_disordered": _CHILDS, "heisenberg_chain": _CHILDS}


def follows_spectral_rule(task):
    """Whether t is pi / (lambda_max - lambda_min) to two significant figures. None where the spectrum is not known."""
    spread_t = task.get("spectral_spread_t")
    if spread_t is None:
        return None
    return float(f"{math.pi * task['t'] / spread_t:.2g}") == task["t"]


def terms(task):
    """The task's Pauli terms without the identity, and the identity's coefficient or None."""
    rest = [(p, c) for p, c in task["terms"] if set(p) != {"I"}]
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


def target(task):
    """The operator U an entry has to implement."""
    if task["controlled"]:
        return f"|0&#10217;&#10216;0| &otimes; I + |1&#10217;&#10216;1| &otimes; {EVOLUTION}"
    return EVOLUTION


def pass_condition(task):
    """The inequality an entry has to meet, and what its symbols mean."""
    if task.get("check") == "bound":
        return (f"<span class=eq>r &times; (b + w) &le; &epsilon; = {task['epsilon']}</span>, where r is the number of steps, "
                "b a proven bound on the error of one step of your product formula, and w the summed errors of the "
                "Clifford+T words in that step. This implies that the whole circuit is within &epsilon; of e<sup>&minus;iHt</sup>, "
                "up to a global phase, for every input state.")
    clean = task["max_ancillas"] > 0
    left, right = ("C (I &otimes; |0&#10217;)", "U &otimes; |0&#10217;") if clean else ("C", "U")
    return (f"<span class=eq>min<sub>&phi;</sub> &#8214;{left} &minus; e<sup>i&phi;</sup> {right}&#8214; + m &le; &epsilon; = "
            f"{task['epsilon']}</span>, where C is your circuit, U = {target(task)}"
            + (", |0&#10217; is the state its ancillas start and end in" if clean else "")
            + ", &#8214;&middot;&#8214; is the spectral norm (the worst case over input states), and m is the verifier's small "
              "allowance for rounding.")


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
    ruled = [t for tb in board["tasks"].values() if follows_spectral_rule(t := tb["task"])]
    bound = [t for tb in board["tasks"].values() if (t := tb["task"]).get("check") == "bound"]
    families = [fb["family"] for fb in board["families"].values()]
    out = [f"<p>{len(ruled)} of the {len(board['tasks'])} single tasks use t = &pi; / (&lambda;<sub>max</sub> &minus; &lambda;<sub>min</sub>), the extreme "
           "eigenvalues of H on the full qubit space, rounded to two significant figures. The eigenphases of "
           f"{EVOLUTION} then span half the unit circle.</p>"]
    if families:
        times = sorted({m["task"]["t"] for f in families for m in f["members"]})
        out.append("<p>The size families do not follow that rule. All members of a family share one time, so that its figures "
                   f"at two sizes differ only through the system: t = {' or '.join(map(str, times))}."
                   + (" The tasks checked by a bound use the time of the family with the same model." if bound else "")
                   + "</p>")
    return "".join(out)
