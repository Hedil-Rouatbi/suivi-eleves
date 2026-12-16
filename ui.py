"""Éléments partagés par les pages : import d'un fichier avec correspondance des colonnes, cartes chiffres."""

import streamlit as st

from core.importation import champs_manquants, detecter_colonnes, lire_fichier

AUCUNE = "— Non disponible —"


@st.cache_data(show_spinner=False, max_entries=64)
def lire(contenu: bytes, nom: str):
    return lire_fichier(contenu, nom)


def colonnes(df, champs, cle, ouvert=False):
    """Aperçu + listes déroulantes de correspondance des colonnes. Retourne (mapping, prêt)."""
    detecte = detecter_colonnes(df, champs)
    mapping = {}
    with st.expander(f"{len(df)} lignes · aperçu et colonnes", expanded=ouvert or bool(champs_manquants(detecte, champs))):
        st.dataframe(df.head(5), hide_index=True, width="stretch")
        options = [AUCUNE] + list(df.columns)
        cols = st.columns(2)
        for k, (champ, info) in enumerate(champs.items()):
            d = detecte.get(champ)
            choix = cols[k % 2].selectbox(info["libelle"], options, index=options.index(d) if d in options else 0,
                                          key=f"m_{cle}_{champ}")
            mapping[champ] = None if choix == AUCUNE else choix
    manque = champs_manquants(mapping, champs)
    if manque:
        st.warning("Colonnes à associer : " + ", ".join(manque))
    return mapping, not manque


def importer(titre, cle, champs):
    f = st.file_uploader(titre, type=["xlsx", "xls", "csv"], key=f"f_{cle}")
    if f is None:
        return None
    try:
        df = lire(f.getvalue(), f.name)
    except Exception as exc:
        st.error(f"Lecture impossible : {exc}")
        return None
    mapping, ok = colonnes(df, champs, cle)
    return df, mapping, f.name, ok


def kpi(col, label, valeur, sous, couleur):
    col.markdown(f'<div class="kpi" style="--c:{couleur}"><div class="l">{label}</div>'
                 f'<div class="v">{valeur}</div><div class="s">{sous}</div></div>', unsafe_allow_html=True)
