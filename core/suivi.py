"""Le suivi automatisé, étape par étape, comme il est fait à la main :

1. Statut de chaque élève lu dans la colonne « Statut » du fichier élèves.
2. Chaque élève est retrouvé dans le fichier des séances live (identifiant, sinon nom).
3. Présences / séances passées :
   - À risque    : >= 2/3 positif · < 1/3 négatif · entre les deux intermédiaire
   - À surveiller : >= 2/3 positif · < 2/3 négatif
   - Engagé      : aucune classification, l'élève figure dans les graphiques globaux.
Une donnée live manquante (élève introuvable, 0 séance passée, présences vides) n'est jamais
interprétée comme une absence : l'élève est classé « live manquant ».
"""

from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np
import pandas as pd

from core import config as cfg
from core.fusion import COLS_NUM_ENGAGEMENT, COLS_NUM_LIVES, preparer, rapprocher, traiter_doublons
from core.importation import champs_manquants
from core.nettoyage import cle_texte


class ValidationRequise(Exception):
    """Pas d'identifiant commun fiable : le rapprochement par nom doit être validé."""


@dataclass
class Resultat:
    detail: pd.DataFrame          # une ligne par élève du fichier élèves
    par_section: pd.DataFrame     # effectifs et % par niveau × section
    anomalies: pd.DataFrame
    lives_seuls: pd.DataFrame
    infos: dict = field(default_factory=dict)


# --- Règles ------------------------------------------------------------------------------

_STATUTS_TEXTE = {cle_texte(cfg.ENGAGE): cfg.ENGAGE, cle_texte(cfg.SURVEILLER): cfg.SURVEILLER,
                  cle_texte(cfg.RISQUE): cfg.RISQUE}


def statut_depuis_texte(valeur) -> str:
    """« À risque », « a risque », « A RISQUE » -> À risque ; autre chose (« Pas encore évalué ») -> Non évalué."""
    return _STATUTS_TEXTE.get(cle_texte(valeur), cfg.NON_EVALUE)


def statut_depuis_score(score) -> str:
    if pd.isna(score):
        return cfg.NON_EVALUE
    if score < cfg.SEUIL_RISQUE:
        return cfg.RISQUE
    return cfg.SURVEILLER if score <= cfg.SEUIL_ENGAGE else cfg.ENGAGE


def live_disponible(seances, presences) -> bool:
    return not (pd.isna(seances) or pd.isna(presences) or seances <= 0)


def categorie(statut: str, seances, presences) -> str:
    """Comparaison exacte en fractions : 20 présences sur 30 séances = 2/3 -> positif."""
    if statut == cfg.ENGAGE:
        return cfg.CAT_ENGAGE
    if statut == cfg.NON_EVALUE:
        return cfg.CAT_NON_EVALUE
    if not live_disponible(seances, presences):
        return cfg.R_MANQ if statut == cfg.RISQUE else cfg.S_MANQ
    ratio = Fraction(int(presences), int(seances))
    if statut == cfg.SURVEILLER:
        return cfg.S_POS if ratio >= cfg.SEUIL_POSITIF else cfg.S_NEG
    if ratio >= cfg.SEUIL_POSITIF:
        return cfg.R_POS
    return cfg.R_NEG if ratio < cfg.SEUIL_RISQUE_NEGATIF else cfg.R_INT


# --- Fusion -----------------------------------------------------------------------------

def cle_commune_fiable(df_eng, map_eng, df_lives, map_lives) -> bool:
    """Identifiant associé dans les deux fichiers, renseigné à 90 % au moins, avec des valeurs communes."""
    if not (map_eng.get("id") and map_lives.get("id")):
        return False
    a = df_eng[map_eng["id"]].dropna().astype(str).str.strip()
    b = df_lives[map_lives["id"]].dropna().astype(str).str.strip()
    a, b = a[a != ""], b[b != ""]
    if len(a) < 0.9 * len(df_eng) or len(b) < 0.9 * len(df_lives):
        return False
    return bool(set(a) & set(b))


