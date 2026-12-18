"""Exports Plateforme × Live : rapport PDF (graphiques + liste des élèves) et classeur Excel."""

import io
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, Spacer, Table,
                                TableStyle)

from core import config as cfg
from core import graphiques_pl as G
from core import plateforme_live as P
from core.rapport_actions import _S, _clair, _doc, _encadre, _pied, _t, _tableau

TITRE = "Plateforme × Live"


def explications() -> list:
    """Encadré « Comment lire » (PDF et Excel)."""
    lignes = [
        (None, "Statut plateforme", "Colonne « Statut » du fichier engagement de la semaine."),
        (cfg.COULEURS_LIVE[cfg.LIVE_FORT], "Live fort", "Présent à au moins 2/3 des lives de la semaine."),
        (cfg.COULEURS_LIVE[cfg.LIVE_MOYEN], "Live moyen", "Présent entre 1/3 et 2/3 des lives."),
        (cfg.COULEURS_LIVE[cfg.LIVE_FAIBLE], "Live faible", "Au moins 1 live suivi, mais moins d'1/3 des lives."),
        (cfg.COULEURS_LIVE[cfg.LIVE_ZERO], "Aucun live suivi", "Avait au moins 1 séance cette semaine et n'en a suivi "
                                                              "aucune (0 présence). Compte comme absent."),
        (cfg.COULEURS_LIVE[cfg.LIVE_AUCUN], "Pas de live", "Aucune séance cette semaine pour l'élève : ni présent "
                                                          "ni absent, il n'entre pas dans les taux."),
        (None, "Taux de présence", "Présences / séances passées, pour les élèves qui ont eu au moins un live."),
        (None, "% venus au moins une fois", "Part des élèves ayant eu des lives qui ont assisté à au moins un."),
        (None, "Corrélation", "Lien entre score plateforme et présence live, de -1 à 1 : proche de 0 = pas de lien, "
                              "0,3 = faible, 0,5 = moyen, plus = fort."),
    ]
    lignes += [(cfg.COULEURS_PRIO_CROISEE[p], p, d) for p, d in cfg.DEFINITIONS_CROISEES.items()]
    return lignes


def comment_lire_court() -> list:
    """Encadré « Comment lire » du rapport PDF (version courte)."""
    lignes = [
        (cfg.COULEURS_LIVE[cfg.LIVE_FORT], "Live fort", "Présent à au moins 2/3 des lives de la semaine."),
        (cfg.COULEURS_LIVE[cfg.LIVE_MOYEN], "Live moyen", "Présent entre 1/3 et 2/3 des lives."),
        (cfg.COULEURS_LIVE[cfg.LIVE_FAIBLE], "Live faible", "Au moins 1 live suivi, mais moins d'1/3 des lives."),
        (cfg.COULEURS_LIVE[cfg.LIVE_ZERO], "Aucun live suivi", "Au moins 1 séance cette semaine, 0 présence."),
        (cfg.COULEURS_LIVE[cfg.LIVE_AUCUN], "Pas de live", "Aucune séance cette semaine : ni présent ni absent."),
        (None, "Live semaine", "Présences / séances de la semaine (même couleur que la présence live)."),
    ]
    return lignes + [(cfg.COULEURS_PRIO_CROISEE[p], p, d) for p, d in cfg.DEFINITIONS_CROISEES.items()]


