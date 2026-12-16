"""Évolution par semaine : plusieurs fichiers d'engagement, un par semaine.

Pour chaque fichier :
1. Sa date est lue dans le nom du fichier (ex. « fiches-eleves_2026-10-13.xlsx », « 13-10-2026 »,
   « 20261013 ») ; à défaut, c'est la date la plus récente de la colonne « Dernière activité ».
   La date reste modifiable dans l'application.
2. Le statut de chaque élève est lu dans la colonne « Statut » (à défaut, déduit du score 30 / 60).
3. On compte engagés, à surveiller et à risque par niveau et section.
Les pourcentages sont calculés sur les élèves évalués de la section cette semaine-là
(les « non évalués » sont exclus de la base et comptés à part).
Si plusieurs fichiers tombent dans la même semaine, seul le plus récent est gardé.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from core import config as cfg
from core.importation import champs_manquants
from core.nettoyage import harmoniser_libelles, nom_affiche, separer_niveau_section
from core.suivi import cle_tri, ordre_niveau, statut_depuis_score, statut_depuis_texte

# --- Date d'un fichier -------------------------------------------------------------------

_MOTIFS = [
    (re.compile(r"(?<!\d)(20\d{2})[-_. ](\d{1,2})[-_. ](\d{1,2})(?!\d)"), ("a", "m", "j")),
    (re.compile(r"(?<!\d)(\d{1,2})[-_. ](\d{1,2})[-_. ](20\d{2})(?!\d)"), ("j", "m", "a")),
    (re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)"), ("a", "m", "j")),
    (re.compile(r"(?<!\d)(\d{2})(\d{2})(20\d{2})(?!\d)"), ("j", "m", "a")),
]


def date_dans_nom(nom_fichier: str) -> date | None:
    for motif, ordre in _MOTIFS:
        for m in motif.finditer(nom_fichier):
            v = dict(zip(ordre, (int(x) for x in m.groups())))
            try:
                return date(v["a"], v["m"], v["j"])
            except ValueError:
                continue
    return None


def date_dans_colonne(serie: pd.Series) -> date | None:
    """Date la plus récente d'une colonne de dates (jour en premier, format tunisien/français)."""
    if serie is None:
        return None
    s = serie.dropna().astype(str).str.strip()
    s = s[s != ""]
    if s.empty:
        return None
    d = pd.to_datetime(s, dayfirst=True, errors="coerce", format="mixed").dropna()
    d = d[d.dt.year >= 2000]
    return None if d.empty else d.max().date()


def lundi(d: date) -> date:
    return d - timedelta(days=d.weekday())


def libelle_date(d: date) -> str:
    """Libellé affiché sur les graphiques et tableaux : la date du fichier, ex. « 12/10/2026 »."""
    return f"{d:%d/%m/%Y}"


def libelle_semaine(lun: date) -> str:
    """« semaine du 12/10/2026 » (lundi de la semaine) : utilisé pour signaler les fichiers d'une même semaine."""
    return f"semaine du {lun:%d/%m/%Y}"


# --- Préparation d'un fichier ---------------------------------------------------------------

def preparer_fichier(df: pd.DataFrame, mapping: dict) -> tuple[pd.DataFrame, dict]:
    """Une ligne par élève : niveau, section, statut. Retourne aussi les contrôles du fichier."""
    out = pd.DataFrame(index=df.index)
    if mapping.get("niveau"):
        out["niveau"] = df[mapping["niveau"]].map(nom_affiche)
        out["section"] = df[mapping["section"]].map(nom_affiche)
    else:
        dec = df[mapping["section"]].map(separer_niveau_section)
        out["niveau"] = dec.map(lambda t: t[0])
        out["section"] = dec.map(lambda t: t[1])
    if mapping.get("statut"):
        out["statut"] = df[mapping["statut"]].map(statut_depuis_texte)
    else:
        score = pd.to_numeric(df[mapping["score"]].astype("string").str.replace(",", ".", regex=False),
                              errors="coerce")
        out["statut"] = score.map(statut_depuis_score)

    controles = {"lignes": len(df), "doublons": 0}
    cle = mapping.get("id") or mapping.get("nom")
    if cle:
        k = df[cle].astype("string").str.strip().str.lower()
        dup = k.notna() & (k != "") & k.duplicated(keep="first")
        controles["doublons"] = int(dup.sum())
        out = out[~dup]   # un élève présent deux fois n'est compté qu'une fois
    out = out.replace({"niveau": {"": pd.NA}, "section": {"": pd.NA}})
    controles["non_evalues"] = int((out["statut"] == cfg.NON_EVALUE).sum())
    controles["eleves"] = len(out)
    return out.reset_index(drop=True), controles


