"""Couleurs du « Tableau par section », calculées UNE fois et utilisées à l'écran (HTML) et dans le PDF.

Ainsi le tableau téléchargé en PDF a exactement les mêmes couleurs que le tableau affiché.
"""

from dataclasses import dataclass, field
from html import escape

import pandas as pd

from core import config as cfg

C = cfg.COULEURS_TABLEAU

# Groupe de couleur de chaque colonne du tableau par section
GROUPES = {
    "Engagés": "engages",
    "À surveiller": "surveiller", "Surv. +": "surveiller", "Surv. −": "surveiller",
    "À risque": "risque", "% à risque": "risque", "Risque +": "risque", "Risque interm.": "risque",
    "Risque −": "risque",
    "Rattrapent en replay": "replay",
    "P1 Urgent": "p1", "P2 Prioritaire": "p2", "P3 À suivre": "p3",
}


def melange(hexa: str, blanc: float) -> str:
    """Mélange une couleur avec du blanc (blanc = 0 : couleur pure, 1 : blanc)."""
    h = hexa.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (round(c + (255 - c) * blanc) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


@dataclass
class TableauStyle:
    texte: pd.DataFrame                              # valeurs déjà mises en forme (texte)
    entetes: list = field(default_factory=list)      # couleur de fond de chaque en-tête
    fonds: dict = field(default_factory=dict)        # (ligne, colonne) -> couleur de fond
    encres: dict = field(default_factory=dict)       # (ligne, colonne) -> couleur du texte
    gras: set = field(default_factory=set)           # lignes en gras (TOTAL)


def style_sections(tab: pd.DataFrame) -> TableauStyle:
    cols = list(tab.columns)
    est_total = (tab["Niveau"] == "TOTAL").values
    texte = tab.copy().astype(object)
    for c in cols[2:]:
        if c == "% à risque":
            texte[c] = [("" if pd.isna(v) else f"{v * 100:.0f} %") for v in tab[c]]
        else:
            texte[c] = ["" if pd.isna(v) else f"{v:.0f}" for v in tab[c]]

    s = TableauStyle(texte=texte, gras={i for i, t in enumerate(est_total) if t})
    s.entetes = [C[GROUPES[c]] if c in GROUPES else C["entete"] for c in cols]

    for i in range(len(tab)):
        fond_ligne = C["total"] if est_total[i] else (C["ligne_paire"] if i % 2 else "#FFFFFF")
        for j, c in enumerate(cols):
            s.fonds[(i, j)] = fond_ligne

    for j, c in enumerate(cols):
        if c not in GROUPES:
            continue
        coul = C[GROUPES[c]]
        if c == "% à risque":
            for i, v in enumerate(tab[c]):
                if pd.notna(v):
                    ko = v >= cfg.OBJECTIF_RISQUE_MAX
                    s.fonds[(i, j)] = C["objectif_ko"] if ko else C["objectif_ok"]
                    s.encres[(i, j)] = "#8A1C1C" if ko else "#1E6B34"
            continue
        corps = tab.loc[~est_total, c]
        maxi = corps.max() if len(corps) and pd.notna(corps.max()) else 0
        for i, v in enumerate(tab[c]):
            if est_total[i] or pd.isna(v) or v <= 0 or maxi <= 0:
                continue
            # 0 -> très clair ; maximum de la colonne -> teinte moyenne (texte toujours lisible)
            s.fonds[(i, j)] = melange(coul, 0.90 - 0.45 * (v / maxi))
    return s


def html(s: TableauStyle) -> str:
    """Tableau HTML avec les mêmes couleurs que le PDF (affiché dans Streamlit)."""
    cols = list(s.texte.columns)
    th = "".join(
        f'<th style="background:{s.entetes[j]};color:#fff;padding:7px 8px;font-weight:600;font-size:12.5px;'
        f'text-align:{"left" if j < 2 else "center"};border:1px solid #fff;position:sticky;top:0">{escape(str(c))}</th>'
        for j, c in enumerate(cols))
    lignes = []
    for i, r in enumerate(s.texte.itertuples(index=False)):
        tds = []
        for j, v in enumerate(r):
            fond = s.fonds.get((i, j), "#FFFFFF")
            encre = s.encres.get((i, j), "#1A1A1A")
            poids = "700" if i in s.gras else "400"
            bord = "border-top:2px solid #1F3A5F;" if i in s.gras else ""
            tds.append(f'<td style="background:{fond};color:{encre};font-weight:{poids};padding:6px 8px;'
                       f'font-size:13px;text-align:{"left" if j < 2 else "center"};border:1px solid #e3e6ea;{bord}">'
                       f'{escape("" if v is None else str(v))}</td>')
        lignes.append("<tr>" + "".join(tds) + "</tr>")
    return ('<div style="overflow-x:auto;border:1px solid #d5dae1;border-radius:8px">'
            '<table style="border-collapse:collapse;width:100%;font-family:inherit">'
            f"<thead><tr>{th}</tr></thead><tbody>{''.join(lignes)}</tbody></table></div>")
