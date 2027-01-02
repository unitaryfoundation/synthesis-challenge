"""Why each task is on the board: the "Where it comes from", "Why this instance" and "Read more" rows of a task page.

Two kinds of text, as in site_problems:

- Hand-written, per kind of model (KINDS, BACKGROUND): what the model stands for in physics or chemistry, with
  citations of refs.bib. A kind covers every model whose name starts with its prefix, so a new model of a kind the
  board already has (a Hubbard chain at other couplings, say) gets its text without an edit here.
- Generated from the task file and the suite: why this size, this time and this epsilon, and what the variant tests:
  a control qubit, mixtures, a bound in place of the exact check, one method over several sizes, the smoke test.

A citation is written [[key]] or [[key|words]], and becomes a link to the References page. One whose key refs.bib does
not have fails the build. Like the rest of the "The problem" block, nothing here reads an entry or a figure of the board.
"""

import dataclasses
import html
import math
import re
import urllib.parse

import site_block
import site_pictures
import site_problems
from site_refs import REFS
from site_render import safe_url

REF = {e["key"]: e for e in REFS}


@dataclasses.dataclass(frozen=True)
class Background:
    """The hand-written part, for one kind of model."""

    source: str  # where the model comes from and what it stands for, with citations
    time: str = ""  # why t has its value, where neither the spectral rule nor a family's shared time says it
    band: int = 0  # width of the band of the hopping alone, in units of the hop, for a lattice of fermions without ends


_MOLECULAR = ("A molecule's electrons are described in a small set of orbitals, here those of the minimal STO-3G basis "
              "[[hehre1969self]], and the Jordan\u2013Wigner transformation [[jordan1928paulische]] gives each orbital and spin "
              "a qubit. Phase estimation [[kitaev1995quantum]] [[abrams1999quantum]] reads a molecule's energy off repeated "
              "runs of this evolution [[aspuruguzik2005simulated]], so its circuit is the step that a chemistry calculation "
              "on a quantum computer repeats.")
_HUBBARD = ("The Hubbard model [[hubbard1963electron]] is a simple model of electrons in narrow energy bands: they hop "
            "between neighbouring sites and pay an energy U when two share one. Each site and spin is a qubit through the "
            "Jordan\u2013Wigner transformation [[jordan1928paulische]]. [[wecker2015solving|Wecker et al.]] set out how a "
            "quantum computer would study it, and fault-tolerant cost estimates of Trotter circuits for it "
            "[[kivlichan2020improved]] [[campbell2022early]] make it a leading candidate for a first useful application.")
_HEISENBERG = ("A chain of spins in a random field is a standard model of many-body localization: at a weak field its "
               "eigenstates are thermal, at a strong one localized [[pal2010many]]. [[childs2018toward|Childs et al.]] chose "
               "its dynamics, with a field drawn between &minus;1 and 1 as here, as a simulation beyond classical reach that "
               "needs the fewest quantum resources, and costed it for several algorithms.")

