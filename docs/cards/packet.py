"""Optional print export of the ten design sheets. Requires Pandoc and WeasyPrint."""

from pathlib import Path
import re
import subprocess

from weasyprint import HTML

HERE = Path(__file__).resolve().parent
BASE = "https://github.com/2AMLogic/workbench-io/blob/main/docs/cards/"
STYLE = """
@page {
    size: A4;
    margin: 18mm 16mm;
    @top-left { content: 'WORKBENCH-IO     /     ADAPTER CARDS'; color: #17675e; }
    @top-right { content: 'PROPOSAL A     ·     02 JAN 2027'; }
    @bottom-left { content: 'UNBUILT     /     USE WITH THE INTERLOCK AND POWER LIMITS'; }
    @bottom-right { content: counter(page) '    /    ' counter(pages); }
    font: bold 8pt 'DejaVu Sans';
    color: #526777;
}
body { margin: 0; color: #162e42; font: 10.5pt/1.38 'DejaVu Sans'; }
article { break-before: page; }
h1 { margin: 0 0 3mm; font-size: 19pt; line-height: 1.2; border-top: 2pt solid #12665d; padding-top: 3mm; }
h3 { margin: 3mm 0 1mm; font-size: 11pt; }
p, ul, ol { margin: 2.4mm 0; }
li { margin-bottom: 1.3mm; }
ul, ol { padding-left: 5mm; }
a { color: #006158; text-decoration: underline; }
pre { background: #edf3f6; border-left: 2pt solid #44748a; padding: 2mm; }
code { font: 0.92em 'DejaVu Sans Mono'; }
pre code { font-size: 8.7pt; }
table { border-collapse: collapse; width: 100%; font-size: 0.95em; }
th { text-align: left; background: #164259; color: white; }
td, th { padding: 1.3mm; vertical-align: top; border-bottom: 0.5pt solid #b0c2ca; }
tr:nth-child(even) { background: #f2f6f7; }
.dense { font-size: 9pt; line-height: 1.26; }
.dense td, .dense th { padding: 1mm; }
"""


def packet():
    index = (HERE.parent / "protocols.md").read_text(encoding="utf-8")
    sheets = re.findall(r"^\| \[[^]]+ card\]\(cards/([a-z0-9-]+\.md)\)", index, re.MULTILINE)
    if len(set(sheets)) != 10:
        raise ValueError("Expected ten designs in protocols.md")
    html = f'<title>workbench-io | Unbuilt adapter cards</title><style>{STYLE}</style>'
    for name in sheets:
        body = subprocess.check_output(
            ["pandoc", "-f", "gfm", "-t", "html5", "--wrap=none", HERE / name], text=True)
        style = "dense" if name in ("can.md", "rs485.md", "two-wire.md", "gpib.md") else ""
        html += f'<article class="{style}">{body}</article>'
    document = HTML(string=html, base_url=BASE).render()
    if len(document.pages) != len(sheets):
        raise ValueError(f"Print overflow, got {len(document.pages)} pages")
    document.write_pdf(HERE / "cards.pdf")


if __name__ == "__main__":
    packet()
