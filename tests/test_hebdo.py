"""Tests de l'évolution par semaine (données fictives). Lancer : python -m pytest -q"""

import io
from datetime import date

import matplotlib.pyplot as plt
import pandas as pd
import pytest
from openpyxl import load_workbook

from core import config as cfg
from core import graphiques_hebdo as gh
from core.hebdo import (analyser_semaines, date_dans_colonne, date_dans_nom, libelle_semaine, lundi,
                        objectif_atteint, tableau_pivot)
from core.importation import detecter_colonnes
from core.rapport_hebdo import generer_excel, generer_pdf


@pytest.mark.parametrize("nom,attendu", [
    ("fiches-eleves_2026-10-13.xlsx", date(2026, 10, 13)),
    ("export 13-10-2026.xlsx", date(2026, 10, 13)),
    ("fiches_13_10_2026.csv", date(2026, 10, 13)),
    ("fiches-20261013.xlsx", date(2026, 10, 13)),
    ("fiches-eleves.xlsx", None),
    ("fiches_2026-13-45.xlsx", None),
])
def test_date_dans_nom(nom, attendu):
    assert date_dans_nom(nom) == attendu


def test_date_dans_colonne_et_semaine():
    s = pd.Series(["11/10/2026", "23/08/2026", None, "04/10/2026"])
    assert date_dans_colonne(s) == date(2026, 10, 11)       # jour en premier
    assert lundi(date(2026, 10, 11)) == date(2026, 10, 5)   # dimanche -> lundi de la semaine
    assert libelle_semaine(date(2026, 10, 12)) == "semaine du 12/10/2026"


def _fichier(statuts):
    secs = ["BAC Mathématiques", "BAC Mathematiques", "BAC Mathématiques", "BAC Mathématiques", "2ème Sciences",
            "2ème Sciences"]
    return pd.DataFrame({"Student ID": [f"S{i}" for i in range(len(statuts))], "Élève": [f"E{i}" for i in range(len(statuts))],
                         "Section": secs[:len(statuts)], "Statut": statuts}).astype("string")


def _f(nom, df, d):
    return {"nom": nom, "df": df, "mapping": detecter_colonnes(df, cfg.CHAMPS_HEBDO), "date": d}


def test_pourcentages_par_section_et_semaine():
    s1 = _fichier(["À risque", "À risque", "À surveiller", "Pas encore évalué", "Engagé", "À risque"])
    s2 = _fichier(["À risque", "À surveiller", "À surveiller", "Engagé", "Engagé", "Engagé"])
    ev = analyser_semaines([_f("a.xlsx", s1, date(2026, 10, 5)), _f("b.xlsx", s2, date(2026, 10, 12))])
    p = tableau_pivot(ev, cfg.RISQUE, "sections")
    # BAC Mathématiques semaine 1 : 2 à risque sur 3 évalués (le non évalué est exclu de la base)
    assert p.loc["BAC · Mathématiques"].iloc[0] == pytest.approx(2 / 3)
    assert p.loc["BAC · Mathématiques"].iloc[1] == pytest.approx(1 / 4)
    assert p.loc["2ème · Sciences"].iloc[0] == pytest.approx(1 / 2)
    assert p.loc["TOTAL"].iloc[0] == pytest.approx(3 / 5)
    # colonnes = dates des fichiers, sans numéro de semaine
    assert list(p.columns) == ["05/10/2026", "12/10/2026"]
    n = tableau_pivot(ev, cfg.RISQUE, "sections", "n")
    assert n.loc["TOTAL"].tolist() == [3, 1]
    # les trois statuts font 100 % de chaque section
    t = sum(tableau_pivot(ev, s, "sections") for s in cfg.STATUTS)
    assert ((t - 1).abs() < 1e-9).all().all()


def test_meme_semaine_garde_le_plus_recent_et_doublons():
    s1 = _fichier(["À risque"] * 6)
    s2 = _fichier(["Engagé"] * 6)
    s2 = pd.concat([s2, s2.iloc[[0]]], ignore_index=True)   # élève S0 en double
    ev = analyser_semaines([_f("lundi.xlsx", s1, date(2026, 10, 12)), _f("jeudi.xlsx", s2, date(2026, 10, 15))])
    assert len(ev.semaines) == 1
    assert tableau_pivot(ev, cfg.ENGAGE, "sections").loc["TOTAL"].iloc[0] == 1.0
    f = ev.fichiers.set_index("Fichier")
    assert f.loc["lundi.xlsx", "Pris en compte"].startswith("Non")
    assert f.loc["jeudi.xlsx", "Doublons ignorés"] == 1 and f.loc["jeudi.xlsx", "Élèves"] == 6


def test_objectifs():
    assert objectif_atteint(cfg.RISQUE, 0.39) is True and objectif_atteint(cfg.RISQUE, 0.40) is False
    assert objectif_atteint(cfg.SURVEILLER, 0.31) is True and objectif_atteint(cfg.SURVEILLER, 0.30) is False
    assert objectif_atteint(cfg.ENGAGE, 0.30) is False and objectif_atteint(cfg.ENGAGE, float("nan")) is None


def test_date_manquante_refusee():
    with pytest.raises(ValueError):
        analyser_semaines([_f("x.xlsx", _fichier(["À risque"]), None)])


def test_graphiques_et_exports():
    fs = [_f(f"s{i}.xlsx", _fichier(["À risque", "Engagé", "À surveiller", "À risque", "Engagé", "À risque"]),
             date(2026, 9, 21 + 7 * i) if i < 2 else date(2026, 10, 5)) for i in range(3)]
    ev = analyser_semaines(fs)
    for s in cfg.STATUTS:
        for vue in ("sections", "niveaux"):
            assert gh.courbes(ev, s, vue) is not None
            assert gh.heatmap(ev, s, vue) is not None
            plt.close("all")
    assert gh.repartition_semaines(ev) is not None and gh.trois_statuts(ev) is not None
    for vue in ("sections", "niveaux"):
        for _, g in gh.paquets_groupes(ev, vue):
            assert gh.trois_statuts_groupes(ev, vue, g) is not None
    plt.close("all")
    assert generer_pdf(ev)[:4] == b"%PDF"
    wb = load_workbook(io.BytesIO(generer_excel(ev)))
    assert wb.sheetnames == ["Par section", "Par niveau", "Effectifs", "Fichiers"]
