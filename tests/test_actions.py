"""Tests de la liste d'appels (replays, récence, priorités). Lancer : python -m pytest -q"""

import io
from datetime import date

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from core import config as cfg
from core.actions import Reglages, enrichir, liste_appels, priorite, statut_replay, tableau_sections
from core.importation import detecter_colonnes
from core.rapport_actions import excel_appels, pdf_appels, pdf_sections
from core.suivi import analyser


@pytest.mark.parametrize("replays,manquees,attendu", [
    (10, 20, cfg.REPLAY_OK), (9, 20, cfg.REPLAY_PEU), (0, 20, cfg.REPLAY_AUCUN),
    (5, 0, cfg.REPLAY_SANS_ABSENCE), (np.nan, 20, cfg.REPLAY_INCONNU),   # manquant : jamais compté comme 0
])
def test_replay(replays, manquees, attendu):
    assert statut_replay(replays, manquees, 0.5) == attendu


def test_priorites():
    assert priorite(cfg.R_NEG, cfg.REPLAY_AUCUN, True) == cfg.P1
    assert priorite(cfg.R_NEG, cfg.REPLAY_PEU, False) == cfg.P2
    assert priorite(cfg.R_NEG, cfg.REPLAY_OK, True) == cfg.P3          # rattrape en replay : pas d'urgence
    assert priorite(cfg.S_NEG, cfg.REPLAY_AUCUN, True) == cfg.P2
    assert priorite(cfg.S_NEG, cfg.REPLAY_AUCUN, False) == cfg.P3
    assert priorite(cfg.R_POS, cfg.REPLAY_OK, False) == cfg.P3
    assert priorite(cfg.ENGAGE, cfg.REPLAY_AUCUN, True) == ""
    assert priorite(cfg.S_POS, cfg.REPLAY_AUCUN, True) == ""


def _res():
    eleves = pd.DataFrame({
        "Student ID": ["S1", "S2", "S3", "S4", "S5"], "Élève": ["A", "B", "C", "D", "E"],
        "Téléphone": ["+21620000001", "+21620000002", "+21620000003", "+21620000004", "+21620000005"],
        "Section": ["BAC Mathématiques"] * 5, "Statut": ["À risque", "À risque", "À risque", "À surveiller", "Engagé"],
        "Score": [5, 10, 20, 40, 80], "MAiProf moyen/semaine": [0, 0, 0, 3, 9],
        "Dernière activité": ["11/10/2026"] * 5}).astype("string")
    live = pd.DataFrame({
        "Student ID": ["S1", "S2", "S3", "S4", "S5"], "Élève": ["A", "B", "C", "D", "E"],
        "Section": ["BAC Mathématiques"] * 5, "Séances passées": [30, 30, 30, 30, 30],
        "Présences": [0, 3, 25, 10, 28], "Absences": [30, 27, 5, 20, 2], "Vues replay": [0, 20, 1, 2, 0],
        "Dernière séance": ["01/09/2026", "14/10/2026", "15/10/2026", "20/09/2026", "15/10/2026"]}).astype("string")
    return analyser(eleves, detecter_colonnes(eleves, cfg.CHAMPS_ENGAGEMENT),
                    live, detecter_colonnes(live, cfg.CHAMPS_LIVES))


def test_liste_appels_et_exports():
    d, ref = enrichir(_res().detail, Reglages())
    assert ref == date(2026, 10, 15)                       # date la plus récente des fichiers
    p = d.set_index("id")["priorite"]
    assert p["S1"] == cfg.P1                               # 0 présence, aucun replay
    assert p["S2"] == cfg.P3                               # négatif mais rattrape en replay (20/27)
    assert p["S3"] == cfg.P3                               # à risque positif
    assert p["S4"] == cfg.P2                               # à surveiller négatif, peu de replays, 25 j sans séance
    assert p["S5"] == ""
    assert "MAiProf" in d.set_index("id").loc["S3", "action"]
    t = liste_appels(d)
    assert list(t["id"])[:2] == ["S1", "S4"]
    tab = tableau_sections(d)
    assert tab.iloc[-1]["P1 Urgent"] == 1 and tab.iloc[-1]["À risque"] == 3
    assert pdf_appels(t, Reglages(), ref)[:4] == b"%PDF" and pdf_sections(tab, ref)[:4] == b"%PDF"
    ws = load_workbook(io.BytesIO(excel_appels(t, Reglages(), ref)))["Liste d'appels"]
    assert ws.cell(row=5, column=5).value == "+21620000001"   # téléphone gardé en texte


def test_reglage_jours():
    d, _ = enrichir(_res().detail, Reglages(jours_inactif=30))
    assert d.set_index("id").loc["S4", "priorite"] == cfg.P3   # 25 j < 30 j : plus inactif
