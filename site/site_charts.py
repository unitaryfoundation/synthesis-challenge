"""Inline SVG charts: a task's entries on its two cost axes, the best value of each ranked axis over time, and a family's
cost against size."""

from datetime import datetime, timezone
import html
import math

# Series colours of the size chart, in fixed order; entries past the last share the grey of "other". Each is at least
# 3:1 against white, as WCAG 2.1 asks of a graphical object.
SERIES = ("#2a78d6", "#eb6834", "#138a63", "#8a4fd0")
OTHER = "#8a8a8a"

# How the progress charts tell a family's sizes apart: (line dash, point shape), in the order of the sizes. Colour is
# left to the entries, as in "Cost against size" on the same page, and no dash is the baselines' 6 4 there.
SIZE_STYLES = (("", "circle"), ("2 4", "square"), ("10 3 2 3", "diamond"), ("16 5", "triangle"))

# Point shapes around 0,0, each about as large as a circle of radius 5.
SHAPES = {"square": "m-4.5,-4.5h9v9h-9z", "diamond": "m0,-6.5l6.5,6.5l-6.5,6.5l-6.5,-6.5z", "triangle": "m0,-6.5l7,12h-14z"}


def marker(shape, x, y, cls, inner=""):
    """A point of `shape` (a key of SHAPES, or "circle") centred on x, y, with the class attribute `cls`."""
    if shape == "circle":
        return f"<circle class={cls} cx={x:.1f} cy={y:.1f} r=5>{inner}</circle>"
    return f'<path class={cls} d="M{x:.1f},{y:.1f}{SHAPES[shape]}">{inner}</path>'


# How the scatter draws each kind of entry: (colour, marker path around 0,0). The shape repeats what the colour says.
KINDS = {
    "instance_specific": (SERIES[0], "M-5,0A5,5 0 1 0 5,0A5,5 0 1 0 -5,0Z"),
    "general": (SERIES[1], "M0,-6L6,5H-6Z"),
    "baseline": ("#666666", "M-4.5,-4.5H4.5V4.5H-4.5Z"),
    "": (OTHER, "M0,-6.5L6.5,0L0,6.5L-6.5,0Z"),
}


def _ceiling(v):
    """The smallest of 1, 1.5, 2, 3, 4, 5, 6 or 8 times a power of ten that is at least v, for a round axis."""
    if v <= 0:
        return 1
    p = 10 ** math.floor(math.log10(v))
    return next(int(m * p) if m * p >= 1 else 1 for m in (1, 1.5, 2, 3, 4, 5, 6, 8, 10) if m * p >= v)


