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

import site_block
import site_pictures
import site_problems
import site_purpose
from datetime import datetime

from site_charts import KINDS, OTHER, SERIES, SIZE_STYLES, marker, progress_svg, progress_table as progress_sr_table, \
    scatter_svg, scatter_table, size_chart_svg, size_chart_table
from site_data import BADGE_INFO, HEADROOM_RATIO, ROOT, SOURCE_STATUS, best, cheapest_reference, counts_as_general, \
    frontier, frontmatter, is_arithmetic, layout, leading_sizes, source_status, verify
from site_block import axis_name
import site_render
from site_ledger import changes, figure_lines, ledger_records
from site_refs import REFS
import references  # noqa: E402  (verify/, on the path site_data sets)
from verify import blob_pins  # noqa: E402
from site_render import REPO, REPO_ROOT, SITE_NAME, SITE_URL, authors_compact, authors_html, draft_banner, formulas, \
    head, json_for_html, md_to_html, page_footer, page_hero, page_title, page_topbar, safe_url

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
    "driven_heisenberg_chain": "Driven Heisenberg chain",
    "heisenberg_grid": "Heisenberg lattice 6x6",
    "heisenberg_grid_10x10": "Heisenberg lattice 10x10",
    "tfim_grid": "Ising lattice 10x10",
    "ising_mixed_chain": "Mixed-field Ising chain",
    "hubbard_grid": "Hubbard lattice 10x5",
    "hubbard_honeycomb": "Hubbard honeycomb",
    "hubbard_kagome_open": "Hubbard kagome, open",
    "schwinger_truncated": "Schwinger model",
    "schwinger_truncated_t14": "Schwinger model (t = 14)",
    "phi4_2x4": "Lattice \u03c6\u2074 (2 sites)",
    "nmr_difluoroheptane_10spin_1t": "NMR spins of difluoroheptane, 1 T",
}


# The readable name of each function of the arithmetic track (verify/arithmetic.py, `targets`).
ARITHMETIC_NAME = {"rsqrt": "Reciprocal square root", "arcsin": "Metropolis arcsin angle",
                   "mod_mul": "Modular multiplication by a constant"}


def task_title(task):
    """A task's readable name, such as "LiH, 8 qubits, controlled", or its id if its model has no name here."""
    if site_block.is_block_encoding(task):
        return site_block.title(task)
    if is_arithmetic(task):
        spec = task["spec"]
        name = ARITHMETIC_NAME.get(spec["function"])
        if name is None:
            return task["id"].split(".", 1)[1]
        if spec["input_bits"] == spec["output_bits"] and spec.get("tolerance") == 0:
            return f"{name}, {spec['input_bits']} bits"
        return f"{name}, {spec['output_bits']} output bits"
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
    "block_error": ("Block part", "of the error bound: each placed block's distance from the exponential of its terms"),
    "largest_block_error": ("Largest block error", "of one block, once"),
    "placements": ("Block placements", "in all steps"),
    "blocks": ("Distinct blocks", "each checked densely once"),
    "block_gates": ("Block gates", "in all steps"),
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
    script = _baseline_script(e) if e["baseline"] else f"recipes/{e['id']}.py"
    return f"<a class=recipe href='{REPO}/{esc(script)}' title='{esc(SOURCE_STATUS['recipe'])}'>{esc(text)}</a>"


def _baseline_script(e):
    """The script that rebuilds a baseline: the one its recipe names under baselines/, else baselines/baselines.py."""
    recipe = e["envelope"].get("recipe")
    script = recipe.get("script") if isinstance(recipe, dict) else None
    if isinstance(script, str) and re.fullmatch(r"baselines/[a-z0-9_]+\.py", script) and (ROOT / script).is_file():
        return script
    return "baselines/baselines.py"


def source_chip(e):
    """An entry's source status, for a table row. Only a recipe is a link: the other two are not checked."""
    status = source_status(e)
    text = {"declared-source": "source declared", "unpublished": "unpublished"}.get(status)
    return (f"<span class='source {status}' title='{esc(SOURCE_STATUS[status])}'>{text}</span>" if text
            else recipe_link(e, "recipe"))


def dense_cap_text(task):
    """The dense-op cap, or the caps for 0, 1, ... ancillas."""
    cap = task.get("max_dense_ops")
    if cap is None:
        return "\u2014"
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


def plain(fragment, limit=300):
    """An HTML fragment as plain text, for a meta description: tags dropped, entities read, cut at a word near `limit`."""
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"


def _shell(title, path, lead, status, rel, description=None, sub=""):
    """The head, banner, header and <main> opening of a page.

    The home page keeps the full hero banner; subpages use a slim sticky topbar
    and place the page title at the top of <main>.
    """
    if description is None and path:
        description = plain(lead)
    head_html = head(f"{title} | Synthesis Challenge" if title != "Synthesis Challenge" else title, rel=rel,
                     path=path, description=description)
    banner = draft_banner(status)
    main_open = "<main class=wrap id=main tabindex=-1>"
    if path in ("", "index.html"):
        return [head_html, banner, page_hero(esc(title), lead, rel, esc(sub), path="index.html"), main_open]
    return [head_html, banner, page_topbar(rel, path=path), main_open, page_title(esc(title), lead, esc(sub))]


ROW_CAP_SCRIPT = (
    # A phone shows ten rows before the button, a wider screen twenty (issue #569).
    "<script>(function(){var CAP=matchMedia('(max-width:560px)').matches?10:20;"
    "document.querySelectorAll('table.board:not([data-filterable])')"
    ".forEach(function(tbl){var rows=tbl.querySelectorAll('tbody tr');if(rows.length<=CAP)return;"
    "for(var i=CAP;i<rows.length;i++)rows[i].classList.add('capped');"
    "var btn=document.createElement('button');btn.type='button';btn.className='showmore';"
    "btn.textContent='Show all '+rows.length+' rows';"
    "btn.setAttribute('aria-expanded','false');"
    "btn.addEventListener('click',function(){var exp=btn.getAttribute('aria-expanded')==='true';"
    "for(var i=CAP;i<rows.length;i++)rows[i].classList.toggle('capped',exp);"
    "btn.setAttribute('aria-expanded',String(!exp));"
    "btn.textContent=exp?'Show all '+rows.length+' rows':'Show fewer rows';});"
    "tbl.parentNode.insertBefore(btn,tbl.nextSibling);});})();</script>"
)

COPY_ID_SCRIPT = (
    "<script>(function(){document.addEventListener('click',function(ev){"
    "var b=ev.target.closest('button.copyid');if(!b||!navigator.clipboard)return;"
    "var text=b.getAttribute('data-copy')||'';"
    "navigator.clipboard.writeText(text).then(function(){"
    "var orig=b.textContent;b.textContent='Copied';"
    "setTimeout(function(){b.textContent=orig;},1200);});});})();</script>"
)


def _close(rel="", *, copy_id=False):
    return "</main>" + page_footer(rel) + ROW_CAP_SCRIPT + (COPY_ID_SCRIPT if copy_id else "") + "</body></html>"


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


def pauli_layer_matches(entries):
    """Map each board-advancing entry weakly dominated under (count, pauli_layers, ancillas) to a factual note.

    Compares each entry against earlier passed entries (baselines first, then merge order). Returns
    `{entry_id: label}` naming the measured fact against the earliest matching witness, e.g.
    `same Pauli layers as <entry>` when Pauli layers are equal (or `no fewer Pauli layers than <entry>` when the
    earlier entry has strictly fewer). Entries without a numeric `pauli_layers` figure are skipped.
    """
    notes = {}
    earlier_canon = []
    for e in sorted(entries, key=lambda x: (not x.get("baseline"), x.get("merge_index") if x.get("merge_index") is not None else -1, x["id"])):
        r = e.get("receipt") or {}
        if not r.get("passed") or e.get("family_id"):
            continue
        res = r.get("resources") or {}
        pl = res.get("pauli_layers")
        if not (isinstance(pl, int) and not isinstance(pl, bool)):
            continue
        axes = frontier.objectives(res)
        if axes == frontier.BLOCK_AXES:
            continue
        canon = (res[axes[0]], pl, res[axes[2]])
        if e.get("board_advancing") and not e.get("baseline"):
            for prev_id, prev_canon in earlier_canon:
                if frontier.weakly_dominates(prev_canon, canon):
                    if prev_canon[1] == pl:
                        notes[e["id"]] = f"same Pauli layers as {prev_id}"
                    else:
                        notes[e["id"]] = f"no fewer Pauli layers than {prev_id}"
                    break
        earlier_canon.append((e["id"], canon))
    return notes


BASELINE_CLASS_LABEL = {
    "published_single_paper": ("published method", "published single-paper baseline construction as specified"),
    "tuned_combination": ("tuned baseline", "maintainer-tuned combination of techniques or compiler default"),
}


def baseline_class_chip(e):
    """Short provenance label for a baseline separating published single-paper methods from tuned combinations."""
    cls = e.get("baseline_class") if e.get("baseline") else None
    if cls not in BASELINE_CLASS_LABEL:
        return ""
    label, title = BASELINE_CLASS_LABEL[cls]
    return f" <span class='srcchip {esc(cls)}' title='{esc(title)}'>{esc(label)}</span>"


def entry_row(e, rel="", *, axes=frontier.OBJECTIVES, show_tags=False, about="", pauli_layer_note="",
              show_circuit_metrics=True):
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
    target = None
    if error:
        for key in ("epsilon_target", "delta_target", "tolerance"):
            if error.get(key) is not None:
                target = error[key]
                break
    if error and error.get("achieved_error") is not None and target is not None:
        if target == 0:
            ratio = "<span class=headroom><span class=hval>exact</span></span>" if error["achieved_error"] == 0 else (
                f"<span class=headroom><span class=hval>{error['achieved_error']} / 0</span></span>")
        else:
            val = error["achieved_error"] / target
            pct = max(0.0, min(100.0, val * 100.0))
            warn = " warn" if val > HEADROOM_RATIO else ""
            ratio = (f"<span class=headroom><span class=hbar aria-hidden=true>"
                     f"<span class='hfill{warn}' style='width:{pct:.1f}%'></span></span>"
                     f"<span class=hval>{val:.3f}</span></span>")
    if r.get("track_id") == "block-encoding" and tuple(axes) != frontier.BLOCK_AXES:
        res = {}  # its figures are on other axes, shown on its task's page
    badges = badge_chips(e)
    if pauli_layer_note:
        flag = ("<span class=badge title='Weakly dominated under Pauli rotation layers "
                "(assumes measurement and feed-forward, not ranked); does not imply gate reordering'>"
                f"{esc(pauli_layer_note)}</span>")
        badges = f"{badges} {flag}" if badges else flag
    lvl_cell = level_chip(e) + (f" {badges}" if badges else "")
    bcls = e.get("baseline_class") or ""
    tag_attr = (f" data-tags='{esc(' '.join(tags))}' data-regime='{_regime(e)}'"
                + (f" data-baseline-class='{esc(bcls)}'" if bcls else "")) if show_tags else ""
    tag_cell = (f"<td data-label='Method tags'><span>{''.join(f'<span class=tagpill>{esc(t)}</span>' for t in tags) or '-'}</span></td>"
                if show_tags else "")
    circuit_cells = (
        f"<td class='num unranked' data-label='Pauli layers'>{num(res.get('pauli_layers', '-'))}</td>"
        f"<td class=num data-label='2q gates'>{num(res.get('two_qubit_count', '-'))}</td>"
        f"<td class=num data-label='2q depth'>{num(res.get('two_qubit_depth', '-'))}</td>"
        if show_circuit_metrics else ""
    )
    return (f"<tr{tag_attr}>"
            f"<td data-label=Entry><a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a> {source_chip(e)}{baseline_class_chip(e)}"
            + (f"<span class=about>{esc(about)}</span>" if about else "") + "</td>"
            f"<td data-label=Level><span>{lvl_cell}</span></td>"
            + "".join(f"<td class=num data-label='{_axis_label(a)}'>{num(res.get(a, '-'))}</td>" for a in axes)
            + circuit_cells
            + f"<td class=num data-label='Error / target'>{ratio}</td>"
            f"{tag_cell}"
            f"<td data-label=Authors><span>{authors_compact([str(a) for a in authors])}</span></td>"
            "</tr>")


