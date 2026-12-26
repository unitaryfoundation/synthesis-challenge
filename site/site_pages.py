"""The board's pages: home, one page per task, one per entry, rules, the changes and the significant-records log.

Every string that comes from a submission (authors, method, tags, provenance)
is escaped here, and every URL from one goes through safe_url. Figures shown as
ranked are the verifier's; anything the envelope declares is labelled
self-reported.
"""

import html
import json
import pathlib
import re
from fractions import Fraction

import site_pictures
import site_problems
import site_purpose
from datetime import datetime

from site_charts import KINDS, OTHER, SERIES, SIZE_STYLES, marker, progress_svg, scatter_svg, size_chart_svg
from site_data import BADGE_INFO, ROOT, SOURCE_STATUS, best, cheapest_reference, frontier, frontmatter, layout, \
    leading_sizes, source_status
from site_ledger import changes, figure_lines
from site_render import REPO, SITE_NAME, SITE_URL, authors_compact, authors_html, draft_banner, formulas, head, \
    json_for_html, md_to_html, page_footer, page_hero, safe_url

LEVEL_TEXT = {"invalid": "invalid", "valid": "valid", "record": "record", "significant_record": "significant record"}


def esc(s):
    return html.escape(str(s), quote=True)


def prose(s):
    """Text of the suite, escaped, with its formulas set."""
    return formulas(esc(s))


