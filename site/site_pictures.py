"""Pictures of what a task simulates, as inline SVG: a molecule with its orbitals, or a lattice with its sites.

A model is added as data in PICTURES, GRAPHS or ARGUMENTS where a drawer of its kind exists:

- molecule_svg and orbitals_svg: a ball-and-stick drawing to scale, and the orbitals with the qubits each one has.
- lattice_svg: sites, the bonds between them and the two qubits of each site, for a lattice of up to five sites.
- graph_svg: the interaction graph of a larger lattice, or of any spin model: a qubit or a small box per site, a line
  per bond in the style of its group of disjoint bonds, and the random field where there is one.
- function_svg: for an arithmetic task, the function's values over its inputs, above the bits of its two registers.
- integrals_svg: for a molecule with no pinned geometry (FeMoco), a square for each pair of orbitals, darker where
  their exchange integral is larger.

What a picture shows comes from the pinned files wherever they hold it: the geometry, the frozen and active orbitals,
their energies and the number of electrons from suite/hamiltonians/, the strength of the hopping and of the repulsion,
the bonds of a graph and its field from the task's Pauli terms, the bonds of a small lattice from site_problems, the
values of an arithmetic function from the verifier's own bounds, the integrals of FeMoco from the task's data file, and
the qubit numbers from the task. The names of the orbitals, the geometry of a molecule that has no file there and the
layout of a graph are typed here, and tests/test_site_pictures.py compares them with the pinned text. A picture holds
no figure of the board.

GRAPHS is keyed by the start of a model's name, so a new model of a kind already drawn (a Hubbard chain at another
coupling, say) gets its picture without an edit here.

Colours are set in site_assets.py with the site's variables. Every drawing has a text alternative that says what is
drawn, made from the same data.
"""

import collections
import dataclasses
import functools
import hashlib
import html
import json
import math
import re

import site_problems
from site_data import verify

W = 340  # width of a full drawing in SVG units; a phone shows it at about that many pixels
SCALE = 80  # SVG units per angstrom at full size, or less for a molecule that would be wider than W
THUMB = (120, 72)  # size of a thumbnail, which fits each molecule to its width at up to THUMB_SCALE units per angstrom
THUMB_SCALE = 45
ANGSTROM = "\u00c5"

# Balls tell the elements apart. Their sizes are not to scale: only the distances between centres are.
RADIUS = {"H": 17, "Li": 28, "Be": 25, "N": 23}
ELEMENT = {"H": "hydrogen", "Li": "lithium", "Be": "beryllium", "N": "nitrogen"}
TINT = {"Li": "el-Li", "Be": "el-Be", "N": "el-N"}  # the class of an element that the stylesheet tints; the others are left plain
NUMBER = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight")


@dataclasses.dataclass(frozen=True)
class Molecule:
    """What the pinned files do not say about a molecule: names. `geometry` and `electrons` only where no file pins them."""

    name: str  # as in "the two nuclei of ..."
    active: tuple = ()  # names of the orbitals the task keeps, lowest first; without them they are "orbital p"
    frozen: str = ""  # name of the orbitals below them that always hold two electrons each
    dropped: str = ""  # name of the orbital above them that is left empty
    bond_order: int = 1  # lines drawn between two bonded atoms
    geometry: tuple = ()  # ((element, (x, y, z)), ...) in angstrom
    electrons: int = 0


@dataclasses.dataclass(frozen=True)
class Lattice:
    """Where the sites are drawn, in units of one bond. The bonds are those of site_problems."""

    name: str  # as in "... of four sites"
    sites: tuple  # ((column, row), ...) of site 0, 1, ...


@dataclasses.dataclass(frozen=True)
class BosonicChain:
    """An open chain of bosonic field sites, each encoded on `qubits_per_site` qubits."""

    sites: int
    qubits_per_site: int


@dataclasses.dataclass(frozen=True)
class SpinNetwork:
    """The nuclear spins of a molecule on a circle, and a line for each coupling the task's terms hold."""

    name: str  # as in "the ten spins of ..."
    elements: tuple  # the element of the nucleus on qubit 0, 1, ...
    flipped: tuple = ()  # the qubits the page's example starts in |1>, filled in the drawing


PICTURES = {
    "h2_sto3g_jw": Molecule(name="the hydrogen molecule", active=("lower", "upper"), electrons=2,
                            geometry=(("H", (0.0, 0.0, 0.0)), ("H", (0.0, 0.0, 0.7414)))),
    "h4_chain_sto3g_jw": Molecule(name="the row of four hydrogen atoms"),
    "lih_sto3g_fc_2e4o_jw": Molecule(name="lithium hydride", active=("2\u03c3", "3\u03c3", "1\u03c0_x", "1\u03c0_y"),
                                     frozen="Li 1s", dropped="4\u03c3*"),
    "n2_stretched_sto3g_6e6o_jw_tapered": Molecule(
        name="the stretched nitrogen molecule", bond_order=3, frozen="1s, 2s",
        active=("\u03c0_x", "\u03c0_x*", "\u03c3", "\u03c0_y", "\u03c3*", "\u03c0_y*")),
    "beh2_stretched_sto3g_fc_4e5o_jw": Molecule(
        name="stretched beryllium hydride", frozen="Be 1s", dropped="2\u03c3_u",
        active=("2\u03c3_g", "1\u03c3_u", "3\u03c3_g", "1\u03c0_x", "1\u03c0_y")),
    "hubbard_2x2_jw": Lattice(name="a ring", sites=((0, 0), (1, 0), (1, 1), (0, 1))),
    "hubbard_1x4_jw": Lattice(name="a row", sites=((0, 0), (1, 0), (2, 0), (3, 0))),
    "phi4_2x4": BosonicChain(sites=2, qubits_per_site=4),
    "nmr_difluoroheptane_10spin_1t": SpinNetwork(name="anti-3,5-difluoroheptane",
                                                 elements=("H", "H", "F", "H", "H", "H", "H", "F", "H", "H"), flipped=(4,)),
}


@dataclasses.dataclass(frozen=True)
class Graph:
    """How to lay out a lattice's interaction graph. The bonds and the field come from the task's Pauli terms."""

    name: str  # as in "... spins in a row"
    layout: str  # "row" (a snake of rows of ROW_LENGTH where it is longer), "ring", "grid", "brick" (a honeycomb) or "kagome"
    # (rows, columns) of a grid or a brick wall, where site r * columns + c is in row r and column c; or of the cells of a
    # kagome lattice, where site 3 (columns a + b) + k is site k of cell (a, b)
    shape: tuple = ()
    fermions: bool = False  # two qubits a site, 2i and 2i + 1, and a bond wherever an electron hops
    staggered: bool = False  # the Schwinger model: a bond is a hop, and the diagonal terms are drawn from one qubit


# The first match, by the start of the model's name, is the one drawn. A Hubbard chain of up to MAX_BOXES sites is
# drawn by lattice_svg instead, with a box and two numbered qubits a site.
GRAPHS = (
    ("heisenberg_ring", Graph(name="a ring", layout="ring")),
    ("driven_heisenberg", Graph(name="a row", layout="row")),
    ("heisenberg_grid_10x10", Graph(name="a 10 \u00d7 10 grid", layout="grid", shape=(10, 10))),
    ("heisenberg_grid", Graph(name="a 6 \u00d7 6 grid", layout="grid", shape=(6, 6))),
    ("heisenberg", Graph(name="a row", layout="row")),
    ("ising_mixed_chain", Graph(name="a row", layout="row")),
    ("tfim_grid", Graph(name="a 10 \u00d7 10 grid", layout="grid", shape=(10, 10))),
    ("hubbard_grid", Graph(name="a 10 \u00d7 5 grid", layout="grid", shape=(10, 5), fermions=True)),
    ("hubbard_honeycomb", Graph(name="a honeycomb, drawn as a brick wall", layout="brick", shape=(10, 5), fermions=True)),
    ("hubbard_kagome", Graph(name="a 4 \u00d7 4 kagome lattice with open edges", layout="kagome", shape=(4, 4), fermions=True)),
    ("hubbard_chain", Graph(name="a row", layout="row", fermions=True)),
    ("schwinger", Graph(name="a line", layout="row", staggered=True)),
)
MAX_BOXES = 5  # sites of a Hubbard chain that lattice_svg still draws as boxes
NUMBERED = 12  # spins of a row that are drawn as numbered qubits; a longer row is drawn as dots
ROW_LENGTH = 10  # sites a row of dots holds before it turns back
GROUP_CLASS = ("c0", "c1", "c2", "c3", "c4", "c5")  # the style of a bond in each group, set in site_assets.py
# The six types of disjoint bonds of a kagome lattice, as in suite/generate/build_suite.py (hubbard_kagome): (k of one
# end, (da, db) to the cell of the other end, k of the other end). The triangle in a cell, then those between cells.
KAGOME_BONDS = ((0, (0, 0), 1), (1, (0, 0), 2), (0, (0, 0), 2), (1, (1, 0), 0), (2, (0, 1), 0), (1, (1, -1), 2))
SHOWN = 10  # qubits of the Schwinger line that are drawn; the rest follow the same pattern