def table_head(axes=frontier.OBJECTIVES, rel="", *, show_tags=False, show_circuit_metrics=True):
    """The head of a table of entry_row rows that show `axes`."""
    circuit_heads = (
        "<th class='num unranked' title='commuting rotation layers (not ranked)'>Pauli layers<br><small>not ranked</small></th>"
        "<th class=num>2q gates</th><th class=num>2q depth</th>"
        if show_circuit_metrics else ""
    )
    err_head = (term('error', '&epsilon;<sub>op</sub>/&epsilon;', rel) if show_circuit_metrics
                else "<span title='max |y - f(x)| / tolerance (exact when tolerance is 0)'>Error / tol</span>")
    return (f"<table class='board entries'{' data-filterable' if show_tags else ''}><thead><tr><th>Entry</th><th>{term('level', 'Level', rel)}</th>"
            + "".join(f"<th class=num>{axis_head(a, rel)}</th>" for a in axes)
            + circuit_heads
            + f"<th class=num>{err_head}</th>"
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
    "general": "declared by the submitter: what was tuned on this task sets only the circuit's accuracy, or picks a "
               "method from a list named in advance",
    "instance_specific": "declared by the submitter: the circuit's structure was searched or fitted to this task's own "
                         "unitary or error",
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
    """schema.org Dataset markup for the board: what it is, its licence, its exports and the commit it was built from."""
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
    stamp = site_render.BUILD or {}
    if stamp.get("sha"):
        data["isBasedOn"] = {"@type": "SoftwareSourceCode", "codeRepository": REPO_ROOT, "version": stamp["sha"],
                             "url": f"{REPO_ROOT}/tree/{stamp['sha']}"}
    if stamp.get("time"):
        data["dateModified"] = stamp["time"]
    return f"<script type='application/ld+json'>{json_for_html(data)}</script>"


PARTICIPATE = (
    ("Write a circuit.", "Pick a task below and build a Clifford+T circuit for it, with your own compiler or by hand. The "
     "command-line tool turns a gate list or an OpenQASM file into an entry.", "2-write-circuittxt"),
    ("Check it locally.", "The verifier on your machine is the one the board uses. It reports the error, the T-count, the "
     "T-depth and the ancillas.", "4-check-it-locally"),
    ("Open a pull request.", "Add one directory, <code>submissions/&lt;id&gt;/</code>, and nothing else. When the checks "
     "pass and it merges, the board ranks it.", "5-open-the-pull-request"),
)

# What each track is called in a heading. A track missing here is named from its id.
TRACK_NAME = {"molecular-evolution": "Molecules", "lattice-evolution": "Lattice models"}


def track_name(track):
    """A track's heading, such as "Molecules", or its id in words, such as "Block encoding", if it has no name here."""
    return TRACK_NAME.get(track) or track.replace("-", " ").capitalize()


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
    """The home page's card for the headline task: the best certified count, the paper's estimate and its proven count.

    Empty when the board has no headline task. The best is the lowest T-count among the task's passed entries,
    baselines included, as on its page; a baseline is called one.
    """
    tb = board["tasks"].get(HEADLINE_TASK)
    if tb is None:
        return ""
    paper = f"<a href='{rel}references.html#{HEADLINE_REF}'>Childs et al.</a> (arXiv:1711.10980)"
    passed = [e for e in tb["baselines"] + tb["submissions"] if e["receipt"].get("passed")]
    times = [e["merged_at"] for e in board["entries"].values() if e.get("merged_at")]
    when = f", as of {esc(max(times)[:10])}" if times else ""
    rows, t = [], None
    if passed:  # a tie goes to a baseline, which an entry that only ties it did not beat
        e = min(passed, key=lambda e: (e["receipt"]["resources"]["t_count"], not e["baseline"], e["id"]))
        t = e["receipt"]["resources"]["t_count"]
        who = "best on the board (a baseline)" if e["baseline"] else "best entry on the board"
        rows.append((f"Certified here, {who}", f"<a href='{entry_href(e['id'], rel)}'>{num(t)} T</a>",
                     f"{esc(e['id'])}{when}"))
    else:
        rows.append(("Certified here", "none yet", f"No entry has passed yet{when}."))
    rows.append(("Their estimate, best formula", f"{num(CHILDS_EMPIRICAL_BEST)} T",
                 "empirical, not certified" + (f"; the best here is {_margin(t, CHILDS_EMPIRICAL_BEST)}" if t else "")
                 + f"; fourth order {num(CHILDS_EMPIRICAL_FOURTH)} T"))
    rows.append(("Their proven count, fourth order", f"{num(CHILDS_PROVEN_FOURTH)} T",
                 f"{round(CHILDS_PROVEN_FOURTH / t):,} times the best here, mostly because the bound here is tighter"
                 if t else "a weaker target"))
    cells = "".join(f"<div><dt>{name}</dt><dd><b>{value}</b> <span class=statnote>{note}</span></dd></div>"
                    for name, value, note in rows)
    return (f"<div class='statcard wide' id=headline><p class=statlabel><a href='{task_href(HEADLINE_TASK, rel)}'>"
            f"{esc(task_title(tb['task']))}</a> against {paper}</p><dl class=statdl>{cells}</dl>"
            "<p class=statnote>Can a certified circuit take fewer T gates than the paper could only estimate? Their "
            "estimate averages over random fields where this task pins one, and the board proves a worst-case error "
            "bound for that one instance.</p></div>")


def _merge_date(e):
    """The day an entry merged, in a <time> element, or its place in merge order where the build has no merge times."""
    if e.get("merged_at"):
        return f"<time datetime='{esc(e['merged_at'])}'>{esc(e['merged_at'][:10])}</time>"
    return f"merge {e['merge_index'] + 1}"


def top_size(family):
    """A family's largest scored size, where the home page gives its figures."""
    return max(m["size"] for m in family["members"] if m["scored"])


def lead_axis(b):
    """The first ranked axis of a task or family board, from the axes that rank it: T-count on the evolution tracks,
    alpha x T per use on the block-encoding track."""
    return (_family_axes(b["family"]) if "family" in b else _task_axes(b["task"]))[0]


def _value_at(e, axis, size=None):
    """An entry's figure on one ranked axis, for a task, or at one size of a family."""
    if size is None:
        return e["receipt"]["resources"][axis]
    return next(s["resources"][axis] for s in e["receipt"]["sizes"] if s["size"] == size)


def leader(b, size=None):
    """The entry that leads a task or family board: the valid submitted entry, never a baseline, that is lowest on
    lead_axis, at `size` qubits for a family. A tie goes to the one merged first. None when only baselines are valid.

    Display only: it names who holds the first figure; the frontier and the levels are what rank.
    """
    axis = lead_axis(b)
    subs = [e for e in b["submissions"] if e["receipt"].get("passed")]
    # `submissions` is in merge order; min keeps the first of equals, and merge_index says so where it is set.
    return min(subs, key=lambda e: (_value_at(e, axis, size), e.get("merge_index", 0)), default=None)


def _authors_of(e):
    authors = e["envelope"].get("authors")
    return [str(a) for a in authors] if isinstance(authors, list) else []


def leader_line(e, at=""):
    """'Leader: @handle' for a leader from `leader`, every author linked as elsewhere on the board."""
    return f"<p class=leader title='entry {esc(e['id'])}'>Leader{at}: {authors_html(_authors_of(e))}</p>"


def leader_strip_line(b, rel="../", size=None, fmt=None):
    """A task page's leader line for its figure strip: the handles, the entry and its figure on lead_axis; the open
    chip where only baselines are valid."""
    e = leader(b, size)
    if e is None:
        return OPEN_CHIP
    axis = lead_axis(b)
    value = (fmt or num)(_value_at(e, axis, size))
    return (f"<span class=leader><b>Leader:</b> {authors_html(_authors_of(e))}</span>, with "
            f"<a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a> at {frontier.AXIS_NAME[axis]} {value}")


def leaders(board):
    """Who leads each scored task and each scored size of an open family, for the exports: one dict per board and
    size, with the entry id and its authors, both None and empty where only baselines are valid."""
    out = []
    for tid, tb in board["tasks"].items():
        if tb["task"]["role"] == "scored":
            out.append(_leader_record(tb, "task_id", tid, None))
    for fid, fb in board["families"].items():
        if fb["family"]["status"] != "draft":
            for n in sorted({m["size"] for m in fb["family"]["members"] if m["scored"]}):
                out.append(_leader_record(fb, "family_id", fid, n))
    return out


def _leader_record(b, key, bid, size):
    e = leader(b, size)
    axis = lead_axis(b)
    return {"task_id": None, "family_id": None, key: bid, "size": size, "axis": axis,
            "submission_id": e["id"] if e else None, "authors": _authors_of(e) if e else [],
            "value": _value_at(e, axis, size) if e else None}


def baseline_progress(board, rel=""):
    """For each scored task and open family, in board order: its best baseline and best submitted entry on its first
    ranked axis, and the cut from one to the other. A family's figures are at its largest scored size, as on its page.

    Each item is a dict: title, href, track, axis, size (None for a task), base and top (entries or None), base_value,
    top_value and cut, the fraction (base - top) / base, or None without both. Display only: nothing ranks by it.
    """
    out = []
    boards = [(tb, None, task_title(tb["task"]), task_href(tid, rel), tb["task"]["track"])
              for tid, tb in board["tasks"].items() if tb["task"]["role"] == "scored"]
    boards += [(fb, top_size(fb["family"]), family_title(fb["family"]), family_href(fid, rel), fb["family"]["track"])
               for fid, fb in board["families"].items() if fb["family"]["status"] != "draft"]
    for b, size, title, href, track in boards:
        axis = lead_axis(b)

        def value(e):
            return _value_at(e, axis, size)

        bases = [e for e in b["baselines"] if e["receipt"].get("passed")]
        base = min(bases, key=value, default=None)
        # The leader: the first entry in merge order to set the figure shown, on this axis and at this size, so its
        # merge is the row's last change.
        top = leader(b, size)
        cut = None
        if base and top:
            # Fraction(x) is exact for an int and for a float: alpha x T per use on the block-encoding track is a
            # float, which Fraction(numerator, denominator) refuses.
            cut = (Fraction(value(base)) - Fraction(value(top))) / Fraction(value(base)) if value(base) else Fraction(0)
        out.append({"title": title, "href": href, "track": track, "axis": axis, "size": size, "base": base, "top": top,
                    "base_value": value(base) if base else None, "top_value": value(top) if top else None, "cut": cut})
    return out


OPEN_CHIP = "<span class=openchip>no entry yet: be the first</span>"


def progress_table(board, rel=""):
    """Where each scored task and open family stands against its baselines, from baseline_progress, with the tasks that
    have no valid entry yet last."""
    rows = []
    items = baseline_progress(board, rel)
    for r in [r for r in items if r["top"]] + [r for r in items if not r["top"]]:
        top, base = r["top"], r["base"]
        cut = "-" if r["cut"] is None else f"{float(r['cut']) * 100:.1f}%" if r["cut"] > 0 else "none"
        rows.append(f"<tr{'' if top else ' class=open'}><td data-label='Task or family'><a href='{r['href']}'>"
                    f"{esc(r['title'])}</a></td>"
                    f"<td data-label=Axis>{esc(_axis_label(r['axis']))}{f' at {r['size']} qubits' if r['size'] else ''}</td>"
                    f"<td class=num data-label='Best baseline'>{num(r['base_value']) if base else '-'}</td>"
                    f"<td class=num data-label='Best entry'>"
                    + (f"<a href='{entry_href(top['id'], rel)}'>{num(r['top_value'])}</a>" if top else OPEN_CHIP) + "</td>"
                    f"<td class=num data-label=Reduction>{cut}</td>"
                    f"<td data-label='Last change'>{_merge_date(top) if top else '-'}</td></tr>")
    if not rows:
        return ""
    return ("<h2 id=progress>Where each task stands</h2><p>For each task and family, the best baseline and the "
            "best submitted entry on its first ranked axis, and how far the entry is below the baseline. Last change is "
            "when the best entry merged: the first to reach that figure, on that axis and, for a family, at that size. "
            "A family's figures are at its largest scored size. Tasks with no valid entry yet come last. Each task is "
            "measured against its own baseline: this is not a ranking across tasks.</p><table class='board stands'><thead><tr>"
            "<th>Task or family</th><th>Axis</th><th class=num>Best baseline</th><th class=num>Best entry</th>"
            "<th class=num>Reduction</th><th>Last change</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def stat_band(board, rel=""):
    """The home page's highlights, chosen by STAT_RULE and never by hand, the headline card and a census of the board."""
    items = baseline_progress(board, rel)
    cards = []
    for track in board["suite"]["tracks"]:
        mine = [r for r in items if r["track"] == track]
        cut = [r for r in mine if r["cut"] is not None and r["cut"] > 0]
        name = esc(track_name(track))
        if not cut:
            if mine:
                cards.append(f"<div class=statcard><p class=statlabel>{name}</p><p class=statfig>open</p><p>No entry is "
                             f"below a baseline yet in this track. <a href='#track-{esc(track)}'>Be the first</a>."
                             "</p></div>")
            continue
        r = max(cut, key=lambda r: r["cut"])  # the first of equals, in board order
        axis = frontier.AXIS_NAME[r["axis"]]
        at = f" at {r['size']} qubits" if r["size"] else ""
        cards.append(f"<div class=statcard><p class=statlabel>{name}: largest cut below a baseline</p>"
                     f"<p class=statfig>&minus;{float(r['cut']) * 100:.1f}%</p>"
                     f"<p><a href='{r['href']}'>{esc(r['title'])}</a>: {axis}{at} "
                     f"<a href='{entry_href(r['top']['id'], rel)}'>{num(r['top_value'])}</a> against the best "
                     f"baseline's {num(r['base_value'])}.</p></div>")
    cards.append(headline(board, rel))
    merged = board["merged_order"]
    tasks = sum(tb["task"]["role"] == "scored" for tb in board["tasks"].values())
    families = sum(fb["family"]["status"] != "draft" for fb in board["families"].values())
    moved = sum(1 for s in merged if board["entries"][s].get("board_advancing"))
    times = [board["entries"][s]["merged_at"] for s in merged if board["entries"][s].get("merged_at")]
    census = [count(tasks, "scored task", "scored tasks"), count(families, "open family", "open families"),
              count(len(merged), "entry merged", "entries merged"),
              count(len(board.get("contributors") or []), "contributor", "contributors"),
              f"<a href='{rel}changes.html'>{count(moved, 'frontier move', 'frontier moves')}</a>"]
    if times:
        census.append(f"last merge <time datetime='{esc(max(times))}'>{esc(max(times)[:10])}</time>")
    return ("<section class=statsbar aria-labelledby=highlights><h2 id=highlights>Highlights</h2>"
            f"<p class=statrule>{STAT_RULE}</p><div class=statcards>{''.join(cards)}</div>"
            f"<p class=census>{' &middot; '.join(census)}</p></section>")


STAT_RULE = ("Chosen by a rule, never by hand: for each track, the task or family whose best submitted entry is furthest "
             "below its best baseline, on its first ranked axis, as in <a href='#progress'>the table below</a>. Each is "
             "measured against its own baseline, so this is not a ranking across tasks.")


def quickstart(board):
    """The Participate block's commands, from a fresh clone to a drafted pull request on the smoke task.

    The circuit comes from site_problems.first_command, the line the smoke task's own page shows, and the tests parse
    the synth.py lines with its own argument parser.
    """
    smoke = board["suite"].get("smoke_task")
    tb = board["tasks"].get(smoke)
    command = site_problems.first_command([tb["task"]]) if tb else None
    if command is None:
        return []
    return [f"git clone {REPO_ROOT}", "cd synthesis-challenge", "uv sync --frozen --group dev", command[1],
            f"uv run --frozen python cli/synth.py new {smoke} my-first-entry --gates gates.json \\\n"
            "  --author @you --method \"Trotter steps from the starter\" --tag trotter-product --training-regime general",
            "uv run --frozen python cli/synth.py submit my-first-entry"]


def participate_block(board=None):
    """What a good entry achieves, then three steps for a newcomer, each linking to its part of SUBMIT.md, the commands
    to run and the files to give a coding agent."""
    items = "".join(f"<li><b>{t}</b> {d} <a href='{REPO}/SUBMIT.md#{a}' aria-label='How to: {t}'>How</a></li>"
                    for t, d, a in PARTICIPATE)
    lines = quickstart(board) if board else []
    start = ("<p><b>Quickstart.</b> From a clone to a drafted pull request on the H&#8322; smoke test, in a terminal:</p>"
             "<pre class=quickstart tabindex=0 role=region aria-label='Quickstart commands'>"
             + html.escape("\n".join(lines)) + "</pre>"
             "<p class=hint><code>submit</code> only drafts the pull request: it changes nothing until you add "
             "<code>--yes</code>. A circuit that an entry already matches adds nothing, so compare with "
             "<code>cli/synth.py frontier</code> first.</p>") if lines else ""
    return ("<p class=goal>A good entry runs the same simulation of a molecule or a material as the others, just as "
            "accurately, with fewer T gates: the operations expected to take most of the time and hardware on an "
            "error-corrected quantum computer. New to the subject? <a href='background.html'>The background</a> explains "
            "the problem and its terms in five minutes.</p>"
            f"<section class=participate><h2>Participate</h2><ol class=steps>{items}</ol>{start}"
            f"<p>Using a coding agent? Point it at <a href='{REPO}/AGENTS.md'>AGENTS.md</a>; the search playbook is "
            # One %-formatted string, so that no string constant here starts with the kit's path (test_research_kit).
            + "<a href='%s/research/AUTORESEARCH.md'>research/AUTORESEARCH.md</a>.</p>" % REPO +
            "<p>Questions: <a href='faq.html'>FAQ</a> &middot; <a href='rules.html'>rules</a> &middot; "
            "<a href='rules.html#glossary'>glossary</a>.</p></section>")


def _largest(ok, high):
    """The largest n in [0, high] with ok(n), for an `ok` true at 0 and false past some point; None if ok(0) is false."""
    if not ok(0):
        return None
    low = 0
    while low < high:
        mid = (low + high + 1) // 2
        low, high = (mid, high) if ok(mid) else (low, mid - 1)
    return low


def record_target(board, tb):
    """The loosest box on the T-count (or rotation-count) axis that clears the significance bar on a scored task.

    (k, box), with box = {"axis", "max_<count>", "max_<depth>", "witness", "sure"} as `cli/synth.py targets` gives it
    (and "max_ancillas" under `eps_dominance_5`, the rule `next_rule` gives for the next entry):
    against the significance point `witness`, a circuit with k ancillas (the witness's own) and both figures within the
    limits is significant, and `sure` says that the whole box also moves the frontier. The limits are read off
    verify/frontier.py's significance_verdict, the function that judges every entry, by asking it about trial
    figures, so the site holds no copy of the rule. The box with the largest count limit wins, the smallest k and the
    first point in board order on a tie. None for a task that is not scored or has no significance point.
    """
    task = tb["task"]
    if task["role"] != "scored" or site_block.is_block_encoding(task) or is_arithmetic(task):  # qubits, not ancillas: `cli/synth.py targets`
        return None
    ents = {e["id"]: e for e in tb["baselines"] + tb["submissions"]}

    def as_entry(e):
        return {**e["receipt"], "submission_id": e["id"], "baseline": e["baseline"]}

    points = frontier.board_order([as_entry(ents[s]) for s in tb.get("significance_frontier") or [] if s in ents])
    if not points:
        return None
    bar = frontier.exact_bar(board["suite"]["significance_bar"])
    rule = next_rule(board["suite"])
    count_axis, depth_axis = _task_axes(task)[:2]
    cells = frontier.cell_frontiers([as_entry(e) for e in ents.values()], task["max_ancillas"])
    found = []
    for i, p in enumerate(points):
        t, d, k = frontier.vector(p)

        def clears(count_, depth_, p=p, k=k):
            trial = {"passed": True, "resources": {count_axis: count_, depth_axis: depth_, "ancillas": k}}
            return count_axis in frontier.significance_verdict(trial, [p], bar, rule=rule)["advances_by"]

        max_d = _largest(lambda n: clears(0, n), 2 * d + 1)
        max_t = None if max_d is None else _largest(lambda n: clears(n, max_d), t)
        if max_t is None or k > task["max_ancillas"]:
            continue
        corner = (max_t, max_d, k)
        sure = not any(frontier.weakly_dominates(frontier.vector(e), corner) for e in cells[k])
        if rule == "eps_dominance_5":  # and no significance point within the bar of the corner (cli/synth.py, _arith_boxes)
            sure = sure and not any(all(Fraction(q) <= (1 + bar) * c for q, c in zip(frontier.vector(o), corner))
                                    for o in points)
        box = {"axis": count_axis, f"max_{count_axis}": max_t, f"max_{depth_axis}": max_d}
        if rule == "eps_dominance_5":
            box[f"max_{_task_axes(task)[2]}"] = k  # a ceiling: eps-dominance needs no more ancillas than the witness
        found.append((-max_t, k, i, {**box, "witness": p["submission_id"], "sure": sure}))
    if not found:
        return None
    _, k, _, box = min(found, key=lambda f: f[:3])
    return k, box


def next_rule(suite):
    """The significance rule the next entry on a Clifford+T task is judged by: the suite's `significance_rule`.

    Entries already merged keep the rule of their merge position (site_data.significance_rule_lookup).
    """
    rule = suite.get("significance_rule")
    return rule if rule in frontier.SIGNIFICANCE_RULES else frontier.DEFAULT_SIGNIFICANCE_RULE


def target_text(task, found, rule=None):
    """record_target's box as one line of HTML, or an empty string.

    Under `eps_dominance_5` the box's witness sets a ceiling on ancillas, not a floor."""
    if not found:
        return ""
    k, box = found
    a, d = _task_axes(task)[:2]
    if rule == "eps_dominance_5":
        room = ", with no ancillas" if not k else f", with at most {count(k, 'ancilla', 'ancillas')}"
    else:
        room = f", with {count(k, 'ancilla', 'ancillas')} or more" if k else ""
    text = (f"Significant record at {frontier.AXIS_NAME[a]} &le; {num(box[f'max_{a}'])} and {frontier.AXIS_NAME[d]} "
            f"&le; {num(box[f'max_{d}'])}" + room
            + ("" if box["sure"] else ", if it also moves the frontier"))
    return (f"<span title='against {esc(box['witness'])}; cli/synth.py targets lists every ancilla budget'>"
            f"{text}</span>")


def home_page(board):
    suite = board["suite"]
    status = suite.get("status")
    P = _shell("Synthesis Challenge", "", "Cheaper fault-tolerant circuits for Hamiltonian evolution. Every entry is "
               "a Clifford+T circuit, checked by a static verifier to &epsilon; = 10<sup>&minus;3</sup> and ranked on "
               "its task's Pareto frontier of T-count, T-depth and ancillas.", status, "")
    P.append(stat_band(board))
    P.append(dataset_markup(board))
    P.append(participate_block(board))
    P.append(progress_table(board))
    for track, desc in suite["tracks"].items():
        P.append(f"<h2 id='track-{esc(track)}'>{esc(track_name(track))}</h2><p class=trackid><code>{esc(track)}</code></p>"
                 f"<p>{prose(desc)}</p>" + (block_note() if track == "block-encoding" else "") + "<div class=taskgrid>")
        for tid, tb in board["tasks"].items():
            if tb["meta"]["track"] != track:
                continue
            task = tb["task"]
            n_sig = sum(1 for e in tb["submissions"] if e["level"] == "significant_record")
            role = "smoke test, not ranked" if task["role"] != "scored" else "scored"
            minor = " class=minor" if task["role"] == "scored" else ""  # phones hide the facts every card shares
            is_open = not any(e["receipt"].get("passed") for e in tb["submissions"])
            target = target_text(task, record_target(board, tb), next_rule(board["suite"]))
            block = site_block.is_block_encoding(task)
            arith = is_arithmetic(task)
            top = leader(tb) if task["role"] == "scored" else None
            P.append("<div class=taskcard>" + site_pictures.thumbnail(task) +
                     f"<h3><a href='{task_href(tid)}'>{esc(task_title(task))}</a></h3>"
                     f"<p class=taskid><code>{esc(tid)}</code></p>"
                     + (f"<p>{OPEN_CHIP}</p>" if is_open else leader_line(top) if top else "") +
                     f"<p class=cardlead>{problem_lead([task]) or prose(task['description'])}</p>"
                     "<dl class=facts>"
                     f"<dt{minor}>Role</dt><dd{minor}>{role}</dd>"
                     + (f"<dt class=minor>&delta;</dt><dd class=minor>{esc(task['delta'])}{' ' + esc(site_block.units(task)) if site_block.units(task) else ''}</dd>" if block
                        else f"<dt class=minor>Bits</dt><dd class=minor>{esc(task['spec']['input_bits'])}\u2192{esc(task['spec']['output_bits'])}</dd>" if arith
                        else f"<dt class=minor>t</dt><dd class=minor>{esc(task['t'])}</dd>")
                     + "".join(f"<dt>Best {axis_name(a)}</dt><dd>{num(best(tb, a))}</dd>"
                               for a in _task_axes(task)[:2]) +
                     f"<dt>Entries</dt><dd>{len(tb['submissions'])} submitted, {count(len(tb['baselines']), 'baseline', 'baselines')}</dd>"
                     f"<dt class=minor>Significant records</dt><dd class=minor>{n_sig}</dd>"
                     "</dl>" + (f"<p class=target>{target}</p>" if target else "") + "</div>")
        for fid, fb in board["families"].items():
            if fb["family"]["track"] != track:
                continue
            fam, sizes = fb["family"], {m["size"]: m["scored"] for m in fb["family"]["members"]}
            of = lambda want: ", ".join(str(n) for n in sorted(sizes) if sizes[n] is want)  # noqa: E731
            is_open = fam["status"] != "draft" and not any(e["receipt"].get("passed") for e in fb["submissions"])
            top = leader(fb, top_size(fam)) if fam["status"] != "draft" else None
            P.append("<div class=taskcard>" + site_pictures.family_thumbnail(fam) +
                     f"<h3><a href='{family_href(fid)}'>{esc(family_title(fam))}</a></h3>"
                     f"<p class=taskid><code>{esc(fid)}</code></p>"
                     + (f"<p>{OPEN_CHIP}</p>" if is_open else
                        leader_line(top, f" at {top_size(fam)} qubits") if top else "") +
                     f"<p class=cardlead>{problem_lead([m['task'] for m in fam['members']], family=True) or prose(fam['description'])}</p>"
                     "<dl class=facts>"
                     f"<dt>Role</dt><dd>family{', draft: takes no entries yet' if fam['status'] == 'draft' else ''}</dd>"
                     f"<dt>Scored sizes</dt><dd>{of(True)} qubits</dd>"
                     + (f"<dt class=minor>Shown only</dt><dd class=minor>{of(False)} qubits</dd>" if of(False) else "")
                     + f"<dt>Entries</dt><dd>{len(fb['submissions'])} submitted, {count(len(fb['baselines']), 'baseline', 'baselines')}</dd>"
                     "</dl></div>")
        P.append("</div>")
    recent = [board["entries"][s] for s in reversed(board["merged_order"])][:8]
    P.append("<h2>Recently added</h2>")
    if recent:
        P.append(table_head() + "".join(entry_row(e, about=entry_about(board, e)) for e in recent) + "</tbody></table>")
    else:
        P.append(f"<p>No submissions yet. The baselines are on each task's page; see "
                 f"<a href='{REPO}/SUBMIT.md'>how to submit</a>.</p>")
    P.append(_close())
    return "\n".join(P)


def reference_comparison(tb, axes, rel=""):
    """One sentence that sets the frontier beside the baselines and the entries declared `general`, or nothing.

    A sentence and not a second frontier: the regime is self-reported, and a table of levels would read as a ranking.
    """
    cheapest = cheapest_reference(tb, axes)
    ents = {e["id"]: e for e in tb["baselines"] + tb["submissions"]}
    if not cheapest or all(counts_as_general(ents[s]) for s in tb["frontier"]):
        return ""
    parts = []
    for axis, e in cheapest.items():
        value, lead = e["receipt"]["resources"][axis], best(tb, axis)
        gap = ("the frontier's lowest too" if value == lead else
               f"{value / lead:.1f} times the frontier's {num(lead)}" if lead else f"against the frontier's {num(lead)}")
        kind = "a baseline" if e["baseline"] else "self-reported"
        parts.append(f"the lowest {axis_name(axis)} is {num(value)}, {gap} "
                     f"(<a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a>, {kind})")
    return ("<p class=reference><b>For comparison, not ranked:</b> among the entries that declare themselves "
            "<code>general</code> and the baselines that don't declare <code>instance_specific</code>, "
            f"{', and '.join(parts)}. Nobody checks the declared regime, and some older "
            "entries say <code>instance_specific</code> where today's rule would say <code>general</code>, so a cheaper "
            "general method may already be listed below.</p>")


def general_frontier_section(b, ents, axes, rel="", *, block=False, family=False):
    """Unranked nested frontier over the entries and baselines that `counts_as_general` admits."""
    gf = b.get("general_frontier") or []
    if not gf:
        return ""
    heading = ("<h2 id=general-frontier>General-method frontier "
               "<span class=hint>(unranked, self-reported)</span></h2>")
    intro = ("<p class=reference>Computed over the entries whose self-reported <code>training_regime</code> is "
             "<code>general</code> and the baselines that don't declare <code>instance_specific</code>. "
             "This view is unranked and does not change the overall Pareto frontier or any entry's level. "
             "Nobody checks the declared regime.</p>")
    if gf == b["frontier"]:
        return heading + intro + "<p>Coincides with the overall Pareto frontier above.</p>"
    if family:
        items = "".join(
            f"<li><a href='{entry_href(s, rel)}'>{esc(s)}</a> "
            f"({'baseline' if ents[s]['baseline'] else 'self-reported general'})</li>"
            for s in gf if s in ents
        )
        return heading + intro + f"<ul>{items}</ul>"
    head = block_table_head(rel) if block else table_head(axes, rel)
    row = (lambda e: block_entry_row(e, rel)) if block else (lambda e: entry_row(e, rel, axes=axes))
    return heading + intro + head + "".join(row(ents[s]) for s in gf if s in ents) + "</tbody></table>"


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


def chart_box(svg, sr_table=""):
    """A chart that scrolls sideways on a narrow screen, where shrinking it would make its text too small to read."""
    return (f"<div class=chartbox tabindex=0 role=region aria-label='Chart, scrolls sideways on a narrow screen'>"
            f"{svg}{sr_table}</div>")


KIND_NAMES = {"instance_specific": "fitted to this task", "general": "general method", "baseline": "baseline",
              "": "no regime declared"}


def cost_scatter(ents, on_frontier, axes, rel=""):
    """Every valid entry on the task's two cost axes, or nothing where there are fewer than two to compare."""
    budget = "logical qubits" if axes[2] == "logical_qubits" else "ancillas"
    points = [{"id": e["id"], "href": entry_href(e["id"], rel), "kind": _regime(e), "x": e["receipt"]["resources"][axes[0]],
               "y": e["receipt"]["resources"][axes[1]], "ancillas": e["receipt"]["resources"][axes[2]],
               "budget": budget, "frontier": e["id"] in on_frontier} for e in ents if e["receipt"].get("passed")]
    if len(points) < 2:
        return ""
    present = [k for k in KIND_NAMES if any(p["kind"] == k for p in points)]
    key = "".join(f"<li><svg viewBox='-8 -8 16 16' aria-hidden=true><path d='{KINDS[k][1]}' fill='{KINDS[k][0]}' /></svg>"
                  f"{KIND_NAMES[k]}</li>" for k in present)
    declared = " Whether a method is general or fitted to the task is self-reported." if {"general", "instance_specific"} & set(present) else ""
    x, y = _axis_label(axes[0]), _axis_label(axes[1])
    return (f"<h2>{y} against {x}</h2><p>Cheaper is down and to the left. The outlined entries are on the Pareto "
            f"frontier, which also counts {budget}, and named where there is room. The line joins the entries nothing "
            f"beats on both axes: outlined points off it are on the frontier because of their {budget}.{declared} Each "
            f"point links to its entry. Points can "
            f"overlap: the table of <a href='#entries'>all entries</a> lists every one.</p>"
            f"<ul class=chartkey>{key}</ul>" + chart_box(scatter_svg(points, x, y), scatter_table(points, x, y)))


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
        name = axis_name(axis)
        if axis == "ancillas" and all(figure(e, axis, size) == 0 for e in bases + subs for size in sizes or [None]):
            P.append("<p>Every circuit here uses no ancillas, so there is no ancilla chart.</p>")
            continue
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
        P.append(f"<h3>{f'Fewest {name}' if axis in ('ancillas', 'logical_qubits') else f'Best {name}'} so far</h3><ul class=chartkey>" + "".join(f"<li>{k}</li>" for k in key) + "</ul>"
                 + chart_box(progress_svg(series, name, start=start, end=end, timed=timed, what=what),
                             progress_sr_table(series, name, timed=timed)))
    return "".join(P)


def _pauli_rule_fact(task):
    problem = site_problems.PROBLEMS.get(task.get("model", ""))
    return f"<dt>In Pauli strings</dt><dd>{problem.pauli_rule}</dd>" if problem and problem.pauli_rule else ""


def _source_fact(task, rel):
    source = site_problems.source_note(task, rel)
    return f"<dt>Source</dt><dd>{source}</dd>" if source else ""


def problem_lead(tasks, family=False):
    """The plain sentence of site_problems, as HTML, or None for a model that has none."""
    if not family and site_block.is_block_encoding(tasks[0]):
        text = site_block.lead(tasks[0])
    elif not family and is_arithmetic(tasks[0]):
        text = tasks[0].get("scenario") or tasks[0]["description"]
    else:
        text = site_problems.lead(tasks, family)
    return text and esc(text)


def best_so_far(tb, axes, rel="", size=None):
    """The lowest T-count and T-depth, overall and among general methods and baselines. At one `size` for a family."""
    def figures(e):
        return e["receipt"]["resources"] if size is None else next(
            s["resources"] for s in e["receipt"]["sizes"] if s["size"] == size)

    passed = [e for e in tb["baselines"] + tb["submissions"] if e["receipt"].get("passed")]
    general = [e for e in passed if counts_as_general(e)]

    def lowest(pool):
        out = []
        for axis in axes[:2]:
            e = min(pool, key=lambda e: figures(e)[axis])
            out.append(f"{axis_name(axis)} <a href='{entry_href(e['id'], rel)}'>{num(figures(e)[axis])}</a>")
        return " and ".join(out)

    if not passed:
        return ""
    text = (f"At {size} qubits: " if size else "") + lowest(passed) + "."
    if general and lowest(general) != lowest(passed):
        text += (f" Among untuned baselines and methods that say they were not tuned to this {'family' if size else 'task'}: "
                 f"{lowest(general)}.")
    return text


def related_boards(board, own, rel=""):
    """The other tasks and families on the same kind of model, and what sets each apart. Empty if there are none."""
    kind = lambda model: model.split("_")[0]  # noqa: E731
    listed = {tid: ([tb["task"]], task_title(tb["task"]), task_href(tid, rel)) for tid, tb in board["tasks"].items()
              if not site_block.is_block_encoding(tb["task"]) and not is_arithmetic(tb["task"])}  # a block encoding or arithmetic task is no evolution of H
    listed |= {fid: ([m["task"] for m in fb["family"]["members"]], family_title(fb["family"]), family_href(fid, rel))
               for fid, fb in board["families"].items()}
    if own not in listed:
        return ""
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
    names = [axis_name(a) for a in axes]
    return f"Lower is better on {', '.join(names[:-1])} and {names[-1]}."


def _best_on(tb, axis):
    """(value, the first frontier entry in board order with it) on one axis, or None without a valid entry."""
    ents = {e["id"]: e for e in tb["baselines"] + tb["submissions"]}
    held = [ents[s] for s in tb["frontier"] if s in ents]
    if not held:
        return None
    e = min(held, key=lambda e: e["receipt"]["resources"][axis])
    return e["receipt"]["resources"][axis], e


def _best_baseline(tb, axis):
    vals = [e["receipt"]["resources"][axis] for e in tb["baselines"] if e["receipt"].get("passed")]
    return min(vals) if vals else None


def task_description(tb):
    """A task page's meta description: its name and its best figures."""
    task = tb["task"]
    text = task_title(task)
    best_ = [(a, _best_on(tb, a)) for a in _task_axes(task)]
    if all(b for _, b in best_):
        lowest = {"ancillas": "fewest ancillas"}
        text += (": best verified Clifford+T circuits, " + ", ".join(f"{lowest.get(a, 'lowest ' + frontier.AXIS_NAME[a])} "
                                                                     f"{b[0]:,}" for a, b in best_))
    n = len(tb["submissions"])
    return text + f"; {count(n, 'submitted entry', 'submitted entries')} and {count(len(tb['baselines']), 'baseline', 'baselines')}."


def _fig_cell(name, value, *notes):
    return (f"<div class=figcell><span class=figname>{name}</span><span class=fignum>{value}</span>"
            + "".join(f"<span class=fignote>{n}</span>" for n in notes if n) + "</div>")


def task_strip(board, tb, rel="../"):
    """The task page's first lines: the best figure on each ranked axis and who holds it, the best baseline's, the
    significant-record line and the entry counts. The same figures as the frontier below; nothing new is ranked."""
    task = tb["task"]
    cells = []
    for axis in _task_axes(task):
        found = _best_on(tb, axis)
        if found is None:
            return ""
        value, e = found
        base = _best_baseline(tb, axis)
        cells.append(_fig_cell(("Fewest ancillas" if axis == "ancillas" else f"Best {frontier.AXIS_NAME[axis]}"),
                               num(value), f"<a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a>"
                               + (" (a baseline)" if e["baseline"] else ""),
                               f"best baseline {num(base)}" if base is not None else ""))
    lines = []
    if task["role"] == "scored":
        lines.append(leader_strip_line(tb, rel))
        target = target_text(task, record_target(board, tb), next_rule(board["suite"]))
        lines.append(f"<b>To clear the bar:</b> {target}." if target else "")
    passed = sum(1 for e in tb["submissions"] if e["receipt"].get("passed"))
    lines.append(f"{count(len(tb['submissions']), 'submitted entry', 'submitted entries')}"
                 + (f", {passed} valid" if passed != len(tb["submissions"]) else "")
                 + f", and {count(len(tb['baselines']), 'baseline', 'baselines')}. "
                 "<a href='#frontier'>Pareto frontier</a> &middot; <a href='#entries'>all entries</a>")
    return ("<section class=figstrip aria-label='Best figures'><div class=figcells>" + "".join(cells) + "</div>"
            + "".join(f"<p>{x}</p>" for x in lines if x) + "</section>")


def arith_task_page(board, tid):
    """Task page for an arithmetic-track task (AND-count, AND-depth, ancillas, eps-dominance rule)."""
    tb = board["tasks"][tid]
    task = tb["task"]
    suite = board["suite"]
    status = suite.get("status")
    rel = "../"
    axes = frontier.ARITHMETIC_AXES
    all_entries = tb["baselines"] + list(reversed(tb["submissions"]))
    by_id = {e["id"]: e for e in all_entries}
    frontier_entries = [by_id[s] for s in tb.get("frontier") or [] if s in by_id]
    spec = task["spec"]
    tol = spec.get("tolerance", 0)
    tol_text = "0 (exact)" if tol == 0 else f"{tol:,} output unit{'s' if tol != 1 else ''}"
    in_bits, out_bits = spec["input_bits"], spec["output_bits"]
    eff_anc = task["max_qubits"] - in_bits - out_bits
    domain_size = 1 << in_bits
    bar = suite["significance_bar"]
    P = _shell(task_title(task), f"tasks/{tid}.html", prose(task["description"]), status, rel,
               description=task["description"], sub=tid)
    P.append("<section class=facts>" + site_pictures.figure(task) + "<dl class=facts>"
             f"<dt>Task id</dt><dd><code>{esc(tid)}</code></dd>"
             f"<dt>Task file</dt><dd><a href='{REPO}/suite/tasks/{esc(tid)}.json'><code>suite/tasks/{esc(tid)}.json</code></a></dd>"
             f"<dt>Function</dt><dd>{esc(spec['function'])}</dd>"
             f"<dt>Registers</dt><dd>{esc(in_bits)} input &rarr; {esc(out_bits)} output qubits "
             f"(all {domain_size:,} inputs checked exhaustively)</dd>"
             f"<dt>Tolerance</dt><dd>{esc(tol_text)}</dd>"
             f"<dt>Caps</dt><dd>{task['max_ops']:,} ops, {task['max_qubits']:,} qubits "
             f"(up to {eff_anc:,} ancillas)</dd>"
             f"<dt>Gate set</dt><dd>X, CNOT, AND, AND_UNC</dd>"
             f"<dt>Costing</dt><dd><code>AND</code> (forward Gidney 4-T on clean target): +1 <code>and_count</code>, +1 layer <code>and_depth</code>. "
             f"<code>AND_UNC</code> (measurement-assisted uncomputation with classically controlled CZ fix-up): 0 <code>and_count</code>, +0 layers <code>and_depth</code> (synchronizes operand layers). "
             f"<code>CNOT</code>/<code>X</code>: 0 <code>and_count</code> (<code>X</code> adds 0 depth; <code>CNOT</code> synchronizes layers). "
             f"<code>and_count</code> is a measurement-assisted Toffoli/4 cost, not unitary T-count. "
             f"Exhaustive basis-state simulation proves superposition correctness because X/CNOT permute basis states, clean-target <code>AND</code> adds no phase, and <code>AND_UNC</code> measurement phase cancels on basis states.</dd>"
             f"<dt>Significance rule</dt><dd>eps-dominance ({esc(bar)}): no prior significance-frontier point within "
             f"{esc(bar)} on all three axes, weakly dominates at least one point, and cuts at least one axis by "
             f"{esc(bar)}</dd>"
             "</dl></section>")
    P.append("<h2 id=frontier>Pareto frontier</h2>")
    if frontier_entries:
        P.append(table_head(axes, rel, show_circuit_metrics=False)
                 + "".join(entry_row(e, rel, axes=axes, show_circuit_metrics=False) for e in frontier_entries)
                 + "</tbody></table>")
        anc_budgets = sorted({(e["receipt"].get("resources") or {}).get("ancillas", 0) for e in frontier_entries})
        if len(anc_budgets) > 1:
            P.append("<h3>Ancilla budget cells</h3><p>One cell per distinct ancilla count appearing on the frontier.</p>")
            P.append("<table class=board><thead><tr><th class=num>Ancillas &le;</th><th>Entries on cell frontier</th></tr></thead><tbody>")
            for k in anc_budgets:
                in_cell = [e for e in frontier_entries if (e["receipt"].get("resources") or {}).get("ancillas", 0) <= k]
                links = ", ".join(f"<a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a>" for e in in_cell)
                P.append(f"<tr><td class=num>{k:,}</td><td>{links}</td></tr>")
            P.append("</tbody></table>")
    else:
        P.append("<p>No passing entries yet.</p>")
    P.append(cost_scatter(all_entries, tb.get("frontier") or [], axes, rel))
    P.append("<h2 id=entries>Entries</h2>")
    tags = sorted({t for e in all_entries for t in _entry_tags(e)})
    vocab = suite.get("method_tags") or {}
    if tags:
        P.append(_filter_bar("data-tags", "method tag", [(t, vocab.get(t, t)) for t in tags]))
    regimes = sorted({_regime(e) for e in all_entries if _regime(e)})
    if len(regimes) > 1:
        P.append(_filter_bar("data-regime", "regime", [(r, REGIMES.get(r, r)) for r in regimes]))
    P.append(table_head(axes, rel, show_tags=True, show_circuit_metrics=False)
             + "".join(entry_row(e, rel, axes=axes, show_tags=True, show_circuit_metrics=False) for e in all_entries)
             + "</tbody></table>")
    P.append(TAG_FILTER_SCRIPT)
    P.append(_close(rel))
    return "\n".join(P)


# Documented cap-driven method exclusions from research/OPEN_PROBLEMS.md (issue #529).
# Keyed by substring match on task_id so revised or sibling task ids are also annotated transparently.
DOCUMENTED_CAP_EXCLUSIONS = (
    ("n2-", "The 2-ancilla dense-op cap (680; 730 before suite 0.13.0) is below the 1,406–1,446 needed by general layered baselines (research/OPEN_PROBLEMS.md)."),
    ("schwinger-truncated-100q-t0.38", "Bound-checked work cap (60M) admits only low expansion orders (order 4) within the runner budget."),
)

CAP_NEAR_BINDING = 0.80


def _dense_cap_for_ancillas(task, ancillas):
    cap = task.get("max_dense_ops")
    if isinstance(cap, int) and not isinstance(cap, bool):
        return cap
    if isinstance(cap, list) and cap:
        idx = ancillas if isinstance(ancillas, int) and 0 <= ancillas < len(cap) else len(cap) - 1
        val = cap[idx]
        return val if isinstance(val, int) and not isinstance(val, bool) else None
    return None


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def task_cap_headroom(tb, near_threshold=CAP_NEAR_BINDING):
    """Compute cap utilization, headroom, near-binding status and documented method exclusions for one task."""
    task = tb.get("task") or {}
    tid = task.get("id", "")
    all_entries = list(tb.get("baselines") or []) + list(tb.get("submissions") or [])
    ents = {e["id"]: e for e in all_entries}
    frontier_ids = list(tb.get("frontier") or [])

    caps = {}
    for k in ("max_gates", "max_dense_ops", "max_terms", "max_work", "max_ancillas",
              "max_qubits", "max_operations", "max_label_bits", "max_ops"):
        if k in task and task[k] is not None:
            caps[k] = task[k]

    metrics = {}
    max_util = None

    def _record(metric_name, used, cap):
        nonlocal max_util
        if not (_is_int(used) and _is_int(cap) and cap > 0):
            return
        util = used / cap
        headroom = cap - used
        cur = metrics.get(metric_name)
        if cur is None or util > cur["utilization"]:
            metrics[metric_name] = {
                "used": used,
                "cap": cap,
                "headroom": headroom,
                "utilization": round(util, 4),
            }
        if max_util is None or util > max_util:
            max_util = util

    for sid in frontier_ids:
        e = ents.get(sid)
        if not e:
            continue
        r = e.get("receipt") or {}
        if not r.get("passed"):
            continue
        res = r.get("resources") or {}
        be_info = r.get("block_encoding") or {}
        be_struct = be_info.get("structure") or {}
        arith_info = r.get("arithmetic") or {}
        if "max_gates" in caps and _is_int(res.get("total_gates")):
            _record("gates", res["total_gates"], caps["max_gates"])
        if "max_dense_ops" in caps:
            used_dense = res.get("dense_ops")
            if not _is_int(used_dense):
                used_dense = r.get("dense_ops")
            dcap = _dense_cap_for_ancillas(task, res.get("ancillas"))
            if _is_int(used_dense) and _is_int(dcap):
                _record("dense_ops", used_dense, dcap)
        if "max_terms" in caps:
            used_terms = res.get("terms")
            if not _is_int(used_terms) and not res.get("blocks"):
                rotations, steps = res.get("rotations"), res.get("steps")
                if _is_int(rotations) and _is_int(steps) and steps > 0 and rotations % steps == 0:
                    used_terms = rotations // steps
            if _is_int(used_terms):
                _record("terms", used_terms, caps["max_terms"])
        if "max_work" in caps:
            used_work = r.get("bound_work")
            if _is_int(used_work):
                _record("work", used_work, caps["max_work"])
        if "max_qubits" in caps:
            used_qubits = res.get("logical_qubits") if _is_int(res.get("logical_qubits")) else arith_info.get("qubits")
            if _is_int(used_qubits):
                _record("qubits", used_qubits, caps["max_qubits"])
        if "max_operations" in caps and _is_int(res.get("operations")):
            _record("operations", res["operations"], caps["max_operations"])
        if "max_label_bits" in caps and _is_int(be_struct.get("label_bits")):
            _record("label_bits", be_struct["label_bits"], caps["max_label_bits"])
        if "max_ops" in caps and _is_int(arith_info.get("op_count")):
            _record("ops", arith_info["op_count"], caps["max_ops"])

    exclusions = []
    design_notes = []
    if task.get("max_ancillas") == 0:
        design_notes.append("Ancilla cap is 0: ancilla-assisted and Hamming-weight phasing methods do not apply.")
    for needle, note in DOCUMENTED_CAP_EXCLUSIONS:
        if needle in tid.lower():
            exclusions.append(note)

    return {
        "task_id": tid,
        "caps": caps,
        "frontier_peak": metrics,
        "max_utilization": round(max_util, 4) if max_util is not None else None,
        "near_binding": bool(max_util is not None and max_util >= near_threshold),
        "exclusions": exclusions,
        "design_notes": design_notes,
    }


def cap_pressure_report(board, near_threshold=CAP_NEAR_BINDING):
    """Machine-readable cap-pressure and method-exclusion report across all tasks (for stats.json)."""
    tasks_out = {}
    near_binding = []
    excluded = []
    for tid, tb in sorted((board.get("tasks") or {}).items()):
        info = task_cap_headroom(tb, near_threshold=near_threshold)
        tasks_out[tid] = info
        if info["near_binding"]:
            near_binding.append(tid)
        if info["exclusions"]:
            excluded.append(tid)
    return {
        "near_binding_threshold": near_threshold,
        "near_binding_tasks": near_binding,
        "method_exclusion_tasks": excluded,
        "tasks": tasks_out,
    }


def cap_headroom_html(tb, near_threshold=CAP_NEAR_BINDING):
    """Concise Cap headroom section rendered on each task page."""
    info = task_cap_headroom(tb, near_threshold=near_threshold)
    parts = ["<h2 id=cap-headroom>Cap headroom</h2>"]
    peak = info["frontier_peak"]
    if peak:
        labels = {"gates": "Gates", "dense_ops": "Dense ops", "terms": "Terms", "work": "Bound work",
                  "qubits": "Qubits", "operations": "Operations", "label_bits": "Label bits", "ops": "Ops"}
        rows = "".join(
            f"<tr><td data-label=Cap>{labels.get(k, esc(k))}</td>"
            f"<td class=num data-label='Frontier peak'>{num(v['used'])}</td>"
            f"<td class=num data-label=Cap>{num(v['cap'])}</td>"
            f"<td class=num data-label=Headroom>{num(v['headroom'])}</td>"
            f"<td class=num data-label=Utilization>{v['utilization'] * 100:.1f}%</td></tr>"
            for k, v in sorted(peak.items())
        )
        parts.append("<table class=board><thead><tr><th>Cap</th><th class=num>Frontier peak</th>"
                     "<th class=num>Cap</th><th class=num>Headroom</th><th class=num>Utilization</th></tr></thead>"
                     f"<tbody>{rows}</tbody></table>")
    else:
        cap_bits = ", ".join(f"{esc(k)}: {esc(v)}" for k, v in sorted(info["caps"].items()))
        parts.append(f"<p>Configured caps: {cap_bits or 'none'}. No frontier utilization figures reported in receipts.</p>")
    if info["near_binding"]:
        parts.append(f"<p class=note><b>Near-binding cap:</b> at least one frontier entry uses "
                     f"&ge;{near_threshold * 100:.0f}% of a verifier cap.</p>")
    if info["exclusions"]:
        items = "".join(f"<li>{esc(x)}</li>" for x in info["exclusions"])
        parts.append(f"<p><b>Method exclusions from caps:</b></p><ul>{items}</ul>")
    if info["design_notes"]:
        items = "".join(f"<li>{esc(x)}</li>" for x in info["design_notes"])
        parts.append(f"<p><b>Task design notes:</b></p><ul>{items}</ul>")
    return "".join(parts)


BOUND_TIGHTNESS_PATH = ROOT / "calibration" / "bound_tightness.json"


def bound_quality_html(task, path=BOUND_TIGHTNESS_PATH):
    """Bound-tightness calibration summary for a task checked by a commutator bound (#523)."""
    if task.get("check") != "bound":
        return ""
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    row = next((t for t in data.get("tasks", []) if t.get("task_id") == task.get("id")), None)
    if row is None:
        return ("<h2 id=bound-quality>Bound quality</h2>"
                "<p class=note><b>Missing calibration:</b> this bound-checked task has no entry in "
                "<code>calibration/bound_tightness.json</code>.</p>")
    pw = row.get("patch_windows")
    pw_text = f"{pw['shape']}, width {pw['width']}" if isinstance(pw, dict) else "none"
    order = row.get("reference_formula_expansion_order", row.get("max_expansion_order"))
    ratio = row.get("bound_over_exact_ratio", row.get("exact_vs_bound_ratio"))
    if row.get("ratio_status") == "channel_check":
        ratio_text = "channel check (no matched half-diamond measurement yet)"
    else:
        ratio_text = (esc(ratio) if ratio else "unknown (no matched small-instance measurement)")
    ref = row.get("reference_note")
    src_date = row.get("ratio_source_date")
    if ref:
        date_html = f" ({esc(src_date)})" if src_date else ""
        source_html = f"<a href='{REPO}/{esc(ref)}'>{esc(ref)}</a>{date_html}"
    else:
        source_html = "none"
    return (
        "<h2 id=bound-quality>Bound quality</h2>"
        "<p>Rankings on this task use a certified commutator bound, not exact error.</p>"
        "<dl class=facts>"
        f"<dt>Bound / exact ratio</dt><dd>{ratio_text}</dd>"
        f"<dt>Ratio source</dt><dd>{source_html}</dd>"
        f"<dt>Patch windows</dt><dd>{esc(pw_text)}</dd>"
        f"<dt>Reference expansion order</dt><dd>{esc(order)}</dd>"
        "</dl>"
    )


STEP_CLIFF_NOTES = {
    "molecular-evolution.beh2-stretched-10q-uncontrolled-t0.48-eps1e-3": (
        "one-step floor dominates the frontier",
        "2026-12-26-beh2-10q-pilot",
    ),
    "molecular-evolution.lih-8q-controlled-t0.63-eps1e-3": (
        "one-step floor on controlled LiH",
        "2026-12-24-baseline-headroom",
    ),
    "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3": (
        "one whole step is about 1/6 to 1/7 of total T-count",
        "2026-12-25-family-fitted-splitting-pilot",
    ),
}


def step_context(tb, ents, rel=""):
    """Step counts and formula-bound context for frontier formula entries (and known cliff tasks)."""
    tid = tb["task"]["id"]
    rows = []
    for sid in tb["frontier"]:
        e = ents.get(sid)
        if not e:
            continue
        r = e.get("receipt") or {}
        err = r.get("error") or {}
        res = r.get("resources") or {}
        steps = err.get("steps")
        if not isinstance(steps, int) or steps <= 0:
            steps = res.get("steps")
        if isinstance(steps, int) and steps > 0:
            details = []
            t_count = res.get("t_count")
            if isinstance(t_count, int):
                details.append(f"{t_count / steps:,.0f} T/step")
            fb, eps = err.get("formula_bound"), err.get("epsilon_target")
            if _real(fb) and _real(eps) and eps > 0:
                details.append(f"formula bound {fb / eps:.2f}&epsilon;")
            suffix = f" ({', '.join(details)})" if details else ""
            rows.append(
                f"<li><a href='{rel}entries/{esc(sid)}.html'>{esc(sid)}</a>: "
                f"<b>{steps}</b> step{'s' if steps != 1 else ''}{suffix}</li>"
            )
    cliff = STEP_CLIFF_NOTES.get(tid)
    if not rows and not cliff:
        return ""
    parts = ["<h2 id=steps>Step counts &amp; rounding sensitivity</h2>"]
    if cliff:
        reason, slug = cliff
        parts.append(
            f"<p class=note><b>Step-count cliff:</b> {esc(reason)}. "
            f"See <a href='{fieldnote_href(slug, rel)}'>fieldnotes/{esc(slug)}.md</a>.</p>"
        )
    if rows:
        parts.append("<ul>" + "".join(rows) + "</ul>")
    parts.append(
        "<p class=small>See <a href='%s/research/STEP_SENSITIVITY.md'>research/STEP_SENSITIVITY.md</a> " % REPO
        + "for the certified formula bound at <code>steps &minus; 1</code> across tasks.</p>"
    )
    return "\n".join(parts)


def task_page(board, tid):
    tb = board["tasks"][tid]
    task = tb["task"]
    if site_block.is_block_encoding(task):
        return block_task_page(board, tid)
    if is_arithmetic(task):
        return arith_task_page(board, tid)
    suite = board["suite"]
    status = suite.get("status")
    rel = "../"
    axes = _task_axes(task)
    all_entries = tb["baselines"] + list(reversed(tb["submissions"]))
    ents = {e["id"]: e for e in all_entries}
    P = _shell(task_title(task), f"tasks/{tid}.html", problem_lead([task]) or prose(task["description"]), status, rel,
               description=task_description(tb), sub=tid)
    P.append(task_strip(board, tb, rel))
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
    worked = cheapest_reference({"baselines": tb["baselines"], "submissions": []}, axes, general_only=False)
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
    pl_notes = pauli_layer_matches(all_entries)
    P.append(f"<h2 id=frontier>{term('pareto-frontier', 'Pareto frontier', rel)}</h2><p>{lower_is_better(axes)} No listed entry is at least as good on all of "
             f"{axis_name(axes[0])}, {axis_name(axes[1])} and ancillas and better on one. Ties are co-records.</p>")
    P.append(table_head(axes, rel) + "".join(entry_row(ents[s], rel, axes=axes, pauli_layer_note=pl_notes.get(s, "")) for s in tb["frontier"]) + "</tbody></table>")
    if task["role"] == "scored":
        P.append(reference_comparison(tb, axes, rel))
    P.append(general_frontier_section(tb, ents, axes, rel))
    P.append(cost_scatter(all_entries, tb["frontier"], axes, rel))
    P.append(ancilla_budgets(tb, ents, axes, rel))
    P.append(cap_headroom_html(tb))
    P.append(bound_quality_html(task))
    P.append(step_context(tb, ents, rel))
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
    P.append(table_head(axes, rel, show_tags=True) + "".join(entry_row(e, rel, axes=axes, show_tags=True, pauli_layer_note=pl_notes.get(e["id"], "")) for e in all_entries) + "</tbody></table>")
    if present_tags or present_regimes:
        P.append(TAG_FILTER_SCRIPT)
    P.append(_close(rel, copy_id=True))
    return "\n".join(P)


# ---- The block-encoding track (issue 381) ----

def block_note(rel=""):
    """The note on measurement that every summary and page of the block-encoding track carries."""
    return (f"<p class=note id=no-measurement><b>No measurement.</b> "
            f"{site_purpose.render(site_block.MEASUREMENT_NOTE, rel)}</p>")


def block_entry_row(e, rel="", *, show_tags=False):
    """One entry of a block-encoding task as a table row: the ranked figures, then those shown and not ranked."""
    r = e["receipt"]
    res, error = r.get("resources") or {}, r.get("error") or {}
    env = e["envelope"]
    authors = env.get("authors") if isinstance(env.get("authors"), list) else []
    tags = _entry_tags(e)
    bound, delta = error.get("achieved_error"), error.get("delta_target")
    ratio = f"{bound / delta:.3f}" if _real(bound) and _real(delta) and delta else ""
    badges = badge_chips(e)
    lvl_cell = level_chip(e) + (f" {badges}" if badges else "")
    bcls = e.get("baseline_class") or ""
    tag_attr = (f" data-tags='{esc(' '.join(tags))}' data-regime='{_regime(e)}'"
                + (f" data-baseline-class='{esc(bcls)}'" if bcls else "")) if show_tags else ""
    tag_cell = (f"<td data-label='Method tags'><span>{''.join(f'<span class=tagpill>{esc(t)}</span>' for t in tags) or '-'}</span></td>"
                if show_tags else "")
    meas = site_block.measurement_assisted_estimate(res)
    meas_val = site_block.figure("t_per_use", meas["t_per_use_meas_eq"]) if meas is not None else ""
    return (f"<tr{tag_attr}>"
            f"<td data-label=Entry><a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a> {source_chip(e)}{baseline_class_chip(e)}</td>"
            f"<td data-label=Level><span>{lvl_cell}</span></td>"
            + "".join(f"<td class=num data-label='{site_block.AXIS_LABEL[a]}'>{site_block.figure(a, res.get(a))}</td>"
                      for a in frontier.BLOCK_AXES)
            + "".join(f"<td class='num unranked' data-label='{site_block.UNRANKED_LABEL[a]}, not ranked'>"
                      f"{site_block.figure(a, res.get(a))}</td>" for a in site_block.UNRANKED)
            + f"<td class='num unranked' data-label='T per use (meas. eq.), not ranked'>{meas_val}</td>"
            + f"<td class=num data-label='Certified bound / delta'>{ratio}</td>{tag_cell}"
            f"<td data-label=Authors><span>{authors_compact([str(a) for a in authors])}</span></td></tr>")


def block_table_head(rel="", *, show_tags=False):
    """The head of a table of block_entry_row rows."""
    unranked = "".join(f"<th class='num unranked' title='{esc(site_block.UNRANKED_HINT[a])}'>"
                       f"{site_block.UNRANKED_LABEL[a]}<br><small>not ranked</small></th>" for a in site_block.UNRANKED)
    unranked += ("<th class='num unranked' title='unranked figure: t_per_use minus 4 T per AND_UNC operation "
                 "reported in the receipt (unitary AND_UNC replaced by measurement + Clifford fix-up at 0 T; "
                 "forward ANDs and non-AND T gates unchanged)'>"
                 "T (meas. eq.)<br><small>not ranked</small></th>")
    return (f"<table class='board entries'{' data-filterable' if show_tags else ''}><thead><tr><th>Entry</th>"
            f"<th>{term('level', 'Level', rel)}</th>"
            + "".join(f"<th class=num>{site_block.AXIS_LABEL[a]}</th>" for a in frontier.BLOCK_AXES) + unranked
            + "<th class=num title='the certified upper bound on the encoding error, over the task&#39;s &delta;'>"
            "Bound / &delta;</th>" + ("<th>Method tags</th>" if show_tags else "") + "<th>Authors</th></tr></thead><tbody>")


def _real(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def qubit_budgets(tb, ents, rel=""):
    """The frontier under each budget of logical qubits that a passed entry uses, where it is not the task's own.

    A block-encoding task has no ancilla cap, and its qubit counts run to hundreds, so its cells are the counts the
    entries use (site_data.qubit_cells), not every count up to a cap. Consecutive budgets with one frontier are shown
    once, under the largest of them.
    """
    groups = []
    for k, ids in sorted(tb["cells"].items()):
        if groups and groups[-1][2] == ids:
            groups[-1][1] = k
        else:
            groups.append([k, k, ids])
    own = [g for g in groups if g[2] != tb["frontier"]]
    if not own:
        return ""
    P = ["<h2>By qubit budget</h2><p>The frontier among the entries with at most so many logical qubits, at each count "
         "that an entry uses, where it differs from the task's own. Under the significance bar an entry is measured only "
         "against entries that use no more qubits.</p>"]
    for lo, hi, ids in own:
        P.append(f"<h3>At most {count(hi, 'logical qubit', 'logical qubits')}</h3>" + block_table_head(rel)
                 + "".join(block_entry_row(ents[s], rel) for s in ids) + "</tbody></table>")
    return "".join(P)


def _block_details(task, tid, rel):
    """The task's own words and files, folded away as on the other tasks' pages."""
    source = task.get("hamiltonian_source")
    rows = [("In the suite's words", prose(task["description"])),
            ("Scenario", prose(task.get("scenario") or "none stated"))]
    if "electrons" in task:
        rows.append(("Electrons", f"N<sub>0</sub> = {esc(task['electrons'])}"))
    rows.extend([
            ("Encoding error", f"&delta; = {site_block.format_energy(task['delta'], task)}"),
            ("QPE uses", site_block.qpe_uses_text(task)),
            ("Track", esc(task["track"]))])
    if isinstance(source, str):
        rows.append(("Integrals", f"<a href='{REPO}/{esc(source)}'>{esc(source)}</a>, which the task file copies inline"))
    elif isinstance(task.get("data_sha256"), str):
        sha = task["data_sha256"]
        blobs = json.loads((ROOT / "suite" / "blobs.json").read_text(encoding="utf-8")).get("blobs", [])
        pin = next((b for b in blobs if b.get("sha256") == sha), None)
        if pin and pin.get("url"):
            size = f"{pin['size'] / 1e6:.1f} MB" if isinstance(pin.get("size"), int) else "pinned size"
            rows.append(("Integrals", f"<a href='{esc(pin['url'])}'>pinned data blob</a> "
                         f"(<code>{esc(sha[:12])}&hellip;</code>, {esc(size)}), listed in "
                         f"<a href='{REPO}/suite/blobs.json'>suite/blobs.json</a>"))
        else:
            rows.append(("Integrals", f"pinned data blob <code>{esc(sha[:12])}&hellip;</code> in "
                         f"<a href='{REPO}/suite/blobs.json'>suite/blobs.json</a>"))
    rows.append(("Task file", f"<a href='{REPO}/suite/tasks/{esc(tid)}.json'>suite/tasks/{esc(tid)}.json</a>, which is "
                 "binding"))
    return ("<details class=more><summary>Electrons, encoding error, the integrals and the task file</summary>"
            "<dl class=facts>" + "".join(f"<dt>{n}</dt><dd>{t}</dd>" for n, t in rows) + "</dl></details></section>")


def block_task_page(board, tid):
    """The page of a block-encoding task: the problem, then its frontier on alpha x T per use, T-depth and qubits."""
    tb = board["tasks"][tid]
    task = tb["task"]
    status = board["suite"].get("status")
    rel = "../"
    axes = frontier.BLOCK_AXES
    all_entries = tb["baselines"] + list(reversed(tb["submissions"]))
    ents = {e["id"]: e for e in all_entries}
    lead = esc(site_block.lead(task) or task["description"])
    P = _shell(task_title(task), f"tasks/{tid}.html", lead, status, rel, sub=tid)
    if task["role"] == "scored":
        P.append("<section class=figstrip aria-label='Leader'><p>"
                 f"{leader_strip_line(tb, rel, fmt=lambda v: site_block.figure(axes[0], v))}</p></section>")
    P.append(block_note(rel))
    worked = cheapest_reference({"baselines": tb["baselines"], "submissions": []}, axes, general_only=False)
    picture = site_pictures.figure(task)
    P.append(site_block.block(task, best=best_so_far(tb, axes, rel), worked_entry=worked[axes[0]]["id"] if worked else None,
                              rel=rel, picture=picture, purpose=site_purpose.rows([task], rel=rel)))
    P.append(_block_details(task, tid, rel))
    P.append(f"<h2 id=frontier>{term('pareto-frontier', 'Pareto frontier', rel)}</h2><p>{lower_is_better(axes)} No listed "
             "entry is at least as good on all three and better on one. Ties are co-records. &alpha;, T per use and the "
             "uses of U that phase estimation needs, &pi; &alpha; / (2 &epsilon;<sub>QPE</sub>) with the task's target "
             f"accuracy &epsilon;<sub>QPE</sub> = {esc(site_block.with_units(task['qpe']['target_accuracy'], task))}, are shown in grey and are not ranked. "
             "The error is the certified upper bound on &#8214;&alpha; B &minus; A&#8214;, over &delta;: the circuit may be "
             "better than it says, and the bound is never ranked.</p>")
    P.append(block_table_head(rel) + "".join(block_entry_row(ents[s], rel) for s in tb["frontier"]) + "</tbody></table>")
    if task["role"] == "scored":
        P.append(reference_comparison(tb, axes, rel))
    P.append(general_frontier_section(tb, ents, axes, rel, block=True))
    P.append(cost_scatter(all_entries, tb["frontier"], axes, rel))
    P.append(qubit_budgets(tb, ents, rel))
    P.append(progress(board, tb, axes))
    vocab = board["suite"].get("method_tags") or {}
    present_tags = sorted({t for e in all_entries for t in _entry_tags(e) if t in vocab})
    P.append("<h2 id=entries>All entries</h2>")
    if not all_entries:
        P.append("<p>No entry and no baseline yet.</p>")
    if present_tags:
        P.append(_filter_bar("data-tags", "method tag", [(t, vocab[t]) for t in present_tags]))
    present_regimes = [r for r in REGIMES if any(_regime(e) == r for e in all_entries)]
    if present_regimes == ["baseline"]:
        present_regimes = []
    if present_regimes:
        P.append(_filter_bar("data-regime", "self-reported regime", [(r, REGIMES[r]) for r in present_regimes]))
    P.append(block_table_head(rel, show_tags=True) + "".join(block_entry_row(e, rel, show_tags=True) for e in all_entries)
             + "</tbody></table>")
    if present_tags or present_regimes:
        P.append(TAG_FILTER_SCRIPT)
    P.append(_close(rel, copy_id=True))
    return "\n".join(P)


# How an entry's page names the figures of a block-encoding receipt that FIELD has not, or names otherwise.
BLOCK_FIELD = {
    "alpha_x_t": ("\u03b1 \u00d7 T per use", "ranked"),
    "t_depth": ("T-depth", "ranked"),
    "logical_qubits": ("Logical qubits", "ranked: the system and every other qubit"),
    "alpha": ("\u03b1", "the declared normalisation, not ranked"),
    "t_per_use": ("T per use", "T gates in one use of U, the phase gradient state left out; not ranked"),
    "qpe_uses": ("QPE uses", "\u2248 \u03c0 \u03b1 / (2 \u03b5_QPE) uses of U for QPE to the task's target accuracy; "
                 "not ranked"),
    "gradient_t_count": ("Phase gradient T", "T gates of the phase gradient state, which one copy serves for every use"),
    "t_count": ("T-count", "T per use plus the phase gradient state"),
    "and_gadgets": ("Logical ANDs", "AND and AND_UNC operations combined, 4 T each unitarily"),
    "and_unc_gadgets": ("Logical AND uncomputations", "AND_UNC operations, 4 T each unitarily (0 T with measurement-assisted uncomputation)"),
    "expanded_gates": ("Expanded gates", "of the Clifford+T circuit the gate list expands to"),
    "operations": ("Operations", "of the gate list, before expansion"),
    "delta_target": ("Target \u03b4", "in Hartree"),
    "achieved_error": ("Certified bound", "a proven upper bound on \u2016\u03b1B \u2212 A\u2016, not the error itself"),
    "certified": ("Certified", "the error is a proven upper bound, not a simulated value"),
    "leakage": ("Leakage", "out of the block; at most \u03b4 too"),
    "operator_error": ("Operator part", "of the bound"),
    "word_error": ("Rotation part", "of the bound: the Clifford+T words"),
    "pg_error": ("Phase gradient part", "of the bound"),
    "rounding": ("Rounding", "proven allowance for floating-point rounding"),
    "form": ("Form", "how the operator was compared: Majorana strings or fermion operators"),
    "mpmath_recheck": ("Rechecked in mpmath", "the final comparison done again at 128 bits"),
}


def _block_value(k, v):
    if k in ("alpha_x_t", "alpha"):
        return site_block.figure(k, v)
    if k == "mpmath_recheck" and isinstance(v, dict):
        return (("passed" if v.get("passed") else "failed") + (f", bound {sci(v['bound'])}" if _real(v.get("bound")) else ""))
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return sci(v)
    return num(v)


def block_field_list(fields):
    rows = []
    for k, v in fields.items():
        label, hint = BLOCK_FIELD.get(k) or FIELD.get(k, (k, ""))
        rows.append(f"<dt>{esc(label)}</dt><dd>{_block_value(k, v)}"
                    + (f" <span class=hint>{esc(hint)}</span>" if hint else "") + "</dd>")
    return "<dl class=facts>" + "".join(rows) + "</dl>"


def block_entry_sections(r, rel="../"):
    """The verified figures, the certified error and the checked declaration of a block-encoding entry."""
    res = r.get("resources") or {}
    order = [*frontier.BLOCK_AXES, *site_block.UNRANKED]
    shown = {k: res[k] for k in order if k in res} | {k: v for k, v in res.items() if k not in order}
    P = ["<h2>Verified resources</h2>" + block_field_list(shown)]
    if r.get("error"):
        P.append("<h2>Certified error</h2>" + block_field_list(r["error"]))
    be = r.get("block_encoding") or {}
    declared = be.get("declared") if isinstance(be.get("declared"), dict) else {}
    rows = []
    if be.get("entry_form"):
        rows.append(("Form", "a recipe, built into a gate list by the verifier" if be["entry_form"] == "recipe"
                     else "a gate list" if be["entry_form"] == "gates" else esc(be["entry_form"])))
    if declared.get("family"):
        rows.append(("Family", f"{esc(declared['family'])} <span class=hint>a label only: it enters no verdict or figure</span>"))
    if "shift_at_electrons" in declared:
        rows.append(("Shift on the sector", f"f(N<sub>0</sub>) = {esc(declared['shift_at_electrons'])} Ha"))
    if be.get("built_sha256"):
        rows.append(("Built gate list", f"SHA-256 <code>{esc(be['built_sha256'])}</code>"))
    if rows:
        P.append("<h2>Declared in the circuit file</h2><p>The declaration sits in the hashed file. &alpha; and the shift "
                 "enter the bound, so a wrong one fails the check.</p><dl class=facts>"
                 + "".join(f"<dt>{n}</dt><dd>{t}</dd>" for n, t in rows) + "</dl>")
    P.append(block_note(rel))
    return "".join(P)


def _advances_at(sig):
    return "; ".join(f"{axis_name(axis)} at {', '.join(map(str, sizes))} qubits" for axis, sizes in sig["advances_at"].items())


def _advances_by(sig):
    """The axes an entry advanced, as HTML: a name such as T-count does not break at its hyphen."""
    return ", ".join(f"<span class=nobr>{esc(axis_name(axis))}</span>"
                     for axis in sig.get("advances_by") or [])


def _axis_label(axis):
    if axis in site_block.AXIS_LABEL:
        return site_block.AXIS_LABEL[axis]
    name = axis_name(axis)
    return name[0].upper() + name[1:]


def _task_axes(task):
    if site_block.is_block_encoding(task):
        return frontier.BLOCK_AXES
    if is_arithmetic(task):
        return frontier.ARITHMETIC_AXES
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
            f"<a href='{fieldnote_href(slug, rel)}'>fieldnotes/{slug}.md</a>. Fourth-order steps were not tried with these "
            "compilers. They need fewer steps, so they may fit.</p>")


def family_page(board, fid):
    """A family: its members, cost against size on each ranked axis, and every entry's figures at every size."""
    fb = board["families"][fid]
    family = fb["family"]
    rel = "../"
    axes = _family_axes(family)
    scored = {m["size"]: m["scored"] for m in family["members"]}
    sizes = sorted(scored)
    lead = problem_lead([m["task"] for m in family["members"]], family=True) or prose(family["description"])
    P = _shell(family_title(family), f"families/{fid}.html", lead, board["suite"].get("status"), rel,
               description=f"{family_title(family)}: {plain(lead)}", sub=fid)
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
    # Who leads at each scored size, on the family's first ranked axis; a draft takes no entries.
    open_ = family["status"] != "draft"
    tops = {n: leader(fb, n) for n in sizes if scored[n]} if open_ else {}
    if open_ and not any(tops.values()):  # only baselines: the chip once, and no column of them
        P.append(f"<p>{OPEN_CHIP}</p>")
        open_ = False
    elif open_:
        P.append(f"<p>The leader at a scored size is the submitted entry with the lowest {frontier.AXIS_NAME[axes[0]]} there, "
                 "the first merged on a tie; baselines lead nothing.</p>")

    def lead_cell(m):
        if m["size"] not in tops:
            return "-"
        e = tops[m["size"]]
        return OPEN_CHIP if e is None else f"<span class=leader>{authors_html(_authors_of(e))}</span>"
    P.append("<table class=board><thead><tr><th>Member</th><th class=num>Qubits</th><th>Scored</th>"
             + ("<th>Leader</th>" if open_ else "") +
             "<th class=num>Pauli terms</th><th class=num>Ancilla cap</th><th class=num>Dense-op cap</th><th>Task file</th></tr></thead><tbody>"
             + "".join(f"<tr><td data-label=Member>{esc(m['label'])}</td><td class=num data-label=Qubits>{m['size']}</td>"
                       f"<td data-label=Scored>{'yes' if m['scored'] else 'no, shown only'}</td>"
                       + (f"<td data-label=Leader>{lead_cell(m)}</td>" if open_ else "") +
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
            if axis == "ancillas" and all(figures[s["id"]][n][axis] == 0 for s in series for n in sizes):
                P.append("<h3>Ancillas</h3><p>Every circuit uses no ancillas at every size.</p>")
                continue
            for s in series:
                s["points"] = [(n, figures[s["id"]][n][axis]) for n in sizes]
            P.append(f"<h3>{_axis_label(axis)}</h3>" + chart_box(
                size_chart_svg(series, axis, _axis_label(axis), scored),
                size_chart_table(series, _axis_label(axis), scored)))

    if family["status"] != "draft":
        P.append(progress(board, fb, axes, sizes=[n for n in sizes if scored[n]]))
    ents = {e["id"]: e for e in fb["baselines"] + fb["submissions"]}
    P.append(general_frontier_section(fb, ents, axes, rel, family=True))
    P.append("<h2>Entries</h2>" + compiler_reference(family, rel))
    everyone = fb["baselines"] + list(reversed(fb["submissions"]))
    if not everyone:
        P.append("<p>No entries yet.</p>")
    else:
        short_labels = {"t_count": "T", "t_depth": "depth", "ancillas": "anc", "rz_count": "RZ", "rz_depth": "RZ depth"}

        def metric_label(a):
            return short_labels.get(a, _axis_label(a))

        short = ", ".join(metric_label(a) for a in axes)
        P.append(f"<p>Each cell lists {short} stacked on separate lines. An entry is a record when no other entry is at "
                 "least as good on every axis at every scored size and better on one, so it can be a record by leading "
                 "at one size only. A size is in bold where the entry is on that size's own frontier.</p>")
        P.append("<table class=board><thead><tr><th>Entry</th><th>Level</th><th>Leads at</th>"
                 + "".join(f"<th class=num>{n} qubits{'' if scored[n] else ' (not scored)'}</th>" for n in sizes)
                 + "<th>Authors</th></tr></thead><tbody>")
        lead = leading_sizes(fb)

        def metric_cell(eid, n):
            if eid not in figures:
                return "-"
            rows = "".join(
                f"<span class=mrow><span class=mlbl>{esc(metric_label(a))}</span>"
                f"<span class=mval>{num(figures[eid][n][a])}</span></span>"
                for a in axes
            )
            return f"<span class=mstack>{rows}</span>"

        for e in everyone:
            at = lead.get(e["id"], [])
            authors = e["envelope"].get("authors") if isinstance(e["envelope"].get("authors"), list) else []
            cells = "".join(
                f"<td class='num{' lead' if n in at else ''}' data-label='{n} qubits{'' if scored[n] else ' (not scored)'}'>"
                + metric_cell(e["id"], n) + "</td>"
                for n in sizes)
            P.append(f"<tr><td data-label=Entry><a href='{entry_href(e['id'], rel)}'>{esc(e['id'])}</a> {source_chip(e)}</td>"
                     f"<td data-label=Level><span>{level_chip(e)}</span></td>"
                     f"<td data-label='Leads at'>{', '.join(map(str, at)) + ' qubits' if at else '-'}</td>{cells}"
                     f"<td data-label=Authors><span>{authors_compact([str(a) for a in authors]) if authors else '-'}</span></td></tr>")
        P.append("</tbody></table>")
    P.append(_close(rel, copy_id=True))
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


def references_html(sid, refs, rel=""):
    """The `provenance.references` of entry `sid` as links: arXiv and DOI items to arxiv.org and doi.org, refs.bib
    keys to the References page. A value check_authorship.py would refuse, such as a key refs.bib lacks, fails the
    build rather than being shown as if it were a citation."""
    why = references.problem(refs, {r["key"] for r in REFS})
    if why:
        raise ValueError(f"submissions/{sid}/submission.json: {why}")
    return ", ".join(f"<a href='{safe_url(references.href(ref, rel))}'>{esc(ref)}</a>" for ref in refs)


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
    P = _shell(sid, f"entries/{sid}.html", lead, status, rel, description=entry_description(board, e))
    badges = badge_chips(e)
    P.append(f"<p>{level_chip(e)}{' ' + badges if badges else ''}</p>")
    if not r.get("passed"):
        P.append(f"<p><b>Not valid:</b> {esc(r.get('reason'))}</p>")
    P.append(entry_strip(board, e, rel))
    res = r.get("resources") or {}
    block = r.get("track_id") == "block-encoding" and "resources" in r
    if block:
        P.append(block_entry_sections(r, rel))
    elif e.get("family_id"):
        P.append(_family_figures(r))
    else:
        # The receipt of an entry checked by a bound counts rotations as its total_gates, not the gates they expand to.
        shown = {k: v for k, v in res.items() if not (k == "total_gates" and "rotations" in res)}
        P.append("<h2>Verified resources</h2>" + field_list(shown, lambda k, v: num(v)))
    if r.get("error") and not block:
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
        how = (f"<code>{esc(_baseline_script(e))} --rebuild {esc(sid)}</code>" if e["baseline"]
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
    if "references" in prov:
        P.append(f"<dt>References</dt><dd>{references_html(sid, prov['references'], rel)}</dd>")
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
    links = {c: f"{REPO}/submissions/{sid}/{c}" for c in circuits}
    art = env.get("artifact") if isinstance(env.get("artifact"), dict) else {}
    if art.get("blob") is True:  # given by hash: the file is an asset of the data release (verify/blobs.py)
        url = (blob_pins().get(art.get("sha256")) or {}).get("url") if isinstance(art.get("sha256"), str) else None
        links = {layout.CIRCUIT_FILE: url} if url else {}
    P.append("<p>" + "".join(f"<a href='{esc(u)}'>{c}</a> &middot; " for c, u in links.items())
             + f"<a href='{REPO}/submissions/{esc(sid)}/submission.json'>submission.json</a> &middot; "
             f"<a href='{rel}receipts/{esc(sid)}.json'>verifier receipt</a>"
             + "</p>")
    P.append(cite_block(sid))
    P.append(_close(rel))
    return "\n".join(P)


def _entry_board(board, e):
    """The task's or family's lists an entry is on, with the size its row figures are at (None for a task)."""
    if e["task_id"] in board["tasks"]:
        return board["tasks"][e["task_id"]], None
    if e.get("family_id") in board["families"]:
        shown = family_row_figures(e["receipt"])
        return board["families"][e["family_id"]], (shown[0] if shown else None)
    return None, None


def _figures_at(e, size):
    r = e["receipt"]
    return r.get("resources") or {} if size is None else next(
        (s["resources"] for s in r.get("sizes") or [] if s["size"] == size), {})


_PUSHED = {"board": None, "by": {}}


def pushed_off(board):
    """{entry id: the ledger record of the merge that pushed it off its frontier}, from the ledger the Changes page uses."""
    if _PUSHED["board"] is not board:
        by = {}
        for rec in ledger_records(board):
            for sid in rec["removed_from_frontier"]:
                by.setdefault(sid, rec)
        _PUSHED.update(board=board, by=by)
    return _PUSHED["by"]


def entry_description(board, e):
    """An entry page's meta description: what it is for, its ranked figures and its level."""
    about = entry_about(board, e) or "an unknown task"
    r = e["receipt"]
    if not r.get("passed"):
        return f"{e['id']}: an entry for {about}, not valid."
    b, size = _entry_board(board, e)
    res = family_row_figures(r)[1] if size is not None else r.get("resources") or {}
    axes = frontier.objectives(res)
    figs = ", ".join(f"{frontier.AXIS_NAME[a]} {res[a]:,}" for a in axes if a in res)
    level = "a baseline" if e["baseline"] else f"a {LEVEL_TEXT.get(e.get('level'), 'valid')}"
    return f"{e['id']}: {figs} for {about}; {level}."


def entry_strip(board, e, rel="../"):
    """An entry's ranked figures first, each against the best baseline, and where it stands on its frontier now."""
    r = e["receipt"]
    b, size = _entry_board(board, e)
    if not r.get("passed") or b is None:
        return ""
    mine = _figures_at(e, size)
    bases = [x for x in b["baselines"] if x["receipt"].get("passed")]
    cells = []
    for axis in frontier.objectives(mine):
        if axis not in mine:
            return ""
        value = mine[axis]
        base = min((_figures_at(x, size).get(axis) for x in bases), default=None)
        if base is None:
            note = ""
        elif base == 0 or value == base:
            note = f"best baseline {num(base)}"
        else:
            pct = (value - base) / base * 100
            note = f"{'&minus;' if pct < 0 else '+'}{abs(pct):.1f}% against the best baseline, {num(base)}"
        cells.append(_fig_cell(_axis_label(axis) + (f" at {size} qubits" if size else ""), num(value), note))
    if e["id"] in b["frontier"]:
        where = "On the Pareto frontier now."
    elif rec := pushed_off(board).get(e["id"]):
        when = f" on {_merge_date(board['entries'][rec['submission_id']])}" if rec.get("merged_at") else ""
        where = (f"Pushed off the frontier by <a href='{entry_href(rec['submission_id'], rel)}'>"
                 f"{esc(rec['submission_id'])}</a>{when}.")
    else:
        where = "Not on the Pareto frontier."
    if e.get("merge_index") is not None:
        where += f" Merge {e['merge_index'] + 1} of {len(board['merged_order'])}."
    elif e["baseline"]:
        where += " A pinned baseline."
    extra = ""
    pl = mine.get("pauli_layers")
    if isinstance(pl, int) and not isinstance(pl, bool) and not e.get("family_id"):
        extra = f" Pauli rotation layers: {num(pl)} (assumes measurement, not ranked)."
        if pl_note := pauli_layer_matches(b["baselines"] + b["submissions"]).get(e["id"]):
            extra += f" {esc(pl_note[0].upper() + pl_note[1:])} (weakly dominated under Pauli layers)."
    return ("<section class=figstrip aria-label='Ranked figures'><div class=figcells>" + "".join(cells) + "</div>"
            f"<p>{where}{extra}</p></section>")


def _citation():
    """(title, author) of the board as CITATION.cff gives them."""
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    title = re.search(r'^title: "(.+)"$', text, re.M)[1]
    block = re.search(r"^authors:\n((?:  .*\n)+)", text, re.M)[1]
    names = []
    for item in re.split(r"^  - ", block, flags=re.M)[1:]:
        fields = dict(re.findall(r'^\s*([a-z-]+): "(.+)"$', "  " + item, re.M))
        names.append(fields.get("name") or f"{fields['given-names']} {fields['family-names']}")
    author = names[0] if len(names) == 1 else ", ".join(names[:-1]) + (", and " if len(names) > 2 else " and ") + names[-1]
    return title, author


def cite_block(sid):
    """How to cite an entry, as CITATION.cff and AGENTS.md ask: the board, the entry's path and the commit read."""
    title, author = _citation()
    stamp = site_render.BUILD or {}
    commit = f"board at commit {stamp['sha']}" if stamp.get("sha") else "and the commit or date you read the board at"
    text = (f"{author}, \u201c{title}\u201d, entry submissions/{sid}/, {commit}. "
            f"{SITE_URL}/entries/{sid}.html")
    return (f"<h2 id=cite>Cite this entry</h2><p>As <a href='{REPO}/CITATION.cff'>CITATION.cff</a> asks: the board, the "
            "entry by its <code>submissions/&lt;id&gt;/</code> path, and the commit the board was built from.</p>"
            f"<pre class=cite tabindex=0 role=region aria-label='Citation'>{esc(text)}</pre>")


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
    bound = [tb["task"] for tb in board["tasks"].values() if tb["task"].get("check") == "bound"]
    P.append("<h2>Valid</h2><p>The circuit uses only {H, S, Sdg, X, Y, Z, T, Tdg, CNOT, CZ}, stays within its "
             "task's qubit, gate and dense-op caps, returns every ancilla to |0&#10217;, and its phase-invariant "
             f"isometry error plus the pinned numerical margin is at most &epsilon; = {esc(suite['epsilon'])}. "
             f"Error is measured on {esc(suite.get('error_space', 'the full qubit space'))}. The verifier finds it by "
             "simulating the whole circuit.</p>")
    if bound:
        P.append(f"<h3 id=checked-by-a-bound>Tasks checked by a bound</h3><p>{_task_links(bound)} are too large for the exact check. "
                 "An entry there is not a circuit but a product formula: the factors of one step, each a set of commuting "
                 "Pauli rotations, the number of steps, and one Clifford+T word per rotation. A factor may also hold local "
                 "blocks: Clifford+T circuits of at most 10 qubits, ancillas included, each standing for the exponential of "
                 "the Pauli terms it declares, which need not commute. The 100-qubit tasks allow up to 50 ancillas for them; "
                 "an ancilla starts in |0&#10217; and must return to it. An entry has caps on the terms of a step and on the "
                 "work the check may take. It is valid when the number of steps, times the sum of a proven commutator bound "
                 "on one step's error, the errors of its words and the errors of its placed blocks, is at most "
                 f"&epsilon; = {esc(suite['epsilon'])}. A block's error is its distance, ancillas included, from the "
                 "exponential of its terms, computed by dense simulation with a proven allowance for rounding. The error "
                 "shown for such an entry is that upper bound, and the circuit may be better than it says. "
                 f"<a href='{REPO}/verify/certified.py'>verify/certified.py</a> and "
                 f"<a href='{REPO}/verify/local_blocks.py'>verify/local_blocks.py</a> are the check, and "
                 f"<a href='{REPO}/SUBMIT.md#entries-for-a-task-checked-by-a-bound'>SUBMIT.md</a> has the format.</p>")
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
    blocks = [tb["task"] for tb in board["tasks"].values() if site_block.is_block_encoding(tb["task"])]
    if blocks:
        P.append(f"<h3 id=block-encoding>Block-encoding tasks</h3><p>{_task_links(blocks)} ask for no evolution. An entry "
                 "there is a Clifford+T circuit U and a declared normalisation &alpha;, and it is valid when the verifier "
                 "proves &#8214;&alpha; B &minus; A&#8214; &le; &delta; in the spectral norm on the full system space, with "
                 "B = &#10216;0|U|0&#10217; the block of U with every qubit outside the system in |0&#10217;, in and out, "
                 "A the task's Hamiltonian plus the electron-number shift the entry declares, and &delta; the task's "
                 "encoding error. The leakage out of the block must be at most &delta; too. The bound is proven, rounding "
                 "included, and checked again in mpmath; the error shown is that bound, never ranked. An entry is a gate "
                 "list or a recipe that the verifier builds into one. The ranked figures are &alpha; &times; T per use, "
                 "T-depth and logical qubits, on a frontier of each task's own, and the logical qubits take the place of "
                 "the ancillas below. &alpha;, T per use and the uses of U for phase estimation are shown and never ranked. "
                 f"<a href='{REPO}/README.md#the-block-encoding-track'>The README</a> has the rules, and "
                 f"<a href='{REPO}/SUBMIT.md#entries-for-a-block-encoding-task'>SUBMIT.md</a> the format.</p>"
                 + block_note())
    P.append("<h2 id=record>Record</h2><p>On the task's Pareto frontier of (T-count, T-depth, ancillas). Ties are "
             "co-records, and a record loses that status when a later entry beats it. Each ancilla budget "
             "(ancillas &le; k) has its own frontier view."
             + (" On a block-encoding task the frontier is of (&alpha; &times; T per use, T-depth, logical qubits), and "
                "there is a budget for each number of logical qubits an entry uses." if blocks else "") + "</p>")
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
             + (f"On a block-encoding task, &alpha; &times; T per use stands for T-count and logical qubits for ancillas. "
                if blocks else "") +
             "The significance frontier is the baselines and the significant records merged before the entry, "
             "judged in merge order, so a baseline merged later never re-judges it. Using fewer ancillas alone is not significant. "
             f"The bar is {esc(suite.get('significance_bar_status', ''))}.</p>")
    if next_rule(suite) == "eps_dominance_5":
        P.append("<p>That is the rule for the entries merged before suite 0.19.0 took effect on "
                 "<code>main</code>, and they keep the levels it gave them. An entry merged after that is judged by "
                 f"eps-dominance, as the arithmetic track is: no point of its significance frontier may be within {bar} "
                 f"of it on all three axes, and against some point it must be at least as good on all three and cut one "
                 f"by at least {bar}. A trade of one axis for another, or of ancillas for T gates, can still be a record "
                 "and board-advancing. Which rule judges an entry is read from its place in <code>main</code>'s merge "
                 "order, never from its own files.</p>")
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
    data = board.get("data_release")
    if data:
        P.append(f"<h2 id=data-release>Data kept outside git</h2><p>Files too large for git, such as a molecule's "
                 "integrals and an entry given by hash, are assets of this repository's releases, each named by its "
                 f"SHA-256 and pinned in <a href='{REPO}/suite/blobs.json'>suite/blobs.json</a>. The verifier checks "
                 f"every file against its pin before it reads it. They come to {data['assets']:,} "
                 f"file{'s' if data['assets'] != 1 else ''} and {data['bytes'] / 1e6:,.1f} MB "
                 "(<code>data_release</code> in <a href='stats.json'>stats.json</a>).</p>")
    P.append("<h2>Scope</h2><p>Unitary, ancilla-light compilation: measurement, feed-forward and catalysis are outside "
             "the gate set, and mixed-unitary synthesis is admitted only on the <code>-mixed</code> tasks. "
             "Qubitization does not fit the "
             f"{suite['max_total_qubits']} qubits that a simulated circuit may use, ancillas included"
             + (", and a task checked by a bound takes explicit product formulas only" if bound else "") + "."
             + (" The <a href='#block-encoding'>block-encoding tasks</a> rank the block encodings that qubitization is "
                "built on instead, with no evolution and no measurement." if blocks else "") + "</p>"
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


# An old link to a note, such as fieldnotes.html#<slug>, goes on to the note's own page. The target is the link in the
# index's item with that id, so the script can only ever open a page the index already links to.
OPEN_NOTE_SCRIPT = (
    "<script>(function(){function go(){var id;try{id=decodeURIComponent(location.hash.slice(1));}catch(e){return;}"
    "var n=id&&document.getElementById(id),a=n&&n.tagName==='LI'&&n.querySelector('a[data-note]');"
    "if(a)location.replace(a.href);}addEventListener('hashchange',go);go();})();</script>"
)

_SAFE_NOTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def fieldnote_pages(board):
    """The notes that get a page of their own: those whose slug is safe as a file name, which is every one in practice."""
    return [fn for fn in board.get("fieldnotes") or [] if _SAFE_NOTE.fullmatch(fn["slug"])]


def fieldnote_href(slug, rel=""):
    """Where a note is read: its own page, or the index's anchor for a note that has none."""
    return f"{rel}fieldnotes/{esc(slug)}.html" if _SAFE_NOTE.fullmatch(slug) else f"{rel}fieldnotes.html#{esc(slug)}"


def _note_tasks(board, meta, rel=""):
    return [task_title(board["tasks"][t]["task"]) if t in board["tasks"] else t for t in frontmatter.task_ids(meta)]


def fieldnotes_page(board):
    """The index of the notes: each one's title, date, tasks and author, linking to its own page.

    Each item keeps the note's slug as its id, so an old fieldnotes.html#<slug> link still finds it, and goes on to it.
    """
    P = _shell("Fieldnotes", "fieldnotes.html", "Dated research notes on synthesis attempts, including approaches "
               "that did not advance the frontier.", board["suite"].get("status"), "")
    notes = board.get("fieldnotes") or []
    if not notes:
        P.append("<p>No fieldnotes yet. See <a href='" + REPO + "/SUBMIT.md'>SUBMIT.md</a> for how to add one.</p>")
    else:
        P.append(f"<p>{count(len(notes), 'note', 'notes')}, newest first. Each has a page of its own.</p><ol class=fnindex>")
        paged = {fn["slug"] for fn in fieldnote_pages(board)}
        for fn in notes:
            meta, slug = fn["meta"], esc(fn["slug"])
            title = esc(meta.get("title") or fn["slug"])
            about = [esc(b) for b in (meta.get("date"), "; ".join(_note_tasks(board, meta))) if b]
            if meta.get("author"):
                about.append(authors_html([meta["author"]]))
            link = (f"<a data-note href='{fieldnote_href(fn['slug'])}'>{title}</a>" if fn["slug"] in paged
                    else f"<span>{title}</span>")
            P.append(f"<li id='{slug}'><h2>{link}</h2>"
                     + (f"<span class=fnmeta>{' &middot; '.join(about)}</span>" if about else "") + "</li>")
        P.append("</ol>" + OPEN_NOTE_SCRIPT)
    P.append(_close())
    return "\n".join(P)


def fieldnote_page(board, fn):
    """One note on a page of its own, with its date, author and tasks."""
    meta, rel = fn["meta"], "../"
    title = meta.get("title") or fn["slug"]
    of = f" of {meta['date']}" if meta.get("date") else ""
    P = _shell(title, f"fieldnotes/{fn['slug']}.html", f"Fieldnote{esc(of)}. <a href='{rel}fieldnotes.html'>All fieldnotes</a>",
               board["suite"].get("status"), rel, description=f"Fieldnote{of}: {title}")
    bits = []
    if meta.get("author"):
        bits.append(authors_html([meta["author"]]))
    for tid in frontmatter.task_ids(meta):
        code = f"<code>{esc(tid)}</code>"
        bits.append(f"<a href='{task_href(tid, rel)}'>{code}</a>" if tid in board["tasks"] else code)
    source = fn.get("path") or f"fieldnotes/{fn['slug']}.md"
    bits.append(f"<a href='{REPO}/{esc(source)}'>source on GitHub</a>")
    P.append(f"<p class=fnmeta>{' &middot; '.join(bits)}</p><article class=fnbody>{md_to_html(fn['body'])}</article>")
    P.append(_close(rel))
    return "\n".join(P)


def _concentration(counts):
    """Total count, top-1 share and Herfindahl-Hirschman index (sum of squared shares) for a {key: count} mapping."""
    total = sum(counts.values())
    if not total:
        return {"counts": {}, "total": 0, "top1_share": None, "hhi": None}
    shares = [n / total for n in counts.values()]
    return {
        "counts": dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "total": total,
        "top1_share": round(max(shares), 4),
        "hhi": round(sum(s * s for s in shares), 4),
    }


def board_health(board):
    """Unranked self-audit metrics of board diversity and coverage (issue 394)."""
    subs = [e for e in board["entries"].values() if not e["baseline"]]
    people = board.get("contributors") or []
    entry_authors = [p for p in people if p.get("entries")]
    # Display each handle using the casing recorded first in board["contributors"].
    canonical = {p["handle"].lower(): p["handle"] for p in people}
    author_counts = {}
    tag_counts = {}
    regime_split = {"general": 0, "instance_specific": 0, "unspecified": 0}
    non_baseline_tasks = set()
    non_baseline_families = set()

    for e in subs:
        env = e.get("envelope") or {}
        if e.get("task_id"):
            non_baseline_tasks.add(e["task_id"])
        if e.get("family_id"):
            non_baseline_families.add(e["family_id"])
        seen_authors = set()
        raw_authors = env.get("authors")
        for a in raw_authors if isinstance(raw_authors, list) else []:
            if isinstance(a, str):
                s = a.strip()
                if s and verify.AUTHOR_RE.fullmatch(s):
                    key = s.lower()
                    if key not in seen_authors:
                        seen_authors.add(key)
                        label = canonical.get(key, s)
                        author_counts[label] = author_counts.get(label, 0) + 1
        seen_tags = set()
        for t in _entry_tags(e):
            if t not in seen_tags:
                seen_tags.add(t)
                tag_counts[t] = tag_counts.get(t, 0) + 1
        regime = env.get("training_regime")
        if regime in ("general", "instance_specific"):
            regime_split[regime] += 1
        else:
            regime_split["unspecified"] += 1

    frontier_ids = set()
    for tb in board["tasks"].values():
        frontier_ids.update(tb.get("frontier") or ())
    for fb in board["families"].values():
        frontier_ids.update(fb.get("frontier") or ())
    recipe_cov = {"recipe": 0, "declared-source": 0, "unpublished": 0}
    frontier_missing = []
    for sid in sorted(frontier_ids):
        e = board["entries"].get(sid)
        if not e or e["baseline"]:
            continue
        st = source_status(e)
        recipe_cov[st] = recipe_cov.get(st, 0) + 1
        if st == "unpublished":
            frontier_missing.append(sid)

    return {
        "contributors": {"entries": len(entry_authors), "all": len(people)},
        "contributor_concentration": _concentration(author_counts),
        "method_tag_concentration": _concentration(tag_counts),
        "regime_split": regime_split,
        "frontier_recipe_coverage": {**recipe_cov, "total": sum(recipe_cov.values()), "missing": frontier_missing},
        "tasks_without_non_baseline": sorted(tid for tid in board["tasks"] if tid not in non_baseline_tasks),
        "families_without_non_baseline": sorted(fid for fid in board["families"] if fid not in non_baseline_families),
    }


def _board_health_html(board):
    """A small, unranked board-health summary for contributors.html (issue 394)."""
    h = board_health(board)
    c = h["contributors"]
    cc = h["contributor_concentration"]
    tc = h["method_tag_concentration"]
    rs = h["regime_split"]
    rows = [
        f"<dt>Contributors</dt><dd>{c['entries']} in entries &middot; {c['all']} overall "
        "(entries, write-ups, fieldnotes)</dd>"
    ]
    if cc["total"]:
        top_author, top_n = next(iter(cc["counts"].items()))
        rows.append(
            f"<dt>Author concentration</dt><dd>top-1: {authors_html([top_author])} "
            f"({top_n}/{cc['total']}, {cc['top1_share'] * 100:.1f}%) &middot; "
            f"HHI {cc['hhi']:.4f} <span class=hint>over non-baseline entries</span></dd>"
        )
    else:
        rows.append("<dt>Author concentration</dt><dd>none yet</dd>")
    if tc["total"]:
        top_tag, top_tn = next(iter(tc["counts"].items()))
        rows.append(
            f"<dt>Method-tag concentration</dt><dd>top-1: <code>{esc(top_tag)}</code> "
            f"({top_tn}/{tc['total']}, {tc['top1_share'] * 100:.1f}%) &middot; "
            f"HHI {tc['hhi']:.4f} <span class=hint>over non-baseline entries</span></dd>"
        )
    else:
        rows.append("<dt>Method-tag concentration</dt><dd>none yet</dd>")
    regime_parts = [f"{rs['general']} general", f"{rs['instance_specific']} instance_specific"]
    if rs["unspecified"]:
        regime_parts.append(f"{rs['unspecified']} unspecified")
    rows.append(
        f"<dt>Training regime</dt><dd>{' &middot; '.join(regime_parts)} "
        "<span class=hint>non-baseline entries</span></dd>"
    )
    t_only = h["tasks_without_non_baseline"]
    f_only = h["families_without_non_baseline"]
    gap_parts = [f"{len(t_only)}/{len(board['tasks'])} tasks"]
    if board["families"]:
        gap_parts.append(f"{len(f_only)}/{len(board['families'])} families")
    rows.append(f"<dt>Baselines only</dt><dd>{' &middot; '.join(gap_parts)}</dd>")
    rc = h["frontier_recipe_coverage"]
    if rc["total"]:
        rows.append(
            f"<dt>Frontier recipe coverage</dt><dd>{rc['recipe']} recipe &middot; "
            f"{rc['declared-source']} declared source &middot; {rc['unpublished']} unpublished "
            f"<span class=hint>of {rc['total']} non-baseline frontier entries</span></dd>"
        )
    else:
        rows.append("<dt>Frontier recipe coverage</dt><dd>none yet</dd>")
    return ("<section class=contributor id=board-health><h2>Board health</h2>"
            "<p class=fnmeta>Self-audit figures, never ranked. Exported in "
            "<a href='stats.json'>stats.json</a>.</p>"
            f"<dl class=facts>{''.join(rows)}</dl></section>")


def contributors_page(board):
    """Everyone the board credits, in alphabetical order of handle, with what credits them. Nothing here is ranked."""
    P = _shell("Contributors", "contributors.html", "Everyone credited by an entry, a write-up or a fieldnote.",
               board["suite"].get("status"), "")
    people = board.get("contributors") or []
    P.append(f"<p>{count(len(people), 'contributor', 'contributors')}, in alphabetical order of handle, never ranked. "
             "An entry credits the authors in its <code>submission.json</code>. A write-up in <code>notes/</code> "
             "credits the authors of its entry, the only people who may add one, and a fieldnote credits its "
             "<code>author:</code> line. <b>Builds on</b> links and <b>first with a tag</b> marks are on the entry "
             f"pages. See <a href='{REPO}/SUBMIT.md'>SUBMIT.md</a> for how to contribute.</p>")
    P.append(_board_health_html(board))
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
                f"<a href='{fieldnote_href(s)}'>{esc(titles.get(s, s))}</a>" for s in p["fieldnotes"]) + "</dd>")
        firsts = [(s, entries[s]["first_with_tags"]) for s in p["entries"] if entries[s].get("first_with_tags")]
        if firsts:
            rows.append("<dt>First with a tag</dt><dd>" + "; ".join(
                f"<a href='{entry_href(s)}#credit'>{esc(s)}</a>: {esc(', '.join(tags))}" for s, tags in firsts)
                + "</dd>")
        P.append(f"<section class=contributor id='c-{esc(handle[1:].lower())}'><h2>{authors_html([handle])}</h2>"
                 f"<p class=fnmeta>{' &middot; '.join(parts)}</p><dl class=facts>{''.join(rows)}</dl></section>")
    code_people = load_code_contributors()
    if code_people:
        repo_prs = REPO.replace("/blob/main", "")
        items = []
        for cp in sorted(code_people, key=lambda x: x["handle"].lower()):
            pr_links = ", ".join(f"<a href='{repo_prs}/pull/{n}'>#{n}</a>" for n in cp["prs"])
            label = cp.get("category", "code_and_tools").replace("_", " ")
            items.append(f"<li>{authors_html([cp['handle']])} &mdash; {esc(label)} ({pr_links})</li>")
        P.append("<section class=contributor id=code-contributors><h2>Code and tools contributors</h2>"
                 "<p class=fnmeta>Merged code, tooling, and recipe pull requests, listed alphabetically and never ranked.</p>"
                 f"<ul>{''.join(items)}</ul></section>")
    P.append(_close())
    return "\n".join(P)


def load_code_contributors(path=None):
    """Load deterministic external code/tools contributor records from site/code_contributors.json."""
    target = pathlib.Path(path) if path is not None else pathlib.Path(__file__).resolve().parent / "code_contributors.json"
    if not target.is_file():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    rows = data.get("contributors") if isinstance(data, dict) else None
    return rows if isinstance(rows, list) else []


_FAQ_QUESTION = re.compile(r"^\*\*(.+?)\*\*[ \t]*(.*)$", re.M)


def _anchor(text, taken):
    """A short, unique, readable id for a heading: its words in lower case, joined by hyphens."""
    words = re.sub(r"[^a-z0-9]+", "-", re.sub(r"`|\[|\]\([^)]*\)", "", text).lower()).strip("-")
    slug = words[:60].rsplit("-", 1)[0] if len(words) > 60 else words
    slug, base, n = slug or "q", slug or "q", 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    taken.add(slug)
    return slug


def faq_questions(body, taken):
    """A FAQ section, with each bold question that opens a paragraph set as an <h3> with its own anchor."""
    marks = []

    def heading(m):
        marks.append(_anchor(m.group(1), taken))
        return f"# {m.group(1)}\n\n{m.group(2)}"

    out = md_to_html(_FAQ_QUESTION.sub(heading, body), ugc=False)
    it = iter(marks)

    def anchored(m):
        slug = next(it)
        return (f"<h3 id='{slug}'>{m.group(1)} <a class=anchor href='#{slug}' aria-label='Link to this question'>#</a>"
                "</h3>")

    return re.sub(r"<h3>(.*?)</h3>", anchored, out)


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
    P.append("<div class=faqpage>")
    P.append(md_to_html(intro.split("\n", 1)[1], ugc=False))  # without the title, which the hero shows
    taken = set()
    for section in sections:
        title, body = section.split("\n", 1)
        P.append(f"<h2 id='{_anchor(title, taken)}'>{esc(title.strip())}</h2>{faq_questions(body, taken)}")
    P.append("</div>" + _close())
    return "\n".join(P)


def not_found_page(status):
    # Served at any depth, so every link is absolute.
    rel = SITE_URL + "/"
    P = _shell("Not found", None, "That page is not on the board.", status, rel)
    P.append(f"<p><a href='{rel}index.html'>Back to the board</a></p>")
    P.append(_close(rel))
    return "\n".join(P)
