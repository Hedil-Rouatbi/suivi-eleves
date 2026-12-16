"""Exports : rapport statistique PDF (graphiques) et classeur Excel (listes d'élèves par catégorie)."""

import io
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import ParagraphStyle

from core import config as cfg
from core.graphiques import CATALOGUE

BLEU = "1F3A5F"


# --- Tableau des effectifs (commun au PDF et à l'Excel) ------------------------------------

def tableau_effectifs(res) -> pd.DataFrame:
    ps = res.par_section
    t = pd.DataFrame({"Niveau": ps["niveau"], "Section": ps["section"], "Élèves": ps["eleves"],
                      "Engagés": ps["n_" + cfg.ENGAGE], "À surveiller": ps["n_" + cfg.SURVEILLER],
                      "Surv. positif": ps[cfg.S_POS], "Surv. négatif": ps[cfg.S_NEG],
                      "À risque": ps["n_" + cfg.RISQUE], "Risque positif": ps[cfg.R_POS],
                      "Risque intermédiaire": ps[cfg.R_INT], "Risque négatif": ps[cfg.R_NEG],
                      "Live manquant": ps[cfg.R_MANQ] + ps[cfg.S_MANQ], "Non évalués": ps["n_" + cfg.NON_EVALUE]})
    total = t.drop(columns=["Niveau", "Section"]).sum()
    return pd.concat([t, pd.DataFrame([{"Niveau": "TOTAL", "Section": "", **total.to_dict()}])], ignore_index=True)


# --- PDF -----------------------------------------------------------------------------------

def _img(fig, largeur, hauteur_max):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    from PIL import Image as PILImage
    w, h = PILImage.open(buf).size
    buf.seek(0)
    ratio = min(largeur / w, hauteur_max / h)
    return Image(buf, width=w * ratio, height=h * ratio)


def generer_pdf(res, date=None) -> bytes:
    """Rapport statistique : tableau des effectifs puis un graphique par page (paysage)."""
    date = date or datetime.now()
    page = landscape(A4)
    L, H = page[0] - 3 * cm, page[1] - 3.4 * cm
    titre = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=20, textColor=colors.HexColor("#1F3A5F"),
                           leading=24, spaceAfter=4)
    sous = ParagraphStyle("s", fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#5B6573"), spaceAfter=12)
    cell = ParagraphStyle("c", fontName="Helvetica", fontSize=8, leading=10)
    tete = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white)
    rubrique = ParagraphStyle("r", fontName="Helvetica-Bold", fontSize=13, textColor=colors.HexColor("#1F3A5F"),
                              spaceAfter=6)

    i = res.infos
    E = [Paragraph("Suivi des élèves - rapport statistique", titre),
         Paragraph(f"{date:%d/%m/%Y %H:%M} · {i['fichiers'][0]} + {i['fichiers'][1]} · "
                   f"{i['eleves']} élèves · règles : positif >= 2/3, négatif < 1/3 (à risque), "
                   "< 2/3 (à surveiller)", sous)]
    t = tableau_effectifs(res)
    data = [[Paragraph(c, tete) for c in t.columns]]
    for r in t.itertuples(index=False):
        data.append([Paragraph(str(v), cell) for v in r])
    larg = [2.0, 4.6] + [(L / cm - 6.6) / (len(t.columns) - 2)] * (len(t.columns) - 2)
    tab = Table(data, colWidths=[w * cm for w in larg], repeatRows=1)
    tab.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5DAE1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F5F7FA")]),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E8EEF6")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    E.append(tab)

    for onglet, fonctions in CATALOGUE:
        premiere = True
        for f in fonctions:
            fig = f(res)
            if fig is None:
                continue
            E.append(PageBreak())
            if premiere:
                E.append(Paragraph(onglet, rubrique))
                premiere = False
            else:
                E.append(Spacer(1, 0.55 * cm))
            E.append(_img(fig, L, H - 0.8 * cm))

    def pied(c, doc):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#5B6573"))
        c.drawString(1.5 * cm, 0.9 * cm, "Document interne - données d'élèves confidentielles")
        c.drawRightString(page[0] - 1.5 * cm, 0.9 * cm, f"Page {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=page, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.4 * cm,
                      bottomMargin=1.5 * cm, title="Suivi des élèves - rapport statistique").build(
        E, onFirstPage=pied, onLaterPages=pied)
    return buf.getvalue()


