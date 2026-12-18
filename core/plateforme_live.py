"""Analyse 3 — Plateforme × Live : chaque semaine, un fichier engagement + un fichier live.

Pour chaque semaine :
1. Les deux fichiers sont associés par la même période dans le nom (« …-7-14 »), sinon par leur date
   (même semaine, du lundi au dimanche).
2. Chaque élève du fichier engagement est retrouvé dans le fichier live (même méthode que
   l'analyse Live × engagement : identifiant, sinon nom + section validé).
3. Statut plateforme : colonne « Statut ». Présence live : présences / séances passées de la semaine.
   - Fort  : au moins 2/3 des lives · Moyen : entre 1/3 et 2/3 · Faible : au moins 1 live, moins de 1/3
   - Aucun live suivi : au moins 1 séance passée et 0 présence
   - Pas de live : 0 séance passée (l'élève n'est compté ni présent ni absent)
   - Live introuvable : élève absent du fichier live (jamais compté comme absent)
4. Profil croisé (statut × présence live), priorité et action : voir config.PROFILS_CROISES.

Le fichier live est lu comme celui de la semaine (export filtré sur la semaine), pas comme un cumul.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from itertools import combinations

import numpy as np
import pandas as pd

from core import config as cfg
from core.hebdo import date_dans_colonne, date_dans_nom, libelle_date, libelle_semaine, lundi
from core.suivi import analyser, cle_tri, live_disponible

# --- Règles élève ---------------------------------------------------------------------------


def niveau_live(trouve: bool, seances, presences) -> str:
    """Comparaison exacte en fractions : 2 présences sur 3 = 2/3 -> Fort ; 1 sur 3 -> Moyen.

    0 présence sur au moins 1 séance -> Aucun live suivi ; Faible implique donc au moins 1 présence.
    Une valeur vide n'est jamais un 0 : elle donne « Live introuvable ».
    """
    if not trouve or pd.isna(seances) or pd.isna(presences):
        return cfg.LIVE_INCONNU
    if seances <= 0:
        return cfg.LIVE_AUCUN
    if presences <= 0:
        return cfg.LIVE_ZERO
    r = Fraction(int(presences), int(seances))
    if r >= cfg.SEUIL_POSITIF:
        return cfg.LIVE_FORT
    return cfg.LIVE_FAIBLE if r < cfg.SEUIL_RISQUE_NEGATIF else cfg.LIVE_MOYEN


def niveau_txt(txt) -> str | None:
    """Niveau live d'un texte « présences/séances » (« 0/3 » -> Aucun live suivi) ; None sinon."""
    if not isinstance(txt, str) or "/" not in txt:
        return None
    try:
        p, s = (int(x) for x in txt.split("/"))
    except ValueError:
        return None
    return niveau_live(True, s, p) if s > 0 else None


def nom_niveau_live(niv: str) -> str:
    """Nom de colonne : « Live fort », « Live faible », « Aucun live suivi », « Pas de live »."""
    return f"Live {niv.lower()}" if niv in (cfg.LIVE_FORT, cfg.LIVE_MOYEN, cfg.LIVE_FAIBLE) else niv


def profil(statut: str, niv: str, replays=None) -> tuple[str, str, str]:
    """(libellé du profil, priorité P1/P2/P3 ou "", action suggérée)."""
    if statut == cfg.RISQUE and niv == cfg.LIVE_ZERO and pd.notna(replays) and replays > 0:
        return (cfg.PROFILS_CROISES[(statut, niv)][0], *cfg.DOUBLE_AVEC_REPLAY)
    if statut not in cfg.STATUTS:
        return ("Non évalué", "", "")
    if niv == cfg.LIVE_AUCUN:
        return cfg.PROFIL_SANS_LIVE
    if niv == cfg.LIVE_INCONNU:
        return cfg.PROFIL_LIVE_INCONNU
    return cfg.PROFILS_CROISES[(statut, niv)]


# --- Fichiers et semaines ------------------------------------------------------------------------


