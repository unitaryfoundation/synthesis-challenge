# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: site/site_assets.py
#   commit: 738f95693dc8998f7218c45760931ae613e00c85
#   adapted: the board, detail and record-chart scripts dropped, and the styles that only that board's pages used;
#     SYNTH_CSS appended for the draft banner, level chips, task facts and the charts
"""Static assets of the site: the palette, the inline SVG marks and icons, and the shared CSS."""

import re

# Palette (single source of truth; the CSS :root and the inline SVGs all draw
# from these). Adopts the Unitary Foundation brand: deep purple as the readable
# primary accent, signature bright yellow as the highlight (records, hero glow,
# logo node), near-black surfaces. Green is kept as the functional tier
# signal (certified exact) for chart and badge legibility.
ACCENT = "#36006c"  # UF deep purple (links, accents, stars) — reads on white
HILITE = "#ffff00"  # UF signature yellow (highlight node, hero glow, records)
EXACT = "#059669"  # certified-exact green, on light backgrounds
GREEN_BRIGHT = HILITE  # marks on the dark surface (logo highlight) — now yellow
DARK = "#111111"  # near-black surface: hero background + logo/UI tiles

# Logo mark: a six-node cyclic graph (the node-and-edge structure associated
# with qLDPC / Tanner graphs) on a dark tile, one node highlighted. Used for
# the favicon, hero, and footer. All attributes quoted so it is valid as a
# standalone SVG file (parsed as XML) and inline in HTML.
MARK = f"""\
<rect x="1" y="1" width="62" height="62" rx="14" fill="{DARK}" \
stroke="rgba(255,255,255,0.16)" stroke-width="1.5"/>
<g stroke="#ffffff" stroke-width="4" stroke-linecap="round" opacity="0.9">
<line x1="32" y1="14" x2="16" y2="23"/><line x1="16" y1="23" x2="16" y2="41"/>
<line x1="16" y1="41" x2="32" y2="50"/><line x1="32" y1="50" x2="48" y2="41"/>
<line x1="48" y1="41" x2="48" y2="23"/><line x1="48" y1="23" x2="32" y2="14"/></g>
<g fill="#ffffff"><circle cx="16" cy="23" r="5"/><circle cx="16" cy="41" r="5"/>
<circle cx="32" cy="50" r="5"/><circle cx="48" cy="41" r="5"/>
<circle cx="48" cy="23" r="5"/></g>
<circle cx="32" cy="14" r="5.5" fill="{GREEN_BRIGHT}"/>"""

FAVICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' + MARK + "</svg>"

# Decorative flow-line layer for the hero background, drifting trails along smooth
# ribbons (opt-in via ?bg=1; CSS animates dashoffset, off under reduced-motion).
HERO_FLOW = (
    '<svg class=heroflow viewBox="0 0 1200 360" '
    'preserveAspectRatio="xMidYMid slice" aria-hidden="true">'
    '<path d="M-60,90 C250,20 450,260 760,150 S1160,40 1300,120"/>'
    '<path d="M-60,205 C200,300 500,80 790,225 S1110,265 1300,180"/>'
    '<path d="M-60,300 C300,180 520,360 820,255 S1130,120 1300,300"/>'
    '<path d="M-60,40 C220,140 480,-20 760,90 S1090,180 1300,50"/>'
    '<path d="M-60,260 C280,360 540,200 800,320 S1190,220 1300,260"/>'
    "</svg>"
)