# ---- What is drawn, from the pinned files ----

@functools.lru_cache(maxsize=None)
def _pinned(file, sha256):
    """A file of suite/hamiltonians/, after checking the digest its task file records."""
    raw = (verify.SUITE_DIR / file).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{file}: digest does not match the task file")
    return json.loads(raw)


def pinned(task):
    """The task's file under suite/hamiltonians/, or None for a model that is built from a formula."""
    source = task.get("hamiltonian_source")
    return _pinned(source["file"], source["sha256"]) if source else None


def atoms(task):
    """[(element, across, up)] in angstrom: the atoms in the plane of the drawing, the molecule's z axis lying across."""
    data = pinned(task)
    listed = data["geometry"]["atoms"] if data else PICTURES[task["model"]].geometry
    if data and data["geometry"]["unit"] != "Angstrom":
        raise ValueError("the drawing is to scale in angstrom")
    if any(abs(y) > 1e-12 for _, (_, y, _) in listed):
        raise ValueError("an atom out of the x-z plane needs a projection that this drawing does not make")
    return [(el, z, x) for el, (x, _, z) in listed]


def first_qubit(task):
    """The qubit that character 0 of a Pauli string acts on: 1 behind a control, as site_problems.qubit_order says."""
    return 1 if task["controlled"] else 0


@dataclasses.dataclass(frozen=True)
class Row:
    """One line of the orbital drawing: an orbital, or a group of orbitals that are treated alike."""

    name: str
    kind: str  # "qubits", "full" (frozen), "empty" (left out) or "implied" (its qubits were removed)
    index: object = None  # p, for an orbital of the Hamiltonian
    qubits: tuple = ()  # (spin up, spin down)
    on: tuple = ()  # which of them start in |1> in the page's example
    count: int = 1
    energy: object = None


def orbital_rows(task):
    """The rows of a molecule's orbital drawing, lowest energy first.

    Orbital p of the Hamiltonian has qubits 2p and 2p + 1, counted from the first qubit behind the control, as long as
    the task has qubits for it. The page's example starts with the electrons in the lowest orbitals.
    """
    spec, data, q0 = PICTURES[task["model"]], pinned(task), first_qubit(task)
    active = len(data["active_orbitals"]) if data else task["system_qubits"] // 2
    electrons = data["active_electrons"] if data else spec.electrons
    frozen = len(data["frozen_core_orbitals"]) if data else 0
    energies = data["active_orbital_energies"] if data else [None] * active
    rows = [Row(spec.frozen, "full", count=frozen)] if frozen else []
    for p in range(active):
        name = spec.active[p] if spec.active else ""
        if 2 * p + 1 < task["system_qubits"]:
            rows.append(Row(name, "qubits", p, (2 * p + q0, 2 * p + 1 + q0), (2 * p < electrons, 2 * p + 1 < electrons),
                            energy=energies[p]))
        else:
            rows.append(Row(name, "implied", p, energy=energies[p]))
    if spec.dropped:
        rows.append(Row(spec.dropped, "empty"))
    return rows


