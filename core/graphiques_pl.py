"""Graphiques Plateforme × Live (mêmes figures dans l'application et dans le PDF)."""

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from core import config as cfg
from core.graphiques import GRILLE, TEXTE, TEXTE2  # noqa: F401  (applique aussi le style commun)
from core import plateforme_live as pl_

BLEU, ORANGE = cfg.COULEUR_PLATEFORME, cfg.COULEUR_LIVE
STATUTS_HAUT_BAS = [cfg.ENGAGE, cfg.SURVEILLER, cfg.RISQUE]


def _pct_axe(ax, axe="y"):
    f = mticker.PercentFormatter(1.0, decimals=0)
    if axe == "y":
        ax.set_ylim(0, 1.0)
        ax.yaxis.set_major_locator(mticker.MultipleLocator(0.25))
        ax.yaxis.set_major_formatter(f)
        ax.grid(axis="y", color=GRILLE, lw=0.8)
    else:
        ax.set_xlim(0, 1.0)
        ax.xaxis.set_major_locator(mticker.MultipleLocator(0.25))
        ax.xaxis.set_major_formatter(f)
        ax.grid(axis="x", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)


def _p(v):
    return "—" if v is None or pd.isna(v) else f"{v * 100:.0f} %"


def _nom_mesure_p(mesure_p):
    return "score plateforme moyen (/100)" if mesure_p.startswith("Score") else mesure_p


# --- 0. Répartition des statuts par semaine (barres empilées) ---------------------------------