# The Unitary Foundation wordmark (yellow notched block + black lettering), used
# in the hero to co-brand the challenge as a UF project. Sized via CSS (.uflogo);
# the black text reads on the yellow block against any background.
UF_LOGO = (
    '<svg class=uflogo viewBox="0 0 295 69" fill="none" '
    'xmlns="http://www.w3.org/2000/svg" role="img" '
    'aria-label="Unitary Foundation">'
    '<path fill-rule="evenodd" clip-rule="evenodd" d="M197.618 0.5H0.166016V68.5'
    'H294.833V35.2556H197.618V0.5Z" fill="#FFFF00"/>'
    '<path d="M30.4623 32.9741H0.166992V2.67886H6.36507V27.0078H24.4959V2.67886'
    "H30.4623V32.9741ZM60.977 8.87694V32.9741H55.0106V14.8433H42.8462V32.9741"
    "H36.8798V8.87694H60.977ZM73.1668 1.11486V5.80686H67.2004V1.11486H73.1668Z"
    "M67.2004 9.22449H73.1668V32.9741H67.2004V9.22449ZM85.329 14.8433V27.0078"
    "H97.4934V32.9741H79.3626V0.999007H85.329V8.87694H97.4934V14.8433H85.329Z"
    "M127.959 8.81901V32.9162H103.63V18.4347H121.761V14.4958H103.63V8.81901"
    "H127.959ZM121.761 27.5291V23.3584H109.828V27.5291H121.761ZM153.007 8.87694"
    "V20.8097H146.809V14.8433H140.206V32.9741H134.008V8.87694H153.007ZM182.542 "
    "32.9741L172.463 42.9374H167.771V39.0563L174.085 32.9741H158.445V8.87694"
    'H164.411V27.0078H176.576V8.87694H182.542V32.9741Z" fill="black"/>'
    '<path d="M6.13336 44.4082V50.6062H30.2306V56.5726H6.13336V68.7371H0.166992'
    "V38.4418H30.2306V44.4082H6.13336ZM61.2087 44.6399V68.7371H36.8798V44.6399"
    "H61.2087ZM55.0106 50.6062H43.0779V62.7707H55.0106V50.6062ZM91.5239 68.7371"
    "H67.4267V44.6399H73.3931V62.7707H85.5575V44.6399H91.5239V68.7371ZM121.731 "
    "44.6399V68.7371H115.765V50.6062H103.601V68.7371H97.6342V44.6399H121.731Z"
    "M152.284 36.5882V68.7371H127.955V44.6399H146.086V36.5882H152.284ZM146.086 "
    "62.7707V50.6062H133.921V62.7707H146.086ZM182.604 44.5819V68.6791H158.275"
    "V54.1977H176.406V50.2587H158.275V44.5819H182.604ZM176.406 63.292V59.1214"
    "H164.473V63.292H176.406ZM194.619 50.6062V62.7707H206.783V68.7371H188.653"
    "V36.7619H194.619V44.6399H206.783V50.6062H194.619ZM218.887 36.8778V41.5698"
    "H212.92V36.8778H218.887ZM212.92 44.9874H218.887V68.7371H212.92V44.9874Z"
    "M249.411 44.6399V68.7371H225.083V44.6399H249.411ZM243.213 50.6062H231.281"
    "V62.7707H243.213V50.6062ZM279.727 44.6399V68.7371H273.76V50.6062H261.596"
    'V68.7371H255.629V44.6399H279.727Z" fill="black"/>'
    "</svg>"
)

# Small inline copy of the site mark (the hexagon graph), without the dark
# tile and recoloured to the accent so it reads on a light row. Used to flag a
# code as submitted through the challenge, the way the star flags the frontier.
HEX_MARK = (
    '<svg class=hexmark viewBox="0 0 64 64" width="15" height="15" '
    'aria-hidden="true">'
    '<g stroke="currentColor" stroke-width="5" stroke-linecap="round">'
    '<line x1="32" y1="14" x2="16" y2="23"/><line x1="16" y1="23" x2="16" y2="41"/>'
    '<line x1="16" y1="41" x2="32" y2="50"/><line x1="32" y1="50" x2="48" y2="41"/>'
    '<line x1="48" y1="41" x2="48" y2="23"/><line x1="48" y1="23" x2="32" y2="14"/></g>'
    '<g fill="currentColor"><circle cx="16" cy="23" r="6"/>'
    '<circle cx="16" cy="41" r="6"/><circle cx="32" cy="50" r="6"/>'
    '<circle cx="48" cy="41" r="6"/><circle cx="48" cy="23" r="6"/></g>'
    f'<circle cx="32" cy="14" r="6.5" fill="{GREEN_BRIGHT}"/></svg>'
)

# a person glyph, shown in the model column for classical (human) constructions
# that were not produced by an AI model.
HUMAN_MARK = (
    '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" '
    'fill="none" stroke="currentColor" stroke-width="1.4" '
    'stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="8" cy="5" r="2.6"/>'
    '<path d="M2.8 14c0-3 2.4-4.6 5.2-4.6S13.2 11 13.2 14"/></svg>'
)

# Claude mark (the sunburst), shown in the model column for codes a contributor
# reports were produced with Claude. Official brand mark, in brand coral.
CLAUDE_MARK = (
    '<svg class=modelicon viewBox="0 0 24 24" width="15" height="15" '
    'role="img" aria-label="Claude"><title>Claude</title>'
    '<path fill="#D97757" d="m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275'
    "h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215"
    "-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514"
    ".0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356"
    "l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225"
    ".8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457"
    "-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17"
    "-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336"
    ".419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091"
    ".255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764"
    "-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021"
    "-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85"
    "-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414"
    "-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396"
    "-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136"
    "-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522"
    ".4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h"
    "-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218"
    ".4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432"
    ".6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721"
    "-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703"
    "-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53"
    ".2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446"
    "-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357"
    " 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457"
    '-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z"/></svg>'
)