def size_chart_svg(series, axis, label, scored, width=640, height=260):
    """One ranked axis against system size, a line per entry.

    `series` is [{"id", "colour", "baseline", "points": [(size, value)]}] in
    drawing order, and `scored` maps each size to whether it counts. Sizes that
    do not count have hollow markers. The value axis starts at zero.
    """
    sizes = sorted(scored)
    top = _ceiling(max((v for s in series for _, v in s["points"]), default=0))
    pad_l, pad_r, pad_t, pad_b = 64, 20, 14, 40
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    span = max(sizes[-1] - sizes[0], 1)

    def sx(n):
        return pad_l + 16 + (w - 32) * (n - sizes[0]) / span

    def sy(v):
        return pad_t + h * (1 - v / top)

    out = [f'<svg class="chart sizechart" viewBox="0 0 {width} {height}" role=img '
           f'aria-label="{html.escape(label)} against number of qubits">'
           f'<desc>{html.escape(label)} against system size ({sizes[0]} to {sizes[-1]} qubits) '
           f'for {len(series)} {"entry" if len(series) == 1 else "entries"}.</desc>']
    for tick in sorted({0, top // 2, top}):
        out.append(f'<line class={"ax" if not tick else "grid"} x1={pad_l} y1={sy(tick):.1f} x2={pad_l + w} y2={sy(tick):.1f} />'
                   f'<text x={pad_l - 8} y={sy(tick) + 4:.1f} text-anchor=end>{tick:,}</text>')
    for n in sizes:
        out.append(f'<text x={sx(n):.1f} y={pad_t + h + 16} text-anchor=middle>{n} qubits</text>')
        if not scored[n]:
            out.append(f'<text x={sx(n):.1f} y={pad_t + h + 30} text-anchor=middle>not scored</text>')
    for s in series:
        pts = sorted(s["points"])
        dash = ' stroke-dasharray="6 4"' if s["baseline"] else ""
        path = " ".join(f"{'L' if i else 'M'}{sx(n):.1f},{sy(v):.1f}" for i, (n, v) in enumerate(pts))
        out.append(f'<path class=series d="{path}" stroke="{s["colour"]}"{dash} />')
        for n, v in pts:
            out.append(f'<circle cx={sx(n):.1f} cy={sy(v):.1f} r=4.5 stroke="{s["colour"]}" '
                       f'fill="{s["colour"] if scored[n] else "#fff"}"><title>{html.escape(s["id"])}: {html.escape(label)} '
                       f"{v:,} at {n} qubits{'' if scored[n] else ' (not scored)'}</title></circle>")
    out.append("</svg>")
    return "".join(out)


def size_chart_table(series, label, scored):
    """Visually hidden data table mirroring size_chart_svg for screen readers."""
    sizes = sorted(scored)
    head = "".join(f"<th>{n} qubits{'' if scored[n] else ' (not scored)'}</th>" for n in sizes)
    rows = []
    for s in series:
        by_n = dict(s["points"])
        cells = "".join(
            f"<td data-label='{n} qubits{'' if scored[n] else ' (not scored)'}'>{by_n[n]:,}</td>"
            if n in by_n else f"<td data-label='{n} qubits{'' if scored[n] else ' (not scored)'}'>-</td>"
            for n in sizes
        )
        rows.append(f"<tr><td data-label=Entry>{html.escape(s['id'])}</td>{cells}</tr>")
    return (f"<table class=sr-only><caption>{html.escape(label)} against number of qubits</caption>"
            f"<thead><tr><th>Entry</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>")


def _axis(values):
    """(position, ticks, is_log) for one axis: position maps a value to 0..1, and every tick lies in that range.

    The scale is logarithmic, because the costs of one task's entries can differ a hundredfold. It runs a little past the
    values at both ends. A value of zero has no logarithm, so an axis that has one is linear from zero.
    """
    lo, hi = min(values), max(values)
    if lo <= 0:
        top = _ceiling(hi)
        return (lambda v: v / top), sorted({0, top // 2, top}), False
    a, b = math.log10(lo), math.log10(hi)
    pad = max((b - a) * 0.06, 0.02)
    while True:
        a, b = a - pad, b + pad
        # The coarsest set of round whole numbers with three ticks in range, or two of the finest.
        for steps in ((10,), (10, 20, 50), (10, 15, 20, 30, 40, 50, 60, 80), range(10, 100, 5), range(10, 100),
                      range(100, 1000, 5), range(100, 1000)):
            unit = 100 if steps[0] == 100 else 10
            ticks = sorted({m * 10 ** k // unit for k in range(math.floor(a), math.ceil(b) + 1) if k >= 0 for m in steps
                            if m * 10 ** k % unit == 0 and a <= math.log10(m * 10 ** k // unit) <= b})
            if len(ticks) >= 3:
                break
        if len(ticks) >= 2:
            return (lambda v: (math.log10(v) - a) / (b - a)), ticks[::math.ceil(len(ticks) / 8)], True


def _spread(wanted, gap, lo, hi):
    """Positions near the sorted `wanted` ones, at least `gap` apart and, if they all fit, within lo..hi."""
    out = []
    for y in wanted:
        out.append(max(y, out[-1] + gap if out else lo))
    if out and out[-1] > hi:
        out[-1] = hi
        for i in range(len(out) - 2, -1, -1):
            out[i] = min(out[i], out[i + 1] - gap)
    return out


def staircase(points):
    """The ids of the points that no other point beats on both plotted axes: none is as low or lower on x and on y and
    lower on one. This ignores the budget axis, so a Pareto frontier point can be off it."""
    return {p["id"] for p in points
            if not any(q["x"] <= p["x"] and q["y"] <= p["y"] and (q["x"], q["y"]) != (p["x"], p["y"]) for q in points)}


def scatter_svg(points, x_label, y_label, width=720, height=380):
    """Every entry of a task on its two cost axes; cheaper is down and to the left.

    `points` is [{"id", "href", "kind", "x", "y", "ancillas", "frontier"}], with `kind` a key of KINDS. Entries on the
    Pareto frontier are outlined, and named where their markers leave room (see `_named`). A step line under the
    markers joins the staircase (see `staircase`). Each marker links to its entry.
    """
    pad_l, pad_r, pad_t, pad_b = 72, 16, 14, 46
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    fx, x_ticks, x_log = _axis([p["x"] for p in points])
    fy, y_ticks, y_log = _axis([p["y"] for p in points])

    def sx(v):
        return pad_l + 10 + (w - 20) * fx(v)

    def sy(v):
        return pad_t + 10 + (h - 20) * (1 - fy(v))

    n_front = sum(1 for p in points if p["frontier"])
    out = [f'<svg class="chart scatter" viewBox="0 0 {width} {height}" role=group '
           f'aria-label="{html.escape(y_label)} against {html.escape(x_label)} of every valid entry">'
           f'<desc>{len(points)} valid entries plotted by {html.escape(x_label)} and {html.escape(y_label)}; '
           f'{n_front} on the Pareto frontier. Cheaper is down and to the left.</desc>']
    for t in y_ticks:
        out.append(f"<line class=grid x1={pad_l} y1={sy(t):.1f} x2={pad_l + w} y2={sy(t):.1f} />"
                   f"<text x={pad_l - 8} y={sy(t) + 4:.1f} text-anchor=end>{t:,}</text>")
    for t in x_ticks:
        out.append(f"<line class=grid x1={sx(t):.1f} y1={pad_t} x2={sx(t):.1f} y2={pad_t + h} />"
                   f"<text x={sx(t):.1f} y={pad_t + h + 16} text-anchor=middle>{t:,}</text>")
    out.append(_axis_titles(x_label + (" (log scale)" if x_log else ""), y_label + (" (log scale)" if y_log else ""),
                            pad_l + w / 2, height - 8, pad_t + h / 2))
    # The staircase runs across from each of its points, then down to the next. Its segments are horizontal or vertical,
    # so they stay straight on a log scale; the corners go through the same sx and sy as the markers.
    stair = staircase(points)
    steps = sorted({(p["x"], p["y"]) for p in points if p["id"] in stair})
    if len(steps) > 1:
        (x0, y0), rest = steps[0], steps[1:]
        d = f"M{sx(x0):.1f},{sy(y0):.1f}" + "".join(f"H{sx(x):.1f}V{sy(y):.1f}" for x, y in rest)
        out.append(f'<path class=stair d="{d}" />')
    ordered = sorted(points, key=lambda p: p["frontier"])  # the frontier is drawn last, on top
    # Wider targets for the pointer go below every marker, so that a near neighbour's marker still takes its own click.
    for p in ordered:
        out.append(f'<a href="{html.escape(p["href"])}" tabindex=-1 aria-hidden=true>'
                   f'<circle class=hit cx={sx(p["x"]):.1f} cy={sy(p["y"]):.1f} r=12><title>{_point_text(p, x_label, y_label)}'
                   "</title></circle></a>")
    marks, half = [], pad_l + w * 0.55
    to_name = _named(points, stair, sx, sy)
    for right in (True, False):  # a name goes on the side of its point that has room for it
        named = sorted((p for p in points if p["id"] in to_name and (sx(p["x"]) < half) is right),
                       key=lambda p: (sy(p["y"]), -sx(p["x"])))
        if not named:
            continue
        xs, ys = [sx(p["x"]) for p in named], [sy(p["y"]) for p in named]
        edge = max(xs) + 22 if right else min(xs) - 22
        rows = _spread(ys, min(24, (h - 16) / len(named)), pad_t + 8, pad_t + h - 8)
        shift = max(pad_t + 8 - rows[0], min(0, (sum(ys) - sum(rows)) / len(ys)))
        for p, x0, y0, row in zip(named, xs, ys, rows):
            y = row + shift
            name = p["id"] if len(p["id"]) <= 46 else p["id"][:45] + "\u2026"
            out.append(f'<line class=leader x1={x0:.1f} y1={y0:.1f} x2={edge - (4 if right else -4):.1f} y2={y:.1f} />')
            marks.append(f'<text class=name x={edge:.1f} y={y + 4:.1f} text-anchor={"start" if right else "end"}>{html.escape(name)}</text>')
    for p in ordered:
        colour, shape = KINDS[p["kind"]]
        text = _point_text(p, x_label, y_label)
        out.append(f'<a href="{html.escape(p["href"])}" aria-label="{text}"><path class="mark{" front" if p["frontier"] else ""}" '
                   f'transform="translate({sx(p["x"]):.1f},{sy(p["y"]):.1f})" d="{shape}" fill="{colour}"><title>{text}</title></path></a>')
    return "".join(out + marks) + "</svg>"


def _named(points, stair, sx, sy, gap=16):
    """The ids of the frontier points to name: the ends of the staircase, the rest of it, then the frontier points off
    it, each only where its marker is at least `gap` from those of the points named before it. A tight cluster gets a
    few names rather than a wall of them; every point keeps its title, and the table lists them all."""
    front = sorted((p for p in points if p["frontier"]), key=lambda p: (p["x"], p["y"]))
    on = [p for p in front if p["id"] in stair]
    order = on[:1] + on[-1:] + on[1:-1] + [p for p in front if p["id"] not in stair]
    named, at = set(), []
    for p in order:
        x, y = sx(p["x"]), sy(p["y"])
        if p["id"] not in named and all(math.hypot(x - a, y - b) >= gap for a, b in at):
            named.add(p["id"])
            at.append((x, y))
    return named


def scatter_table(points, x_label, y_label):
    """Visually hidden data table mirroring scatter_svg for screen readers."""
    budget = points[0].get("budget", "ancillas") if points else "ancillas"
    blbl = html.escape(budget.capitalize())
    xlbl = html.escape(x_label)
    ylbl = html.escape(y_label)
    stair = staircase(points)
    rows = "".join(
        f"<tr><td data-label=Entry>{html.escape(p['id'])}</td><td data-label='{xlbl}'>{_figure(p['x'])}</td>"
        f"<td data-label='{ylbl}'>{_figure(p['y'])}</td>"
        f"<td data-label='{blbl}'>{p['ancillas']}</td><td data-label=Frontier>{'yes' if p['frontier'] else 'no'}</td>"
        f"<td data-label=Staircase>{'yes' if p['id'] in stair else 'no'}</td></tr>"
        for p in points
    )
    return (f"<table class=sr-only><caption>{ylbl} against {xlbl}</caption>"
            f"<thead><tr><th>Entry</th><th>{xlbl}</th><th>{ylbl}</th>"
            f"<th>{blbl}</th><th>Frontier</th><th>Staircase</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def _figure(v):
    """A figure in a tooltip: an integer with its thousands, a double (alpha x T per use) to one decimal."""
    return f"{v:,.1f}" if isinstance(v, float) else f"{v:,}"


def _point_text(p, x_label, y_label):
    """A point's tooltip. Its budget is ancillas, or logical qubits where `budget` says so (the block-encoding track)."""
    budget = p.get("budget", "ancillas")
    one = budget[:-1] if budget.endswith("s") else budget
    return html.escape(f"{p['id']}: {x_label} {_figure(p['x'])}, {y_label} {_figure(p['y'])}, "
                       f"{p['ancillas']} {one if p['ancillas'] == 1 else budget}"
                       + (", on the Pareto frontier" if p["frontier"] else ""))


def _axis_titles(x_title, y_title, x_mid, x_base, y_mid):
    return (f"<text class=title x={x_mid:.0f} y={x_base} text-anchor=middle>{html.escape(x_title)}</text>"
            f'<text class=title transform="translate(12,{y_mid:.0f}) rotate(-90)" text-anchor=middle>{html.escape(y_title)}</text>')


def _month_starts(lo, hi, months):
    """The first of each month from `lo` to `hi`, in seconds since the epoch, keeping one month in `months`: every month
    for 1, January, April, July and October for 3, each January for 12, every other January (even years) for 24."""
    first = datetime.fromtimestamp(lo, timezone.utc)
    n, out = first.year * 12 + first.month - 1, []
    while (t := datetime(n // 12, n % 12 + 1, 1, tzinfo=timezone.utc).timestamp()) <= hi:
        if t >= lo and n % months == 0:
            out.append(round(t))
        n += 1
    return out


def _time_ticks(lo, hi):
    """Round UTC times from `lo` to `hi`, in seconds since the epoch, at most seven of them, and their labels.

    Up to about fourteen weeks, ticks are whole hours or days apart. Past that they fall on the first of each month, or
    of each quarter or year when months would crowd, and name the month and year, so no two labels are the same.
    """
    for hours in (1, 2, 3, 6, 12, 24, 48, 72, 168, 336):
        step = hours * 3600
        ticks = list(range(math.ceil(lo / step) * step, math.floor(hi) + 1, step))
        if len(ticks) <= 7:
            break
    else:
        hours = None
        for months in (1, 3, 12, 24, 60, 120, 600):
            ticks = _month_starts(lo, hi, months)
            if len(ticks) <= 7:
                break
    ticks = ticks or [round(lo)]

    def text(i, t):
        when = datetime.fromtimestamp(t, timezone.utc)
        if hours is None:
            return when.strftime("%b %Y" if months < 12 else "%Y")
        day = when.strftime("%d %b").lstrip("0")
        # Within a day, a tick names the day only at midnight and at the first tick.
        return day if hours >= 24 or t % 86400 == 0 else f"{day} {when:%H:%M}" if i == 0 else f"{when:%H:%M}"

    return [(t, text(i, t)) for i, t in enumerate(ticks)]


def _when(x, timed):
    return datetime.fromtimestamp(x, timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if timed else f"merge {x}"


def progress_svg(series, label, *, start, end, timed, what="task", width=720, height=230):
    """The best value of one ranked axis so far, against when each entry merged, or against merge order.

    `series` is [{"name", "base", "points": [(x, value, id, significant)]}], with x in seconds since the epoch when
    `timed`, else an entry's place in merge order (1, 2, ...). A series may also give a "dash" pattern for its line and
    a "shape" of SHAPES for its points, as a family's sizes do. Every series is drawn in the board's accent, because on
    a family page the colours stand for entries. Each series is a step line that starts at its best baseline `base` (or
    its first point) at `start` and runs on to `end`, a point for each entry at its own value. One series alone also
    gets a dashed line at its best baseline. Significant records are drawn highlighted. The chart is a view of the same
    receipts as the tables; it ranks nothing.
    """
    values = [v for s in series for _, v, _, _ in s["points"]] + [s["base"] for s in series if s["base"] is not None]
    f, ticks, is_log = _axis(values)
    pad_l, pad_r, pad_t, pad_b = 72, 16, 12, 46
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    span = max(end - start, 1)

    def sx(x):
        return pad_l + 14 + (w - 28) * (x - start) / span

    def sy(v):
        return pad_t + 8 + (h - 16) * (1 - f(v))

    n_pts = sum(len(s["points"]) for s in series)
    out = [f'<svg class="chart progress" viewBox="0 0 {width} {height}" role=img '
           f'aria-label="Best {html.escape(label)} so far, against {"the date of each merge" if timed else "merge order"}">'
           f'<desc>Best {html.escape(label)} over {n_pts} {"entry" if n_pts == 1 else "entries"} '
           f'in {"time" if timed else "merge"} order across {len(series)} '
           f'{"series" if len(series) == 1 else "series"}.</desc>']
    for t in ticks:
        out.append(f"<line class=grid x1={pad_l} y1={sy(t):.1f} x2={pad_l + w} y2={sy(t):.1f} />"
                   f"<text x={pad_l - 8} y={sy(t) + 4:.1f} text-anchor=end>{t:,}</text>")
    if timed:
        marks = [(x, text) for x, text in _time_ticks(start, end) if start <= x <= end]
    else:
        every = _ceiling(end / 12)
        marks = [(0, "baseline")] if start == 0 else []
        marks += [(i, str(i)) for i in range(1, end + 1) if i == 1 or i % every == 0]
    out += [f"<line class=ax x1={sx(x):.1f} y1={pad_t + h} x2={sx(x):.1f} y2={pad_t + h + 4} />"
            f"<text x={sx(x):.1f} y={pad_t + h + 16} text-anchor=middle>{html.escape(text)}</text>" for x, text in marks]
    out.append(_axis_titles("Merged on main (UTC)" if timed else f"Entries to this {what}, in merge order",
                            label[0].upper() + label[1:] + (" (log scale)" if is_log else ""),
                            pad_l + w / 2, height - 8, pad_t + h / 2))
    if len(series) == 1 and series[0]["base"] is not None:
        y = sy(series[0]["base"])
        out.append(f"<line class=ref x1={pad_l} y1={y:.1f} x2={pad_l + w} y2={y:.1f} />")
    for s in series:
        dash = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
        best = s["base"] if s["base"] is not None else s["points"][0][1]
        path = [f"M{sx(start):.1f},{sy(best):.1f}"]
        for x, v, _, _ in s["points"]:
            if v < best:
                path.append(f"H{sx(x):.1f}V{sy(v):.1f}")
                best = v
        path.append(f"H{sx(end):.1f}")
        out.append(f'<path class=run d="{"".join(path)}"{dash} />')
    for s in series:
        for x, v, sid, sig in s["points"]:
            name = f"{s['name']}, " if len(series) > 1 else ""
            out.append(marker(s.get("shape", "circle"), sx(x), sy(v), f'"pt{" sig" if sig else ""}"',
                              f"<title>{html.escape(sid)}: {name}{html.escape(label)} {_figure(v)}, {_when(x, timed)}"
                              f"{', a significant record' if sig else ''}</title>"))
    out.append("</svg>")
    return "".join(out)


def progress_table(series, label, *, timed):
    """Visually hidden data table mirroring progress_svg for screen readers."""
    rows = []
    multi = len(series) > 1
    when_lbl = "Merged" if timed else "Order"
    lbl = html.escape(label)
    for s in series:
        for x, v, sid, sig in s["points"]:
            ser_cell = f"<td data-label=Series>{html.escape(s['name'])}</td>" if multi else ""
            rows.append(f"<tr>{ser_cell}<td data-label=Entry>{html.escape(sid)}</td>"
                        f"<td data-label='{when_lbl}'>{html.escape(_when(x, timed))}</td>"
                        f"<td data-label='{lbl}'>{_figure(v)}</td>"
                        f"<td data-label=Significant>{'yes' if sig else 'no'}</td></tr>")
    ser_head = "<th>Series</th>" if multi else ""
    return (f"<table class=sr-only><caption>Best {lbl} so far</caption>"
            f"<thead><tr>{ser_head}<th>Entry</th><th>{when_lbl}</th>"
            f"<th>{lbl}</th><th>Significant</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>")
