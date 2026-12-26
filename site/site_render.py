# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: site/site_render.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: synthesis site constants and navigation; analytics off until a site id is set; code-specific
#     helpers (distance badges, construction math, trial counts, model credits) dropped; a draft banner added;
#     pipe tables added to the Markdown subset
"""Shared HTML helpers: site URLs, safe URL and JSON embedding, the page head and Markdown.

Also the author formatting, and the hero and footer every page carries.
"""

import html
import json
import re
import urllib.parse

from site_assets import GH_ICON, HERO_FLOW, MARK, MARK_SPRITE, UF_LOGO

REPO_ROOT = "https://github.com/unitaryfoundation/synthesis-challenge"
REPO = REPO_ROOT + "/blob/main"
# Public base URL of the deployed site: canonical URLs, share tags and the
# sitemap. The board is served from the repository's GitHub Pages URL.
SITE_URL = "https://unitaryfoundation.github.io/synthesis-challenge"
SITE_NAME = "Synthesis Challenge"
SITE_DESCRIPTION = (
    "An open, automatically verified leaderboard for fault-tolerant circuits for Hamiltonian "
    "evolution: every Clifford+T entry is checked to epsilon = 1e-3 and ranked on per-task "
    "Pareto frontiers of T-count, T-depth and ancillas."
)

# The challenges, with one line each. Every one of their sites shows this block in its footer.
CHALLENGES = (
    ("QEC Challenge", "https://qecchallenge.com/", "Find better quantum error-correcting codes."),
    ("Decoder Challenge", "https://unitaryfoundation.github.io/decoder-challenge/", "Build better decoders for those codes."),
    ("Synthesis Challenge", SITE_URL + "/", "Find cheaper fault-tolerant circuits for Hamiltonian evolution."),
)

# Plausible's per-site script URL is public configuration, not a secret.
# Intentionally left disabled (None) for launch (#46): no third-party analytics
# script is emitted.
PLAUSIBLE_SCRIPT_SRC = None

OG_IMAGE_PATH = "og-image.png"
# Short content hash of the card the current build wrote, set by build.py and
# appended to the share URL as ?v=..., so platforms that cache share images by
# URL fetch a redrawn card. None (no query string) outside a build.
OG_IMAGE_VERSION = None
OG_IMAGE_WIDTH = 1200
OG_IMAGE_HEIGHT = 630
OG_IMAGE_ALT = "Synthesis Challenge — Verified Clifford+T Hamiltonian evolution leaderboard by Unitary Foundation"

_SAFE_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_SAFE_DATA_SCRIPT_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


def safe_url(value, *, allow_relative=True):
    """Return an attribute-escaped HTTP(S) or local URL, rejecting active schemes and parser-confusing controls.

    Use this for submission-derived destinations; escaping alone does not
    reject active schemes such as ``javascript:``.

    """
    value = str(value)
    if not value or any(ord(c) < 0x20 or ord(c) == 0x7F for c in value):
        raise ValueError(f"unsafe URL: {value!r}")
    if value.startswith("//") or "\\" in value:
        raise ValueError(f"unsafe URL: {value!r}")
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme:
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"unsafe URL scheme: {value!r}")
    elif not allow_relative:
        raise ValueError(f"relative URL not allowed: {value!r}")
    return html.escape(value, quote=True)


