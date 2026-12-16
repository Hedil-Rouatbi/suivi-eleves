"""Exports de l'évolution par semaine : classeur Excel (tableaux) et rapport PDF (graphiques)."""

import io
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer

from core import config as cfg
from core import graphiques_hebdo as gh
from core.hebdo import seuil, tableau_pivot

_FIN = Side(style="thin", color="D5DAE1")
_BORD = Border(left=_FIN, right=_FIN, top=_FIN, bottom=_FIN)
_ECHELLE = {cfg.RISQUE: "D6403B", cfg.SURVEILLER: "DDA01C", cfg.ENGAGE: "1E8E3E"}


def _entete(ws, ligne, valeurs, largeur_1=36):
    for j, v in enumerate(valeurs, start=1):
        c = ws.cell(row=ligne, column=j, value=v)
        c.font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", start_color="1F3A5F", end_color="1F3A5F")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _BORD
        ws.column_dimensions[get_column_letter(j)].width = largeur_1 if j == 1 else 14
    ws.row_dimensions[ligne].height = 30


def _bloc(ws, ligne, titre, pct: pd.DataFrame, n: pd.DataFrame, statut):
    """Un tableau « % (effectif) » : lignes = sections, colonnes = semaines."""
    sens, val = seuil(statut)
    titre += f"  —  objectif {'<' if sens == 'max' else '>'} {val * 100:.0f} % (en rouge gras : objectif non atteint)"
    ws.cell(row=ligne, column=1, value=titre).font = Font(name="Arial", bold=True, size=12, color="1F3A5F")
    ligne += 1
    _entete(ws, ligne, ["Section"] + list(pct.columns))
    debut = ligne + 1
    for i, (g, r) in enumerate(pct.iterrows()):
        l = debut + i
        c = ws.cell(row=l, column=1, value=g)
        c.font = Font(name="Arial", size=10, bold=g == "TOTAL")
        c.border = _BORD
        for j, col in enumerate(pct.columns, start=2):
            v = r[col]
            c = ws.cell(row=l, column=j, value=None if pd.isna(v) else float(v))
            c.number_format = "0%"
            c.font = Font(name="Arial", size=10, bold=g == "TOTAL")
            c.alignment = Alignment(horizontal="center")
            c.border = _BORD
            k = n.at[g, col]
            if pd.notna(k):
                c.comment = Comment(f"{int(k)} élève(s)", "Suivi")
    fin = debut + len(pct) - 1
    if len(pct.columns):
        plage = f"B{debut}:{get_column_letter(len(pct.columns) + 1)}{fin}"
        sens, val = seuil(statut)
        haut_gauche = f"B{debut}"
        echoue = f"{haut_gauche}>={val}" if sens == "max" else f"{haut_gauche}<={val}"
        ws.conditional_formatting.add(plage, FormulaRule(
            formula=[f"AND(ISNUMBER({haut_gauche}),{echoue})"], stopIfTrue=False,
            font=Font(name="Arial", bold=True, color="A61B1B")))
        ws.conditional_formatting.add(plage, ColorScaleRule(start_type="num", start_value=0, start_color="FFFFFF",
                                                            end_type="num", end_value=1, end_color=_ECHELLE[statut]))
    return fin + 3