def prune_sprite(page):
    """Drop the sprite's <symbol>s that the page never references.

    Every page inlines MARK_SPRITE; a detail page uses at most one or two
    marks, and the unused ones cost ~2 KB on each of thousands of pages.
    """

    def keep(m):
        return m.group(0) if f'href="#{m.group(1)}"' in page else ""

    return re.sub(r'<symbol id="([\w-]+)".*?</symbol>', keep, page, count=0, flags=re.S)


def _svg_inner(svg):
    return svg[svg.index(">") + 1 : svg.rindex("</svg>")]


MARK_SPRITE = (
    '<svg style="display:none" aria-hidden="true">'
    f'<symbol id="mark-hex" viewBox="0 0 64 64">{_svg_inner(HEX_MARK)}</symbol>'
    '<symbol id="mark-human" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
    'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">'
    f"{_svg_inner(HUMAN_MARK)}</symbol>"
    f'<symbol id="mark-claude" viewBox="0 0 24 24">{_svg_inner(CLAUDE_MARK)}</symbol>'
    "</svg>"
)
HEX_MARK_USE = '<svg class=hexmark width="15" height="15" aria-hidden="true"><use href="#mark-hex"/></svg>'
HUMAN_MARK_USE = '<svg width="14" height="14" aria-hidden="true"><use href="#mark-human"/></svg>'
CLAUDE_MARK_USE = (
    '<svg class=modelicon width="15" height="15" role="img" aria-label="Claude">'
    '<title>Claude</title><use href="#mark-claude"/></svg>'
)


# GitHub mark (official octocat silhouette), inherits the link color.
GH_ICON = (
    '<svg viewBox="0 0 16 16" width="18" height="18" fill="currentColor" '
    'aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 '
    "5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49"
    "-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 "
    "1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78"
    "-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 "
    "0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 2-.27c.68 0 1.36.09 2 .27 1.53-1.04 "
    "2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07"
    "-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 "
    '.21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>'
)

# share icons (monochrome, currentColor). Brand glyphs for X / Bluesky /
# LinkedIn; a link glyph for copy.
LINK_ICON = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor"'
    ' aria-hidden="true"><path d="M3.9 12c0-1.71 1.39-3.1 3.1-3.1h4V7H7'
    "c-2.76 0-5 2.24-5 5s2.24 5 5 5h4v-1.9H7c-1.71 0-3.1-1.39-3.1-3.1z"
    "M8 13h8v-2H8v2zm9-6h-4v1.9h4c1.71 0 3.1 1.39 3.1 3.1s-1.39 3.1-3.1"
    ' 3.1h-4V17h4c2.76 0 5-2.24 5-5s-2.24-5-5-5z"/></svg>'
)
X_ICON = (
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" '
    'aria-hidden="true"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 '
    "11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08"
    'l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>'
)
BSKY_ICON = (
    '<svg viewBox="0 0 568 501" width="18" height="18" '
    'fill="currentColor" aria-hidden="true"><path d="M123.121 33.664C'
    "188.241 82.553 258.281 181.68 284 234.873c25.719-53.193 95.759"
    "-152.32 160.879-201.21C491.866-1.611 568-28.906 568 57.947c0 "
    "17.346-9.945 145.713-15.778 166.555-20.275 72.453-94.155 90.933"
    "-159.875 79.748C507.222 323.8 536.444 388.56 473.333 453.32c"
    "-119.86 122.992-172.272-30.859-185.702-70.281-2.462-7.227-3.614"
    "-10.608-3.631-7.733-.017-2.875-1.169.506-3.631 7.733-13.43 39.422"
    "-65.842 193.273-185.702 70.281-63.111-64.76-33.889-129.52 80.986"
    "-149.071-65.72 11.185-139.6-7.295-159.875-79.748C9.945 203.66 0 "
    '75.293 0 57.947 0-28.906 76.135-1.611 123.121 33.664Z"/></svg>'
)
LI_ICON = (
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" '
    'aria-hidden="true"><path d="M20.447 20.452h-3.554v-5.569c0-1.328'
    "-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351"
    "V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 "
    "4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 01-2.063-2.065 2.064 "
    "2.064 0 112.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H"
    "1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C"
    '23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.225 0z"/></svg>'
)

