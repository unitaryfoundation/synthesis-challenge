# Provenance: copied from unitaryfoundation/qldpc-challenge
#   path: site/site_assets.py
#   commit: 5473ce16bee63f1248f01898ee5fe70966eb61e5
#   adapted: the board, detail, lazy-loading and record-chart scripts, external share/model icons and styles that only
#     that board's pages used dropped; SYNTH_CSS appended for the skip link, challenges footer, draft banner, level
#     chips, task facts and charts; MARK replaced with a circuit wire and T-gate box; duplicate table.board rules merged
"""Static assets of the site: the palette, the inline SVG marks and icons, and the shared CSS."""

# Palette (single source of truth; the CSS :root and the inline SVGs all draw
# from these). Adopts the Unitary Foundation brand: deep purple as the readable
# primary accent, signature bright yellow as the highlight (records, hero glow,
# logo T gate), near-black surfaces. Green is kept as the functional tier
# signal (certified exact) for chart and badge legibility.
ACCENT = "#36006c"  # UF deep purple (links, accents, stars) — reads on white
HILITE = "#ffff00"  # UF signature yellow (highlight node, hero glow, borders, chart highlights)
HILITE_SOFT = "#fff59d"  # softer yellow tint for filled bars and chips on white pages
EXACT = "#047857"  # certified-exact green, on light backgrounds: 5.0:1 on the badge tint, past the 4.5:1 of WCAG AA
GREEN_BRIGHT = HILITE  # marks on the dark surface (logo highlight) — now yellow
DARK = "#111111"  # near-black surface: hero background + logo/UI tiles