BACKGROUND = {
    "h2": Background(
        _MOLECULAR + " The hydrogen molecule in this basis is where demonstrations start: [[omalley2016scalable|O'Malley et al.]]"
        " computed its energy on superconducting qubits, both variationally and with Trotter steps and "
        "phase estimation."),
    "h4": Background(
        _MOLECULAR + " A chain of hydrogen atoms is a benchmark of many-body methods, and its infinite form a test of the state "
        "of the art [[motta2017towards]]. Four atoms with every orbital kept make 8 qubits."),
    "lih": Background(
        _MOLECULAR + " Lithium hydride is one of the two molecules, with water, on which "
        "[[aspuruguzik2005simulated|Aspuru-Guzik et al.]] demonstrated phase estimation of molecular energies in simulation."),
    "n2": Background(
        _MOLECULAR + " The binding curve of N<sub>2</sub> is a standard test of how methods such as coupled cluster cope as the "
        "correlation of the electrons grows [[chan2004state]]. H keeps the parity of the number of electrons of each spin, so "
        "two qubits can be removed by tapering [[bravyi2017tapering]]."),
    "beh2": Background(
        _MOLECULAR + " BeH<sub>2</sub> was the largest molecule of the hardware demonstrations of "
        "[[kandala2017hardware|Kandala et al.]], at equilibrium. Here both bonds are stretched."),
    "hubbard-small": Background(
        _HUBBARD + " On a ring, a Fourier transform for fermions [[ferris2014fourier]] diagonalises all of the hopping at once. "
        "With split-operator steps it gave the lowest costs in [[kivlichan2020improved|Kivlichan et al.]], as [[campbell2022early|Campbell]] sums up."),
    "hubbard-chain": Background(
        _HUBBARD + " The chain is its simplest geometry.", band=4),
    "hubbard-grid": Background(
        _HUBBARD + " In two dimensions it is hard for classical methods: a benchmark of many of them on the square lattice "
        "[[leblanc2015solutions]] mapped where they agree and where their errors lie.", band=8),
    "hubbard-honeycomb": Background(
        _HUBBARD + " The honeycomb is the lattice of graphene [[castroneto2009electronic]], and "
        "[[baysmidt2025fault|Bay-Smidt et al.]] cost fault-tolerant simulations of Hubbard models on it.", band=6),
    "hubbard-kagome": Background(
        _HUBBARD + " On the kagome lattice, of triangles that share corners, the hopping alone has a flat band and the "
        "spins are frustrated. [[erickson2026quantum|Erickson et al.]] made this 48-site lattice, there periodic, the "
        "benchmark of their resource estimates for early fault-tolerant machines.",
        time="t = {t} is the 128 steps of &delta;t = 0.1 of the circuit of [[erickson2026quantum|Erickson et al.]]."),
    "hubbard": Background(_HUBBARD),
    "heisenberg-chain": Background(_HEISENBERG),
    "heisenberg-ring": Background(
        _HEISENBERG + " This ring of 100 spins at t = n is the instance they costed, so an entry here can be set beside a "
        "published T-count.",
        time="t = {t} = n, the time of the instance of [[childs2018toward|Childs et al.]], 250 times that of the open chain."),
    "driven-heisenberg": Background(
        "A field that oscillates in time makes the Hamiltonian time-dependent, and its evolution a time-ordered exponential. "
        "[[casares2024quantum|Casares et al.]] took this driven chain, their Eq. 34, as the benchmark of commutator-free "
        "quasi-Magnus operators [[alvermann2011high]], and found them up to ten times cheaper in exponentials than the "
        "time-dependent Suzuki formulas of [[wiebe2010higher|Wiebe et al.]]. They leave the phases and frequencies of the field "
        "free; this task pins its own.",
        time="t = {t} = n, the time of the comparison in Fig. 4 of [[casares2024quantum|Casares et al.]]: the field on each "
             "spin swings through 1.3 to 2.5 periods."),
    "heisenberg-grid": Background(
        "Layers of spins coupled to their neighbours are the simplest model of a layered magnet. In a random field, the 2D "
        "lattice is where many-body localization is least understood, studied by [[decker2022many|Decker et al.]], and "
        "[[yoshioka2024hunting|Yoshioka et al.]] cost a related 6 &times; 6 model for fault-tolerant energy estimation."),
    "tfim": Background(
        "The transverse-field Ising model is the plainest model of a quantum phase transition. On the square lattice its "
        "critical field has been located by quantum Monte Carlo [[blote2002cluster]], and g = 3 is near it. "
        "[[beverland2022assessing|Beverland et al.]] take a 2D model of this kind with 100 spins as one of three applications for assessing "
        "what practical quantum advantage needs."),
    "ising-mixed": Background(
        "The Ising chain in a field with both a transverse and a longitudinal part is the standard non-integrable spin "
        "chain: it thermalises, and it builds up entanglement fast, which limits tensor-network simulation. "
        "[[sun2026quantum|Sun et al.]] place a quantum-classical crossover for its dynamics at about 100 sites, and this is "
        "their chain, couplings and time.",
        time="t = {t} = n / 2, the 1D time of [[sun2026quantum|Sun et al.]]"),
    "schwinger": Background(
        "The Schwinger model [[schwinger1962gauge]], quantum electrodynamics in one dimension, is the standard first test of "
        "simulating gauge theories, set on a lattice in the Hamiltonian form of [[kogut1975hamiltonian|Kogut and Susskind]]. "
        "Its real-time dynamics were first simulated digitally on a few trapped-ion qubits [[martinez2016real]], and "
        "[[farrell2024quantum|Farrell et al.]] ran this truncated form on 112 qubits.",
        time="t = {t} is the board's rule, t = &pi; / (&lambda;<sub>max</sub> &minus; &lambda;<sub>min</sub>), applied to the "
             "same model at 10 qubits, since the spectrum at 100 cannot be computed."),
    "schwinger-t14": Background(
        "The Schwinger model [[schwinger1962gauge]], quantum electrodynamics in one dimension, is the standard first test of "
        "simulating gauge theories, set on a lattice in the Hamiltonian form of [[kogut1975hamiltonian|Kogut and Susskind]]. "
        "Its real-time dynamics were first simulated digitally on a few trapped-ion qubits [[martinez2016real]], and "
        "[[farrell2024quantum|Farrell et al.]] ran this truncated form on 112 qubits out to t = 14.",
        time="t = {t} is the longest evolution time of [[farrell2024quantum|Farrell et al.]] (their Sec. V)."),
    "phi4": Background(
        "Scalar &phi;<sup>4</sup> theory on a lattice is the standard bosonic quantum field theory benchmark "
        "[[klco2019digitization]] [[hariprakash2024strategies]]. Digitising each site's field on four qubits gives a "
        "Hamiltonian whose potential is diagonal in the field basis and whose kinetic term is diagonal after a per-site "
        "quantum Fourier transform.",
        time="t = {t} is nine times the spectral rule's time (0.009), so second-order formulas take 12 steps rather than one."),
    "nmr": Background(
        "Liquid-state NMR measures how the nuclear spins of a molecule precess in a magnetic field and couple to one another "
        "through its bonds. Where the couplings are comparable with the differences of the spins' frequencies, the spins are "
        "strongly coupled and the spectrum has no simple form, so it is computed by simulating them. "
        "[[burov2026onestep|Burov and Javerzac]] simulated the 16 spins of anti-3,5-difluoroheptane on superconducting "
        "qubits, and this task takes the ten spins of their smaller model at 1 T."),
    "sparse-syk": Background(
        "The Sachdev&ndash;Ye&ndash;Kitaev model couples every quartet of N Majorana fermions at random. It is solvable at "
        "large N, chaotic as fast as quantum mechanics allows, and a toy model of a black hole in quantum holography. "
        "[[xu2020sparse|Xu et al.]] showed that keeping only a few quartets per fermion keeps these features, which makes "
        "it small enough to simulate on few qubits; this task keeps four per fermion, with couplings of one size and random "
        "signs. [[babbush2019quantum|Babbush et al.]] cost the dense model with Gaussian couplings on a fault-tolerant "
        "computer."),
}

