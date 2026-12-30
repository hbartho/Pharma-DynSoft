"""Bulletin de paie (PDF A4) remis à l'employé."""
import base64
import io
import os
from datetime import date, timedelta
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.payroll import NO_CENTS, hours_text, next_month
from services.tz_service import now_local

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
BRANDS = {"shop": ("DynShop", "#0284c7", "logo-dynshop.png"), "pharmacy": ("DynPharma", "#0d9488", "logo-dynpharma.png")}
PAYMENTS = {"cash": "Espèces", "card": "Carte", "orange_money": "Orange Money", "mtn_money": "MTN Money", "mobile_money": "Mobile Money",
            "check": "Chèque", "transfer": "Virement bancaire"}
ROLES = {"shop": {"admin": "Gérant", "pharmacien": "Vendeur", "caissier": "Caissier"},      # comme config/businessVocabulary.js
         "pharmacy": {"admin": "Administrateur", "pharmacien": "Pharmacien", "caissier": "Caissier"}}
SYMBOLS = {"EUR": "€", "USD": "$", "CAD": "$ CAD", "XOF": "FCFA"}
SLATE, GRID, SOFT, TINT = (colors.HexColor(c) for c in ("#1e293b", "#475569", "#f1f5f9", "#dbe7f1"))


def _day(iso) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else ""


def _logo(settings: dict, default: str):
    """Logo choisi dans Paramètres (celui des reçus) ; illisible ou absent : logo par défaut."""
    from reportlab.lib.utils import ImageReader
    custom = settings.get("receipt_logo") or ""
    sources = [os.path.join(STATIC, default)]
    if isinstance(custom, str) and custom.startswith("data:image/"):
        sources.insert(0, custom)
    for source in sources:
        try:
            data = io.BytesIO(base64.b64decode(source.split(",", 1)[1])) if source is custom else source
            w, h = ImageReader(data).getSize()
            if source is custom:
                data.seek(0)
            scale = 2.2 * cm / max(w, h)
            return Image(data, w * scale, h * scale, mask="auto")
        except Exception:
            continue
    return ""