def date_fichier(nom: str, df: pd.DataFrame, col_date: str | None) -> tuple[date | None, str]:
    """Date dans le nom du fichier, sinon date la plus récente de la colonne indiquée."""
    d = date_dans_nom(nom)
    if d:
        return d, "nom du fichier"
    d = date_dans_colonne(df[col_date]) if col_date and col_date in df.columns else None
    return (d, f"colonne « {col_date} »") if d else (None, "à saisir")


_RE_ANNEE = re.compile(r"(?<!\d)20\d{2}(?!\d)")
_RE_PERIODE = re.compile(r"(?<!\d)(\d{1,2})\s*(?:[-_.]|au|à)\s*(\d{1,2})(?!\d)", re.IGNORECASE)

ETAT_PERIODE = "Apparié (même période dans le nom)"
ETAT_SEMAINE = "Apparié (même semaine)"


def periode_dans_nom(nom: str) -> tuple | None:
    """Période « 7-14 », « 30-06 », « 23 au 30 »… du nom de fichier (dernière trouvée), sans les années.

    « fiches-eleves-7-14.xlsx » -> (7, 14) ; « eleves-seances-live-30-6.xlsx » -> (30, 6) ; « fiches.xlsx » -> None.
    """
    base = re.sub(r"\.[A-Za-z0-9]+$", "", str(nom))
    base = _RE_ANNEE.sub(" ", base)
    trouves = _RE_PERIODE.findall(base)
    if not trouves:
        return None
    a, b = trouves[-1]
    return int(a), int(b)


def apparier(eng: list[dict], live: list[dict]) -> tuple[list[dict], pd.DataFrame]:
    """Associe chaque fichier engagement à un fichier live.

    1. Même période dans le nom (ex. « fiches-eleves-7-14 » et « eleves-seances-live-7-14 »), si cette période
       est unique de chaque côté. Semaine = lundi de la date du fichier engagement (sinon du live).
    2. Fichiers restants : même semaine (lundi) d'après leur date ; même type en double : le plus récent.
    3. Une seule paire par semaine : la plus récente est gardée, les autres sont signalées comme ignorées.

    Chaque élément : {"nom", "df", "mapping", "date"}. Retourne (semaines appariées, tableau de contrôle).
    """
    ignores, candidates = [], []

    # 1. Même période dans le nom
    def par_periode(liste):
        out = {}
        for f in liste:
            p = periode_dans_nom(f["nom"])
            if p:
                out.setdefault(p, []).append(f)
        return out

    pe, pl_ = par_periode(eng), par_periode(live)
    pris = set()
    for per in pe:
        if len(pe[per]) == 1 and len(pl_.get(per, [])) == 1:
            fe, fl = pe[per][0], pl_[per][0]
            d = fe["date"] or fl["date"]
            if d is None:
                continue
            candidates.append({"lundi": lundi(d), "date": d, "eng": fe, "live": fl, "etat": ETAT_PERIODE})
            pris.update({id(fe), id(fl)})

    # 2. Même semaine d'après les dates
    def par_semaine(liste):
        out = {}
        for f in sorted([x for x in liste if x["date"]], key=lambda x: (x["date"], x["nom"])):
            lun = lundi(f["date"])
            if lun in out:
                ignores.append(out[lun]["nom"])
            out[lun] = f
        sans_date = [x for x in liste if not x["date"]]
        return out, sans_date

    e, e_sans = par_semaine([x for x in eng if id(x) not in pris])
    l, l_sans = par_semaine([x for x in live if id(x) not in pris])
    seuls = []                                      # (lundi ou None, fichier engagement, fichier live)
    for lun in sorted(set(e) | set(l)):
        fe, fl = e.get(lun), l.get(lun)
        if fe and fl:
            candidates.append({"lundi": lun, "date": fe["date"], "eng": fe, "live": fl, "etat": ETAT_SEMAINE})
        else:
            seuls.append((lun, fe, fl))
    seuls += [(None, f, None) for f in e_sans] + [(None, None, f) for f in l_sans]

    # 3. Une seule paire par semaine : la plus récente
    gardees = {}
    for p in sorted(candidates, key=lambda x: (x["date"], x["eng"]["nom"])):
        if p["lundi"] in gardees:
            ancienne = gardees[p["lundi"]]
            ignores += [ancienne["eng"]["nom"], ancienne["live"]["nom"]]
        gardees[p["lundi"]] = p
    paires = [gardees[k] for k in sorted(gardees)]

    # Tableau de contrôle
    lignes = []
    for p in paires:
        lignes.append((p["lundi"], {"Semaine": libelle_semaine(p["lundi"]), "Fichier engagement": p["eng"]["nom"],
                                    "Date engagement": p["eng"]["date"], "Fichier live": p["live"]["nom"],
                                    "Date live": p["live"]["date"], "État": p["etat"]}))
    for lun, fe, fl in seuls:
        lignes.append((lun, {"Semaine": libelle_semaine(lun) if lun else "date inconnue",
                             "Fichier engagement": fe["nom"] if fe else "—",
                             "Date engagement": fe["date"] if fe else None,
                             "Fichier live": fl["nom"] if fl else "—", "Date live": fl["date"] if fl else None,
                             "État": "Fichier live manquant" if fe else "Fichier engagement manquant"}))
    lignes.sort(key=lambda x: (x[0] is None, x[0] or date.min))
    ctrl = pd.DataFrame([x[1] for x in lignes], columns=["Semaine", "Fichier engagement", "Date engagement",
                                                         "Fichier live", "Date live", "État"])
    ctrl.attrs["ignores"] = ignores
    return paires, ctrl