def analyser(df_eng, map_eng, df_lives, map_lives, autoriser_nom=False, noms_fichiers=("élèves", "live")) -> Resultat:
    for mapping, champs, nom in ((map_eng, cfg.CHAMPS_ENGAGEMENT, "élèves"), (map_lives, cfg.CHAMPS_LIVES, "live")):
        manquants = champs_manquants(mapping, champs)
        if manquants:
            raise ValueError(f"Fichier {nom} : colonnes à associer : {', '.join(manquants)}.")
    if not map_eng.get("statut") and not map_eng.get("score"):
        raise ValueError("Fichier élèves : associez la colonne « Statut » (ou, à défaut, « Score »).")
    fiable = cle_commune_fiable(df_eng, map_eng, df_lives, map_lives)
    if not fiable and not autoriser_nom:
        raise ValidationRequise("Pas d'identifiant commun fiable : validez la recherche des élèves par nom.")

    anomalies: list = []
    eng = preparer(df_eng, map_eng, COLS_NUM_ENGAGEMENT, "Élèves", anomalies)
    lives = preparer(df_lives, map_lives, COLS_NUM_LIVES, "Live", anomalies)
    eng = traiter_doublons(eng, COLS_NUM_ENGAGEMENT + ["statut"], "Élèves", anomalies)
    lives = traiter_doublons(lives, COLS_NUM_LIVES, "Live", anomalies)
    d, lives_seuls = rapprocher(eng, lives, anomalies, autoriser_nom=not fiable and autoriser_nom)

    d["trouve_lives"] = d["idx_lives"].notna()
    d["statut_brut"] = d["statut"]
    d["seances_passees"] = d["lives_proposes_lives"]
    d["presences"] = d["presences_lives"]
    d["absences"] = d["absences_lives"]
    d["statut"] = (d["statut"].map(statut_depuis_texte) if map_eng.get("statut")
                   else d["score"].map(statut_depuis_score))
    d["taux_presence"] = [p / s if live_disponible(s, p) else np.nan for s, p in zip(d["seances_passees"], d["presences"])]
    d["categorie"] = [categorie(st, s, p) for st, s, p in zip(d["statut"], d["seances_passees"], d["presences"])]

    for _, r in d[d["statut"] == cfg.NON_EVALUE].iterrows():
        anomalies.append({"Type": "Statut non évalué", "Fichier": "Élèves", "Élève": r["nom_affiche"],
                          "Identifiant": r["id"], "Détail": "« " + str(r.get("statut_brut", "") or "") + " »"})
    for _, r in d[d["trouve_lives"] & (d["seances_passees"] == 0)].iterrows():
        anomalies.append({"Type": "0 séance passée", "Fichier": "Live", "Élève": r["nom_affiche"],
                          "Identifiant": r["id"], "Détail": "taux de présence impossible"})

    d = d.sort_values(["niveau", "section", "nom_affiche"], key=cle_tri).reset_index(drop=True)
    anomalies_df = pd.DataFrame(anomalies, columns=["Type", "Fichier", "Élève", "Identifiant", "Détail"])
    infos = {
        "fichiers": tuple(noms_fichiers),
        "cle": "Identifiant élève" if fiable else "Nom + niveau/section (validé)",
        "statut_source": "colonne Statut" if map_eng.get("statut") else "score (30 / 60)",
        "eleves": len(d),
        "trouves_live": int(d["idx_lives"].notna().sum()),
        "lives_seuls": len(lives_seuls),
    }
    return Resultat(d, synthese_sections(d), anomalies_df, lives_seuls, infos)


# --- Synthèse --------------------------------------------------------------------------

def ordre_niveau(n) -> tuple:
    return (0, cfg.NIVEAUX_CONNUS.index(n), "") if n in cfg.NIVEAUX_CONNUS else (1, 0, str(n))


def cle_tri(col: pd.Series) -> pd.Series:
    if col.name == "niveau":
        return col.map(lambda v: ordre_niveau(v if pd.notna(v) else "~"))
    return col.fillna("").astype(str).str.lower()


def compter(g: pd.DataFrame) -> dict:
    c = {k: int((g["categorie"] == k).sum()) for k in cfg.CATEGORIES_TOUTES}
    s = {k: int((g["statut"] == k).sum()) for k in cfg.STATUTS + [cfg.NON_EVALUE]}
    evalues = s[cfg.ENGAGE] + s[cfg.SURVEILLER] + s[cfg.RISQUE]
    return {"eleves": len(g), "evalues": evalues, **{f"n_{k}": v for k, v in s.items()}, **c,
            "taux_presence_moyen": g["taux_presence"].mean()}


def synthese_sections(d: pd.DataFrame) -> pd.DataFrame:
    t = d.fillna({"niveau": "Non renseigné", "section": "Non renseigné"})
    lignes = [{"niveau": n, "section": s, **compter(g)} for (n, s), g in t.groupby(["niveau", "section"], sort=False)]
    out = pd.DataFrame(lignes)
    return out.sort_values(["niveau", "section"], key=cle_tri).reset_index(drop=True)