def lattice_qubits(task):
    """[(spin up, spin down)] for site 0, 1, ...: Pauli characters 2i and 2i + 1."""
    q0 = first_qubit(task)
    return [(2 * i + q0, 2 * i + 1 + q0) for i in range(task["system_qubits"] // 2)]


def hubbard_strengths(task):
    """(hopping, repulsion) read from the Pauli terms, each None if the terms do not all agree.

    A hop of strength h is -h/2 (XZ..ZX + YZ..ZY), and a repulsion U on a site is U/4 (I - Z - Z + ZZ).
    """
    hops = {round(-2 * c, 12) for p, c in task["terms"] if "X" in p or "Y" in p}
    pairs = {round(4 * c, 12) for p, c in task["terms"] if set(p) == {"I", "Z"} and p.count("Z") == 2}
    return (hops.pop() if len(hops) == 1 else None), (pairs.pop() if len(pairs) == 1 else None)


def spec(task):
    """What draws the task's model: a Molecule, a Lattice, a BosonicChain or a Graph, or None for a model with no picture."""
    model = task.get("model", "")
    if model in PICTURES:
        return PICTURES[model]
    graph = next((g for prefix, g in GRAPHS if model.startswith(prefix)), None)
    if graph and graph.fermions and graph.layout == "row" and task["system_qubits"] // 2 <= MAX_BOXES:
        return Lattice(name="a row", sites=tuple((i, 0) for i in range(task["system_qubits"] // 2)))
    return graph


def sites_of(task, graph):
    return task["system_qubits"] // (2 if graph.fermions else 1)


def graph_bonds(task, graph):
    """The bonds as site pairs (a < b), in the order the task file first names them, and {site: Z field}.

    A bond is a hop for fermions (Pauli characters 2a or 2a + 1 and 2b or 2b + 1 hold the X or Y) and for the
    staggered line, and any term on two spins otherwise. The field is the coefficient of each single Z, and is left
    out ({}) where it is the same on every site.
    """
    bonds, field = {}, {}
    for p, c in task["terms"]:
        acting = [k for k, ch in enumerate(p) if ch != "I"]
        flips = [k for k in acting if p[k] in "XY"]
        if graph.fermions or graph.staggered:
            if not flips:
                continue
            pair = (flips[0] // 2, flips[-1] // 2) if graph.fermions else (flips[0], flips[-1])
        elif len(acting) == 2:
            pair = tuple(acting)
        else:
            if len(acting) == 1 and p[acting[0]] == "Z":
                field[acting[0]] = field.get(acting[0], 0) + c
            continue
        bonds.setdefault(pair, None)
    if len({round(h, 12) for h in field.values()}) <= 1:
        field = {}
    return list(bonds), field


def uniform_x_field(task):
    """g where every spin has the same field -g X, or None."""
    fields = {round(-c, 12) for p, c in task["terms"] if p.count("X") == 1 and set(p) <= {"I", "X"}}
    return fields.pop() if len(fields) == 1 else None


def diagonal_partners(task, q):
    """The qubits that qubit q has a ZZ term with, in order."""
    out = set()
    for p, _ in task["terms"]:
        zs = [k for k, ch in enumerate(p) if ch == "Z"]
        if set(p) <= {"I", "Z"} and len(zs) == 2 and q in zs:
            out.add(zs[0] + zs[1] - q)
    return sorted(out)


def reach_shown(task, shown):
    """The qubit of the Schwinger line whose ZZ terms are drawn: the one with most partners among those shown, and of
    those the nearest the middle."""
    inside = [k for k in range(shown) if diagonal_partners(task, k) and max(diagonal_partners(task, k)) < shown]
    return max(inside, key=lambda k: (len(diagonal_partners(task, k)), -abs(k - (shown - 1) / 2)))


def kagome_site(graph, s):
    """(a, b, k): site s is site k of cell (a, b)."""
    a, rest = divmod(s, 3 * graph.shape[1])
    return (a, *divmod(rest, 3))


def group(graph, a, b):
    """The group of disjoint bonds that bond a < b is in, by where it lies: an index into group_names(graph)."""
    if graph.layout == "kagome":
        (ia, ja, ka), (ib, jb, kb) = kagome_site(graph, a), kagome_site(graph, b)
        for x, y in (((ia, ja, ka), (ib, jb, kb)), ((ib, jb, kb), (ia, ja, ka))):
            for t, (k0, (da, db), k1) in enumerate(KAGOME_BONDS):
                if (x[2], y[2]) == (k0, k1) and (y[0] - x[0], y[1] - x[1]) == (da, db):
                    return t
        raise ValueError(f"sites {a} and {b} are not neighbours on a kagome lattice with open edges")
    if graph.layout in ("row", "ring"):
        return (a if b == a + 1 else b) % 2  # the bond that closes a ring joins its last site to site 0
    columns = graph.shape[1]
    (ra, ca), (rb, _) = divmod(a, columns), divmod(b, columns)
    if ra == rb:
        return ca % 2 if graph.layout == "grid" else (ra + ca) % 2
    return 2 + ra % 2 if graph.layout == "grid" else 2


def group_names(graph):
    if graph.layout == "grid":
        return ("across, even column", "across, odd column", "down, even row", "down, odd row")
    if graph.layout == "brick":
        return ("across, r + c even", "across, r + c odd", "down")
    if graph.layout == "kagome":
        return ("in a cell, sites 0\u20131", "in a cell, sites 1\u20132", "in a cell, sites 0\u20132",
                "site 1 to 0 of the next row", "site 2 to 0 of the next cell", "site 1 to 2 of the next row")
    what, where = ("hops", "qubit") if graph.staggered else ("hops" if graph.fermions else "bonds", "site")
    return (f"{what} from an even {where}", f"{what} from an odd {where}")


# ---- Drawing ----

def _svg(cls, width, height, label, body):
    return (f'<svg class="pic {cls}" viewBox="0 0 {width:g} {height:g}" width="{width:g}" height="{height:g}" role=img '
            f'aria-label="{html.escape(label)}">{body}</svg>')


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _text(x, y, text, cls="", anchor="middle"):
    return (f'<text{f" class={cls}" if cls else ""} x={_n(x)} y={_n(y)}'
            f'{"" if anchor == "start" else f" text-anchor={anchor}"}>{text}</text>')


def _line(x1, y1, x2, y2, cls):
    return f"<line class={cls} x1={_n(x1)} y1={_n(y1)} x2={_n(x2)} y2={_n(y2)} />"


def _qubit(x, y, n, on=False, control=False, r=12):
    """A qubit: a numbered circle, or a square for the control. It is filled where the example starts it in |1>."""
    cls = f'"q{" on" if on else ""}"'
    shape = (f"<rect class={cls} x={_n(x - r)} y={_n(y - r)} width={2 * r} height={2 * r} rx=4 />" if control else
             f"<circle class={cls} cx={_n(x)} cy={_n(y)} r={r} />")
    return shape + _text(x, y + 4.2, n, '"qn on"' if on else "qn")


def _arrowhead(x, y, dx, dy, size=6):
    """A filled triangle with its tip at x, y, pointing along the unit vector dx, dy."""
    bx, by = x - dx * size, y - dy * size
    return (f'<path class=tip d="M{_n(x)},{_n(y)}L{_n(bx - dy * size * 0.5)},{_n(by + dx * size * 0.5)}'
            f'L{_n(bx + dy * size * 0.5)},{_n(by - dx * size * 0.5)}Z" />')


def _name_svg(name):
    """An orbital's name for an SVG text: the letter after an underscore is a subscript."""
    return re.sub(r"_(\w)(.*)", lambda m: f"<tspan class=sub dy=3>{m[1]}</tspan>" + (f"<tspan dy=-3>{m[2]}</tspan>" if m[2] else ""),
                  html.escape(name))


def _name_html(name):
    return re.sub(r"_(\w)", r"<sub>\1</sub>", html.escape(name))


def _name_plain(name):
    return name.replace("_", "")


def _length(d):
    return f"{d:.4f}".rstrip("0").rstrip(".") + f" {ANGSTROM}"


def bond_lengths(placed, bonds):
    return [math.dist(placed[i][1:], placed[j][1:]) for i, j in bonds]


def molecule_text(placed, bonds, name):
    """The text alternative of a molecule's drawing."""
    counts = collections.Counter(el for el, *_ in placed)
    parts = [f"{'a' if k == 1 else NUMBER[k]} {ELEMENT[el]} atom{'' if k == 1 else 's'}" for el, k in counts.items()]
    lengths = sorted({_length(d) for d in bond_lengths(placed, bonds)})
    apart = f"{site_problems._and(lengths)} apart" if len(placed) == 2 else f"neighbours {site_problems._and(lengths)} apart"
    in_a_row = " in a row" if len(placed) > 2 else ""
    return f"{name[0].upper()}{name[1:]}, drawn to scale: {site_problems._and(parts)}{in_a_row}, {apart}."


def molecule_svg(placed, bonds, name, *, order=1, small=False):
    """Balls and sticks, with the distances between bonded atoms to scale and, at full size, written under them.

    `placed` is [(element, across, up)] in angstrom and `bonds` the pairs of atoms joined by a stick.
    """
    shrink = 0.55 if small else 1
    radius = [RADIUS.get(el, 18) * shrink for el, *_ in placed]
    reach = max(radius)
    mid = (min(x for _, x, _ in placed) + max(x for _, x, _ in placed)) / 2
    top = max(y for *_, y in placed)
    across = max(x for _, x, _ in placed) - min(x for _, x, _ in placed)
    scale = min(THUMB_SCALE, (THUMB[0] - 2 * reach - 4) / across) if small else min(SCALE, (W - 2 * reach - 36) / across)
    width, pad = (THUMB[0], 0) if small else (across * scale + 2 * reach + 36, 10)
    at = [(width / 2 + (x - mid) * scale, pad + reach + (top - y) * scale) for _, x, y in placed]
    out, bottom = [], max(y for _, y in at) + reach
    for i, j in bonds:
        (x1, y1), (x2, y2) = at[i], at[j]
        d = math.hypot(x2 - x1, y2 - y1)
        nx, ny = (y2 - y1) / d, -(x2 - x1) / d  # across the bond, turned to point down the page
        if ny < 0 or (ny == 0 and nx < 0):
            nx, ny = -nx, -ny
        for k in range(order):
            shift = (k - (order - 1) / 2) * 7 * shrink
            out.append(_line(x1 + nx * shift, y1 + ny * shift, x2 + nx * shift, y2 + ny * shift, "bond"))
        if not small:
            off = reach + 14
            a, b = (x1 + nx * off, y1 + ny * off), (x2 + nx * off, y2 + ny * off)
            out.append(_line(*a, *b, "dim"))
            out.extend(_line(x - nx * 5, y - ny * 5, x + nx * 5, y + ny * 5, "dim") for x, y in (a, b))
            lx, ly = (a[0] + b[0]) / 2 + nx * 17, (a[1] + b[1]) / 2 + ny * 17
            out.append(_text(lx, ly + 4, _length(d / scale)))
            bottom = max(bottom, a[1] + 5, b[1] + 5, ly + 8)
    for (el, *_), (x, y), r in zip(placed, at, radius):
        out.append(f"<circle class=back cx={_n(x)} cy={_n(y)} r={_n(r)} /><circle class=\"atom{' ' + TINT[el] if el in TINT else ''}\" "
                   f"cx={_n(x)} cy={_n(y)} r={_n(r)} />" + _text(x, y + (3 if small else 4.5), html.escape(el), "el"))
    if small:
        dy = (THUMB[1] - bottom) / 2
        return _svg("thumb", *THUMB, molecule_text(placed, bonds, name), f"<g transform=\"translate(0,{_n(dy)})\">{''.join(out)}</g>")
    return _svg("molecule", width, bottom + 6, molecule_text(placed, bonds, name), "".join(out))


_ROW_NOTE = {"empty": "left empty", "implied": "set by the others"}


def _row_note(row):
    if row.kind == "full":
        return "always full" if row.count == 1 else f"{row.count} orbitals, always full"
    if row.kind == "qubits":
        return f"orbital {row.index}" if row.name else ""
    return _ROW_NOTE[row.kind]


def _ties(rows):
    """Runs of neighbouring rows with the same pinned energy, as (first, last) positions."""
    out, start = [], 0
    for k in range(1, len(rows) + 1):
        same = (k < len(rows) and rows[k].energy is not None and rows[start].energy is not None
                and abs(rows[k].energy - rows[start].energy) < 1e-9)
        if not same:
            if k - 1 > start:
                out.append((start, k - 1))
            start = k
    return out


def orbitals_text(rows, control=None):
    """The text alternative of the orbital drawing."""
    out = ["Orbitals and their qubits, lowest energy first."]
    for row in rows:
        name = _name_plain(row.name) or f"orbital {row.index}"
        if row.kind == "qubits":
            up, down = row.qubits
            out.append(f"{name}{f', orbital {row.index}' if row.name else ''}: qubit {up} for spin up and qubit {down} for spin down.")
        elif row.kind == "full":
            out.append(f"{name}: {_row_note(row)}, no qubits.")
        else:
            out.append(f"{name}: {_ROW_NOTE[row.kind]}, no qubits.")
    for a, b in _ties(rows):
        out.append(f"{site_problems._and([_name_plain(r.name) or f'orbital {r.index}' for r in rows[a:b + 1]])} have the same energy.")
    started = [str(q) for row in rows for q, on in zip(row.qubits, row.on) if on]
    if control is not None:
        out.append(f"Qubit {control} is the control.")
        started.insert(0, str(control))
    if started:
        out.append(f"The example starts with qubit{'' if len(started) == 1 else 's'} {site_problems._and(started)} in state 1.")
    return " ".join(out)


def orbitals_svg(rows, control=None):
    """The orbitals as levels, lowest at the bottom, each with the two qubits it has where the task gives it any.

    A level's two places are for a spin-up and a spin-down electron. A kept orbital has a numbered qubit in each. An
    orbital that is always full has two dots, one that is left empty has none, and one whose qubits were removed has
    dashed circles.
    """
    pitch, head, x_name, x0, x1, x_up, x_down = 36, 46, 30, 150, 282, 190, 244
    y_of = [head + (len(rows) - 1 - k) * pitch for k in range(len(rows))]
    out = [_text(x_up, 16, "spin up", "small"), _text(x_down, 16, "spin down", "small")]
    out.append(_line(19, y_of[0] + 8, 19, y_of[-1] - 6, "dim") + _arrowhead(19, y_of[-1] - 13, 0, -1, 7)
               + f'<text class=small transform="translate(11,{_n((y_of[0] + y_of[-1]) / 2)}) rotate(-90)" text-anchor=middle>energy</text>')
    for row, y in zip(rows, y_of):
        note = _row_note(row)
        out.append(_text(x_name, y + (-3 if note else 4), _name_svg(row.name) if row.name else f"orbital {row.index}",
                         "name", "start"))
        if note:
            out.append(_text(x_name, y + 12, note, "small", "start"))
        out.append(_line(x0, y, x1, y, '"level ghost"' if row.kind in ("empty", "implied") else "level"))
        for x, q, on in zip((x_up, x_down), row.qubits or (None, None), row.on or (False, False)):
            if row.kind == "qubits":
                out.append(_qubit(x, y, q, on))
            elif row.kind == "full":
                out.append(f"<circle class=electron cx={x} cy={y} r=4.5 />")
            elif row.kind == "implied":
                out.append(f"<circle class=\"q ghost\" cx={x} cy={y} r=12 />")
    for a, b in _ties(rows):
        out.append(f"<path class=dim d=\"M{x1 + 6},{y_of[a]}h5V{y_of[b]}h-5\" />")
        middle = (y_of[a] + y_of[b]) / 2
        out.append(_text(x1 + 16, middle - 1, "same", "small", "start") + _text(x1 + 16, middle + 11, "energy", "small", "start"))
    height = y_of[0] + 24
    if control is not None:
        out.append(_line(x_name, height, W - 12, height, "rule"))
        y = height + 26
        out.append(_text(x_name, y - 1, "control", "name", "start") + _text(x_name, y + 12, "on or off", "small", "start"))
        out.append(_qubit((x_up + x_down) / 2, y, control, True, control=True))
        height = y + 22
    return _svg("orbitals", W, height, orbitals_text(rows, control), "".join(out))


def lattice_text(sites, bonds, qubits, name, *, control=None, hop=None, repulsion=None, on=()):
    """The text alternative of a lattice's drawing."""
    joined = site_problems._and([f"{i}\u2013{j}" for i, j in bonds])
    out = [f"{NUMBER[len(sites)].capitalize()} sites joined in {name} by the bonds {joined}."]
    out.extend(f"Site {i}: qubit {up} for spin up and qubit {down} for spin down." for i, (up, down) in enumerate(qubits))
    if hop is not None:
        out.append(f"An electron hops along a bond with strength {hop:g}.")
    if repulsion is not None:
        out.append(f"Two electrons on one site repel with energy U = {repulsion:g}.")
    if control is not None:
        out.append(f"Qubit {control} is the control.")
    if on:
        out.append(f"The example starts with qubit{'' if len(on) == 1 else 's'} {site_problems._and([str(q) for q in sorted(on)])} in state 1.")
    return " ".join(out)


def lattice_svg(sites, bonds, qubits, name, *, control=None, hop=None, repulsion=None, on=(), small=False):
    """Sites as boxes with their two qubits, spin up above spin down, and the bonds between them as arrows.

    `sites` is [(column, row)] in units of one bond, `bonds` the pairs of sites an electron hops between, and `qubits`
    the (spin up, spin down) qubit of each site. The hopping is written on the first bond with room for it, and the
    repulsion beside the two qubits of the site furthest to the right.
    """
    cols, rows = max(c for c, _ in sites), max(r for _, r in sites)
    alt = lattice_text(sites, bonds, qubits, name, control=control, hop=hop, repulsion=repulsion, on=on)
    if small:
        bw, bh, px, py = 22, 28, (56 if cols < 2 else 31), 42
        px = min(px, (THUMB[0] - bw - 4) / max(cols, 1))  # a longer row still fits the card
        left, top = (THUMB[0] - cols * px) / 2, (THUMB[1] - rows * py) / 2
    else:
        bw, bh, px, py = (56, 88, 150, 150) if cols < 2 else (50, 88, 74, 150)
        room = 62 if repulsion is not None else 0  # for the words beside the last site
        if cols * px + bw + room > W - 8:  # a longer row: narrower boxes, and the words under the last site
            bw, room = 46, 0
            px = min(px, (W - 8 - bw) / cols)
        left, top = (W - cols * px - bw - room) / 2 + bw / 2, (50 if control is not None else 8) + bh / 2
    at = [(left + c * px, top + r * py) for c, r in sites]
    out, labelled = [], False
    for i, j in bonds:
        (xa, ya), (xb, yb) = at[i], at[j]
        d = math.hypot(xb - xa, yb - ya)
        ux, uy = (xb - xa) / d, (yb - ya) / d
        inside = min(bw / 2 / abs(ux) if ux else math.inf, bh / 2 / abs(uy) if uy else math.inf) + (0 if small else 4)
        a, b = (xa + ux * inside, ya + uy * inside), (xb - ux * inside, yb - uy * inside)
        gap = d - 2 * inside
        out.append(_line(*a, *b, "bond"))
        if not small and gap >= 16:
            tip = 8 if gap >= 36 else 5.5
            out.append(_arrowhead(a[0] - ux * 3, a[1] - uy * 3, -ux, -uy, tip) + _arrowhead(b[0] + ux * 3, b[1] + uy * 3, ux, uy, tip))
            if hop is not None and not labelled and uy == 0 and gap >= 60:
                labelled = True
                out.append(_text((a[0] + b[0]) / 2, a[1] - 9, "hopping", "small")
                           + _text((a[0] + b[0]) / 2, a[1] + 17, f"strength {hop:g}", "small"))
    marked = max(range(len(sites)), key=lambda i: (sites[i][0], -sites[i][1]))
    for i, ((x, y), (up, down)) in enumerate(zip(at, qubits)):
        out.append(f"<rect class=site x={_n(x - bw / 2)} y={_n(y - bh / 2)} width={bw} height={bh} rx={4 if small else 8} />")
        if small:
            out.append(f"<circle class=q cx={_n(x)} cy={_n(y - 6.5)} r=4.5 /><circle class=q cx={_n(x)} cy={_n(y + 6.5)} r=4.5 />")
            continue
        y_up, y_down = y - 6, y + 24
        out.append(_text(x, y - 28, f"site {i}", "small"))
        x_spin, x_q = x - bw / 2 + 10.5, x + bw / 2 - 19.5
        out.append(_text(x_spin, y_up + 4.5, site_problems.UP, "spin") + _qubit(x_q, y_up, up, up in on))
        out.append(_text(x_spin, y_down + 4.5, site_problems.DOWN, "spin") + _qubit(x_q, y_down, down, down in on))
        if repulsion is not None and i == marked and room == 0:
            out.append(_text(x + bw / 2, y + bh / 2 + 15, "repulsion", "small", "end")
                       + _text(x + bw / 2, y + bh / 2 + 29, f"U = {repulsion:g}", "name", "end"))
        elif repulsion is not None and i == marked:
            edge = x + bw / 2 + 6
            out.append(f"<path class=dim d=\"M{_n(edge)},{_n(y_up)}h5V{_n(y_down)}h-5\" />")
            out.append(_text(edge + 11, (y_up + y_down) / 2 - 2, "repulsion", "small", "start")
                       + _text(edge + 11, (y_up + y_down) / 2 + 11, f"U = {repulsion:g}", "name", "start"))
    if small:
        return _svg("thumb", *THUMB, alt.split(". ")[0] + ".", "".join(out))  # a card needs only what is drawn there
    if control is not None:
        x = at[0][0] - bw / 2 + 12
        out.append(_qubit(x, 22, control, control in on, control=True) + _text(x + 20, 21, "control", "name", "start")
                   + _text(x + 20, 33, "on or off", "small", "start"))
    below = 32 if repulsion is not None and room == 0 else 0
    return _svg("lattice", W, top + rows * py + bh / 2 + 8 + below, alt, "".join(out))


def _places(graph, n):
    """(column, row) of each site in units of one bond: a grid, a brick wall, or a row that turns back every ROW_LENGTH."""
    if graph.layout in ("grid", "brick"):
        return [divmod(i, graph.shape[1])[::-1] for i in range(n)]
    if graph.layout == "kagome":  # cell (a, b) at b (2, 0) + a (1, sqrt 3), site 1 half way to (a + 1, b), site 2 to (a, b + 1)
        offset = ((0.0, 0.0), (0.5, math.sqrt(3) / 2), (1.0, 0.0))
        return [(2 * b + a + offset[k][0], math.sqrt(3) * a + offset[k][1])
                for a, b, k in (kagome_site(graph, i) for i in range(n))]
    if n <= NUMBERED:
        return [(i, 0) for i in range(n)]
    return [(i % ROW_LENGTH if (i // ROW_LENGTH) % 2 == 0 else ROW_LENGTH - 1 - i % ROW_LENGTH, i // ROW_LENGTH) for i in range(n)]


def graph_text(task, graph, bonds, field, shown):
    """The text alternative of a graph's drawing. Its first sentence is the thumbnail's."""
    n = sites_of(task, graph)
    what = "qubits" if graph.staggered else "sites" if graph.fermions else "spins"
    out = [f"{n} {what} in {graph.name}, joined by {len(bonds)} {'hops' if graph.staggered else 'bonds'}."]
    counts = collections.Counter(group(graph, a, b) for a, b in bonds)
    names = group_names(graph)
    out.append(f"They fall into {NUMBER[len(counts)]} groups of disjoint bonds: "
               + site_problems._and([f"{counts[k]} {names[k]}" for k in sorted(counts)]) + ".")
    if graph.fermions:
        out.append("Each site has two qubits, 2i for spin up and 2i + 1 for spin down.")
    if field:
        out.append(f"Each spin has a random field of its own, from {min(field.values()):.2f} to {max(field.values()):.2f}, "
                   "drawn as a tick.")
    if (g := uniform_x_field(task)) is not None:
        out.append(f"Every spin has the same field along X, g = {g:g}, which is not drawn.")
    if shown < n:
        out.append(f"Qubits 0 to {shown - 1} are drawn, and the rest repeat the pattern.")
    return " ".join(out)


def graph_svg(task, graph, *, on=(), small=False):
    """The interaction graph: a site per spin, or a box per site of two qubits, and a line per bond, styled by group.

    A row of at most NUMBERED spins has numbered qubits, with its random field as bars above them. A longer row turns
    back every ROW_LENGTH sites, a ring is a circle with qubit 0 at the top and the rest clockwise, and a grid or brick
    wall has site 0 at the top left. The Schwinger line shows its first SHOWN qubits with the reach of the diagonal
    terms of one of them. `on` holds the qubits that the page's example starts in |1>.
    """
    n = sites_of(task, graph)
    shown = min(n, SHOWN) if graph.staggered else n
    bonds, field = graph_bonds(task, graph)
    drawn = [(a, b) for a, b in bonds if b < shown]
    numbered = not small and not graph.fermions and shown <= NUMBERED
    alt = graph_text(task, graph, bonds, field, shown)
    width, height = THUMB if small else (W, None)
    out, labels = [], []
    if graph.layout == "ring":
        radius = (height / 2 - 4) if small else (W / 2 - 40)
        cx, cy = width / 2, (height / 2 if small else radius + 44)  # room above for the field and the label of qubit 0
        at = [(cx + radius * math.sin(2 * math.pi * i / n), cy - radius * math.cos(2 * math.pi * i / n)) for i in range(n)]
        pitch, bottom = 2 * math.pi * radius / n, cy + radius + 16
    else:
        places = _places(graph, shown)
        cols, rows = max(c for c, _ in places), max(r for _, r in places)
        right = 28 if graph.staggered else 0  # for the words after the last qubit drawn
        if small:
            pitch = min((width - 10) / max(cols, 1), (height - 10) / max(rows, 1), 22)
        else:
            pitch = min(48 if graph.layout != "row" else 34, (W - 48 - 2 * right) / max(cols, 1))
        left = (width - cols * pitch) / 2 - (0 if small else right)
        if not small and graph.layout != "row":
            pitch = min(pitch, 320 / max(rows, 1))  # a tall grid stays within about a phone's screen
        top = (height - rows * pitch) / 2 if small else 70 if field and numbered else 78 if graph.staggered else 22
        at = [(left + c * pitch, top + r * pitch) for c, r in places]
        bottom = top + rows * pitch
    dot = min(1.6, pitch * 0.3) if small else min(4.5, pitch * 0.3)
    box = (min(10, pitch * 0.5), min(16, pitch * 0.75))  # width and height of a site's box, for fermions
    merged = {}  # on a thumbnail, the straight bonds of a group as one path: a 10 x 10 grid's card is a third the size
    for a, b in drawn:
        (xa, ya), (xb, yb) = at[a], at[b]
        cls = f'"link {GROUP_CLASS[group(graph, a, b)]}"'
        if graph.layout == "row" and xa == xb and ya != yb:  # where a long row turns back
            bend = 1 if xa > width / 2 else 0
            out.append(f"<path class={cls} d=\"M{_n(xa)},{_n(ya)}A{_n(pitch / 2)},{_n(pitch / 2)} 0 0 {bend} {_n(xb)},{_n(yb)}\" />")
        elif small:
            if cls not in merged:
                merged[cls] = []
                out.append(cls)  # its place in the drawing order, filled in below
            merged[cls].append(f"M{_n(xa)},{_n(ya)}L{_n(xb)},{_n(yb)}")
        else:
            out.append(_line(xa, ya, xb, yb, cls))
    out = [f"<path class={x} d=\"{''.join(merged[x])}\" />" if x in merged else x for x in out]
    if field and not small:
        biggest = max(abs(h) for h in field.values())
        reach = 18 if numbered else 16 if graph.layout == "ring" else min(16, pitch * 0.4)
        if numbered:
            base = at[0][1] - 34
            out.append(_line(at[0][0] - 14, base, at[shown - 1][0] + 14, base, "rule"))
            labels.append(_text(at[0][0] - 14, base - reach - 6, "random field h<tspan class=sub dy=3>j</tspan>", "small", "start"))
        for i, h in field.items():
            if i >= shown:
                continue
            x, y = at[i]
            length = h / biggest * reach
            if numbered:
                out.append(_line(x, base, x, base - length, '"field bar"'))
            elif graph.layout == "ring":
                ux, uy = (x - cx) / radius, (y - cy) / radius
                out.append(_line(x, y, x + ux * length, y + uy * length, "field"))
            elif graph.layout == "row":  # across the bonds, through the dot, which is drawn over it
                out.append(_line(x, y, x, y - length, "field"))
            else:  # beside the dot, clear of the bonds down from it
                out.append(_line(x + dot + 2, y, x + dot + 2, y - length, "field"))
    for i in range(shown):
        x, y = at[i]
        if graph.fermions:
            bw, bh = box
            if small:
                out.append(f"<circle class=dot cx={_n(x)} cy={_n(y)} r={_n(dot)} />")
                continue
            out.append(f"<rect class=site x={_n(x - bw / 2)} y={_n(y - bh / 2)} width={_n(bw)} height={_n(bh)} rx=2 />"
                       f"<circle class=dot cx={_n(x)} cy={_n(y - bh / 4)} r={_n(bw * 0.24)} />"
                       f"<circle class=dot cx={_n(x)} cy={_n(y + bh / 4)} r={_n(bw * 0.24)} />")
        elif numbered:
            out.append(_qubit(x, y, i, i in on, r=9 if graph.staggered else 11))
        else:
            out.append(f"<circle class=dot cx={_n(x)} cy={_n(y)} r={_n(dot)} />")
    if small:
        return _svg("thumb", *THUMB, alt.split(". ")[0] + ".", "".join(out))
    unit, last = ("site", n - 1) if graph.fermions else ("qubit", n - 1)
    if graph.staggered:
        q = reach_shown(task, shown)
        x0, y0 = at[q]
        for k in diagonal_partners(task, q):
            xk = at[k][0]
            rise = 14 + 9 * abs(k - q)
            out.append(f"<path class=dim d=\"M{_n(x0)},{_n(y0 - 10)}Q{_n((x0 + xk) / 2)},{_n(y0 - 10 - 2 * rise)} {_n(xk)},{_n(y0 - 10)}\" />")
        labels.append(_text(12, 16, f"ZZ terms of qubit {q}", "small", "start"))
        for k in range(0, shown - 1, 2):
            (xa, ya), (xb, _) = at[k], at[k + 1]
            out.append(f"<path class=dim d=\"M{_n(xa - 6)},{_n(ya + 26)}v4H{_n(xb + 6)}v-4\" />")
            labels.append(_text((xa + xb) / 2, ya + 42, f"site {k // 2}", "small"))
        for k in range(shown):
            labels.append(_text(at[k][0], at[k][1] + 21, "e\u207b" if k % 2 == 0 else "e\u207a", "small"))
        labels.append(_text(at[shown - 1][0] + 14, at[shown - 1][1] + 4, f"\u2026 qubit {last}", "small", "start"))
        bottom += 46
    elif not numbered:
        (x0, y0), (x1, y1) = at[0], at[n - 1]
        if graph.layout == "ring":
            labels.append(_text(x0, y0 - 22, f"{unit} 0", "small"))
        else:
            labels.append(_text(x0, y0 - 11, f"{unit} 0", "small"))
            labels.append(_text(x1, y1 + 21, f"{unit} {last}", "small"))
            bottom = max(bottom, y1 + 21)
    # The key to the groups, two to a line.
    names, groups = group_names(graph), sorted({group(graph, a, b) for a, b in drawn})
    y = bottom + 24
    for k, g in enumerate(groups):
        x = 12 + (k % 2) * (W / 2)
        if k and k % 2 == 0:
            y += 16
        out.append(_line(x, y - 4, x + 22, y - 4, f'"link {GROUP_CLASS[g]}"'))
        labels.append(_text(x + 28, y, names[g], "small", "start"))
    return _svg("graph", W, y + 8, alt, "".join(out + labels))


# ---- A task's picture ----

START_NOTE = "The filled marks show how the example below starts: those qubits are in |1&#10217;."

def _molecule_panels(task, small=False):
    spec, placed = PICTURES[task["model"]], atoms(task)
    bonds = [(i, i + 1) for i in range(len(placed) - 1)]
    drawing = molecule_svg(placed, bonds, spec.name, order=spec.bond_order, small=small)
    if small:
        return drawing, ""
    rows, control = orbital_rows(task), (0 if task["controlled"] else None)
    lengths = sorted({_length(d) for d in bond_lengths(placed, bonds)})
    nuclei = (f"The two nuclei of {spec.name} are {lengths[0]} apart." if len(placed) == 2 else
              f"In {spec.name}, neighbouring nuclei are {site_problems._and(lengths)} apart.")
    kept = [r for r in rows if r.kind == "qubits"]
    orbitals = ["An orbital is a state that one spin-up and one spin-down electron can be in. The lowest in energy is at the "
                "bottom.",
                (f"Each of the {NUMBER[len(kept)]} orbitals has" if len(kept) == len(rows) else
                 f"{NUMBER[len(kept)].capitalize()} orbitals have") + " two qubits" + ("" if len(kept) == len(rows) else " each")
                + ": one says whether the spin-up electron is there, the other the spin-down one."]
    for row in rows:
        name = _name_html(row.name)
        if row.kind == "full":
            orbitals.append(f"{name} always holds two electrons, so it has no qubit." if row.count == 1 else
                            f"The {NUMBER[row.count]} orbitals marked {name} always hold two electrons each, so they have no qubit.")
        elif row.kind == "empty":
            orbitals.append(f"{name} is left empty, so it has none either.")
        elif row.kind == "implied":
            orbitals.append(f"{name or f'Orbital {row.index}'} has none either: the others say what it holds, as the Qubits "
                            "row below explains.")
    ties = [site_problems._and([_name_html(r.name) or f"orbital {r.index}" for r in rows[a:b + 1]]) for a, b in _ties(rows)]
    orbitals.extend(f"{t[0].upper()}{t[1:]} have the same energy." for t in ties)
    if control is not None:
        orbitals.append(f"Qubit {control}, the square, is the control.")
    caption = (f"<p>{nuclei} Distances are drawn to scale, the sizes of the atoms are not.</p><p>{' '.join(orbitals)}</p>"
               f"<p>{START_NOTE}</p>")
    return drawing + orbitals_svg(rows, control), caption


def _lattice_panels(task, spec, small=False):
    problem = site_problems.PROBLEMS[task["model"]]
    bonds, qubits = site_problems.bonds(problem, len(spec.sites)), lattice_qubits(task)
    control = 0 if task["controlled"] else None
    hop, repulsion = hubbard_strengths(task)
    on = {qubits[0][0]} | ({control} if control is not None else set())  # one spin-up electron on site 0
    drawing = lattice_svg(spec.sites, bonds, qubits, spec.name, control=control, hop=hop, repulsion=repulsion, on=on, small=small)
    if small:
        return drawing, ""
    text = [f"Each box is a site. It can hold one spin-up electron ({site_problems.UP}) and one spin-down electron "
            f"({site_problems.DOWN}), and has a qubit for each.",
            "The arrows between boxes are the bonds: an electron hops along one to the next site"
            + (f", with strength {hop:g}," if hop is not None else "") + " and keeps its spin."]
    if repulsion is not None:
        text.append(f"Two electrons on the same site repel each other, which costs an energy U = {repulsion:g}.")
    if control is not None:
        text.append(f"Qubit {control}, the square, is the control.")
    return drawing, f"<p>{' '.join(text)}</p><p>{START_NOTE}</p>"


def _couplings(task):
    """The kinds of two-qubit terms on a bond of a spin model, such as "XX, YY and ZZ"."""
    kinds = sorted({"".join(ch for ch in p if ch != "I") for p, _ in task["terms"] if sum(ch != "I" for ch in p) == 2})
    return site_problems._and(kinds)


def _graph_panels(task, graph, small=False):
    bound = task.get("check") == "bound"
    n = sites_of(task, graph)
    shown = min(n, SHOWN) if graph.staggered else n
    numbered = not graph.fermions and shown <= NUMBERED
    # The page's example flips the spin at site 0, and the drawing fills that qubit where it is numbered.
    on = {0} if numbered and not graph.staggered and not bound and site_problems.PROBLEMS[task["model"]].example else set()
    drawing = graph_svg(task, graph, on=on, small=small)
    if small:
        return drawing, ""
    bonds, field = graph_bonds(task, graph)
    text = []
    if graph.fermions:
        text.append(f"Each box is a site, with a qubit for a spin-up electron ({site_problems.UP}) above one for a spin-down "
                    f"electron ({site_problems.DOWN}): qubits 2i and 2i + 1 for site i. A line is a bond, along which an "
                    "electron of either spin hops.")
        hop, repulsion = hubbard_strengths(task)
        if hop is not None and repulsion is not None:
            text.append(f"It hops with strength {hop:g}, and two electrons on one site repel with energy U = {repulsion:g}.")
    elif graph.staggered:
        q = reach_shown(task, shown)
        text.append("Each circle is a qubit and a staggered site: an even one is where an electron can be (e⁻), an odd "
                    "one where a positron can be (e⁺), and the two under a bracket make one spatial site. A line is a "
                    f"hop between neighbours. The arcs join qubit {q} to every qubit it has a ZZ term with: that is the "
                    "electric field, truncated beyond one spatial site.")
    else:
        text.append(("Each circle is a spin, numbered by its qubit." if numbered else "Each dot is a spin, with a qubit of "
                     "its own.") + f" A line is a bond: the {_couplings(task)} coupling"
                    + ("s" if " and " in _couplings(task) else "") + " of two neighbours.")
    text.append("Its style shows its group. The bonds of one group share no site, so their terms commute and can run side "
                "by side.")
    if graph.fermions and graph.layout in ("grid", "brick"):
        text.append(f"Sites are numbered along each row, so a hop down to the next row has a Jordan–Wigner string of Z on "
                    f"the {2 * graph.shape[1] - 1} qubits between its ends.")
    if graph.fermions and graph.layout == "kagome":
        longest = max(b - a for a, b in bonds)
        text.append(f"Sites are numbered three to a cell along each row of cells, so a hop down to the next row has a "
                    f"Jordan–Wigner string of Z on up to the {2 * longest - 1} qubits between its ends.")
    if graph.layout == "ring":
        text.append(f"The bond from qubit {n - 1} back to qubit 0 closes the ring, and is one of the "
                    f"{group_names(graph)[group(graph, 0, n - 1)]}.")
    elif graph.layout == "row" and shown > NUMBERED:
        text.append(f"The row is folded to fit: it turns back every {ROW_LENGTH} sites, and a curved line is a bond like "
                    "the others.")
    if field:
        text.append(("The bar above each spin" if numbered else "The tick on each spin") + " is its random field h, "
                    "to scale: " + ("outwards" if graph.layout == "ring" else "up") + " for a positive h, "
                    + ("inwards" if graph.layout == "ring" else "down") + " for a negative one.")
    if (g := uniform_x_field(task)) is not None:
        text.append(f"Every spin also has the same field along X, g = {g:g}, which is not drawn.")
    if shown < n:
        text.append(f"Qubits 0 to {shown - 1} of the {n} are drawn. The rest repeat the pattern, with diagonal terms that "
                    "change in size along the line.")
    caption = f"<p>{' '.join(text)}</p>" + (f"<p>{START_NOTE}</p>" if on else "")
    return drawing, caption


def _bosonic_panels(task, chain, small=False):
    sites, nq = chain.sites, chain.qubits_per_site
    levels = 1 << nq
    alt = (f"{sites} bosonic scalar-field sites in an open chain, {nq} qubits per site."
           if small else
           f"{sites} bosonic scalar-field sites in an open chain, {nq} qubits per site ({levels} field values each): "
           + ", ".join(f"site {s} on qubits {s * nq} to {(s + 1) * nq - 1}" for s in range(sites)) + ".")
    width, height = THUMB if small else (W, 130)
    bw = 26 if small else 112
    bh = 24 if small else 68
    gap = 16 if small else 56
    total = sites * bw + (sites - 1) * gap
    left = (width - total) / 2
    top = (height - bh) / 2
    body = []
    for s in range(sites - 1):
        x1 = left + s * (bw + gap) + bw
        x2 = x1 + gap
        ym = top + bh / 2
        body.append(f'<line class="link c0" x1={_n(x1)} y1={_n(ym)} x2={_n(x2)} y2={_n(ym)}/>')
    for s in range(sites):
        x = left + s * (bw + gap)
        body.append(f'<rect class=site x={_n(x)} y={_n(top)} width={_n(bw)} height={_n(bh)} rx=4/>')
        if not small:
            body.append(_text(x + bw / 2, top + 24, f"site {s}", "name"))
            body.append(_text(x + bw / 2, top + 48, f"q{s * nq}..q{(s + 1) * nq - 1}", "sub"))
    drawing = _svg("thumb" if small else "graph", width, height, alt, "".join(body))
    caption = (f"<p>{sites} sites in an open chain, {nq} qubits per site ({levels} discrete field values), "
               "coupled by the nearest-neighbour link term (&phi;<sub>0</sub> &minus; &phi;<sub>1</sub>)<sup>2</sup> / 2.</p>"
               f"<p>{START_NOTE}</p>")
    return drawing, caption


def spin_couplings(task):
    """{(a, b): (J, strong)} of each coupled pair, J in the units of H, from the task's ZZ terms (I.I has J / 4 on ZZ).

    A pair is strongly coupled where it has a flip-flop (XX) and J is at least half the difference of the two offsets,
    the ratio the source uses."""
    z = {p.index("Z"): c for p, c in task["terms"] if p.count("I") == len(p) - 1 and "Z" in p}
    flips = {tuple(k for k, ch in enumerate(p) if ch != "I") for p, _ in task["terms"] if p.count("X") == 2}
    out = {}
    for p, c in task["terms"]:
        if p.count("Z") == 2 and p.count("I") == len(p) - 2:
            a, b = (k for k, ch in enumerate(p) if ch == "Z")
            j, offset = 4 * c, 2 * abs(z.get(a, 0.0) - z.get(b, 0.0))
            out[a, b] = (j, (a, b) in flips and abs(j) >= 0.5 * offset)
    return out


def _spin_network_panels(task, net, small=False):
    n, couplings = task["system_qubits"], spin_couplings(task)
    width, height = THUMB if small else (W, 300)
    radius = height / 2 - (6 if small else 40)
    cx, cy = width / 2, height / 2
    at = [(cx + radius * math.sin(2 * math.pi * i / n), cy - radius * math.cos(2 * math.pi * i / n)) for i in range(n)]
    style = lambda a, b, strong: ("c0" if strong else "c1" if net.elements[a] == net.elements[b] == "H"  # noqa: E731
                                  else "c3" if net.elements[a] == net.elements[b] else "c2")
    body = [_line(*at[a], *at[b], f'"link {style(a, b, strong)}"') for (a, b), (_, strong) in couplings.items()]
    for i, (x, y) in enumerate(at):
        if small:
            body.append(f"<circle class=dot cx={_n(x)} cy={_n(y)} r=3 />")
        else:
            body.append(_qubit(x, y, i, on=i in net.flipped))
            ox, oy = (x - cx) / radius, (y - cy) / radius
            body.append(_text(x + 24 * ox, y + 24 * oy + 4, "F" if net.elements[i] == "F" else "H", "el"))
    fluorines = [i for i, e in enumerate(net.elements) if e == "F"]
    strong = [f"{a} and {b}" for (a, b), (_, s) in couplings.items() if s]
    alt = (f"The {n} nuclear spins of {net.name} on a circle, with a line for each of their {len(couplings)} couplings."
           if small else
           f"The {n} nuclear spins of {net.name} on a circle, qubit 0 at the top and the rest clockwise: qubits "
           + " and ".join(map(str, fluorines)) + f" are fluorine and the others hydrogen. A line joins each of the "
           f"{len(couplings)} coupled pairs; the strongly coupled pairs are qubits " + ", ".join(strong) + ".")
    drawing = _svg("thumb" if small else "graph", width, height, alt, "".join(body))
    if small:
        return drawing, ""
    caption = ("<p>Each circle is a nuclear spin, numbered by its qubit, with its element beside it. A line is a coupling "
               "J<sub>ij</sub>. A solid accent line joins a strongly coupled pair of protons, whose J is at least half the "
               "difference of their offsets (qubits " + ", ".join(strong) + "); a solid dark line another coupling of two "
               "protons, kept in full as <b>I</b>&middot;<b>I</b>; a dashed accent line a fluorine and a proton, coupled "
               "through I<sup>z</sup>I<sup>z</sup> alone; and a dashed dark line the two fluorines.</p>"
               + (f"<p>{START_NOTE}</p>" if net.flipped else ""))
    return drawing, caption


# ---- The arithmetic track ----

# How the input of each real function is read, as the task's description says: (letter of the integer, name of the real
# argument, the power of two that divides the one into the other, the function in HTML and in plain text). mod_mul works
# on the integers themselves.
ARGUMENTS = {
    "rsqrt": ("X", "x", 14, "y = 1/&radic;x", "y = 1/\u221ax"),
    "arcsin": ("Z", "z", 12, "y = (2/&pi;) arcsin(e<sup>&minus;z/2</sup>)", "y = (2/\u03c0) arcsin(exp(\u2212z/2))"),
}
DOTS = 64  # inputs of mod_mul that are drawn: all of them would be a grey square at the size of a card
CURVE = 160  # points of a curve


def function_points(task):
    """[(input, output)] as integers, over the inputs that are drawn, from the bounds the verifier checks against."""
    low, high, domain = verify.arithmetic.targets(task)
    inputs = [x for x, inside in enumerate(domain) if inside]
    if task["spec"]["function"] == "mod_mul":
        inputs = inputs[:DOTS]
    else:  # evenly spread, and the last one
        inputs = sorted({inputs[round(k * (len(inputs) - 1) / (CURVE - 1))] for k in range(CURVE)})
    return [(x, (low[x] + high[x]) / 2) for x in inputs]


def function_text(task):
    """The text alternative of an arithmetic drawing."""
    s = task["spec"]
    bits = f"{s['input_bits']} input bits, {s['output_bits']} output bits"
    if s["function"] == "mod_mul":
        return f"y = {s['multiplier']} x mod {s['modulus']} for x below {DOTS}, as dots. {bits}."
    return f"{ARGUMENTS[s['function']][4]} as a curve. {bits}."


def function_svg(task, *, small=False):
    """The function above its registers: a box for each input bit and each output bit."""
    s, points = task["spec"], function_points(task)
    dots = s["function"] == "mod_mul"
    width, height = THUMB if small else (W, 210)
    left, right, top, bottom = (4, width - 4, 4, 50) if small else (44, width - 10, 12, 128)
    if dots:
        span_x, span_y, first = DOTS - 1, s["modulus"], 0
    else:
        span_y, first = 1 << s["output_bits"], points[0][0]
        span_x = points[-1][0] - first
    at = [(left + (x - first) / span_x * (right - left), bottom - y / span_y * (bottom - top)) for x, y in points]
    out = [_line(left, bottom, right, bottom, "rule"), _line(left, top, left, bottom, "rule")]
    if dots:
        out.extend(f"<circle class=point cx={_n(x)} cy={_n(y)} r={1.2 if small else 2.4} />" for x, y in at)
    else:
        out.append(f'<path class=curve d="M{"L".join(f"{_n(x)},{_n(y)}" for x, y in at)}" />')
    if not small:
        if dots:
            x0, x1, argument, y1 = "0", str(DOTS - 1), "x", str(s["modulus"])
        else:
            _, argument, shift, _, _ = ARGUMENTS[s["function"]]
            x0, x1 = (f"{x / (1 << shift):.0f}" for x in (first, points[-1][0]))
            y1 = "1"
        out += [_text(left - 6, top + 4, y1, "small", "end"), _text(left - 6, bottom + 4, "0", "small", "end"),
                _text(left, bottom + 15, x0, "small"), _text(right, bottom + 15, x1, "small"),
                _text((left + right) / 2, bottom + 15, argument, "small"), _text(left - 22, (top + bottom) / 2, "y", "small")]
    cell, rows = (6, (56, 65)) if small else (15, (154, 183))
    bits = max(s["input_bits"], s["output_bits"], 16)
    start = (width - bits * cell) / 2
    for y, count, name, cls in ((rows[0], s["input_bits"], "in", "bit"), (rows[1], s["output_bits"], "out", "bit full")):
        out.extend(f'<rect class="{cls}" x={_n(start + k * cell)} y={y} width={cell - 1} height={6 if small else 16} />'
                   for k in range(count))
        if not small:
            out.append(_text(start - 6, y + 12, name, "small", "end"))
            out.append(_text(start + count * cell + 6, y + 12, f"{count} bits", "small", "start"))
    return _svg("thumb" if small else "function", width, height, function_text(task), "".join(out))


def _arithmetic_panels(task, small=False):
    s = task["spec"]
    needed = {"mod_mul": ("multiplier", "modulus"), "rsqrt": ("shift_bits",), "arcsin": ()}.get(s["function"])
    if needed is None or not set(needed) <= set(s):
        return "", ""
    drawing = function_svg(task, small=small)
    if small:
        return drawing, ""
    if s["function"] == "mod_mul":
        what = (f"<p>Each dot is an input x and its output y = {s['multiplier']} x mod {s['modulus']}. Only x from 0 to "
                f"{DOTS - 1} is drawn, of the {s['modulus']} inputs.</p>")
    else:
        letter, argument, shift, formula, _ = ARGUMENTS[s["function"]]
        what = (f"<p>The curve is {formula}, where the input {letter} holds {argument} = {letter} / 2<sup>{shift}</sup> and "
                f"the output Y holds y = Y / 2<sup>{s['output_bits']}</sup>.</p>")
    accepted = ("Y must be exact." if not s["tolerance"] else
                f"Y may be off by {s['tolerance']} in its last bit, too little to see here.")
    return drawing, (f"{what}<p>Below, a box for each of the {s['input_bits']} input bits and the {s['output_bits']} "
                     f"output bits. {accepted}</p>")


# ---- The block-encoding track ----

# The block-encoding models drawn, by the start of the model's name.
BLOCK_DRAWN = ("hydrogen_chain", "femoco")
# The lowest exchange integral, in Ha, of each shade of a FeMoco drawing, on a roughly logarithmic scale.
SHADES = (0.001, 0.005, 0.02, 0.1)


@functools.lru_cache(maxsize=None)
def _exchange(sha256):
    """K[p][q] = |(pq|pq)| of the data file a task pins by its SHA-256, which verify.task_data checks."""
    packed = verify.task_data({"data_sha256": sha256})["two_body_unique"]
    pair = lambda a, b: a * (a + 1) // 2 + b  # noqa: E731, the place of (a, b), a >= b, in a packed lower triangle
    orbitals = (math.isqrt(8 * ((math.isqrt(8 * len(packed) + 1) - 1) // 2) + 1) - 1) // 2
    return tuple(tuple(abs(float(packed[pair(pair(max(p, q), min(p, q)), pair(max(p, q), min(p, q)))]))
                       for q in range(orbitals)) for p in range(orbitals))


def exchange(task):
    return _exchange(task["data_sha256"])


def integrals_text(n):
    return f"A {n} by {n} grid of orbital pairs, darker where their exchange integral is larger."


def integrals_svg(matrix, *, small=False):
    """A square for each pair of orbitals, shaded by SHADES and left blank below the first. One path holds each shade."""
    n = len(matrix)
    cell, pad = (72 / n, 0) if small else (5, 18)
    width, height = THUMB if small else (n * cell + 2 * pad, n * cell + 2 * pad)
    left, top = ((width - n * cell) / 2, 0) if small else (pad, pad)
    # One path a shade, a stroke one cell wide for each run of cells, in units of a cell and by relative moves: two of
    # these drawings are on the home page, which has to stay small.
    paths, ends = [[] for _ in SHADES], [None] * len(SHADES)
    for p, row in enumerate(matrix):
        shades = [sum(value >= least for least in SHADES) for value in row]
        q = 0
        while q < n:
            end = q + 1
            while end < n and shades[end] == shades[q]:
                end += 1
            if k := shades[q]:
                last = ends[k - 1]
                move = f"M{q} {p}.5" if last is None else f"m{q - last[0]} {p - last[1]}"
                paths[k - 1].append(f"{move}h{end - q}")
                ends[k - 1] = (end, p)
            q = end
    out = [f'<rect class=frame x={_n(left)} y={_n(top)} width={_n(n * cell)} height={_n(n * cell)} />',
           f'<g transform="translate({left:g},{top:g}) scale({cell:.4f})">']
    out.extend(f'<path class="heat h{k + 1}" d="{"".join(d)}" />' for k, d in enumerate(paths) if d)
    out.append("</g>")
    if not small:
        out += [_text(left, top - 6, "orbital 0", "small", "start"),
                _text(left + n * cell, top + n * cell + 13, f"orbital {n - 1}", "small", "end")]
    return _svg("thumb" if small else "integrals", width, height, integrals_text(n), "".join(out))


def _integrals_panels(task, small=False):
    matrix = exchange(task)
    drawing = integrals_svg(matrix, small=small)
    if small:
        return drawing, ""
    n = len(matrix)
    return drawing, (f"<p>A square for each pair (p, q) of the {n} spatial orbitals, in the order of the task's data file: "
                     "the darker, the larger the exchange integral (pq|pq) of the two, and blank below "
                     f"{SHADES[0]:g} Ha. The shades start at {site_problems._and([f'{v:g}' for v in SHADES])} Ha.</p>"
                     f"<p>Orbital p with spin &sigma; is a 1 on qubit 2p + &sigma;, {2 * n} system qubits in all. FeMoco's "
                     "task files pin no positions of its atoms, so the molecule itself is not drawn.</p>")


def chain_atoms(task):
    """[(element, across, up)] in angstrom for a hydrogen chain of the block-encoding track, from its integrals file."""
    import site_block  # site_block imports site_data, as this module does; imported here to keep the order of loading

    data = site_block.source(task)
    if data is None or data.get("model") != "hydrogen_chain":
        raise ValueError(f"{task['id']}: no hydrogen-chain integrals file to draw from")
    return [("H", i * data["spacing_angstrom"], 0.0) for i in range(data["atoms"])]


def chain_text(k, n):
    return (f"Below each atom, the two qubits of its orbital: qubits 2p and 2p + 1 for atom p, one for each spin, "
            f"{n} in all.")


def chain_qubits_svg(placed):
    """The two qubits of each atom's orbital, in a box under the atom, at the x of molecule_svg's full-size drawing."""
    reach = RADIUS["H"]
    across = max(x for _, x, _ in placed) - min(x for _, x, _ in placed)
    scale = min(SCALE, (W - 2 * reach - 36) / across)
    width = across * scale + 2 * reach + 36
    mid = (min(x for _, x, _ in placed) + max(x for _, x, _ in placed)) / 2
    xs = [width / 2 + (x - mid) * scale for _, x, _ in placed]
    r = min(12, (scale - 6) / 2) if len(placed) > 1 else 12
    out = []
    for p, x in enumerate(xs):
        out.append(f"<rect class=site x={_n(x - r - 4)} y=6 width={_n(2 * r + 8)} height={_n(4 * r + 14)} rx=6 />")
        out.append(_qubit(x, 10 + r, 2 * p, r=r) + _qubit(x, 16 + 3 * r, 2 * p + 1, r=r))
    return _svg("orbitals", width, 4 * r + 26, chain_text(len(placed), 2 * len(placed)), "".join(out))


def _block_panels(task, small=False):
    model = task.get("model") or ""
    if not model.startswith(BLOCK_DRAWN):
        return "", ""
    if model.startswith("femoco"):
        return _integrals_panels(task, small)
    placed = chain_atoms(task)
    bonds = [(i, i + 1) for i in range(len(placed) - 1)]
    k = len(placed)
    name = f"the row of {NUMBER[k] if k < len(NUMBER) else k} hydrogen atoms"
    drawing = molecule_svg(placed, bonds, name, small=small)
    if small:
        return drawing, ""
    lengths = sorted({_length(d) for d in bond_lengths(placed, bonds)})
    caption = (f"<p>In {name}, neighbouring nuclei are {site_problems._and(lengths)} apart. Distances are drawn to scale, "
               "the sizes of the atoms are not.</p><p>Each atom has one orbital, its 1s orbital of the STO-3G basis made "
               "orthogonal to its neighbours' (L\u00f6wdin orbitals), so the orbitals are not ordered by energy as a "
               f"molecule's are. {chain_text(k, 2 * k)} An electron in orbital p with spin &sigma; is a 1 on qubit 2p + "
               "&sigma;. The qubits outside the system, the block's label, work and phase gradient qubits, are not "
               "drawn.</p>")
    return drawing + chain_qubits_svg(placed), caption


def _panels(task, small=False):
    if task.get("track") == verify.BLOCK_ENCODING_TRACK:
        return _block_panels(task, small)
    if task.get("track") == verify.ARITHMETIC_TRACK:
        return _arithmetic_panels(task, small)
    drawer = spec(task)
    if drawer is None or task.get("model") not in site_problems.PROBLEMS:  # the caption points at the text's example
        return "", ""
    if isinstance(drawer, Molecule):
        return _molecule_panels(task, small)
    if isinstance(drawer, Lattice):
        return _lattice_panels(task, drawer, small)
    if isinstance(drawer, BosonicChain):
        return _bosonic_panels(task, drawer, small)
    if isinstance(drawer, SpinNetwork):
        return _spin_network_panels(task, drawer, small)
    return _graph_panels(task, drawer, small)


def figure(task):
    """The task's picture at full size with its caption, or an empty string for a model that has none."""
    drawings, caption = _panels(task)
    return f"<figure class=picture>{drawings}<figcaption>{caption}</figcaption></figure>" if drawings else ""


def thumbnail(task):
    """The task's picture small enough for a card, or an empty string."""
    return _panels(task, small=True)[0]


def family_member(family):
    """The member a family's picture shows: the first of its largest scored size."""
    n = max(m["size"] for m in family["members"] if m["scored"])
    return next(m for m in family["members"] if m["size"] == n)


def family_figure(family):
    """The picture of one member, with a sentence on how the others differ from it, or an empty string."""
    member = family_member(family)
    drawings, caption = _panels(member["task"])
    if not drawings:
        return ""
    sizes = sorted({m["size"] for m in family["members"]})
    note = [f"The drawing is member {html.escape(member['label'])}, of {member['size']} qubits. The members have "
            f"{site_problems._and([str(n) for n in sizes])} qubits: the others are smaller lattices of the same kind."]
    drawer = spec(member["task"])
    if isinstance(drawer, Graph) and graph_bonds(member["task"], drawer)[1]:
        note.append("Every member has a random field of its own.")
    couplings = sorted({u for m in family["members"] if (u := hubbard_strengths(m["task"])[1]) is not None})
    if len(couplings) > 1:
        note.append(f"The members have U = {site_problems._and([f'{u:g}' for u in couplings])}, and the drawing shows U = "
                    f"{hubbard_strengths(member['task'])[1]:g}.")
    return f"<figure class=picture>{drawings}<figcaption><p>{' '.join(note)}</p>{caption}</figcaption></figure>"


def family_thumbnail(family):
    """The picture of a family's member small enough for a card, or an empty string."""
    return thumbnail(family_member(family)["task"])
