"""Inline SVG charts: a task's entries on its two cost axes and its best T-count after each merge, and a family's cost
against size."""

import html
import math

# Series colours of the size chart, in fixed order; entries past the last share the grey of "other".
SERIES = ("#2a78d6", "#eb6834", "#1baa7a", "#8a4fd0")
OTHER = "#8a8a8a"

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
           f'aria-label="{html.escape(label)} against number of qubits">']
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


def scatter_svg(points, x_label, y_label, width=720, height=380):
    """Every entry of a task on its two cost axes; cheaper is down and to the left.

    `points` is [{"id", "href", "kind", "x", "y", "ancillas", "frontier"}], with `kind` a key of KINDS. Entries on the
    Pareto frontier are outlined and named. Each marker links to its entry.
    """
    pad_l, pad_r, pad_t, pad_b = 72, 16, 14, 46
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    fx, x_ticks, x_log = _axis([p["x"] for p in points])
    fy, y_ticks, y_log = _axis([p["y"] for p in points])

    def sx(v):
        return pad_l + 10 + (w - 20) * fx(v)

    def sy(v):
        return pad_t + 10 + (h - 20) * (1 - fy(v))

    out = [f'<svg class="chart scatter" viewBox="0 0 {width} {height}" role=group '
           f'aria-label="{html.escape(y_label)} against {html.escape(x_label)} of every valid entry">']
    for t in y_ticks:
        out.append(f"<line class=grid x1={pad_l} y1={sy(t):.1f} x2={pad_l + w} y2={sy(t):.1f} />"
                   f"<text x={pad_l - 8} y={sy(t) + 4:.1f} text-anchor=end>{t:,}</text>")
    for t in x_ticks:
        out.append(f"<line class=grid x1={sx(t):.1f} y1={pad_t} x2={sx(t):.1f} y2={pad_t + h} />"
                   f"<text x={sx(t):.1f} y={pad_t + h + 16} text-anchor=middle>{t:,}</text>")
    out.append(_axis_titles(x_label + (" (log scale)" if x_log else ""), y_label + (" (log scale)" if y_log else ""),
                            pad_l + w / 2, height - 8, pad_t + h / 2))
    ordered = sorted(points, key=lambda p: p["frontier"])  # the frontier is drawn last, on top
    # Wider targets for the pointer go below every marker, so that a near neighbour's marker still takes its own click.
    for p in ordered:
        out.append(f'<a href="{html.escape(p["href"])}" tabindex=-1 aria-hidden=true>'
                   f'<circle class=hit cx={sx(p["x"]):.1f} cy={sy(p["y"]):.1f} r=12><title>{_point_text(p, x_label, y_label)}'
                   "</title></circle></a>")
    marks, half = [], pad_l + w * 0.55
    for right in (True, False):  # a name goes on the side of its point that has room for it
        named = sorted((p for p in points if p["frontier"] and (sx(p["x"]) < half) is right), key=lambda p: (sy(p["y"]), -sx(p["x"])))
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


def _point_text(p, x_label, y_label):
    return html.escape(f"{p['id']}: {x_label} {p['x']:,}, {y_label} {p['y']:,}, "
                       f"{p['ancillas']} ancilla{'' if p['ancillas'] == 1 else 's'}"
                       + (", on the Pareto frontier" if p["frontier"] else ""))


def _axis_titles(x_title, y_title, x_mid, x_base, y_mid):
    return (f"<text class=title x={x_mid:.0f} y={x_base} text-anchor=middle>{html.escape(x_title)}</text>"
            f'<text class=title transform="translate(12,{y_mid:.0f}) rotate(-90)" text-anchor=middle>{html.escape(y_title)}</text>')


def running_best_svg(task_board, width=720, height=260, axis="t_count"):
    """Best value of `axis` over the merge sequence, baselines first.

    Each merged valid entry is a point at its own value; the line is the best
    value so far, and the dashed line the best baseline. Significant records
    are drawn highlighted. The chart is a view of the same receipts as the
    tables; it ranks nothing.
    """
    bases = [e for e in task_board["baselines"] if e["receipt"].get("passed")]
    subs = [e for e in task_board["submissions"] if e["receipt"].get("passed")]
    if not subs:
        return ""
    label = {"t_count": "T-count", "t_depth": "T-depth", "rotation_count": "rotation count",
             "rotation_depth": "rotation depth"}[axis]
    pts = [(0, min(e["receipt"]["resources"][axis] for e in bases), "best baseline", False)] if bases else []
    for i, e in enumerate(subs, start=1):
        pts.append((i, e["receipt"]["resources"][axis], e["id"], e.get("level") == "significant_record"))
    f, ticks, is_log = _axis([p[1] for p in pts])
    pad_l, pad_r, pad_t, pad_b = 72, 16, 12, 46
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    first = 0 if bases else 1

    def sx(i):
        return pad_l + 30 + (w - 60) * (i - first) / max(len(subs) - first, 1)

    def sy(v):
        return pad_t + 8 + (h - 16) * (1 - f(v))

    out = [f'<svg class=chart viewBox="0 0 {width} {height}" role=img '
           f'aria-label="Best {label} after each merge">']
    for t in ticks:
        out.append(f"<line class=grid x1={pad_l} y1={sy(t):.1f} x2={pad_l + w} y2={sy(t):.1f} />"
                   f"<text x={pad_l - 8} y={sy(t) + 4:.1f} text-anchor=end>{t:,}</text>")
    if bases:
        out.append(f"<text x={sx(0):.1f} y={pad_t + h + 16} text-anchor=middle>baseline</text>"
                   f"<line class=ref x1={pad_l} y1={sy(pts[0][1]):.1f} x2={pad_l + w} y2={sy(pts[0][1]):.1f} />")
    every = _ceiling(len(subs) / 12)
    out += [f"<text x={sx(i):.1f} y={pad_t + h + 16} text-anchor=middle>{i}</text>"
            for i in range(1, len(subs) + 1) if i == 1 or i % every == 0]
    out.append(_axis_titles("Entries to this task, in merge order",
                            label[0].upper() + label[1:] + (" (log scale)" if is_log else ""),
                            pad_l + w / 2, height - 8, pad_t + h / 2))
    path, best = [], None
    for x, v, _, _ in pts:
        if best is None:
            path.append(f"M{sx(x):.1f},{sy(v):.1f}")
            best = v
        else:
            path.append(f"L{sx(x):.1f},{sy(best):.1f}")
            if v < best:
                path.append(f"L{sx(x):.1f},{sy(v):.1f}")
                best = v
    out.append(f'<path class=run d="{" ".join(path)}" />')
    for x, y, sid, sig in pts:
        out.append(f'<circle class="pt{" sig" if sig else ""}" cx={sx(x):.1f} cy={sy(y):.1f} r=5>'
                   f"<title>{html.escape(sid)}: {label} {y:,}{', a significant record' if sig else ''}</title></circle>")
    out.append("</svg>")
    return "".join(out)