def fichiers_live_identiques(paires: list[dict]) -> list[tuple[str, str]]:
    """Couples de fichiers live au contenu identique (souvent : export non filtré sur la semaine)."""
    groupes_hash = {}
    for p in paires:
        df = p["live"]["df"]
        try:
            h = (tuple(df.columns.astype(str)), int(pd.util.hash_pandas_object(df, index=False).sum()))
        except TypeError:
            continue
        groupes_hash.setdefault(h, []).append(p["live"]["nom"])
    return [c for noms in groupes_hash.values() for c in combinations(noms, 2)]


def semble_cumule(pl: "PlateformeLive", min_eleves: int = 10, part: float = 0.95, facteur: float = 1.5) -> bool:
    """Vrai si les « séances passées » semblent cumulées depuis le début plutôt que filtrées sur la semaine.

    Sur au moins 2 semaines et `min_eleves` élèves : les séances de `part` des élèves ne baissent jamais
    d'une semaine à l'autre ET le total de la dernière semaine vaut au moins `facteur` fois la première.
    """
    el = pl.eleves
    if len(pl.semaines) < 2 or el.empty:
        return False
    t = el.pivot_table(index="cle_eleve", columns="lundi", values="seances_passees", aggfunc="max")
    t = t.reindex(columns=pl.semaines)
    t = t[t.notna().sum(axis=1) >= 2]
    if len(t) < min_eleves:
        return False
    jamais_baisse = t.apply(lambda r: bool((r.dropna().diff().dropna() >= 0).all()), axis=1)
    if jamais_baisse.mean() < part:
        return False
    premiere, derniere = t[pl.semaines[0]].sum(), t[pl.semaines[-1]].sum()
    return bool(premiere > 0 and derniere >= facteur * premiere)


# --- Analyse ---------------------------------------------------------------------------------------


@dataclass
class PlateformeLive:
    semaines: list                 # lundis, triés
    libelles: dict                 # lundi -> « 14/12/2026 » (date du fichier engagement)
    eleves: pd.DataFrame           # une ligne par élève et par semaine
    comptes: pd.DataFrame          # semaine × niveau × section : indicateurs plateforme et live
    matrices: pd.DataFrame         # semaine × niveau × section × statut × niveau live : effectifs
    anomalies: pd.DataFrame
    fichiers: pd.DataFrame
    infos: dict = field(default_factory=dict)


COLONNES_ELEVES = ["lundi", "cle_eleve", "id", "nom_affiche", "niveau", "section", "statut", "score",
                   "temps_plateforme", "connexions", "seances_passees", "presences", "absences", "replays",
                   "derniere_seance", "taux_presence", "trouve_lives", "niveau_live", "venu", "profil",
                   "priorite", "action"]