def _figures_page1(f1, f2, larg, haut, note):
    """Les deux graphiques côte à côte si c'est plus lisible, sinon l'un sous l'autre (la note sous la matrice)."""
    from PIL import Image as PI

    def png(fig):
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        buf.seek(0)
        w, h = PI.open(buf).size
        buf.seek(0)
        return buf, w, h

    imgs = [png(f) for f in (f1, f2) if f is not None]
    if not imgs:
        return [Paragraph("Pas assez de données pour les graphiques.", _S["p"])]
    plafond = 72 / 170 * 1.15
    h_note = 0.7 * cm if f2 is not None else 0
    ecart = 0.6 * cm
    if len(imgs) == 1:
        b, w, h = imgs[0]
        r = min(larg / w, (haut - h_note) / h, plafond)
        out = [Image(b, width=w * r, height=h * r)]
        return out + ([Paragraph(note, _S["sous"])] if f2 is not None else [])
    (b1, w1, h1), (b2, w2, h2) = imgs
    r_cote = min((larg - ecart) / (w1 + w2), (haut - h_note) / max(h1, h2), plafond)
    r_pile = min(larg / max(w1, w2), (haut - h_note - ecart) / (h1 + h2), plafond)
    if r_cote >= 0.9 * r_pile:
        i1 = Image(b1, width=w1 * r_cote, height=h1 * r_cote)
        i2 = Image(b2, width=w2 * r_cote, height=h2 * r_cote)
        t = Table([[i1, [i2, Paragraph(note, _S["sous"])]]],
                  colWidths=[w1 * r_cote + ecart / 2, larg - w1 * r_cote - ecart / 2])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        return [t]
    return [Image(b1, width=w1 * r_pile, height=h1 * r_pile), Spacer(1, ecart),
            Image(b2, width=w2 * r_pile, height=h2 * r_pile), Paragraph(note, _S["sous"])]


def generer_pdf(pl, mesure_p: str, mesure_l: str, lun=None, niveau: str | None = None) -> bytes:
    """Page 1 : répartition des statuts par semaine + matrice. Puis l'annexe : les élèves de chaque case.

    `mesure_p` et `mesure_l` sont gardés pour la compatibilité (le rapport simplifié ne les utilise plus).
    """
    lun = lun or pl.semaines[-1]
    page = landscape(A4)
    larg, haut = page[0] - 2.4 * cm, page[1] - 2.4 * cm - 2.6 * cm
    portee = niveau or "tous niveaux"
    E = [Paragraph(f"Suivi des élèves - {TITRE}", _S["titre"]),
         Paragraph(_t(f"Généré le {datetime.now():%d/%m/%Y %H:%M} · semaine du {pl.libelles[lun]} · {portee}"),
                   _S["sous"])]
    mat = P.matrice(pl, lun, niveau)
    f_rep = G.repartition_semaines(pl, niveau)
    f_mat = G.matrice(mat, f"Statut plateforme × présence live · semaine du {pl.libelles[lun]}"
                      + (f" · {niveau}" if niveau else ""))
    E += _figures_page1(f_rep, f_mat, larg, haut,
                        _t("Le détail des élèves de chaque case est en annexe, case par case."))

    liste = P.liste_eleves(pl, lun)
    premiere = True
    for statut, niv, n in P.cases(mat):
        df = P.eleves_case(pl, lun, statut, niv, niveau, liste=liste)
        if premiere:
            E += [PageBreak(), Paragraph(_t(f"Annexe - élèves de chaque case · semaine du {pl.libelles[lun]}"),
                                         _S["titre"]),
                  Paragraph("Cases dans l'ordre des priorités. Triés par priorité, puis présence live la plus basse, "
                            "puis nom.", _S["sous"])]
            premiere = False
        E += _bloc_case(df, statut, niv, larg)
    E += [CondPageBreak(6 * cm), Spacer(1, 8),
          KeepTogether([Paragraph("Comment lire", _S["h"]), _encadre(comment_lire_court(), larg)])]
    buf = io.BytesIO()
    _doc(buf, TITRE).build(E, onFirstPage=_pied(TITRE), onLaterPages=_pied(TITRE))
    return buf.getvalue()


def _titre_case(statut: str, niv: str, n: int) -> str:
    return f"{P.libelle_case(statut, niv)} : {n} élève{'s' if n > 1 else ''}"


def _ligne_profil(statut: str, niv: str) -> str:
    prof, _, action = P.profil_case(statut, niv)
    return f"Profil : {prof} · Action : {action}"


