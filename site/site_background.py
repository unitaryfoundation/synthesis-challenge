"""The Background page: why the problem matters and how a Hamiltonian becomes a ranked circuit, for a newcomer.

Everything here is hand-written, and returns HTML. Three rules keep it true:

- It holds no figure of the board: no T-count, no entry, nothing a merge could change. The page reads only the suite
  (its error target and qubit limit) and the list of tasks, and a test builds it with and without entries.
- Where it paraphrases a rule (the error measure, T-depth, ancillas, the frontier), the binding wording is "What counts"
  in README.md and the Rules page, which it links to. It adds no rule.
- Every claim of physics or computer science cites refs.bib through `ref`, which fails the build on a missing key.

The figure is one pipeline drawn twice, side by side for a wide screen and top to bottom for a narrow one, so its text
is never scaled down until it cannot be read. A style rule shows one of the two.
"""

import urllib.parse

import site_problems
from site_pages import esc, sci, task_href, task_title, term
from site_refs import REFS
from site_render import REPO, draft_banner, head, page_footer, page_hero, safe_url

REF_KEYS = {e["key"] for e in REFS}
EVOLUTION = site_problems.EVOLUTION


def ref(key, text):
    """`text`, as HTML, linked to the entry `key` of refs.bib on the References page."""
    if key not in REF_KEYS:
        raise KeyError(f"the Background page cites {key!r}, which refs.bib does not have")
    return f"<a href='{safe_url('references.html#' + urllib.parse.quote(key, safe='-._~'))}'>{text}</a>"


# ---- The figure ----

# A stage's drawing fits a panel of PANEL_W x PANEL_H, with its own origin at the panel's top left corner.
PANEL_W, PANEL_H = 168, 120
# The three terms of the example keep one tint each from the Hamiltonian to the product formula.
TINTS = (0.9, 0.55, 0.25)
# The example's Pauli strings on four qubits, and the word of the fourth stage: syllables HT and SHT, as in the normal
# form of a Clifford+T word. Neither is a task's: they only show what the objects look like.
STRINGS = ("XXII", "IZZI", "IIYY")
WORD = "HTSHTHTSHTHTHT"

# (name above the drawing, the lines below it).
STAGES = (
    ("Hamiltonian", ("a sum of Pauli terms",)),
    ("Product formula", ("r short steps, one term", "after another")),
    ("Rotations", ("each term: Clifford gates", "around one rotation")),
    ("Clifford+T words", ("each rotation: a word of", "H, S and T gates")),
    ("Cost", ("the three figures", "the board ranks")),
)
PIPELINE_TEXT = ("A task in five stages. A Hamiltonian is a sum of Pauli terms. A product formula splits its evolution into "
                 "r short steps that take one term after another. Each term of a step becomes Clifford gates around one "
                 "rotation. Each rotation becomes a word of H, S and T gates. The board ranks the circuit's T-count, T-depth "
                 "and ancillas.")


def _sub(text, drop=4):
    """`text` set below the line as an index; the tspan after it has to come back up by the same `drop`."""
    return f"<tspan class=small dy={drop}>{text}</tspan>"


def _tile(x, y, letter, cls="gate", glyph="glyph", size=18):
    return (f"<rect class={cls} x={x} y={y} width={size} height={size} rx=3 />"
            f"<text class='{glyph}' x={x + size / 2:g} y={y + size / 2 + 4:g} text-anchor=middle>{letter}</text>")


def _cnot(x, control, target):
    return (f"<path class=wire d='M{x},{control}V{target + 7}M{x - 7},{target}h14' /><circle cx={x} cy={control} r=3.5 />"
            f"<circle class=wire cx={x} cy={target} r=7 />")


def _hamiltonian():
    out = [f"<text class=formula x=84 y=24 text-anchor=middle>H = &Sigma; c{_sub('k')}<tspan dy=-4> P</tspan>{_sub('k')}</text>"]
    for row, (string, tint) in enumerate(zip(STRINGS, TINTS)):
        y = 36 + 24 * row
        out.append(f"<rect class=term x=18 y={y} width=10 height=18 rx=2 fill-opacity={tint} />")
        out += [_tile(40 + 22 * q, y, p, glyph="glyph idle" if p == "I" else "glyph") for q, p in enumerate(string)]
        out.append(f"<text class=formula x=140 y={y + 14}>+{' &hellip;' if row == len(STRINGS) - 1 else ''}</text>")
    return "".join(out)