def analyser_semaines(paires: list[dict], autoriser_nom: bool = False, controle: pd.DataFrame | None = None
                      ) -> PlateformeLive:
    """`paires` : sortie de `apparier`. Lève ValidationRequise si l'identifiant commun manque."""
    if not paires:
        raise ValueError("Aucune semaine complète : il faut, pour une même semaine, un fichier engagement "
                         "ET un fichier live.")
    blocs, anomalies = [], []
    for p in paires:
        fe, fl = p["eng"], p["live"]
        res = analyser(fe["df"], fe["mapping"], fl["df"], fl["mapping"], autoriser_nom=autoriser_nom,
                       noms_fichiers=(fe["nom"], fl["nom"]))
        d = res.detail.copy()
        d["lundi"] = p["lundi"]
        d["replays"] = d.get("replays_lives", np.nan)
        d["derniere_seance"] = d.get("derniere_seance_lives", pd.NA)
        for c in ("temps_plateforme", "connexions", "score"):
            if c not in d:
                d[c] = np.nan
        d["niveau_live"] = [niveau_live(t, s, pr) for t, s, pr in
                            zip(d["trouve_lives"], d["seances_passees"], d["presences"])]
        d["venu"] = [bool(pr > 0) if live_disponible(s, pr) else pd.NA for s, pr in
                     zip(d["seances_passees"], d["presences"])]
        pr = [profil(st, nv, rp) for st, nv, rp in zip(d["statut"], d["niveau_live"], d["replays"])]
        d["profil"], d["priorite"], d["action"] = zip(*pr) if pr else ([], [], [])
        blocs.append(d.reindex(columns=COLONNES_ELEVES))
        a = res.anomalies.copy()
        a.insert(0, "Semaine", libelle_date(p["date"]))
        anomalies.append(a)

    el = pd.concat(blocs, ignore_index=True)
    el["niveau"] = el["niveau"].fillna("Non renseigné")
    el["section"] = el["section"].fillna("Non renseigné")
    semaines = sorted({p["lundi"] for p in paires})
    libelles = {p["lundi"]: libelle_date(p["date"]) for p in paires}

    lignes, mats = [], []
    niveaux_groupes = [
        (["lundi", "niveau", "section"], None),
        (["lundi", "niveau"], ("section", "Tout le niveau")),
        (["lundi"], None),
    ]
    for cles, extra in niveaux_groupes:
        for k, g in el.groupby(cles, sort=False):
            k = k if isinstance(k, tuple) else (k,)
            base = dict(zip(cles, k))
            if cles == ["lundi"]:
                base.update(niveau="Tous niveaux", section="Toutes sections")
            elif extra:
                base[extra[0]] = extra[1]
            lignes.append({**base, **indicateurs(g)})
            m = g[g["statut"].isin(cfg.STATUTS)].groupby(["statut", "niveau_live"]).size()
            for (st, nv), n in m.items():
                mats.append({**base, "statut": st, "niveau_live": nv, "n": int(n)})
    comptes = pd.DataFrame(lignes)
    matrices = pd.DataFrame(mats, columns=["lundi", "niveau", "section", "statut", "niveau_live", "n"])

    anom = pd.concat(anomalies, ignore_index=True) if anomalies else pd.DataFrame()
    return PlateformeLive(semaines=semaines, libelles=libelles, eleves=el, comptes=comptes, matrices=matrices,
                          anomalies=anom, fichiers=controle if controle is not None else pd.DataFrame(),
                          infos={"semaines": len(semaines), "eleves_derniere": int((el["lundi"] == semaines[-1]).sum())})