def _bloc_case(df: pd.DataFrame, statut: str, niv: str, larg) -> list:
    """Titre, profil/action et tableau d'une case ; la case commence sur la page en cours s'il reste de la place."""
    return [CondPageBreak(3.8 * cm), Spacer(1, 6),
            Paragraph(_t(_titre_case(statut, niv, len(df))), _S["h"]),
            Paragraph(_t(_ligne_profil(statut, niv)), _S["sous"]),
            _tableau_case(df, larg)]


def _txt_nombre(v) -> str:
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else (v if isinstance(v, str) else f"{v:.0f}")


def _txt_date(v) -> str:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return ""
    return v.strftime("%d/%m/%Y") if hasattr(v, "strftime") else str(v)


def _tableau_case(df: pd.DataFrame, larg):
    """Tableau d'une case (sans « Profil ») : fond de Priorité et de « Live semaine » comme à l'écran."""
    tab = df.drop(columns=["Profil"], errors="ignore").copy()
    for c in ("Score", "Replays"):
        tab[c] = tab[c].map(_txt_nombre)
    tab["Dernière séance"] = tab["Dernière séance"].map(_txt_date)
    fixes = [1.4, 4.2, 2.3, 2.6, 3.8, 1.2, 1.8, 1.4, 2.2]
    largeurs = fixes + [larg / cm - sum(fixes)]
    j_prio, j_live = list(tab.columns).index("Priorité"), list(tab.columns).index("Live semaine")
    fonds, encres = {}, {}
    for i, (p, lv) in enumerate(zip(tab["Priorité"], tab["Live semaine"])):
        if p in cfg.FONDS_PRIO_CROISEE:
            fonds[(i, j_prio)] = cfg.FONDS_PRIO_CROISEE[p]
        fonds[(i, j_live)] = _couleur_live(lv)
        if _encre_live(lv):
            encres[(i, j_live)] = _encre_live(lv)
    return _tableau(tab, largeurs, fonds, encres=encres)


def pdf_case(df: pd.DataFrame, pl, lun, titre: str) -> bytes:
    """Une seule case (la liste affichée, après recherche et filtre) en PDF, mêmes couleurs qu'à l'écran."""
    larg = landscape(A4)[0] - 2.4 * cm
    E = [Paragraph(_t(f"{TITRE} - {titre}"), _S["titre"]),
         Paragraph(_t(f"Généré le {datetime.now():%d/%m/%Y %H:%M} · semaine du {pl.libelles[lun]} · "
                      f"{len(df)} élève{'s' if len(df) > 1 else ''}"), _S["sous"])]
    if not df.empty:
        E.append(_tableau_case(df, larg))
    E += [CondPageBreak(6 * cm), Spacer(1, 8),
          KeepTogether([Paragraph("Comment lire", _S["h"]), _encadre(comment_lire_court(), larg)])]
    buf = io.BytesIO()
    _doc(buf, TITRE).build(E, onFirstPage=_pied(TITRE), onLaterPages=_pied(TITRE))
    return buf.getvalue()


def _liste_pdf(t: pd.DataFrame, pl, lun, larg):
    sem = [pl.libelles[s] for s in pl.semaines if s <= lun][-4:]   # 4 dernières semaines au plus
    tab = pd.DataFrame({
        "Prio.": t["Priorité"], "Élève": t["Élève"], "Section": t["Niveau"].astype(str) + " " + t["Section"].astype(str),
        "Statut": t["Statut plateforme"], "Score": t[f"Score {pl.libelles[lun]}"].map(lambda v: "" if pd.isna(v) else f"{v:.0f}"),
        **{f"Live {s[:5]}": t[f"Live {s}"] for s in sem},
        "Tendance": t["Tendance live"], "Profil": t["Profil"], "Action suggérée": t["Action suggérée"],
    })
    fixes = [1.1, 3.6, 4.0, 2.1, 1.2] + [1.6] * len(sem) + [1.7, 3.6]
    largeurs = fixes + [larg / cm - sum(fixes)]
    fonds, encres = {}, {}
    for i, (p, st) in enumerate(zip(t["Priorité"], t["Statut plateforme"])):
        fonds[(i, 0)] = cfg.FONDS_PRIO_CROISEE.get(p, "#ffffff")
        if st in cfg.COULEUR_STATUT:
            fonds[(i, 3)] = _clair(cfg.COULEUR_STATUT[st])
        for j, s in enumerate(sem):
            v = t.iloc[i][f"Live {s}"]
            fonds[(i, 5 + j)] = _couleur_live(v)
            if _encre_live(v):
                encres[(i, 5 + j)] = _encre_live(v)
    return _tableau(tab, largeurs, fonds, encres=encres, centre_a_partir_de=None)


