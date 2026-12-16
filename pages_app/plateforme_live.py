"""Analyse 3 — Plateforme × Live : chaque semaine, un fichier engagement + un fichier live."""

import re
import unicodedata
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from core import config as cfg
from core import graphiques_pl as G
from core import plateforme_live as P
from core.hebdo import libelle_semaine
from core.importation import champs_manquants, detecter_colonnes
from core.rapport_actions import _clair
from core.rapport_pl import COULEURS_CASE_LIVE, excel_case, generer_excel, generer_pdf, pdf_case, pdf_liste
from core.suivi import ValidationRequise, cle_commune_fiable
from ui import AUCUNE, kpi, lire

st.title("Plateforme × Live")
st.caption("Chaque semaine : le fichier engagement (statut plateforme) et le fichier des séances live. "
           "On compare l'utilisation de la plateforme et la présence aux lives, par section et par niveau.")

c1, c2 = st.columns(2, gap="large")
f_eng = c1.file_uploader("Fichiers engagement (un par semaine)", type=["xlsx", "xls", "csv"],
                         accept_multiple_files=True, key="pl_eng")
f_live = c2.file_uploader("Fichiers live (un par semaine)", type=["xlsx", "xls", "csv"],
                          accept_multiple_files=True, key="pl_live")
if not f_eng or not f_live:
    st.info("Déposez au moins un fichier engagement et un fichier live de la même semaine. Mettez la date dans le "
            "nom du fichier (ex. « fiches-eleves-2026-12-14.xlsx » et « eleves-seances-live-2026-12-14.xlsx ») "
            "pour que les deux soient associés automatiquement ; sinon la date est lue dans « Dernière activité » "
            "et « Dernière séance ». Vous pourrez la corriger.")
    st.stop()


def lire_tous(fichiers, champs, col_date):
    out = []
    for f in fichiers:
        try:
            df = lire(f.getvalue(), f.name)
        except Exception as exc:
            st.error(f"« {f.name} » : lecture impossible ({exc}).")
            continue
        m = detecter_colonnes(df, champs)
        d, src = P.date_fichier(f.name, df, m.get(col_date))
        out.append({"nom": f.name, "df": df, "mapping": m, "date": d, "source": src})
    return out


def colonnes_communes(lus, champs, cle, titre, col):
    """Correspondance réglée sur le premier fichier et appliquée à tous ceux qui ont les mêmes colonnes."""
    if not lus:
        return
    ref = lus[0]
    col.markdown(f"**{titre}** — réglage à partir de « {ref['nom']} »")
    options = [AUCUNE] + list(ref["df"].columns)
    m = {}
    for champ, info in champs.items():
        d = ref["mapping"].get(champ)
        choix = col.selectbox(info["libelle"], options, index=options.index(d) if d in options else 0,
                              key=f"pl_m_{cle}_{champ}")
        m[champ] = None if choix == AUCUNE else choix
    for x in lus:
        if all(c is None or c in x["df"].columns for c in m.values()):
            x["mapping"] = m


eng = lire_tous(f_eng, cfg.CHAMPS_ENGAGEMENT, "derniere_activite")
live = lire_tous(f_live, cfg.CHAMPS_LIVES, "derniere_seance")
with st.expander("Colonnes utilisées", expanded=False):
    a, b = st.columns(2, gap="large")
    colonnes_communes(eng, cfg.CHAMPS_ENGAGEMENT, "eng", "Fichiers engagement", a)
    colonnes_communes(live, cfg.CHAMPS_LIVES, "live", "Fichiers live", b)

# --- Dates et association des fichiers par semaine ------------------------------------------------
st.subheader("Fichiers et semaines")
st.caption("Un fichier engagement et un fichier live sont associés s'ils ont la même période dans le nom "
           "(ex. « fiches-eleves-7-14 » et « eleves-seances-live-7-14 »), sinon s'ils tombent dans la même semaine "
           "(lundi → dimanche). La semaine est celle de la date du fichier engagement. Corrigez une date si besoin "
           "(double-clic sur la date).")