def indicateurs(g: pd.DataFrame) -> dict:
    """Indicateurs plateforme et live d'un groupe d'élèves (une semaine)."""
    ev = g[g["statut"].isin(cfg.STATUTS)]
    n = {s: int((ev["statut"] == s).sum()) for s in cfg.STATUTS}
    base = len(ev)
    avec_live = ev[ev["niveau_live"].isin(cfg.NIVEAUX_AVEC_LIVE)]
    seances = avec_live["seances_passees"].sum()
    pres = avec_live["presences"].sum()
    nl = {v: int((ev["niveau_live"] == v).sum()) for v in cfg.NIVEAUX_LIVE_TOUS}
    return {
        "evalues": base, **{f"n_{s}": v for s, v in n.items()},
        **{f"pct_{s}": (v / base if base else np.nan) for s, v in n.items()},
        "score_moyen": ev["score"].mean() if ev["score"].notna().any() else np.nan,
        "temps_moyen": ev["temps_plateforme"].mean() if ev["temps_plateforme"].notna().any() else np.nan,
        "avec_live": len(avec_live),
        "seances": float(seances), "presences": float(pres),
        "taux_presence": pres / seances if seances > 0 else np.nan,         # présences / séances (ensemble)
        "pct_venus": (avec_live["presences"] > 0).mean() if len(avec_live) else np.nan,  # venus au moins 1 fois
        "replays": float(avec_live["replays"].sum()) if avec_live["replays"].notna().any() else np.nan,
        **{f"live_{v}": c for v, c in nl.items()},
        "n_double": int(((ev["statut"] == cfg.RISQUE) & (ev["niveau_live"] == cfg.LIVE_ZERO)).sum()),
        "n_zero": int((ev["niveau_live"] == cfg.LIVE_ZERO).sum()),
        "pct_coherents": coherence(ev),
        "correlation": correlation(avec_live),
    }


_RANG_STATUT = {cfg.RISQUE: 0, cfg.SURVEILLER: 1, cfg.ENGAGE: 2}
_RANG_LIVE = {cfg.LIVE_ZERO: 0, cfg.LIVE_FAIBLE: 0, cfg.LIVE_MOYEN: 1, cfg.LIVE_FORT: 2}


def coherence(ev: pd.DataFrame) -> float:
    """Part des élèves « sur la diagonale » : à risque/faible ou aucun live, à surveiller/moyen, engagé/fort."""
    m = ev[ev["niveau_live"].isin(list(_RANG_LIVE))]
    if m.empty:
        return np.nan
    return float((m["statut"].map(_RANG_STATUT) == m["niveau_live"].map(_RANG_LIVE)).mean())


def correlation(avec_live: pd.DataFrame, minimum: int = 10) -> float:
    """Lien entre score plateforme et taux de présence (corrélation de Pearson, -1 à 1).

    Calculée seulement avec au moins `minimum` élèves et des valeurs qui varient.
    """
    x = avec_live[["score", "taux_presence"]].dropna()
    if len(x) < minimum or x["score"].nunique() < 2 or x["taux_presence"].nunique() < 2:
        return np.nan
    return float(x["score"].corr(x["taux_presence"]))


def lecture_correlation(r) -> str:
    if pd.isna(r):
        return "non calculable (trop peu d'élèves ou valeurs identiques)"
    a = abs(r)
    force = "très faible" if a < 0.1 else "faible" if a < 0.3 else "moyen" if a < 0.5 else "fort"
    sens = "plus un élève vient aux lives, plus son score plateforme tend à être haut" if r > 0 else \
        "les élèves qui viennent aux lives n'ont pas un meilleur score plateforme"
    return f"lien {force}" + (f" : {sens}" if a >= 0.1 else " : les deux varient presque indépendamment")


# --- Tableaux -------------------------------------------------------------------------------------

MESURES_PLATEFORME = {
    "Score moyen /100": ("score_moyen", 100),
    "% engagés": (f"pct_{cfg.ENGAGE}", 1),
    "% non à risque": ("pct_non_risque", 1),
}
MESURES_LIVE = {
    "Taux de présence (présences / séances)": "taux_presence",
    "% venus au moins une fois": "pct_venus",
}


def valeur_plateforme(comptes: pd.DataFrame, mesure: str) -> pd.Series:
    """Mesure plateforme ramenée sur 0–1 (même échelle que la présence live)."""
    col, div = MESURES_PLATEFORME[mesure]
    if col == "pct_non_risque":
        return 1 - comptes[f"pct_{cfg.RISQUE}"]
    return comptes[col] / div


def groupes(pl: PlateformeLive, vue: str, niveau: str | None = None) -> pd.DataFrame:
    c = pl.comptes
    if vue == "niveaux":
        return c[c["section"] == "Tout le niveau"]
    t = c[(c["section"] != "Tout le niveau") & (c["niveau"] != "Tous niveaux")]
    return t[t["niveau"] == niveau] if niveau else t