# Logo mark: a horizontal circuit wire passing through a highlighted T-gate box
# on a dark tile. Used for the favicon, compact header, and footer. The T is a
# geometric path so it renders identically everywhere without font metrics.
# All attributes quoted so it is valid as standalone SVG (XML) and inline HTML.
MARK = f"""\
<rect x="1" y="1" width="62" height="62" rx="14" fill="{DARK}" \
stroke="rgba(255,255,255,0.16)" stroke-width="1.5"/>
<line x1="10" y1="32" x2="54" y2="32" stroke="#ffffff" stroke-width="4" stroke-linecap="round" opacity="0.9"/>
<rect x="18" y="18" width="28" height="28" rx="6" fill="{GREEN_BRIGHT}"/>
<path d="M24 25H40M32 25V40" fill="none" stroke="{DARK}" stroke-width="4.5" stroke-linecap="round"/>"""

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
background:{ACCENT};border:none;border-radius:8px;padding:8px 14px;
text-decoration:none;cursor:pointer;transition:background .15s}}
.lbcta:hover{{background:#5b21b6}}
.herocta{{padding:9px 16px;font-size:14px;
box-shadow:0 4px 14px rgba(0,0,0,.35)}}
table.board{{border-collapse:collapse;width:100%;table-layout:auto;
font-size:14px;margin:12px 0}}
.board th,.board td{{padding:6px 8px;text-align:left;white-space:normal;
border-bottom:1px solid var(--ln)}}
.board td:first-child{{overflow-wrap:anywhere;min-width:14ch}}
.board td{{overflow:visible}}
/* Not uppercase: that would turn the epsilon of a header into a capital, which reads as an E. */
.board th{{font-size:13px;color:var(--mut);border-bottom:2px solid var(--ln)}}
/* Header stays visible while the rows scroll inside the bounded board box; it
   pins to the top of that scroll container. box-shadow stands in for the bottom
   border, which a collapsed table drops from a sticky cell. */
.board thead th{{position:sticky;top:0;z-index:3;
background:var(--bg);box-shadow:0 2px 0 var(--ln)}}
.board td.num,.board th.num{{text-align:right;
font-variant-numeric:tabular-nums}}
.etal{{color:var(--mut)}}
.board td.unranked,.board th.unranked{{color:var(--mut);font-style:italic}}
.board tbody tr:nth-child(even){{background:rgba(15,23,42,.025)}}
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
.skip{{position:absolute;left:12px;top:12px;transform:translateY(calc(-100% - 24px));z-index:70;background:#fff;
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
pre.quickstart,pre.cite{{background:var(--soft);border:1px solid #e5e5e5;border-radius:8px;padding:10px 12px;
 font-size:13px;margin:6px 0;white-space:pre;overflow-x:auto;max-width:100%}}
pre.cite{{white-space:pre-wrap;overflow-wrap:anywhere}}
.participate p.hint{{font-size:13px;color:#666;margin:0 0 6px}}
/* The home page's highlights: a few figures, each in a card, picked by the rule the page states. */
.statsbar{{margin:22px 0 8px}}
.statsbar h2{{margin:0 0 4px}}
.statrule{{font-size:13px;color:#666;margin:0 0 10px;max-width:90ch}}
.statcards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}}
.statcard{{border:1px solid #e5e5e5;border-radius:10px;padding:12px 14px;background:#fff;min-width:0}}
.statcard.wide{{grid-column:1/-1}}
.statcard p{{margin:0 0 4px;font-size:14px}}
.statcard p.statlabel{{font-size:12px;font-weight:700;color:#555;text-transform:uppercase;letter-spacing:.03em}}
.statcard p.statfig{{font-family:'Space Grotesk','Manrope',system-ui,sans-serif;font-size:30px;font-weight:700;
 line-height:1.15;margin:2px 0 6px;color:{DARK}}}
.statdl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px 16px;margin:6px 0}}
.statdl dt{{font-size:12px;color:#555}}
.statdl dd{{margin:0;font-size:14px;overflow-wrap:anywhere}}
.statdl dd b{{display:block;font-size:20px;font-family:'Space Grotesk','Manrope',system-ui,sans-serif}}
.statnote{{font-size:12.5px;color:#666}}
.census{{font-size:14px;color:#444;margin:10px 0 0}}
.openchip{{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:700;white-space:nowrap;
 background:#fff8c5;color:{DARK};border:1px dashed #b59f00}}
table.board tr.open td{{color:#555}}
.taskcard p.target{{font-size:12.5px;margin:8px 0 0;color:#333}}
/* Who leads a task on its first ranked axis: handles can be long, so they wrap anywhere. */
.leader{{overflow-wrap:anywhere}}
.taskcard p.leader{{font-size:13.5px;margin:6px 0 0;font-weight:600;color:{DARK}}}
.trackid{{margin:-12px 0 4px;font-size:12px}}
.trackid code{{background:none;padding:0;color:#666}}
/* Task and entry pages open on their figures: one cell per ranked axis. */
.figstrip{{border:1px solid #e5e5e5;border-radius:10px;padding:12px 14px;margin:18px 0;background:#fff}}
.figstrip p{{margin:8px 0 0;font-size:14px}}
.figcells{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px 16px}}
.figcell{{display:flex;flex-direction:column;min-width:0}}
.figname{{font-size:12px;font-weight:700;color:#555;text-transform:uppercase;letter-spacing:.03em}}
.fignum{{font-family:'Space Grotesk','Manrope',system-ui,sans-serif;font-size:24px;font-weight:700;color:{DARK};
 font-variant-numeric:tabular-nums;overflow-wrap:anywhere}}
.fignote{{font-size:12.5px;color:#555;overflow-wrap:anywhere}}
a.anchor{{font-size:.8em;color:#999;text-decoration:none;margin-left:4px}}
a.anchor:hover{{color:var(--ac)}}
.buildstamp{{max-width:1080px;margin:0 auto;padding:0 24px 12px;font-size:12.5px;color:var(--mut);text-align:center}}
.buildstamp code{{background:none;padding:0}}
/* The navigation's groups: a small label, then its links, kept together where the row wraps. */
.navgroup{{display:inline-flex;flex-wrap:wrap;align-items:center;gap:6px}}
.navname{{font-family:'Space Mono',ui-monospace,monospace;font-size:11px;color:#a1a1aa;text-transform:uppercase;
 letter-spacing:.06em;margin:0 2px 0 6px}}
/* Phones: the links become plain underlined text in two or three short lines, not four rows of pills. */
@media(max-width:560px){{header.hero p{{font-size:15px}}
.topnav{{gap:4px 14px;margin-top:14px;align-items:baseline}}
.topnav a{{font-family:'Manrope',system-ui,sans-serif;font-size:14px;font-weight:600;padding:2px 0;border:0;
 background:none;text-decoration:underline;text-underline-offset:3px;gap:5px}}
.topnav a[aria-current]{{background:none;color:{HILITE};text-decoration:none}}
.topnav a svg{{width:14px;height:14px}}
.navgroup{{display:contents}}
.navname{{margin:0}}
.statcard p.statfig{{font-size:26px}}}}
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
.draftbar{{background:{HILITE_SOFT};color:{DARK};font-size:14px;padding:8px 0}}
.lvl{{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:700;
 border:1px solid var(--line,#ddd);white-space:nowrap}}
.lvl.significant_record{{background:{HILITE_SOFT};color:{DARK};border-color:{DARK}}}
.lvl.record{{background:{ACCENT};color:#fff;border-color:{ACCENT}}}
.lvl.valid{{background:transparent}}
.lvl.baseline{{background:#eee;color:#333}}
.adv{{font-size:12px;color:var(--ac);font-weight:700}}
dl.facts{{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px;font-size:14px}}
dl.facts dt{{font-weight:700}}
dl.facts .hint{{color:#666;margin-left:8px}}
.taskgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}}
.taskcard{{border:1px solid #e5e5e5;border-radius:10px;padding:14px}}
.taskcard h3{{margin:0 0 6px;font-size:16px}}
.chartbox{{position:relative;overflow-x:auto;max-width:720px}}
.chartbox .chart{{display:block;width:100%;min-width:600px}}
.chart .ax{{stroke:#999;stroke-width:1}}
.chart .run{{fill:none;stroke:var(--ac);stroke-width:2}}
.chart .ref{{stroke:#555;stroke-width:1.5;stroke-dasharray:6 4}}
.chart .pt{{fill:var(--ac);stroke:#fff;stroke-width:2;paint-order:stroke}}
.chart .pt.sig{{fill:{HILITE};stroke:{DARK};stroke-width:1.5;paint-order:normal}}
.scatter .hit{{fill:transparent}}
.scatter .mark{{stroke:#fff;stroke-width:3;paint-order:stroke}}
.scatter .mark.front{{stroke:{DARK};stroke-width:2;paint-order:normal}}
.scatter .leader{{stroke:#999;stroke-width:1}}
.scatter .stair{{fill:none;stroke:#555;stroke-width:1.5}}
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
.pic .curve{{fill:none;stroke:var(--ac);stroke-width:2;stroke-linejoin:round}}
.pic .point{{fill:var(--ac)}}
.pic .bit{{fill:var(--bg);stroke:var(--ink);stroke-width:1}}
.pic .bit.full{{fill:var(--soft)}}
.pic .frame{{fill:none;stroke:var(--ln);stroke-width:1}}
.pic .heat{{fill:none;stroke:var(--ac);stroke-width:1;shape-rendering:crispEdges}}
.pic .h1{{stroke-opacity:.16}}
.pic .h2{{stroke-opacity:.36}}
.pic .h3{{stroke-opacity:.62}}
.pic .h4{{stroke-opacity:1}}
.pic.thumb .bit{{stroke-width:.6}}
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
.pic .c4{{stroke:var(--ac);stroke-dasharray:1.5 3.5}}
.pic .c5{{stroke:var(--ink);stroke-dasharray:1.5 3.5}}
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
a.term:hover{{color:var(--ac);text-decoration-style:solid}}
table.trace{{border-collapse:collapse;font-size:14px;margin:12px 0}}
table.trace th,table.trace td{{padding:5px 12px 5px 0;text-align:left;border-bottom:1px solid #e5e5e5}}
table.trace .num{{text-align:center;font-variant-numeric:tabular-nums}}
dl.glossary{{max-width:72ch}}
dl.glossary dt{{font-weight:700;margin-top:14px}}
dl.glossary dd{{margin:2px 0 0}}
dl.glossary dt:target,h2:target,h3:target{{background:#fff59d}}
.selfrep{{color:#666;font-style:italic}}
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
.note,.fnbody{{border:1px solid #e5e5e5;border-radius:10px;padding:14px 18px;margin:14px 0;background:#fafafa}}
.fnbody{{max-width:80ch}}
/* The fieldnotes index: one line per note, linking to its own page. */
.fnindex{{list-style:none;margin:12px 0;padding:0}}
.fnindex li{{padding:10px 0;border-bottom:1px solid #e5e5e5;scroll-margin-top:16px}}
.fnindex li:target{{background:#fff59d}}
.fnindex h2{{font-size:16px;margin:0}}
.fnindex .fnmeta{{display:block;margin:4px 0 0}}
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
h1,h2,h3,main p,dl.facts dd,code,.note,.fnbody{{overflow-wrap:anywhere}}
dl.facts dd{{min-width:0;margin-left:0}}
.note pre,.fnbody pre{{overflow-x:auto}}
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
/* Collapsible row cap for long board tables (issue #514). */
table.board tr.capped{{display:none}}
.showmore{{display:inline-block;margin:6px 0 12px;padding:5px 12px;border-radius:8px;
 border:1px solid var(--ln);background:var(--soft);color:var(--ac);font-size:13px;
 font-weight:600;cursor:pointer}}
.showmore:hover{{border-color:var(--ac)}}
/* Compact sticky header bar for subpages (issue #511). */
header.topbar{{position:sticky;top:0;z-index:40;background:var(--dark);color:#fff;
 border-bottom:2px solid {HILITE};padding:8px 0}}
header.topbar .toprow{{display:flex;align-items:center;justify-content:space-between;gap:12px}}
.topbrand{{display:inline-flex;align-items:center;gap:9px;color:#fff;font-weight:700;
 font-size:15px;text-decoration:none;white-space:nowrap}}
.topbrand:hover{{color:{HILITE};text-decoration:none}}
.topbrand svg{{flex:0 0 auto}}
.topcta{{padding:5px 11px;font-size:12px}}
header.topbar .topnav{{margin-top:6px;gap:6px}}
header.topbar .topnav a{{font-size:12px;padding:4px 8px}}
.pagehead{{margin:22px 0 12px;padding-bottom:10px;border-bottom:1px solid var(--ln)}}
.pagehead h1{{font-size:clamp(24px,4.5vw,32px);margin:0;letter-spacing:-.5px}}
.pagehead .heroid{{font-size:12.5px;margin:4px 0 6px;overflow-wrap:anywhere}}
.pagehead .heroid code{{color:var(--mut)}}
.pagehead .pagelead{{margin:6px 0 0;font-size:16px;color:var(--mut);max-width:72ch}}
@media(max-width:560px){{header.topbar{{position:static;padding:10px 0}}
 header.topbar .topnav{{gap:4px 12px;margin-top:8px}}
 header.topbar .topnav a{{padding:2px 0;font-size:13px}}}}
/* Inline error headroom bar in the ε_op/ε column (issue #512). */
.headroom{{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;
 font-variant-numeric:tabular-nums}}
.hbar{{display:inline-block;width:42px;height:6px;border-radius:999px;
 background:var(--ln);overflow:hidden;vertical-align:middle}}
.hfill{{display:block;height:100%;background:{EXACT};border-radius:999px}}
.hfill.warn{{background:#d97706}}
.hval{{min-width:4ch;text-align:right}}
/* Site polish: uniform tabular-nums, screen-reader helper, copyable ids, and dark mode (issue #515). */
.statcard p.statfig,.statdl dd b,table.trace td{{font-variant-numeric:tabular-nums}}
.sr-only{{position:absolute;top:0;left:0;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
 clip:rect(0,0,0,0);clip-path:inset(50%);white-space:nowrap;border:0}}
.copyid{{margin-left:6px;padding:1px 7px;border-radius:6px;border:1px solid rgba(255,255,255,.32);
 background:rgba(255,255,255,.1);color:#e4e4e7;font-family:'Space Mono',ui-monospace,monospace;
 font-size:11px;cursor:pointer;vertical-align:middle}}
.copyid:hover{{background:{HILITE};color:{DARK};border-color:{HILITE}}}
@media(prefers-color-scheme:dark){{
 :root{{--ink:#f4f4f5;--mut:#a1a1aa;--ln:#2e2e32;--ac:#c4b5fd;--bg:#121212;--soft:#1a1a1d;color-scheme:dark}}
 body{{background:var(--bg);color:var(--ink)}}
 .statcard,.figstrip,.taskcard,.participate,.problem,.note,.fnbody{{
  background:var(--soft);border-color:var(--ln)}}
 .statcard p.statfig,.statcard p.statlabel,.figname,.fignum,
 .taskcard p.target,.taskcard p.leader,.reference,.census{{color:var(--ink)}}
 .statrule,.statnote,.participate p.hint,.problem p.hint,.fnmeta,.statdl dt,.fignote,.selfrep,
 .trackid code,dl.facts .hint,table.board tr.open td{{color:var(--mut)}}
 .board thead th{{background:var(--bg)}}
 .board tbody tr:nth-child(even){{background:rgba(255,255,255,.03)}}
 .board tbody tr:hover{{background:#232327}}
 .board th,.board td,.mdtable th,.mdtable td,table.trace th,table.trace td,
 .fnindex li,.ref{{border-bottom-color:var(--ln)}}
 .mdtable th{{border-bottom-color:var(--mut)}}
 pre.quickstart,pre.cite,.problem pre{{background:#0d0d0f;border-color:var(--ln);color:var(--ink)}}
 .tagpill{{background:#232327;color:var(--ink);border-color:var(--ln)}}
 .tagfilter button{{background:var(--soft);color:var(--ink);border-color:var(--ln)}}
 .tagfilter button.active{{background:{ACCENT};color:#fff;border-color:{ACCENT}}}
 .badge{{background:#064e3b;color:#a7f3d0;border-color:#047857}}
 table.board .recipe{{border-color:#047857}}
 table.board .source{{border-color:var(--ln);color:var(--mut)}}
 .lvl.baseline{{background:#232327;color:var(--ink);border-color:var(--ln)}}
 .lvl.valid{{border-color:var(--ln)}}
 dl.glossary dt:target,h2:target,h3:target,.fnindex li:target{{
  background:rgba(255,255,0,.22);color:var(--ink)}}
 .pipeline .gate,.pipeline .rot{{fill:var(--soft)}}
 .chart text{{fill:var(--mut)}}
 .chart .grid{{stroke:var(--ln)}}
 .chart .ax,.chart .ref,.scatter .leader,.scatter .stair{{stroke:var(--mut)}}
 .scatter text.name{{fill:var(--ink);stroke:var(--bg)}}
 .chart .pt{{stroke:var(--bg)}}
 .chart .pt.sig{{stroke:var(--bg)}}
 .scatter .mark{{stroke:var(--bg)}}
 .scatter .mark.front{{stroke:{HILITE}}}
 .sizechart circle[fill="#fff"]{{fill:var(--bg)}}
 main .copyid{{border-color:var(--ln);background:var(--soft);color:var(--ink)}}
 footer.foot{{background:linear-gradient(180deg,var(--soft),var(--bg))}}
}}
/* Stacked labelled metrics inside family entries table cells (issue #513). */
.mstack{{display:inline-flex;flex-direction:column;gap:1px;min-width:10ch}}
.mrow{{display:flex;justify-content:space-between;gap:8px;align-items:baseline}}
.mlbl{{font-family:'Space Mono',ui-monospace,monospace;font-size:11px;color:var(--mut);font-weight:400}}
.mval{{font-variant-numeric:tabular-nums;text-align:right}}
/* Phones (issue #569): the navigation in two rows, shorter task cards, and commands that fit the screen without
   scrolling sideways. A card's description is cut to two lines, and its task id, its significance target
   and the facts every scored card shares are left to the task page, as are an entry's unranked two-qubit figures.
   Entry rows and the table of where each task stands lay their figures out side by side instead of one per line.
   A command wraps, which leaves the text a reader copies unchanged. */
@media(max-width:560px){{
.navname,.navlong{{display:none}}
.topnav,header.topbar .topnav{{gap:4px 9px}}
.topnav a{{text-transform:capitalize}}
.taskgrid{{gap:10px}}
.taskcard{{padding:10px 12px}}
.taskcard p.cardlead{{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;line-clamp:2;overflow:hidden;
 margin:6px 0;font-size:14px}}
.taskcard dl.facts{{gap:2px 12px;font-size:13.5px}}
.taskcard dl.facts .minor,.taskcard p.taskid,.taskcard p.target{{display:none}}
table.board td[data-label='2q gates'],table.board td[data-label='2q depth']{{display:none}}
table.entries tr,table.stands tr{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px 12px}}
table.stands tr{{grid-template-columns:repeat(3,minmax(0,1fr))}}
table.entries td,table.stands td{{flex-direction:column;align-items:flex-start;text-align:left;gap:0;min-width:0}}
table.entries td:first-child,table.entries td[data-label=Level],table.entries td[data-label='Method tags'],
 table.entries td[data-label=Authors],table.stands td:first-child{{grid-column:1/-1}}
table.stands .openchip{{white-space:normal}}
pre.quickstart,.problem pre.command{{white-space:pre-wrap;overflow-wrap:anywhere}}
.herocta,.topcta{{padding:6px 10px;font-size:12.5px}}
}}
"""