# --- Analyse ---------------------------------------------------------------------------------

@dataclass
class Evolution:
    semaines: list                 # lundis, triés
    libelles: dict                 # lundi -> date du fichier retenu, « 12/10/2026 »
    comptes: pd.DataFrame          # semaine × niveau × section : effectifs et %
    fichiers: pd.DataFrame         # fichier, date, semaine, gardé / ignoré, contrôles
    infos: dict = field(default_factory=dict)


def analyser_semaines(fichiers: list[dict]) -> Evolution:
    """`fichiers` : liste de {"nom", "df", "mapping", "date"} (date déjà choisie / corrigée)."""
    if not fichiers:
        raise ValueError("Aucun fichier à analyser.")
    lignes_f = []
    for f in fichiers:
        manq = champs_manquants(f["mapping"], cfg.CHAMPS_HEBDO)
        if manq:
            raise ValueError(f"« {f['nom']} » : colonnes à associer : {', '.join(manq)}.")
        if not f["mapping"].get("statut") and not f["mapping"].get("score"):
            raise ValueError(f"« {f['nom']} » : associez la colonne « Statut » (ou « Score »).")
        if f["date"] is None:
            raise ValueError(f"« {f['nom']} » : date inconnue, indiquez-la dans le tableau des fichiers.")
        lignes_f.append({"Fichier": f["nom"], "Date": f["date"], "lundi": lundi(f["date"]), "_f": f})

    tf = pd.DataFrame(lignes_f).sort_values(["lundi", "Date", "Fichier"])
    garde = ~tf.duplicated("lundi", keep="last")   # même semaine : le fichier le plus récent est gardé
    tf["Pris en compte"] = np.where(garde, "Oui", "Non (même semaine qu'un fichier plus récent)")

    blocs, ctrl = [], {}
    for _, r in tf[garde].iterrows():
        prep, c = preparer_fichier(r["_f"]["df"], r["_f"]["mapping"])
        prep["lundi"] = r["lundi"]
        blocs.append(prep)
        ctrl[r["Fichier"]] = c
    tout = pd.concat(blocs, ignore_index=True)
    tout["niveau"] = harmoniser_libelles(tout["niveau"]).fillna("Non renseigné")
    tout["section"] = harmoniser_libelles(tout["section"]).fillna("Non renseigné")

    lignes = []
    for (lun, niv, sec), g in tout.groupby(["lundi", "niveau", "section"], sort=False):
        lignes.append(_compter(g, lun, niv, sec))
    for (lun, niv), g in tout.groupby(["lundi", "niveau"], sort=False):
        lignes.append(_compter(g, lun, niv, "Tout le niveau"))
    for lun, g in tout.groupby("lundi", sort=False):
        lignes.append(_compter(g, lun, "Tous niveaux", "Toutes sections"))
    comptes = pd.DataFrame(lignes)

    for col in ("Élèves", "Non évalués", "Doublons ignorés"):
        tf[col] = None
    for i, r in tf.iterrows():
        c = ctrl.get(r["Fichier"])
        if c and r["Pris en compte"] == "Oui":
            tf.at[i, "Élèves"], tf.at[i, "Non évalués"], tf.at[i, "Doublons ignorés"] = \
                c["eleves"], c["non_evalues"], c["doublons"]
    tf["Semaine"] = tf["lundi"].map(libelle_semaine)
    semaines = sorted(tf.loc[garde, "lundi"].unique())
    date_retenue = dict(zip(tf.loc[garde, "lundi"], tf.loc[garde, "Date"]))
    return Evolution(
        semaines=semaines,
        libelles={s: libelle_date(date_retenue[s]) for s in semaines},
        comptes=comptes,
        fichiers=tf[["Fichier", "Date", "Semaine", "Pris en compte", "Élèves", "Non évalués", "Doublons ignorés"]]
        .reset_index(drop=True),
        infos={"fichiers": len(tf), "semaines": len(semaines)},
    )


def _compter(g, lun, niv, sec) -> dict:
    s = g["statut"]
    n = {k: int((s == k).sum()) for k in cfg.STATUTS}
    base = sum(n.values())
    return {"lundi": lun, "niveau": niv, "section": sec, "evalues": base,
            "non_evalues": int((s == cfg.NON_EVALUE).sum()),
            **{f"n_{k}": v for k, v in n.items()},
            **{f"pct_{k}": (v / base if base else np.nan) for k, v in n.items()}}


# --- Tableaux pour l'affichage et l'export -----------------------------------------------------

