# -*- coding: utf-8 -*-
"""Génère les manuels utilisateur DynPharma et DynShop (reportlab). Usage : python3 build_manuals.py [pharmacy|shop]"""
import io
import os
import sys
from PIL import Image as PILImage
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
                                Image, KeepTogether, ListFlowable, ListItem)
from content import chapters

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "..", "..", "backend", "static")
VERSION = "Version 2.0 — Décembre 2026"

THEMES = {
    "pharmacy": dict(app="DynPharma", main=HexColor("#0d9488"), light=HexColor("#f0fdfa"), border=HexColor("#99f6e4"),
                     tagline="Application de gestion de pharmacie",
                     out="manuel_utilisation_dynpharma.pdf"),
    "shop": dict(app="DynShop", main=HexColor("#0284c7"), light=HexColor("#f0f9ff"), border=HexColor("#bae6fd"),
                 tagline="Application de gestion de boutique et de commerce",
                 out="manuel_utilisation_dynshop.pdf"),
}
DARK, SLATE = HexColor("#0f172a"), HexColor("#475569")


def build(kind):
    t = THEMES[kind]
    ss = getSampleStyleSheet()
    st = {
        "title": ParagraphStyle("T", parent=ss["Title"], fontSize=34, textColor=t["main"], spaceAfter=10),
        "sub": ParagraphStyle("S", parent=ss["Normal"], fontSize=16, textColor=DARK, alignment=TA_CENTER, leading=22),
        "small": ParagraphStyle("SM", parent=ss["Normal"], fontSize=11, textColor=SLATE, alignment=TA_CENTER, leading=16),
        "h1": ParagraphStyle("H1", parent=ss["Heading1"], fontSize=18, textColor=t["main"], spaceBefore=6, spaceAfter=8),
        "h2": ParagraphStyle("H2", parent=ss["Heading2"], fontSize=12.5, textColor=DARK, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("B", parent=ss["Normal"], fontSize=10, textColor=SLATE, leading=15, spaceAfter=5),
        "cell": ParagraphStyle("C", parent=ss["Normal"], fontSize=9, textColor=SLATE, leading=12),
        "cellh": ParagraphStyle("CH", parent=ss["Normal"], fontSize=9, textColor=white, leading=12, fontName="Helvetica-Bold"),
        "cap": ParagraphStyle("CAP", parent=ss["Normal"], fontSize=8.5, textColor=SLATE, alignment=TA_CENTER,
                              fontName="Helvetica-Oblique", spaceAfter=10),
        "toc": ParagraphStyle("TOC", parent=ss["Normal"], fontSize=11, textColor=DARK, leading=19),
    }
    chs = chapters(kind)
    story = [Spacer(1, 5 * cm), Paragraph(t["app"], st["title"]), Paragraph("Manuel d'utilisation", st["sub"]),
             Spacer(1, 0.6 * cm), Paragraph(t["tagline"], st["small"]),
             Paragraph("Pour l'administrateur, le pharmacien et le caissier" if kind == "pharmacy"
                       else "Pour le gérant, le vendeur et le caissier", st["small"])]
    story += [Spacer(1, 7 * cm), Paragraph(VERSION, st["small"]), PageBreak(), Paragraph("Sommaire", st["h1"])]
    story += [Paragraph(f"{i}. {c['title']}", st["toc"]) for i, c in enumerate(chs, 1)]
    story.append(PageBreak())

    def para(text, style="body"):
        return Paragraph(text, st[style])

    def box(text, tip):
        label = "Astuce" if tip else "Important"
        color = t["main"] if tip else HexColor("#b45309")
        bg = t["light"] if tip else HexColor("#fffbeb")
        tb = Table([[Paragraph(f"<b><font color='{color.hexval().replace('0x', '#')}'>{label} :</font></b> {text}", st["body"])]],
                   colWidths=[16.4 * cm])
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, color),
                                ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return [Spacer(1, 3), tb, Spacer(1, 6)]

    def image(name, caption):
        path = os.path.join(HERE, "shots", kind, f"{name}.jpg")
        if not os.path.exists(path):
            print("  capture manquante :", name)
            return []
        im = PILImage.open(path).convert("RGB")
        im.thumbnail((1300, 1300))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=62, optimize=True)
        buf.seek(0)
        w = 16.4 * cm
        h = w * im.height / im.width
        img = Image(buf, width=w, height=h)
        frame = Table([[img]], colWidths=[w + 2])
        frame.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, t["border"]), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        return [KeepTogether([Spacer(1, 4), frame, Spacer(1, 3), para(caption, "cap")])]

    def table(rows):
        data = [[Paragraph(c, st["cellh"]) for c in rows[0]]] + [[Paragraph(c, st["cell"]) for c in r] for r in rows[1:]]
        n = len(rows[0])
        widths = [16.4 * cm / n] * n if n != 2 else [5 * cm, 11.4 * cm]
        tb = Table(data, colWidths=widths, repeatRows=1)
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), t["main"]), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, t["light"]]),
                                ("GRID", (0, 0), (-1, -1), 0.4, t["border"]), ("TOPPADDING", (0, 0), (-1, -1), 4),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return [Spacer(1, 3), tb, Spacer(1, 8)]

    def listing(items, ordered):
        flow = ListFlowable([ListItem(para(i), leftIndent=14, value=n) if ordered else ListItem(para(i), leftIndent=14)
                             for n, i in enumerate(items, 1)],
                            bulletType="1" if ordered else "bullet", start=1 if ordered else None,
                            bulletFontSize=9, bulletColor=t["main"], leftIndent=14)
        return [flow, Spacer(1, 4)]

    for i, ch in enumerate(chs, 1):
        story.append(para(f"{i}. {ch['title']}", "h1"))
        for b in ch["blocks"]:
            kind_b = b[0]
            if kind_b == "p":
                story.append(para(b[1]))
            elif kind_b == "h":
                story.append(para(b[1], "h2"))
            elif kind_b in ("ol", "ul"):
                story += listing(b[1], kind_b == "ol")
            elif kind_b == "img":
                story += image(b[1], b[2])
            elif kind_b in ("tip", "warn"):
                story += box(b[1], kind_b == "tip")
            elif kind_b == "table":
                story += table(b[1])
        story.append(Spacer(1, 12))
    story += [Spacer(1, 1 * cm), para("— Fin du manuel —", "cap")]

    def on_page(canvas, doc):
        if doc.page == 1:
            canvas.setFillColor(t["main"])
            canvas.rect(0, A4[1] - 1.2 * cm, A4[0], 1.2 * cm, fill=1, stroke=0)
            canvas.rect(0, 0, A4[0], 0.6 * cm, fill=1, stroke=0)
            return
        canvas.setStrokeColor(t["border"])
        canvas.line(2 * cm, 1.5 * cm, A4[0] - 2 * cm, 1.5 * cm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE)
        canvas.drawString(2 * cm, 1.1 * cm, f"{t['app']} — Manuel d'utilisation")
        canvas.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"Page {doc.page}")

    out = os.path.join(STATIC, t["out"])
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=2.3 * cm, rightMargin=2.3 * cm, topMargin=1.8 * cm,
                            bottomMargin=2 * cm, title=f"{t['app']} — Manuel d'utilisation", author="DynSoft")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"PDF généré : {out} ({os.path.getsize(out) // 1024} Ko, {len(chs)} chapitres)")


if __name__ == "__main__":
    for k in (sys.argv[1:] or ["pharmacy", "shop"]):
        build(k)
