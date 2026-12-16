"""Analyse 2 — Évolution par semaine : plusieurs fichiers d'engagement, un par semaine."""

from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from core import config as cfg
from core import graphiques_hebdo as gh
from core.hebdo import (analyser_semaines, date_dans_colonne, date_dans_nom, evolution_texte, libelle_semaine,
                        lundi, tableau_detail, tableau_pivot)
from core.importation import champs_manquants, detecter_colonnes
from core.rapport_hebdo import generer_excel, generer_pdf
from ui import AUCUNE, kpi, lire

st.title("Évolution par semaine")
st.caption("Importez les fichiers d'engagement de plusieurs semaines (un fichier par semaine, sans limite). "
           "Les pourcentages sont calculés sur les élèves évalués de chaque section.")

fichiers = st.file_uploader("Fichiers d'engagement (Excel ou CSV)", type=["xlsx", "xls", "csv"],
                            accept_multiple_files=True, key="f_hebdo")
if not fichiers:
    st.info("Astuce : mettez la date dans le nom du fichier (ex. « fiches-eleves_2026-10-13.xlsx ») pour que "
            "la semaine soit reconnue automatiquement. Sinon, la date la plus récente de la colonne "
            "« Dernière activité » est utilisée. Vous pourrez toujours la corriger.")
    st.stop()

# --- Lecture et date de chaque fichier --------------------------------------------------------
lus, erreurs = [], []
for f in fichiers:
    try:
        df = lire(f.getvalue(), f.name)
    except Exception as exc:
        erreurs.append(f"« {f.name} » : lecture impossible ({exc}).")
        continue
    m = detecter_colonnes(df, cfg.CHAMPS_HEBDO)
    d_nom = date_dans_nom(f.name)
    d_col = date_dans_colonne(df[m["date"]]) if m.get("date") else None
    lus.append({"nom": f.name, "df": df, "mapping": m, "date": d_nom or d_col,
                "source": "nom du fichier" if d_nom else ("Dernière activité" if d_col else "à saisir")})
lus.sort(key=lambda x: (x["date"] is None, x["date"] or datetime.max.date(), x["nom"]))
for e in erreurs:
    st.error(e)
if not lus:
    st.stop()

# Correspondance des colonnes : réglée sur le premier fichier, appliquée à tous ceux qui ont les mêmes colonnes
with st.expander("Colonnes utilisées", expanded=False):
    ref = lus[0]
    st.caption(f"Réglage à partir de « {ref['nom']} » ; appliqué aux fichiers qui ont les mêmes colonnes.")
    options = [AUCUNE] + list(ref["df"].columns)
    cols = st.columns(2)
    mapping_ref = {}
    for k, (champ, info) in enumerate(cfg.CHAMPS_HEBDO.items()):
        d = ref["mapping"].get(champ)
        choix = cols[k % 2].selectbox(info["libelle"], options, index=options.index(d) if d in options else 0,
                                      key=f"mh_{champ}")
        mapping_ref[champ] = None if choix == AUCUNE else choix
for x in lus:
    if all(c is None or c in x["df"].columns for c in mapping_ref.values()):
        x["mapping"] = mapping_ref

st.subheader("Fichiers et semaines")
st.caption("Vérifiez la date de chaque fichier ; corrigez-la si besoin (double-clic sur la date).")
table = pd.DataFrame({
    "Fichier": [x["nom"] for x in lus],
    "Date": [x["date"] for x in lus],
    "Date trouvée dans": [x["source"] for x in lus],
    "Lignes": [len(x["df"]) for x in lus],
})
edit = st.data_editor(table, hide_index=True, width="stretch", disabled=["Fichier", "Date trouvée dans", "Lignes"],
                      column_config={"Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY")},
                      key="dates_hebdo")
for x, d in zip(lus, edit["Date"]):
    x["date"] = None if pd.isna(d) else pd.Timestamp(d).date()

problemes = []
for x in lus:
    if x["date"] is None:
        problemes.append(f"« {x['nom']} » : date manquante.")
    manq = champs_manquants(x["mapping"], cfg.CHAMPS_HEBDO)
    if manq:
        problemes.append(f"« {x['nom']} » : colonnes à associer : {', '.join(manq)}.")
    elif not x["mapping"].get("statut") and not x["mapping"].get("score"):
        problemes.append(f"« {x['nom']} » : colonne « Statut » introuvable.")
semaines = pd.Series([lundi(x["date"]) for x in lus if x["date"]])
doubles = semaines[semaines.duplicated(keep=False)].unique()
if len(doubles):
    st.warning("Plusieurs fichiers pour la même semaine (" + ", ".join(libelle_semaine(s) for s in doubles) +
               ") : seul le plus récent sera pris en compte.")
for p in problemes:
    st.error(p)

if st.button("Lancer l'analyse", type="primary", disabled=bool(problemes), icon=":material/play_arrow:",
             key="go_hebdo"):
    with st.spinner("Lecture des fichiers et comptage par section…"):
        try:
            st.session_state["ev"] = analyser_semaines(lus)
            st.session_state.pop("ev_pdf", None)
            st.session_state.pop("ev_xlsx", None)
        except ValueError as exc:
            st.error(str(exc))

ev = st.session_state.get("ev")
if ev is None:
    st.stop()

# --- Résultats ------------------------------------------------------------------------------------
st.divider()
tot = ev.comptes[ev.comptes["niveau"] == "Tous niveaux"].set_index("lundi").reindex(ev.semaines)
der, prem = tot.iloc[-1], tot.iloc[0]


