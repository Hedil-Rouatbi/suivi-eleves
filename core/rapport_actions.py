"""Exports de la liste d'appels et du tableau par section : PDF (tableaux expliqués) et Excel (à remplir)."""

import io
from datetime import date, datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core import config as cfg
from core.styles_tableaux import style_sections

BLEU = colors.HexColor("#1F3A5F")
GRIS = colors.HexColor("#5B6573")
LIGNE = colors.HexColor("#D5DAE1")
FOND = colors.HexColor("#F5F7FA")

_S = {
    "titre": ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=17, textColor=BLEU, leading=21, spaceAfter=2),
    "sous": ParagraphStyle("s", fontName="Helvetica", fontSize=8.5, textColor=GRIS, leading=11, spaceAfter=8),
    "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=10.5, textColor=BLEU, spaceBefore=6, spaceAfter=3),
    "p": ParagraphStyle("p", fontName="Helvetica", fontSize=8.2, leading=10.8),
    "pb": ParagraphStyle("pb", fontName="Helvetica-Bold", fontSize=8.2, leading=10.8),
    "cell": ParagraphStyle("c", fontName="Helvetica", fontSize=7.3, leading=8.8),
    "cellb": ParagraphStyle("cb", fontName="Helvetica-Bold", fontSize=7.3, leading=8.8),
    "tete": ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=7.3, leading=8.8, textColor=colors.white),
}


def _t(v) -> str:
    """Texte sûr pour les polices PDF standard (caractères spéciaux remplacés, HTML échappé)."""
    s = "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)
    for a, b in (("≤", "<="), ("≥", ">="), ("−", "-"), ("·", "-"), ("’", "'"), (" ", " "), ("✓", "oui"),
                 ("✗", "non")):
        s = s.replace(a, b)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return s.encode("cp1252", "replace").decode("cp1252")


def _pied(titre):
    def f(c, doc):
        c.saveState()
        c.setFont("Helvetica", 7)
        c.setFillColor(GRIS)
        c.drawString(1.2 * cm, 0.8 * cm, f"{titre} - document interne, données d'élèves confidentielles")
        c.drawRightString(landscape(A4)[0] - 1.2 * cm, 0.8 * cm, f"Page {doc.page}")
        c.restoreState()
    return f


def _encadre(lignes, largeur):
    """Encadré « Comment lire » : liste de (pastille couleur ou None, titre, texte)."""
    data = []
    styles = [("BOX", (0, 0), (-1, -1), 0.6, LIGNE), ("BACKGROUND", (0, 0), (-1, -1), FOND),
              ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    for i, (couleur, titre, texte) in enumerate(lignes):
        data.append(["", Paragraph(_t(titre), _S["pb"]), Paragraph(_t(texte), _S["p"])])
        if couleur:
            styles.append(("BACKGROUND", (0, i), (0, i), colors.HexColor(couleur)))
    t = Table(data, colWidths=[0.35 * cm, 4.2 * cm, largeur - 4.55 * cm])
    t.setStyle(TableStyle(styles))
    return t


def _tableau(df: pd.DataFrame, largeurs_cm, fonds: dict | None = None, gras_lignes=(), entete_couleurs=None,
             encres: dict | None = None, centre_a_partir_de: int | None = None):
    """Tableau PDF : en-tête répété à chaque page, lignes alternées, cellules colorées (fonds[(i, j)] = hex)."""
    def style(i, j, base, tete=False):
        if not (encres and (i, j) in encres) and (centre_a_partir_de is None or j < centre_a_partir_de):
            return base
        return ParagraphStyle(f"x{i}_{j}", parent=base,
                              textColor=colors.HexColor(encres[(i, j)]) if encres and (i, j) in encres
                              else base.textColor,
                              alignment=1 if centre_a_partir_de is not None and j >= centre_a_partir_de else 0)

    data = [[Paragraph(_t(c), style(-1, j, _S["tete"])) for j, c in enumerate(df.columns)]]
    for i, r in enumerate(df.itertuples(index=False)):
        st = _S["cellb"] if i in gras_lignes else _S["cell"]
        data.append([Paragraph(_t(v), style(i, j, st)) for j, v in enumerate(r)])
    t = Table(data, colWidths=[w * cm for w in largeurs_cm], repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), BLEU), ("GRID", (0, 0), (-1, -1), 0.35, LIGNE),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, FOND]), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
             ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    for j, c in (entete_couleurs or {}).items():
        style.append(("BACKGROUND", (j, 0), (j, 0), colors.HexColor(c)))
    for (i, j), c in (fonds or {}).items():
        style.append(("BACKGROUND", (j, i + 1), (j, i + 1), colors.HexColor(c)))
    for i in gras_lignes:
        style.append(("LINEABOVE", (0, i + 1), (-1, i + 1), 1.0, BLEU))
    t.setStyle(TableStyle(style))
    return t