def _couleur_live(txt) -> str:
    """Même code couleur que l'écran : fort (foncé) / moyen / faible (clair) / 0 live (brun) / pas de live (gris)."""
    niv = P.niveau_txt(txt)
    return COULEURS_CASE_LIVE[niv] if niv else "#F2F2F0"


def _encre_live(txt) -> str | None:
    """Texte blanc sur les cases « 0/x » (aucun live suivi, fond foncé) ; None sinon."""
    return "#FFFFFF" if P.niveau_txt(txt) == cfg.LIVE_ZERO else None


COULEURS_CASE_LIVE = {cfg.LIVE_FORT: "#F3C9AE", cfg.LIVE_MOYEN: "#F9DDC8", cfg.LIVE_FAIBLE: "#FDF0E7",
                      cfg.LIVE_ZERO: cfg.COULEURS_LIVE[cfg.LIVE_ZERO]}


# --- Excel -------------------------------------------------------------------------------------------

_FIN = Side(style="thin", color="D5DAE1")
_BORD = Border(left=_FIN, right=_FIN, top=_FIN, bottom=_FIN)


def _ent(ws, ligne, valeurs, largeurs=None, couleur="1F3A5F"):
    for j, v in enumerate(valeurs, start=1):
        c = ws.cell(row=ligne, column=j, value=v)
        c.font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", start_color=couleur, end_color=couleur)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _BORD
        if largeurs:
            ws.column_dimensions[get_column_letter(j)].width = largeurs[j - 1] if j <= len(largeurs) else largeurs[-1]
    ws.row_dimensions[ligne].height = 30


def _cell(ws, i, j, v, fmt=None, fond=None, gras=False, encre=None):
    if v is not None and not isinstance(v, str) and pd.isna(v):
        v = None
    c = ws.cell(row=i, column=j, value=v)
    c.font = Font(name="Arial", size=10, bold=gras, color=encre.lstrip("#") if encre else None)
    c.border = _BORD
    if fmt:
        c.number_format = fmt
    if fond:
        f = fond.lstrip("#")
        c.fill = PatternFill("solid", start_color=f, end_color=f)
    return c


LARG_CASE = {"Case": 26, "Priorité": 9, "Élève": 26, "Identifiant": 13, "Niveau": 12, "Section": 24, "Score": 8,
             "Live semaine": 12, "Replays": 9, "Dernière séance": 14, "Profil": 28, "Action suggérée": 44}