tous = [("Engagement", x) for x in eng] + [("Live", x) for x in live]
table = pd.DataFrame({"Type": [t for t, _ in tous], "Fichier": [x["nom"] for _, x in tous],
                      "Date": [x["date"] for _, x in tous], "Date trouvée dans": [x["source"] for _, x in tous],
                      "Lignes": [len(x["df"]) for _, x in tous]})
edit = st.data_editor(table, hide_index=True, width="stretch", key="pl_dates",
                      disabled=["Type", "Fichier", "Date trouvée dans", "Lignes"],
                      column_config={"Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY")})
for (_, x), d in zip(tous, edit["Date"]):
    x["date"] = None if pd.isna(d) else pd.Timestamp(d).date()

problemes = []
for t, x in tous:
    if t == "Engagement" and x["date"] is None:
        problemes.append(f"« {x['nom']} » : date manquante.")
    champs = cfg.CHAMPS_ENGAGEMENT if t == "Engagement" else cfg.CHAMPS_LIVES
    manq = champs_manquants(x["mapping"], champs)
    if manq:
        problemes.append(f"« {x['nom']} » : colonnes à associer : {', '.join(manq)}.")
    if t == "Engagement" and not x["mapping"].get("statut") and not x["mapping"].get("score"):
        problemes.append(f"« {x['nom']} » : colonne « Statut » introuvable.")

paires, ctrl = P.apparier(eng, live)


def _etat(v):
    return "background-color:#DCF2E1;color:#1E6B34" if str(v).startswith("Apparié") \
        else "background-color:#FDF1D6;color:#7A4B00"


st.dataframe(ctrl.style.map(_etat, subset=["État"]), hide_index=True, width="stretch",
             column_config={"Date engagement": st.column_config.DateColumn(format="DD/MM/YYYY"),
                            "Date live": st.column_config.DateColumn(format="DD/MM/YYYY")})
if ctrl.attrs.get("ignores"):
    st.warning("Plusieurs fichiers du même type pour une semaine : seul le plus récent est gardé. Ignorés : "
               + ", ".join(ctrl.attrs["ignores"]))
for a, b in P.fichiers_live_identiques(paires):
    st.warning(f"« {a} » et « {b} » ont exactement le même contenu : vérifiez que l'export live a bien été filtré "
               "sur la semaine.")
incompletes = ctrl[~ctrl["État"].str.startswith("Apparié")]
if len(incompletes):
    st.warning(f"{len(incompletes)} semaine(s) sans les deux fichiers : elles ne sont pas analysées.")
if not paires and not problemes:
    problemes.append("Aucune semaine n'a ses deux fichiers (engagement + live).")
for p in problemes:
    st.error(p)

par_nom, sans_id = False, []
if paires and not problemes:
    sans_id = [p for p in paires if not cle_commune_fiable(p["eng"]["df"], p["eng"]["mapping"],
                                                           p["live"]["df"], p["live"]["mapping"])]
    if sans_id:
        st.warning("Pas d'identifiant élève commun pour " + ", ".join(libelle_semaine(p["lundi"]) for p in sans_id)
                   + " : les élèves seront recherchés par leur nom (et leur section). Les homonymes ne seront pas "
                     "associés.")
        par_nom = st.checkbox("Rechercher les élèves par nom", key="pl_nom")

pret = bool(paires) and not problemes and (par_nom or not sans_id)
if st.button("Lancer l'analyse", type="primary", disabled=not pret, icon=":material/play_arrow:", key="pl_go"):
    with st.spinner("Association des élèves et calculs semaine par semaine…"):
        try:
            st.session_state["pl"] = P.analyser_semaines(paires, autoriser_nom=par_nom, controle=ctrl)
            for k in ("pl_pdf", "pl_xlsx", "pl_listes"):
                st.session_state.pop(k, None)
        except ValidationRequise as exc:
            st.error(str(exc))
        except ValueError as exc:
            st.error(str(exc))

pl = st.session_state.get("pl")
if pl is None:
    st.stop()