def _product_formula():
    out = ["<text class=formula x=84 y=24 text-anchor=middle>e<tspan class=small dy=-5>&minus;iHt</tspan>"
           "<tspan dy=5> &asymp; r short steps</tspan></text>"]
    for x, name in ((10, "step 1"), (62, "step 2"), (116, "step r")):
        out += [f"<rect class=term x={x + 14 * k} y=40 width=13 height=44 rx=2 fill-opacity={tint} />"
                for k, tint in enumerate(TINTS)]
        out.append(f"<text class='sub small' x={x + 20.5} y=101 text-anchor=middle>{name}</text>")
    out.append("<text class=formula x=109.5 y=66 text-anchor=middle>&hellip;</text>")
    return "".join(out)


def _rotations():
    top, low = 52, 86
    out = ["<text class=formula x=84 y=24 text-anchor=middle>one term: e<tspan class=small dy=-5>&minus;i&theta;XX</tspan></text>",
           f"<path class=wire d='M8,{top}H160M8,{low}H160' />"]
    for x in (14, 136):
        out += [_tile(x, top - 9, "H"), _tile(x, low - 9, "H")]
    out += [_cnot(46, top, low), _cnot(122, top, low),
            f"<rect class=rot x=62 y={low - 11} width=44 height=22 rx=3 />"
            f"<text class=glyph x=84 y={low + 4} text-anchor=middle>R{_sub('z', 3)}<tspan dy=-3>(2&theta;)</tspan></text>"]
    return "".join(out)


def _words():
    out = [f"<text class=formula x=84 y=24 text-anchor=middle>R{_sub('z', 3)}<tspan dy=-3>(2&theta;) &asymp;</tspan></text>"]
    per_row = len(WORD) // 2
    for row in range(2):
        y = 38 + 28 * row
        out.append(f"<path class=wire d='M6,{y + 9}H162' />")
        for k, gate in enumerate(WORD[row * per_row:(row + 1) * per_row]):
            t = gate == "T"
            out.append(_tile(12 + 21 * k, y, gate, "tgate" if t else "gate", "glyph tglyph" if t else "glyph"))
    out.append("<text class='sub small' x=84 y=104 text-anchor=middle>&hellip; longer for more precision</text>")
    return "".join(out)


def _cost():
    def square(x, y):
        return f"<rect class=term x={x} y={y} width=7 height=7 rx=1 />"

    rows = (("T-count", "T gates in all", lambda y: "".join(square(x, y + 11) for x in (12, 22, 32))),
            ("T-depth", "layers of T gates", lambda y: "".join(square(x, y + dy) for x, dy in
                                                                 ((12, 6), (12, 16), (22, 11), (32, 6), (32, 16)))),
            ("Ancillas", "extra qubits", lambda y: f"<path class=wire d='M12,{y + 7}h27M12,{y + 14}h27' />"
                                                   f"<path class=anc d='M12,{y + 22}h27' />"))
    out = []
    for i, (name, what, icon) in enumerate(rows):
        y = 8 + 37 * i
        out.append(icon(y) + f"<text class=name x=52 y={y + 13}>{name}</text>"
                   f"<text class='sub small' x=52 y={y + 26}>{what}</text>")
    return "".join(out)


ART = (_hamiltonian, _product_formula, _rotations, _words, _cost)


