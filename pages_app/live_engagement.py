"""Analyse 1 — Live × engagement : statut (fichier élèves) croisé avec la présence aux lives.

Contenu identique à la version précédente de l'application.
"""

from datetime import datetime

import matplotlib.pyplot as plt
import streamlit as st

from core import config as cfg
from core.graphiques import CATALOGUE
from core.rapports import generer_excel, generer_pdf
from core.actions import Reglages, date_reference_auto, enrichir, liste_appels, table_appels, tableau_sections
from core.styles_tableaux import html as html_tableau, style_sections
from core.rapport_actions import EXPLICATIONS_SECTIONS, _clair, excel_appels, pdf_appels, pdf_sections
from core.suivi import ValidationRequise, analyser, cle_commune_fiable
from ui import importer, kpi

CATEGORIE_AIDE = {
    cfg.R_POS: "à risque, présent à au moins 2/3 des lives",
    cfg.R_INT: "à risque, présent entre 1/3 et 2/3 des lives",
    cfg.R_NEG: "à risque, présent à moins de 1/3 des lives",
    cfg.S_POS: "à surveiller, présent à au moins 2/3 des lives",
    cfg.S_NEG: "à surveiller, présent à moins de 2/3 des lives",
    cfg.R_MANQ: "à risque, données live introuvables", cfg.S_MANQ: "à surveiller, données live introuvables",
    cfg.ENGAGE: "engagé (pas de classification live)", cfg.NON_EVALUE: "pas encore évalué",
}

st.title("Live × engagement")
st.caption("Fichier élèves (statut) + fichier séances live : positifs, intermédiaires et négatifs selon la présence.")
c1, c2 = st.columns(2, gap="large")
with c1:
    eleves = importer("Fichier élèves (statut)", "eng", cfg.CHAMPS_ENGAGEMENT)
with c2:
    live = importer("Fichier séances live", "live", cfg.CHAMPS_LIVES)

pret = bool(eleves and live and eleves[3] and live[3])
par_nom = False
if pret and not cle_commune_fiable(eleves[0], eleves[1], live[0], live[1]):
    st.warning("Pas d'identifiant élève commun : les élèves seront recherchés par leur nom (et leur section). "
               "Les homonymes ne seront pas associés.")
    par_nom = st.checkbox("Rechercher les élèves par nom")
    pret = par_nom

if st.button("Lancer l'analyse", type="primary", disabled=not pret, icon=":material/play_arrow:"):
    with st.spinner("Recherche des élèves dans le fichier live et classement…"):
        try:
            st.session_state["res"] = analyser(eleves[0], eleves[1], live[0], live[1], autoriser_nom=par_nom,
                                               noms_fichiers=(eleves[2], live[2]))
            st.session_state.pop("pdf", None)
            st.session_state.pop("xlsx", None)
        except (ValueError, ValidationRequise) as exc:
            st.error(str(exc))

res = st.session_state.get("res")
if res is None:
    st.stop()

# --- Résultats -----------------------------------------------------------------------------
d = res.detail
n = {s: int((d["statut"] == s).sum()) for s in cfg.STATUTS}
cat = d["categorie"].value_counts()
st.divider()
k = st.columns(5)
kpi(k[0], "Élèves", res.infos["eleves"], f"{res.infos['trouves_live']} trouvés dans le fichier live", "#1F3A5F")
kpi(k[1], "Engagés", n[cfg.ENGAGE], "", cfg.COULEURS[cfg.ENGAGE])
kpi(k[2], "À surveiller", n[cfg.SURVEILLER],
    f"positifs {cat.get(cfg.S_POS, 0)} · négatifs {cat.get(cfg.S_NEG, 0)}", cfg.COULEURS[cfg.SURVEILLER])
kpi(k[3], "À risque", n[cfg.RISQUE],
    f"positifs {cat.get(cfg.R_POS, 0)} · interm. {cat.get(cfg.R_INT, 0)} · négatifs {cat.get(cfg.R_NEG, 0)}",
    cfg.COULEURS[cfg.RISQUE])
manq = cat.get(cfg.R_MANQ, 0) + cat.get(cfg.S_MANQ, 0)
kpi(k[4], "À vérifier", manq + cat.get(cfg.NON_EVALUE, 0),
    f"{manq} sans données live · {cat.get(cfg.NON_EVALUE, 0)} non évalués", cfg.COULEURS[cfg.NON_EVALUE])