def _pct(v, dec=0):
    return "" if v is None or pd.isna(v) else f"{v * 100:.{dec}f} %".replace(".", ",")


def _ent(v):
    return "" if v is None or pd.isna(v) else f"{v:.0f}"


def _doc(buf, titre):
    return SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                             topMargin=1.1 * cm, bottomMargin=1.3 * cm, title=titre)


# --- Liste d'appels ------------------------------------------------------------------------------

def _definitions(reglages):
    return {p: d.format(j=reglages.jours_inactif) for p, d in cfg.DEFINITIONS_PRIORITE.items()}


def pdf_appels(t: pd.DataFrame, reglages, ref: date | None, titre_filtre: str = "") -> bytes:
    larg = landscape(A4)[0] - 2.4 * cm
    defs = _definitions(reglages)
    n = t["priorite"].value_counts()
    E = [Paragraph("Liste d'appels - équipe Support", _S["titre"]),
         Paragraph(_t(f"Généré le {datetime.now():%d/%m/%Y %H:%M} · données au {ref:%d/%m/%Y}" if ref else
                      f"Généré le {datetime.now():%d/%m/%Y %H:%M}") +
                   _t(f" · {len(t)} élève(s){' · ' + titre_filtre if titre_filtre else ''}"), _S["sous"])]
    lignes = [(cfg.COULEURS_PRIORITE[p], f"{p} : {int(n.get(p, 0))} élève(s)", defs[p]) for p in cfg.PRIORITES]
    lignes += [
        (None, "Catégorie", "Statut du dashboard + présence aux lives : positif = au moins 2/3 des séances, "
                            "négatif = moins de 1/3 (à risque) ou moins de 2/3 (à surveiller)."),
        (None, "Replays", f"« Rattrape en replay » = vues replay couvrant au moins {reglages.seuil_replay:.0%} "
                          "des séances manquées."),
        (None, "Jours", "Jours écoulés entre la date de la colonne « Dernière séance » du fichier live et la date "
                        "des données."),
    ]
    E += [KeepTogether([Paragraph("Comment lire cette liste", _S["h"]), _encadre(lignes, larg)]), Spacer(1, 6)]

    tab = pd.DataFrame({
        "Priorité": t["priorite"].str.replace(" · ", "\n", regex=False),
        "Élève": t["nom_affiche"], "Section": t["niveau"].astype(str) + " " + t["section"].astype(str),
        "Téléphone": t.get("telephone", pd.Series([""] * len(t))).fillna(""),
        "Catégorie": t["categorie"],
        "Lives": [f"{_ent(p)}/{_ent(s)} ({_pct(x)})" if pd.notna(x) else "?" for p, s, x in
                  zip(t["presences"], t["seances_passees"], t["taux_presence"])],
        "Replays": t["replay"], "Jours": [("aucun live" if p == 0 else _ent(j)) for p, j in
                                         zip(t["presences"], t["jours_sans_live"])],
        "Score": t["score"].map(_ent), "Pourquoi": t["raison"], "Action suggérée": t["action"],
    })
    fonds = {}
    for i, p in enumerate(t["priorite"]):
        fonds[(i, 0)] = cfg.FONDS_PRIORITE.get(p, "#ffffff")
        c = t["categorie"].iloc[i]
        if c in cfg.COULEURS:
            fonds[(i, 4)] = _clair(cfg.COULEURS[c])
    E.append(_tableau(tab, [1.6, 3.0, 3.4, 2.1, 2.5, 1.8, 2.0, 1.2, 1.0, 5.2, 4.9], fonds))
    buf = io.BytesIO()
    _doc(buf, "Liste d'appels").build(E, onFirstPage=_pied("Liste d'appels"), onLaterPages=_pied("Liste d'appels"))
    return buf.getvalue()