def _sans_telephone(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop(columns=[c for c in df.columns if "phone" in str(c).lower() or "léphone" in str(c).lower()])


def _lignes_case(ws, df: pd.DataFrame, ligne_entete: int):
    """En-tête + lignes d'élèves (couleurs de Priorité et de « Live semaine »), filtre automatique, en-tête figé."""
    cols = list(df.columns)
    _ent(ws, ligne_entete, cols, [LARG_CASE.get(c, 12) for c in cols])
    for i, r in enumerate(df.itertuples(index=False), start=ligne_entete + 1):
        for j, (c, v) in enumerate(zip(cols, r), start=1):
            fond, encre = None, None
            if c == "Priorité":
                fond = cfg.FONDS_PRIO_CROISEE.get(v)
            elif c == "Live semaine":
                fond, encre = _couleur_live(v), _encre_live(v)
            if c == "Dernière séance" and hasattr(v, "strftime") and not pd.isna(v):
                v = v.to_pydatetime() if hasattr(v, "to_pydatetime") else v
            _cell(ws, i, j, v, "0" if c in ("Score", "Replays") else ("dd/mm/yyyy" if c == "Dernière séance" else None),
                  fond, gras=(c == "Priorité"), encre=encre)
    fin = ligne_entete + max(len(df), 1)
    ws.auto_filter.ref = f"A{ligne_entete}:{get_column_letter(len(cols))}{fin}"
    ws.freeze_panes = f"A{ligne_entete + 1}"


def excel_case(df: pd.DataFrame, titre: str) -> bytes:
    """Une seule case (la liste affichée) en Excel : sans téléphone, filtre automatique, en-tête figé."""
    df = _sans_telephone(df)
    wb = Workbook()
    ws = wb.active
    ws.title = "Élèves"
    ws.sheet_view.showGridLines = False
    ws["A1"] = f"{TITRE} - {titre}"
    ws["A1"].font = Font(name="Arial", bold=True, size=13, color="1F3A5F")
    ws["A2"] = f"{len(df)} élève(s). Filtrez avec les flèches des en-têtes."
    ws["A2"].font = Font(name="Arial", size=9, color="5B6573")
    _lignes_case(ws, df, 4)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def detail_par_case(pl, lun, niveau: str | None = None) -> pd.DataFrame:
    """Toutes les cases de la semaine dans l'ordre ORDRE_CASES, avec une colonne « Case » en premier."""
    mat = P.matrice(pl, lun, niveau)
    liste = P.liste_eleves(pl, lun)
    blocs = []
    for statut, niv, _ in P.cases(mat):
        d = P.eleves_case(pl, lun, statut, niv, niveau, liste=liste)
        d.insert(0, "Case", P.libelle_case(statut, niv))
        blocs.append(d)
    return pd.concat(blocs, ignore_index=True) if blocs else pd.DataFrame(columns=["Case"] + P.COLONNES_CASE)


def generer_excel(pl, mesure_p: str, mesure_l: str, lun=None) -> bytes:
    lun = lun or pl.semaines[-1]
    wb = Workbook()
    ws = wb.active
    ws.title = "Élèves"
    ws.sheet_view.showGridLines = False
    t = P.liste_eleves(pl, lun)
    ws["A1"] = f"{TITRE} - élèves de la semaine du {pl.libelles[lun]} ({len(t)})"
    ws["A1"].font = Font(name="Arial", bold=True, size=13, color="1F3A5F")
    ws["A2"] = "Triés par priorité. Filtrez avec les flèches des en-têtes (statut, profil, section…)."
    ws["A2"].font = Font(name="Arial", size=9, color="5B6573")
    cols = list(t.columns)
    larg = {"Priorité": 9, "Élève": 26, "Niveau": 11, "Section": 26, "Statut plateforme": 14, "Présence live": 12,
            "Profil": 28, "Action suggérée": 44, "Taux live": 9, "Tendance live": 12, "Replays": 9,
            "Dernière séance (live ou replay)": 16, "Identifiant": 13}
    _ent(ws, 4, cols, [larg.get(c, 12) for c in cols])
    for i, r in enumerate(t.itertuples(index=False), start=5):
        for j, (c, v) in enumerate(zip(cols, r), start=1):
            fond, encre = None, None
            if c == "Priorité":
                fond = cfg.FONDS_PRIO_CROISEE.get(v)
            elif c == "Statut plateforme" and v in cfg.COULEUR_STATUT:
                fond = _clair(cfg.COULEUR_STATUT[v])
            elif c == "Présence live" and v in cfg.COULEURS_LIVE:
                fond = _clair(cfg.COULEURS_LIVE[v], 0.55)
            elif c.startswith("Live ") and c != "Live total":
                fond, encre = _couleur_live(v), _encre_live(v)
            _cell(ws, i, j, v, "0%" if c == "Taux live" else None, fond, gras=(c == "Priorité"), encre=encre)
    fin = 4 + max(len(t), 1)
    ws.auto_filter.ref = f"A4:{get_column_letter(len(cols))}{fin}"
    ws.freeze_panes = "C5"

    # Matrices : ensemble puis chaque niveau, semaine choisie
    wm = wb.create_sheet("Matrice")
    wm.sheet_view.showGridLines = False
    wm["A1"] = f"Statut plateforme × présence live · semaine du {pl.libelles[lun]}"
    wm["A1"].font = Font(name="Arial", bold=True, size=13, color="1F3A5F")
    ligne = 3
    for n in [None] + P.niveaux(pl):
        m = P.matrice(pl, lun, n)
        wm.cell(row=ligne, column=1, value=n or "Tous niveaux").font = Font(name="Arial", bold=True, size=11,
                                                                            color="1F3A5F")
        ligne += 1
        _ent(wm, ligne, ["Statut"] + [P.nom_niveau_live(c) for c in m.columns]
             + ["Total"], [18, 14])
        for k, (st, r) in enumerate(m.reindex(G.STATUTS_HAUT_BAS).iterrows(), start=1):
            _cell(wm, ligne + k, 1, st, fond=_clair(cfg.COULEUR_STATUT[st]), gras=True)
            tot = int(r.sum())
            for j, c in enumerate(m.columns, start=2):
                part = r[c] / tot if tot else 0
                fond = G._melange(cfg.COULEURS_LIVE[cfg.LIVE_FORT], 1 - 0.6 * part) if c in cfg.NIVEAUX_AVEC_LIVE else None
                cell = _cell(wm, ligne + k, j, int(r[c]), fond=fond)
                cell.alignment = Alignment(horizontal="center")
            _cell(wm, ligne + k, len(m.columns) + 2, tot, gras=True)
        ligne += 6

    # Détail par case : les élèves derrière chaque chiffre de la matrice (tous niveaux)
    wd = wb.create_sheet("Détail par case")
    wd.sheet_view.showGridLines = False
    d = _sans_telephone(detail_par_case(pl, lun))
    wd["A1"] = f"Élèves de chaque case de la matrice · semaine du {pl.libelles[lun]} ({len(d)})"
    wd["A1"].font = Font(name="Arial", bold=True, size=13, color="1F3A5F")
    wd["A2"] = "Cases dans l'ordre des priorités. Filtrez avec la flèche de la colonne « Case »."
    wd["A2"].font = Font(name="Arial", size=9, color="5B6573")
    _lignes_case(wd, d, 4)
    wd.freeze_panes = "C5"

    # Tableaux semaine par semaine
    for vue, nom in (("sections", "Par section"), ("niveaux", "Par niveau")):
        w = wb.create_sheet(nom)
        w.sheet_view.showGridLines = False
        tab = P.tableau_semaines(pl, vue, mesure_p, mesure_l)
        w["A1"] = f"{nom} : plateforme ({mesure_p}) et live ({mesure_l}), semaine par semaine"
        w["A1"].font = Font(name="Arial", bold=True, size=12, color="1F3A5F")
        semaines = list(dict.fromkeys(c[0] for c in tab.columns))
        for j, s in enumerate(semaines):
            w.cell(row=3, column=2 + 2 * j, value=s).font = Font(name="Arial", bold=True, color="1F3A5F")
        _ent(w, 4, [tab.index.name] + [c[1] for c in tab.columns], [34, 12])
        for col in range(2, len(tab.columns) + 2):
            sous = tab.columns[col - 2][1]
            w.cell(row=4, column=col).fill = PatternFill("solid", start_color=(
                cfg.COULEUR_PLATEFORME if sous == "Plateforme" else cfg.COULEUR_LIVE if sous == "Live" else "#1F3A5F"
            ).lstrip("#"), end_color="000000")
        est_score = mesure_p.startswith("Score")
        for i, (g, r) in enumerate(tab.iterrows(), start=5):
            _cell(w, i, 1, g, gras=g == "TOTAL")
            for j, ((s, sous), v) in enumerate(r.items(), start=2):
                if sous == "Plateforme" and est_score:
                    _cell(w, i, j, None if pd.isna(v) else round(v * 100, 1), "0", gras=g == "TOTAL")
                elif sous.startswith("Écart"):
                    c = _cell(w, i, j, v, "+0;-0;0", gras=g == "TOTAL")
                    if pd.notna(v) and abs(v) >= 25:
                        c.font = Font(name="Arial", size=10, bold=True, color="A61B1B")
                else:
                    _cell(w, i, j, v, "0%", gras=g == "TOTAL")
        w.freeze_panes = "B5"

    wi = wb.create_sheet("Indicateurs")
    c = pl.comptes.copy()
    c.insert(0, "Semaine", c["lundi"].map(pl.libelles))
    c = c.drop(columns="lundi")
    _ent(wi, 1, list(c.columns), [12, 12, 28, 10])
    for i, r in enumerate(c.itertuples(index=False), start=2):
        for j, (col, v) in enumerate(zip(c.columns, r), start=1):
            _cell(wi, i, j, v, "0.0%" if col.startswith(("pct_", "taux", "pct")) else
                  ("0.00" if col == "correlation" else ("0.0" if col in ("score_moyen", "temps_moyen") else None)))
    wi.auto_filter.ref = f"A1:{get_column_letter(len(c.columns))}{len(c) + 1}"
    wi.freeze_panes = "D2"

    wl = wb.create_sheet("Comment lire")
    wl.column_dimensions["A"].width, wl.column_dimensions["B"].width = 28, 110
    for i, (coul, a, b) in enumerate(explications(), start=1):
        _cell(wl, i, 1, a, fond=coul, gras=True)
        _cell(wl, i, 2, b).alignment = Alignment(wrap_text=True, vertical="top")

    wf = wb.create_sheet("Contrôles")
    f = pl.fichiers.copy()
    for col in f.columns:
        f[col] = f[col].astype(str).replace({"None": "", "NaT": ""})
    _ent(wf, 1, list(f.columns), [24, 36, 14, 36, 14, 26])
    for i, r in enumerate(f.itertuples(index=False), start=2):
        for j, v in enumerate(r, start=1):
            _cell(wf, i, j, v)
    if not pl.anomalies.empty:
        a = pl.anomalies
        d = len(f) + 4
        wf.cell(row=d - 1, column=1, value="Points à vérifier dans les fichiers").font = Font(name="Arial", bold=True)
        _ent(wf, d, list(a.columns))
        for i, r in enumerate(a.itertuples(index=False), start=d + 1):
            for j, v in enumerate(r, start=1):
                _cell(wf, i, j, v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf_liste(t: pd.DataFrame, pl, lun, titre_filtre: str = "") -> bytes:
    """La liste affichée (avec ses filtres) en PDF, mêmes couleurs qu'à l'écran."""
    larg = landscape(A4)[0] - 2.4 * cm
    defs = [(cfg.COULEURS_PRIO_CROISEE[p], p, d) for p, d in cfg.DEFINITIONS_CROISEES.items()]
    defs.append((None, "Cases Live", "Présences / séances de chaque semaine : foncé = au moins 2/3, moyen = 1/3 à "
                                     "2/3, clair = au moins 1 live mais moins d'1/3, brun (texte blanc) = 0 live "
                                     "suivi, gris = pas de live."))
    E = [Paragraph(f"{TITRE} - liste des élèves", _S["titre"]),
         Paragraph(_t(f"Généré le {datetime.now():%d/%m/%Y %H:%M} · semaine du {pl.libelles[lun]} · {len(t)} élève(s)"
                      + (f" · {titre_filtre}" if titre_filtre else "")), _S["sous"]),
         KeepTogether([Paragraph("Comment lire cette liste", _S["h"]), _encadre(defs, larg)]), Spacer(1, 6)]
    if not t.empty:
        E.append(_liste_pdf(t, pl, lun, larg))
    buf = io.BytesIO()
    _doc(buf, TITRE).build(E, onFirstPage=_pied(TITRE), onLaterPages=_pied(TITRE))
    return buf.getvalue()
