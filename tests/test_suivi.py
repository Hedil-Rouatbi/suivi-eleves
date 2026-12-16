"""Tests de la méthode de suivi (données fictives). Lancer : python -m pytest -q"""

import io

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from core import config as cfg
from core.graphiques import CATALOGUE
from core.importation import detecter_colonnes
from core.rapports import generer_excel, generer_pdf
from core.suivi import ValidationRequise, analyser, categorie, statut_depuis_texte


@pytest.mark.parametrize("statut,seances,presences,attendu", [
    (cfg.RISQUE, 30, 20, cfg.R_POS),        # exactement 2/3 -> positif
    (cfg.RISQUE, 30, 19, cfg.R_INT),
    (cfg.RISQUE, 30, 10, cfg.R_INT),        # exactement 1/3 -> intermédiaire
    (cfg.RISQUE, 30, 9, cfg.R_NEG),         # moins de 1/3 -> négatif
    (cfg.RISQUE, 30, 0, cfg.R_NEG),
    (cfg.SURVEILLER, 30, 20, cfg.S_POS),
    (cfg.SURVEILLER, 30, 19, cfg.S_NEG),
    (cfg.ENGAGE, 30, 0, cfg.CAT_ENGAGE),    # engagés : pas de classification
    (cfg.RISQUE, 0, 0, cfg.R_MANQ),         # 0 séance : jamais « négatif »
    (cfg.SURVEILLER, np.nan, 3, cfg.S_MANQ),
    (cfg.NON_EVALUE, 30, 25, cfg.CAT_NON_EVALUE),
])
def test_regles(statut, seances, presences, attendu):
    assert categorie(statut, seances, presences) == attendu


def test_lecture_statut():
    assert statut_depuis_texte("À risque") == cfg.RISQUE
    assert statut_depuis_texte(" a  RISQUE ") == cfg.RISQUE
    assert statut_depuis_texte("A surveiller") == cfg.SURVEILLER
    assert statut_depuis_texte("Pas encore évalué") == cfg.NON_EVALUE


def _fichiers(ids_live=True):
    eleves = pd.DataFrame({
        "Student ID": ["S1", "S2", "S3", "S4", "S5", "S6"],
        "Élève": ["Amine Ali", "Sarra Ben Ali", "Yasmine K", "Omar T", "Nour Z", "Ines Q"],
        "Section": ["BAC Mathématiques", "BAC Mathematiques", "BAC Mathématiques", "2ème Sciences", "1ère année",
                    "1ère année"],
        "Score": [10, 20, 45, 75, 25, None],
        "Statut": ["À risque", "À risque", "À surveiller", "Engagé", "À risque", "Pas encore évalué"],
    }).astype("string")
    live = pd.DataFrame({
        "Student ID": ["S1", "S2", "S3", "S4", "S6", "S9"] if ids_live else [""] * 6,
        "Élève": ["Amine Ali", "BEN ALI sarra", "Yasmine K", "Omar T", "Ines Q", "Autre élève"],
        "Section": ["BAC Mathématiques", "BAC Mathématiques", "BAC Mathématiques", "2ème Sciences", "1ère année",
                    "2ème Sciences"],
        "Séances passées": [9, 9, 9, 9, 9, 9], "Présences": [6, 1, 5, 9, 2, 1], "Absences": [3, 8, 4, 0, 7, 8],
    }).astype("string")
    return eleves, live


def _analyse(eleves, live, **kw):
    return analyser(eleves, detecter_colonnes(eleves, cfg.CHAMPS_ENGAGEMENT),
                    live, detecter_colonnes(live, cfg.CHAMPS_LIVES), **kw)


def test_pipeline_complet():
    res = _analyse(*_fichiers())
    c = res.detail.set_index("id")["categorie"]
    assert c["S1"] == cfg.R_POS and c["S2"] == cfg.R_NEG and c["S3"] == cfg.S_NEG
    assert c["S4"] == cfg.CAT_ENGAGE and c["S5"] == cfg.R_MANQ and c["S6"] == cfg.CAT_NON_EVALUE
    bac = res.par_section.set_index(["niveau", "section"]).loc[("BAC", "Mathématiques")]
    assert (bac["eleves"], bac["n_À risque"], bac[cfg.R_POS], bac[cfg.R_NEG]) == (3, 2, 1, 1)
    assert res.infos["lives_seuls"] == 1


def test_recherche_par_nom_doit_etre_validee():
    eleves, live = _fichiers(ids_live=False)
    with pytest.raises(ValidationRequise):
        _analyse(eleves, live)
    res = _analyse(eleves, live, autoriser_nom=True)
    assert res.detail.set_index("id").loc["S2", "categorie"] == cfg.R_NEG   # « BEN ALI sarra » retrouvée


def test_graphiques_et_exports():
    res = _analyse(*_fichiers())
    for _, fonctions in CATALOGUE:
        for f in fonctions:
            f(res)
            plt.close("all")
    assert generer_pdf(res)[:4] == b"%PDF"
    wb = load_workbook(io.BytesIO(generer_excel(res)))
    assert wb.sheetnames == ["Synthèse", "À risque", "À surveiller", "Tous les élèves", "Contrôles"]
