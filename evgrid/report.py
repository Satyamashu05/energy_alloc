"""Build submission/Case_Study_Report.pdf from docs/src and outputs/."""
import base64
import io
import re
import tempfile
from pathlib import Path

import markdown
import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt

from .browser import html_to_pdf
from .config import ROOT
from .facts import facts

CSS = """
@page{size:A4;margin:16mm 15mm}
body{font:10pt/1.5 Calibri,Carlito,"DejaVu Sans",sans-serif;color:#171716;margin:0}
h1{font-size:28pt;line-height:1.15;margin:8mm 0 5mm}
h2{font-size:16pt;color:#14477f;border-bottom:1.5px solid #cfe0f3;padding-bottom:3px;margin:18px 0 8px;break-after:avoid}
h3{font-size:12pt;margin:14px 0 5px;break-after:avoid}
p{margin:5px 0} ul,ol{margin:5px 0;padding-left:20px} li{margin:2px 0}
img{display:block;max-width:100%;max-height:118mm;margin:8px auto;break-inside:avoid}
.eq{display:block;max-width:100%;margin:8px auto}
table{border-collapse:collapse;width:100%;font-size:8.2pt;line-height:1.3;margin:8px 0}
th,td{border:1px solid #dddcd6;padding:3px 5px;vertical-align:top}
th{background:#eef4fb;text-align:left} tr{break-inside:avoid}
code{font-size:8.5pt;background:#f3f2ee;padding:0 2px}
a{color:#14477f}
.cover{height:262mm;display:flex;flex-direction:column;justify-content:center;break-after:page}
.kicker{color:#2a78d6;font-weight:bold;font-size:13pt}
.sub{font-size:14pt;color:#52514e}
.kpis{display:flex;gap:5mm;margin:14mm 0}
.kpis>div{flex:1;background:#eef4fb;border-radius:4mm;padding:6mm 4mm;text-align:center}
.kpis b{display:block;font-size:19pt;color:#14477f;white-space:nowrap}
.kpis span{color:#52514e;font-size:10pt}
.note{color:#52514e;font-size:9.5pt;border-top:1px solid #dddcd6;padding-top:4mm}
"""


def equation(tex):
    tex = tex.strip().replace(r"\mathrm{diag}", r"\mathrm{diag}").replace(r"\;", r"\ ")
    plt.rcParams.update({"mathtext.fontset": "cm"})
    fig = plt.figure(figsize=(0.1, 0.1))
    fig.text(0, 0, f"${tex}$", fontsize=11.5)
    buf = io.BytesIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", pad_inches=0.03, transparent=True)
    plt.close(fig)
    return f'<img class="eq" src="data:image/svg+xml;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def build():
    src = ROOT / "docs" / "src"
    values = facts()
    text = (src / "report.md").read_text()
    model = (src / "model.md").read_text()

    def fill(m):
        return model if m.group(1) == "model" else values[m.group(1)]

    text = re.sub(r"\{([a-z_0-9]+)\}", lambda m: fill(m) if m.group(1) in values or m.group(1) == "model"
                  else m.group(0), text.replace("{model}", "@@MODEL@@"))
    left = re.findall(r"\{[a-z_0-9]+\}", text)
    if left:
        raise KeyError(f"unfilled placeholders: {left}")
    text = text.replace("@@MODEL@@", model)
    equations = []

    def hold(m):
        equations.append(equation(m.group(1)))
        return f"\n\nEQN{len(equations) - 1}X\n\n"

    text = re.sub(r"\$\$(.+?)\$\$", hold, text, flags=re.S)
    text = text.replace('<div class="cover">', '<div class="cover" markdown="1">')
    html = markdown.markdown(text, extensions=["tables", "md_in_html"])
    for i, eq in enumerate(equations):
        html = html.replace(f"<p>EQN{i}X</p>", eq)

    def inline(m):
        data = base64.b64encode((src / m.group(1)).resolve().read_bytes()).decode()
        return f'src="data:image/png;base64,{data}"'

    html = re.sub(r'src="([^"]+\.png)"', inline, html)
    dest = ROOT / "submission" / "Case_Study_Report.pdf"
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "report.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}</style>{html}')
        html_to_pdf(page, dest, display_header_footer=True, header_template="<span></span>",
                    footer_template='<div style="font-size:8px;color:#898781;width:100%;text-align:center">'
                                    '<span class="pageNumber"></span> / <span class="totalPages"></span></div>',
                    prefer_css_page_size=True)
    return dest


if __name__ == "__main__":
    print(build())
