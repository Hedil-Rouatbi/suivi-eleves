"""Tests de l'analyse Plateforme × Live (données fictives)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from core import config as cfg
from core import plateforme_live as P
from core.importation import detecter_colonnes
from core.rapport_pl import excel_case, generer_excel, generer_pdf, pdf_case, pdf_liste


def test_niveau_live_seuils_exacts():
    assert P.niveau_live(True, 3, 2) == cfg.LIVE_FORT        # 2/3 exactement -> fort
    assert P.niveau_live(True, 3, 1) == cfg.LIVE_MOYEN       # 1/3 exactement -> moyen
    assert P.niveau_live(True, 7, 2) == cfg.LIVE_FAIBLE      # 2/7 < 1/3
    assert P.niveau_live(True, 4, 1) == cfg.LIVE_FAIBLE      # 1/4 : au moins 1 live, < 1/3
    assert P.niveau_live(True, 3, 0) == cfg.LIVE_ZERO        # séances mais 0 présence : aucun live suivi
    assert P.niveau_live(True, 0, 0) == cfg.LIVE_AUCUN       # aucune séance : pas de live
    assert P.niveau_live(False, np.nan, np.nan) == cfg.LIVE_INCONNU
    assert P.niveau_live(True, 3, np.nan) == cfg.LIVE_INCONNU  # valeur vide : jamais une absence
    assert P.niveau_live(True, np.nan, 0) == cfg.LIVE_INCONNU


def test_niveau_txt_cases_live():
    assert P.niveau_txt("0/3") == cfg.LIVE_ZERO
    assert P.niveau_txt("1/4") == cfg.LIVE_FAIBLE
    assert P.niveau_txt("2/3") == cfg.LIVE_FORT
    assert P.niveau_txt("pas de live") is None and P.niveau_txt("?") is None and P.niveau_txt(np.nan) is None
    assert P.nom_niveau_live(cfg.LIVE_FAIBLE) == "Live faible"
    assert P.nom_niveau_live(cfg.LIVE_ZERO) == "Aucun live suivi"


def test_profil_et_priorites():
    assert P.profil(cfg.RISQUE, cfg.LIVE_ZERO, 0)[1] == "P1"
    assert P.profil(cfg.RISQUE, cfg.LIVE_ZERO, 0)[0] == "Décrochage double"
    assert P.profil(cfg.RISQUE, cfg.LIVE_ZERO, 2)[1] == "P2"          # regarde des replays
    assert P.profil(cfg.RISQUE, cfg.LIVE_ZERO, np.nan)[1] == "P1"     # replays inconnus : pas d'abaissement
    assert P.profil(cfg.RISQUE, cfg.LIVE_FAIBLE)[1] == "P2"
    assert P.profil(cfg.RISQUE, cfg.LIVE_FAIBLE, 2) == cfg.PROFILS_CROISES[(cfg.RISQUE, cfg.LIVE_FAIBLE)]
    assert P.profil(cfg.SURVEILLER, cfg.LIVE_ZERO)[1] == "P2"
    assert P.profil(cfg.SURVEILLER, cfg.LIVE_FAIBLE)[1] == "P3"
    assert P.profil(cfg.ENGAGE, cfg.LIVE_ZERO)[1] == ""
    assert P.profil(cfg.RISQUE, cfg.LIVE_FORT)[0] == "Live oui, plateforme non"
    assert P.profil(cfg.ENGAGE, cfg.LIVE_FAIBLE)[1] == ""
    assert P.profil(cfg.RISQUE, cfg.LIVE_AUCUN) == cfg.PROFIL_SANS_LIVE


def _v(x):
    return "" if x is None else str(x)       # None -> cellule vide


def _semaine(d, eleves):
    """eleves : liste de (id, section, statut, score, séances, présences, replays) ; None = cellule vide."""
    e = pd.DataFrame({"Student ID": [x[0] for x in eleves], "Élève": [f"Fictif {x[0]}" for x in eleves],
                      "Section": [x[1] for x in eleves], "Score": [str(x[3]) for x in eleves],
                      "Statut": [x[2] for x in eleves]})
    lv = pd.DataFrame({"Student ID": [x[0] for x in eleves], "Élève": [f"Fictif {x[0]}" for x in eleves],
                       "Section": [x[1] for x in eleves], "Séances passées": [_v(x[4]) for x in eleves],
                       "Présences": [_v(x[5]) for x in eleves],
                       "Absences": [_v(None if None in (x[4], x[5]) else x[4] - x[5]) for x in eleves],
                       "Vues replay": [_v(x[6]) for x in eleves]})
    fe = {"nom": f"fiches-eleves-{d}.csv", "df": e, "mapping": detecter_colonnes(e, cfg.CHAMPS_ENGAGEMENT),
          "date": date.fromisoformat(d)}
    fl = {"nom": f"eleves-seances-live-{d}.csv", "df": lv, "mapping": detecter_colonnes(lv, cfg.CHAMPS_LIVES),
          "date": date.fromisoformat(d)}
    return fe, fl


S1 = [("A1", "BAC Techniques", "À risque", 10, 3, 0, 0), ("A2", "BAC Techniques", "À risque", 20, 3, 3, 0),
      ("A3", "BAC Techniques", "Engagé", 80, 3, 3, 0), ("A4", "3ème Mathématiques", "À surveiller", 40, 0, 0, 0),
      ("A5", "3ème Mathématiques", "À risque", 5, 4, 0, 2)]
S2 = [("A1", "BAC Techniques", "À risque", 8, 3, 0, 0), ("A2", "BAC Techniques", "À surveiller", 35, 3, 1, 0),
      ("A3", "BAC Techniques", "Engagé", 85, 2, 2, 0), ("A4", "3ème Mathématiques", "À surveiller", 45, 2, 2, 0),
      ("A5", "3ème Mathématiques", "À risque", 6, 4, 0, 0)]


@pytest.fixture
def pl():
    e1, l1 = _semaine("2026-12-07", S1)
    e2, l2 = _semaine("2026-12-14", S2)
    paires, ctrl = P.apparier([e1, e2], [l2, l1])
    return P.analyser_semaines(paires, controle=ctrl)


def test_apparier_par_semaine():
    e1, l1 = _semaine("2026-12-07", S1)
    e2, _ = _semaine("2026-12-14", S2)
    paires, ctrl = P.apparier([e1, e2], [l1])
    assert len(paires) == 1
    etats = list(ctrl["État"])
    assert etats[0].startswith("Apparié") and etats[1] == "Fichier live manquant"


def test_periode_dans_nom():
    assert P.periode_dans_nom("fiches-eleves-7-14.xlsx") == (7, 14)
    assert P.periode_dans_nom("fiches-eleves-30-06.xlsx") == (30, 6)
    assert P.periode_dans_nom("eleves-seances-live-30-6.xlsx") == (30, 6)
    assert P.periode_dans_nom("export 23 au 30.xlsx") == (23, 30)
    assert P.periode_dans_nom("fiches.xlsx") is None


def test_apparier_par_periode_dans_le_nom():
    def f(nom, d):
        return {"nom": nom, "df": pd.DataFrame({"x": [1]}), "mapping": {}, "date": date.fromisoformat(d)}

    eng = [f("fiches-eleves-7-14.xlsx", "2026-12-13"), f("fiches-eleves-30-06.xlsx", "2026-12-06")]
    live = [f("eleves-seances-live-30-6.xlsx", "2026-12-14"), f("eleves-seances-live-7-14.xlsx", "2026-12-14")]
    paires, ctrl = P.apparier(eng, live)
    assert len(paires) == 2
    assert [p["lundi"] for p in paires] == [date(2026, 11, 30), date(2026, 12, 7)]
    assert [p["live"]["nom"] for p in paires] == ["eleves-seances-live-30-6.xlsx", "eleves-seances-live-7-14.xlsx"]
    assert all(e.startswith("Apparié") for e in ctrl["État"])
    assert not ctrl.attrs["ignores"]
    # les deux fichiers live (même contenu fictif) sont signalés
    assert len(P.fichiers_live_identiques(paires)) == 1


def test_semble_cumule(pl):
    assert not P.semble_cumule(pl)                 # 5 élèves seulement
    s1 = [(f"C{i}", "BAC Techniques", "Engagé", 70, 3, 2, 0) for i in range(12)]
    s2 = [(f"C{i}", "BAC Techniques", "Engagé", 70, 6, 4, 0) for i in range(12)]   # cumul : 3 -> 6
    e1, l1 = _semaine("2026-12-07", s1)
    e2, l2 = _semaine("2026-12-14", s2)
    paires, ctrl = P.apparier([e1, e2], [l1, l2])
    assert P.semble_cumule(P.analyser_semaines(paires, controle=ctrl))


def test_indicateurs_semaine_1(pl):
    t = P.total(pl).iloc[0]
    assert t["evalues"] == 5
    # « Pas de live » (A4, 0 séance) exclu des taux : séances 3+3+3+4 = 13, présences 0+3+3+0 = 6
    assert t["seances"] == 13 and t["presences"] == 6
    assert t["taux_presence"] == pytest.approx(6 / 13)
    assert t["pct_venus"] == pytest.approx(2 / 4)
    assert t[f"live_{cfg.LIVE_AUCUN}"] == 1
    assert t["n_double"] == 2                     # A1 et A5 : à risque + aucun live suivi (0/3, 0/4)
    assert t["n_zero"] == 2
    m = P.matrice(pl, pl.semaines[0])
    assert m.values.sum() == 5
    assert list(m.columns) == cfg.NIVEAUX_LIVE      # 5 colonnes (pas de « Live introuvable » ici)
    assert m.at[cfg.RISQUE, cfg.LIVE_ZERO] == 2 and m.at[cfg.RISQUE, cfg.LIVE_FAIBLE] == 0
    assert m.at[cfg.RISQUE, cfg.LIVE_FORT] == 1


def test_faible_seulement_avec_au_moins_un_live():
    """« Live faible » ne contient que des élèves venus au moins une fois ; vide = live introuvable."""
    s = [("B1", "BAC Techniques", "À risque", 10, 4, 1, 0),        # 1/4 -> faible
         ("B2", "BAC Techniques", "À risque", 10, 4, 0, 0),        # 0/4 -> aucun live suivi
         ("B3", "BAC Techniques", "À surveiller", 40, 3, 0, 1),    # 0/3 -> aucun live suivi
         ("B4", "BAC Techniques", "Engagé", 80, 3, None, 0),       # présences vides -> introuvable
         ("B5", "BAC Techniques", "Engagé", 80, 0, 0, 0)]          # 0 séance -> pas de live
    e, lv = _semaine("2026-12-14", s)
    paires, ctrl = P.apparier([e], [lv])
    pl1 = P.analyser_semaines(paires, controle=ctrl)
    el = pl1.eleves.set_index("id")
    assert el.at["B1", "niveau_live"] == cfg.LIVE_FAIBLE and el.at["B1", "presences"] > 0
    assert el.at["B2", "niveau_live"] == cfg.LIVE_ZERO and el.at["B3", "niveau_live"] == cfg.LIVE_ZERO
    assert el.at["B4", "niveau_live"] == cfg.LIVE_INCONNU
    assert el.at["B5", "niveau_live"] == cfg.LIVE_AUCUN
    assert (pl1.eleves.loc[pl1.eleves["niveau_live"] == cfg.LIVE_FAIBLE, "presences"] > 0).all()
    t = P.total(pl1).iloc[0]
    assert t["n_double"] == 1 and t["n_zero"] == 2
    assert t["avec_live"] == 3 and t["pct_venus"] == pytest.approx(1 / 3)
    m = P.matrice(pl1, pl1.semaines[0])
    assert m.values.sum() == t["evalues"] == 5
    assert m.at[cfg.SURVEILLER, cfg.LIVE_ZERO] == 1 and m.at[cfg.ENGAGE, cfg.LIVE_INCONNU] == 1


def test_liste_eleves_historique(pl):
    t = P.liste_eleves(pl)
    a1 = t[t["Identifiant"] == "A1"].iloc[0]
    assert a1["Priorité"] == "P1" and a1["Live 07/12/2026"] == "0/3" and a1["Live total"] == "0/6"
    a4 = t[t["Identifiant"] == "A4"].iloc[0]
    assert a4["Live 07/12/2026"] == "pas de live" and a4["Tendance live"] == "—"
    a2 = t[t["Identifiant"] == "A2"].iloc[0]
    assert a2["Tendance live"] == "En baisse"      # 3/3 -> 1/3
    assert list(t["Priorité"])[:2] == ["P1", "P1"]  # tri par priorité
    # semaine 1 : A5 regarde des replays -> P2 au lieu de P1
    t1 = P.liste_eleves(pl, pl.semaines[0])
    assert t1[t1["Identifiant"] == "A5"].iloc[0]["Priorité"] == "P2"


def test_tableau_et_exports(pl):
    tab = P.tableau_semaines(pl, "sections", "Score moyen /100", "Taux de présence (présences / séances)")
    assert "TOTAL" in tab.index and tab.shape[1] == 5
    assert generer_pdf(pl, "% engagés", "% venus au moins une fois")[:4] == b"%PDF"
    assert generer_excel(pl, "Score moyen /100", "% venus au moins une fois")[:2] == b"PK"
    assert pdf_liste(P.liste_eleves(pl), pl, pl.semaines[-1], "test")[:4] == b"%PDF"


@pytest.mark.parametrize("niveau", [None, "BAC", "3ème"])
def test_eleves_case_egal_matrice(pl, niveau):
    for lun in pl.semaines:
        m = P.matrice(pl, lun, niveau)
        for statut in m.index:
            for niv in m.columns:
                d = P.eleves_case(pl, lun, statut, niv, niveau)
                assert len(d) == m.at[statut, niv], (lun, statut, niv)
                assert list(d.columns) == P.COLONNES_CASE
        evalues = P.total(pl, niveau).loc[lun, "evalues"]
        assert m.values.sum() == (0 if pd.isna(evalues) else evalues)


def test_eleves_case_contenu_et_tri(pl):
    s1 = pl.semaines[0]
    d = P.eleves_case(pl, s1, cfg.RISQUE, cfg.LIVE_ZERO)
    assert list(d["Identifiant"]) == ["A1", "A5"]          # A1 P1 avant A5 P2 (replays)
    assert list(d["Priorité"]) == ["P1", "P2"]
    assert list(d["Live semaine"]) == ["0/3", "0/4"]
    assert d.iloc[0]["Score"] == 10
    sans = P.eleves_case(pl, s1, cfg.SURVEILLER, cfg.LIVE_AUCUN)
    assert list(sans["Live semaine"]) == ["pas de live"]
    # l'ordre des cases met les priorités d'abord et toutes les cases sont couvertes
    assert P.ORDRE_CASES[:3] == [(cfg.RISQUE, cfg.LIVE_ZERO), (cfg.SURVEILLER, cfg.LIVE_ZERO),
                                 (cfg.RISQUE, cfg.LIVE_FAIBLE)]
    assert len(set(P.ORDRE_CASES)) == len(P.ORDRE_CASES) == len(cfg.STATUTS) * len(cfg.NIVEAUX_LIVE_TOUS)
    assert P.libelle_case(cfg.RISQUE, cfg.LIVE_FAIBLE) == "À risque × live faible"
    assert P.libelle_case(cfg.RISQUE, cfg.LIVE_ZERO) == "À risque × aucun live suivi"


def test_exports_case(pl):
    import io

    from openpyxl import load_workbook

    lun = pl.semaines[-1]
    d = P.eleves_case(pl, lun, cfg.RISQUE, cfg.LIVE_ZERO)
    assert len(d) == 2
    x = excel_case(d, "À risque × aucun live suivi : 2 élèves")
    assert x[:2] == b"PK"
    ws = load_workbook(io.BytesIO(x)).active
    assert ws.auto_filter.ref and ws.freeze_panes == "A5"
    ws_live = [c for c in ws[5] if ws.cell(row=4, column=c.column).value == "Live semaine"][0]
    assert ws_live.value == "0/3" and ws_live.font.color.rgb.endswith("FFFFFF")   # 0/x : texte blanc
    assert pdf_case(d, pl, lun, "À risque × aucun live suivi")[:4] == b"%PDF"
    assert generer_pdf(pl, "% engagés", "% venus au moins une fois", lun, "BAC")[:4] == b"%PDF"
    wb = load_workbook(io.BytesIO(generer_excel(pl, "Score moyen /100", "% venus au moins une fois")))
    assert "Détail par case" in wb.sheetnames
    wd = wb["Détail par case"]
    assert wd.cell(row=4, column=1).value == "Case"
    assert wd.max_row - 4 == P.matrice(pl, lun).values.sum()
