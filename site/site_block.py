"""The block-encoding track (issue 381) in words: a task's title, its "The problem" block and the track's notes.

A block-encoding task asks for no evolution: it has no t, no epsilon, no Pauli terms and no ancilla cap. It pins a
target as integrals, an electron number, an encoding error delta, the accuracy of phase estimation it was chosen for,
the shifts it allows and caps on qubits, operations and label bits. This module puts those into words, as site_problems
does for the evolution tracks, and returns HTML. The binding definitions are verify/block_encoding.py and the README
section "The block-encoding track".

The text is per kind of model, found by the start of the model's name (MODELS), so a new task of a kind the board has
(H8 next to H4, or the two FeMoco tasks with their two deltas) needs no edit here. Nothing here reads an entry.
"""

import dataclasses
import json

from site_data import ROOT, frontier, is_block_encoding  # noqa: F401  is_block_encoding is re-exported
from site_render import REPO

CHEMICAL_ACCURACY = 1.6  # mHa, about 1 kcal/mol
SUBSCRIPT = str.maketrans("0123456789", "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089")

# How the board names each figure of a block-encoding receipt, in tables and headings.
AXIS_LABEL = {"alpha_x_t": "\u03b1 \u00d7 T per use", "t_depth": "T-depth", "logical_qubits": "Logical qubits"}
# Shown next to the ranked figures, never ranked: the declared normalisation, the T gates of one use, and the uses of U
# that phase estimation needs to reach the task's target accuracy.
UNRANKED = ("alpha", "t_per_use", "qpe_uses")
UNRANKED_LABEL = {"alpha": "\u03b1", "t_per_use": "T per use", "qpe_uses": "QPE uses"}
UNRANKED_HINT = {
    "alpha": "the normalisation the entry declares: the block is H/\u03b1",
    "t_per_use": "T gates in one use of U, the phase gradient state left out",
    "qpe_uses": "\u2248 \u03c0 \u03b1 / (2 \u03b5_QPE) uses of U for QPE to the task's target accuracy",
}

# The note every page of the track carries. [[key]] citations are rendered by site_purpose.render.
MEASUREMENT_NOTE = (
    "Figures here use no measurement: every uncomputation is unitary, so a logical AND costs 4 T "
    "[[gidney2018halving]] and its inverse 4 more. Published Toffoli counts, such as those of "
    "[[vonburg2021quantum|von Burg et al.]] and [[lee2021even|Lee et al.]], often uncompute by measurement, which costs "
    "no T; they are not comparable one for one. The unranked 'T (meas. eq.)' column gives the equivalent T per use "
    "under measurement-assisted uncomputation by subtracting 4 T per AND_UNC operation reported in the receipt "
    "(replacing each unitary AND_UNC with X-basis measurement and classically controlled Clifford fix-up at 0 T, while "
    "forward ANDs, non-AND T gates, and phase-gradient preparation are unchanged).")


def measurement_assisted_estimate(res):
    """Unranked measurement-assisted equivalent T count per use from a block-encoding receipt's resources.

    Uses the exact `and_unc_gadgets` count reported by the verifier (each AND_UNC costs 4 T unitarily and 0 T with
    measurement-assisted uncomputation). Returns a dict with t_per_use_meas_eq, saved_t, and_unc_gadgets,
    alpha_x_t_meas_eq (or None if alpha is missing), and basis, or None if the receipt lacks t_per_use or
    and_unc_gadgets. Never used for ranking.
    """
    if not isinstance(res, dict):
        return None
    t_use = res.get("t_per_use")
    and_uncs = res.get("and_unc_gadgets")
    if not isinstance(t_use, (int, float)) or isinstance(t_use, bool):
        return None
    if not isinstance(and_uncs, int) or isinstance(and_uncs, bool) or and_uncs < 0:
        return None
    saved_t = min(4 * and_uncs, max(0, t_use))
    t_meas = t_use - saved_t
    ands = res.get("and_gadgets")
    non_and_t = (max(0, t_use - 4 * ands)
                 if isinstance(ands, int) and not isinstance(ands, bool) and ands >= 0 else None)
    alpha = res.get("alpha")
    alpha_x_t_meas = (alpha * t_meas) if isinstance(alpha, (int, float)) and not isinstance(alpha, bool) else None
    return {
        "t_per_use_meas_eq": t_meas,
        "saved_t": saved_t,
        "non_and_t": non_and_t,
        "and_unc_gadgets": and_uncs,
        "and_gadgets": ands if isinstance(ands, int) and not isinstance(ands, bool) and ands >= 0 else None,
        "alpha_x_t_meas_eq": alpha_x_t_meas,
        "assumptions": (
            "Replaces each unitary AND_UNC (4 T) counted in the receipt with X-basis measurement and classically "
            "controlled Clifford fix-up (0 T); forward ANDs (4 T), non-AND T gates, and phase-gradient state "
            "preparation are unchanged. Unranked figure only."
        ),
    }