def libelle(t: pd.DataFrame, vue: str) -> pd.Series:
    return t["niveau"].astype(str) if vue == "niveaux" else t["niveau"].astype(str) + " · " + t["section"].astype(str)


def liste_groupes(pl: PlateformeLive, vue: str, niveau: str | None = None) -> list:
    t = groupes(pl, vue, niveau)
    u = t[["niveau", "section"]].drop_duplicates().sort_values(["niveau", "section"], key=cle_tri)
    return list(libelle(u, vue))


def niveaux(pl: PlateformeLive) -> list:
    u = pl.comptes[~pl.comptes["niveau"].isin(["Tous niveaux"])][["niveau"]].drop_duplicates()
    return list(u.sort_values("niveau", key=cle_tri)["niveau"])


def series(pl: PlateformeLive, vue: str, mesure_p: str, mesure_l: str, niveau: str | None = None) -> dict:
    """{groupe: (valeurs plateforme 0–1, valeurs live 0–1, élèves dernière semaine)} dans l'ordre des semaines."""
    t = groupes(pl, vue, niveau).copy()
    t["g"] = libelle(t, vue)
    t["vp"] = valeur_plateforme(t, mesure_p)
    t["vl"] = t[MESURES_LIVE[mesure_l]]
    out = {}
    for g in liste_groupes(pl, vue, niveau):
        x = t[t["g"] == g].set_index("lundi").reindex(pl.semaines)
        out[g] = (x["vp"].to_numpy(dtype=float), x["vl"].to_numpy(dtype=float),
                  int(x["evalues"].dropna().iloc[-1]) if x["evalues"].notna().any() else 0)
    return out


def total(pl: PlateformeLive, niveau: str | None = None) -> pd.DataFrame:
    """Indicateurs de l'ensemble (ou d'un niveau), une ligne par semaine."""
    c = pl.comptes
    t = c[c["niveau"] == "Tous niveaux"] if not niveau else c[(c["niveau"] == niveau) & (c["section"] == "Tout le niveau")]
    return t.set_index("lundi").reindex(pl.semaines)


def matrice(pl: PlateformeLive, lun, niveau: str | None = None, section: str | None = None) -> pd.DataFrame:
    """Lignes : statuts (engagé → à risque) ; colonnes : niveaux live ; valeurs : effectifs."""
    m = pl.matrices[pl.matrices["lundi"] == lun]
    if section:
        m = m[(m["niveau"] == niveau) & (m["section"] == section)]
    elif niveau:
        m = m[(m["niveau"] == niveau) & (m["section"] == "Tout le niveau")]
    else:
        m = m[m["niveau"] == "Tous niveaux"]
    p = m.pivot_table(index="statut", columns="niveau_live", values="n", aggfunc="sum", fill_value=0)
    p = p.reindex(index=cfg.STATUTS, columns=cfg.NIVEAUX_LIVE_TOUS, fill_value=0).astype(int)
    if p[cfg.LIVE_INCONNU].sum() == 0:
        p = p.drop(columns=cfg.LIVE_INCONNU)
    return p


def tableau_semaines(pl: PlateformeLive, vue: str, mesure_p: str, mesure_l: str) -> pd.DataFrame:
    """Lignes : sections (ou niveaux) + TOTAL ; colonnes : « date · Plateforme », « date · Live », écart."""
    data = series(pl, vue, mesure_p, mesure_l)
    t = total(pl)
    data["TOTAL"] = (valeur_plateforme(t, mesure_p).to_numpy(dtype=float),
                     t[MESURES_LIVE[mesure_l]].to_numpy(dtype=float), 0)
    lignes = {}
    for g, (vp, vl, _) in data.items():
        r = {}
        for i, s in enumerate(pl.semaines):
            r[(pl.libelles[s], "Plateforme")] = vp[i]
            r[(pl.libelles[s], "Live")] = vl[i]
        r[("Dernière semaine", "Écart live − plateforme (pts)")] = (vl[-1] - vp[-1]) * 100 \
            if not (np.isnan(vl[-1]) or np.isnan(vp[-1])) else np.nan
        lignes[g] = r
    out = pd.DataFrame.from_dict(lignes, orient="index")
    out.columns = pd.MultiIndex.from_tuples(out.columns)
    out.index.name = "Section" if vue == "sections" else "Niveau"
    return out