def count(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


# What each model of the suite is called in a title. A model missing here is shown by its task id.
MODEL_NAME = {
    "h2_sto3g_jw": "H\u2082",
    "h4_chain_sto3g_jw": "H\u2084 chain",
    "lih_sto3g_fc_2e4o_jw": "LiH",
    "n2_stretched_sto3g_6e6o_jw_tapered": "Stretched N\u2082",
    "beh2_stretched_sto3g_fc_4e5o_jw": "Stretched BeH\u2082",
    "hubbard_2x2_jw": "Hubbard 2x2",
    "hubbard_1x4_jw": "Hubbard 1x4",
    "heisenberg_10q_obc_disordered": "Heisenberg chain",
    "heisenberg_chain": "Heisenberg chain",
    "hubbard_chain": "Hubbard chain",
    "hubbard_chain_couplings": "Hubbard chain, three couplings",
    "heisenberg_ring": "Heisenberg ring",
    "heisenberg_grid": "Heisenberg lattice 6x6",
    "tfim_grid": "Ising lattice 10x10",
    "hubbard_grid": "Hubbard lattice 10x5",
    "hubbard_honeycomb": "Hubbard honeycomb",
    "schwinger_truncated": "Schwinger model",
}


def task_title(task):
    """A task's readable name, such as "LiH, 8 qubits, controlled", or its id if its model has no name here."""
    name = MODEL_NAME.get(task.get("model"))
    if name is None:
        return task["id"].split(".", 1)[1]
    return (f"{name}, {task['system_qubits']} qubits" + (", controlled" if task["controlled"] else "")
            + (", mixed-unitary" if task.get("mixtures") else ""))


def family_title(family):
    """A family's readable name, such as "Hubbard chain, 4 to 10 qubits", or its id if its model has no name here."""
    name = MODEL_NAME.get(family.get("model"))
    if name is None:
        return family["id"].split(".", 1)[1]
    sizes = [m["size"] for m in family["members"]]
    return f"{name}, {min(sizes)} to {max(sizes)} qubits"


def _family_titles(board):
    """[(family, title)] of the board's families, for site_purpose."""
    return [(fb["family"], family_title(fb["family"])) for fb in board["families"].values()]


def num(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    return f"{v:,}" if isinstance(v, int) else esc(v)


def sci(v):
    """A small figure as "9.7294 × 10⁻⁴", with every digit of the receipt in its tooltip."""
    if v == 0:
        return "0"
    mantissa, exponent = f"{v:.4e}".split("e")
    mantissa = mantissa.rstrip("0").rstrip(".")
    power = f"10<sup>{str(int(exponent)).replace('-', '&minus;')}</sup>"
    return f"<span title='{esc(v)}'>{power if mantissa == '1' else f'{mantissa} &times; {power}'}</span>"


# How an entry's page names a receipt's fields, with a few words on those whose name does not say enough. A field
# missing here is shown under its own name.
FIELD = {
    "t_count": ("T-count", ""),
    "t_depth": ("T-depth", ""),
    "rotation_count": ("Rotation count", ""),
    "rotation_depth": ("Rotation depth", ""),
    "ancillas": ("Ancillas", ""),
    "logical_qubits": ("Qubits", "ancillas included"),
    "clifford_count": ("Clifford gates", ""),
    "cnot_count": ("CNOT gates", ""),
    "cz_count": ("CZ gates", ""),
    "two_qubit_count": ("Two-qubit gates", "CNOT and CZ"),
    "two_qubit_depth": ("Two-qubit depth", ""),
    "pauli_layers": ("Pauli layers", "layers of commuting rotations once every Clifford is moved to the end"),
    "total_gates": ("Total gates", ""),
    "circuit_depth": ("Circuit depth", "every gate counted"),
    "toffoli_equivalents": ("Toffoli equivalents", "T-count / 4"),
    "logical_spacetime_volume": ("Space-time volume", "qubits \u00d7 T-count / 4"),
    "steps": ("Steps", "of the product formula"),
    "factors": ("Factors", "in one step"),
    "rotations": ("Rotations", ""),
    "epsilon_target": ("Target \u03b5", ""),
    "achieved_error": ("Error", ""),
    "numerical_margin": ("Numerical margin", "allowance for floating-point rounding"),
    "numerical_upper_bound": ("Upper bound", "error plus margin: this must be at most \u03b5"),
    "numerical_lower_bound": ("Lower bound", "no choice of global phase gives a smaller error"),
    "unitarity_drift": ("Unitarity drift", "rounding in the simulation"),
    "ancilla_leakage": ("Ancilla leakage", "largest amplitude left outside the ancillas' |0\u27e9 state"),
    "optimal_global_phase": ("Global phase", "in radians, the one the error is measured at"),
    "phase_search": ("Phase search", "how the verifier found that phase"),
    "certified": ("Certified", "the error is a proven upper bound, not a simulated value"),
    "formula_bound": ("Product-formula part", "of the error bound"),
    "word_error": ("Rotation part", "of the error bound"),
    "averaged_channel": ("Averaged channel", "the error is for the average over fresh draws of every mixture, in half "
                         "the diamond norm, not for one fixed draw"),
    "polar_circuit_error": ("Circuit of polar factors", "error of the circuit with each mixture replaced by the polar "
                            "factor of its mean"),
    "mixture_error": ("Mixture part", "the bounds on each mixture's distance to its polar factor, summed"),
    "mixtures": ("Mixtures", "runs holding a mixture"),
    "mixture_terms": ("Mixture terms", "terms of a step holding a mixture"),
    "mean_t_count": ("Expected T-count", "of one draw, not ranked: the ranked T-count is the most any draw has"),
}


def field_list(fields, show):
    """A receipt's fields as a list, each under its FIELD name, with its value set by `show(key, value)`."""
    rows = []
    for k, v in fields.items():
        label, hint = FIELD.get(k, (k, ""))
        rows.append(f"<dt>{esc(label)}</dt><dd>{show(k, v)}"
                    + (f" <span class=hint>{esc(hint)}</span>" if hint else "") + "</dd>")
    return "<dl class=facts>" + "".join(rows) + "</dl>"


def error_figure(key, v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if not isinstance(v, (int, float)):
        return esc(v)
    return f"<span title='{esc(v)}'>{v:.4f}</span>" if key == "optimal_global_phase" else sci(v)


def percent(bar):
    """The significance bar, an exact decimal string such as "0.05", as "5%"."""
    return f"{float(Fraction(bar)) * 100:g}%"


def level_chip(e):
    if e["baseline"]:
        if e["level"] == "invalid":
            return "<span class='lvl baseline'>baseline</span> <span class='lvl invalid'>invalid</span>"
        return "<span class='lvl baseline'>baseline</span>" + (
            " <span class='lvl record'>record</span>" if e["level"] == "record" else "")
    return f"<span class='lvl {esc(e['level'])}'>{esc(LEVEL_TEXT[e['level']])}</span>" + (
        " <span class=adv title='moved the Pareto frontier when it merged'>&#9650; board-advancing</span>"
        if e.get("board_advancing") else "")


def badge_chips(e):
    out = []
    for slug in e.get("badges") or []:
        label, title = BADGE_INFO.get(slug, (slug, slug))
        out.append(f"<span class='badge' title='{esc(title)}'>{esc(label)}</span>")
    return " ".join(out)


def _entry_tags(e):
    env = e.get("envelope") or {}
    method = env.get("method") if isinstance(env.get("method"), dict) else {}
    tags = method.get("tags") if isinstance(method.get("tags"), list) else []
    return [str(t) for t in tags if isinstance(t, str) and t.strip()]


def task_href(tid, rel=""):
    return f"{rel}tasks/{esc(tid)}.html"


def family_href(fid, rel=""):
    return f"{rel}families/{esc(fid)}.html"


def entry_href(sid, rel=""):
    return f"{rel}entries/{esc(sid)}.html"


def recipe_link(e, text):
    """A link to the script that rebuilds the entry, or an empty string if no script does."""
    if source_status(e) != "recipe":
        return ""
    script = "baselines/baselines.py" if e["baseline"] else f"recipes/{e['id']}.py"
    return f"<a class=recipe href='{REPO}/{esc(script)}' title='{esc(SOURCE_STATUS['recipe'])}'>{esc(text)}</a>"


def source_chip(e):
    """An entry's source status, for a table row. Only a recipe is a link: the other two are not checked."""
    status = source_status(e)
    text = {"declared-source": "source declared", "unpublished": "unpublished"}.get(status)
    return (f"<span class='source {status}' title='{esc(SOURCE_STATUS[status])}'>{text}</span>" if text
            else recipe_link(e, "recipe"))


def dense_cap_text(task):
    """The dense-op cap, or the caps for 0, 1, ... ancillas."""
    cap = task["max_dense_ops"]
    return f"{cap:,}" if isinstance(cap, int) else " / ".join(f"{c:,}" for c in cap)


# The Rules page's glossary: {anchor: (term, definition as HTML)}, in reading order. The definitions explain; the rules
# themselves are the sections above it, which it links to instead of repeating.
GLOSSARY = {
    "product-formula": ("Product formula", "An approximation of e<sup>&minus;iHt</sup> by many short evolutions, each "
                        "under a few terms of H. Trotter and Suzuki formulas are the usual ones. On this gate set each "
                        "short evolution becomes Clifford gates around rotations, and each rotation a word of H, S and T "
                        "gates."),
    "clifford": ("Clifford gate", "H, S, Sdg, X, Y, Z, CNOT and CZ here. Error-correcting codes can usually run them "
                 "cheaply, so the board reports them but does not rank them."),
    "t-count": ("T-count", "The number of T and Tdg gates. Each one is expected to use up a specially prepared magic "
                "state on an error-corrected computer, which makes T gates the main cost."),
    "t-depth": ("T-depth", "How many T gates must follow one another, when those on separate qubits can run at the same "
                "time. See <a href='#counting-t-depth'>the rule and an example</a>."),
    "ancilla": ("Ancilla", "An extra qubit beyond the target's. It starts in |0&#10217; and must return to it. Ancillas "
                "can lower the T-count or the T-depth."),
    "error": ("Error, &epsilon;<sub>op</sub>", "The largest distance between the circuit's output and the exact "
              "evolution's, over all input states and up to one global phase. The target &epsilon; is the most a task "
              "allows, and the tables show &epsilon;<sub>op</sub>/&epsilon;. A value near 1 is not a fault: it means "
              "the circuit uses the error it is allowed. On a task <a href='#checked-by-a-bound'>checked by a bound</a> it "
              "is a proven upper bound on that distance."),
    "pareto-frontier": ("Pareto frontier", "The entries that no other entry beats: none is at least as good on "
                        "T-count, T-depth and ancillas and better on one. Several entries can be on it, each a different "
                        "trade-off."),
    "level": ("Level", "Valid, <a href='#record'>record</a> or <a href='#significant-record'>significant record</a>. A "
              "baseline is a reference circuit pinned by the maintainers."),
    "witness": ("Witness", "The earlier entry that a significant record is measured against."),
    "dense-op": ("Dense op", "A run of single-qubit gates on one qubit with at least one H in it. A cap on them keeps "
                 "verification fast."),
}


def term(anchor, text, rel=""):
    """`text`, as HTML, linked to its glossary entry."""
    return f"<a class=term href='{rel}rules.html#{anchor}'>{text}</a>"


# The glossary entry of each ranked axis that has one.
AXIS_TERM = {"t_count": "t-count", "t_depth": "t-depth", "ancillas": "ancilla"}


def axis_head(axis, rel=""):
    label = _axis_label(axis)
    return term(AXIS_TERM[axis], label, rel) if axis in AXIS_TERM else label


# The Rules page's T-depth example, with the reason each gate changes the counters or not.
T_DEPTH_EXAMPLE = (
    ("T", (0,), "a T gate adds 1 to its qubit"),
    ("CNOT", (0, 1), "both qubits take the larger counter, 1"),
    ("T", (1,), "this T comes after the first one, so qubit 1 reaches 2"),
    ("T", (2,), "qubit 2 has not met the others, so this T can run alongside the first"),
    ("H", (2,), "single-qubit Cliffords change nothing"),
    ("CNOT", (1, 2), "both qubits take the larger counter, 2"),
)


def t_depth_trace(gates, n_qubits):
    """The counters after each gate, by the rule on the Rules page."""
    counters, trace = [0] * n_qubits, []
    for name, qubits, *_ in gates:
        if name in ("T", "Tdg"):
            counters[qubits[0]] += 1
        elif len(qubits) == 2:
            a, b = qubits
            counters[a] = counters[b] = max(counters[a], counters[b])
        trace.append(tuple(counters))
    return trace


def t_depth_example():
    n = 3
    trace = t_depth_trace(T_DEPTH_EXAMPLE, n)

    def row(gate, cells, why):
        return (f"<tr><td data-label=Gate>{gate}</td>"
                + "".join(f"<td class=num data-label=q{q}>{c}</td>" for q, c in enumerate(cells))
                + f"<td data-label=Why>{why}</td></tr>")

    before = (0,) * n
    rows = [row("start", before, "")]
    for (name, qubits, why), after in zip(T_DEPTH_EXAMPLE, trace):
        cells = [f"<b>{b}</b>" if a != b else b for a, b in zip(before, after)]
        rows.append(row(f"<code>{name} {' '.join(map(str, qubits))}</code>", cells, why))
        before = after
    t_count = sum(name in ("T", "Tdg") for name, *_ in T_DEPTH_EXAMPLE)
    return ("<h3>Example</h3><p>Six gates on three qubits, with each qubit's counter after every gate. Bold marks a "
            "change.</p><table class=trace><thead><tr><th>Gate</th>"
            + "".join(f"<th class=num>q{q}</th>" for q in range(n)) + "<th>Why</th></tr></thead><tbody>"
            + "".join(rows) + f"</tbody></table><p>The largest final counter is {max(trace[-1])}, so the T-depth is "
            f"{max(trace[-1])}. The T-count is {t_count}.</p>")


SCHEDULING = (
    "<h3 id=scheduling>Scheduling is part of the challenge</h3><p>The ranked T-depth belongs to the gate order that was "
    "submitted. It is not a physical depth, and it need not be the smallest depth the same gates could have: the verifier "
    "does not look for a better order.</p><ul>"
    "<li>Swapping neighbouring gates on disjoint qubits never changes the T-depth. The duplicate check counts the result "
    "as the same circuit.</li>"
    "<li>Moving a gate past a commuting one that shares a qubit with it can change the T-depth. <code>CNOT 0 1</code>, "
    "<code>T 0</code>, <code>T 1</code> has T-depth 1, and <code>T 0</code>, <code>CNOT 0 1</code>, <code>T 1</code> has "
    "T-depth 2, for the same unitary. The result is a different circuit, so it can be filed, and it is ranked like any "
    "other entry.</li></ul>")


def _shell(title, path, lead, status, rel, description=None, sub=""):
    return [head(f"{title} | Synthesis Challenge" if title != "Synthesis Challenge" else title, rel=rel,
                 path=path, description=description), draft_banner(status), 
            page_hero(esc(title), lead, rel, esc(sub), path="index.html" if path == "" else path)]


def _close(rel=""):
    return "</main>" + page_footer(rel) + "</body></html>"


def family_row_figures(receipt):
    """(size, resources, error) that one row shows for a family entry: the worst member at its largest scored size.

    None for an entry that never got that far. A family receipt has no figures of its own.
    """
    scored = [s for s in receipt.get("sizes") or [] if s["scored"]]
    if not scored:
        return None
    top = max(scored, key=lambda s: s["size"])
    members = [receipt["members"][label] for label in top["members"]]
    two_qubit = {k: max(m["resources"][k] for m in members) for k in ("two_qubit_count", "two_qubit_depth")}
    return top["size"], {**two_qubit, **top["resources"]}, max((m["error"] for m in members), key=lambda err: err["achieved_error"])


def entry_about(board, e):
    """What an entry is for, for a table that mixes tasks. A family row says which size its figures are at."""
    if e["task_id"] in board["tasks"]:
        return task_title(board["tasks"][e["task_id"]]["task"])
    if e.get("family_id") in board["families"]:
        name = family_title(board["families"][e["family_id"]]["family"])
        shown = family_row_figures(e["receipt"])
        return f"{name}: figures at {shown[0]} qubits" if shown else name
    return ""


def entry_row(e, rel="", *, axes=frontier.OBJECTIVES, show_tags=False, about=""):
    """One entry as a table row, with `about` in small type under its name.

    An entry has no figure on another gate set's axes, so those cells hold a dash.
    """
    r = e["receipt"]
    res, error = r.get("resources") or {}, r.get("error")
    if shown := family_row_figures(r):
        _, res, error = shown
    env = e["envelope"]
    authors = env.get("authors") if isinstance(env.get("authors"), list) else []
    tags = _entry_tags(e)
    ratio = ""
    if error and error.get("achieved_error") is not None:
        ratio = f"{error['achieved_error'] / error['epsilon_target']:.3f}"
    badges = badge_chips(e)
    lvl_cell = level_chip(e) + (f" {badges}" if badges else "")
    tag_attr = f" data-tags='{esc(' '.join(tags))}' data-regime='{_regime(e)}'" if show_tags else ""
    tag_cell = (f"<td data-label='Method tags'><span>{''.join(f'<span class=tagpill>{esc(t)}</span>' for t in tags) or '-'}</span></td>"
                if show_tags else "")
    return (f"<tr{tag_attr}>"
            f"<td data-label=Entry><a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a> {source_chip(e)}"
            + (f"<span class=about>{esc(about)}</span>" if about else "") + "</td>"
            f"<td data-label=Level><span>{lvl_cell}</span></td>"
            + "".join(f"<td class=num data-label='{_axis_label(a)}'>{num(res.get(a, '-'))}</td>" for a in axes) +
            f"<td class=num data-label='2q gates'>{num(res.get('two_qubit_count', '-'))}</td>"
            f"<td class=num data-label='2q depth'>{num(res.get('two_qubit_depth', '-'))}</td>"
            f"<td class=num data-label='Error / target'>{ratio}</td>"
            f"{tag_cell}"
            f"<td data-label=Authors><span>{authors_compact([str(a) for a in authors])}</span></td>"
            "</tr>")


def table_head(axes=frontier.OBJECTIVES, rel="", *, show_tags=False):
    """The head of a table of entry_row rows that show `axes`."""
    return (f"<table class=board{' data-filterable' if show_tags else ''}><thead><tr><th>Entry</th><th>{term('level', 'Level', rel)}</th>"
            + "".join(f"<th class=num>{axis_head(a, rel)}</th>" for a in axes)
            + "<th class=num>2q gates</th><th class=num>2q depth</th>"
            f"<th class=num>{term('error', '&epsilon;<sub>op</sub>/&epsilon;', rel)}</th>"
            + ("<th>Method tags</th>" if show_tags else "") + "<th>Authors</th></tr></thead><tbody>")


# Each .tagfilter bar filters on one row attribute; a row shows when it matches every bar.
TAG_FILTER_SCRIPT = (
    "<script>(function(){var bars=document.querySelectorAll('.tagfilter'),"
    "tbl=document.querySelector('table[data-filterable]');if(!bars.length||!tbl)return;"
    "bars.forEach(function(bar){bar.addEventListener('click',function(ev){"
    "var b=ev.target.closest('button[data-tag]');if(!b)return;"
    "bar.querySelectorAll('button').forEach(function(x){x.classList.toggle('active',x===b);});"
    "tbl.querySelectorAll('tbody tr').forEach(function(tr){"
    "tr.hidden=!Array.prototype.every.call(bars,function(f){"
    "var want=f.querySelector('button.active').getAttribute('data-tag');"
    "return !want||(tr.getAttribute(f.getAttribute('data-attr'))||'').split(' ').indexOf(want)!==-1;});"
    "});});});})();</script>"
)

REGIMES = {
    "general": "declared by the submitter: at most the number of steps and one shared rotation precision were "
               "tuned on this task",
    "instance_specific": "declared by the submitter: more than the number of steps and one shared rotation precision "
                         "was chosen using this task's own unitary or error",
    "baseline": "a pinned baseline, which declares no regime",
}


def _regime(e):
    """"baseline" for a pinned baseline, else the declared training_regime, or an empty string if it is not known."""
    if e["baseline"]:
        return "baseline"
    r = e["envelope"].get("training_regime")
    return r if r in ("general", "instance_specific") else ""


def _filter_bar(attr, label, options):
    btns = "".join(f"<button type=button data-tag='{esc(v)}' title='{esc(tip)}'>{esc(v)}</button>" for v, tip in options)
    return (f"<div class=tagfilter data-attr='{attr}' aria-label='Filter entries by {label}'><span>Filter by {label}:"
            f"</span><button type=button class=active data-tag=''>All</button>{btns}</div>")


def dataset_markup(board):
    """schema.org Dataset markup for the board: what it is, its licence and its exports."""
    formats = (("leaderboard.json", "application/json"), ("leaderboard.csv", "text/csv"),
               ("ledger.json", "application/json"), ("stats.json", "application/json"))
    data = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": SITE_NAME,
        "description": "A verified leaderboard of fault-tolerant Clifford+T circuits for Hamiltonian evolution, "
                       "ranked per task on T-count, T-depth and ancillas.",
        "url": SITE_URL + "/",
        "version": board["suite"]["version"],
        "license": "https://www.apache.org/licenses/LICENSE-2.0",
        "isAccessibleForFree": True,
        "creator": {"@type": "Organization", "name": "Unitary Foundation", "url": "https://unitary.foundation"},
        "keywords": ["fault-tolerant quantum computing", "Clifford+T synthesis", "Hamiltonian simulation"],
        "distribution": [{"@type": "DataDownload", "encodingFormat": mime, "contentUrl": f"{SITE_URL}/{name}"}
                         for name, mime in formats],
    }
    return f"<script type='application/ld+json'>{json_for_html(data)}</script>"


PARTICIPATE = (
    ("Write a circuit.", "Pick a task below and build a Clifford+T circuit for it, with your own compiler or by hand. The "
     "command-line tool turns a gate list or an OpenQASM file into an entry.", "2-write-circuittxt"),
    ("Check it locally.", "The verifier on your machine is the one the board uses. It reports the error, the T-count, the "
     "T-depth and the ancillas.", "4-check-it-locally"),
    ("Open a pull request.", "Add one directory, <code>submissions/&lt;id&gt;/</code>, and nothing else. When the checks "
     "pass and it merges, the board ranks it.", "5-open-the-pull-request"),
)


# The home page's headline (issue 246): one task, and one figure from outside the challenge to measure it by. The
# paper's figures are constants, with their source; the board's side is read from its entries at build time, so a new
# entry or baseline moves it.
HEADLINE_TASK = "lattice-evolution.heisenberg-ring-100q-t100-eps1e-3"
HEADLINE_REF = "childs2018toward"  # in refs.bib: Childs, Maslov, Nam, Ross and Su, arXiv:1711.10980
# T-counts at n = 100 in the LaTeX source of arXiv:1711.10980 (postoptimcounts.tex, files dated 30 November 2017):
# Clifford+T after their optimiser, averaged over random fields.
CHILDS_EMPIRICAL_BEST = 970_090_617  # \postoptimctnormaltbestfitavg: the better of 4th and 6th order, empirical error
CHILDS_EMPIRICAL_FOURTH = 1_352_640_988  # \postoptimctnormaltfrthfitavg: 4th order, empirical error
CHILDS_PROVEN_FOURTH = 1_010_829_937_718  # \postoptimctnormaltfrthcomavg: 4th order, their proven commutator bound


def _margin(best, target):
    """How a certified count stands against a published one: "3.57 times that figure", "12.5% above it", "4.2% below it"."""
    r = Fraction(best, target)
    if r == 1:
        return "exactly that figure"
    if r >= 2:
        return f"{float(r):.2f} times that figure"
    pct = abs(float(r) - 1) * 100
    return f"{f'{pct:.1f}' if pct >= 1 else f'{pct:.2g}'}% {'above' if r > 1 else 'below'} it"


def headline(board, rel=""):
    """One line for the top of the home page: the headline task, the paper's figure and the best entry's margin to it.

    Empty when the board has no headline task. The best entry is the lowest T-count among the task's passed entries,
    baselines included, as on its page.
    """
    tb = board["tasks"].get(HEADLINE_TASK)
    if tb is None:
        return ""
    paper = f"<a href='{rel}references.html#{HEADLINE_REF}'>Childs et al.</a> (arXiv:1711.10980)"
    text = (f"<b>The question to beat:</b> can a certified circuit for the <a href='{task_href(HEADLINE_TASK, rel)}'>"
            f"{esc(task_title(tb['task']))}</a> take fewer T gates than {paper} could only estimate? Their best product "
            f"formula needs about {num(CHILDS_EMPIRICAL_BEST)} T by an empirical error estimate, and their fourth-order "
            f"one {num(CHILDS_EMPIRICAL_FOURTH)}. ")
    passed = [e for e in tb["baselines"] + tb["submissions"] if e["receipt"].get("passed")]
    times = [e["merged_at"] for e in board["entries"].values() if e.get("merged_at")]
    when = f", as of {esc(max(times)[:10])}" if times else ""
    t = None
    if passed:  # a tie goes to a baseline, which an entry that only ties it did not beat
        e = min(passed, key=lambda e: (e["receipt"]["resources"]["t_count"], not e["baseline"], e["id"]))
        t = e["receipt"]["resources"]["t_count"]
        text += (f"The best entry here, <a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a>, is certified at "
                 f"{num(t)} T, {_margin(t, CHILDS_EMPIRICAL_BEST)}{when}. ")
    else:
        text += f"No entry has passed yet{when}. "
    text += ("Their estimate is not certified, and it averages over random fields where this task pins one: the board "
             "proves a worst-case error bound for that one instance. "
             f"Their proven count, {num(CHILDS_PROVEN_FOURTH)} T, is ")
    text += (f"{round(CHILDS_PROVEN_FOURTH / t):,} times the best entry" if t else "a weaker target")
    return f"<p class=note id=headline>{text}, mostly because the bound here is tighter.</p>"


def participate_block():
    """What a good entry achieves, then three steps for a newcomer, each linking to its part of SUBMIT.md."""
    items = "".join(f"<li><b>{t}</b> {d} <a href='{REPO}/SUBMIT.md#{a}' aria-label='How to: {t}'>How</a></li>"
                    for t, d, a in PARTICIPATE)
    return ("<p class=goal>A good entry runs the same simulation of a molecule or a material as the others, just as "
            "accurately, with fewer T gates: the operations expected to take most of the time and hardware on an "
            "error-corrected quantum computer. New to the subject? <a href='background.html'>The background</a> explains "
            "the problem and its terms in five minutes.</p>"
            f"<section class=participate><h2>Participate</h2><ol class=steps>{items}</ol>"
            "<p>Questions: <a href='faq.html'>FAQ</a> &middot; <a href='rules.html'>rules</a> &middot; "
            "<a href='rules.html#glossary'>glossary</a>.</p></section>")


def home_page(board):
    suite = board["suite"]
    status = suite.get("status")
    P = _shell("Synthesis Challenge", "", "Cheaper fault-tolerant circuits for Hamiltonian evolution. Every entry is "
               "a Clifford+T circuit, checked by a static verifier to &epsilon; = 10<sup>&minus;3</sup> and ranked on "
               "its task's Pareto frontier of T-count, T-depth and ancillas.", status, "")
    P.append("<main class=wrap id=main tabindex=-1>")
    P.append(headline(board))
    P.append(dataset_markup(board))
    P.append(participate_block())
    for track, desc in suite["tracks"].items():
        P.append(f"<h2>{esc(track)}</h2><p>{prose(desc)}</p><div class=taskgrid>")
        for tid, tb in board["tasks"].items():
            if tb["meta"]["track"] != track:
                continue
            task = tb["task"]
            n_sig = sum(1 for e in tb["submissions"] if e["level"] == "significant_record")
            role = "smoke test, not ranked" if task["role"] != "scored" else "scored"
            P.append("<div class=taskcard>" + site_pictures.thumbnail(task) +
                     f"<h3><a href='{task_href(tid)}'>{esc(task_title(task))}</a></h3>"
                     f"<p class=taskid><code>{esc(tid)}</code></p>"
                     f"<p>{problem_lead([task]) or prose(task['description'])}</p>"
                     "<dl class=facts>"
                     f"<dt>Role</dt><dd>{role}</dd>"
                     f"<dt>t</dt><dd>{esc(task['t'])}</dd>"
                     + "".join(f"<dt>Best {frontier.AXIS_NAME[a]}</dt><dd>{num(best(tb, a))}</dd>"
                               for a in _task_axes(task)[:2]) +
                     f"<dt>Entries</dt><dd>{len(tb['submissions'])} submitted, {count(len(tb['baselines']), 'baseline', 'baselines')}</dd>"
                     f"<dt>Significant records</dt><dd>{n_sig}</dd>"
                     "</dl></div>")
        for fid, fb in board["families"].items():
            if fb["family"]["track"] != track:
                continue
            fam, sizes = fb["family"], {m["size"]: m["scored"] for m in fb["family"]["members"]}
            of = lambda want: ", ".join(str(n) for n in sorted(sizes) if sizes[n] is want)  # noqa: E731
            P.append("<div class=taskcard>" + site_pictures.family_thumbnail(fam) +
                     f"<h3><a href='{family_href(fid)}'>{esc(family_title(fam))}</a></h3>"
                     f"<p class=taskid><code>{esc(fid)}</code></p>"
                     f"<p>{problem_lead([m['task'] for m in fam['members']], family=True) or prose(fam['description'])}</p>"
                     "<dl class=facts>"
                     f"<dt>Role</dt><dd>family{', draft: takes no entries yet' if fam['status'] == 'draft' else ''}</dd>"
                     f"<dt>Scored sizes</dt><dd>{of(True)} qubits</dd>"
                     + (f"<dt>Shown only</dt><dd>{of(False)} qubits</dd>" if of(False) else "")
                     + f"<dt>Entries</dt><dd>{len(fb['submissions'])} submitted, {count(len(fb['baselines']), 'baseline', 'baselines')}</dd>"
                     "</dl></div>")
        P.append("</div>")
    P.append(progress_table(board))
    recent = [board["entries"][s] for s in reversed(board["merged_order"])][:8]
    P.append("<h2>Recently added</h2>")
    if recent:
        P.append(table_head() + "".join(entry_row(e, about=entry_about(board, e)) for e in recent) + "</tbody></table>")
    else:
        P.append(f"<p>No submissions yet. The baselines are on each task's page; see "
                 f"<a href='{REPO}/SUBMIT.md'>how to submit</a>.</p>")
    P.append(_close())
    return "\n".join(P)


def _merge_date(e):
    """The day an entry merged, in a <time> element, or its place in merge order where the build has no merge times."""
    if e.get("merged_at"):
        return f"<time datetime='{esc(e['merged_at'])}'>{esc(e['merged_at'][:10])}</time>"
    return f"merge {e['merge_index'] + 1}"


def progress_table(board, rel=""):
    """For each scored task and open family: the best baseline, the best entry and the reduction on the default axis,
    and when the best entry merged. A family's figures are at its largest scored size, as on its page."""
    rows = []
    boards = [(tb, _task_axes(tb["task"])[0], None, task_title(tb["task"]), task_href(tid, rel))
              for tid, tb in board["tasks"].items() if tb["task"]["role"] == "scored"]
    boards += [(fb, _family_axes(fb["family"])[0], max(m["size"] for m in fb["family"]["members"] if m["scored"]),
                family_title(fb["family"]), family_href(fid, rel))
               for fid, fb in board["families"].items() if fb["family"]["status"] != "draft"]
    for b, axis, size, title, href in boards:
        def value(e):
            if size is None:
                return e["receipt"]["resources"][axis]
            return next(s["resources"][axis] for s in e["receipt"]["sizes"] if s["size"] == size)

        bases = [e for e in b["baselines"] if e["receipt"].get("passed")]
        subs = [e for e in b["submissions"] if e["receipt"].get("passed")]
        base = min(bases, key=value, default=None)
        # `subs` is in merge order and min keeps the first of equals, so `top` is the entry that set the figure shown,
        # on this axis and at this size, and its merge is the row's last change.
        top = min(subs, key=value, default=None)
        cut = "-"
        if base and top:
            low, high = value(top), value(base)
            cut = f"{(high - low) / high * 100:.1f}%" if low < high else "none"
        rows.append(f"<tr><td data-label='Task or family'><a href='{href}'>{esc(title)}</a></td>"
                    f"<td data-label=Axis>{esc(_axis_label(axis))}{f' at {size} qubits' if size else ''}</td>"
                    f"<td class=num data-label='Best baseline'>{num(value(base)) if base else '-'}</td>"
                    f"<td class=num data-label='Best entry'>"
                    + (f"<a href='{entry_href(top['id'], rel)}'>{num(value(top))}</a>" if top else "-") + "</td>"
                    f"<td class=num data-label=Reduction>{cut}</td>"
                    f"<td data-label='Last change'>{_merge_date(top) if top else '-'}</td></tr>")
    if not rows:
        return ""
    return ("<h2 id=progress>Progress against the baselines</h2><p>For each task and family, the best baseline and the "
            "best submitted entry on its first ranked axis, and how far the entry is below the baseline. Last change is "
            "when the best entry merged: the first to reach that figure, on that axis and, for a family, at that size. "
            "A family's figures are at its largest scored size.</p><table class=board><thead><tr><th>Task or family</th>"
            "<th>Axis</th><th class=num>Best baseline</th><th class=num>Best entry</th><th class=num>Reduction</th>"
            "<th>Last change</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def reference_comparison(tb, axes, rel=""):
    """One sentence that sets the frontier beside the baselines and the entries declared `general`, or nothing.

    A sentence and not a second frontier: the regime is self-reported, and a table of levels would read as a ranking.
    """
    cheapest = cheapest_reference(tb, axes)
    ents = {e["id"]: e for e in tb["baselines"] + tb["submissions"]}
    if not cheapest or all(ents[s]["baseline"] or _regime(ents[s]) == "general" for s in tb["frontier"]):
        return ""
    parts = []
    for axis, e in cheapest.items():
        value, lead = e["receipt"]["resources"][axis], best(tb, axis)
        gap = ("the frontier's lowest too" if value == lead else
               f"{value / lead:.1f} times the frontier's {num(lead)}" if lead else f"against the frontier's {num(lead)}")
        kind = "a baseline" if e["baseline"] else "self-reported"
        parts.append(f"the lowest {frontier.AXIS_NAME[axis]} is {num(value)}, {gap} "
                     f"(<a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a>, {kind})")
    return ("<p class=reference><b>For comparison, not ranked:</b> among the baselines and the entries that declare "
            f"themselves <code>general</code>, {', and '.join(parts)}. Nobody checks the declared regime, and some older "
            "entries say <code>instance_specific</code> where today's rule would say <code>general</code>, so a cheaper "
            "general method may already be listed below.</p>")


def ancilla_budgets(tb, ents, axes, rel=""):
    """The frontier under each ancilla budget (ancillas <= k), shown only where it is not the task's own frontier.

    Consecutive budgets with one frontier are shown once, under the largest of them.
    """
    groups = []  # [smallest budget, largest budget, ids]
    for k, ids in sorted(tb["cells"].items()):
        if groups and groups[-1][2] == ids:
            groups[-1][1] = k
        else:
            groups.append([k, k, ids])
    if not groups or groups[-1][1] == 0:
        return ""  # the task allows no ancillas, so there is one budget
    P = ["<h2>By ancilla budget</h2>"]
    for lo, hi, ids in groups:
        if ids == tb["frontier"]:
            P.append(f"<p>Every budget, from no ancillas to {hi}, has the frontier above.</p>" if len(groups) == 1 else
                     f"<p>With {lo}{'' if lo == hi else ' or more'} allowed, it is the task's full <a href='#frontier'>Pareto "
                     "frontier</a>.</p>")
        else:
            P.append(f"<h3>{f'At most {count(hi, 'ancilla', 'ancillas')}' if hi else 'No ancillas'}</h3>"
                     + table_head(axes, rel) + "".join(entry_row(ents[s], rel, axes=axes) for s in ids) + "</tbody></table>")
    return "".join(P)


def chart_box(svg):
    """A chart that scrolls sideways on a narrow screen, where shrinking it would make its text too small to read."""
    return f"<div class=chartbox tabindex=0 role=region aria-label='Chart, scrolls sideways on a narrow screen'>{svg}</div>"


KIND_NAMES = {"instance_specific": "tuned on this task", "general": "general method", "baseline": "baseline",
              "": "no regime declared"}


def cost_scatter(ents, on_frontier, axes, rel=""):
    """Every valid entry on the task's two cost axes, or nothing where there are fewer than two to compare."""
    points = [{"id": e["id"], "href": entry_href(e["id"], rel), "kind": _regime(e), "x": e["receipt"]["resources"][axes[0]],
               "y": e["receipt"]["resources"][axes[1]], "ancillas": e["receipt"]["resources"]["ancillas"],
               "frontier": e["id"] in on_frontier} for e in ents if e["receipt"].get("passed")]
    if len(points) < 2:
        return ""
    present = [k for k in KIND_NAMES if any(p["kind"] == k for p in points)]
    key = "".join(f"<li><svg viewBox='-8 -8 16 16' aria-hidden=true><path d='{KINDS[k][1]}' fill='{KINDS[k][0]}' /></svg>"
                  f"{KIND_NAMES[k]}</li>" for k in present)
    declared = " Whether a method is general or tuned is self-reported." if {"general", "instance_specific"} & set(present) else ""
    x, y = _axis_label(axes[0]), _axis_label(axes[1])
    return (f"<h2>{y} against {x}</h2><p>Cheaper is down and to the left. The outlined, named entries are on the Pareto "
            f"frontier, which also counts ancillas.{declared} Each point links to its entry. Points can "
            f"overlap: the table of <a href='#entries'>all entries</a> lists every one.</p>"
            f"<ul class=chartkey>{key}</ul>" + chart_box(scatter_svg(points, x, y)))


def _epoch(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def board_as_of(board):
    """The latest merged_at on the board, as seconds since the epoch, or None where the build has no merge times."""
    times = [e["merged_at"] for e in board["entries"].values() if e.get("merged_at")]
    return _epoch(max(times)) if times else None


def progress(board, b, axes, sizes=None):
    """The best value of each ranked axis so far, one chart per axis, against when each entry merged.

    `b` is a task's or a family's lists. For a family, `sizes` are its scored sizes, and each chart has one series per
    size, on the family's own figures there. Without merge times (a build outside a full git checkout) the charts
    follow merge order instead.
    """
    what = "family" if sizes else "task"
    head = "<h2 id=progress>Progress over time</h2>"
    subs = [e for e in b["submissions"] if e["receipt"].get("passed")]
    if not subs:
        return head + "<p>No merged submissions yet: the baselines set the bar.</p>"
    bases = [e for e in b["baselines"] if e["receipt"].get("passed")]
    end = board_as_of(board)
    timed = end is not None and all(e.get("merged_at") for e in subs)
    if timed:
        xs = [_epoch(e["merged_at"]) for e in subs]
        start = xs[0] - max((end - xs[0]) * 0.04, 3600)
    else:
        xs, start, end = list(range(1, len(subs) + 1)), 0 if bases else 1, len(subs)

    def figure(e, axis, size):
        if size is None:
            return e["receipt"]["resources"][axis]
        return next(s["resources"][axis] for s in e["receipt"]["sizes"] if s["size"] == size)

    line = "<svg viewBox='-8 -8 16 16' aria-hidden=true class=chart><path class=run d='M-8,0H8' /></svg>"
    dot = "<svg viewBox='-8 -8 16 16' aria-hidden=true class=chart><circle class='{}' r=5 /></svg>"
    P = [head, "<p>" + ("Each line is the lowest value so far at one scored size, on the family's own figures there: the "
                        "worst of that size's members. The sizes differ in line style and point shape, since colours "
                        "stand for entries in the charts above. " if sizes else "The line is the lowest value so far. ")
         + f"It starts at {'the best baseline' if bases else 'the first entry'} and runs on to "
         + ("the latest merge on the board" if timed else "the latest entry") + ", so a flat stretch shows how long a "
         "record has stood. Each point is an entry, at its own value" + (" and merge time (UTC)" if timed else "")
         + ". A point's tooltip names its entry.</p>"]
    for axis in axes:
        name = frontier.AXIS_NAME[axis]
        series = []
        for i, size in enumerate(sizes or [None]):
            dash, shape = ("", "circle") if size is None else SIZE_STYLES[i % len(SIZE_STYLES)]
            base = min((figure(e, axis, size) for e in bases), default=None)
            series.append({"name": f"{size} qubits" if size else name, "dash": dash, "shape": shape, "base": base,
                           "points": [(x, figure(e, axis, size), e["id"], e.get("level") == "significant_record")
                                      for x, e in zip(xs, subs)]})
        key = []
        for s in series:
            now = min([s["base"]] * (s["base"] is not None) + [v for _, v, _, _ in s["points"]])
            sample = line if not sizes else (
                "<svg viewBox='-13 -8 26 16' aria-hidden=true class=chart style='width:26px'><path class=run d='M-13,0H13'"
                + (f" stroke-dasharray='{s['dash']}'" if s["dash"] else "") + " />" + marker(s["shape"], 0, 0, "pt") + "</svg>")
            key.append(sample + (f"{s['name']}: " if sizes else "") + f"best so far, now {num(now)}"
                       + (f"; best baseline, {num(s['base'])}" if sizes and s["base"] is not None else ""))
        if not sizes and series[0]["base"] is not None:
            key.append("<svg viewBox='-8 -8 16 16' aria-hidden=true class=chart><path class=ref d='M-8,0H8' /></svg>"
                       f"best baseline, {num(series[0]['base'])}")
        if any(e["level"] == "significant_record" for e in subs):
            key.append(dot.format("pt sig") + "significant record when it merged")
        if any(e["level"] != "significant_record" for e in subs):
            key.append(dot.format("pt") + "other entry" + (", in its size's shape" if sizes else ""))
        P.append(f"<h3>{'Fewest ancillas' if axis == 'ancillas' else f'Best {name}'} so far</h3><ul class=chartkey>" + "".join(f"<li>{k}</li>" for k in key) + "</ul>"
                 + chart_box(progress_svg(series, name, start=start, end=end, timed=timed, what=what)))
    return "".join(P)


def _pauli_rule_fact(task):
    problem = site_problems.PROBLEMS.get(task.get("model", ""))
    return f"<dt>In Pauli strings</dt><dd>{problem.pauli_rule}</dd>" if problem and problem.pauli_rule else ""


def _source_fact(task, rel):
    source = site_problems.source_note(task, rel)
    return f"<dt>Source</dt><dd>{source}</dd>" if source else ""


def problem_lead(tasks, family=False):
    """The plain sentence of site_problems, as HTML, or None for a model that has none."""
    text = site_problems.lead(tasks, family)
    return text and esc(text)


def best_so_far(tb, axes, rel="", size=None):
    """The lowest T-count and T-depth, overall and among general methods and baselines. At one `size` for a family."""
    def figures(e):
        return e["receipt"]["resources"] if size is None else next(
            s["resources"] for s in e["receipt"]["sizes"] if s["size"] == size)

    passed = [e for e in tb["baselines"] + tb["submissions"] if e["receipt"].get("passed")]
    general = [e for e in passed if e["baseline"] or _regime(e) == "general"]

    def lowest(pool):
        out = []
        for axis in axes[:2]:
            e = min(pool, key=lambda e: figures(e)[axis])
            out.append(f"{frontier.AXIS_NAME[axis]} <a href='{entry_href(e['id'], rel)}'>{num(figures(e)[axis])}</a>")
        return " and ".join(out)

    if not passed:
        return ""
    text = (f"At {size} qubits: " if size else "") + lowest(passed) + "."
    if general and lowest(general) != lowest(passed):
        text += (f" Among baselines and methods that say they were not tuned to this {'family' if size else 'task'}: "
                 f"{lowest(general)}.")
    return text


def related_boards(board, own, rel=""):
    """The other tasks and families on the same kind of model, and what sets each apart. Empty if there are none."""
    kind = lambda model: model.split("_")[0]  # noqa: E731
    listed = {tid: ([tb["task"]], task_title(tb["task"]), task_href(tid, rel)) for tid, tb in board["tasks"].items()}
    listed |= {fid: ([m["task"] for m in fb["family"]["members"]], family_title(fb["family"]), family_href(fid, rel))
               for fid, fb in board["families"].items()}
    if kind(listed[own][0][0].get("model", "")) not in ("heisenberg", "hubbard"):
        return ""

    def per_size(tasks):
        counts = {n: sum(t["system_qubits"] == n for t in tasks) for n in {t["system_qubits"] for t in tasks}}
        k = set(counts.values())
        return f"{k.pop()} circuits per size" if len(k) == 1 and max(counts.values()) > 1 else "one circuit per size"

    def traits(tasks):
        t = tasks[0]
        out = [f"t = {t['t']}", "controlled" if t["controlled"] else "", "a ring" if t.get("model", "") == "hubbard_2x2_jw" else "",
               "mixtures admitted" if t.get("mixtures") else "",
               "checked by a bound" if t.get("check") == "bound" else
               count(t["max_ancillas"], "ancilla", "ancillas") if t["max_ancillas"] else "no ancillas",
               per_size(tasks) if len(tasks) > 1 else ""]
        return ", ".join(x for x in out if x)

    mine = listed[own][0]
    out = [f"<a href='{href}'>{esc(title)}</a> ({traits(tasks)})" for i, (tasks, title, href) in listed.items()
           if i != own and kind(tasks[0].get("model", "")) == kind(mine[0].get("model", ""))]
    text = "; ".join(out) + f". This one: {traits(mine)}."
    # The same H can appear twice, as the 1x4 chain and as a family's member: say so, since the figures still differ.
    variants = {own, mine[0].get("mixed_variant_of")} | {i for i, (tasks, _, _) in listed.items()
                                                          if tasks[0].get("mixed_variant_of") == own}
    caps = lambda t: (t["max_ancillas"], t.get("max_gates"), t.get("max_dense_ops"))  # noqa: E731
    for i, (tasks, title, _) in listed.items():
        if i in variants:  # a mixed-unitary variant has the same H by design: the notice on its page says so
            continue
        pairs = [(a, b) for a in mine for b in tasks if i != own and sorted(a["terms"]) == sorted(b["terms"])]
        if pairs:
            sizes = sorted({a["system_qubits"] for a, _ in pairs})
            at = site_problems._and([str(n) for n in sizes])
            # Where a size has several members and only some have this H, say how many.
            mine_all = len({id(a) for a, _ in pairs}) == sum(a["system_qubits"] in sizes for a in mine)
            theirs_all = len({id(b) for _, b in pairs}) == sum(b["system_qubits"] in sizes for b in tasks)
            k = len({id(a) for a, _ in pairs})
            which = f"H at {at} qubits" if mine_all else f"H of {'one' if k == 1 else k} of the members here, at {at} qubits,"
            where = f"\u201c{esc(title)}\u201d" if theirs_all else \
                f"{'a member' if len(pairs) == 1 else 'members'} of \u201c{esc(title)}\u201d"
            differ = [what for what, same in (("the time", lambda a, b: a["t"] == b["t"]),
                                              ("the control", lambda a, b: a["controlled"] == b["controlled"]),
                                              ("the caps", lambda a, b: caps(a) == caps(b))) if not all(same(a, b) for a, b in pairs)]
            text += (f" {which} is the same as in {where}"
                     + (f"; only {site_problems._and(differ)} differ" if differ else "") + ".")
    return text + " Figures do not compare across them."


def lower_is_better(axes):
    names = [frontier.AXIS_NAME[a] for a in axes]
    return f"Lower is better on {', '.join(names[:-1])} and {names[-1]}."


def task_page(board, tid):
    tb = board["tasks"][tid]
    task = tb["task"]
    suite = board["suite"]
    status = suite.get("status")
    rel = "../"
    axes = _task_axes(task)
    all_entries = tb["baselines"] + list(reversed(tb["submissions"]))
    ents = {e["id"]: e for e in all_entries}
    P = _shell(task_title(task), f"tasks/{tid}.html", problem_lead([task]) or prose(task["description"]), status, rel, sub=tid)
    P.append("<main class=wrap id=main tabindex=-1>")
    if task.get("mixtures"):
        parent = task["mixed_variant_of"]
        P.append(f"<p class=note><b>Mixed-unitary task.</b> This is <a href='{task_href(parent, rel)}'>{esc(parent)}</a> "
                 "with mixtures admitted: a run or a term may hold several Clifford+T words, one drawn afresh on every "
                 "use. Every error here is for the <b>averaged channel</b> over those draws, within &epsilon; in half the "
                 "diamond norm; one fixed draw has no guarantee. The T-count and T-depth are the most any draw can "
                 "have. Its frontier is its own and does not compare with the unitary task's. "
                 f"<a href='../rules.html#mixed-unitary'>How it is checked</a>.</p>")
    if task["role"] != "scored":
        P.append(f"<p><b>Start here.</b> This is the smoke test: small, quick to check and good for trying the whole loop, from "
                 f"a first circuit to a dry run of an entry. <a href='{REPO}/starter/README.md'>The starter guide</a> walks "
                 "through it.</p>")
    worked = cheapest_reference({"baselines": tb["baselines"], "submissions": []}, axes)
    P.append(site_problems.block([task], max_total_qubits=suite["max_total_qubits"], best=best_so_far(tb, axes, rel),
                                 related=related_boards(board, tid, rel),
                                 worked_entry=worked[axes[0]]["id"] if worked else None, rel=rel,
                                 picture=site_pictures.figure(task),
                                 purpose=site_purpose.rows([task], families=_family_titles(board), rel=rel)))
    energy = site_problems.lowest_energy(task)
    P.append("<details class=more><summary>Qubit order, scenario, every Pauli term and the task file</summary><dl class=facts>"
             + f"<dt>Qubit order</dt><dd>{site_problems.qubit_order(task)}</dd>" + _pauli_rule_fact(task)
             + f"<dt>In the suite's words</dt><dd>{prose(task['description'])}</dd>"
             + f"<dt>Scenario</dt><dd>{prose(task.get('scenario') or 'none stated')}</dd>"
             + _source_fact(task, rel)
             + (f"<dt>Lowest energy</dt><dd>{energy}</dd>" if energy else "")
             + f"<dt>Track</dt><dd>{esc(task['track'])}</dd>"
             + f"<dt>Task file</dt><dd><a href='{REPO}/suite/tasks/{esc(tid)}.json'>suite/tasks/{esc(tid)}.json</a>, which is "
             "binding</dd></dl>" + site_problems.term_list(task) + "</details></section>")
    P.append(f"<h2 id=frontier>{term('pareto-frontier', 'Pareto frontier', rel)}</h2><p>{lower_is_better(axes)} No listed entry is at least as good on all of "
             f"{frontier.AXIS_NAME[axes[0]]}, {frontier.AXIS_NAME[axes[1]]} and ancillas and better on one. Ties are co-records.</p>")
    P.append(table_head(axes, rel) + "".join(entry_row(ents[s], rel, axes=axes) for s in tb["frontier"]) + "</tbody></table>")
    if task["role"] == "scored":
        P.append(reference_comparison(tb, axes, rel))
    P.append(cost_scatter(all_entries, tb["frontier"], axes, rel))
    P.append(ancilla_budgets(tb, ents, axes, rel))
    P.append(progress(board, tb, axes))
    vocab = suite.get("method_tags") or {}
    present_tags = sorted({t for e in all_entries for t in _entry_tags(e) if t in vocab})
    P.append("<h2 id=entries>All entries</h2>")
    if present_tags:
        P.append(_filter_bar("data-tags", "method tag", [(t, vocab[t]) for t in present_tags]))
    present_regimes = [r for r in REGIMES if any(_regime(e) == r for e in all_entries)]
    if present_regimes == ["baseline"]:
        present_regimes = []  # nothing to tell apart
    if present_regimes:
        P.append(_filter_bar("data-regime", "self-reported regime", [(r, REGIMES[r]) for r in present_regimes]))
    P.append(table_head(axes, rel, show_tags=True) + "".join(entry_row(e, rel, axes=axes, show_tags=True) for e in all_entries) + "</tbody></table>")
    if present_tags or present_regimes:
        P.append(TAG_FILTER_SCRIPT)
    P.append(_close(rel))
    return "\n".join(P)


def _advances_at(sig):
    return "; ".join(f"{frontier.AXIS_NAME.get(axis, axis)} at {', '.join(map(str, sizes))} qubits" for axis, sizes in sig["advances_at"].items())


def _advances_by(sig):
    """The axes an entry advanced, as HTML: a name such as T-count does not break at its hyphen."""
    return ", ".join(f"<span class=nobr>{esc(frontier.AXIS_NAME.get(axis, axis))}</span>"
                     for axis in sig.get("advances_by") or [])


def _axis_label(axis):
    name = frontier.AXIS_NAME[axis]
    return name[0].upper() + name[1:]


def _task_axes(task):
    return frontier.AXES[task.get("gate_set", "clifford+t")]


def _family_axes(family):
    return _task_axes(family["members"][0]["task"])


# {family id: (member, fieldnote)} where every public compiler that was run went over the gate cap at `member`. The
# fieldnote has the figures. They come from circuits that were never filed, so the page does not repeat them.
COMPILERS_OVER_CAP = {
    "lattice-evolution.hubbard-chain-t0.97-eps1e-3": ("10q", "2026-12-24-first-wave-size-families"),
}


def compiler_reference(family, rel=""):
    """Why a family has no public-compiler entry to compare with, or an empty string."""
    if family["id"] not in COMPILERS_OVER_CAP:
        return ""
    label, slug = COMPILERS_OVER_CAP[family["id"]]
    member = next(m for m in family["members"] if m["label"] == label)
    return (f"<h3 id=public-compilers>Public compilers</h3><p>Qiskit 2.6.3, TKET (pytket 2.18.6) and PyZX 0.10.9 were run on "
            f"this family with their default settings, on second-order Suzuki steps. None of the three could be filed: each "
            f"goes over the cap of {member['task']['max_gates']:,} gates at the {member['size']}-qubit member, and an entry "
            "needs a circuit within the caps for every member. An open family's caps never change.</p>"
            "<p>The runs are not entries, so the verifier has not checked them. Their figures are in "
            f"<a href='{rel}fieldnotes.html#{slug}'>fieldnotes/{slug}.md</a>. Fourth-order steps were not tried with these "
            "compilers. They need fewer steps, so they may fit.</p>")


def family_page(board, fid):
    """A family: its members, cost against size on each ranked axis, and every entry's figures at every size."""
    fb = board["families"][fid]
    family = fb["family"]
    rel = "../"
    axes = _family_axes(family)
    scored = {m["size"]: m["scored"] for m in family["members"]}
    sizes = sorted(scored)
    P = _shell(family_title(family), f"families/{fid}.html",
               problem_lead([m["task"] for m in family["members"]], family=True) or prose(family["description"]),
               board["suite"].get("status"), rel,
               sub=fid)
    P.append("<main class=wrap id=main tabindex=-1>")
    if family["status"] == "draft":
        P.append("<p><b>Draft family:</b> its members and caps can still change, and it takes no entries yet. Only the "
                 "baselines are listed.</p>")
    tasks = [m["task"] for m in family["members"]]
    P.append(site_problems.block(tasks, family=family, max_total_qubits=board["suite"]["max_total_qubits"],
                                 best=best_so_far(fb, axes, rel, size=max(n for n in sizes if scored[n])),
                                 related=related_boards(board, fid, rel), rel=rel,
                                 picture=site_pictures.family_figure(family),
                                 purpose=site_purpose.rows(tasks, family=family, families=_family_titles(board), rel=rel)))
    P.append("<details class=more><summary>Qubit order, scenario and source</summary><dl class=facts>"
             f"<dt>Qubit order</dt><dd>{site_problems.qubit_order(tasks[0])}</dd>{_pauli_rule_fact(tasks[0])}"
             f"<dt>In the suite's words</dt><dd>{prose(family['description'])}</dd>"
             + (f"<dt>Of each member</dt><dd>{prose(family['member_description'])}</dd>" if family.get("member_description") else "")
             + (f"<dt>Scenario</dt><dd>{prose(family['scenario'])}</dd>" if family.get("scenario") else "")
             + _source_fact(tasks[0], rel)
             + f"<dt>Track</dt><dd>{esc(family['track'])}</dd></dl></details>")
    several = [n for n in sizes if sum(m["size"] == n for m in family["members"]) > 1]
    couplings = sorted({m["U"] for m in family["members"] if "U" in m})
    where = "At every size" if several == sizes else f"At {' and '.join(map(str, several))} qubits"
    P.append("<h3>Members</h3><p>"
             + ("" if not several else
                f"{where} the members differ in their coupling, U = {site_problems._and([f'{u:g}' for u in couplings])}, and "
                "an entry's figure is that of its worst one: a gain at one coupling alone does not count. " if couplings else
                f"{where} the members differ in their random field, and an entry's figure "
                "is that of its worst one: a gain on one lucky field does not count. ")
             + "Members that are not scored must pass too, but their figures never count.</p>")
    P.append("<table class=board><thead><tr><th>Member</th><th class=num>Qubits</th><th>Scored</th>"
             "<th class=num>Pauli terms</th><th class=num>Ancilla cap</th><th class=num>Dense-op cap</th><th>Task file</th></tr></thead><tbody>"
             + "".join(f"<tr><td data-label=Member>{esc(m['label'])}</td><td class=num data-label=Qubits>{m['size']}</td>"
                       f"<td data-label=Scored>{'yes' if m['scored'] else 'no, shown only'}</td>"
                       f"<td class=num data-label='Pauli terms'>{len(site_problems.terms(m['task'])[0])}</td>"
                       f"<td class=num data-label='Ancilla cap'>{m['task']['max_ancillas']}</td>"
                       f"<td class=num data-label='Dense-op cap'>{dense_cap_text(m['task'])}</td>"
                       f"<td data-label='Task file'><a href='{REPO}/suite/tasks/{esc(m['task_id'])}.json'>{esc(m['task_id'])}</a></td></tr>"
                       for m in family["members"]) + "</tbody></table>")
    if any(isinstance(m["task"]["max_dense_ops"], list) for m in family["members"]):
        P.append("<p>Several dense-op caps are for circuits with 0, 1, ... ancillas: each ancilla doubles what a dense op "
                 "costs the verifier.</p>")
    P.append("</section>")

    entries = [e for e in fb["baselines"] + fb["submissions"] if e["receipt"].get("sizes")]
    figures = {e["id"]: {s["size"]: s["resources"] for s in e["receipt"]["sizes"]} for e in entries}
    P.append(f"<h2 id=cost>Cost against size</h2><p>{lower_is_better(axes)}</p>")
    if not entries:
        P.append("<p>No valid entries yet.</p>")
    else:
        if several:
            P.append(f"<p>At {' and '.join(map(str, several))} qubits the family has several members, and the worst of them "
                     "is plotted on each axis. Each entry's page lists them one by one.</p>")
        P.append(f"<p>Sizes up to {sizes[-1]} qubits can expose a method that does not scale, but they cannot prove that "
                 "one does.</p>")
        # The frontier's entries get the colours, in merge order, so that a new entry repaints as few as possible.
        named = [e["id"] for e in entries if e["id"] in fb["frontier"]][:len(SERIES)]
        colour = dict(zip(named, SERIES))
        series = [{"id": e["id"], "colour": colour.get(e["id"], OTHER), "baseline": e["baseline"],
                   "points": [(n, 0) for n in sizes]} for e in sorted(entries, key=lambda e: e["id"] in colour)]
        key = [(s, s["id"]) for s in sorted(series, key=lambda s: s["id"] not in colour) if s["id"] in colour]
        rest = [s for s in series if s["id"] not in colour]
        if rest:
            key.append(({"colour": OTHER, "baseline": all(s["baseline"] for s in rest)},
                        f"{len(rest)} other {'entry' if len(rest) == 1 else 'entries'}"))
        dashed = " stroke-dasharray='6 4'"
        P.append("<ul class=sizekey>" + "".join(
            f"<li><svg viewBox='0 0 26 10' aria-hidden=true><path d='M0,5H26' stroke='{s['colour']}' stroke-width=2"
            f"{dashed if s['baseline'] else ''} /></svg>{esc(name)}</li>" for s, name in key)
                 + "</ul><p>Dashed lines are baselines. Hollow points are sizes that are not scored.</p>")
        for axis in axes:
            for s in series:
                s["points"] = [(n, figures[s["id"]][n][axis]) for n in sizes]
            P.append(f"<h3>{_axis_label(axis)}</h3>" + chart_box(size_chart_svg(series, axis, _axis_label(axis), scored)))

    if family["status"] != "draft":
        P.append(progress(board, fb, axes, sizes=[n for n in sizes if scored[n]]))
    P.append("<h2>Entries</h2>" + compiler_reference(family, rel))
    everyone = fb["baselines"] + list(reversed(fb["submissions"]))
    if not everyone:
        P.append("<p>No entries yet.</p>")
    else:
        short = " / ".join(_axis_label(a) for a in axes)
        P.append(f"<p>Each cell gives {short}. An entry is a record when no other entry is at least as good on every axis "
                 "at every scored size and better on one, so it can be a record by leading at one size only. A size is in "
                 "bold where the entry is on that size's own frontier.</p>")
        P.append("<table class=board><thead><tr><th>Entry</th><th>Level</th><th>Leads at</th>"
                 + "".join(f"<th class=num>{n} qubits{'' if scored[n] else ' (not scored)'}</th>" for n in sizes)
                 + "<th>Authors</th></tr></thead><tbody>")
        lead = leading_sizes(fb)
        for e in everyone:
            at = lead.get(e["id"], [])
            authors = e["envelope"].get("authors") if isinstance(e["envelope"].get("authors"), list) else []
            cells = "".join(
                f"<td class='num{' lead' if n in at else ''}' data-label='{n} qubits{'' if scored[n] else ' (not scored)'}'>"
                + (" / ".join(num(figures[e["id"]][n][a]) for a in axes) if e["id"] in figures else "-") + "</td>"
                for n in sizes)
            P.append(f"<tr><td data-label=Entry><a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a> {source_chip(e)}</td>"
                     f"<td data-label=Level><span>{level_chip(e)}</span></td>"
                     f"<td data-label='Leads at'>{', '.join(map(str, at)) + ' qubits' if at else '-'}</td>{cells}"
                     f"<td data-label=Authors><span>{authors_compact([str(a) for a in authors]) if authors else '-'}</span></td></tr>")
        P.append("</tbody></table>")
    P.append(_close(rel))
    return "\n".join(P)


def _family_figures(receipt):
    """A family entry's ranked figures at each size, then each member's circuit."""
    some = next((r["resources"] for r in [*receipt.get("sizes", []), *(receipt.get("members") or {}).values()]
                 if r.get("resources")), {})
    axes = frontier.objectives(some)
    head = "".join(f"<th class=num>{_axis_label(a)}</th>" for a in axes)
    P = []
    if receipt.get("sizes"):
        P.append("<h2>Ranked figures</h2><p>The worst of each size's members, on each axis.</p>"
                 f"<table class=board><thead><tr><th>Qubits</th><th>Scored</th>{head}</tr></thead><tbody>")
        for s in receipt["sizes"]:
            P.append(f"<tr><td data-label=Qubits>{s['size']}</td><td data-label=Scored>{'yes' if s['scored'] else 'no'}</td>"
                     + "".join(f"<td class=num data-label='{_axis_label(a)}'>{num(s['resources'][a])}</td>" for a in axes) + "</tr>")
        P.append("</tbody></table>")
    if receipt.get("members"):
        P.append("<h2>Members</h2><table class=board><thead><tr><th>Member</th><th>Task</th><th>Valid</th>"
                 f"{head}<th class=num>Error</th></tr></thead><tbody>")
        for label, m in receipt["members"].items():
            res = m.get("resources") or {}
            err = (m.get("error") or {}).get("achieved_error")
            P.append(f"<tr><td data-label=Member>{esc(label)}</td><td data-label=Task>{esc(m['task_id'])}</td>"
                     f"<td data-label=Valid>{'yes' if m['passed'] else 'no'}</td>"
                     + "".join(f"<td class=num data-label='{_axis_label(a)}'>{num(res.get(a, '-'))}</td>" for a in axes)
                     + f"<td class=num data-label=Error>{'-' if err is None else sci(err)}</td></tr>")
        P.append("</tbody></table>")
    return "".join(P)


def entry_page(board, sid):
    e = board["entries"][sid]
    r = e["receipt"]
    env = e["envelope"]
    status = board["suite"].get("status")
    rel = "../"
    lead = "Entry"
    if e["task_id"] in board["tasks"]:
        name = task_title(board["tasks"][e["task_id"]]["task"])
        lead = f"Entry for <a href='{task_href(e['task_id'], rel)}'>{esc(name)}</a>"
    elif e.get("family_id"):
        name = family_title(board["families"][e["family_id"]]["family"]) if e["family_id"] in board["families"] else e["family_id"]
        lead = f"Entry for the family <a href='{family_href(e['family_id'], rel)}'>{esc(name)}</a>"
    P = _shell(sid, f"entries/{sid}.html", lead, status, rel)
    P.append("<main class=wrap id=main tabindex=-1>")
    badges = badge_chips(e)
    P.append(f"<p>{level_chip(e)}{' ' + badges if badges else ''}</p>")
    if not r.get("passed"):
        P.append(f"<p><b>Not valid:</b> {esc(r.get('reason'))}</p>")
    res = r.get("resources") or {}
    if e.get("family_id"):
        P.append(_family_figures(r))
    else:
        # The receipt of an entry checked by a bound counts rotations as its total_gates, not the gates they expand to.
        shown = {k: v for k, v in res.items() if not (k == "total_gates" and "rotations" in res)}
        P.append("<h2>Verified resources</h2>" + field_list(shown, lambda k, v: num(v)))
    if r.get("error"):
        P.append("<h2>Verified error</h2>" + field_list(r["error"], error_figure))
    if e.get("badges"):
        P.append("<h2>Verified badges</h2><dl class=facts>"
                 + "".join(f"<dt>{esc(BADGE_INFO[b][0])}</dt><dd>{esc(BADGE_INFO[b][1])}</dd>"
                           for b in e["badges"] if b in BADGE_INFO) + "</dl>")
    sig = e.get("significance")
    if sig and not e["baseline"]:
        P.append("<h2>Significance</h2><dl class=facts>"
                 f"<dt>Board-advancing</dt><dd>{'yes' if e['board_advancing'] else 'no'}</dd>"
                 f"<dt>Witness</dt><dd>{esc(sig.get('significance_witness') or '-')}</dd>"
                 f"<dt>Advances by</dt><dd>{_advances_by(sig) or '-'}</dd>"
                 + (f"<dt>Advances at</dt><dd>{esc(_advances_at(sig))}</dd>" if sig.get("advances_at") else "")
                 + f"<dt>Reason</dt><dd>{esc(sig.get('reason') or '-')}</dd></dl>")
    status = source_status(e)
    if status == "recipe":
        how = (f"<code>baselines/baselines.py --rebuild {esc(sid)}</code>" if e["baseline"]
               else recipe_link(e, f"recipes/{sid}.py"))
        P.append(f"<h2>Rebuild</h2><p>{how} builds this entry's circuit again, byte for byte, and the repository's tests "
                 "check that it does. It rebuilds the circuit, not the search that chose its settings.</p>")
    else:
        P.append("<h2 id=no-recipe>No rebuild recipe</h2><p>This repository has no script that rebuilds the circuit. "
                 + ("The submitter names a public repository and a commit, shown below. The board does not check that the "
                    "code is there or builds this circuit." if status == "declared-source" else
                    "The submitter names no public repository with a full commit either.")
                 + f" A recipe can still be added: see <a href='{REPO}/recipes/README.md'>recipes/README.md</a>.</p>")
    authors = env.get("authors") if isinstance(env.get("authors"), list) else []
    method = env.get("method") if isinstance(env.get("method"), dict) else {}
    tags = method.get("tags") if isinstance(method.get("tags"), list) else []
    prov = env.get("provenance") if isinstance(env.get("provenance"), dict) else {}
    P.append("<h2>Declared by the submitter</h2><dl class=facts>"
             f"<dt>Authors</dt><dd>{authors_html([str(a) for a in authors])}</dd>"
             f"<dt>Method</dt><dd>{esc(method.get('name', '-'))}</dd>"
             f"<dt>Tags</dt><dd>{esc(', '.join(str(t) for t in tags))}</dd>")
    if isinstance(env.get("training_regime"), str) and env["training_regime"]:
        P.append(f"<dt>Regime</dt><dd class=selfrep>{esc(env['training_regime'])} (self-reported)</dd>")
    src = prov.get("source_repository")
    if src == "unpublished":
        P.append("<dt>Source</dt><dd class=selfrep>not published (self-reported)</dd>")
    elif isinstance(src, str):
        try:
            P.append(f"<dt>Source</dt><dd><a href='{safe_url(src, allow_relative=False)}' rel=nofollow>"
                     f"{esc(src)}</a> at <code>{esc(prov.get('source_revision', '?'))}</code> "
                     "<span class=selfrep>(self-reported, not checked)</span></dd>")
        except ValueError:
            P.append(f"<dt>Source</dt><dd>{esc(src)} (not a web link)</dd>")
    for key, label in (("agent_model", "AI model"), ("agent_harness", "AI tool")):
        if isinstance(prov.get(key), str) and prov[key]:
            P.append(f"<dt>{label}</dt><dd>{esc(prov[key])}</dd>")
    if isinstance(env.get("recipe"), dict):
        P.append(f"<dt>Recipe</dt><dd><code>{esc(json.dumps(env['recipe'], sort_keys=True))}</code></dd>")
    if isinstance(env.get("self_reported"), dict):
        P.append("<dt>Self-reported</dt><dd class=selfrep>"
                 f"{esc(json.dumps(env['self_reported'], sort_keys=True))}</dd>")
    if e.get("merge_index") is not None:
        P.append(f"<dt>Merge order</dt><dd>{e['merge_index'] + 1} of {len(board['merged_order'])}</dd>")
    if e.get("merged_at"):
        P.append(f"<dt>Merged at</dt><dd><time datetime='{esc(e['merged_at'])}'>{esc(e['merged_at'])}</time></dd>")
    P.append("</dl>")
    credit = lineage(board, e, rel)
    if credit:
        P.append(credit)
    if e.get("note_md"):
        P.append(f"<h2 id=write-up>Write-up</h2><div class=note>{md_to_html(e['note_md'])}</div>")
    circuits = ([layout.member_file(label) for label in r.get("members") or {}] if e.get("family_id")
                else [layout.CIRCUIT_FILE])
    P.append("<p>" + "".join(f"<a href='{REPO}/submissions/{esc(sid)}/{c}'>{c}</a> &middot; " for c in circuits)
             + f"<a href='{REPO}/submissions/{esc(sid)}/submission.json'>submission.json</a> &middot; "
             f"<a href='{rel}receipts/{esc(sid)}.json'>verifier receipt</a>"
             + "</p>")
    P.append(_close(rel))
    return "\n".join(P)


def entry_links(board, ids, rel=""):
    return ", ".join(f"<a href='{entry_href(s, rel)}'>{esc(s)}</a>" for s in ids if s in board["entries"])


def lineage(board, e, rel=""):
    """The entries this one builds on and those built on it, as their submitters declare, and its first-with-tag marks.

    Empty for an entry with none of them. Shown, never ranked.
    """
    rows = []
    if e.get("builds_on"):
        rows.append(f"<dt>Builds on</dt><dd>{entry_links(board, e['builds_on'], rel)} "
                    "<span class=selfrep>(declared by this entry)</span></dd>")
    if e.get("built_on_by"):
        rows.append(f"<dt>Built on by</dt><dd>{entry_links(board, e['built_on_by'], rel)} "
                    "<span class=selfrep>(declared by those entries)</span></dd>")
    if e.get("first_with_tags"):
        where = "family" if e.get("family_id") and not e.get("task_id") else "task"
        rows.append(f"<dt>First with a tag</dt><dd>{esc(', '.join(e['first_with_tags']))}: the first valid entry on "
                    f"this {where} with {'this tag' if len(e['first_with_tags']) == 1 else 'these tags'}, "
                    "confirmed by a maintainer</dd>")
    return "<h2 id=credit>Credit</h2><dl class=facts>" + "".join(rows) + "</dl>" if rows else ""


def _task_links(tasks, rel=""):
    links = [f"<a href='{task_href(t['id'], rel)}'>{esc(task_title(t))}</a>" for t in tasks]
    return " and ".join([", ".join(links[:-1]), links[-1]] if len(links) > 1 else links)


def rules_page(board):
    suite = board["suite"]
    P = _shell("Rules", "rules.html", "How entries are verified and ranked. The verifier in <code>verify/</code> "
               "is the binding implementation.", suite.get("status"), "")
    bar = esc(percent(suite["significance_bar"]))
    P.append("<main class=wrap id=main tabindex=-1>")
    bound = [tb["task"] for tb in board["tasks"].values() if tb["task"].get("check") == "bound"]
    P.append("<h2>Valid</h2><p>The circuit uses only {H, S, Sdg, X, Y, Z, T, Tdg, CNOT, CZ}, stays within its "
             "task's qubit, gate and dense-op caps, returns every ancilla to |0&#10217;, and its phase-invariant "
             f"isometry error plus the pinned numerical margin is at most &epsilon; = {esc(suite['epsilon'])}. "
             f"Error is measured on {esc(suite.get('error_space', 'the full qubit space'))}. The verifier finds it by "
             "simulating the whole circuit.</p>")
    if bound:
        P.append(f"<h3 id=checked-by-a-bound>Tasks checked by a bound</h3><p>{_task_links(bound)} are too large for the exact check. "
                 "An entry there is not a circuit but a product formula: the factors of one step, each a set of commuting "
                 "Pauli rotations, the number of steps, and one Clifford+T word per rotation. It uses no ancillas, and has "
                 "caps on the terms of a step and on the work the check may take. It is valid when the number of steps, times "
                 "the sum of a proven commutator bound on one step's error and the errors of its words, is at most "
                 f"&epsilon; = {esc(suite['epsilon'])}. The error shown for such an entry is that upper bound, and the "
                 f"circuit may be better than it says. <a href='{REPO}/verify/certified.py'>verify/certified.py</a> is the "
                 f"check, and <a href='{REPO}/SUBMIT.md#entries-for-a-task-checked-by-a-bound'>SUBMIT.md</a> has the "
                 "format.</p>")
    mixed = [tb["task"] for tb in board["tasks"].values() if tb["task"].get("mixtures")]
    if mixed:
        P.append(f"<h3 id=mixed-unitary>Mixed-unitary tasks</h3><p>{_task_links(mixed)} admit mixtures, and no other task "
                 "does. A mixture is a list of Clifford+T words with exact probabilities, in a run of single-qubit gates "
                 "or in place of a formula term's word, and one word is drawn afresh and independently every time it "
                 "runs. Such an entry is a channel, and it is valid when its averaged channel is within &epsilon; of the "
                 "target in half the diamond norm, on inputs with clean ancillas. For a circuit, the bound is the error "
                 "of the circuit with each mixture replaced by the polar factor of its mean, plus a bound on each "
                 "mixture's half diamond distance to that factor; for a formula, a term with a mixture adds that bound "
                 "against its rotation. One fixed draw has no guarantee. The ranked T-count and T-depth are those of "
                 "the draw with the most T gates in every mixture, the most any draw can have. A unitary circuit is "
                 "valid there too, but an entry may not repeat an entry on the parent task unchanged unless every "
                 "author of it is an author of that entry: the duplicate check refuses it. "
                 f"<a href='{REPO}/verify/mixtures.py'>verify/mixtures.py</a> has the proof, and "
                 f"<a href='{REPO}/SUBMIT.md#entries-with-mixtures'>SUBMIT.md</a> the format.</p>")
    P.append("<h2 id=record>Record</h2><p>On the task's Pareto frontier of (T-count, T-depth, ancillas). Ties are "
             "co-records, and a record loses that status when a later entry beats it. Each ancilla budget "
             "(ancillas &le; k) has its own frontier view.</p>")
    P.append("<h2 id=counting-t-depth>T-depth</h2><p>Computed by the pinned counter rule on the raw circuit in submitted gate order "
             "(no commutation or simplification): each qubit starts at 0, <code>T</code> and <code>Tdg</code> "
             "increment that qubit's counter by 1, single-qubit Cliffords leave counters unchanged, and every "
             "<code>CNOT</code> or <code>CZ</code> sets both operands' counters to their maximum. T-depth is the "
             "largest final counter.</p>" + t_depth_example() + SCHEDULING)
    if bound:
        P.append("<p>An entry <a href='#checked-by-a-bound'>checked by a bound</a> lists rotations, not gates, so a fixed "
                 "layout gives its T-depth. Within a factor, in file order, a rotation goes one layer after the last one that "
                 "shares a qubit with it. A layer costs the most T gates of any of its words. Layers, factors and steps "
                 "follow one another.</p>")
    P.append("<h2>Merged at</h2><p>The UTC time the entry's directory first appeared on <code>main</code>, "
             "shown on entry pages and exported as <code>merged_at</code>. A time earlier than the previous "
             "entry's is raised to it, so times never go backwards in merge order. <a href='changes.html'>Changes</a> "
             "lists the merges that moved a frontier, by date.</p>")
    P.append("<h2>Board-advancing</h2><p>A record when it merged that did not merely tie an earlier entry, so "
             "it moved the frontier. The flag stays after the entry is beaten.</p>")
    P.append(f"<h2 id=significant-record>Significant record</h2><p>Board-advancing at merge, and against a point of its significance "
             f"frontier that uses no more ancillas than it does, it cuts T-count by at least {bar} while T-depth "
             f"rises by at most {bar}, or cuts T-depth by at least {bar} while T-count rises by at most {bar}. "
             "The significance frontier is the baselines and the significant records merged before the entry, "
             "judged in merge order, so a baseline merged later never re-judges it. Using fewer ancillas alone is not significant. "
             f"The bar is {esc(suite.get('significance_bar_status', ''))}.</p>")
    if board["families"]:
        P.append("<h2>Families</h2><p>A family entry has one circuit per member and is valid only if all are. Its "
                 "figure at a size is the worst of that size's members on each axis, and nothing is summed across "
                 "sizes. It is a record when no other entry is at least as good on every axis at every scored size "
                 "and better on one. It is a significant record when, against one point of its significance "
                 "frontier, it clears the bar above at one scored size or more, while at every other scored size "
                 f"T-count and T-depth are each at most {bar} worse. Unscored sizes are verified and shown, and "
                 "never count.</p>")
    P.append("<h2>Verified badges</h2><p>Badges are awarded strictly from verifier receipts, never self-reported "
             "fields. A family entry earns one only when all its circuits do, scored or not; for clean ancillas, "
             "all its circuits that use any.</p><dl class=facts>"
             + "".join(f"<dt><code>{esc(slug)}</code> ({esc(label)})</dt><dd>{esc(desc)}</dd>"
                       for slug, (label, desc) in BADGE_INFO.items()) + "</dl>")
    P.append("<h2 id=source>Source</h2><p>Every entry says how far its circuit can be traced to code. This never affects its "
             "rank or level. The exports carry it as <code>source_status</code>.</p><dl class=facts>"
             + "".join(f"<dt><code>{status}</code></dt><dd>{esc(text)}.</dd>" for status, text in SOURCE_STATUS.items())
             + "</dl><p>Only <code>recipe</code> is checked, and every baseline has it. The repository and commit are the "
             "submitter's own words, exported as <code>declared_source_repository</code> and "
             "<code>declared_source_revision</code>.</p>")
    P.append("<h2>Evolution times</h2>" + site_problems.evolution_times(board))
    P.append("<h2>Scope</h2><p>Unitary, ancilla-light compilation: measurement, feed-forward, catalysis and "
             "mixed-unitary synthesis are outside the gate set. Qubitization does not fit the "
             f"{suite['max_total_qubits']} qubits that a simulated circuit may use, ancillas included"
             + (", and a task checked by a bound takes explicit product formulas only" if bound else "") + ".</p>"
             "<p>The simulated tasks are small, and entries are tuned against their exact error. A T-count there says what "
             "this instance can cost, not what the same method would cost at a useful size.</p>")
    P.append("<h2 id=glossary>Glossary</h2><dl class=glossary>"
             + "".join(f"<dt id={anchor}>{name}</dt><dd>{text}</dd>" for anchor, (name, text) in GLOSSARY.items())
             + "</dl>")
    P.append(_close())
    return "\n".join(P)


def significant_records_page(board):
    P = _shell("Significant records", "significant-records.html", "Entries that cleared the significance bar, "
               "in merge order. A significant record keeps its level after it is beaten.",
               board["suite"].get("status"), "")
    P.append("<main class=wrap id=main tabindex=-1>")
    sig = [board["entries"][s] for s in board["merged_order"]
           if board["entries"][s]["level"] == "significant_record"]
    if not sig:
        P.append("<p>None yet.</p>")
    else:
        P.append("<table class=board><thead><tr><th>Entry</th><th>Task</th><th>Advances by</th><th>Witness</th>"
                 "<th>Merged (UTC)</th><th>Merge order</th></tr></thead><tbody>")
        for e in sig:
            s = e["significance"]
            name, href = ((task_title(board["tasks"][e["task_id"]]["task"]), task_href(e["task_id"])) if e["task_id"] else
                          (family_title(board["families"][e["family_id"]]["family"]), family_href(e["family_id"])))
            P.append(f"<tr><td data-label=Entry><a href='{entry_href(e['id'])}'>{esc(e['id'])}</a> {source_chip(e)}</td>"
                     f"<td data-label=Task><a href='{href}' title='{esc(e['task_id'] or e['family_id'])}'>{esc(name)}</a></td>"
                     f"<td data-label='Advances by'>{_advances_by(s)}</td>"
                     f"<td data-label=Witness>{esc(s['significance_witness'])}</td>"
                     f"<td data-label='Merged (UTC)'>{merged_when(e.get('merged_at'))}</td>"
                     f"<td class=num data-label='Merge order'>{e['merge_index'] + 1}</td></tr>")
        P.append("</tbody></table>")
    P.append(_close())
    return "\n".join(P)


def merged_when(iso):
    """A merged_at time as "2026-12-24 18:03", in a <time> element, or a dash where it is not known."""
    if not iso:
        return "-"
    return f"<time datetime='{esc(iso)}'>{esc(iso[:10])}&nbsp;{esc(iso[11:16])}</time>"


def board_link(board, rec, rel=""):
    """A link to a record's task or family, under its readable name."""
    if rec["task_id"]:
        return f"<a href='{task_href(rec['task_id'], rel)}'>{esc(task_title(board['tasks'][rec['task_id']]['task']))}</a>"
    return f"<a href='{family_href(rec['family_id'], rel)}'>{esc(family_title(board['families'][rec['family_id']]['family']))}</a>"


def figures_cell(rec):
    """A record's figures, one axis to a line, under the size they are at for a family."""
    out = []
    for size, parts in figure_lines(rec):
        if size is not None:
            out.append(f"<span class=chgsize>At {size} qubits</span>")
        out += [f"<span class=chg>{esc(p)}</span>" for p in parts]
    return "".join(out)


def changes_page(board):
    """Every merge that moved a frontier, newest first, from the ledger."""
    P = _shell("Changes", "changes.html", "Every merge that moved a frontier, newest first: its figures, how far each "
               "moved and the entries it pushed off the frontier.", board["suite"].get("status"), "")
    P.append("<main class=wrap id=main tabindex=-1>")
    recs, merged = changes(board), len(board["merged_order"])
    P.append(f"<p>{count(len(recs), 'merge', 'merges')} of {merged} moved the Pareto frontier of a task or a family: "
             "when each merged, no entry listed then was at least as good on every ranked axis. Each figure is followed "
             "by its change against an earlier value and the entry that value is from. A significant record is compared "
             "with its <a href='rules.html#significant-record'>significance witness</a>, the entry the significance rule "
             "measured it against. Any other entry is compared, on each axis alone, with the lowest value among the "
             "baselines and the entries merged before it that use no more ancillas, as the board's ancilla cells group "
             "them, so it may be a different entry on each axis. A merge that pushes nothing off the frontier adds "
             "a new trade-off to it. The level is today's: a record can since have been beaten.</p>"
             "<p><a href='ledger.json'>ledger.json</a> has the same records for every merge, in merge order, and "
             "<a href='feed.xml'>feed.xml</a> the latest 50 merges. Times are when the entry first appeared on "
             "<code>main</code>, in UTC.</p>")
    if not recs:
        P.append("<p>No merge has moved a frontier yet.</p>")
    else:
        P.append("<table class=board><thead><tr><th>Merged (UTC)</th><th>Entry</th><th>Task or family</th>"
                 "<th>Figures and change</th><th>Pushed off the frontier</th></tr></thead><tbody>")
        for rec in recs:
            lvl = rec["level"]
            P.append(f"<tr><td data-label='Merged (UTC)'>{merged_when(rec['merged_at'])}</td>"
                     f"<td data-label=Entry><a href='{entry_href(rec['submission_id'])}'>{esc(rec['submission_id'])}</a> "
                     f"<span class='lvl {esc(lvl)}'>{esc(LEVEL_TEXT[lvl])}</span></td>"
                     f"<td data-label='Task or family'>{board_link(board, rec)}</td>"
                     f"<td data-label='Figures and change'><span>{figures_cell(rec)}</span></td>"
                     f"<td data-label='Pushed off the frontier'>{entry_links(board, rec['removed_from_frontier']) or 'none'}</td>"
                     "</tr>")
        P.append("</tbody></table>")
    P.append(_close())
    return "\n".join(P)


# A link to a note, such as fieldnotes.html#<slug>, opens it.
OPEN_NOTE_SCRIPT = (
    "<script>(function(){function show(){var id;try{id=decodeURIComponent(location.hash.slice(1));}catch(e){return;}"
    "var n=id&&document.getElementById(id);if(n&&n.tagName==='DETAILS'){n.open=true;n.scrollIntoView();}}"
    "addEventListener('hashchange',show);show();})();</script>"
)


def fieldnotes_page(board):
    """Every note, collapsed to its title, date and tasks, so that the closed page is the index."""
    P = _shell("Fieldnotes", "fieldnotes.html", "Dated research notes on synthesis attempts, including approaches "
               "that did not advance the frontier.", board["suite"].get("status"), "")
    P.append("<main class=wrap id=main tabindex=-1>")
    notes = board.get("fieldnotes") or []
    if not notes:
        P.append("<p>No fieldnotes yet. See <a href='" + REPO + "/SUBMIT.md'>SUBMIT.md</a> for how to add one.</p>")
    else:
        P.append(f"<p>{count(len(notes), 'note', 'notes')}, newest first. Select a title to read one.</p>")
        for fn in notes:
            meta, slug = fn["meta"], esc(fn["slug"])
            title = meta.get("title") or fn["slug"]
            tasks = [task_title(board["tasks"][t]["task"]) if t in board["tasks"] else t for t in frontmatter.task_ids(meta)]
            about = [b for b in (meta.get("date"), "; ".join(tasks)) if b]
            bits = []
            if meta.get("author"):
                bits.append(authors_html([meta["author"]]))
            for tid in frontmatter.task_ids(meta):
                code = f"<code>{esc(tid)}</code>"
                bits.append(f"<a href='{task_href(tid)}'>{code}</a>" if tid in board["tasks"] else code)
            bits.append(f"<a href='#{slug}'>link to this note</a>")
            P.append(f"<details class=fieldnote id='{slug}'><summary><h2>{esc(title)}</h2>"
                     + (f"<span class=fnmeta>{' &middot; '.join(map(esc, about))}</span>" if about else "")
                     + f"</summary><p class=fnmeta>{' &middot; '.join(bits)}</p>"
                     + md_to_html(fn["body"])
                     + "</details>")
        P.append(OPEN_NOTE_SCRIPT)
    P.append(_close())
    return "\n".join(P)


def contributors_page(board):
    """Everyone the board credits, in alphabetical order of handle, with what credits them. Nothing here is ranked."""
    P = _shell("Contributors", "contributors.html", "Everyone credited by an entry, a write-up or a fieldnote.",
               board["suite"].get("status"), "")
    P.append("<main class=wrap id=main tabindex=-1>")
    people = board.get("contributors") or []
    P.append(f"<p>{count(len(people), 'contributor', 'contributors')}, in alphabetical order of handle, never ranked. "
             "An entry credits the authors in its <code>submission.json</code>. A write-up in <code>notes/</code> "
             "credits the authors of its entry, the only people who may add one, and a fieldnote credits its "
             "<code>author:</code> line. <b>Builds on</b> links and <b>first with a tag</b> marks are on the entry "
             f"pages. See <a href='{REPO}/SUBMIT.md'>SUBMIT.md</a> for how to contribute.</p>")
    titles = {fn["slug"]: fn["meta"].get("title") or fn["slug"] for fn in board.get("fieldnotes") or []}
    entries = board["entries"]
    for p in people:
        handle = p["handle"]
        kinds = (("entries", "entry", "entries"), ("notes", "write-up", "write-ups"),
                 ("fieldnotes", "fieldnote", "fieldnotes"))
        parts = [count(len(p[k]), one, many) for k, one, many in kinds if p[k]]
        rows = []
        if p["entries"]:
            rows.append("<dt>Entries</dt><dd>" + ", ".join(
                f"<a href='{entry_href(s)}'>{esc(s)}</a>" + (" (baseline)" if entries[s]["baseline"] else "")
                for s in p["entries"]) + "</dd>")
        if p["notes"]:
            rows.append("<dt>Write-ups</dt><dd>" + ", ".join(
                f"<a href='{entry_href(s)}#write-up'>{esc(s)}</a>" for s in p["notes"]) + "</dd>")
        if p["fieldnotes"]:
            rows.append("<dt>Fieldnotes</dt><dd>" + ", ".join(
                f"<a href='fieldnotes.html#{esc(s)}'>{esc(titles.get(s, s))}</a>" for s in p["fieldnotes"]) + "</dd>")
        firsts = [(s, entries[s]["first_with_tags"]) for s in p["entries"] if entries[s].get("first_with_tags")]
        if firsts:
            rows.append("<dt>First with a tag</dt><dd>" + "; ".join(
                f"<a href='{entry_href(s)}#credit'>{esc(s)}</a>: {esc(', '.join(tags))}" for s, tags in firsts)
                + "</dd>")
        P.append(f"<section class=contributor id='c-{esc(handle[1:].lower())}'><h2>{authors_html([handle])}</h2>"
                 f"<p class=fnmeta>{' &middot; '.join(parts)}</p><dl class=facts>{''.join(rows)}</dl></section>")
    P.append(_close())
    return "\n".join(P)


def faq_page(status, root=ROOT):
    """FAQ.md as a page. Its relative links point into the repository, so they become links to GitHub."""
    faq_file = pathlib.Path(root) / "FAQ.md"
    text = (faq_file if faq_file.is_file() else ROOT / "FAQ.md").read_text(encoding="utf-8")
    text = re.sub(r"\]\((?!https?://|#)([^)\s]+)\)", rf"]({REPO}/\1)", text)
    text = re.sub(r"\[`([^`\]]+)`\]\(", r"[\1](", text)  # md_to_html does not nest code in a link
    intro, *sections = re.split(r"^## +", text, flags=re.M)
    P = _shell("Frequently asked questions", "faq.html", "How entries are measured, counted, submitted and cited.",
               status, "", description="Questions about the Synthesis Challenge: how error, T-count and T-depth are "
                                       "measured, and how to submit and cite a circuit.")
    P.append("<main class=wrap id=main tabindex=-1><div class=faqpage>")
    P.append(md_to_html(intro.split("\n", 1)[1], ugc=False))  # without the title, which the hero shows
    for section in sections:
        title, body = section.split("\n", 1)
        P.append(f"<h2>{esc(title.strip())}</h2>{md_to_html(body, ugc=False)}")
    P.append("</div>" + _close())
    return "\n".join(P)


def not_found_page(status):
    # Served at any depth, so every link is absolute.
    rel = SITE_URL + "/"
    P = _shell("Not found", None, "That page is not on the board.", status, rel)
    P.append(f"<main class=wrap id=main tabindex=-1><p><a href='{rel}index.html'>Back to the board</a></p>")
    P.append(_close(rel))
    return "\n".join(P)