def json_for_html(value, **kwargs):
    """Serialize JSON for an HTML raw-text context.

    JSON string escaping alone does not protect a ``<script>`` element because
    the HTML parser recognizes ``</script>`` before JavaScript/JSON parsing.
    Neutralize every HTML-significant character plus JavaScript's historical
    line separators in one shared helper used by every embedded data block.
    """
    encoded = json.dumps(value, **kwargs)
    for char, replacement in (
        ("&", "\\u0026"),
        ("<", "\\u003c"),
        (">", "\\u003e"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
    ):
        encoded = encoded.replace(char, replacement)
    return encoded


def json_data_script(element_id, value, **kwargs):
    """Return an inert, parseable JSON data element safe against ``</script>``."""
    if not _SAFE_DATA_SCRIPT_ID.fullmatch(element_id):
        raise ValueError(f"unsafe JSON data element id: {element_id!r}")
    payload = json_for_html(value, **kwargs)
    return f'<script id="{element_id}" type="application/json">{payload}</script>'


def plausible_snippet(custom_properties=None):
    """Plausible's cookie-free tracker plus conservative site-wide options.

    The properties describe public page content, never a visitor.  Encoding the
    options as JSON and escaping ``<`` keeps values safe inside an inline script
    even if a future submission-controlled label contains HTML-like text.
    """
    if not PLAUSIBLE_SCRIPT_SRC:
        return ""
    options = {"outboundLinks": True, "fileDownloads": True}
    if custom_properties:
        options["customProperties"] = custom_properties
    encoded = json_for_html(options, sort_keys=True, separators=(",", ":"))
    return (
        "<!-- Privacy-friendly analytics by Plausible -->"
        f'<script async src="{html.escape(PLAUSIBLE_SCRIPT_SRC, quote=True)}">'
        "</script><script>"
        "window.plausible=window.plausible||function(){"
        "(plausible.q=plausible.q||[]).push(arguments)},"
        "plausible.init=plausible.init||function(i){plausible.o=i||{}};"
        f"plausible.init({encoded})</script>"
    )


def og_image_url():
    """Return the absolute share-card URL, versioned by the card's content hash once built."""
    url = f"{SITE_URL}/{OG_IMAGE_PATH}"
    return f"{url}?v={OG_IMAGE_VERSION}" if OG_IMAGE_VERSION else url


def discovery_meta(title, path, description):
    """Return the description, canonical URL and OpenGraph/Twitter tags.

    ``path`` is the page's path below SITE_URL ("" for the board). Emits the
    1200x630 ``og-image.png`` preview card (see og_image_url) and ``summary_large_image``
    Twitter card; Twitter reads the title and description from the og: tags.
    """
    url = html.escape(f"{SITE_URL}/{path}", quote=True)
    img = html.escape(og_image_url(), quote=True)
    alt = html.escape(OG_IMAGE_ALT, quote=True)
    t = html.escape(title, quote=True)
    dsc = html.escape(description, quote=True)
    return (
        f'<meta name=description content="{dsc}">'
        f'<link rel=canonical href="{url}">'
        f'<meta property=og:type content=website><meta property=og:site_name content="{SITE_NAME}">'
        f'<meta property=og:title content="{t}"><meta property=og:description content="{dsc}">'
        f'<meta property=og:url content="{url}">'
        f'<meta property=og:image content="{img}">'
        f'<meta property=og:image:width content="{OG_IMAGE_WIDTH}">'
        f'<meta property=og:image:height content="{OG_IMAGE_HEIGHT}">'
        f'<meta property=og:image:alt content="{alt}">'
        f'<meta name=twitter:card content=summary_large_image>'
        f'<meta name=twitter:image content="{img}">'
    )


def head(title, rel="", page_properties=None, path=None, description=None):
    """Return the page head.

    Pass ``path`` (below SITE_URL) to give the page a canonical URL and share
    tags; ``description`` defaults to the site's.
    """
    return "".join(
        [
            "<!doctype html><html lang=en><head><meta charset=utf-8>",
            '<meta name=viewport content="width=device-width,initial-scale=1">',
            f"<title>{html.escape(title)}</title>",
            discovery_meta(title, path, description or SITE_DESCRIPTION) if path is not None else "",
            f'<link rel=icon type="image/svg+xml" href="{rel}favicon.svg">',
            f'<link rel=stylesheet href="{rel}style.css">',
            f'<link rel=alternate type="application/rss+xml" title="{SITE_NAME}: new entries" href="{rel}feed.xml">',
            plausible_snippet(page_properties),
            f'</head><body><a class=skip href="#main">Skip to content</a>{MARK_SPRITE}',
        ]
    )


_MD_TOKEN = re.compile(r"`(?P<code>[^`]+)`|\[(?P<text>[^\]]+)\]\((?P<url>https?://[^)\s]+)\)")
_SUPERSCRIPT = re.compile(r"\be\^\{([^{}<>]{1,20})\}")
_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")


# Pipe tables: a cell boundary is a '|' not escaped as '\|'. A table ends at a line that starts another block.
_TABLE_PIPE = re.compile(r"(?<!\\)\|")
_TABLE_DELIMITER = re.compile(r"\s*(:?)-+(:?)\s*")
_TABLE_END = re.compile(r"\s*(```|#{1,4}\s|[-*]\s)")


def _table_cells(line, *, always=False):
    """The cells of a pipe-table row, or None for a line that cannot be a table's header.

    A header has an unescaped '|' and starts no other block. A leading and a trailing '|' are dropped, and an
    escaped '\\|' stands for a literal '|' in the cell. With `always`, any line is split, as a body row is.
    """
    s = line.strip()
    if not always and (not _TABLE_PIPE.search(s) or _TABLE_END.match(line)):
        return None
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in _TABLE_PIPE.split(s)]