if P.semble_cumule(pl):
    st.warning("Les fichiers live semblent cumulés depuis le début (les séances passées augmentent chaque semaine "
               "pour presque tous les élèves) et non filtrés sur la semaine : les taux de présence hebdomadaires "
               "risquent d'être faussés. Exportez chaque fichier live filtré sur sa semaine.")

# --- Réglages d'affichage ------------------------------------------------------------------------------
st.divider()
f1, f2, f3, f4 = st.columns([1, 1, 1.2, 1.5])
lun = f1.selectbox("Semaine", pl.semaines[::-1], format_func=lambda s: f"semaine du {pl.libelles[s]}", key="pl_sem")
niv_opts = ["Tous niveaux"] + P.niveaux(pl)
niv_choix = f2.selectbox("Niveau", niv_opts, key="pl_niv")
niveau = None if niv_choix == "Tous niveaux" else niv_choix
mesure_p = f3.selectbox("Mesure plateforme", list(P.MESURES_PLATEFORME), key="pl_mp")
mesure_l = f4.selectbox("Mesure live", list(P.MESURES_LIVE), key="pl_ml")
cle_export = (lun, niveau, mesure_p, mesure_l)
if st.session_state.get("pl_cle") != cle_export:
    st.session_state["pl_cle"] = cle_export
    for k in ("pl_pdf", "pl_xlsx"):
        st.session_state.pop(k, None)

tot = P.total(pl, niveau)
cur = tot.loc[lun]
i = pl.semaines.index(lun)
prec = tot.iloc[i - 1] if i > 0 else None


def delta(col, fois=100, unite=" pts"):
    if prec is None or pd.isna(prec[col]) or pd.isna(cur[col]):
        return "1re semaine analysée" if prec is None else ""
    v = (cur[col] - prec[col]) * fois
    return f"{v:+.0f}{unite} vs {pl.libelles[pl.semaines[i - 1]]}"


k = st.columns(4)
kpi(k[0], "Score plateforme moyen", "—" if pd.isna(cur["score_moyen"]) else f"{cur['score_moyen']:.0f} /100",
    f"{int(cur['evalues'])} élèves · {delta('score_moyen', 1, '')}", cfg.COULEUR_PLATEFORME)
kpi(k[1], "Taux de présence live", "—" if pd.isna(cur["taux_presence"]) else f"{cur['taux_presence'] * 100:.0f} %",
    f"présences / séances · {delta('taux_presence')}", cfg.COULEUR_LIVE)
kpi(k[2], "Venus au moins une fois", "—" if pd.isna(cur["pct_venus"]) else f"{cur['pct_venus'] * 100:.0f} %",
    f"{int(cur['avec_live'])} élèves avec des lives · {delta('pct_venus')}", cfg.COULEUR_LIVE)
kpi(k[3], "Décrochage double", f"{int(cur['n_double'])}",
    f"à risque ET live < 1/3 · {delta('n_double', 1, '')}", cfg.COULEURS_PRIO_CROISEE["P1"])
r = cur["correlation"]
st.caption(f"Lien score plateforme ↔ présence live cette semaine : "
           f"**{'—' if pd.isna(r) else f'{r:.2f}'.replace('.', ',')}** ({P.lecture_correlation(r)}).  "
           f"Élèves « Pas de live » (aucune séance cette semaine) : {int(cur[f'live_{cfg.LIVE_AUCUN}'])} — ils ne "
           "comptent ni comme présents ni comme absents.")

jour = f"{datetime.now():%Y-%m-%d}"
b1, b2, _ = st.columns([1, 1, 2])
with b1:
    if "pl_pdf" not in st.session_state:
        if st.button("Préparer le rapport PDF", icon=":material/picture_as_pdf:", width="stretch", key="pl_bpdf"):
            with st.spinner("Création du rapport…"):
                st.session_state["pl_pdf"] = generer_pdf(pl, mesure_p, mesure_l, lun, niveau)
            st.rerun()
    else:
        st.download_button("Télécharger le rapport PDF", st.session_state["pl_pdf"], f"plateforme_live_{jour}.pdf",
                           "application/pdf", type="primary", icon=":material/download:", width="stretch")