def repartition_semaines(pl, niveau: str | None = None):
    """Une barre par semaine : Engagé (bas), À surveiller, À risque ; base = élèves évalués de la semaine."""
    t = pl_.total(pl, niveau)
    if t.empty or not t["evalues"].fillna(0).gt(0).any():
        return None
    x = [pl.libelles[s] for s in pl.semaines]
    ev = t["evalues"].astype("float64")
    fig, ax = plt.subplots(figsize=(max(5.6, 1.05 * len(x) + 3.2), 3.9))
    bas = np.zeros(len(t))
    for s in (cfg.ENGAGE, cfg.SURVEILLER, cfg.RISQUE):
        v = (t[f"n_{s}"].astype("float64") / ev.where(ev > 0)).fillna(0).to_numpy()
        ax.bar(x, v, bottom=bas, color=cfg.COULEUR_STATUT[s], width=0.6, edgecolor="white", linewidth=1.5, label=s)
        for i, (b, h) in enumerate(zip(bas, v)):
            if h >= 0.06:
                ax.text(i, b + h / 2, f"{h * 100:.0f} %", ha="center", va="center", fontsize=8,
                        color=TEXTE if s == cfg.SURVEILLER else "white")
        bas += v
    for i, e in enumerate(ev):
        ax.text(i, 1.02, f"n={0 if pd.isna(e) else int(e)}", ha="center", fontsize=7.5, color=TEXTE2)
    ax.set_ylim(0, 1.08)
    ax.set_yticks([0, .25, .5, .75, 1])
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=0))
    ax.grid(axis="y", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", labelsize=7.5, rotation=0 if len(x) <= 5 else 40)
    if len(x) > 5:
        for lab in ax.get_xticklabels():
            lab.set_ha("right")
    ax.legend(ncol=3, loc="lower left", bbox_to_anchor=(0, 1.06))
    ax.set_title("Répartition des statuts par semaine " + (f"· {niveau}" if niveau else "(ensemble des élèves)"),
                 pad=34)
    fig.tight_layout()
    return fig


# --- 1. Matrice statut plateforme × présence live ---------------------------------------------


def matrice(mat: pd.DataFrame, titre: str):
    """Cases : nombre d'élèves et part du statut (ligne). Couleur : part de la ligne (orange = live)."""
    if mat.values.sum() == 0:
        return None
    m = mat.reindex(STATUTS_HAUT_BAS)
    cols = list(m.columns)
    part = m.div(m.sum(axis=1).replace(0, np.nan), axis=0)
    fig, ax = plt.subplots(figsize=(1.9 * len(cols) + 2.6, 3.5))
    ax.set_xlim(0, len(cols))
    ax.set_ylim(0, len(m))
    ax.invert_yaxis()
    for i, st in enumerate(m.index):
        for j, c in enumerate(cols):
            n = int(m.at[st, c])
            v = part.at[st, c]
            fond = _melange(cfg.COULEURS_LIVE[cfg.LIVE_FORT], 1 - 0.75 * (0 if pd.isna(v) else v)) \
                if c in cfg.NIVEAUX_LIVE[:3] else "#F2F2F0"
            ax.add_patch(plt.Rectangle((j + 0.03, i + 0.04), 0.94, 0.92, color=fond, lw=0))
            fonce = c in cfg.NIVEAUX_LIVE[:3] and not pd.isna(v) and v > 0.55
            coul = "white" if fonce else TEXTE
            ax.text(j + 0.5, i + 0.42, f"{n}", ha="center", va="center", fontsize=15, fontweight="bold", color=coul)
            ax.text(j + 0.5, i + 0.74, f"{_p(v)} des {st.lower()}" if st != cfg.ENGAGE else f"{_p(v)} des engagés",
                    ha="center", va="center", fontsize=7.2, color=coul)
            if c in cfg.NIVEAUX_LIVE[:3]:
                ax.text(j + 0.5, i + 0.16, cfg.PROFILS_CROISES[(st, c)][0], ha="center", va="center", fontsize=7,
                        color=coul, style="italic")
    ax.set_xticks([j + 0.5 for j in range(len(cols))])
    ax.set_xticklabels([f"Live {c.lower()}\n({cfg.SEUILS_LIVE_TXT[c]})" if c in cfg.NIVEAUX_LIVE[:3] else
                        f"{c}\n({cfg.SEUILS_LIVE_TXT[c]})" for c in cols], fontsize=8)
    ax.xaxis.tick_top()
    ax.set_yticks([i + 0.5 for i in range(len(m))])
    ax.set_yticklabels([f"{s}\n{int(m.loc[s].sum())} élèves" for s in m.index], fontsize=8.5, fontweight="bold")
    for t, s in zip(ax.get_yticklabels(), m.index):
        t.set_color(cfg.COULEUR_STATUT[s])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title(titre, pad=34)
    fig.tight_layout()
    return fig


def _melange(hexa, blanc):
    h = hexa.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(round(c + (255 - c) * blanc) for c in (r, g, b))


# --- 2. Plateforme et live côte à côte, par section ou par niveau -------------------------------


def duo(pl, vue: str, mesure_p: str, mesure_l: str, niveau: str | None = None, titre: str = ""):
    """Une semaine : barres plateforme / live par groupe. Plusieurs semaines : un petit graphique par groupe."""
    data = pl_.series(pl, vue, mesure_p, mesure_l, niveau)
    if not data:
        return None
    x = [pl.libelles[s] for s in pl.semaines]
    est_score = mesure_p.startswith("Score")

    def fp(v):   # valeur plateforme : « 38 » pour un score /100, « 38 % » pour un pourcentage
        return "—" if pd.isna(v) else (f"{v * 100:.0f}" if est_score else _p(v))
    leg = [Line2D([], [], color=BLEU, lw=2.4, marker="o", label=_nom_mesure_p(mesure_p).capitalize()),
           Line2D([], [], color=ORANGE, lw=2.4, marker="o", label=f"Présence live : {mesure_l.lower()}")]

    if len(x) == 1:
        g = list(data)
        fig, ax = plt.subplots(figsize=(9.5, 0.55 * len(g) + 1.6))
        y = np.arange(len(g))
        vp = [data[k][0][0] for k in g]
        vl = [data[k][1][0] for k in g]
        ax.barh(y - 0.19, vp, 0.36, color=BLEU)
        ax.barh(y + 0.19, vl, 0.36, color=ORANGE)
        for i in range(len(g)):
            for v, d, f in ((vp[i], -0.19, fp), (vl[i], 0.19, _p)):
                ax.text((0 if pd.isna(v) else v) + 0.01, i + d, f(v), va="center", fontsize=7.5, color=TEXTE)
        ax.set_yticks(y)
        ax.set_yticklabels([f"{k}  ({data[k][2]})" for k in g], fontsize=8)
        ax.invert_yaxis()
        _pct_axe(ax, "x")
        ax.legend(handles=[Patch(color=BLEU, label=leg[0].get_label()), Patch(color=ORANGE, label=leg[1].get_label())],
                  loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2)
        ax.set_title(titre or f"Plateforme et live · semaine du {x[0]}", pad=26)
        fig.tight_layout()
        return fig

    g = list(data)
    ncol = 3 if len(g) > 4 else (2 if len(g) > 1 else 1)
    nrow = int(np.ceil(len(g) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.9 * ncol + 0.6, 2.7 * nrow + 1.1), squeeze=False, sharey=True)
    xi = np.arange(len(x))
    for ax, k in zip(axes.flat, g):
        vp, vl, n = data[k]
        for v, c, f in ((vp, BLEU, fp), (vl, ORANGE, _p)):
            ax.plot(xi, v, color=c, lw=2, marker="o", ms=5, markeredgecolor="white", markeredgewidth=1)
            ok = ~np.isnan(v)
            if ok.any():
                i = np.where(ok)[0][-1]
                ax.annotate(f(v[i]), (i, v[i]), xytext=(4, 0), textcoords="offset points", fontsize=7.5,
                            va="center", color=c, fontweight="bold")
        _pct_axe(ax)
        if est_score:   # même échelle 0–100 pour le score et le pourcentage live
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v * 100:.0f}"))
        ax.set_xticks(xi)
        ax.set_xticklabels(x, fontsize=7, rotation=0 if len(x) <= 4 else 40, ha="center" if len(x) <= 4 else "right")
        ax.set_xlim(-0.3, len(x) - 0.4)
        ax.set_title(f"{k.split(' · ', 1)[-1] if vue == 'sections' and niveau else k}  ({n})", fontsize=9, pad=5)
    for ax in list(axes.flat)[len(g):]:
        ax.set_visible(False)
    haut = 1 - 0.5 / (2.7 * nrow + 1.1)
    fig.suptitle(titre or "Plateforme et live par semaine", x=0.01, y=0.995, ha="left", va="top", fontsize=11,
                 fontweight="bold", color=TEXTE)
    fig.legend(handles=leg, loc="upper left", bbox_to_anchor=(0.01, haut + 0.27 / (2.7 * nrow + 1.1)), ncol=2,
               fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, haut - 0.02))
    return fig