CSS = f"""
:root{{--ink:#0f172a;--mut:#64748b;--ln:#d9dfe9;--ac:{ACCENT};
--dark:{DARK};--bg:#fbfbfd;--soft:#f8fafc}}
*{{box-sizing:border-box}}
/* Unitary Foundation type stack: Manrope for body and page-level headings
   (H1/H2, per UF homepage), Space Grotesk for in-container display text,
   Space Mono for code. Served from the site (site_fonts.py). */
body{{font-family:'Manrope',system-ui,-apple-system,sans-serif;
color:var(--ink);margin:0;background:var(--bg);line-height:1.55}}
h1,h2{{font-family:'Manrope',system-ui,sans-serif;letter-spacing:-.01em}}
h3{{font-family:'Space Grotesk','Manrope',system-ui,sans-serif;letter-spacing:-.01em}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 24px}}
header.hero{{background:
radial-gradient(115% 130% at 50% -25%,rgba(255,255,0,.18),transparent 60%),
repeating-linear-gradient(0deg,transparent 0 27px,rgba(255,255,255,.05) 27px 28px),
repeating-linear-gradient(90deg,transparent 0 27px,rgba(255,255,255,.05) 27px 28px),
var(--dark);color:#fff;padding:54px 0 50px;
position:relative;overflow:hidden;
border-bottom:4px solid {HILITE}}}
header.hero>.wrap{{position:relative;z-index:1}}
.heroflow{{position:absolute;inset:0;width:100%;height:100%;z-index:0;
pointer-events:none}}
.heroflow path{{fill:none;stroke:{HILITE};stroke-width:1.5;opacity:.10;
stroke-linecap:round;stroke-dasharray:130 420;
animation:flowtrail 15s linear infinite}}
.heroflow path:nth-child(2){{opacity:.07;animation-duration:21s;animation-delay:-4s}}
.heroflow path:nth-child(3){{opacity:.08;animation-duration:26s;animation-delay:-9s}}
.heroflow path:nth-child(4){{opacity:.06;animation-duration:18s;animation-delay:-2s}}
.heroflow path:nth-child(5){{opacity:.05;animation-duration:30s;animation-delay:-13s}}
@keyframes flowtrail{{to{{stroke-dashoffset:-1100}}}}
@media (prefers-reduced-motion:reduce){{.heroflow path{{animation:none;opacity:.06}}}}
.brand{{display:flex;align-items:center;justify-content:space-between;
gap:16px;margin:0 0 18px}}
.brandmark{{display:flex;align-items:center;gap:16px}}
.brand .brandmark svg{{flex:0 0 auto}}
.uflogo{{height:38px;width:auto;display:block;
filter:drop-shadow(0 4px 14px rgba(0,0,0,.35))}}
header.hero h1{{font-size:clamp(30px,6vw,44px);margin:0;letter-spacing:-1px}}
header.hero p{{font-size:18px;max-width:640px;margin:0;color:#e4e4e7}}
header.hero p a{{color:{HILITE};text-decoration:underline}}
header.hero p a:hover{{background:{HILITE};color:#111;text-decoration:none}}
.topnav{{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}}
.topnav a{{display:inline-flex;align-items:center;gap:7px;color:#e4e4e7;
font-family:'Space Mono',ui-monospace,monospace;
font-size:13px;font-weight:700;padding:7px 10px;
border:1px solid rgba(255,255,255,.18);border-radius:8px;
background:rgba(255,255,255,.06)}}
.topnav a[aria-current]{{background:#fff;color:#111;border-color:#fff}}
.topnav a:hover{{background:{HILITE};color:#111;border-color:{HILITE}}}
.lbcta{{flex:0 0 auto;font-size:13px;font-weight:700;color:#fff;
font-family:'Space Mono',ui-monospace,monospace;
background:var(--ac);border:none;border-radius:8px;padding:8px 14px;
text-decoration:none;cursor:pointer;transition:background .15s}}
.lbcta:hover{{background:#5b21b6}}
.herocta{{padding:9px 16px;font-size:14px;
box-shadow:0 4px 14px rgba(0,0,0,.35)}}
table.board{{border-collapse:collapse;width:100%;table-layout:fixed;
font-size:14px;margin:12px 0}}
.board th,.board td{{padding:.55rem .9rem;text-align:left;white-space:nowrap;
border-bottom:1px solid var(--ln)}}
/* Not uppercase: that would turn the epsilon of a header into a capital, which reads as an E. */
.board th{{font-size:13px;color:var(--mut);border-bottom:2px solid var(--ln)}}
/* Header stays visible while the rows scroll inside the bounded board box; it
   pins to the top of that scroll container. box-shadow stands in for the bottom
   border, which a collapsed table drops from a sticky cell. */
.board thead th{{position:sticky;top:0;z-index:3;
background:var(--bg);box-shadow:0 2px 0 var(--ln)}}
.board td.num,.board th.num{{text-align:center;
font-variant-numeric:tabular-nums}}
.etal{{color:var(--mut)}}
.board tbody tr:hover{{background:#f6f3fb}}
@media(max-width:1000px){{table.board{{table-layout:auto;min-width:820px}}}}
/* Narrow screens: rather than drop columns (and hide g, a headline metric)
   into a horizontal scroll, each row becomes a card so every field stays
   visible (issue #305, PR #312 review). The header is dropped; each cell
   carries its own label via data-label. */
@media(max-width:820px){{
table.board,.board tbody,.board tr,.board td{{display:block;width:auto}}
table.board{{min-width:0;font-size:13px;margin:12px 0}}
.board thead{{display:none}}
.board tr{{display:flex;flex-wrap:wrap;align-items:baseline;
border:1px solid var(--ln);border-radius:12px;margin:0 0 8px;
padding:9px 12px 8px;background:var(--soft)}}
.board td{{display:flex;justify-content:space-between;align-items:baseline;
gap:16px;padding:3px 0;border:0;white-space:normal;text-align:right}}
.board td::before{{content:attr(data-label);color:var(--mut);flex:0 0 auto;
font-family:'Space Mono',ui-monospace,monospace;font-size:11px;
text-transform:uppercase;letter-spacing:.04em;text-align:left}}
.board td.num{{text-align:right}}
.board tr{{position:relative}}
}}
/* phones: reclaim horizontal space and shrink oversized headers */
@media(max-width:560px){{.wrap{{padding:0 14px}}
header.hero{{padding:34px 0 30px}}
}}
footer.foot{{margin-top:72px;border-top:1px solid var(--ln);
background:linear-gradient(180deg,var(--soft),var(--bg));color:var(--mut);
font-size:14px}}
.footmain{{max-width:1080px;margin:0 auto;padding:34px 24px 26px;display:flex;
flex-wrap:wrap;gap:24px;justify-content:space-between;align-items:flex-start}}
.footbrand{{max-width:360px}}
.footbrand .fb{{display:flex;align-items:center;gap:12px;margin-bottom:8px}}
.footbrand .fb span{{font-size:18px;font-weight:700;color:var(--ink)}}
.footbrand p{{margin:0;color:var(--mut)}}
.footlinks{{display:flex;flex-wrap:wrap;gap:8px 22px;align-items:center}}
.footlinks a{{display:inline-flex;align-items:center;gap:7px;color:var(--mut);
font-weight:600}}
.footlinks a:hover{{color:var(--ac);text-decoration:none}}
.footlinks svg{{width:16px;height:16px}}
.footbar{{border-top:1px solid var(--ln);text-align:center;padding:16px;
color:var(--mut);font-size:13px}}
a{{color:var(--ac);text-decoration:none}}a:hover{{text-decoration:underline}}
code{{background:var(--soft);padding:1px 5px;border-radius:4px;font-size:.9em}}
.hit{{cursor:pointer}}
details{{margin:8px 0}}summary{{cursor:pointer;color:var(--ac);font-size:14px}}
.ref{{display:flex;gap:16px;padding:16px 0;border-bottom:1px solid var(--ln);
font-size:15px;line-height:1.55;scroll-margin-top:16px}}
.ref:target{{background:var(--soft);border-radius:8px;padding:16px 12px}}
.refkey{{flex:0 0 auto;width:170px;font-family:ui-monospace,monospace;
font-size:12px;color:var(--ac);word-break:break-all;text-decoration:none}}
a.refkey:hover{{text-decoration:underline}}
.refbody{{flex:1 1 0;min-width:0}}
.refauth{{color:var(--mut)}}
.reftitle{{font-style:italic}}
.refmeta{{color:var(--mut)}}
@media(max-width:680px){{.ref{{flex-direction:column;gap:4px}}
.refkey{{width:auto}}}}
"""