@dataclasses.dataclass(frozen=True)
class Model:
    """The hand-written part, for one kind of model. Text may use {atoms}, {orbitals}, {n} (system qubits) and {delta}
    (the task's delta in mHa, which tells apart two tasks of one model)."""

    name: str  # in a title; may use {atoms_sub}
    lead: str  # one plain sentence, also on the home page's card


MODELS = (
    ("hydrogen_chain", Model(
        name="H{atoms_sub} chain",
        lead="Block-encode the electrons of {atoms} hydrogen atoms in a row: a circuit whose corner, scaled by \u03b1, "
             "is their Hamiltonian within \u03b4 = {delta}.")),
    ("femoco", Model(
        name="FeMoco",
        lead="Block-encode the electrons of FeMoco, the active site of nitrogenase, in {orbitals} orbitals: a circuit "
             "whose corner, scaled by \u03b1, is their Hamiltonian within \u03b4 = {delta}.")),
)


def model(task):
    """The Model of a block-encoding task, or None for a kind with no text here."""
    m = task.get("model") or ""
    return next((spec for prefix, spec in MODELS if m.startswith(prefix)), None)


def source(task):
    """The integrals file a task names (`hamiltonian_source`), parsed, or None. It holds the geometry; the task file
    holds the same integrals inline, and those are binding."""
    path = task.get("hamiltonian_source")
    if not isinstance(path, str) or not path.startswith("suite/hamiltonians/") or ".." in path or not path.endswith(".json"):
        return None  # an .npz (FeMoco) holds integrals only, no geometry
    p = ROOT / path
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def orbitals(task):
    return task["system_qubits"] // 2


def atoms(task):
    data = source(task)
    return data["atoms"] if data and "atoms" in data else orbitals(task)


def _fields(task):
    k = atoms(task)
    return {"atoms": k, "atoms_sub": str(k).translate(SUBSCRIPT), "orbitals": orbitals(task), "n": task["system_qubits"],
            "delta": mha(task["delta"])}


def mha(ha):
    """An energy in Hartree as milli-Hartree, such as 0.01 -> "10 mHa" and 0.0008 -> "0.8 mHa"."""
    return f"{ha * 1000:.4g} mHa"


def units(task):
    """Energy units of a block-encoding task; existing chemistry tasks default to 'Ha'."""
    return task.get("units", "Ha")


def with_units(value, task):
    """An energy with the task's units and no conversion, such as "0.01 Ha" or "0.01 MeV"; a bare number when the
    task has none."""
    u = units(task)
    return f"{value} {u}" if u else f"{value}"


def format_energy(value, task):
    """Format an energy value with the task's units, adding mHa only for Hartree tasks."""
    u = units(task)
    if u == "Ha":
        return f"{value} Ha ({mha(value)})"
    if u:
        return f"{value:g} {u}"
    return f"{value:g}"


def title(task):
    """"H₄ chain, block encoding, 8 qubits, δ = 10 mHa", or the task's id where its model has no name here."""
    spec = model(task)
    if spec is None:
        return task["id"].split(".", 1)[1]
    return f"{spec.name.format(**_fields(task))}, block encoding, {task['system_qubits']} qubits, \u03b4 = {mha(task['delta'])}"