if res.infos["lives_seuls"]:
    st.caption(f"{res.infos['lives_seuls']} élèves du fichier live n'existent pas dans le fichier élèves "
               "(pas de statut) : ils ne sont pas comptés.")

st.write("")
b1, b2, _ = st.columns([1, 1, 2])
jour = f"{datetime.now():%Y-%m-%d}"
with b1:
    if "pdf" not in st.session_state:
        if st.button("Préparer le rapport PDF", icon=":material/picture_as_pdf:", width="stretch"):
            with st.spinner("Création du rapport…"):
                st.session_state["pdf"] = generer_pdf(res)
            st.rerun()
    else:
        st.download_button("Télécharger le rapport PDF", st.session_state["pdf"], f"suivi_eleves_{jour}.pdf",
                           "application/pdf", type="primary", icon=":material/download:", width="stretch")
with b2:
    if "xlsx" not in st.session_state:
        st.session_state["xlsx"] = generer_excel(res)
    st.download_button("Télécharger les listes (Excel)", st.session_state["xlsx"], f"listes_eleves_{jour}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/table_view:", width="stretch")

# --- Réglages de la liste d'appels -------------------------------------------------------------
ref_auto = date_reference_auto(d)
with st.expander("Réglages de la liste d'appels (replays, inactivité, date des données)"):
    r1, r2, r3 = st.columns(3)
    seuil_replay = r1.slider("Rattrape en replay si vues replay ≥ … des séances manquées", 10, 100,
                             int(cfg.SEUIL_REPLAY * 100), step=10, format="%d %%") / 100
    jours_inactif = r2.number_input("Inactif si aucune séance / activité depuis plus de (jours)", 1, 90,
                                    cfg.JOURS_INACTIF)
    date_ref = r3.date_input("Date des données", value=ref_auto, format="DD/MM/YYYY",
                             help="Par défaut : la date la plus récente trouvée dans les fichiers (date de l'export).")
reglages = Reglages(seuil_replay=seuil_replay, jours_inactif=int(jours_inactif), date_reference=date_ref)
de, ref = enrichir(d, reglages)
appels = liste_appels(de)
defs = {p: x.format(j=reglages.jours_inactif) for p, x in cfg.DEFINITIONS_PRIORITE.items()}

st.markdown("#### À faire cette semaine")
k = st.columns(3)
for col, p in zip(k, cfg.PRIORITES):
    kpi(col, p, int((appels["priorite"] == p).sum()), defs[p], cfg.COULEURS_PRIORITE[p])
st.write("")

onglets = st.tabs(["Liste d'appels", "Tableau par section"] + [o for o, _ in CATALOGUE] + ["Listes par catégorie"])


def _style_eleves(df):
    """Couleurs : priorité et catégorie (fond clair), pour lire le tableau d'un coup d'œil."""
    def fond_prio(v):
        return f"background-color: {cfg.FONDS_PRIORITE[v]}; font-weight: 600" if v in cfg.FONDS_PRIORITE else ""

    def fond_cat(v):
        return f"background-color: {_clair(cfg.COULEURS[v])}" if v in cfg.COULEURS else ""

    sty = df.style
    if "Priorité" in df:
        sty = sty.map(fond_prio, subset=["Priorité"])
    if "Catégorie" in df:
        sty = sty.map(fond_cat, subset=["Catégorie"])
    return sty


CONFIG_ELEVES = {
    "Présence lives": st.column_config.ProgressColumn("Présence lives", format="%.0f %%", min_value=0, max_value=100,
                                                      help="Présences / séances passées"),
    "Jours depuis dernière séance": st.column_config.NumberColumn(
        "Jours depuis dernière séance", format="%d j", help="Date des données − « Dernière séance » du fichier live"),
    "Score": st.column_config.NumberColumn("Score", format="%d"),
    "Pourquoi": st.column_config.TextColumn("Pourquoi", width="large",
                                            help="Les chiffres de l'élève qui expliquent sa priorité"),
    "Action suggérée": st.column_config.TextColumn("Action suggérée", width="medium"),
}