# Synthesis-specific styles, appended to the shared look.
SYNTH_CSS = f"""
.skip{{position:absolute;left:12px;top:12px;transform:translateY(calc(-100% - 24px));z-index:10;background:#fff;
 color:{ACCENT};font-weight:700;padding:10px 16px;border-radius:8px;border:2px solid {ACCENT}}}
.skip:focus{{transform:none}}
main:focus{{outline:none}}
.challenges{{max-width:1080px;margin:0 auto;padding:0 24px 24px}}
.challenges ul{{list-style:none;margin:0;padding:0;display:grid;gap:12px 24px;
 grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}}
.challenges a{{display:block;font-weight:700}}
.goal{{font-size:17px;max-width:72ch;margin:24px 0 0}}
.participate{{border:1px solid #e5e5e5;border-radius:10px;padding:4px 18px 10px;margin:18px 0}}
.participate h2{{margin-top:10px}}
.steps{{margin:8px 0;padding-left:22px;line-height:1.6}}
.steps li{{margin:4px 0}}
.faqpage{{max-width:72ch}}
/* The Background page (site_background.py): a text column, and one pipeline drawn for a wide and for a narrow screen. */
.bgtext{{max-width:72ch}}
.bgtext h2{{margin-top:30px}}
.bgtext li{{margin:6px 0}}
.pipefig{{margin:22px 0 6px;max-width:960px}}
.pipefig svg{{display:block;width:100%;height:auto}}
.pipefig .tall{{display:none;max-width:350px}}
.pipefig figcaption{{font-size:13px;color:var(--mut);max-width:72ch;margin-top:10px}}
@media(max-width:860px){{.pipefig .wide{{display:none}}
.pipefig .tall{{display:block}}}}
.pipeline .box{{fill:var(--soft);stroke:var(--ln)}}
.pipeline .term,.pipeline .tgate{{fill:var(--ac)}}
.pipeline .wire{{fill:none;stroke:var(--ink);stroke-width:1.3}}
.pipeline .anc{{fill:none;stroke:var(--ink);stroke-width:1.3;stroke-dasharray:3 3}}
.pipeline .gate{{fill:#fff;stroke:var(--ink);stroke-width:1.2}}
.pipeline .rot{{fill:#fff;stroke:var(--ac);stroke-width:2}}
.pipeline .arrow{{fill:none;stroke:var(--mut);stroke-width:2;stroke-linecap:round;stroke-linejoin:round}}
.pipeline text.stage{{font-size:14px;font-weight:700;fill:var(--ink)}}
.pipeline text.sub{{font-size:12px;fill:var(--mut)}}
.pipeline text.formula{{font-size:14px;fill:var(--ink)}}
.pipeline text.glyph{{font-size:11px;font-weight:600;fill:var(--ink)}}
.pipeline text.idle{{fill:var(--mut);font-weight:400}}
.pipeline text.tglyph{{fill:#fff}}
.pipeline text.name{{font-size:12px;font-weight:700;fill:var(--ink)}}
.pipeline text.small,.pipeline tspan.small{{font-size:10px}}
.taskcard .taskid{{margin:0 0 8px;font-size:12px;overflow-wrap:anywhere}}
header.hero .heroid{{font-size:13px;margin:4px 0 10px;overflow-wrap:anywhere}}
.taskid code,.heroid code{{background:none;padding:0}}
.heroid code{{color:#c4c4cc}}
.draftbar{{background:{HILITE};color:{DARK};font-size:14px;padding:8px 0}}
.lvl{{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:700;
 border:1px solid var(--line,#ddd);white-space:nowrap}}
.lvl.significant_record{{background:{HILITE};color:{DARK};border-color:{DARK}}}
.lvl.record{{background:{ACCENT};color:#fff;border-color:{ACCENT}}}
.lvl.valid{{background:transparent}}
.lvl.baseline{{background:#eee;color:#333}}
.adv{{font-size:12px;color:{ACCENT};font-weight:700}}
table.board{{width:100%;border-collapse:collapse;font-size:14px;table-layout:auto}}
table.board td:first-child{{overflow-wrap:anywhere;min-width:14ch}}
table.board td{{overflow:visible;white-space:normal}}
table.board th,table.board td{{padding:6px 8px;border-bottom:1px solid #e5e5e5;text-align:left}}
table.board td.num,table.board th.num{{text-align:right;font-variant-numeric:tabular-nums}}
dl.facts{{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px;font-size:14px}}
dl.facts dt{{font-weight:700}}
dl.facts .hint{{color:#666;margin-left:8px}}
.taskgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}}
.taskcard{{border:1px solid #e5e5e5;border-radius:10px;padding:14px}}
.taskcard h3{{margin:0 0 6px;font-size:16px}}
.chartbox{{overflow-x:auto;max-width:720px}}
.chartbox .chart{{display:block;width:100%;min-width:600px}}
.chart .ax{{stroke:#999;stroke-width:1}}
.chart .run{{fill:none;stroke:{ACCENT};stroke-width:2}}
.chart .ref{{stroke:#555;stroke-width:1.5;stroke-dasharray:6 4}}
.chart .pt{{fill:{ACCENT};stroke:#fff;stroke-width:2;paint-order:stroke}}
.chart .pt.sig{{fill:{HILITE};stroke:{DARK};stroke-width:1.5;paint-order:normal}}
.scatter .hit{{fill:transparent}}
.scatter .mark{{stroke:#fff;stroke-width:3;paint-order:stroke}}
.scatter .mark.front{{stroke:{DARK};stroke-width:2;paint-order:normal}}
.scatter .leader{{stroke:#999;stroke-width:1}}
.chart text.title{{font-weight:600}}
.scatter text.name{{fill:{DARK};font-weight:600;stroke:#fff;stroke-width:4;paint-order:stroke;pointer-events:none}}
.chartkey{{display:flex;flex-wrap:wrap;gap:6px 18px;list-style:none;margin:10px 0;padding:0;font-size:13px}}
.chartkey svg{{width:16px;height:16px;vertical-align:-3px;margin-right:6px}}
.chart text{{font-size:11px;fill:#555}}
.chart .grid{{stroke:#e5e5e5;stroke-width:1}}
.chart .series{{fill:none;stroke-width:2;stroke-linejoin:round}}
.sizechart circle{{stroke-width:2}}
.sizekey{{display:flex;flex-wrap:wrap;gap:6px 18px;list-style:none;margin:10px 0;padding:0;font-size:13px}}
.sizekey svg{{width:26px;height:10px;vertical-align:middle;margin-right:6px}}
.lead{{font-weight:700}}
.eq{{font-family:'Cambria Math','STIX Two Math',Georgia,serif;font-size:1.08em}}
.problem{{border:1px solid #e5e5e5;border-radius:10px;padding:4px 18px 12px;margin:18px 0}}
.problem h2{{margin-top:10px}}
.problem dl.facts{{gap:8px 16px;line-height:1.55}}
.problem pre{{background:var(--soft);border:1px solid #e5e5e5;border-radius:8px;padding:10px 12px;font-size:13px;margin:6px 0}}
.problem pre.command{{white-space:pre;overflow-x:auto}}
.problem pre.terms{{max-height:320px;overflow:auto}}
.problem p.hint{{font-size:13px;color:#666;margin:0 0 6px}}
.problem ul.reading{{margin:0;padding-left:18px}}
.problem ul.reading li{{margin:0 0 3px}}
@media(max-width:560px){{.problem{{padding:4px 12px 10px}}
.problem dl.facts{{grid-template-columns:minmax(0,1fr);gap:0}}
.problem dl.facts dd{{margin-bottom:10px}}}}
/* The pictures of site_pictures.py: a molecule, its orbitals or a lattice. A drawing is never wider than its box. */
.picture{{display:flex;flex-wrap:wrap;align-items:center;gap:10px 32px;margin:14px 0 16px}}
.picture figcaption{{flex:1 1 260px;max-width:62ch;font-size:13.5px}}
.picture figcaption p{{margin:0 0 7px}}
.pic{{display:block;flex:0 1 auto;max-width:100%;height:auto}}
.pic text{{font-size:12.5px;fill:var(--ink)}}
.pic .small{{font-size:11px;fill:var(--mut)}}
.pic .sub{{font-size:9.5px}}
.pic .name,.pic .el,.pic .qn{{font-weight:600}}
.pic .qn{{font-size:11.5px;font-variant-numeric:tabular-nums}}
.pic .qn.on{{fill:#fff}}
.pic .spin{{font-size:14px;fill:var(--mut)}}
.pic .bond{{stroke:var(--mut);stroke-width:3.5;stroke-linecap:round}}
.pic .tip{{fill:var(--mut)}}
.pic .dim{{fill:none;stroke:var(--mut);stroke-width:1}}
.pic .rule{{stroke:var(--ln);stroke-width:1}}
.pic .level{{stroke:var(--ink);stroke-width:1.5}}
.pic .ghost{{stroke-dasharray:3 4}}
.pic .level.ghost{{stroke:var(--mut)}}
.pic .electron{{fill:var(--ink)}}
.pic .q{{fill:var(--bg);stroke:var(--ink);stroke-width:1.5}}
.pic .q.ghost{{stroke:var(--mut)}}
.pic .q.on{{fill:var(--ac);stroke:var(--ac)}}
.pic .site{{fill:var(--soft);stroke:var(--ln);stroke-width:1.5}}
.pic .back{{fill:var(--bg)}}
.pic .atom{{fill:var(--bg);stroke:var(--ink);stroke-width:1.5}}
.pic .atom.el-Li{{fill:var(--ac);fill-opacity:.22}}
.pic .atom.el-Be{{fill:var(--ac);fill-opacity:.12}}
.pic .atom.el-N{{fill:var(--mut);fill-opacity:.35}}
.pic.thumb{{float:right;width:108px;margin:0 0 6px 10px}}
.pic.thumb .el{{font-size:9.5px}}
.pic.thumb .bond{{stroke-width:2}}
.pic.thumb .q,.pic.thumb .atom{{stroke-width:1}}
/* An interaction graph: a bond's group by colour and dash, so that the groups differ in grey too. */
.pic .link{{fill:none;stroke-width:2.5;stroke-linecap:round}}
.pic .c0{{stroke:var(--ac)}}
.pic .c1{{stroke:var(--ink)}}
.pic .c2{{stroke:var(--ac);stroke-dasharray:5 4;stroke-linecap:butt}}
.pic .c3{{stroke:var(--ink);stroke-dasharray:5 4;stroke-linecap:butt}}
.pic .dot{{fill:var(--bg);stroke:var(--ink);stroke-width:1.2}}
.pic .field{{stroke:var(--mut);stroke-width:2}}
.pic .field.bar{{stroke-width:7}}
.pic.thumb .link{{stroke-width:1.2}}
.pic.thumb .dot{{stroke-width:.8}}
.about{{display:block;color:var(--mut);font-size:12px;font-weight:400}}
.chg,.chgsize{{display:block}}
.chgsize{{font-weight:700;margin-top:4px}}
.chgsize:first-child{{margin-top:0}}
.nobr{{white-space:nowrap}}
a.term{{color:inherit;text-decoration:underline dotted;text-underline-offset:3px}}
a.term:hover{{color:{ACCENT};text-decoration-style:solid}}
table.trace{{border-collapse:collapse;font-size:14px;margin:12px 0}}
table.trace th,table.trace td{{padding:5px 12px 5px 0;text-align:left;border-bottom:1px solid #e5e5e5}}
table.trace .num{{text-align:center;font-variant-numeric:tabular-nums}}
dl.glossary{{max-width:72ch}}
dl.glossary dt{{font-weight:700;margin-top:14px}}
dl.glossary dd{{margin:2px 0 0}}
dl.glossary dt:target,h2:target{{background:#fff59d}}
.selfrep{{color:#777;font-style:italic}}
.badge{{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;font-weight:600;
 background:#eef7f2;color:{EXACT};border:1px solid #b8e3cd;white-space:nowrap;margin:1px 2px 1px 0}}
.tagpill{{display:inline-block;padding:1px 6px;border-radius:4px;font-size:11px;
 background:#f4f4f6;color:#444;border:1px solid #e0e0e6;white-space:nowrap;margin:1px 2px}}
table.board .recipe,table.board .source{{font-size:11px;font-weight:400;white-space:nowrap;padding:1px 6px;
 border-radius:4px;border:1px solid #b8e3cd}}
table.board .source{{border:1px dashed #bbb;color:#666}}
.reference{{font-size:14px;color:#444;overflow-wrap:anywhere}}
.tagfilter{{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px;align-items:center}}
.tagfilter button{{font-size:12px;padding:3px 9px;border-radius:999px;border:1px solid #ccc;
 background:#fff;color:#222;cursor:pointer}}
.tagfilter button.active{{background:{ACCENT};color:#fff;border-color:{ACCENT}}}
.note,.fieldnote{{border:1px solid #e5e5e5;border-radius:10px;padding:14px 18px;margin:14px 0;background:#fafafa}}
details.fieldnote{{margin:10px 0}}
.fieldnote summary{{color:inherit}}
.fieldnote summary h2{{display:inline;font-size:16px;margin:0}}
.fieldnote summary:hover h2{{color:{ACCENT}}}
.fieldnote summary .fnmeta{{display:block;margin:4px 0 0 18px}}
.fieldnote[open] summary{{margin-bottom:10px;padding-bottom:10px;border-bottom:1px solid #e5e5e5}}
.fnmeta{{font-size:12.5px;color:#666;margin:0 0 10px}}
.contributor{{margin:22px 0}}
.contributor h2{{font-size:18px;margin:0 0 4px}}
/* The shared narrow-screen card layout (each cell labelled by data-label), without the desktop cells' padding and
   borders. Everything in a card wraps, so that no page is wider than a phone. */
@media(max-width:820px){{
table.board th,table.board td{{padding:3px 0;border:0}}
table.board tr{{display:block}}
table.board tr[hidden]{{display:none}}
table.board td{{flex-wrap:wrap;gap:2px 16px;overflow-wrap:anywhere;text-align:right}}
table.board td>*{{min-width:0}}
table.board td:first-child{{min-width:0;font-weight:700}}
}}
h1,h2,h3,main p,dl.facts dd,code,.note,.fieldnote{{overflow-wrap:anywhere}}
dl.facts dd{{min-width:0;margin-left:0}}
.note pre,.fieldnote pre{{overflow-x:auto}}
/* A Markdown table scrolls sideways in its own box on a narrow screen, so it never widens the page. Its cells wrap
   only at spaces: breaking a figure anywhere would squeeze each column to one character. */
.mdtable{{overflow-x:auto;max-width:100%;margin:10px 0}}
.mdtable table{{border-collapse:collapse;font-size:14px}}
.mdtable th,.mdtable td{{padding:5px 14px 5px 0;text-align:left;vertical-align:top;border-bottom:1px solid #e5e5e5;
 overflow-wrap:normal}}
.mdtable th{{border-bottom-color:#bbb}}
.mdtable code{{overflow-wrap:normal}}
.mdtable .r{{text-align:right;font-variant-numeric:tabular-nums}}
.mdtable .c{{text-align:center}}
"""