def lead(task):
    spec = model(task)
    return spec.lead.format(**_fields(task)) if spec else None


def axis_label(axis):
    return AXIS_LABEL.get(axis) or UNRANKED_LABEL.get(axis)


# How a sentence names a ranked axis: frontier.AXIS_NAME, which is ASCII, with the block-encoding axes as the board
# writes them.
SENTENCE_NAME = {"alpha_x_t": "\u03b1 \u00d7 T per use", "logical_qubits": "logical qubits"}


def axis_name(axis):
    return SENTENCE_NAME.get(axis) or frontier.AXIS_NAME.get(axis, axis)


# ---- The problem block ----

_SUB = lambda s: f"<sub>{s}</sub>"  # noqa: E731
_DAG = "<sup>&dagger;</sup>"
FORMULA = (f"H = &Sigma;{_SUB('pq')} h{_SUB('pq')} E{_SUB('pq')} + &frac12; &Sigma;{_SUB('pqrs')} (pq|rs) "
           f"&Sigma;{_SUB('&sigma;&tau;')} a{_DAG}{_SUB('p&sigma;')} a{_DAG}{_SUB('r&tau;')} a{_SUB('s&tau;')} "
           f"a{_SUB('q&sigma;')}")


def hamiltonian_text(task):
    n = orbitals(task)
    sha = task.get("data_sha256")
    if isinstance(sha, str):
        where = ("The one-body integrals h and the two-body ones (pq|rs), in chemists' order, are stored in a pinned "
                 f"external data blob in <code>suite/blobs.json</code> (SHA-256 <code>{sha[:12]}&hellip;</code>).")
    else:
        where = "The task file holds the one-body integrals h and the two-body ones (pq|rs), in chemists' order, inline."
    return (f"<span class=eq>{FORMULA}</span>, with E{_SUB('pq')} = &Sigma;{_SUB('&sigma;')} a{_DAG}{_SUB('p&sigma;')} "
            f"a{_SUB('q&sigma;')}, over {n} spatial orbitals p, q, r, s and the two spins &sigma;, &tau;. {where} "
            "H is taken with its trace removed: the constant is left to the shift below.")


QUBITS = ("System qubit 2p + &sigma; is orbital p with spin &sigma;, by the Jordan\u2013Wigner transformation with the "
          "spins interleaved: |1&#10217; when an electron is there. Every other qubit, the label, the work qubits and the "
          "phase gradient register, is in |0&#10217; in and out of the block, and every qubit counts as a logical qubit.")


def pass_condition(task):
    return (f"<span class=eq>&#8214;&alpha; B &minus; A&#8214; &le; &delta; = {with_units(task['delta'], task)}</span>, where B = "
            "&#10216;0|U|0&#10217; is the block of your circuit U with every qubit outside the system in |0&#10217;, in and "
            "out, &alpha; is the normalisation you declare, A is H plus the shift you declare, and &#8214;&middot;&#8214; is "
            f"the spectral norm on all 2<sup>{task['system_qubits']}</sup> states of the system. The leakage out of the "
            "block must be at most &delta; too. The verifier proves an upper bound on the left side, rounding included, "
            "and the error shown is that bound.")


def shift_text(task):
    """The electron-number shifts the task allows, in words."""
    allowed = task.get("shift") or {}
    if "electrons" not in task:
        return "The task fixes no number of electrons and allows no shift: A is H."
    n0 = task["electrons"]
    parts = []
    if allowed.get("polynomial"):
        parts.append("f(N) = f<sub>0</sub> + f<sub>1</sub>N + f<sub>2</sub>N<sup>2</sup>, a constant on that sector")
    if allowed.get("one_body"):
        parts.append("O&middot;(N &minus; N<sub>0</sub>), with O a one-body operator that keeps N, which vanishes there")
    if not parts:
        return f"The task fixes N<sub>0</sub> = {n0} electrons and allows no shift: A is H."
    return (f"The task fixes N<sub>0</sub> = {n0} electrons, the sector where phase estimation of the molecule's energy "
            "runs. An entry may add to H, with N the number of electrons: " + "; and ".join(parts) + ". The verifier builds "
            "these terms from the declaration itself.")