def pipeline_svg(tall=False):
    """The five stages from a Hamiltonian to the ranked figures: side by side, or top to bottom when `tall`.

    Each stage is a panel with its name and one short label. The drawing is an illustration with a text alternative: it
    shows no task and no entry.
    """
    gap = 30
    width, height = (340, len(STAGES) * (PANEL_H + gap) - gap) if tall else (len(STAGES) * (PANEL_W + gap) - gap, 190)
    out = [f"<svg class='chart pipeline {'tall' if tall else 'wide'}' viewBox='0 0 {width} {height}' role=img "
           f"aria-label='{esc(PIPELINE_TEXT)}'>"]
    for i, ((name, label), art) in enumerate(zip(STAGES, ART)):
        x, y = (0, i * (PANEL_H + gap)) if tall else (i * (PANEL_W + gap), 26)
        out.append(f"<g transform='translate({x},{y})'><rect class=box width={PANEL_W} height={PANEL_H} rx=10 />{art()}</g>")
        tx, ty, anchor = (PANEL_W + 14, y + 50, "start") if tall else (x + PANEL_W / 2, 16, "middle")
        out.append(f"<text class=stage x={tx:g} y={ty} text-anchor={anchor}>{name}</text>")
        ly = ty + 20 if tall else y + PANEL_H + 20
        out += [f"<text class=sub x={tx:g} y={ly + 16 * k} text-anchor={anchor}>{line}</text>" for k, line in enumerate(label)]
        if i + 1 < len(STAGES):
            out.append(f"<path class=arrow d='M{PANEL_W / 2:g},{y + PANEL_H + 5}v19m-5,-6l5,6l5,-6' />" if tall else
                       f"<path class=arrow d='M{x + PANEL_W + 6},{y + PANEL_H / 2:g}h17m-6,-5l6,5l-6,5' />")
    out.append("</svg>")
    return "".join(out)


def pipeline_figure():
    return ("<figure class=pipefig>" + pipeline_svg() + pipeline_svg(tall=True) +
            "<figcaption>From a task to a ranked circuit. The drawings are illustrations, not a task or an entry. "
            "<a href='#formula'>From a Hamiltonian to a circuit</a>, <a href='#words'>From a rotation to Clifford+T</a> "
            "and <a href='#board'>What the board checks and ranks</a> take the stages in turn.</figcaption></figure>")


# ---- The text ----

def _why_simulate():
    return (
        "<h2 id=why-simulate>Why simulate a Hamiltonian</h2>"
        "<p>The Hamiltonian H of a quantum system is the matrix that holds its energies and drives its motion: after a "
        f"time t, a state |&psi;&#10217; has become <span class=eq>{EVOLUTION}|&psi;&#10217;</span>. For n qubits the "
        "matrix has 2<sup>n</sup> rows, so a direct classical calculation runs out of memory at a few dozen qubits. "
        f"{ref('feynman1982simulating', 'Feynman (1982)')} proposed a computer that is itself quantum, and "
        f"{ref('lloyd1996universal', 'Lloyd (1996)')} showed that it can apply {EVOLUTION} efficiently when H is a sum of "
        "local terms.</p><ul>"
        "<li><b>Dynamics.</b> Prepare a state, apply the evolution and measure, to see how a magnet or a material "
        f"changes in time. {ref('childs2018toward', 'Childs et al. (2018)')} picked a spin chain as the cheapest such "
        "problem they could find beyond classical computers.</li>"
        f"<li><b>Energies.</b> Quantum phase estimation applies {EVOLUTION} many times, each controlled by another "
        f"qubit, and reads off an energy of H ({ref('abrams1999quantum', 'Abrams and Lloyd 1999')}). The energies "
        f"along a chemical reaction would be computed this way ({ref('reiher2017elucidating', 'Reiher et al. 2017')}), "
        "so some tasks ask for the controlled evolution.</li></ul>"
        "<p>In both, the evolution is the repeated step, so its cost is multiplied.</p>")


def _why_t_gates():
    return (
        "<h2 id=why-t-gates>Why T gates are the cost</h2>"
        "<p>Physical qubits are too noisy for a long computation, so it runs on logical qubits protected by an "
        f"error-correcting code. Under the leading schemes, such as the surface code, {term('clifford', 'Clifford gates')} "
        "(H, S, CNOT and the Pauli gates) are comparatively cheap, but they are not enough for a general computation. The "
        "gate usually added is T = diag(1, e<sup>i&pi;/4</sup>). Each T gate uses up a magic state, distilled from many "
        f"noisy copies ({ref('bravyi2005universal', 'Bravyi and Kitaev 2005')}), and in published estimates the factories "
        "that distil them can take most of the machine, depending on how fast it runs "
        f"({ref('litinski2019game', 'Litinski 2019')}; "
        f"{ref('beverland2022assessing', 'Beverland et al. 2022')}). So T gates are expected to dominate the cost under "
        "current schemes.</p><ul>"
        f"<li><b>{term('t-count', 'T-count')}</b> is the number of T gates, and so of magic states.</li>"
        f"<li><b>{term('t-depth', 'T-depth')}</b> is the number of layers of T gates, when those on separate qubits run "
        "at the same time. With enough factories it sets the running time; with few, the <span class=nobr>T-count</span> "
        "does "
        f"({ref('litinski2019game', 'Litinski 2019')}). <a href='rules.html#counting-t-depth'>A fixed rule</a> counts "
        "it.</li>"
        f"<li><b>{term('ancilla', 'Ancillas')}</b> are extra qubits, which start in |0&#10217; and must return to it. They "
        f"can buy a lower <span class=nobr>T-depth</span> ({ref('amy2014meet', 'Amy et al. 2014')}) or "
        f"<span class=nobr>T-count</span> ({ref('kivlichan2020improved', 'Kivlichan et al. 2020')}).</li></ul>"
        "<p>Which of the three matters most depends on the machine, so the board keeps them apart.</p>")