# --- Élèves ----------------------------------------------------------------------------------------


def tendance(taux: list) -> str:
    v = [x for x in taux if pd.notna(x)]
    if len(v) < 2:
        return "—"
    d = v[-1] - v[0]
    if d <= -cfg.ECART_TENDANCE:
        return "En baisse"
    if d >= cfg.ECART_TENDANCE:
        return "En hausse"
    return "Stable"


def _x_sur_y(p, s) -> str:
    if pd.isna(s):
        return "?"
    if s == 0:
        return "pas de live"
    return f"{int(p)}/{int(s)}" if pd.notna(p) else "?"


def liste_eleves(pl: PlateformeLive, lun=None) -> pd.DataFrame:
    """Une ligne par élève de la semaine `lun` (par défaut la dernière), avec son historique.

    Colonnes : priorité, élève, niveau, section, statut, profil, action, scores et lives par semaine,
    total live, tendance live, dernière séance (live ou replay), identifiant.
    """
    lun = lun or pl.semaines[-1]
    el = pl.eleves
    cur = el[el["lundi"] == lun].copy()
    hist = el[el["lundi"] <= lun]
    sem = [s for s in pl.semaines if s <= lun]
    lignes = []
    for _, r in cur.iterrows():
        h = hist[hist["cle_eleve"] == r["cle_eleve"]].set_index("lundi").reindex(sem)
        ligne = {
            "Priorité": r["priorite"], "Élève": r["nom_affiche"], "Niveau": r["niveau"], "Section": r["section"],
            "Statut plateforme": r["statut"], "Présence live": r["niveau_live"], "Profil": r["profil"],
            "Action suggérée": r["action"],
        }
        for s in sem:
            ligne[f"Score {pl.libelles[s]}"] = h.at[s, "score"] if s in h.index else np.nan
        for s in sem:
            ligne[f"Live {pl.libelles[s]}"] = _x_sur_y(h.at[s, "presences"], h.at[s, "seances_passees"])
        pres = h["presences"].where(h["seances_passees"] > 0)
        sea = h["seances_passees"].where(h["seances_passees"] > 0)
        ligne["Live total"] = f"{int(pres.sum())}/{int(sea.sum())}" if sea.notna().any() and sea.sum() > 0 else "—"
        ligne["Taux live"] = r["taux_presence"]
        ligne["Tendance live"] = tendance(list(h["taux_presence"]))
        ligne["Replays"] = r["replays"]
        ligne["Dernière séance (live ou replay)"] = r["derniere_seance"] if pd.notna(r["derniere_seance"]) else ""
        ligne["Identifiant"] = r["id"] or ""
        lignes.append(ligne)
    t = pd.DataFrame(lignes)
    if t.empty:
        return t
    ordre_p = {"P1": 0, "P2": 1, "P3": 2, "": 3}
    ordre_s = {cfg.RISQUE: 0, cfg.SURVEILLER: 1, cfg.ENGAGE: 2}
    t = t.assign(_p=t["Priorité"].map(ordre_p).fillna(3), _s=t["Statut plateforme"].map(ordre_s).fillna(3),
                 _t=t["Taux live"].fillna(9))
    return t.sort_values(["_p", "_s", "_t", "Élève"]).drop(columns=["_p", "_s", "_t"]).reset_index(drop=True)


# --- Cases de la matrice ---------------------------------------------------------------------------