def limits(task):
    return (f"At most {task['max_qubits']:,} qubits, {task['max_operations']:,} operations in the gate list the entry "
            f"builds, and {task['max_label_bits']} label bits, since the check goes through all 2<sup>"
            f"{task['max_label_bits']}</sup> labels. None of these caps is about hardware.")


def ranked_text(rel="../"):
    return ("&alpha; &times; T per use, T-depth and logical qubits, on a frontier of the task's own. T per use leaves out "
            "the phase gradient state, which one copy serves for every use. Logical qubits play the part that ancillas "
            "play on the other tracks: under the <a class=term href='" + rel + "rules.html#significant-record'>"
            "significance bar</a> an entry is compared only with entries that use no more. &alpha;, T per use and the "
            "uses of U for phase estimation are shown next to them, and never ranked.")


def ask(task):
    return ("Build a Clifford+T circuit U, and declare a normalisation &alpha;, such that &alpha; times the block of U is "
            f"the Hamiltonian below to within &delta; = {with_units(task['delta'], task)}. Make &alpha; &times; T per use, T-depth and "
            "logical qubits as small as you can.")


def block(task, *, best="", worked_entry=None, rel="../", picture="", purpose=()):
    """The "The problem" section of a block-encoding task. `best` is HTML from the board, `picture` the drawing of
    site_pictures and `purpose` the rows of site_purpose. The page puts MEASUREMENT_NOTE above it."""
    purpose = dict(purpose)
    rows = [("Hamiltonian", hamiltonian_text(task)), ("Qubits", QUBITS), ("Correct when", pass_condition(task)),
            ("Shift", shift_text(task)), ("Ranked", ranked_text(rel))]
    rows.append(("Limits", limits(task)))
    if best:
        rows.append(("Best so far", best))
    rows.extend((name, purpose[name]) for name in ("Where it comes from", "Why this instance", "Read more") if name in purpose)
    out = [f"<section class=problem><h2 id=problem>The problem</h2><p>{ask(task)} <a href='#frontier'>Go straight to the "
           f"frontier</a>.</p>{picture}<dl class=facts>" + "".join(f"<dt>{n}</dt><dd>{t}</dd>" for n, t in rows) + "</dl>"]
    in_a_clone = ""
    if worked_entry:
        out.append("<p><b>First command.</b> Check a baseline, whose <code>circuit.txt</code> shows the format:</p>"
                   f"<pre class=command tabindex=0>uv run --frozen python cli/synth.py verify {worked_entry}</pre>")
        in_a_clone = "Run it in a clone of the repository, after <code>uv sync --frozen --group dev</code>. "
    out.append(f"<p class=hint>{in_a_clone}<a href='{REPO}/SUBMIT.md#entries-for-a-block-encoding-task'>The entry "
               f"format</a> &middot; <a href='{REPO}/README.md#the-block-encoding-track'>The track's rules</a></p>")
    return "".join(out)


def figure(key, v):
    """A figure of a block-encoding receipt for a table: α × T and α as decimals, with every digit in the tooltip."""
    if v is None or v == "-":
        return "-"
    if key == "alpha_x_t" and isinstance(v, float):
        return f"<span title='{v!r}'>{v:,.2f}</span>"
    if key == "alpha" and isinstance(v, float):
        return f"<span title='{v!r}'>{v:.4f}</span>"
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}"
    return str(v)


def qpe_uses_text(task):
    """How the QPE uses beside each entry are counted, with the task's target accuracy."""
    eps = task["qpe"]["target_accuracy"]
    return (f"&#8776; &pi; &alpha; / (2 &epsilon;<sub>QPE</sub>) uses of U for QPE to the task's target accuracy, "
            f"&epsilon;<sub>QPE</sub> = {format_energy(eps, task)})")