def generer_excel(ev) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for vue, nom in (("sections", "Par section"), ("niveaux", "Par niveau")):
        ws = wb.create_sheet(nom)
        ws.sheet_view.showGridLines = False
        ws["A1"] = f"Évolution par semaine — {nom.lower()} (pourcentages ; effectif en commentaire de cellule)"
        ws["A1"].font = Font(name="Arial", bold=True, size=13, color="1F3A5F")
        ligne = 3
        for s in (cfg.RISQUE, cfg.SURVEILLER, cfg.ENGAGE):
            ligne = _bloc(ws, ligne, f"% {s}", tableau_pivot(ev, s, vue, "pct"), tableau_pivot(ev, s, vue, "n"), s)
        ws.freeze_panes = "B5"

    ws = wb.create_sheet("Effectifs")
    ws.sheet_view.showGridLines = False
    c = ev.comptes.copy()
    c.insert(0, "Semaine", c["lundi"].map(ev.libelles))
    c = c.drop(columns="lundi").rename(columns={
        "niveau": "Niveau", "section": "Section", "evalues": "Élèves évalués", "non_evalues": "Non évalués",
        **{f"n_{s}": s for s in cfg.STATUTS}, **{f"pct_{s}": f"% {s}" for s in cfg.STATUTS}})
    _entete(ws, 1, list(c.columns), largeur_1=14)
    ws.column_dimensions["C"].width = 30
    for i, r in enumerate(c.itertuples(index=False), start=2):
        for j, (col, v) in enumerate(zip(c.columns, r), start=1):
            cell = ws.cell(row=i, column=j, value=None if (not isinstance(v, str) and pd.isna(v)) else v)
            cell.font = Font(name="Arial", size=10)
            cell.border = _BORD
            if col.startswith("% "):
                cell.number_format = "0.0%"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(c.columns))}{len(c) + 1}"
    ws.freeze_panes = "A2"

    ws = wb.create_sheet("Fichiers")
    f = ev.fichiers.copy()
    f["Date"] = f["Date"].astype(str)
    _entete(ws, 1, list(f.columns), largeur_1=40)
    for i, r in enumerate(f.itertuples(index=False), start=2):
        for j, v in enumerate(r, start=1):
            ws.cell(row=i, column=j, value=v).font = Font(name="Arial", size=10)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generer_pdf(ev, statuts=(cfg.RISQUE, cfg.SURVEILLER, cfg.ENGAGE), date=None) -> bytes:
    date = date or datetime.now()
    page = landscape(A4)
    L, H = page[0] - 3 * cm, page[1] - 3.6 * cm
    titre = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=20, textColor=colors.HexColor("#1F3A5F"),
                           leading=24, spaceAfter=4)
    sous = ParagraphStyle("s", fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#5B6573"), spaceAfter=10)

    def img(fig):
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=190, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        buf.seek(0)
        from PIL import Image as P
        w, h = P.open(buf).size
        buf.seek(0)
        r = min(L / w, (H - 1.2 * cm) / h)
        return Image(buf, width=w * r, height=h * r)

    sem = [ev.libelles[s] for s in ev.semaines]
    E = [Paragraph("Suivi des élèves - évolution par semaine", titre),
         Paragraph(f"{date:%d/%m/%Y %H:%M} · {len(sem)} semaine(s) : {sem[0]} à {sem[-1]} · "
                   f"pourcentages calculés sur les élèves évalués de chaque section", sous)]
    figs = [gh.trois_statuts(ev), gh.repartition_semaines(ev),
            gh.trois_statuts_groupes(ev, "niveaux", gh.liste_groupes(ev, "niveaux"),
                                     f"Les trois statuts par niveau (objectifs : risque < {cfg.seuil_txt(cfg.OBJECTIF_RISQUE_MAX)}, "
                                     f"surveiller / engagés > {cfg.seuil_txt(cfg.OBJECTIF_ENGAGE_MIN)})")]
    for niveau, liste_g in gh.paquets_groupes(ev, "sections"):
        figs.append(gh.trois_statuts_groupes(ev, "sections", liste_g, f"{niveau} : les trois statuts par section"))
    for s in statuts:
        figs += [gh.courbes(ev, s, "niveaux"), gh.courbes(ev, s, "sections"), gh.heatmap(ev, s, "sections")]
    premiere = True
    for fig in figs:
        if fig is None:
            continue
        if not premiere:
            E.append(PageBreak())
        else:
            E.append(Spacer(1, 0.2 * cm))
        premiere = False
        E.append(img(fig))

    def pied(c, doc):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#5B6573"))
        c.drawString(1.5 * cm, 0.9 * cm, "Document interne - données d'élèves confidentielles")
        c.drawRightString(page[0] - 1.5 * cm, 0.9 * cm, f"Page {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=page, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.4 * cm,
                      bottomMargin=1.5 * cm, title="Évolution par semaine").build(E, onFirstPage=pied,
                                                                                   onLaterPages=pied)
    return buf.getvalue()
