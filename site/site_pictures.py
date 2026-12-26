"""Pictures of what a task simulates, as inline SVG: a molecule with its orbitals, or a lattice with its sites.

There are two drawers, and a model is added as data in PICTURES, not as new drawing code:

- molecule_svg and orbitals_svg: a ball-and-stick drawing to scale, and the orbitals with the qubits each one has.
- lattice_svg: sites, the bonds between them and the two qubits of each site.

What a picture shows comes from the pinned files wherever they hold it: the geometry, the frozen and active orbitals,
their energies and the number of electrons from suite/hamiltonians/, the strength of the hopping and of the repulsion
from the task's Pauli terms, the bonds from site_problems, and the qubit numbers from the task. The names of the
orbitals, and the geometry of a molecule that has no file there, are typed here, and tests/test_site_pictures.py
compares them with the pinned text. A picture holds no figure of the board.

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
}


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
        left, top = (THUMB[0] - cols * px) / 2, (THUMB[1] - rows * py) / 2
    else:
        bw, bh, px, py = (56, 88, 150, 150) if cols < 2 else (50, 88, 74, 150)
        room = 62 if repulsion is not None else 0  # for the words beside the last site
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
        if repulsion is not None and i == marked:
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
    return _svg("lattice", W, top + rows * py + bh / 2 + 8, alt, "".join(out))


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


def _lattice_panels(task, small=False):
    spec, problem = PICTURES[task["model"]], site_problems.PROBLEMS[task["model"]]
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


def _panels(task, small=False):
    spec = PICTURES.get(task.get("model", ""))
    if spec is None or task["model"] not in site_problems.PROBLEMS:  # the caption points at the text's example
        return "", ""
    return (_molecule_panels if isinstance(spec, Molecule) else _lattice_panels)(task, small)


def figure(task):
    """The task's picture at full size with its caption, or an empty string for a model that has none."""
    drawings, caption = _panels(task)
    return f"<figure class=picture>{drawings}<figcaption>{caption}</figcaption></figure>" if drawings else ""


def thumbnail(task):
    """The task's picture small enough for a card, or an empty string."""
    return _panels(task, small=True)[0]
