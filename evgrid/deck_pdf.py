"""PDF copy of the deck, drawn from the .pptx geometry, so Office is not needed."""
import base64
import html
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.enum.dml import MSO_FILL
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from .browser import html_to_pdf
from .config import ROOT

EMU_PX = 9525
ALIGN = {PP_ALIGN.CENTER: "center", PP_ALIGN.RIGHT: "right"}


def fonts():
    css = ""
    for name, weight in (("calibri.ttf", 400), ("calibrib.ttf", 700)):
        f = Path("/mnt/c/Windows/Fonts") / name
        if f.exists():
            css += (f"@font-face{{font-family:Calibri;font-weight:{weight};src:url(data:font/ttf;base64,"
                    f"{base64.b64encode(f.read_bytes()).decode()})}}")
    return css


def paragraphs(tf):
    out = ""
    for p in tf.paragraphs:
        run = p.runs[0] if p.runs else None
        size = (run and run.font.size) or p.font.size
        bold = (run and run.font.bold) or p.font.bold
        color = "0B0B0B"
        for f in (run and run.font, p.font):
            if f and f.color.type is not None:
                color = str(f.color.rgb)
                break
        pr = p._p.pPr
        bullet = pr is not None and any(x.tag.endswith("buChar") for x in pr)
        space = p.space_after.pt if p.space_after is not None else 0
        out += (f'<p style="margin:0 0 {space}pt;font-size:{size.pt if size else 18}pt;color:#{color};'
                f'font-weight:{700 if bold else 400};text-align:{ALIGN.get(p.alignment, "left")};'
                f'{"padding-left:24px;text-indent:-24px;" if bullet else ""}">'
                + ('<span style="display:inline-block;width:24px;text-indent:0">•</span>' if bullet else "")
                + f"{html.escape(p.text)}</p>")
    return out


def filled(fill):
    try:
        return f"background:#{fill.fore_color.rgb};" if fill.type == MSO_FILL.SOLID else ""
    except (TypeError, AttributeError):
        return ""


def shape_html(s):
    x, y, w, h = [v / EMU_PX for v in (s.left, s.top, s.width, s.height)]
    at = f"position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;box-sizing:border-box;"
    if s.shape_type == 13:
        data = base64.b64encode(s.image.blob).decode()
        return f'<img style="{at}" src="data:{s.image.content_type};base64,{data}">'
    if s.has_table:
        t = s.table
        rows = ""
        for r in t.rows:
            rows += f'<tr style="height:{r.height / EMU_PX}px">'
            for c, col in zip(r.cells, t.columns):
                rows += (f'<td style="{filled(c.fill)}width:{col.width / EMU_PX}px;box-sizing:border-box;padding:2px 9px;'
                         f'border:1px solid #fff">{paragraphs(c.text_frame)}</td>')
            rows += "</tr>"
        return f'<table style="{at}border-collapse:collapse;table-layout:fixed">{rows}</table>'
    style = at
    if hasattr(s, "fill"):
        style += filled(s.fill)
    if getattr(s, "adjustments", None) and len(s.adjustments):
        style += f"border-radius:{s.adjustments[0] * min(w, h)}px;"
    body = ""
    if s.has_text_frame and s.text.strip():
        middle = s.text_frame.vertical_anchor == MSO_ANCHOR.MIDDLE
        style += ("display:flex;flex-direction:column;padding:5px 9px;line-height:1.16;"
                  f"justify-content:{'center' if middle else 'flex-start'};")
        body = paragraphs(s.text_frame)
    return f'<div style="{style}">{body}</div>'


def build():
    prs = Presentation(ROOT / "submission" / "Presentation.pptx")
    w, h = round(prs.slide_width / EMU_PX), round(prs.slide_height / EMU_PX)
    slides = "".join(f'<section>{"".join(shape_html(s) for s in sl.shapes)}</section>' for sl in prs.slides)
    css = (f"{fonts()}@page{{size:{w}px {h}px;margin:0}}body{{margin:0;font-family:Calibri,Carlito,sans-serif}}"
           f"section{{position:relative;width:{w}px;height:{h}px;overflow:hidden;break-after:page}}")
    dest = ROOT / "submission" / "Presentation.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "deck.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>{css}</style>{slides}')
        html_to_pdf(page, dest, prefer_css_page_size=True)
    return dest


if __name__ == "__main__":
    print(build())
