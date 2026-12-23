"""Inline SVG charts: a task's best T-count after each merge, and a family's cost against size."""

import html
import math

# Series colours of the size chart, in fixed order; entries past the last share the grey of "other".
SERIES = ("#2a78d6", "#eb6834", "#1baa7a", "#8a4fd0")
OTHER = "#8a8a8a"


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


def running_best_svg(task_board, width=640, height=220, axis="t_count"):
    """Best value of `axis` over the merge sequence, baselines first.

    Each merged valid entry is a point at its own value; the line is the best
    value so far. Significant records are drawn highlighted. The chart is a
    view of the same receipts as the tables; it ranks nothing.
    """
    bases = [e for e in task_board["baselines"] if e["receipt"].get("passed")]
    subs = [e for e in task_board["submissions"] if e["receipt"].get("passed")]
    if not subs:
        return ""
    label = {"t_count": "T-count", "t_depth": "T-depth", "rotation_count": "rotation count",
             "rotation_depth": "rotation depth"}[axis]
    pts = [(0, min(e["receipt"]["resources"][axis] for e in bases), "baselines", False)] if bases else []
    for i, e in enumerate(subs, start=1):
        pts.append((i, e["receipt"]["resources"][axis], e["id"], e.get("level") == "significant_record"))
    run, best = [], None
    for x, v, _, _ in pts:
        best = v if best is None else min(best, v)
        run.append((x, best))
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    lo, hi = min(ys), max(ys)
    if lo == hi:
        lo, hi = lo * 0.9, hi * 1.1 + 1
    pad_l, pad_r, pad_t, pad_b = 64, 12, 12, 28
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    xmax = max(xs) or 1

    def sx(x):
        return pad_l + w * x / xmax

    def sy(y):
        return pad_t + h * (hi - y) / (hi - lo)

    path = []
    for k, (x, y) in enumerate(run):
        if k:
            path.append(f"L{sx(x):.1f},{sy(run[k - 1][1]):.1f}")
        path.append(f"{'M' if not k else 'L'}{sx(x):.1f},{sy(y):.1f}")
    out = [f'<svg class=chart viewBox="0 0 {width} {height}" role=img '
           f'aria-label="Best {label} after each merge">',
           f'<line class=ax x1={pad_l} y1={pad_t + h} x2={pad_l + w} y2={pad_t + h} />',
           f'<line class=ax x1={pad_l} y1={pad_t} x2={pad_l} y2={pad_t + h} />',
           f'<text x=4 y={pad_t + 10}>{hi:,.0f}</text><text x=4 y={pad_t + h}>{lo:,.0f}</text>',
           f'<text x={pad_l} y={height - 6}>baselines</text>',
           f'<text x={pad_l + w - 90} y={height - 6}>merge {xmax}</text>',
           f'<path class=run d="{" ".join(path)}" />']
    for x, y, sid, sig in pts:
        out.append(f'<circle class="pt{" sig" if sig else ""}" cx={sx(x):.1f} cy={sy(y):.1f} r=4>'
                   f"<title>{html.escape(sid)}: {label} {y:,}</title></circle>")
    out.append("</svg>")
    return "".join(out)
