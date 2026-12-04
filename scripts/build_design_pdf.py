"""Build docs/design.pdf, the system architecture and design document, from docs/architecture.md (SE-2).

The Markdown and the Mermaid diagrams are rendered by a headless Chromium browser (Microsoft Edge or Google Chrome),
using marked and mermaid from the jsDelivr CDN, so the machine needs one of those browsers and internet access.
No project data is sent anywhere: the page is a local file and only the two libraries are downloaded.

    python scripts/build_design_pdf.py                   # writes docs/design.pdf
    python scripts/build_design_pdf.py --html out.html   # also keep the intermediate HTML

Run it after every change to docs/architecture.md. Decision records stay in docs/adr/ and are not part of the PDF.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SOURCE = DOCS / "architecture.md"
OUTPUT = DOCS / "design.pdf"
MARKED = "https://cdn.jsdelivr.net/npm/marked@12.0.2/marked.min.js"
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"

PRODUCT = "YouTube Video Intelligence MCP Server"
SUBTITLE = "System Architecture and Design"
VERSION = "1.0"
TITLE = f"{PRODUCT} — {SUBTITLE}"

BROWSERS = [
    os.environ.get("YT_INTEL_BROWSER", ""),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome",
    "chromium",
    "chromium-browser",
    "microsoft-edge",
]

CSS = """
@page {
  size: A4;
  margin: 22mm 20mm 20mm 20mm;
  @top-left { content: "__PRODUCT__"; font: 8pt Cambria, Georgia, serif; color: #666; vertical-align: bottom;
              padding-bottom: 3mm; border-bottom: 0.4pt solid #999; }
  @top-right { content: "__SUBTITLE__"; font: 8pt Cambria, Georgia, serif; color: #666; vertical-align: bottom;
               padding-bottom: 3mm; border-bottom: 0.4pt solid #999; }
  @bottom-center { content: "Page " counter(page) " of " counter(pages); font: 8pt Cambria, Georgia, serif;
                   color: #666; }
}
@page :first {
  @top-left { content: none; border: none; }
  @top-right { content: none; border: none; }
  @bottom-center { content: none; }
}
html { font-family: Cambria, "Book Antiqua", Georgia, serif; font-size: 10.5pt; line-height: 1.42; color: #1a1a1a; }
body { margin: 0; }
p, li { text-align: justify; hyphens: auto; }
p { margin: 0 0 6pt; orphans: 3; widows: 3; }
ul { margin: 0 0 6pt; padding-left: 16pt; }
li { margin: 0 0 3pt; }
h1, h2, h3 { font-family: Cambria, Georgia, serif; color: #111; break-after: avoid; page-break-after: avoid; }
#content > h1 { display: none; }
h2 { font-size: 14pt; margin: 20pt 0 8pt; padding-bottom: 3pt; border-bottom: 0.6pt solid #444; }
h3 { font-size: 11.5pt; margin: 14pt 0 6pt; font-style: italic; font-weight: 600; }
h2.major { break-before: page; page-break-before: always; margin-top: 0; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 12pt; font-size: 8.8pt; line-height: 1.3; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th, td { border: 0.5pt solid #9a9a9a; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #ececec; font-weight: 600; }
td p, th p { text-align: left; margin: 0; }
code { font-family: Consolas, "Courier New", monospace; font-size: 0.86em; }
a { color: inherit; text-decoration: none; }
strong { font-weight: 600; }
figure { margin: 10pt 0 14pt; break-inside: avoid; page-break-inside: avoid; text-align: center; }
figure .mermaid { margin: 0; background: none; }
figure svg { max-width: 100% !important; height: auto; }
figure.tall svg { max-height: 226mm; width: auto !important; }
figcaption { font-size: 9pt; font-style: italic; color: #333; margin-top: 6pt; }
figcaption b { font-style: normal; font-weight: 600; }

.cover { height: 247mm; display: flex; flex-direction: column; justify-content: space-between;
         break-after: page; page-break-after: always; }
.cover .top { margin-top: 60mm; border-top: 1.2pt solid #111; border-bottom: 0.5pt solid #111; padding: 14pt 0; }
.cover .product { font-size: 26pt; line-height: 1.15; margin: 0 0 10pt; font-weight: 600; text-align: left; }
.cover .subtitle { font-size: 16pt; margin: 0; color: #333; text-align: left; }
.cover table { width: auto; font-size: 10.5pt; margin: 0; }
.cover td { border: none; padding: 2pt 18pt 2pt 0; }
.cover td:first-child { color: #555; }

.toc { break-after: page; page-break-after: always; }
.toc h2 { border-bottom: 0.6pt solid #444; }
.toc ol { list-style: none; padding: 0; margin: 0; }
.toc li { text-align: left; margin: 0; padding: 1.2pt 0; }
.toc li.l2 { font-weight: 600; margin-top: 3pt; }
.toc li.l3 { padding-left: 22pt; font-size: 9.8pt; color: #333; }
.toc .figs { margin-top: 6pt; }
"""

SCRIPT = """
marked.setOptions({ gfm: true });
const renderer = new marked.Renderer();
const baseCode = renderer.code.bind(renderer);
renderer.code = (code, lang) => lang === 'mermaid'
  ? '<pre class="mermaid">' + code.replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</pre>'
  : baseCode(code, lang);
const root = document.getElementById('content');
root.innerHTML = marked.parse(SOURCE, { renderer });

// Figures: wrap each diagram with the "*Figure: ...*" line that follows it and number them.
const figures = [];
root.querySelectorAll('pre.mermaid').forEach((pre) => {
  const fig = document.createElement('figure');
  pre.replaceWith(fig);
  fig.appendChild(pre);
  const next = fig.nextElementSibling;
  if (next && next.tagName === 'P' && next.children.length === 1 && next.firstElementChild.tagName === 'EM'
      && next.textContent.trim().startsWith('Figure:')) {
    const n = figures.length + 1;
    const text = next.textContent.trim().replace(/^Figure:\\s*/, '');
    const cap = document.createElement('figcaption');
    cap.innerHTML = '<b>Figure ' + n + '.</b> ' + text.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    fig.appendChild(cap);
    next.remove();
    figures.push(text);
  }
  if (/^\\s*(sequenceDiagram|erDiagram|stateDiagram)/.test(pre.textContent)) fig.classList.add('tall');
});

// Major sections start on a new page.
const MAJOR = ['3.', '8.'];
root.querySelectorAll('h2').forEach((h) => {
  if (MAJOR.some((m) => h.textContent.trim().startsWith(m + ' '))) h.classList.add('major');
});

// Contents.
const toc = document.getElementById('toc-list');
root.querySelectorAll('h2, h3').forEach((h) => {
  const li = document.createElement('li');
  li.className = h.tagName === 'H2' ? 'l2' : 'l3';
  li.textContent = h.textContent;
  toc.appendChild(li);
});
const figList = document.getElementById('fig-list');
figures.forEach((f, i) => {
  const li = document.createElement('li');
  li.className = 'l3';
  li.textContent = 'Figure ' + (i + 1) + '. ' + f;
  figList.appendChild(li);
});

const FONT = 'Cambria, Georgia, serif';
mermaid.initialize({
  startOnLoad: false, theme: 'base', securityLevel: 'strict', fontFamily: FONT,
  themeVariables: {
    fontFamily: FONT, fontSize: '14px',
    primaryColor: '#f4f4f4', primaryBorderColor: '#333333', primaryTextColor: '#111111',
    secondaryColor: '#ffffff', tertiaryColor: '#fafafa', lineColor: '#333333', textColor: '#111111',
    clusterBkg: '#fbfbfb', clusterBorder: '#888888', edgeLabelBackground: '#ffffff',
    actorBkg: '#f4f4f4', actorBorder: '#333333', actorTextColor: '#111111', actorLineColor: '#888888',
    signalColor: '#222222', signalTextColor: '#111111', labelBoxBkgColor: '#eeeeee', labelBoxBorderColor: '#555555',
    labelTextColor: '#111111', loopTextColor: '#111111', noteBkgColor: '#f7f7f7', noteBorderColor: '#777777',
    noteTextColor: '#111111', activationBkgColor: '#eeeeee', activationBorderColor: '#555555',
    altBackground: '#fafafa'
  },
  flowchart: { useMaxWidth: true, curve: 'basis' },
  sequence: { useMaxWidth: true, mirrorActors: false, showSequenceNumbers: false, actorMargin: 24, noteMargin: 8,
              messageMargin: 22, boxTextMargin: 4, width: 120 },
  er: { useMaxWidth: true }, state: { useMaxWidth: true }, class: { useMaxWidth: true }
});
mermaid.run({ querySelector: '.mermaid' })
  .then(() => { document.documentElement.dataset.render = 'done'; })
  .catch(err => { document.documentElement.dataset.render = 'error'; document.body.insertAdjacentHTML('beforeend',
    '<pre style="color:red">Diagram error: ' + String(err) + '</pre>'); });
"""


def find_browser() -> str:
    for candidate in BROWSERS:
        if not candidate:
            continue
        path = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if path:
            return path
    raise SystemExit("No Edge or Chrome found. Set YT_INTEL_BROWSER to a Chromium-based browser executable.")


def build_html(markdown: str, issued: date) -> str:
    css = CSS.replace("__PRODUCT__", PRODUCT).replace("__SUBTITLE__", SUBTITLE)
    cover = (
        '<section class="cover"><div class="top">'
        f'<p class="product">{html.escape(PRODUCT)}</p><p class="subtitle">{html.escape(SUBTITLE)}</p></div>'
        "<table>"
        f"<tr><td>Document</td><td>System architecture and design specification</td></tr>"
        f"<tr><td>Release</td><td>{VERSION}</td></tr>"
        f"<tr><td>Date</td><td>{issued.day} {issued:%B %Y}</td></tr>"
        "</table></section>"
    )
    toc = (
        '<section class="toc"><h2>Contents</h2><ol id="toc-list"></ol>'
        '<div class="figs"><h2>List of figures</h2><ol id="fig-list"></ol></div></section>'
    )
    return (
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{html.escape(TITLE)}</title>"
        f"<style>{css}</style></head><body>{cover}{toc}<main id='content'></main>"
        f"<script>const SOURCE = {json.dumps(markdown)};</script>"
        f"<script src='{MARKED}'></script><script src='{MERMAID}'></script>"
        f"<script>{SCRIPT}</script></body></html>"
    )


def _chromium(browser: str, profile: str, *extra: str) -> list[str]:
    return [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile}",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=30000",
        *extra,
    ]


def render(browser: str, html_path: Path, pdf_path: Path) -> None:
    with tempfile.TemporaryDirectory() as profile:
        cmd = _chromium(browser, profile, "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}", html_path.as_uri())
        subprocess.run(cmd, check=True, capture_output=True, timeout=180)


def check_diagrams(browser: str, html_path: Path) -> int:
    """Fail if Mermaid reported a syntax error or the libraries did not load."""
    with tempfile.TemporaryDirectory() as profile:
        out = subprocess.run(
            _chromium(browser, profile, "--dump-dom", html_path.as_uri()),
            check=True,
            capture_output=True,
            timeout=180,
            text=True,
            encoding="utf-8",
        ).stdout
    if 'data-render="done"' not in out:
        detail = "Diagram error" if "Diagram error" in out else "the libraries did not load (no internet?)"
        raise SystemExit(f"Rendering failed: {detail}.")
    count = out.count("<figcaption>")
    print(f"diagrams rendered: {out.count('<svg')}, numbered figures: {count}")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--html", type=Path, help="also write the intermediate HTML here")
    parser.add_argument("--out", type=Path, default=OUTPUT, help="PDF path (default docs/design.pdf)")
    args = parser.parse_args()
    browser = find_browser()
    page = build_html(SOURCE.read_text(encoding="utf-8"), date.today())
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "design.html"
        html_path.write_text(page, encoding="utf-8")
        if args.html:
            args.html.write_text(page, encoding="utf-8")
        check_diagrams(browser, html_path)
        render(browser, html_path, args.out.resolve())
    size = args.out.stat().st_size
    print(f"wrote {args.out} ({size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
