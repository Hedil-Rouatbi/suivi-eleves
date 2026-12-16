"""Liste d'appels : replays, récence, priorité, raison et action suggérée pour chaque élève.

S'applique au résultat de l'analyse Live × engagement (core.suivi.analyser), sans le modifier :
le statut et la catégorie (positif / intermédiaire / négatif) restent ceux de la méthode habituelle.

1. Replays : « rattrape en replay » si vues replay >= SEUIL_REPLAY × séances manquées.
2. Récence : jours écoulés depuis la dernière séance live suivie et depuis la dernière activité plateforme,
   comptés jusqu'à la date de référence (par défaut la date la plus récente trouvée dans les fichiers,
   c'est-à-dire la date de l'export).
3. Priorité P1 / P2 / P3 selon des règles écrites (voir config.DEFINITIONS_PRIORITE), jamais un score opaque.
Une donnée manquante est indiquée comme inconnue : elle n'est jamais comptée comme 0 ou comme absence.
"""

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from core import config as cfg
from core.suivi import cle_tri


@dataclass(frozen=True)
class Reglages:
    seuil_replay: float = cfg.SEUIL_REPLAY
    jours_inactif: int = cfg.JOURS_INACTIF
    date_reference: date | None = None   # None = date la plus récente trouvée dans les fichiers


def _dates(serie) -> pd.Series:
    if serie is None:
        return pd.Series(dtype="datetime64[ns]")
    s = serie.astype("string").str.strip()
    return pd.to_datetime(s, dayfirst=True, errors="coerce", format="mixed")


def date_reference_auto(detail: pd.DataFrame) -> date | None:
    """Date la plus récente des colonnes « Dernière séance » et « Dernière activité » (≈ date de l'export)."""
    vals = []
    for col in ("derniere_seance_lives", "derniere_activite"):
        if col in detail:
            d = _dates(detail[col]).dropna()
            if len(d):
                vals.append(d.max())
    return max(vals).date() if vals else None


def statut_replay(replays, manquees, seuil: float) -> str:
    if pd.isna(replays) or pd.isna(manquees):
        return cfg.REPLAY_INCONNU
    if manquees <= 0:
        return cfg.REPLAY_SANS_ABSENCE
    if replays <= 0:
        return cfg.REPLAY_AUCUN
    return cfg.REPLAY_OK if replays / manquees >= seuil else cfg.REPLAY_PEU


def priorite(categorie: str, replay: str, inactif: bool) -> str:
    """Règles écrites de la liste d'appels. '' = l'élève n'est pas dans la liste."""
    sans_rattrapage = replay in (cfg.REPLAY_AUCUN, cfg.REPLAY_PEU, cfg.REPLAY_INCONNU)
    if categorie == cfg.R_NEG:
        if sans_rattrapage and inactif:
            return cfg.P1
        return cfg.P2 if sans_rattrapage else cfg.P3
    if categorie in (cfg.R_INT, cfg.S_NEG):
        return cfg.P2 if (sans_rattrapage and inactif) else cfg.P3
    if categorie in (cfg.R_POS, cfg.R_MANQ, cfg.S_MANQ):
        return cfg.P3
    return ""   # engagés, à surveiller positifs, non évalués


def _n(v, suffixe=""):
    return "?" if pd.isna(v) else f"{v:.0f}{suffixe}"


def _depuis(j) -> str:
    if pd.isna(j):
        return "date inconnue"
    j = int(j)
    return "aujourd'hui" if j == 0 else f"il y a {j} j"


def raison(r) -> str:
    """Résumé factuel en une ligne : lives, replays, récence, plateforme."""
    if r["categorie"] in (cfg.R_MANQ, cfg.S_MANQ):
        live = "données live introuvables"
    else:
        live = (f"lives {_n(r['presences'])}/{_n(r['seances_passees'])} "
                f"({_n(r['taux_presence'] * 100 if pd.notna(r['taux_presence']) else np.nan, ' %')})")
        live += (", aucun live suivi" if r["presences"] == 0
                 else f", dernière séance {_depuis(r['jours_sans_live'])}")
    morceaux = [live]
    if r["replay"] not in (cfg.REPLAY_INCONNU,):
        morceaux.append(f"replays {_n(r['replays_lives'])} pour {_n(r['manquees'])} séances manquées")
    plat = [f"score {_n(r['score'])}/100"] if pd.notna(r.get("score")) else []
    if pd.notna(r.get("temps_plateforme")):
        plat.append(f"plateforme {_n(r['temps_plateforme'])} min/sem")
    if pd.notna(r.get("temps_maiprof")):
        plat.append(f"MAiProf {_n(r['temps_maiprof'])} min/sem")
    if pd.notna(r.get("jours_sans_activite")) and r["jours_sans_activite"] > 7:
        plat.append(f"dernière activité {_depuis(r['jours_sans_activite'])}")
    if plat:
        morceaux.append(", ".join(plat))
    return " · ".join(morceaux)


def action(r) -> str:
    cat, rep, p = r["categorie"], r["replay"], r["priorite"]
    if cat in (cfg.R_MANQ, cfg.S_MANQ):
        return "Vérifier les données live de l'élève (introuvable dans le fichier live ou 0 séance)."
    if p == cfg.P1:
        return "Appeler l'élève ou un parent : comprendre la cause du décrochage et fixer un objectif de reprise."
    if rep == cfg.REPLAY_OK and cat in (cfg.R_NEG, cfg.R_INT, cfg.S_NEG):
        return "Suit les cours en replay : l'encourager à venir en direct ; pas d'urgence."
    if cat == cfg.R_NEG:
        return "Appeler : il manque la plupart des lives sans les rattraper."
    if cat == cfg.R_POS:
        if pd.notna(r.get("temps_maiprof")) and r["temps_maiprof"] <= 0:
            return "Vient aux lives mais n'utilise pas MAiProf : lui présenter MAiProf et les exercices."
        return "Vient aux lives : l'encourager à travailler sur la plateforme entre les séances."
    if cat == cfg.R_INT:
        return "Présence irrégulière : message de relance avant les prochains lives."
    if cat == cfg.S_NEG:
        return "Message de relance : rappeler le planning des lives et les replays."
    return ""