def groupes(ev: Evolution, vue: str) -> pd.DataFrame:
    """vue = « sections » (niveau × section) ou « niveaux » (un total par niveau)."""
    c = ev.comptes
    if vue == "niveaux":
        t = c[(c["section"] == "Tout le niveau")]
    else:
        t = c[(c["section"] != "Tout le niveau") & (c["niveau"] != "Tous niveaux")]
    return t


def libelle_groupe(t: pd.DataFrame, vue: str) -> pd.Series:
    if vue == "niveaux":
        return t["niveau"].astype(str)
    return t["niveau"].astype(str) + " · " + t["section"].astype(str)


def ordre_groupes(t: pd.DataFrame, vue: str) -> list:
    u = t[["niveau", "section"]].drop_duplicates().sort_values(["niveau", "section"], key=cle_tri)
    return list(libelle_groupe(u, vue))


def tableau_pivot(ev: Evolution, statut: str, vue: str, mesure: str = "pct") -> pd.DataFrame:
    """Lignes : sections (ou niveaux) ; colonnes : semaines ; valeurs : % ou effectif du statut."""
    t = groupes(ev, vue).copy()
    t["groupe"] = libelle_groupe(t, vue)
    col = f"{mesure}_{statut}"
    p = t.pivot_table(index="groupe", columns="lundi", values=col, aggfunc="first")
    p.index.name = "Section" if vue == "sections" else "Niveau"
    p = p.reindex(index=ordre_groupes(t, vue), columns=ev.semaines)
    tot = ev.comptes[ev.comptes["niveau"] == "Tous niveaux"].set_index("lundi")[col].reindex(ev.semaines)
    p.loc["TOTAL"] = tot.values
    p.columns = [ev.libelles[s] for s in p.columns]
    return p


def tableau_detail(ev: Evolution, statut: str, vue: str) -> pd.DataFrame:
    """Cellules « 45 % (17/38) » pour l'affichage et l'export."""
    pct = tableau_pivot(ev, statut, vue, "pct")
    n = tableau_pivot(ev, statut, vue, "n")
    t = groupes(ev, vue).copy()
    t["groupe"] = libelle_groupe(t, vue)
    base = t.pivot_table(index="groupe", columns="lundi", values="evalues", aggfunc="first")
    base = base.reindex(index=ordre_groupes(t, vue), columns=ev.semaines)
    tot = ev.comptes[ev.comptes["niveau"] == "Tous niveaux"].set_index("lundi")["evalues"].reindex(ev.semaines)
    base.loc["TOTAL"] = tot.values
    base.columns = pct.columns
    out = pct.copy().astype(object)
    for i in pct.index:
        for c in pct.columns:
            v = pct.at[i, c]
            out.at[i, c] = "—" if pd.isna(v) else f"{v * 100:.0f} % ({int(n.at[i, c])}/{int(base.at[i, c])})"
    return out


def evolution_texte(ev: Evolution, statut: str, vue: str) -> pd.DataFrame:
    """Première et dernière semaine disponibles et écart en points, par groupe."""
    p = tableau_pivot(ev, statut, vue, "pct")
    lignes = []
    for g, r in p.iterrows():
        v = r.dropna()
        if len(v) == 0:
            continue
        lignes.append({"Groupe": g, "Première semaine": v.index[0], "Première valeur": v.iloc[0],
                       "Dernière semaine": v.index[-1], "Dernière valeur": v.iloc[-1],
                       "Écart (points)": (v.iloc[-1] - v.iloc[0]) * 100 if len(v) > 1 else np.nan})
    return pd.DataFrame(lignes)


# --- Seuils de lecture des courbes --------------------------------------------------------------
# À risque : objectif < 40 % · À surveiller et Engagé : objectif > 30 %
SEUILS = {cfg.RISQUE: ("max", cfg.OBJECTIF_RISQUE_MAX), cfg.SURVEILLER: ("min", cfg.OBJECTIF_ENGAGE_MIN),
          cfg.ENGAGE: ("min", cfg.OBJECTIF_ENGAGE_MIN)}


def seuil(statut: str) -> tuple[str, float]:
    return SEUILS[statut]


def objectif_atteint(statut: str, pct) -> bool | None:
    if pd.isna(pct):
        return None
    sens, v = SEUILS[statut]
    return bool(pct < v) if sens == "max" else bool(pct > v)


def aujourd_hui() -> date:
    return datetime.now().date()


__all__ = ["date_dans_nom", "date_dans_colonne", "lundi", "libelle_semaine", "analyser_semaines",
           "tableau_pivot", "tableau_detail", "evolution_texte", "ordre_niveau", "libelle_date", "seuil", "objectif_atteint"]
