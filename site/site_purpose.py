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
    "hubbard": Background(_HUBBARD),
    "heisenberg-chain": Background(_HEISENBERG),
    "heisenberg-ring": Background(
        _HEISENBERG + " This ring of 100 spins at t = n is the instance they costed, so an entry here can be set beside a "
        "published T-count.",
        time="t = {t} = n, the time of the instance of [[childs2018toward|Childs et al.]], 250 times that of the open chain."),
    "heisenberg-grid": Background(
        "Layers of spins coupled to their neighbours are the simplest model of a layered magnet. In a random field, the 2D "
        "lattice is where many-body localization is least understood, studied by [[decker2022many|Decker et al.]], and "
        "[[yoshioka2024hunting|Yoshioka et al.]] cost a related 6 &times; 6 model for fault-tolerant energy estimation."),
    "tfim": Background(
        "The transverse-field Ising model is the plainest model of a quantum phase transition. On the square lattice its "
        "critical field has been located by quantum Monte Carlo [[blote2002cluster]], and g = 3 is near it. "
        "[[beverland2022assessing|Beverland et al.]] take a 2D model of this kind with 100 spins as one of three applications for assessing "
        "what practical quantum advantage needs."),
    "schwinger": Background(
        "The Schwinger model [[schwinger1962gauge]], quantum electrodynamics in one dimension, is the standard first test of "
        "simulating gauge theories, set on a lattice in the Hamiltonian form of [[kogut1975hamiltonian|Kogut and Susskind]]. "
        "Its real-time dynamics were first simulated digitally on a few trapped-ion qubits [[martinez2016real]], and "
        "[[farrell2024quantum|Farrell et al.]] ran this truncated form on 112 qubits.",
        time="t = {t} is the board's rule, t = &pi; / (&lambda;<sub>max</sub> &minus; &lambda;<sub>min</sub>), applied to the "
             "same model at 10 qubits, since the spectrum at 100 cannot be computed."),
}

# (start of a model's name, kind): the first match is the model's kind.
KINDS = (
    ("h2_", "h2"), ("h4_chain", "h4"), ("lih_", "lih"), ("n2_", "n2"), ("beh2_", "beh2"),
    ("hubbard_2x2", "hubbard-small"), ("hubbard_1x4", "hubbard-small"), ("hubbard_chain", "hubbard-chain"),
    ("hubbard_grid", "hubbard-grid"), ("hubbard_honeycomb", "hubbard-honeycomb"), ("hubbard", "hubbard"),
    ("heisenberg_ring", "heisenberg-ring"), ("heisenberg_grid", "heisenberg-grid"), ("heisenberg", "heisenberg-chain"),
    ("tfim", "tfim"), ("schwinger", "schwinger"),
)

CHEMICAL_ACCURACY = 1.6  # mHa, about 1 kcal/mol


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


def epsilon_text(tasks):
    task = tasks[0]
    eps, t = task["epsilon"], task["t"]
    power = round(math.log10(eps))
    shown = f"10<sup>&minus;{-power}</sup>" if math.isclose(eps, 10.0 ** power) and power < 0 else f"{eps:g}"
    out = (f"&epsilon; = {shown} is the same on every task: the circuit may differ from the target by at most that, on the "
           "worst input state.")
    if _is_molecular(task):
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
        out.append("With no ancillas and the T-depth set by a fixed layout of the rotations, what is ranked is the product "
                   "formula, its number of steps and the precision of its words.")
    elif task["max_ancillas"]:
        out.append(f"Up to {task['max_ancillas']} ancilla{'' if task['max_ancillas'] == 1 else 's'}, so a circuit can trade "
                   "qubits for T-depth.")
    return " ".join(out)


def rows(tasks, *, family=None, families=(), rel=""):
    """[(name, html)] of the purpose rows, or [] for a model of a kind with no text here.

    `families` is [(family, title)] of the suite's families, for a task whose time is that of one of them.
    """
    task = tasks[0]
    k = kind(task.get("model"))
    background = BACKGROUND.get(k)
    if background is None:
        return []
    why = " ".join(x for x in (size_text(tasks, family), time_text(tasks, family, families, background),
                               epsilon_text(tasks), coupling_text(tasks, background), variant_text(tasks, family)) if x)
    keys = list(dict.fromkeys(cited(background.source) + cited(why)))
    out = [("Where it comes from", render(background.source, rel)), ("Why this instance", render(why, rel))]
    out.append(("Read more", "<ul class=reading>" + "".join(
        f"<li>{_link(key, _who(REF[key]) + ' (' + REF[key]['year'] + ')', rel)}: {html.escape(REF[key]['title'])}</li>"
        for key in keys) + "</ul>"))
    return out