# The block-encoding track (issue 381): what a block encoding is and why alpha x T per use is what is ranked, then the
# model. Its rows are made by block_rows, from the task's delta, its QPE accuracy and its shifts.
_BLOCK = ("A block encoding of a Hamiltonian H is a circuit U whose corner, the part with every extra qubit in |0&#10217; "
          "in and out, is H/&alpha; [[low2019hamiltonian]]. Qubitization makes one use of U and a reflection a walk whose "
          "phases are set by the eigenvalues of H/&alpha;, so phase estimation [[kitaev1995quantum]] reads an energy off "
          "it. Reaching an accuracy &epsilon; takes about &pi; &alpha; / (2 &epsilon;) uses of U [[babbush2018encoding]], "
          "so the T gates of an energy are about &alpha; &times; T per use times &pi; / (2 &epsilon;): that product is "
          "what is ranked here, for every &epsilon; at once. The ways to build U trade &alpha; against T per use: a sum of "
          "Pauli strings [[babbush2018encoding]], double factorization [[vonburg2021quantum]], tensor hypercontraction "
          "[[lee2021even]], with tables read by select-swap lookups [[low2024trading]]. A shift by the number of "
          "electrons lowers &alpha; on the sector that matters [[rocca2024reducing]] [[deka2024simultaneously]].")