# Ordre d'affichage des cases (annexe du PDF, Excel, application) : priorités d'abord.
ORDRE_CASES = [
    (cfg.RISQUE, cfg.LIVE_ZERO), (cfg.SURVEILLER, cfg.LIVE_ZERO), (cfg.RISQUE, cfg.LIVE_FAIBLE),
    (cfg.SURVEILLER, cfg.LIVE_FAIBLE), (cfg.RISQUE, cfg.LIVE_MOYEN),
    (cfg.RISQUE, cfg.LIVE_FORT), (cfg.SURVEILLER, cfg.LIVE_FORT), (cfg.SURVEILLER, cfg.LIVE_MOYEN),
    (cfg.ENGAGE, cfg.LIVE_FORT), (cfg.ENGAGE, cfg.LIVE_MOYEN), (cfg.ENGAGE, cfg.LIVE_FAIBLE),
    (cfg.ENGAGE, cfg.LIVE_ZERO),
    (cfg.RISQUE, cfg.LIVE_AUCUN), (cfg.SURVEILLER, cfg.LIVE_AUCUN), (cfg.ENGAGE, cfg.LIVE_AUCUN),
    (cfg.RISQUE, cfg.LIVE_INCONNU), (cfg.SURVEILLER, cfg.LIVE_INCONNU), (cfg.ENGAGE, cfg.LIVE_INCONNU),
]

COLONNES_CASE = ["Priorité", "Élève", "Identifiant", "Niveau", "Section", "Score", "Live semaine", "Replays",
                 "Dernière séance", "Profil", "Action suggérée"]


def libelle_case(statut: str, niv: str) -> str:
    """« À risque × live faible », « À risque × aucun live suivi », « Engagé × pas de live »."""
    return f"{statut} × " + nom_niveau_live(niv).lower()


def profil_case(statut: str, niv: str) -> tuple[str, str, str]:
    """(profil, priorité, action) de la case (sans l'exception « regarde des replays »)."""
    if niv == cfg.LIVE_AUCUN:
        return cfg.PROFIL_SANS_LIVE
    if niv == cfg.LIVE_INCONNU:
        return cfg.PROFIL_LIVE_INCONNU
    return cfg.PROFILS_CROISES[(statut, niv)]


def eleves_case(pl: PlateformeLive, lun, statut: str, niv: str, niveau: str | None = None,
                liste: pd.DataFrame | None = None) -> pd.DataFrame:
    """Élèves de la case (statut plateforme × présence live) de la semaine `lun`, filtrés sur le niveau.

    Même source que `matrice` : len(eleves_case(...)) == matrice(pl, lun, niveau).at[statut, niv].
    `liste` : sortie de `liste_eleves(pl, lun)` déjà calculée (évite de la recalculer pour chaque case).
    """
    t = liste_eleves(pl, lun) if liste is None else liste
    if t.empty:
        return pd.DataFrame(columns=COLONNES_CASE)
    t = t[(t["Statut plateforme"] == statut) & (t["Présence live"] == niv)]
    if niveau:
        t = t[t["Niveau"] == niveau]
    lib = pl.libelles[lun]
    out = pd.DataFrame({
        "Priorité": t["Priorité"], "Élève": t["Élève"], "Identifiant": t["Identifiant"], "Niveau": t["Niveau"],
        "Section": t["Section"], "Score": t[f"Score {lib}"], "Live semaine": t[f"Live {lib}"],
        "Replays": t["Replays"], "Dernière séance": t["Dernière séance (live ou replay)"], "Profil": t["Profil"],
        "Action suggérée": t["Action suggérée"],
    })
    ordre_p = {"P1": 0, "P2": 1, "P3": 2}
    out = out.assign(_p=out["Priorité"].map(ordre_p).fillna(3), _t=t["Taux live"].astype("float64"))
    out = out.sort_values(["_p", "_t", "Élève"], na_position="last", kind="stable")
    return out.drop(columns=["_p", "_t"]).reset_index(drop=True)


def cases(mat: pd.DataFrame) -> list[tuple[str, str, int]]:
    """Cases non vides de la matrice, dans l'ordre ORDRE_CASES : (statut, niveau live, effectif)."""
    return [(s, n, int(mat.at[s, n])) for s, n in ORDRE_CASES
            if s in mat.index and n in mat.columns and int(mat.at[s, n]) > 0]


__all__ = ["niveau_live", "niveau_txt", "nom_niveau_live", "profil", "date_fichier", "periode_dans_nom", "apparier", "fichiers_live_identiques",
           "semble_cumule", "analyser_semaines", "matrice", "series", "total",
           "tableau_semaines", "liste_eleves", "lecture_correlation", "MESURES_PLATEFORME", "MESURES_LIVE",
           "ORDRE_CASES", "COLONNES_CASE", "libelle_case", "profil_case", "eleves_case", "cases"]