with onglets[0]:
    with st.container(border=True):
        st.markdown("**Comment lire cette liste**")
        st.markdown(
            "\n".join(f"- **{p}** : {defs[p]}" for p in cfg.PRIORITES) +
            f"\n- **Replays** : « Rattrape en replay » = vues replay couvrant au moins {seuil_replay:.0%} des "
            "séances manquées.\n- **Pourquoi** : les chiffres de l'élève qui expliquent sa priorité ; "
            "**Action suggérée** : proposition à adapter.")
    f1, f2, f3 = st.columns([1.4, 1.4, 1.2])
    prio_sel = f1.multiselect("Priorités", cfg.PRIORITES, default=[cfg.P1, cfg.P2])
    sections = sorted((appels["niveau"].astype(str) + " · " + appels["section"].astype(str)).unique(),
                      key=lambda x: (cfg.NIVEAUX_CONNUS.index(x.split(" · ")[0])
                                     if x.split(" · ")[0] in cfg.NIVEAUX_CONNUS else 99, x))
    sec_sel = f2.multiselect("Sections", sections, placeholder="Toutes")
    cherche = f3.text_input("Rechercher un élève", placeholder="Nom ou identifiant")
    vue = appels[appels["priorite"].isin(prio_sel or cfg.PRIORITES)]
    if sec_sel:
        vue = vue[(vue["niveau"].astype(str) + " · " + vue["section"].astype(str)).isin(sec_sel)]
    if cherche:
        c = cherche.strip().lower()
        vue = vue[vue["nom_affiche"].str.lower().str.contains(c, regex=False)
                  | vue["id"].str.lower().str.contains(c, regex=False)]
    aff = table_appels(vue)
    aff["Présence lives"] = vue["taux_presence"].values * 100
    st.caption(f"{len(vue)} élève(s) affiché(s), du plus urgent au moins urgent.")
    st.dataframe(_style_eleves(aff), hide_index=True, width="stretch", height=min(36 * (len(aff) + 1) + 3, 620),
                 column_config=CONFIG_ELEVES)
    filtre_txt = ", ".join(p.split(" · ")[0] for p in (prio_sel or cfg.PRIORITES))
    if sec_sel:
        filtre_txt += " · " + ", ".join(sec_sel)
    e1, e2, _ = st.columns([1, 1, 2])
    e1.download_button("Exporter cette liste en PDF", pdf_appels(vue, reglages, ref, filtre_txt),
                       f"liste_appels_{jour}.pdf", "application/pdf", type="primary",
                       icon=":material/picture_as_pdf:", width="stretch", disabled=vue.empty)
    e2.download_button("Exporter en Excel (à remplir)", excel_appels(vue, reglages, ref),
                       f"liste_appels_{jour}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/table_view:", width="stretch", disabled=vue.empty)

with onglets[1]:
    tab = tableau_sections(de)
    with st.container(border=True):
        st.markdown("**Comment lire ce tableau**")
        st.markdown("\n".join(f"- **{a}** : {b}" for a, b in EXPLICATIONS_SECTIONS))

    # Mêmes couleurs à l'écran et dans le PDF (réglables dans core/config.py : COULEURS_TABLEAU)
    st.html(html_tableau(style_sections(tab)))
    st.download_button("Exporter ce tableau en PDF", pdf_sections(tab, ref), f"tableau_sections_{jour}.pdf",
                       "application/pdf", type="primary", icon=":material/picture_as_pdf:")

for onglet, (_, fonctions) in zip(onglets[2:], CATALOGUE):
    with onglet:
        for f in fonctions:
            fig = f(res)
            if fig is not None:
                st.pyplot(fig, width="content")
                plt.close(fig)

with onglets[-1]:
    choix = st.selectbox("Catégorie", cfg.CATEGORIES_TOUTES)
    t = de[de["categorie"] == choix]
    st.caption(f"{len(t)} élève(s) · {CATEGORIE_AIDE.get(choix, '')}")
    aff = table_appels(t).drop(columns=["Priorité"]) if len(t) else table_appels(t)
    aff["Présence lives"] = t["taux_presence"].values * 100
    if len(t):
        aff.insert(0, "Priorité", t["priorite"].replace("", "—").values)
    st.dataframe(_style_eleves(aff), hide_index=True, width="stretch", height=min(36 * (len(aff) + 1) + 3, 620),
                 column_config=CONFIG_ELEVES)