BLOCK_BACKGROUND = {
    "hydrogen-chain": _BLOCK + (
        " A chain of hydrogen atoms is a benchmark of many-body methods [[motta2017towards]]. Each atom has one orbital "
        "in the minimal STO-3G basis [[hehre1969self]], made orthogonal to the others, and two qubits through the "
        "Jordan\u2013Wigner transformation [[jordan1928paulische]]."),
    "femoco": _BLOCK + (
        " FeMoco, the iron\u2013molybdenum cofactor, is the site where nitrogenase binds and reduces nitrogen. "
        "[[reiher2017elucidating|Reiher et al.]] proposed its electrons, in an active space of 54 orbitals, as a "
        "problem for a quantum computer. [[vonburg2021quantum|von Burg et al.]], [[lee2021even|Lee et al.]], "
        "[[rocca2024reducing|Rocca et al.]] and [[deka2024simultaneously|Deka and Zak]] each report the cost of a block "
        "encoding of it."),
}
BLOCK_KINDS = (("hydrogen_chain", "hydrogen-chain"), ("femoco", "femoco"))

# (start of a model's name, kind): the first match is the model's kind.
KINDS = (
    ("h2_", "h2"), ("h4_chain", "h4"), ("lih_", "lih"), ("n2_", "n2"), ("beh2_", "beh2"),
    ("hubbard_2x2", "hubbard-small"), ("hubbard_1x4", "hubbard-small"), ("hubbard_chain", "hubbard-chain"),
    ("hubbard_grid", "hubbard-grid"), ("hubbard_honeycomb", "hubbard-honeycomb"), ("hubbard_kagome", "hubbard-kagome"),
    ("hubbard", "hubbard"),
    ("driven_heisenberg", "driven-heisenberg"), ("heisenberg_ring", "heisenberg-ring"), ("heisenberg_grid", "heisenberg-grid"), ("heisenberg", "heisenberg-chain"),
    ("tfim", "tfim"), ("ising_mixed", "ising-mixed"), ("schwinger_truncated_t14", "schwinger-t14"), ("schwinger", "schwinger"),
    ("phi4", "phi4"), ("nmr_", "nmr"), ("sparse_syk", "sparse-syk"),
)

CHEMICAL_ACCURACY = 1.6  # mHa, about 1 kcal/mol
NOT_IN_HARTREE = {"sparse_syk_binary_10q"}  # molecular-track models whose coefficients are not energies in hartree


def kind(model):
    """The kind of a model, or None."""
    return next((k for prefix, k in KINDS if (model or "").startswith(prefix)), None)


def _who(e):
    """"Hubbard", "Jordan and Wigner" or "Childs et al.", from a refs.bib entry."""
    surnames = [a.split(",")[0].strip() if "," in a else a.split()[-1] for a in e.get("author", "").split(" and ")]
    return surnames[0] if len(surnames) == 1 else " and ".join(surnames) if len(surnames) == 2 else f"{surnames[0]} et al."


def _link(key, words, rel):
    if key not in REF:
        raise KeyError(f"a task page cites {key!r}, which refs.bib does not have")
    return f"<a href='{safe_url(rel + 'references.html#' + urllib.parse.quote(key, safe='-._~'))}'>{words}</a>"


CITE = re.compile(r"\[\[([\w-]+)(?:\|([^\]]+))?\]\]")
CITES = re.compile(r"(?:\[\[[\w-]+\]\](?:\s+|(?=\[\[)))*\[\[[\w-]+\]\]")  # a run of plain citations side by side


