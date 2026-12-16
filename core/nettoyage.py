"""Normalisation des textes : noms d'élèves, sections, niveaux, en-têtes de colonnes."""

import re
import unicodedata

import pandas as pd

from core import config as cfg


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def cle_texte(texte) -> str:
    """Clé de comparaison : minuscules, sans accents ni ponctuation, espaces simples."""
    if texte is None or (isinstance(texte, float) and pd.isna(texte)):
        return ""
    t = sans_accents(str(texte)).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


def cle_nom(nom) -> str:
    """Clé de rapprochement d'un nom : insensible aux accents, à la casse et à l'ordre des mots.

    "Ben Ali Sarra", "sarra  BEN-ALI" et "Sarra Ben Ali" donnent la même clé.
    """
    return " ".join(sorted(cle_texte(nom).split()))


def nom_affiche(nom) -> str:
    """Nom nettoyé pour l'affichage (espaces superflus retirés, casse d'origine conservée)."""
    if nom is None or (isinstance(nom, float) and pd.isna(nom)):
        return ""
    return " ".join(str(nom).split())


def separer_niveau_section(valeur) -> tuple[str, str]:
    """Sépare "BAC Économie et Gestion" en ("BAC", "Économie et Gestion")."""
    texte = nom_affiche(valeur)
    if not texte:
        return "", ""
    cle = cle_texte(texte)
    for niveau in cfg.NIVEAUX_CONNUS:
        cle_niv = cle_texte(niveau)
        if cle == cle_niv or cle.startswith(cle_niv + " "):
            nb_mots = len(niveau.split())
            reste = " ".join(texte.split()[nb_mots:])
            return niveau, (reste or cfg.SECTION_PAR_DEFAUT)
    return "", texte   # niveau non reconnu : la valeur entière reste dans "section"


def harmoniser_libelles(serie: pd.Series) -> pd.Series:
    """Unifie les variantes d'un même libellé ("Experimentales" / "Expérimentales").

    Pour chaque groupe de variantes identiques sans accents ni casse, on garde la plus
    accentuée (puis la plus fréquente).
    """
    valeurs = serie.dropna().astype(str)
    if valeurs.empty:
        return serie
    choix = {}
    for cle, groupe in valeurs.groupby(valeurs.map(cle_texte)):
        variantes = groupe.value_counts()
        meilleure = max(variantes.index,
                        key=lambda v: (sum(1 for c in v if ord(c) > 127), variantes[v], v[:1].isupper()))
        choix[cle] = meilleure
    return serie.map(lambda v: choix.get(cle_texte(v), v) if pd.notna(v) else v)