def enrichir(detail: pd.DataFrame, reglages: Reglages = Reglages()) -> tuple[pd.DataFrame, date | None]:
    """Ajoute replay, récence, priorité, raison et action à chaque élève. Retourne aussi la date de référence."""
    d = detail.copy()
    ref = reglages.date_reference or date_reference_auto(d)
    ref_ts = pd.Timestamp(ref) if ref else None

    if "absences_lives" in d and d["absences_lives"].notna().any():
        manq = d["absences_lives"]
    else:
        manq = d["seances_passees"] - d["presences"]
    d["manquees"] = manq.where(manq.notna(), d["seances_passees"] - d["presences"])
    if "replays_lives" not in d:
        d["replays_lives"] = np.nan
    d["replay"] = [statut_replay(r, m, reglages.seuil_replay) for r, m in zip(d["replays_lives"], d["manquees"])]

    def jours(col):
        if col not in d or ref_ts is None:
            return pd.Series(np.nan, index=d.index)
        return (ref_ts - _dates(d[col])).dt.days.clip(lower=0)

    d["jours_sans_live"] = jours("derniere_seance_lives")
    d["jours_sans_activite"] = jours("derniere_activite")
    jamais = d["presences"] == 0
    d["inactif"] = (jamais.fillna(False)
                    | (d["jours_sans_live"] > reglages.jours_inactif).fillna(False)
                    | (d["jours_sans_activite"] > reglages.jours_inactif).fillna(False))
    d["priorite"] = [priorite(c, r, i) for c, r, i in zip(d["categorie"], d["replay"], d["inactif"])]
    d["raison"] = d.apply(raison, axis=1)
    d["action"] = d.apply(action, axis=1)
    return d, ref


def liste_appels(d: pd.DataFrame) -> pd.DataFrame:
    """Élèves à contacter, du plus urgent au moins urgent (P1, P2, P3 ; puis inactivité, puis score)."""
    t = d[d["priorite"] != ""].copy()
    t["_p"] = t["priorite"].map({p: i for i, p in enumerate(cfg.PRIORITES)})
    t["_j"] = t[["jours_sans_live", "jours_sans_activite"]].max(axis=1).fillna(-1)
    t.loc[t["presences"] == 0, "_j"] = 9999
    t = t.sort_values(["_p", "_j", "score", "taux_presence"], ascending=[True, False, True, True],
                      na_position="last")
    return t.drop(columns=["_p", "_j"]).reset_index(drop=True)


def tableau_sections(d: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par niveau × section : statuts, catégories, replays et priorités, avec une ligne TOTAL."""
    t = d.fillna({"niveau": "Non renseigné", "section": "Non renseigné"})

    def ligne(g):
        ev = g["statut"].isin(cfg.STATUTS)
        r = g[g["statut"] == cfg.RISQUE]
        nr = len(r)
        return {
            "Élèves évalués": int(ev.sum()),
            "Engagés": int((g["statut"] == cfg.ENGAGE).sum()),
            "À surveiller": int((g["statut"] == cfg.SURVEILLER).sum()),
            "À risque": nr,
            "% à risque": nr / ev.sum() if ev.sum() else np.nan,
            "Risque +": int((g["categorie"] == cfg.R_POS).sum()),
            "Risque interm.": int((g["categorie"] == cfg.R_INT).sum()),
            "Risque −": int((g["categorie"] == cfg.R_NEG).sum()),
            "Surv. +": int((g["categorie"] == cfg.S_POS).sum()),
            "Surv. −": int((g["categorie"] == cfg.S_NEG).sum()),
            "Rattrapent en replay": int(((g["replay"] == cfg.REPLAY_OK)
                                         & g["categorie"].isin([cfg.R_NEG, cfg.R_INT, cfg.S_NEG])).sum()),
            "P1 Urgent": int((g["priorite"] == cfg.P1).sum()),
            "P2 Prioritaire": int((g["priorite"] == cfg.P2).sum()),
            "P3 À suivre": int((g["priorite"] == cfg.P3).sum()),
        }

    lignes = [{"Niveau": n, "Section": s, **ligne(g)} for (n, s), g in t.groupby(["niveau", "section"], sort=False)]
    out = pd.DataFrame(lignes)
    out = out.sort_values(["Niveau", "Section"], key=lambda c: cle_tri(c.rename(c.name.lower()))).reset_index(drop=True)
    total = {"Niveau": "TOTAL", "Section": "Toutes sections", **ligne(t)}
    return pd.concat([out, pd.DataFrame([total])], ignore_index=True)


COLONNES_APPELS = [
    ("priorite", "Priorité"), ("nom_affiche", "Élève"), ("niveau", "Niveau"), ("section", "Section"),
    ("raison", "Pourquoi"), ("action", "Action suggérée"), ("telephone", "Téléphone"), ("categorie", "Catégorie"),
    ("taux_presence", "Présence lives"), ("replay", "Replays"), ("jours_sans_live", "Jours depuis dernière séance"),
    ("score", "Score"), ("id", "Identifiant"),
]


def table_appels(t: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({titre: (t[cle].values if cle in t else [None] * len(t)) for cle, titre in COLONNES_APPELS})
    return out