def _table_alignment(line, width):
    """Each column's alignment attribute if `line` is a delimiter row for `width` columns, else None."""
    if not _TABLE_PIPE.search(line) or _TABLE_END.match(line):
        return None
    cells = _table_cells(line, always=True)
    if len(cells) != width:
        return None
    align = []
    for c in cells:
        m = _TABLE_DELIMITER.fullmatch(c)
        if not m:
            return None
        align.append({(":", ":"): " class=c", ("", ":"): " class=r"}.get(m.groups(), ""))
    return align


def formulas(escaped):
    """HTML-escaped text with each exponential, such as e^{-iHt}, set with a superscript."""
    return _SUPERSCRIPT.sub(lambda m: f"e<sup>{m.group(1).replace('-', '&minus;')}</sup>", escaped)


def md_to_html(md, *, ugc=True):
    """Render the small Markdown subset allowed in research notes and fieldnotes.

    Render the deliberately small markdown subset allowed in research notes
    and fieldnotes (headings, bold, inline code, fenced code, lists, links,
    pipe tables, paragraphs). Every piece of text is HTML-escaped, so a note can
    never inject markup; anything outside the subset renders as literal text.
    A table scrolls sideways in its own box, so it never widens the page.
    """
    out, in_code, in_list, para = [], False, False, []

    def flush_para():
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para.clear()

    def close_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    def bold(s):
        return formulas(_MD_BOLD.sub(r"<b>\1</b>", html.escape(s)))

    def inline(s):
        # Code spans and links are cut out first, left to right, and bold is
        # applied only to the plain text between them and inside a link's
        # text. So a `**` can never open a tag in one span and close it in
        # another, nor reach into an href, and the output is always well nested.
        out, pos = [], 0
        for m in _MD_TOKEN.finditer(s):
            out.append(bold(s[pos:m.start()]))
            if m.group("code") is not None:
                out.append(f"<code>{html.escape(m.group('code'))}</code>")
            else:
                # Notes are contributor text: their links earn no ranking credit.
                rel_attr = ' rel="nofollow ugc"' if ugc else ""
                out.append(f'<a href="{html.escape(m.group("url"), quote=True)}"{rel_attr}>'
                           f"{bold(m.group('text'))}</a>")
            pos = m.end()
        out.append(bold(s[pos:]))
        return "".join(out)

    def table(rows, align):
        def cells(row, tag):
            return "".join(f"<{tag}{align_attr}>{inline(c)}</{tag}>" for c, align_attr in zip(row, align))
        out.append("<div class=mdtable tabindex=0 role=region aria-label='Table, scrolls sideways on a narrow "
                   "screen'><table>")
        out.append(f"<thead><tr>{cells(rows[0], 'th')}</tr></thead>")
        if rows[1:]:
            out.append("<tbody>" + "".join(f"<tr>{cells(r, 'td')}</tr>" for r in rows[1:]) + "</tbody>")
        out.append("</table></div>")

    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not in_code and (header := _table_cells(line)) is not None and i < len(lines):
            align = _table_alignment(lines[i], len(header))
            if align is not None:
                # A GitHub pipe table: a header row, a delimiter row with as many cells, then body rows up to a
                # blank line or the start of another block. A body row is cut or padded to the header's width.
                flush_para()
                close_list()
                rows, i = [header], i + 1
                while i < len(lines) and lines[i].strip() and not _TABLE_END.match(lines[i]):
                    row = _table_cells(lines[i], always=True)[:len(header)]
                    rows.append(row + [""] * (len(header) - len(row)))
                    i += 1
                table(rows, align)
                continue
        if line.strip().startswith("```"):
            flush_para()
            close_list()
            out.append("<pre>" if not in_code else "</pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(html.escape(line))
            continue
        m = re.match(r"(#{1,4})\s+(.*)", line)
        if m:
            flush_para()
            close_list()
            lvl = min(len(m.group(1)) + 2, 5)  # note h1 -> page h3
            out.append(f"<h{lvl}>{inline(m.group(2))}</h{lvl}>")
            continue
        if re.match(r"\s*[-*]\s+", line):
            flush_para()
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append("<li>" + inline(re.sub(r"\s*[-*]\s+", "", line, count=1)) + "</li>")
            continue
        if not line.strip():
            flush_para()
            close_list()
            continue
        para.append(inline(line.strip()))
    flush_para()
    close_list()
    if in_code:
        out.append("</pre>")
    return "\n".join(out)


def authors_html(lst):
    """Render authors: a GitHub handle as a profile link, anything else as plain text.

    A GitHub handle is written with a leading '@' in the data and rendered as a
    profile link; anything else (a paper-author surname or citation string) is
    plain text. So '@vprusso' links, but 'Kitaev' does not.
    """
    out = []
    for a in lst:
        h = a.strip()
        if h.startswith("@") and re.fullmatch(r"@[A-Za-z0-9-]+", h):
            out.append(f'<a href="https://github.com/{h[1:]}">{h}</a>')
        else:
            out.append(html.escape(h))
    return " and ".join(out)


def authors_compact(lst):
    """Return the board's compact one-line author display.

    Compact author display for the board so every row is one line: GitHub
    handles (short) and single authors render in full; multi-author literature
    collapses to 'Surname et al.'. The full list is on the detail page and in
    the cell's hover title.
    """
    if len(lst) == 1 or all(a.strip().startswith("@") for a in lst):
        return authors_html(lst)
    surname = html.escape(lst[0].split(",")[0].strip())
    return f"{surname} <span class=etal>et al.</span>"


def draft_banner(status):
    """The banner every page carries while the suite is not frozen."""
    if status == "frozen":
        return ""
    return ("<div class=draftbar><div class=wrap><b>Draft.</b> The v0.1 suite is not frozen: tasks, caps and "
            "the significance bar can still change, and no result here is final.</div></div>")


NAV = (
    ("index.html", "Board"),
    ("background.html", "Background"),
    ("changes.html", "Changes"),
    ("significant-records.html", "Significant records"),
    ("fieldnotes.html", "Fieldnotes"),
    ("contributors.html", "Contributors"),
    ("rules.html", "Rules"),
    ("faq.html", "FAQ"),
    ("references.html", "References"),
)


def page_hero(title, lead, rel="", sub="", path=None):
    """Return the hero banner: brand, title, an optional identifier in small type below it, lead and navigation.

    `path` is the page's own path in the site; the navigation marks its link if it has one.
    """
    links = "".join(f'<a href="{rel}{p}"{" aria-current=page" if p == path else ""}>{t}</a>' for p, t in NAV)
    return (
        "<header class=hero>" + HERO_FLOW + "<div class=wrap>"
        "<div class=brand>"
        "<span class=brandmark>"
        '<a href="https://unitary.foundation" '
        f'aria-label="Unitary Foundation">{UF_LOGO}</a>'
        "</span>"
        f'<a class="lbcta herocta" href="{REPO}/SUBMIT.md">Submit a circuit</a>'
        "</div>"
        f"<h1>{title}</h1>"
        + (f"<p class=heroid><code>{sub}</code></p>" if sub else "") +
        f"<p>{lead}</p>"
        "<nav class=topnav>"
        f'{links}<a href="{REPO_ROOT}">{GH_ICON}GitHub</a>'
        "</nav>"
        "</div></header>"
    )


def challenges_block():
    """The footer's list of the three challenges, the same on each of their sites."""
    items = "".join(f'<li><a href="{url}">{name}</a><span>{line}</span></li>' for name, url, line in CHALLENGES)
    return f'<nav class=challenges aria-label="Unitary Foundation challenges"><ul>{items}</ul></nav>'


def page_footer(rel=""):
    return (
        "<footer class=foot><div class=footmain>"
        "<div class=footbrand><div class=fb>"
        f'<svg width=34 height=34 viewBox="0 0 64 64" aria-hidden="true">{MARK}'
        "</svg><span>Synthesis Challenge</span></div>"
        "<p>An open, automatically verified leaderboard for fault-tolerant circuits for "
        "Hamiltonian evolution.</p></div>"
        "<nav class=footlinks>"
        f'<a href="{REPO_ROOT}">{GH_ICON}GitHub</a>'
        f'<a href="{REPO}/SUBMIT.md">Submit</a>'
        f'<a href="{rel}rules.html">Rules</a>'
        f'<a href="{rel}faq.html">FAQ</a>'
        f'<a href="{rel}leaderboard.json">leaderboard.json</a>'
        f'<a href="{rel}leaderboard.csv">leaderboard.csv</a>'
        f'<a href="{rel}feed.xml">feed.xml</a>'
        f'<a href="{rel}references.html">References</a>'
        "</nav></div>"
        + challenges_block() +
        "<div class=footbar>&copy; 2026 &middot; Built by "
        '<a href="https://unitary.foundation">Unitary Foundation</a> '
        f'&middot; <a href="{REPO}/LICENSE">Apache 2.0</a></div></footer>'
    )