def _formula():
    return (
        "<h2 id=formula>From a Hamiltonian to a circuit</h2>"
        "<p>Every Hamiltonian here is a sum of simple terms, <span class=eq>H = &Sigma;<sub>k</sub> c<sub>k</sub> "
        "P<sub>k</sub></span>, each P<sub>k</sub> a Pauli string: a product of X, Y and Z matrices on some of the "
        "qubits. Evolving under one term is easy. Under the sum it is not, because the terms do not commute: the order in "
        "which two of them act matters.</p>"
        f"<p>A {term('product-formula', 'product formula')} takes small steps instead: it splits t into r steps, and in "
        "each evolves under the terms one after another, <span class='eq nobr'>" + EVOLUTION + " &asymp; "
        "(&Pi;<sub>k</sub> e<sup>&minus;i c<sub>k</sub> P<sub>k</sub> t/r</sup>)<sup>r</sup></span>. The error of this "
        f"formula, Trotter's, falls as 1/r ({ref('lloyd1996universal', 'Lloyd 1996')}). Suzuki's formulas of order p pass "
        "through the terms several times in a step, and their error falls as 1/r<sup>p</sup> "
        f"({ref('suzuki1991general', 'Suzuki 1991')}). Terms that nearly commute give a smaller error, which "
        f"{ref('childs2021theory', 'Childs et al. (2021)')} bound by commutators.</p>"
        "<p>Each factor e<sup>&minus;i&theta;P</sup> is a rotation: a few Clifford gates turn P into a Z on one qubit, a "
        "rotation R<sub>z</sub> on that qubit does the work, and the Clifford gates are undone. So a circuit is a long "
        "list of rotations, and both more steps and a higher order add to it.</p>"
        f"<p>Other methods exist, and for large molecules <a href='{REPO}/README.md#tasks-at-application-size'>they are "
        "usually preferred</a>. For lattice models, optimised product formulas can cost less "
        f"({ref('kivlichan2020improved', 'Kivlichan et al. 2020')}; {ref('campbell2022early', 'Campbell 2022')}).</p>")


def _words():
    return (
        "<h2 id=words>From a rotation to Clifford+T</h2>"
        "<p>The gate set is discrete, so a rotation R<sub>z</sub>(&theta;) by an arbitrary angle is not in it. It has to "
        "be approximated by a word: a sequence of H, S and T gates whose product is within a chosen precision &delta; of "
        "the rotation. The Solovay&ndash;Kitaev theorem says this is always possible, with a length that grows only as a "
        f"power of log(1/&delta;) ({ref('dawson2006solovay', 'Dawson and Nielsen 2006')}). The gridsynth algorithm of "
        f"{ref('ross2016optimal', 'Ross and Selinger (2016)')} does far better: for a typical angle it finds a word of "
        "about 3 log<sub>2</sub>(1/&delta;) T gates, the shortest possible or close to it for one rotation without "
        "ancillas. So each further digit of precision costs about ten T gates on every rotation.</p>"
        "<p>Errors add up, at worst: the error of a circuit is at most the error of its product formula plus the errors of "
        "all its words. A task allows one total, &epsilon;. Fewer steps leave less of it for the words, which must then be "
        "longer; more precise words leave more for the formula. Much of the work in an entry is this split, as the "
        "<a href='fieldnotes.html'>fieldnotes</a> record.</p>")