# --- Excel --------------------------------------------------------------------------------

COLONNES_LISTE = [("id", "Identifiant"), ("nom_affiche", "Élève"), ("niveau", "Niveau"), ("section", "Section"),
                  ("statut", "Statut"), ("seances_passees", "Séances passées"), ("presences", "Présences"),
                  ("absences", "Absences"), ("taux_presence", "Taux de présence"), ("categorie", "Catégorie")]
_FIN = Side(style="thin", color="D5DAE1")


def liste(d: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({titre: d[cle].values for cle, titre in COLONNES_LISTE})


def _feuille(wb, nom, df, formats=None):
    ws = wb.create_sheet(nom)
    ws.sheet_view.showGridLines = False
    formats = formats or {}
    for j, col in enumerate(df.columns, start=1):
        c = ws.cell(row=1, column=j, value=col)
        c.font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", start_color=BLEU, end_color=BLEU)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        largeur = {"Élève": 26, "Section": 28, "Catégorie": 26, "Type": 30, "Détail": 50}.get(col, 13)
        ws.column_dimensions[get_column_letter(j)].width = largeur
    ws.row_dimensions[1].height = 32
    for i, r in enumerate(df.itertuples(index=False), start=2):
        for j, (col, v) in enumerate(zip(df.columns, r), start=1):
            if v is None or (pd.api.types.is_scalar(v) and pd.isna(v)) or (isinstance(v, str) and v == ""):
                v = None
            c = ws.cell(row=i, column=j, value=v)
            c.font = Font(name="Arial", size=10, bold=(nom == "Synthèse" and i == len(df) + 1))
            c.border = Border(left=_FIN, right=_FIN, top=_FIN, bottom=_FIN)
            if col in formats:
                c.number_format = formats[col]
    fin = len(df) + 1
    if len(df):
        ws.auto_filter.ref = f"A1:{get_column_letter(len(df.columns))}{fin}"
    ws.freeze_panes = "C2" if len(df.columns) > 4 else "A2"
    if "Catégorie" in df.columns and len(df):
        l = get_column_letter(list(df.columns).index("Catégorie") + 1)
        for cat in sorted(cfg.CATEGORIES_TOUTES, key=len, reverse=True):
            coul = cfg.COULEURS[cat].lstrip("#")
            ws.conditional_formatting.add(f"{l}2:{l}{fin}", FormulaRule(
                formula=[f'${l}2="{cat}"'], fill=PatternFill("solid", start_color=coul, end_color=coul),
                font=Font(name="Arial", bold=True, color="FFFFFF" if cat not in (cfg.S_POS, cfg.R_POS, cfg.R_MANQ,
                                                                                    cfg.S_MANQ) else "1F2328")))
    return ws


def generer_excel(res) -> bytes:
    d = res.detail
    wb = Workbook()
    wb.remove(wb.active)
    _feuille(wb, "Synthèse", tableau_effectifs(res))
    fmt = {"Taux de présence": "0%"}
    ordre = {c: i for i, c in enumerate(cfg.CATEGORIES_TOUTES)}
    trier = lambda t: t.assign(_o=t["categorie"].map(ordre)).sort_values(["_o", "taux_presence"])  # noqa: E731
    _feuille(wb, "À risque", liste(trier(d[d["statut"] == cfg.RISQUE])), fmt)
    _feuille(wb, "À surveiller", liste(trier(d[d["statut"] == cfg.SURVEILLER])), fmt)
    _feuille(wb, "Tous les élèves", liste(d), fmt)
    _feuille(wb, "Contrôles", res.anomalies)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