with b2:
    if "pl_xlsx" not in st.session_state:
        st.session_state["pl_xlsx"] = generer_excel(pl, mesure_p, mesure_l, lun)
    st.download_button("Télécharger les tableaux (Excel)", st.session_state["pl_xlsx"], f"plateforme_live_{jour}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/table_view:", width="stretch")


def montrer(fig):
    if fig is None:
        st.info("Pas assez de données pour ce graphique.")
        return
    st.pyplot(fig, width="content")
    plt.close(fig)


t_mat, t_sec, t_niv, t_lien, t_tab, t_el, t_ctrl = st.tabs(
    ["Matrice", "Par section", "Par niveau", "Lien plateforme ↔ live", "Tableau", "Élèves par profil", "Contrôles"])

def montrer_large(col, fig):
    if fig is None:
        col.info("Pas assez de données pour ce graphique.")
        return
    col.pyplot(fig, width="stretch")
    plt.close(fig)


def liste_semaine(semaine) -> pd.DataFrame:
    """Liste des élèves de la semaine, calculée une seule fois par analyse."""
    listes = st.session_state.setdefault("pl_listes", {})
    if semaine not in listes:
        listes[semaine] = P.liste_eleves(pl, semaine)
    return listes[semaine]


def sans_accents(txt) -> str:
    t = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode("ascii")
    return t.casefold().strip()


def choisir_case(case):
    st.session_state["pl_case"] = case


def couleur_live_ecran(v) -> str:
    if isinstance(v, str) and "/" in v:
        p_, s_ = (int(x) for x in v.split("/"))
        if s_ > 0:
            niv = cfg.LIVE_FORT if 3 * p_ >= 2 * s_ else (cfg.LIVE_FAIBLE if 3 * p_ < s_ else cfg.LIVE_MOYEN)
            return f"background-color:{COULEURS_CASE_LIVE[niv]}"
    return "background-color:#F2F2F0;color:#5B6573"