def render(text, rel=""):
    """Text with its citations as links. [[key|words]] links the words, which name the authors in the sentence. A run
    of plain [[key]] becomes one bracket, such as "(Kitaev 1995; Abrams and Lloyd 1999)"."""
    def run(m):
        keys = re.findall(r"\[\[([\w-]+)\]\]", m[0])
        return "(" + "; ".join(_link(k, f"{_who(REF[k])} {REF[k]['year']}" if k in REF else k, rel) for k in keys) + ")"
    return CITE.sub(lambda m: _link(m[1], m[2], rel), CITES.sub(run, text))


def cited(text):
    return [m[1] for m in CITE.finditer(text)]


# ---- Generated from the task ----

def _is_molecular(task):
    return task.get("track") == "molecular-evolution"


def size_text(tasks, family):
    task = tasks[0]
    n = max(t["system_qubits"] for t in tasks)
    if task.get("check") == "bound":
        beyond = (" No classical computer can even hold a state of 2<sup>{n}</sup> amplitudes." if n > 50 else
                  f" A single state of 2<sup>{n}</sup> amplitudes can still be simulated, but not the whole unitary that the "
                  "exact check needs.").format(n=n)
        return (f"At {n} qubits the circuit is too large to simulate.{beyond} So the verifier proves the error instead, with a "
                "commutator bound on the product formula [[childs2021theory]], and an entry is ranked on that certificate.")
    if family:
        sizes = sorted({t["system_qubits"] for t in tasks})
        scored = sorted({m["size"] for m in family["members"] if m["scored"]})
        shown = [s for s in sizes if s not in scored]
        return (f"The members have {site_problems._and([str(s) for s in sizes])} qubits, all within the 12 that the verifier "
                "simulates exactly, so each member's error is computed, not bounded. An entry has to work at every size, and "
                "the figures show how its cost grows"
                + (f"; {site_problems._and([str(s) for s in shown])} qubits are only shown, because so few qubits favour "
                   "compiling the matrix directly over simulating the Hamiltonian." if shown else "."))
    if task["role"] != "scored":
        return (f"{n} qubits are few enough to compile the {2 ** n} &times; {2 ** n} matrix directly, so the task is not ranked: "
                "it is for trying the whole workflow on something quick to check.")
    control = " and the control" if task["controlled"] else ""
    return (f"{n} qubits{control} are within the 12 that the verifier simulates exactly, ancillas included, so the error of a "
            "circuit is measured exactly, not bounded.")


def time_text(tasks, family, families, background):
    task, t = tasks[0], tasks[0]["t"]
    if family:
        return (f"All members share t = {t}, so the figures at two sizes differ only through the system: the board's rule for "
                "a single task would give each size a time of its own.")
    if site_problems.follows_spectral_rule(task):
        return (f"t = {t} follows the board's rule, t = &pi; / (&lambda;<sub>max</sub> &minus; &lambda;<sub>min</sub>) to two "
                f"figures: the eigenphases of {site_problems.EVOLUTION} then span half the circle, so the evolution is far "
                "from the identity and no two eigenvalues wrap onto each other.")
    if background and background.time:
        return background.time.format(t=t)
    # A family's time is its own field, or else that of its members.
    same = [(f, title) for f, title in families if f.get("t", (f.get("members") or [{}])[0].get("task", {}).get("t")) == t]
    if same:
        f, title = next(((f, title) for f, title in same if kind(f.get("model")) == kind(task.get("model"))), same[0])
        return (f"t = {t} is the time of the family \u201c{title}\u201d"
                + (", so this task carries that model to a size the family cannot reach." if f.get("model") == task.get("model")
                   else "."))
    return f"t = {t}."


