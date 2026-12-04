"""Build Project_Report.pdf, the project report, from docs/report.md.

Uses the same headless-browser pipeline as scripts/build_design_pdf.py (Edge or Chrome, with marked and mermaid
from the jsDelivr CDN), so it needs one of those browsers and internet access.

    python scripts/build_report_pdf.py                   # writes Project_Report.pdf in the repository root
    python scripts/build_report_pdf.py --html out.html   # also keep the intermediate HTML
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_design_pdf import MARKED, MERMAID, check_diagrams, find_browser, render  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "report.md"
OUTPUT = ROOT / "Project_Report.pdf"

PRODUCT = "YouTube Video Intelligence MCP Server"
KIND = "Software Engineering Project Report"
TEAM = "Dunesday"
MEMBERS = [
    ("Awwab Ghole", "BT2024033"),
    ("Avi Mathur", "BT2024026"),
    ("Muzhaib Manzoor", "BT2024129"),
    ("Tanmay Dixit", "BT2024016"),
]
REPO = "https://github.com/Awwab157/SE_PROJ"
ISSUED = "4 December 2026"
TITLE = f"{PRODUCT}: Project Report"

CSS = """
@page {
  size: A4;
  margin: 20mm 19mm 18mm 19mm;
  @top-left { content: "__PRODUCT__"; font: 8pt Cambria, Georgia, serif; color: #666; vertical-align: bottom;
              padding-bottom: 2.5mm; border-bottom: 0.4pt solid #999; }
  @top-right { content: "Project Report"; font: 8pt Cambria, Georgia, serif; color: #666; vertical-align: bottom;
               padding-bottom: 2.5mm; border-bottom: 0.4pt solid #999; }
  @bottom-center { content: counter(page); font: 8.5pt Cambria, Georgia, serif; color: #555; }
}
@page :first {
  @top-left { content: none; border: none; }
  @top-right { content: none; border: none; }
  @bottom-center { content: none; }
}
html { font-family: Cambria, "Book Antiqua", Georgia, serif; font-size: 10.5pt; line-height: 1.38; color: #1a1a1a; }
body { margin: 0; }
p, li { text-align: justify; hyphens: auto; }
p { margin: 0 0 5.5pt; orphans: 3; widows: 3; }
ul { margin: 0 0 6pt; padding-left: 15pt; }
li { margin: 0 0 2.5pt; }
h1, h2, h3 { font-family: Cambria, Georgia, serif; color: #111; break-after: avoid; page-break-after: avoid; }
#content > h1 { display: none; }
h2 { font-size: 13.5pt; margin: 16pt 0 7pt; padding-bottom: 2.5pt; border-bottom: 0.6pt solid #444; }
#content > h2:first-of-type { margin-top: 0; }
p.sub { margin: 9pt 0 4pt; break-after: avoid; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 10pt; font-size: 8.9pt; line-height: 1.3; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th, td { border: 0.5pt solid #9a9a9a; padding: 2.6pt 5pt; vertical-align: top; text-align: left; }
th { background: #ececec; font-weight: 600; }
code { font-family: Consolas, "Courier New", monospace; font-size: 0.86em; }
a { color: inherit; text-decoration: none; }
strong { font-weight: 600; }
figure { margin: 8pt 0 10pt; break-inside: avoid; page-break-inside: avoid; text-align: center; }
figure .mermaid { margin: 0; background: none; }
figure svg { max-width: 100% !important; max-height: 105mm; height: auto; }
figcaption { font-size: 9pt; font-style: italic; color: #333; margin-top: 5pt; }
figcaption b { font-style: normal; font-weight: 600; }

.cover { height: 255mm; display: flex; flex-direction: column; break-after: page; page-break-after: always; }
.cover .kind { margin: 48mm 0 0; font-size: 11pt; letter-spacing: 0.12em; text-transform: uppercase; color: #444;
               text-align: left; }
.cover .top { margin-top: 6mm; border-top: 1.2pt solid #111; border-bottom: 0.5pt solid #111; padding: 14pt 0; }
.cover .product { font-size: 25pt; line-height: 1.15; margin: 0 0 8pt; font-weight: 600; text-align: left; }
.cover .subtitle { font-size: 13pt; margin: 0; color: #333; text-align: left; }
.cover .details { margin-top: 22mm; }
.cover table { width: auto; font-size: 11pt; margin: 0; }
.cover td, .cover th { border: none; background: none; padding: 3pt 22pt 3pt 0; font-weight: normal; }
.cover td.k { color: #555; width: 32mm; }
.cover .members td { padding: 1.5pt 22pt 1.5pt 0; }
.cover .date { margin-top: auto; text-align: left; color: #444; font-size: 10.5pt; }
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

// Paragraphs that are only a bold label ("Main parts") introduce the table or list below them.
root.querySelectorAll('p').forEach((p) => {
  const s = p.firstElementChild;
  if (s && s.tagName === 'STRONG' && s.textContent.trim() === p.textContent.trim().replace(/\\s*\\(.*\\)$/, '')) {
    p.classList.add('sub');
  }
});

let n = 0;
root.querySelectorAll('pre.mermaid').forEach((pre) => {
  const fig = document.createElement('figure');
  pre.replaceWith(fig);
  fig.appendChild(pre);
  const next = fig.nextElementSibling;
  if (next && next.tagName === 'P' && next.textContent.trim().startsWith('Figure:')) {
    n += 1;
    const text = next.textContent.trim().replace(/^Figure:\\s*/, '');
    const cap = document.createElement('figcaption');
    cap.innerHTML = '<b>Figure ' + n + '.</b> ' + text.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    fig.appendChild(cap);
    next.remove();
  }
});

const FONT = 'Cambria, Georgia, serif';
mermaid.initialize({
  startOnLoad: false, theme: 'base', securityLevel: 'strict', fontFamily: FONT,
  themeVariables: {
    fontFamily: FONT, fontSize: '14px',
    primaryColor: '#f4f4f4', primaryBorderColor: '#333333', primaryTextColor: '#111111',
    secondaryColor: '#ffffff', tertiaryColor: '#fafafa', lineColor: '#333333', textColor: '#111111',
    clusterBkg: '#fbfbfb', clusterBorder: '#888888', edgeLabelBackground: '#ffffff'
  },
  flowchart: { useMaxWidth: true, curve: 'basis' }
});
mermaid.run({ querySelector: '.mermaid' })
  .then(() => { document.documentElement.dataset.render = 'done'; })
  .catch(err => { document.documentElement.dataset.render = 'error'; document.body.insertAdjacentHTML('beforeend',
    '<pre style="color:red">Diagram error: ' + String(err) + '</pre>'); });
"""


def build_html(markdown: str) -> str:
    e = html.escape
    members = "".join(f"<tr><td>{e(name)}</td><td>{e(roll)}</td></tr>" for name, roll in MEMBERS)
    cover = (
        '<section class="cover">'
        f'<p class="kind">{e(KIND)}</p>'
        f'<div class="top"><p class="product">{e(PRODUCT)}</p>'
        '<p class="subtitle"><code>yt-intel-mcp</code> release 1.0</p></div>'
        '<div class="details"><table>'
        f'<tr><td class="k">Team</td><td>{e(TEAM)}</td></tr>'
        f'<tr><td class="k">Members</td><td><table class="members">{members}</table></td></tr>'
        f'<tr><td class="k">Repository</td><td>{e(REPO.removeprefix("https://"))}</td></tr>'
        "</table></div>"
        f'<p class="date">{e(ISSUED)}</p>'
        "</section>"
    )
    css = CSS.replace("__PRODUCT__", PRODUCT)
    return (
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{e(TITLE)}</title>"
        f"<style>{css}</style></head><body>{cover}<main id='content'></main>"
        f"<script>const SOURCE = {json.dumps(markdown)};</script>"
        f"<script src='{MARKED}'></script><script src='{MERMAID}'></script>"
        f"<script>{SCRIPT}</script></body></html>"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--html", type=Path, help="also write the intermediate HTML here")
    parser.add_argument("--out", type=Path, default=OUTPUT, help="PDF path (default Project_Report.pdf)")
    args = parser.parse_args()
    browser = find_browser()
    page = build_html(SOURCE.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "report.html"
        html_path.write_text(page, encoding="utf-8")
        if args.html:
            args.html.write_text(page, encoding="utf-8")
        check_diagrams(browser, html_path)
        render(browser, html_path, args.out.resolve())
    print(f"wrote {args.out} ({args.out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