with t_mat:
    st.caption("Lignes : statut plateforme. Colonnes : présence aux lives de la semaine "
               "(fort ≥ 2/3, moyen 1/3 à 2/3, faible < 1/3). Chaque case : nombre d'élèves et part du statut.")
    mat = P.matrice(pl, lun, niveau)
    g1, g2 = st.columns(2, gap="medium")
    montrer_large(g1, G.repartition_semaines(pl, niveau))
    montrer_large(g2, G.matrice(mat, f"Statut plateforme × présence live · semaine du {pl.libelles[lun]}"
                                + (f" · {niveau}" if niveau else "")))

    st.subheader("Voir les élèves d'une case")
    st.caption("Cliquez sur un chiffre pour afficher la liste des élèves de cette case.")
    st.session_state.setdefault("pl_case", (cfg.RISQUE, cfg.LIVE_FAIBLE))
    case = st.session_state["pl_case"]
    cols_grille = list(mat.columns)
    largeurs = [1.1] + [1] * len(cols_grille)
    entete = st.columns(largeurs)
    for c, niv in zip(entete[1:], cols_grille):
        nom = f"Live {niv.lower()}" if niv in cfg.NIVEAUX_LIVE[:3] else niv
        c.markdown(f"**{nom}**  \n:gray[{cfg.SEUILS_LIVE_TXT[niv]}]")
    for statut in G.STATUTS_HAUT_BAS:
        ligne = st.columns(largeurs, vertical_alignment="center")
        ligne[0].markdown(f'<span style="color:{cfg.COULEUR_STATUT[statut]};font-weight:700">{statut}</span>',
                          unsafe_allow_html=True)
        for c, niv in zip(ligne[1:], cols_grille):
            n = int(mat.at[statut, niv])
            c.button(f"{n} · {P.profil_case(statut, niv)[0]}", key=f"pl_case_{statut}_{niv}", width="stretch",
                     type="primary" if (statut, niv) == case else "secondary", disabled=n == 0,
                     on_click=choisir_case, args=((statut, niv),))

    statut_c, niv_c = case
    detail = P.eleves_case(pl, lun, statut_c, niv_c, niveau, liste=liste_semaine(lun))
    prof_c, _, action_c = P.profil_case(statut_c, niv_c)
    st.markdown(f"#### {P.libelle_case(statut_c, niv_c)} : {len(detail)} élève{'s' if len(detail) > 1 else ''}")
    st.caption(f"Profil : {prof_c} · Action suggérée : {action_c}")
    r1, r2 = st.columns([1, 1])
    recherche = r1.text_input("Rechercher un élève", placeholder="Nom ou identifiant", key="pl_case_q")
    secs_case = r2.multiselect("Section", sorted(detail["Section"].astype(str).unique()), placeholder="Toutes",
                               key=f"pl_case_sec_{statut_c}_{niv_c}_{lun}_{niveau}")
    vue = detail
    if recherche.strip():
        q = sans_accents(recherche)
        vue = vue[[q in sans_accents(a) or q in sans_accents(b) for a, b in zip(vue["Élève"], vue["Identifiant"])]]
    if secs_case:
        vue = vue[vue["Section"].astype(str).isin(secs_case)]
    if vue.empty:
        st.info("Aucun élève dans cette case." if detail.empty else "Aucun élève ne correspond à la recherche.")
    else:
        if len(vue) != len(detail):
            st.caption(f"{len(vue)} élève(s) affiché(s) sur {len(detail)}.")

        def style_case(col):
            if col.name == "Priorité":
                return [f"background-color:{cfg.FONDS_PRIO_CROISEE[v]};font-weight:700" if v in cfg.FONDS_PRIO_CROISEE
                        else "" for v in col]
            if col.name == "Live semaine":
                return [couleur_live_ecran(v) for v in col]
            return [""] * len(col)

        sty = vue.style.apply(style_case).format(
            {"Score": lambda v: "" if pd.isna(v) else f"{v:.0f}", "Replays": lambda v: "" if pd.isna(v) else f"{v:.0f}",
             "Dernière séance": lambda v: "" if v is None or (not isinstance(v, str) and pd.isna(v))
             else (v.strftime("%d/%m/%Y") if hasattr(v, "strftime") else str(v))}, na_rep="")
        st.dataframe(sty, hide_index=True, width="stretch", height=min(36 * (len(vue) + 1) + 3, 640))
        titre_case = f"{P.libelle_case(statut_c, niv_c)} : {len(vue)} élève{'s' if len(vue) > 1 else ''}" \
            + (f" · {niveau}" if niveau else "")
        nom_fichier = "case_" + "_".join(re.findall(r"[a-z0-9]+", sans_accents(P.libelle_case(statut_c, niv_c)))) \
            + f"_{jour}"
        e1, e2, _ = st.columns([1, 1, 2])
        e1.download_button("Exporter ces élèves (Excel)", lambda: excel_case(vue, titre_case), f"{nom_fichier}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/table_view:", width="stretch", on_click="ignore", key="pl_case_xlsx")
        e2.download_button("Exporter ces élèves (PDF)", lambda: pdf_case(vue, pl, lun, titre_case),
                           f"{nom_fichier}.pdf", "application/pdf", icon=":material/picture_as_pdf:", width="stretch",
                           on_click="ignore", key="pl_case_pdf")

with t_sec:
    st.caption("Bleu : plateforme. Orange : présence live. Même échelle 0–100. Entre parenthèses : élèves évalués.")
    for n in ([niveau] if niveau else P.niveaux(pl)):
        montrer(G.duo(pl, "sections", mesure_p, mesure_l, n, titre=f"{n} : plateforme et live par section"))

with t_niv:
    montrer(G.duo(pl, "niveaux", mesure_p, mesure_l, titre="Plateforme et live par niveau"))

with t_lien:
    st.caption("Si la présence live baisse quand on passe des engagés aux élèves à risque, plateforme et live vont "
               "ensemble.")
    montrer(G.presence_par_statut(pl, niveau))
    montrer(G.nuage(pl, lun, niveau))
    corr = pd.DataFrame({"Semaine": [pl.libelles[s] for s in pl.semaines],
                         "Corrélation": tot["correlation"].values,
                         "Lecture": [P.lecture_correlation(v) for v in tot["correlation"].values]})
    st.dataframe(corr, hide_index=True, width="stretch",
                 column_config={"Corrélation": st.column_config.NumberColumn(format="%.2f")})