def ecart(s):
    if len(tot) < 2:
        return ""
    v = (der[f"pct_{s}"] - prem[f"pct_{s}"]) * 100
    return f"{v:+.1f} pts depuis {ev.libelles[ev.semaines[0]]}".replace(".", ",")


k = st.columns(4)
kpi(k[0], "Semaines analysées", len(ev.semaines),
    f"{ev.libelles[ev.semaines[0]]} → {ev.libelles[ev.semaines[-1]]}", "#1F3A5F")
for col, s in zip(k[1:], (cfg.ENGAGE, cfg.SURVEILLER, cfg.RISQUE)):
    kpi(col, f"{s} · dernière semaine", f"{der[f'pct_{s}'] * 100:.1f} %".replace(".", ","),
        f"{int(der[f'n_{s}'])} élèves · {ecart(s)}", cfg.COULEUR_STATUT[s])

st.write("")
c1, c2, c3 = st.columns([1.2, 1, 1.4])
statut = c1.segmented_control("Statut", cfg.STATUTS[::-1], default=cfg.RISQUE, key="h_statut") or cfg.RISQUE
vue_lib = c2.segmented_control("Regrouper par", ["Section", "Niveau"], default="Section", key="h_vue") or "Section"
vue = "sections" if vue_lib == "Section" else "niveaux"
groupes_dispo = [g for g in tableau_pivot(ev, statut, vue).index if g != "TOTAL"]
selection = c3.multiselect("Afficher seulement", groupes_dispo, placeholder="Toutes", key=f"h_sel_{vue}")

jour = f"{datetime.now():%Y-%m-%d}"
b1, b2, _ = st.columns([1, 1, 2])
with b1:
    if "ev_pdf" not in st.session_state:
        if st.button("Préparer le rapport PDF", icon=":material/picture_as_pdf:", width="stretch", key="h_pdf"):
            with st.spinner("Création du rapport…"):
                st.session_state["ev_pdf"] = generer_pdf(ev)
            st.rerun()
    else:
        st.download_button("Télécharger le rapport PDF", st.session_state["ev_pdf"], f"evolution_semaines_{jour}.pdf",
                           "application/pdf", type="primary", icon=":material/download:", width="stretch")
with b2:
    if "ev_xlsx" not in st.session_state:
        st.session_state["ev_xlsx"] = generer_excel(ev)
    st.download_button("Télécharger les tableaux (Excel)", st.session_state["ev_xlsx"], f"evolution_semaines_{jour}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/table_view:", width="stretch")

t_courbes, t_trois, t_tableau, t_heat, t_ens, t_fich = st.tabs(
    ["Courbes", "3 statuts par section", "Tableau", "Heatmap", "Ensemble des élèves", "Fichiers"])
with t_courbes:
    st.caption("Ligne pointillée : objectif (" + (f"moins de {cfg.seuil_txt(cfg.OBJECTIF_RISQUE_MAX)}"
               if statut == cfg.RISQUE else f"plus de {cfg.seuil_txt(cfg.OBJECTIF_ENGAGE_MIN)}") + ").")
    fig = gh.courbes(ev, statut, vue, selection or None)
    if fig is not None:
        st.pyplot(fig, width="content")
        plt.close(fig)
with t_trois:
    st.caption("Chaque section a son graphique : À risque, À surveiller et Engagé semaine par semaine. "
               f"Lignes pointillées : objectif à risque < {cfg.seuil_txt(cfg.OBJECTIF_RISQUE_MAX)} (rouge) et "
               f"à surveiller / engagés > {cfg.seuil_txt(cfg.OBJECTIF_ENGAGE_MIN)} (gris). "
               "✓ / ✗ : objectif atteint ou non à la dernière date.")
    for titre, liste_g in gh.paquets_groupes(ev, vue):
        if selection:
            liste_g = [g for g in liste_g if g in selection]
        if not liste_g:
            continue
        fig = gh.trois_statuts_groupes(ev, vue, liste_g, titre if vue == "sections" else "Par niveau")
        if fig is not None:
            st.pyplot(fig, width="content")
            plt.close(fig)
with t_tableau:
    st.caption(f"% d'élèves « {statut} » — entre parenthèses : élèves {statut.lower()} / élèves évalués.")
    t = tableau_detail(ev, statut, vue)
    if selection:
        t = t.loc[[g for g in t.index if g in selection] + ["TOTAL"]]
    st.dataframe(t, width="stretch", height=36 * (len(t) + 1) + 3)
    e = evolution_texte(ev, statut, vue)
    if len(ev.semaines) > 1 and not e.empty:
        if selection:
            e = e[e["Groupe"].isin(selection + ["TOTAL"])]
        st.caption("Écart entre la première et la dernière semaine (points de pourcentage)")
        st.dataframe(e.assign(**{"Première valeur": e["Première valeur"] * 100, "Dernière valeur": e["Dernière valeur"] * 100}),
                     hide_index=True, width="stretch", column_config={
                         "Première valeur": st.column_config.NumberColumn(format="%.0f %%"),
                         "Dernière valeur": st.column_config.NumberColumn(format="%.0f %%"),
                         "Écart (points)": st.column_config.NumberColumn(format="%+.1f")})
with t_heat:
    fig = gh.heatmap(ev, statut, vue)
    if fig is not None:
        st.pyplot(fig, width="content")
        plt.close(fig)
with t_ens:
    for f in (gh.trois_statuts, gh.repartition_semaines):
        fig = f(ev)
        if fig is not None:
            st.pyplot(fig, width="content")
            plt.close(fig)
with t_fich:
    st.dataframe(ev.fichiers, hide_index=True, width="stretch",
                 column_config={"Date": st.column_config.DateColumn(format="DD/MM/YYYY")})