# --- 3. Présence live selon le statut plateforme ---------------------------------------------------


def presence_par_statut(pl, niveau: str | None = None):
    """Taux de présence live des engagés, à surveiller et à risque (le lien plateforme → live)."""
    el = pl.eleves
    if niveau:
        el = el[el["niveau"] == niveau]
    el = el[el["niveau_live"].isin(cfg.NIVEAUX_LIVE[:3])]
    if el.empty:
        return None
    t = el.groupby(["lundi", "statut"])[["presences", "seances_passees"]].sum()
    taux = (t["presences"] / t["seances_passees"]).unstack().reindex(index=pl.semaines, columns=STATUTS_HAUT_BAS)
    taux = taux.astype("float64")
    x = [pl.libelles[s] for s in pl.semaines]
    fig, ax = plt.subplots(figsize=(8.8, 3.8))
    vmax = min(1.0, max(0.25, np.nanmax(taux.values) + 0.1)) if np.isfinite(np.nanmax(taux.values)) else 1
    if len(x) == 1:
        v = taux.iloc[0]
        b = ax.bar(range(3), v.values, color=[cfg.COULEUR_STATUT[s] for s in v.index], width=0.55)
        for r, val in zip(b, v.values):
            ax.text(r.get_x() + r.get_width() / 2, (0 if pd.isna(val) else val) + vmax * 0.02, _p(val),
                    ha="center", fontsize=9, fontweight="bold")
        ax.set_xticks(range(3))
        ax.set_xticklabels([f"{s}" for s in v.index])
    else:
        for s in STATUTS_HAUT_BAS:
            ax.plot(x, taux[s].values, color=cfg.COULEUR_STATUT[s], lw=2.2, marker="o", ms=6,
                    markeredgecolor="white", label=s)
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3)
    ax.set_ylim(0, vmax)
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=0))
    ax.grid(axis="y", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_ylabel("Présences / séances")
    ax.set_title("Présence aux lives selon le statut plateforme" + (f" · {niveau}" if niveau else ""),
                 pad=26 if len(x) > 1 else 12)
    fig.tight_layout()
    return fig


# --- 4. Nuage de points : un point par élève --------------------------------------------------------


def nuage(pl, lun, niveau: str | None = None):
    el = pl.eleves[(pl.eleves["lundi"] == lun) & pl.eleves["niveau_live"].isin(cfg.NIVEAUX_LIVE[:3])]
    if niveau:
        el = el[el["niveau"] == niveau]
    el = el[el["statut"].isin(cfg.STATUTS)].dropna(subset=["score", "taux_presence"])
    if len(el) < 3:
        return None
    rng = np.random.default_rng(0)   # léger décalage pour voir les points superposés (valeurs inchangées)
    fig, ax = plt.subplots(figsize=(8.8, 5.0))
    for s in [cfg.RISQUE, cfg.SURVEILLER, cfg.ENGAGE]:
        g = el[el["statut"] == s]
        ax.scatter(g["taux_presence"] + rng.uniform(-0.012, 0.012, len(g)), g["score"] + rng.uniform(-0.6, 0.6, len(g)),
                   s=20, color=cfg.COULEUR_STATUT[s], alpha=0.65, edgecolor="white", lw=0.4, label=f"{s} ({len(g)})")
    for v in (1 / 3, 2 / 3):
        ax.axvline(v, color=TEXTE2, ls=(0, (4, 3)), lw=1)
    for v in (cfg.SEUIL_RISQUE, cfg.SEUIL_ENGAGE):
        ax.axhline(v, color=TEXTE2, ls=(0, (4, 3)), lw=1)
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-3, 103)
    ax.xaxis.set_major_locator(mticker.FixedLocator([0, 1 / 3, 2 / 3, 1]))
    ax.xaxis.set_major_formatter(mticker.FixedFormatter(["0", "1/3", "2/3", "100 %"]))
    ax.set_xlabel("Présence live de la semaine (présences / séances)")
    ax.set_ylabel("Score plateforme /100")
    ax.grid(color=GRILLE, lw=0.6)
    ax.set_axisbelow(True)
    r = pl_.correlation(el)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3)
    ax.set_title(f"Un point par élève · semaine du {pl.libelles[lun]}" + (f" · {niveau}" if niveau else "") +
                 f"\nCorrélation score ↔ présence : {'—' if pd.isna(r) else f'{r:.2f}'.replace('.', ',')} "
                 f"({pl_.lecture_correlation(r).split(' :')[0]})", pad=26, fontsize=10)
    fig.tight_layout()
    return fig


