"""Préparation des deux fichiers, traitement des doublons et rapprochement des élèves.

Règles explicites :
- Identifiant unique utilisé en priorité ; à défaut, nom normalisé + niveau/section ;
  à défaut, nom normalisé seul, uniquement s'il est unique dans les deux fichiers.
- Doublon identique (mêmes valeurs) : une seule ligne conservée, signalée.
- Doublon contradictoire (valeurs différentes) : aucune ligne n'est choisie arbitrairement ;
  les valeurs concernées sont laissées vides et l'élève est signalé.
- Une donnée manquante reste manquante : elle n'est jamais convertie en 0 ou en absence.
"""

import pandas as pd

from core.nettoyage import (cle_nom, cle_texte, harmoniser_libelles, nom_affiche,
                                separer_niveau_section)

COLS_NUM_ENGAGEMENT = ["score", "temps_plateforme", "temps_maiprof", "connexions"]
COLS_NUM_LIVES = ["lives_proposes", "presences", "absences", "replays"]


def _anomalie(liste, type_, fichier, ligne, detail=""):
    liste.append({"Type": type_, "Fichier": fichier, "Élève": ligne.get("nom_affiche", ""),
                  "Identifiant": ligne.get("id", ""), "Détail": detail})


def preparer(df: pd.DataFrame, mapping: dict, colonnes_num: list[str], fichier: str, anomalies: list) -> pd.DataFrame:
    """Renomme les colonnes associées, nettoie les textes et convertit les nombres de façon contrôlée."""
    out = pd.DataFrame(index=df.index)
    for champ, col in mapping.items():
        out[champ] = df[col] if col else pd.NA
    out["ligne_source"] = df.index + 2  # n° de ligne tel qu'affiché dans Excel (en-tête = ligne 1)

    out["id"] = out["id"].map(lambda v: "" if pd.isna(v) else str(v).strip())
    out["nom_affiche"] = out["nom"].map(nom_affiche)
    out["cle_nom"] = out["nom"].map(cle_nom)

    # Niveau / section : colonne niveau séparée, sinon extrait de la colonne section
    if mapping.get("niveau"):
        out["niveau"] = out["niveau"].map(nom_affiche)
        out["section"] = out["section"].map(nom_affiche)
    else:
        decoupe = out["section"].map(separer_niveau_section)
        out["niveau"] = decoupe.map(lambda t: t[0])
        out["section"] = decoupe.map(lambda t: t[1])
    out["niveau"] = harmoniser_libelles(out["niveau"].replace("", pd.NA))
    out["section"] = harmoniser_libelles(out["section"].replace("", pd.NA))

    for col in colonnes_num:
        brut = out[col]
        texte = brut.astype("string").str.strip().str.replace(",", ".", regex=False)
        valeurs = pd.to_numeric(texte, errors="coerce")
        invalides = brut.notna() & (texte != "") & valeurs.isna()
        for idx in out.index[invalides]:
            _anomalie(anomalies, "Valeur non numérique ignorée", fichier, out.loc[idx],
                      f"{col} = « {brut[idx]} » (ligne {out.loc[idx, 'ligne_source']})")
        out[col] = valeurs

    sans_identite = (out["id"] == "") & (out["cle_nom"] == "")
    for idx in out.index[sans_identite]:
        _anomalie(anomalies, "Ligne sans nom ni identifiant ignorée", fichier, out.loc[idx],
                  f"ligne {out.loc[idx, 'ligne_source']}")
    return out[~sans_identite].copy()


def _cle_eleve(df: pd.DataFrame) -> pd.Series:
    """Clé de dédoublonnage : identifiant si présent, sinon nom normalisé + niveau + section."""
    secours = df["cle_nom"] + "|" + df["niveau"].map(cle_texte) + "|" + df["section"].map(cle_texte)
    return df["id"].where(df["id"] != "", "NOM:" + secours)


def traiter_doublons(df: pd.DataFrame, colonnes_num: list[str], fichier: str, anomalies: list) -> pd.DataFrame:
    df = df.copy()
    df["cle_eleve"] = _cle_eleve(df)
    df["doublon_conflit"] = False
    a_garder = []
    for cle, groupe in df.groupby("cle_eleve", sort=False):
        premiere = groupe.index[0]
        if len(groupe) == 1:
            a_garder.append(premiere)
            continue
        lignes = ", ".join(str(x) for x in groupe["ligne_source"])
        valeurs = groupe[colonnes_num + ["cle_nom", "niveau", "section"]].astype("string").fillna("∅")
        if (valeurs.nunique() <= 1).all():
            _anomalie(anomalies, "Doublon identique (1 ligne conservée)", fichier, groupe.iloc[0],
                      f"lignes {lignes}")
        else:
            differentes = [c for c in colonnes_num if valeurs[c].nunique() > 1]
            _anomalie(anomalies, "Doublon contradictoire (valeurs non retenues)", fichier, groupe.iloc[0],
                      f"lignes {lignes} ; valeurs différentes : {', '.join(differentes) or 'nom/section'}")
            df.loc[premiere, differentes] = pd.NA
            df.loc[premiere, "doublon_conflit"] = True
        a_garder.append(premiere)
    return df.loc[a_garder].reset_index(drop=True)