with t_tab:
    vue_lib = st.segmented_control("Regrouper par", ["Section", "Niveau"], default="Section", key="pl_vue") or "Section"
    tab = P.tableau_semaines(pl, "sections" if vue_lib == "Section" else "niveaux", mesure_p, mesure_l)
    est_score = mesure_p.startswith("Score")
    plat = tab.copy().astype("float64")
    plat.columns = [f"{a} · {b}" for a, b in tab.columns]

    def fmt(col):
        if col.endswith("Plateforme") and est_score:
            return lambda v: "—" if pd.isna(v) else f"{v * 100:.0f}"
        if "Écart" in col:
            return lambda v: "—" if pd.isna(v) else f"{v:+.0f}"
        return lambda v: "—" if pd.isna(v) else f"{v * 100:.0f} %"

    def couleurs(col):
        if col.name.endswith("Plateforme"):
            return ["background-color:#E6EEF8"] * len(col)
        if col.name.endswith("Live"):
            return ["background-color:#FCE9DE"] * len(col)
        return ["color:#A61B1B;font-weight:700" if pd.notna(v) and abs(v) >= 25 else "" for v in col]

    sty = plat.style.format({c: fmt(c) for c in plat.columns}, na_rep="—").apply(couleurs)
    st.caption(f"Plateforme : {mesure_p.lower()} (fond bleu). Live : {mesure_l.lower()} (fond orange). "
               "Écart en rouge quand il atteint 25 points. « — » : pas de live (ou pas de données) cette semaine.")
    st.dataframe(sty, width="stretch", height=36 * (len(plat) + 1) + 3)

