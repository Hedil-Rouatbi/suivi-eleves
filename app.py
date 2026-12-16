"""Suivi des élèves — application Streamlit.

Lancer :  streamlit run app.py
Barre de navigation en haut :
  • Live × engagement     : fichier élèves + fichier séances live (positifs / négatifs).
  • Évolution par semaine : plusieurs fichiers d'engagement, courbes et tableaux par section et semaine.
  • Plateforme × Live     : chaque semaine, fichier engagement + fichier live ; matrice, courbes, élèves par profil.
Les fichiers sont traités en mémoire : rien n'est enregistré.
"""

import hmac

import streamlit as st

st.set_page_config(page_title="Suivi des élèves", page_icon="📊", layout="wide")
st.markdown("""<style>
.block-container {padding-top: 3.5rem; max-width: 1200px;}
.kpi {border: 1px solid #e5e7eb; border-left: 4px solid var(--c); border-radius: 10px; padding: .7rem 1rem;}
.kpi .l {font-size: .8rem; color: #5b6573;} .kpi .v {font-size: 1.6rem; font-weight: 700; color: #1f2328;}
.kpi .s {font-size: .78rem; color: #5b6573;}
</style>""", unsafe_allow_html=True)


# --- Mot de passe facultatif (défini dans les secrets lors d'un déploiement en ligne) -------
def _mdp():
    try:
        return st.secrets.get("mot_de_passe")
    except Exception:
        return None


if _mdp() and not st.session_state.get("ok"):
    st.title("Suivi des élèves")
    s = st.text_input("Mot de passe", type="password")
    if s:
        if hmac.compare_digest(s, _mdp()):
            st.session_state["ok"] = True
            st.rerun()
        st.error("Mot de passe incorrect.")
    st.stop()

pages = [
    st.Page("pages_app/live_engagement.py", title="Live × engagement", icon=":material/live_tv:", default=True),
    st.Page("pages_app/evolution.py", title="Évolution par semaine", icon=":material/show_chart:"),
    st.Page("pages_app/plateforme_live.py", title="Plateforme × Live", icon=":material/compare_arrows:"),
]
st.navigation(pages, position="top").run()