def _index_unique(df: pd.DataFrame, cle: pd.Series) -> dict:
    """Clé -> index, en ne gardant que les clés présentes une seule fois."""
    comptes = cle.value_counts()
    return {k: i for i, k in cle.items() if k and comptes[k] == 1}


def rapprocher(eng: pd.DataFrame, lives: pd.DataFrame, anomalies: list,
               autoriser_nom: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Associe à chaque élève du fichier engagement sa ligne du fichier lives.

    Retourne (détail par élève du fichier engagement, élèves présents uniquement dans le fichier lives).
    `autoriser_nom=False` interdit tout rapprochement par le nom (identifiant uniquement).
    """
    par_id = _index_unique(lives, lives["id"])
    lives_section = lives["cle_nom"] + "|" + lives["niveau"].map(cle_texte) + "|" + lives["section"].map(cle_texte)
    par_nom_section = _index_unique(lives, lives_section)
    par_nom = _index_unique(lives, lives["cle_nom"])
    noms_eng_uniques = set(_index_unique(eng, eng["cle_nom"]))

    correspondance, methode = [], []
    for _, e in eng.iterrows():
        idx, meth = None, "Non trouvé"
        if e["id"] and e["id"] in par_id:
            idx, meth = par_id[e["id"]], "Identifiant"
        elif autoriser_nom:  # rapprochement par nom validé par l'utilisateur
            # Pas d'identifiant exploitable : nom + niveau/section, puis nom seul s'il est unique
            k = e["cle_nom"] + "|" + cle_texte(e["niveau"]) + "|" + cle_texte(e["section"])
            if k in par_nom_section:
                idx, meth = par_nom_section[k], "Nom + section"
            elif e["cle_nom"] in par_nom and e["cle_nom"] in noms_eng_uniques:
                idx, meth = par_nom[e["cle_nom"]], "Nom seul"
        correspondance.append(idx)
        methode.append(meth)

    eng = eng.copy()
    eng["idx_lives"] = pd.array(correspondance, dtype="Int64")
    eng["rapprochement"] = methode

    l = lives.add_suffix("_lives")
    detail = eng.merge(l, how="left", left_on="idx_lives", right_index=True)

    # Contrôles de cohérence sur les élèves rapprochés
    for _, r in detail[detail["idx_lives"].notna()].iterrows():
        if r["cle_nom"] and r["cle_nom_lives"] and r["cle_nom"] != r["cle_nom_lives"]:
            _anomalie(anomalies, "Nom différent pour un même élève", "Les deux", r,
                      f"engagement « {r['nom_affiche']} » / lives « {r['nom_affiche_lives']} »")
        sec_e = cle_texte(r["niveau"]) + cle_texte(r["section"])
        sec_l = cle_texte(r["niveau_lives"]) + cle_texte(r["section_lives"])
        if sec_l and sec_e != sec_l:
            _anomalie(anomalies, "Section différente entre les fichiers", "Les deux", r,
                      f"engagement « {r['niveau']} {r['section']} » / lives « {r['niveau_lives']} {r['section_lives']} »")
        p, a, n = r["presences_lives"], r["absences_lives"], r["lives_proposes_lives"]
        if pd.notna(p) and pd.notna(a) and pd.notna(n) and p + a != n:
            _anomalie(anomalies, "Incohérence lives (présences + absences ≠ lives proposés)", "Lives", r,
                      f"{p:.0f} + {a:.0f} ≠ {n:.0f}")
        if pd.notna(p) and pd.notna(n) and p > n:
            _anomalie(anomalies, "Incohérence lives (présences > lives proposés)", "Lives", r, f"{p:.0f} > {n:.0f}")

    for _, r in detail[detail["idx_lives"].isna()].iterrows():
        _anomalie(anomalies, "Élève absent du fichier lives", "Engagement", r,
                  "aucune correspondance fiable (identifiant ou nom)")

    rapproches = set(detail["idx_lives"].dropna().astype(int))
    lives_seuls = lives.loc[~lives.index.isin(rapproches)].copy()
    return detail, lives_seuls