# --- 5. Répartition live de chaque statut (barres 100 %) -----------------------------------------


def repartition(pl, lun, niveau: str | None = None):
    m = pl_.matrice(pl, lun, niveau)
    if m.values.sum() == 0:
        return None
    m = m.reindex(STATUTS_HAUT_BAS)
    part = m.div(m.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    fig, ax = plt.subplots(figsize=(8.8, 2.9))
    gauche = np.zeros(len(m))
    for c in part.columns:
        v = part[c].values
        ax.barh(range(len(m)), v, left=gauche, color=cfg.COULEURS_LIVE[c], label=c, height=0.6,
                edgecolor="white", lw=1)
        for i, val in enumerate(v):
            if val >= 0.07:
                ax.text(gauche[i] + val / 2, i, f"{val * 100:.0f} %", ha="center", va="center", fontsize=8,
                        color="white" if c in (cfg.LIVE_FORT, cfg.LIVE_MOYEN) else TEXTE)
        gauche += v
    ax.set_yticks(range(len(m)))
    ax.set_yticklabels([f"{s} ({int(m.loc[s].sum())})" for s in m.index], fontsize=8.5)
    ax.invert_yaxis()
    _pct_axe(ax, "x")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(part.columns), fontsize=8)
    ax.set_title(f"Présence live de chaque statut · semaine du {pl.libelles[lun]}" + (f" · {niveau}" if niveau else ""),
                 pad=26)
    fig.tight_layout()
    return fig
