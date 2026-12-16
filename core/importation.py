"""Lecture des fichiers exportés (Excel ou CSV) et détection des colonnes."""

import io

import pandas as pd

from core.nettoyage import cle_texte


def lire_fichier(contenu: bytes, nom_fichier: str) -> pd.DataFrame:
    """Lit un fichier Excel (première feuille) ou CSV (séparateur et encodage détectés).

    Toutes les colonnes sont lues comme texte : les conversions numériques sont faites
    plus tard, de façon contrôlée, pour signaler les valeurs invalides au lieu de les perdre.
    """
    nom = nom_fichier.lower()
    if nom.endswith((".xlsx", ".xlsm", ".xls")):
        df = pd.read_excel(io.BytesIO(contenu), dtype=str)
    elif nom.endswith(".csv"):
        df = None
        for encodage in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(contenu), sep=None, engine="python", dtype=str, encoding=encodage)
                break
            except UnicodeDecodeError:
                continue
        if df is None:
            raise ValueError("Encodage du fichier CSV non reconnu.")
    else:
        raise ValueError("Format non pris en charge : utilisez un fichier .xlsx, .xls ou .csv.")

    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all")                       # lignes entièrement vides
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]  # colonnes sans en-tête
    return df.reset_index(drop=True)


def detecter_colonnes(df: pd.DataFrame, champs: dict) -> dict:
    """Associe automatiquement chaque champ attendu à une colonne du fichier (ou None)."""
    cles = {col: cle_texte(col) for col in df.columns}
    resultat, deja_pris = {}, set()
    for champ, info in champs.items():
        alias = [cle_texte(a) for a in info["alias"]]
        trouve = None
        # 1) égalité exacte avec un alias, 2) alias contenu dans le nom de colonne
        for regle in (lambda c, a: c == a, lambda c, a: len(a) > 3 and a in c):
            for a in alias:
                trouve = next((col for col, c in cles.items() if col not in deja_pris and regle(c, a)), None)
                if trouve:
                    break
            if trouve:
                break
        resultat[champ] = trouve
        if trouve:
            deja_pris.add(trouve)
    return resultat


def champs_manquants(mapping: dict, champs: dict) -> list[str]:
    """Libellés des champs obligatoires non associés. L'ID ou le nom suffit pour identifier l'élève."""
    manquants = [info["libelle"] for c, info in champs.items() if info["requis"] and not mapping.get(c)
                 and c != "nom"]
    if not mapping.get("nom") and not mapping.get("id"):
        manquants.insert(0, "Nom ou identifiant de l'élève")
    return manquants