with t_el:
    statut_choix = st.segmented_control("Statut plateforme", [cfg.RISQUE, cfg.SURVEILLER, cfg.ENGAGE, "Tous"],
                                        default=cfg.RISQUE, key="pl_st") or cfg.RISQUE
    liste = P.liste_eleves(pl, lun)
    if niveau:
        liste = liste[liste["Niveau"] == niveau]
    if statut_choix != "Tous":
        liste = liste[liste["Statut plateforme"] == statut_choix]
        cartes = [cfg.PROFILS_CROISES[(statut_choix, n)] for n in cfg.NIVEAUX_LIVE[:3]]
        cartes = [(lib, pr, act, n) for (lib, pr, act), n in zip(cartes, cfg.NIVEAUX_LIVE[:3])]
        cols = st.columns(3)
        for col, (lib, pr, act, n) in zip(cols, cartes):
            nb = int((liste["Profil"] == lib).sum())
            coul = cfg.COULEURS_PRIO_CROISEE.get(pr, "#1F3A5F")
            if statut_choix == cfg.RISQUE and n == cfg.LIVE_FAIBLE:
                pr_txt = f"{pr} (P2 s'il regarde des replays)"
            else:
                pr_txt = pr
            col.markdown(
                f'<div class="kpi" style="--c:{coul}"><div class="l">Live {n.lower()} '
                f'({cfg.SEUILS_LIVE_TXT[n]}){" · " + pr_txt if pr else ""}</div><div class="v">{nb}</div>'
                f'<div class="s"><b>{lib}</b> — {act}</div></div>', unsafe_allow_html=True)
        autres = len(liste) - sum(int((liste["Profil"] == c[0]).sum()) for c in cartes)
        if autres:
            st.caption(f"+ {autres} élève(s) sans live cette semaine ou introuvables dans le fichier live.")
    g1, g2, g3 = st.columns(3)
    prof = g1.multiselect("Profil", sorted(liste["Profil"].unique()), placeholder="Tous", key=f"pl_prof_{statut_choix}")
    secs = g2.multiselect("Section", sorted((liste["Niveau"] + " · " + liste["Section"]).unique()),
                          placeholder="Toutes", key=f"pl_secs_{statut_choix}")
    tend = g3.multiselect("Tendance live", ["En baisse", "Stable", "En hausse", "—"], placeholder="Toutes",
                          key=f"pl_tend_{statut_choix}")
    if prof:
        liste = liste[liste["Profil"].isin(prof)]
    if secs:
        liste = liste[(liste["Niveau"] + " · " + liste["Section"]).isin(secs)]
    if tend:
        liste = liste[liste["Tendance live"].isin(tend)]

    cols_live = [c for c in liste.columns if c.startswith("Live ") and c != "Live total"]

    def style_ligne(col):
        if col.name == "Priorité":
            return [f"background-color:{cfg.FONDS_PRIO_CROISEE[v]};font-weight:700" if v in cfg.FONDS_PRIO_CROISEE
                    else "" for v in col]
        if col.name == "Statut plateforme":
            return [f"background-color:{_clair(cfg.COULEUR_STATUT[v])}" if v in cfg.COULEUR_STATUT else "" for v in col]
        if col.name in cols_live:
            out = []
            for v in col:
                if isinstance(v, str) and "/" in v:
                    p, s = (int(x) for x in v.split("/"))
                    niv = cfg.LIVE_FORT if 3 * p >= 2 * s else (cfg.LIVE_FAIBLE if 3 * p < s else cfg.LIVE_MOYEN)
                    out.append(f"background-color:{COULEURS_CASE_LIVE[niv]}")
                else:
                    out.append("background-color:#F2F2F0;color:#5B6573")
            return out
        if col.name == "Tendance live":
            return ["color:#A61B1B;font-weight:700" if v == "En baisse" else
                    ("color:#1E6B34;font-weight:700" if v == "En hausse" else "") for v in col]
        return [""] * len(col)

    st.caption(f"{len(liste)} élève(s). Cases « Live » : présences / séances de la semaine — foncé ≥ 2/3, "
               "moyen 1/3 à 2/3, clair < 1/3, gris : pas de live.")
    cols_score = [c for c in liste.columns if c.startswith("Score ")]
    sty = liste.style.apply(style_ligne).format({c: (lambda v: "" if pd.isna(v) else f"{v:.0f}") for c in cols_score} |
                                                {"Taux live": lambda v: "" if pd.isna(v) else f"{v * 100:.0f} %",
                                                 "Replays": lambda v: "" if pd.isna(v) else f"{v:.0f}"},
                                                na_rep="")
    st.dataframe(sty, hide_index=True, width="stretch", height=min(36 * (len(liste) + 1) + 3, 640))
    filtre = " · ".join(x for x in [statut_choix if statut_choix != "Tous" else "", niveau or "",
                                    ", ".join(prof), ", ".join(secs), ", ".join(tend)] if x)
    cle_liste = (cle_export, filtre, len(liste))
    if st.session_state.get("pl_liste_cle") != cle_liste:      # filtres changés : l'ancien PDF n'est plus valable
        st.session_state.pop("pl_liste_pdf", None)
    if st.button("Préparer cette liste en PDF", icon=":material/picture_as_pdf:", key="pl_lpdf"):
        st.session_state["pl_liste_pdf"] = pdf_liste(liste, pl, lun, filtre)
        st.session_state["pl_liste_cle"] = cle_liste
    if st.session_state.get("pl_liste_pdf"):
        st.download_button("Télécharger la liste (PDF)", st.session_state["pl_liste_pdf"],
                           f"liste_plateforme_live_{jour}.pdf", "application/pdf", icon=":material/download:")

with t_ctrl:
    st.dataframe(pl.fichiers, hide_index=True, width="stretch",
                 column_config={"Date engagement": st.column_config.DateColumn(format="DD/MM/YYYY"),
                                "Date live": st.column_config.DateColumn(format="DD/MM/YYYY")})
    if pl.anomalies.empty:
        st.success("Aucun point à vérifier dans les fichiers.")
    else:
        st.caption("Points à vérifier (élèves introuvables, 0 séance, doublons…)")
        st.dataframe(pl.anomalies, hide_index=True, width="stretch")