def epsilon_text(tasks, suite_epsilon=0.001):
    task = tasks[0]
    eps, t = task["epsilon"], task["t"]
    power = round(math.log10(eps))
    shown = f"10<sup>&minus;{-power}</sup>" if math.isclose(eps, 10.0 ** power) and power < 0 else f"{eps:g}"
    if math.isclose(eps, suite_epsilon, rel_tol=1e-12, abs_tol=0.0):
        out = (f"&epsilon; = {shown} is the same on every task: the circuit may differ from the target by at most that, on the "
               "worst input state.")
    else:
        out = (f"&epsilon; = {shown} is set for this task: the circuit may differ from the target by at most that, on the "
               "worst input state.")
    if _is_molecular(task) and task.get("model") not in NOT_IN_HARTREE:
        energy = 1000 * eps / t
        where = ("about chemical accuracy" if abs(energy / CHEMICAL_ACCURACY - 1) < 0.1 else
                 "within chemical accuracy" if energy < CHEMICAL_ACCURACY else "a little looser than chemical accuracy")
        out += (f" Spread over t = {t}, that is an energy error of about {energy:.1f} mHa, {where}, which is "
                f"{CHEMICAL_ACCURACY} mHa or 1 kcal/mol.")
    if task.get("check") == "bound":
        out += " The bound is an upper limit, so an entry's true error can be far below &epsilon;."
    return out


NUMBER = ("no", "one", "two", "three", "four", "five", "six")


def repulsions(tasks):
    """The values of U over the tasks, read from their Pauli terms, for a Hubbard model; else []."""
    if not (tasks[0].get("model") or "").startswith("hubbard"):
        return []
    return sorted({u for t in tasks if (u := site_pictures.hubbard_strengths(t)[1]) is not None})


def coupling_text(tasks, background):
    """Where U lies against the width of the band of the hopping, on a lattice whose band the text states."""
    couplings = repulsions(tasks)
    if not (background and background.band and couplings):
        return ""
    def where(u):
        return "below" if u < background.band else "equal to" if u == background.band else "above"
    parts = [f"U = {u:g} is {where(u)} it" for u in couplings]
    return (f"On an endless lattice of this kind, the hopping alone spreads an electron's energy over a band "
            f"{background.band} times the hop wide: "
            + site_problems._and(parts) + ".")


def variant_text(tasks, family):
    """What this variant tests beyond its model."""
    task, out = tasks[0], []
    if task.get("mixtures"):
        out.append("Mixtures are admitted here. A word drawn at random from a mixture on every "
                   "use turns the coherent error of synthesis into an incoherent one [[hastings2017turning]], quadratically "
                   "smaller in the diamond norm [[campbell2017shorter]], so words can be shorter for the same guarantee. Its "
                   "frontier is its own, so that the two kinds of entry are never ranked together.")
    if task.get("target") == "time-ordered":
        out.append("The target is not e<sup>&minus;iHt</sup> but the time-ordered exponential, so where a step samples H in "
                   "time is part of the method, beside the formula and the words.")
    if task["controlled"]:
        out.append("Phase estimation [[kitaev1995quantum]] [[abrams1999quantum]] runs the evolution behind a control qubit, "
                   "so this task asks for that step itself. The identity term's phase then counts, and every controlled "
                   "rotation shares the control qubit, which makes T-depth a matter of scheduling.")
    if family and any(sum(m["size"] == s and "field" in m for m in family["members"]) > 1
                      for s in {m["size"] for m in family["members"]}):
        out.append("Several random fields at a size, and the worst of them counting, keep a method from being tuned to one "
                   "lucky field.")
    couplings = repulsions(tasks)
    if family and len(couplings) > 1:
        out.append(f"{NUMBER[len(couplings)].capitalize()} couplings at a size, and the worst of them counting, keep a method "
                   "from being tuned to one coupling.")
    if task.get("check") == "bound":
        anc = task.get("max_ancillas", 0)
        if anc:
            out.append(f"Up to {anc} ancilla{'' if anc == 1 else 's'} may be used by local blocks; with the T-depth of "
                       "plain rotations set by a fixed layout, what is ranked is the product formula, its local blocks, "
                       "its number of steps and the precision of its words.")
        else:
            out.append("With no ancillas and the T-depth set by a fixed layout of the rotations, what is ranked is the product "
                       "formula, its number of steps and the precision of its words.")
    elif task["max_ancillas"]:
        out.append(f"Up to {task['max_ancillas']} ancilla{'' if task['max_ancillas'] == 1 else 's'}, so a circuit can trade "
                   "qubits for T-depth.")
    return " ".join(out)