def _clair(hexa: str, f: float = 0.72) -> str:
    """Version claire d'une couleur (fond de cellule lisible)."""
    h = hexa.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (int(c + (255 - c) * f) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def excel_appels(t: pd.DataFrame, reglages, ref: date | None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Liste d'appels"
    ws.sheet_view.showGridLines = False
    ws["A1"] = "Liste d'appels - équipe Support"
    ws["A1"].font = Font(name="Arial", bold=True, size=14, color="1F3A5F")
    ws["A2"] = (f"Données au {ref:%d/%m/%Y} · " if ref else "") + f"{len(t)} élève(s) · " \
               "Remplir les colonnes « Contacté le », « Résultat » et « Commentaire » après chaque appel."
    ws["A2"].font = Font(name="Arial", size=9, color="5B6573")

    cols = [("Priorité", 15), ("Élève", 24), ("Niveau", 10), ("Section", 24), ("Téléphone", 15), ("Catégorie", 21),
            ("Présence lives", 11), ("Lives suivis", 10), ("Replays", 18), ("Jours depuis dernière séance", 12),
            ("Score", 7), ("Pourquoi", 60), ("Action suggérée", 48), ("Contacté le", 12), ("Résultat", 16),
            ("Commentaire", 34), ("Identifiant", 12)]
    h = 4
    fin_ = Side(style="thin", color="D5DAE1")
    bord = Border(left=fin_, right=fin_, top=fin_, bottom=fin_)
    for j, (c, w) in enumerate(cols, start=1):
        x = ws.cell(row=h, column=j, value=c)
        a_remplir = c in ("Contacté le", "Résultat", "Commentaire")
        couleur = "2A78D6" if a_remplir else "1F3A5F"
        x.font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
        x.fill = PatternFill("solid", start_color=couleur, end_color=couleur)
        x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        x.border = bord
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[h].height = 32

    for i, r in enumerate(t.itertuples(index=False), start=h + 1):
        rd = r._asdict()
        vals = [rd["priorite"], rd["nom_affiche"], rd["niveau"], rd["section"], rd.get("telephone"),
                rd["categorie"], rd["taux_presence"],
                f"{_ent(rd['presences'])}/{_ent(rd['seances_passees'])}", rd["replay"],
                ("aucun live" if rd["presences"] == 0 else rd["jours_sans_live"]), rd["score"],
                rd["raison"], rd["action"], None, None, None, rd["id"] or None]
        for j, v in enumerate(vals, start=1):
            if v is not None and not isinstance(v, str) and pd.isna(v):
                v = None
            c = ws.cell(row=i, column=j, value=v)
            c.font = Font(name="Arial", size=9.5, bold=(j == 1))
            c.border = bord
            c.alignment = Alignment(vertical="top", wrap_text=j in (12, 13, 16))
        ws.cell(row=i, column=5).number_format = "@"          # téléphone en texte (garde le +216)
        ws.cell(row=i, column=7).number_format = "0%"
        ws.cell(row=i, column=14).number_format = "DD/MM/YYYY"
        fond = cfg.FONDS_PRIORITE.get(rd["priorite"], "FFFFFF").lstrip("#")
        ws.cell(row=i, column=1).fill = PatternFill("solid", start_color=fond, end_color=fond)
        if rd["categorie"] in cfg.COULEURS:
            cc = _clair(cfg.COULEURS[rd["categorie"]]).lstrip("#")
            ws.cell(row=i, column=6).fill = PatternFill("solid", start_color=cc, end_color=cc)
    fin = h + max(len(t), 1)
    dv = DataValidation(type="list", formula1='"Joint,Pas de réponse,Numéro erroné,À rappeler,Message laissé"',
                        allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"O{h + 1}:O{fin + 200}")
    ws.auto_filter.ref = f"A{h}:{get_column_letter(len(cols))}{fin}"
    ws.freeze_panes = ws.cell(row=h + 1, column=3)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    aide = wb.create_sheet("Comment lire")
    aide.column_dimensions["A"].width, aide.column_dimensions["B"].width = 28, 110
    lignes = [("Priorité", "Définition")] + [(p, d) for p, d in _definitions(reglages).items()] + [
        ("", ""), ("Colonne", "Signification"),
        ("Catégorie", "Statut du dashboard + présence aux lives (positif >= 2/3 des séances ; négatif < 1/3 pour "
                      "« à risque », < 2/3 pour « à surveiller »)."),
        ("Présence lives", "Présences / séances passées."),
        ("Replays", f"« Rattrape en replay » : vues replay >= {reglages.seuil_replay:.0%} des séances manquées. "
                    "« Peu de replays » : moins. « Aucun replay » : 0."),
        ("Jours depuis dernière séance", "Date des données moins la date de la colonne « Dernière séance » du "
                                         "fichier live. « aucun live » : 0 présence."),
        ("Pourquoi", "Résumé des chiffres de l'élève qui expliquent sa priorité."),
        ("Action suggérée", "Proposition d'action, à adapter par l'équipe."),
        ("Contacté le / Résultat / Commentaire", "À remplir par l'équipe après l'appel (liste déroulante pour le "
                                                 "résultat)."),
    ]
    for i, (a, b) in enumerate(lignes, start=1):
        aide.cell(row=i, column=1, value=a).font = Font(name="Arial", bold=True, size=10)
        c = aide.cell(row=i, column=2, value=b)
        c.font = Font(name="Arial", size=10)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if a in cfg.FONDS_PRIORITE:
            f = cfg.FONDS_PRIORITE[a].lstrip("#")
            aide.cell(row=i, column=1).fill = PatternFill("solid", start_color=f, end_color=f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --- Tableau par section ----------------------------------------------------------------------------

EXPLICATIONS_SECTIONS = [
    ("Élèves évalués", "Élèves ayant un statut (les « Pas encore évalué » sont exclus)."),
    ("Engagés / À surveiller / À risque", "Nombre d'élèves de chaque statut (colonne Statut du dashboard)."),
    ("% à risque", f"À risque / élèves évalués. Objectif : moins de {cfg.seuil_txt(cfg.OBJECTIF_RISQUE_MAX)} "
                   "(case rouge si dépassé, verte sinon)."),
    ("Risque + / interm. / −", "Élèves à risque selon la présence aux lives : + = au moins 2/3 des séances, "
                               "interm. = entre 1/3 et 2/3, − = moins de 1/3."),
    ("Surv. + / −", "Élèves à surveiller : + = au moins 2/3 des séances, − = moins de 2/3."),
    ("Rattrapent en replay", "Élèves à risque (− ou interm.) ou à surveiller − qui compensent les lives manqués "
                             "par les replays."),
    ("P1 / P2 / P3", "Nombre d'élèves de la section dans la liste d'appels, par priorité."),
]


def pdf_sections(tab: pd.DataFrame, ref: date | None) -> bytes:
    """Même tableau, mêmes couleurs qu'à l'écran (couleurs calculées par core.styles_tableaux)."""
    larg = landscape(A4)[0] - 2.4 * cm
    sty = style_sections(tab)
    E = [Paragraph("Suivi live × engagement - tableau par section", _S["titre"]),
         Paragraph(_t(f"Généré le {datetime.now():%d/%m/%Y %H:%M}" + (f" · données au {ref:%d/%m/%Y}" if ref else "")),
                   _S["sous"]),
         KeepTogether([Paragraph("Comment lire ce tableau", _S["h"]),
                       _encadre([(None, a, b) for a, b in EXPLICATIONS_SECTIONS], larg)]),
         Spacer(1, 6)]
    t = sty.texte
    larges = {"Rattrapent en replay": 1.6, "Risque interm.": 1.35, "P2 Prioritaire": 1.75, "Élèves évalués": 1.3}
    reste = larg / cm - 6.5 - sum(larges.values())
    autres = [c for c in t.columns[2:] if c not in larges]
    largeurs = [1.9, 4.6] + [larges.get(c, reste / len(autres)) for c in t.columns[2:]]
    E.append(_tableau(t, largeurs, sty.fonds, gras_lignes=tuple(sorted(sty.gras)),
                      entete_couleurs=dict(enumerate(sty.entetes)), encres=sty.encres, centre_a_partir_de=2))
    buf = io.BytesIO()
    _doc(buf, "Tableau par section").build(E, onFirstPage=_pied("Tableau par section"),
                                           onLaterPages=_pied("Tableau par section"))
    return buf.getvalue()