def build(pay: dict, settings: dict) -> bytes:
    """Bulletin en grille : identité, lignes « à payer / à retenir », cumuls de l'année, net et signatures."""
    kind = "shop" if settings.get("business_type") == "shop" else "pharmacy"
    brand, color, logo = BRANDS[kind]
    methods = {**PAYMENTS, **{m["code"]: m["name"] for m in settings.get("payment_methods") or [] if isinstance(m, dict) and m.get("code") and m.get("name")}}
    color = colors.HexColor(color)
    currency = settings.get("currency") or "GNF"
    shop = (settings.get("pharmacy_name") or settings.get("shop_name") or "").strip() or brand
    employee = pay["employee"]

    def num(value, decimals=None):
        decimals = (0 if currency in NO_CENTS else 2) if decimals is None else decimals
        return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")

    def style(name, **kw):
        return ParagraphStyle(name, **{"fontName": "Helvetica", "fontSize": 9, "leading": 11.5, "textColor": SLATE, **kw})

    bold = {"fontName": "Helvetica-Bold"}
    normal, strong, small = style("n"), style("b", **bold), style("s", fontSize=8, leading=10.5, textColor=colors.HexColor("#64748b"))
    right, right_strong = style("r", alignment=2), style("rb", alignment=2, **bold)
    label, value, value_strong = style("l", fontSize=7, leading=9, alignment=1), style("v", alignment=1), style("vb", alignment=1, **bold)
    p = lambda text, st=normal: Paragraph(escape(str(text)), st)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.3 * cm, bottomMargin=1.3 * cm,
                            title=f"Bulletin de paie {pay['month_label']} - {employee['name']}", author=shop)
    width = doc.width
    grid = [("GRID", (0, 0), (-1, -1), 0.7, GRID), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]

    contact = [p(shop, style("h", fontSize=14, leading=18, **{**bold, "textColor": color}))]
    if settings.get("pharmacy_address"):
        contact.append(p(settings["pharmacy_address"]))
    if settings.get("pharmacy_phone"):
        contact.append(p(f"Tél : {settings['pharmacy_phone']}"))
    if settings.get("pharmacy_email"):
        contact.append(p(f"E-mail : {settings['pharmacy_email']}"))
    heading = [p("BULLETIN DE PAIE", style("t", fontSize=14, leading=19, alignment=1, **bold)), p(pay["month_label"].capitalize(), style("m", fontSize=10.5, leading=14, alignment=1))]
    head = Table([[_logo(settings, logo), contact, heading]], colWidths=[2.6 * cm, width - 9.6 * cm, 7 * cm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, 0), 0), ("BACKGROUND", (2, 0), (2, 0), TINT),
                              ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story = [head, Spacer(1, 8)]
    if not pay["validated"]:
        draft = Table([[p("PROJET : cette paie n'est pas encore validée ni payée.", style("d", **{**bold, "textColor": colors.HexColor("#92400e")}))]], colWidths=[width])
        draft.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7"))]))
        story += [draft, Spacer(1, 6)]

    def identity(cells, widths, main=False):
        table = Table([[p(c[0], label) for c in cells], [p("-" if c[1] in (None, "") else c[1], value_strong if main else value) for c in cells]], colWidths=[width * w for w in widths])
        table.setStyle(TableStyle(grid + [("BACKGROUND", (0, 1), (-1, 1), colors.white if main else TINT)]))
        return table

    first = date.fromisoformat(f"{pay['month']}-01")
    period = f"{first:%d/%m/%Y} au {next_month(first) - timedelta(days=1):%d/%m/%Y}"
    story += [
        identity([("NOM ET PRÉNOM", employee["name"]), ("QUALIFICATION", employee.get("job_title") or ROLES[kind].get(employee["role"], employee["role"])),
                  ("TYPE DE PAIE", "Horaire"), ("MATRICULE", employee.get("registration_number") or employee["employee_code"])], (0.32, 0.32, 0.16, 0.20), main=True),
        identity([("DATE D'EMBAUCHE", _day(employee.get("hired_on"))), ("N° CNSS", employee.get("cnss_number")), ("N° RETRAITE", employee.get("pension_number")),
                  ("DATE DE NAISSANCE", _day(employee.get("birth_date")))], (0.25,) * 4),
        identity([("SITUATION DE FAMILLE", employee.get("family_status")), ("PERSONNES À CHARGE", employee.get("dependents")),
                  ("SALAIRE HORAIRE", num(pay["hourly_rate"] or 0, 2)), ("PÉRIODE DE PAIE", period)], (0.22, 0.20, 0.20, 0.38)),
        Spacer(1, 8)]

    rows = [[p(t, style("th", fontSize=8, leading=10, alignment=1, **bold)) for t in ("CODE", "LIBELLÉ", "BASE / NOMBRE", "TAUX", "À PAYER", "À RETENIR")]]
    look = [("BACKGROUND", (0, 0), (-1, 0), TINT), ("LINEBELOW", (0, 0), (-1, 0), 0.7, GRID)]

    def line(code, text, base="", rate="", pay_in="", keep="", main=False, detail=None):
        if main:
            look.append(("BACKGROUND", (0, len(rows)), (-1, len(rows)), SOFT))
        num_style = right_strong if main else right
        name = [p(text, strong if main else normal)] + ([p(detail, small)] if detail else [])
        rows.append([p(code, value), name] + [p(x, num_style) for x in (base, rate, pay_in, keep)])

    adjusted = f"dont {hours_text(pay['adjust_minutes'])} de correction" + (f" ({pay['adjust_note']})" if pay.get("adjust_note") else "") if pay["adjust_minutes"] and pay["shifts"] else None
    line("100", "Salaire de base", hours_text(pay["total_minutes"]), num(pay["hourly_rate"] or 0, 2), num(pay["base"]), detail=adjusted)
    for i, b in enumerate(pay["bonuses"]):
        line(201 + i, b["label"], pay_in=num(b["amount"]))
    line("300", "SALAIRE BRUT", pay_in=num(pay["gross"]), main=True)
    for i, c in enumerate(pay["contributions"]):
        line(401 + i, c["label"], num(c["base"]), "tranches" if c["rate"] is None else f"{c['rate']:g} %".replace(".", ","), keep=num(c["amount"]))
    for i, d in enumerate(pay["deductions"]):
        line(501 + i, d["label"], keep=num(d["amount"]))
    for i, a in enumerate(pay["advances"]):
        line(601 + i, f"Avance du {_day(a['date'])}", keep=num(a["amount"]), detail=" · ".join(x for x in (methods.get(a["payment_method"], a["payment_method"]), a.get("note")) if x))
    if pay["carry_in"]:
        line("690", "Avances restant à déduire des mois précédents", keep=num(pay["carry_in"]))
    if pay["carry_out"]:
        line("691", "Avances reportées sur la prochaine paie", pay_in=num(pay["carry_out"]), detail="le salaire du mois ne les couvre pas")
    line("700", "TOTAUX", pay_in=num(pay["gross"] + pay["carry_out"]),
         keep=num(pay["contributions_total"] + pay["deductions_total"] + pay["advances_total"] + pay["carry_in"]), main=True)
    table = Table(rows, colWidths=[width * w for w in (0.08, 0.35, 0.16, 0.12, 0.145, 0.145)], repeatRows=1)
    table.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.7, GRID), ("LINEAFTER", (0, 0), (-2, -1), 0.7, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEABOVE", (0, -1), (-1, -1), 0.7, GRID),
                               ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)] + look))
    story += [table, Spacer(1, 8)]

    end = []
    if pay.get("year"):
        y = pay["year"]
        end += [identity([(f"CUMUL HEURES {pay['month'][:4]}", hours_text(round(y["total_minutes"]))), ("CUMUL SALAIRE BRUT", num(y["gross"])),
                          ("CUMUL COTISATIONS", num(y["contributions_total"])), ("CUMUL NET", num(y["net"]))], (0.25,) * 4), Spacer(1, 8)]
    white = {**bold, "textColor": colors.white}
    net = Table([[p("NET PAYÉ" if pay["validated"] else "NET À PAYER", style("nl", fontSize=12, leading=16, **white)),
                  p(f"{num(pay['net'])} {SYMBOLS.get(currency, currency)}", style("nv", fontSize=14, leading=18, alignment=2, **white))]], colWidths=[width * 0.5, width * 0.5])
    net.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), color), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                             ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    end += [net, Spacer(1, 6)]
    payment = pay.get("payment")
    if payment and payment["method"]:
        text = f"Payé le {_day(payment['date'])} - {methods.get(payment['method'], payment['method'])}"
        end.append(p(text + (f" - N° {payment['reference']}" if payment.get("reference") else "")))
    if pay["employer_total"]:
        end.append(p(f"Part employeur versée en plus du salaire, pour information : {num(pay['employer_total'])} {SYMBOLS.get(currency, currency)}"))
    if pay.get("notes"):
        end.append(p(f"Note : {pay['notes']}"))
    signs = Table([[p("Cachet et signature de l'employeur", small), p("Signature de l'employé (reçu)", small)], ["", ""]], colWidths=[width / 2] * 2, rowHeights=[16, 2.4 * cm])
    signs.setStyle(TableStyle([("BOX", (0, 0), (0, -1), 0.7, GRID), ("BOX", (1, 0), (1, -1), 0.7, GRID)]))
    end += [Spacer(1, 10), signs, Spacer(1, 6),
            p(f"Montants en {SYMBOLS.get(currency, currency)} - Document généré le {now_local().strftime('%d/%m/%Y à %H:%M')} - Produit par {brand}", small)]
    story.append(KeepTogether(end))
    doc.build(story)
    return buf.getvalue()