def block_kind(task):
    """The kind of a block-encoding task's model, or None."""
    return next((k for prefix, k in BLOCK_KINDS if (task.get("model") or "").startswith(prefix)), None)


def block_why(task):
    """Why this block-encoding instance: its size, its delta against chemical accuracy and QPE, and its shifts."""
    n, k = task["system_qubits"], block_kind(task)
    delta, eps = task["delta"], task["qpe"]["target_accuracy"]
    if k == "femoco":
        size = (f"At {n} qubits this is the track's headline instance, the active space of "
                "[[reiher2017elucidating|Reiher et al.]], on which the published costs of block encodings are compared.")
    else:
        size = (f"{n // 2} orbitals make {n} system qubits, few enough for the exact check to take seconds: this is a "
                "small member of the track, the place to test a construction before FeMoco [[reiher2017elucidating]].")
    total = 1000 * (delta + eps)
    where = ("within chemical accuracy" if total <= CHEMICAL_ACCURACY * 1.0001 else "looser than chemical accuracy")
    out = [size,
           f"&delta; = {delta} Ha is the error the encoding may have: every eigenvalue of the Hermitian part of &alpha; B "
           "is then within &delta; of one of A, by Weyl's inequality. It is a budget apart from phase estimation's. The "
           f"task was chosen for an accuracy of phase estimation &epsilon;<sub>QPE</sub> = {eps} Ha, and an energy is then "
           f"within &delta; + &epsilon;<sub>QPE</sub> = {total:.4g} mHa, {where}, which is {CHEMICAL_ACCURACY} mHa or 1 "
           "kcal/mol. The uses of U shown next to each entry are &pi; &alpha; / (2 &epsilon;<sub>QPE</sub>) "
           "[[babbush2018encoding]]."]
    shift = task.get("shift") or {}
    if shift.get("one_body"):
        out.append("The shift O&middot;(N &minus; N<sub>0</sub>) is allowed, the form of BLISS [[deka2024simultaneously]], "
                   "since phase estimation here runs at a fixed number of electrons.")
    elif shift.get("polynomial"):
        out.append("A polynomial shift in the number of electrons is allowed [[rocca2024reducing]].")
    return " ".join(out)


def block_rows(task, rel=""):
    """[(name, html)] of the purpose rows of a block-encoding task, or [] for a kind with no text here."""
    k = block_kind(task)
    if k is None:
        return []
    source, why = BLOCK_BACKGROUND[k], block_why(task)
    keys = list(dict.fromkeys(cited(source) + cited(why) + cited(site_block.MEASUREMENT_NOTE)))
    return [("Where it comes from", render(source, rel)), ("Why this instance", render(why, rel)),
            ("Read more", reading(keys, rel))]


def reading(keys, rel=""):
    """The "Read more" list: each cited reference, by its authors and year, with its title."""
    return "<ul class=reading>" + "".join(
        f"<li>{_link(key, _who(REF[key]) + ' (' + REF[key]['year'] + ')', rel)}: {html.escape(REF[key]['title'])}</li>"
        for key in keys) + "</ul>"


def rows(tasks, *, family=None, families=(), rel=""):
    """[(name, html)] of the purpose rows, or [] for a model of a kind with no text here.

    `families` is [(family, title)] of the suite's families, for a task whose time is that of one of them.
    """
    task = tasks[0]
    if site_block.is_block_encoding(task):
        return block_rows(task, rel)
    k = kind(task.get("model"))
    background = BACKGROUND.get(k)
    if background is None:
        return []
    why = " ".join(x for x in (size_text(tasks, family), time_text(tasks, family, families, background),
                               epsilon_text(tasks), coupling_text(tasks, background), variant_text(tasks, family)) if x)
    keys = list(dict.fromkeys(cited(background.source) + cited(why)))
    out = [("Where it comes from", render(background.source, rel)), ("Why this instance", render(why, rel))]
    out.append(("Read more", reading(keys, rel)))
    return out
