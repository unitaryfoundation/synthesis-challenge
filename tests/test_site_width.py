"""No page of the board is wider than a phone or a desktop screen, measured in headless Chrome.

Only a browser knows how wide a page lays out. The test serves the built site, loads every page in a frame of each
width and reads the width of its content. It is skipped where Chrome is not installed, except on GitHub's runners,
whose image has it.
"""

import contextlib
import functools
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import threading

import pytest

import build
import site_pages
import verify
from site_data import BADGE_INFO
from test_site import add, no_baselines, smoke_circuit  # noqa: F401  smoke_circuit is a fixture

PHONE = 375
DESKTOP = 1280
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
HARNESS = """<!doctype html><pre id=out></pre><script>
(async()=>{const widths={};for(const page of PAGES){const f=document.createElement('iframe');
f.style='width:WIDTHpx;height:800px;border:0';f.src='/'+page;
await new Promise(done=>{f.onload=done;document.body.append(f);});
const d=f.contentDocument;d.querySelectorAll('details').forEach(e=>e.open=true);
widths[page]=d.documentElement.scrollWidth;f.remove();}
document.getElementById('out').textContent='RESULT'+JSON.stringify(widths)+'END';})();
</script>"""


def chrome():
    found = next((p for n in ("google-chrome", "google-chrome-stable", "chromium", "chrome") if (p := shutil.which(n))),
                 MAC_CHROME if os.path.exists(MAC_CHROME) else None)
    if not found:
        if os.environ.get("GITHUB_ACTIONS"):
            pytest.fail("Chrome is missing from the runner, so no page width was checked")
        pytest.skip("Chrome is not installed")
    return found


@contextlib.contextmanager
def served(folder):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder)) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()


def widths(browser, site, profile, screen=PHONE):
    """{page: width of its content} with every page of `site` in a frame `screen` px wide."""
    pages = sorted(p.relative_to(site).as_posix() for p in site.rglob("*.html"))
    (site / "width-harness.html").write_text(
        HARNESS.replace("PAGES", json.dumps(pages)).replace("WIDTH", str(screen)))
    with served(site) as url:
        dom = subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run", f"--user-data-dir={profile}",
             "--virtual-time-budget=120000", "--dump-dom", f"{url}/width-harness.html"],
            capture_output=True, text=True, timeout=180).stdout
    m = re.search(r"RESULT(\{.*\})END</pre>", dom)
    assert m, f"Chrome gave no result: {dom[-500:]}"
    found = json.loads(html.unescape(m.group(1)))
    assert sorted(found) == pages
    return found


def test_no_page_is_wider_than_the_screen(tmp_path, smoke_circuit, monkeypatch):  # noqa: F811
    browser = chrome()
    suite = no_baselines()[1]
    monkeypatch.setattr(verify, "load_suite", lambda: suite)
    long_id = "an-entry-with-a-rather-long-name-of-the-kind-people-choose-for-a-tuned-circuit"
    add(tmp_path / "repo", "alpha-entry", smoke_circuit)
    add(tmp_path / "repo", "x" * 70, smoke_circuit)  # nowhere to break but inside the word
    add(tmp_path / "repo", long_id, smoke_circuit, authors=("@someone-with-a-long-handle", "@another-long-handle"))
    fdir = tmp_path / "repo" / "fieldnotes"
    fdir.mkdir()
    (fdir / "2026-12-22-long-fieldnote.md").write_text(
        "---\ntitle: A fieldnote with a long unbreakable identifier and code block\n"
        "date: 2026-12-22\nauthor: \"@someone-with-a-long-handle\"\n"
        f"task: {next(iter(t['id'] for t in suite['tasks']))}\n---\n\n"
        "```text\n" + "x" * 120 + "\n```\n\n"
        # A table wider than any screen, with a long unbreakable cell: it scrolls in its own box.
        "| " + " | ".join(f"column {i}" for i in range(12)) + " |\n|" + "---|" * 12 + "\n"
        "| `submissions/" + "y" * 80 + "/` | " + " | ".join(f"{i * 1111:,} / {i * 777:,}" for i in range(11)) + " |\n")
    out = tmp_path / "site"
    board = build.build(out, root=tmp_path / "repo")
    # The widest row an entry can have: every badge, the longest level and a source mark, on the home page and its own pages.
    for i, e in enumerate(board["entries"].values()):
        e.update(level="significant_record", board_advancing=True, badges=list(BADGE_INFO), merge_index=i,
                 has_recipe=i % 2 == 0,
                 significance={"advances_by": ["t_count", "t_depth"],
                               "significance_witness": "baseline-with-a-long-witness-identifier"})
    # And the longest credit: every entry builds on every other, and is first with every tag.
    ids = list(board["entries"])
    for e in board["entries"].values():
        e.update(builds_on=ids, built_on_by=ids, first_with_tags=sorted(suite["method_tags"]))
    (out / "contributors.html").write_text(site_pages.contributors_page(board))
    (out / "index.html").write_text(site_pages.home_page(board))
    (out / "significant-records.html").write_text(site_pages.significant_records_page(board))
    for tid in board["tasks"]:
        (out / "tasks" / f"{tid}.html").write_text(site_pages.task_page(board, tid))
    for fid in board["families"]:
        (out / "families" / f"{fid}.html").write_text(site_pages.family_page(board, fid))
    for sid in board["entries"]:
        (out / "entries" / f"{sid}.html").write_text(site_pages.entry_page(board, sid))
    (out / "too-wide.html").write_text("<!doctype html><body style='margin:0'><div style='width:400px'>x</div>")
    found = widths(browser, out, tmp_path / "profile")
    assert found.pop("too-wide.html") == 400  # the measurement can fail
    assert {page: w for page, w in found.items() if w > PHONE} == {}
    for made in ("too-wide.html", "width-harness.html"):
        (out / made).unlink()
    found = widths(browser, out, tmp_path / "profile-desktop", DESKTOP)
    assert {page: w for page, w in found.items() if w > DESKTOP} == {}