def _board(board):
    suite = board["suite"]
    tasks = [tb["task"] for tb in board["tasks"].values()]
    bound = sorted({t["system_qubits"] for t in tasks if t.get("check") == "bound"})
    text = (
        "<h2 id=board>What the board checks and ranks</h2>"
        f"<p>Each task fixes a Hamiltonian, a time t and the target &epsilon; = {sci(suite['epsilon'])}, the accuracy "
        f"at which {ref('childs2018toward', 'Childs et al. (2018)')} costed their benchmark. The "
        f"{term('error', 'error')} is a worst case: the distance in the spectral norm between the circuit and {EVOLUTION}, "
        "which is the largest error over all input states, up to one global phase and with every ancilla back in "
        "|0&#10217;. That distance plus a small numerical margin must be at most &epsilon;. Up to "
        f"{esc(suite['max_total_qubits'])} qubits, ancillas included, the verifier simulates the whole circuit.")
    if bound:
        sizes = " and ".join(str(n) for n in bound)
        text += (f" At {sizes} qubits nothing can be simulated: an entry there is a product formula with one word for each "
                 "rotation, and the verifier computes <a href='rules.html#checked-by-a-bound'>a proven upper bound</a> on "
                 f"its error, a commutator bound on the formula ({ref('childs2021theory', 'Childs et al. 2021')}) plus the "
                 "exact error of each word.")
    text += (
        "</p><p>There is no single score. Each task keeps the "
        f"{term('pareto-frontier', 'Pareto frontier')} of <span class=nobr>T-count</span>, <span class=nobr>T-depth</span> "
        "and ancillas: the entries for which no other "
        "entry is at least as good on all three and better on one. Each is a different trade-off, and each is a "
        "<a href='rules.html#record'>record</a>.</p>")
    return text


def _next_steps(board):
    smoke = board["suite"].get("smoke_task")
    tb = board["tasks"].get(smoke)
    first = (f" <a href='{task_href(smoke)}'>{esc(task_title(tb['task']))}</a> is the smallest, a smoke test that is not "
             "ranked." if tb else "")
    return (
        "<h2 id=next>Where to go next</h2><ul>"
        f"<li><b>Read a task page.</b> Each starts with its problem in words and equations.{first} "
        "<a href='index.html'>The board</a> lists them all.</li>"
        f"<li><b>Run the whole loop once.</b> <code>{esc(site_problems.RUN_STARTER)}</code> builds a circuit for the smoke "
        f"task and verifies it; <a href='{REPO}/starter/README.md'>the starter guide</a> walks through it.</li>"
        "<li><b>Look up a term</b> in the <a href='rules.html#glossary'>glossary</a>.</li>"
        f"<li><b>Submit a circuit.</b> <a href='{REPO}/SUBMIT.md'>SUBMIT.md</a> has the steps.</li></ul>")


def sections(board):
    """The page's sections, in reading order, each from its heading to the next."""
    return [_why_simulate(), _why_t_gates(), _formula(), _words(), _board(board), _next_steps(board)]


def background_page(board):
    """The Background page. It depends on the suite and its tasks only, never on the entries."""
    status = board["suite"].get("status")
    P = [head("Background | Synthesis Challenge", rel="", path="background.html",
              description="Why Hamiltonian simulation matters, why T gates are its cost on an error-corrected computer, "
                          "and how a Hamiltonian becomes a Clifford+T circuit: a five-minute introduction to the "
                          "Synthesis Challenge."),
         draft_banner(status),
         page_hero("Background", "What the board measures and why, in five minutes: Hamiltonian simulation, T gates, "
                   "product formulas and the synthesis of rotations.", path="background.html"),
         "<main class=wrap id=main tabindex=-1>",
         f"<p class=goal>Every entry on the board is a circuit for one operation, {EVOLUTION}. This page says what that "
         "operation is for, why its cost is counted in T gates, and how a Hamiltonian becomes a circuit of H, S, T and "
         "CNOT gates. It assumes no background in compiling circuits.</p>",
         pipeline_figure(),
         "<div class=bgtext>" + "".join(sections(board)) + "</div>",
         "</main>" + page_footer() + "</body></html>"]
    return "\n".join(P)
