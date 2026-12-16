"""Graphiques de l'évolution par semaine (mêmes figures dans l'application et dans le PDF)."""

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from core import config as cfg
from core.graphiques import GRILLE, TEXTE, TEXTE2  # même style que l'analyse live
from core.hebdo import groupes, libelle_groupe, ordre_groupes, seuil, tableau_pivot

# Couleurs des courbes (une par section ou niveau), ordre fixe validé pour le daltonisme
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]

RAMPES = {
    cfg.RISQUE: ["#fdf0ef", "#f1a29b", "#d6403b", "#7a1a22"],
    cfg.SURVEILLER: ["#fdf6e6", "#f3d38a", "#dda01c", "#7a5200"],
    cfg.ENGAGE: ["#ecf7ef", "#9fd4ad", "#1e8e3e", "#0c4a1e"],
}


NOM = {cfg.RISQUE: "à risque", cfg.SURVEILLER: "à surveiller", cfg.ENGAGE: "engagés"}


def _axe_pct(ax, vmax):
    ax.set_ylim(0, vmax)
    ax.yaxis.set_major_locator(mticker.MultipleLocator(0.1 if vmax > 0.3 else 0.05))
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=0))
    ax.grid(axis="y", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)


SEUIL_COULEUR = {"max": "#a61b1b", "min": "#3d4651"}


def _ligne_seuil(ax, sens: str, valeur: float, texte=True):
    """Ligne horizontale de l'objectif : < 40 % (à risque) ou > 30 % (à surveiller, engagés)."""
    c = SEUIL_COULEUR[sens]
    ax.axhline(valeur, color=c, ls=(0, (5, 3)), lw=1.3, zorder=1)
    if texte:
        ax.text(0.005, valeur, f" objectif {'<' if sens == 'max' else '>'} {valeur * 100:.0f} %",
                transform=ax.get_yaxis_transform(), va="bottom", ha="left", fontsize=7.5, color=c,
                fontweight="bold")


def _axe_x(ax, x):
    ax.tick_params(axis="x", labelsize=7.5, rotation=0 if len(x) <= 5 else 40)
    if len(x) > 5:
        for t in ax.get_xticklabels():
            t.set_ha("right")


def _vmax(p: pd.DataFrame) -> float:
    m = np.nanmax(p.values) if p.notna().any().any() else 1
    return min(1.0, max(0.2, np.ceil((m + 0.08) * 10) / 10))


def _tracer(ax, x, y, couleur, label, epais=2.0, style="-", etiquettes=None):
    ax.plot(x, y, style, color=couleur, lw=epais, marker="o", ms=6, markeredgecolor="white",
            markeredgewidth=1.2, label=label)
    v = [(i, val) for i, val in enumerate(y) if pd.notna(val)]
    if v and etiquettes is not None:
        etiquettes.append((len(x) - 1, v[-1][1], couleur))


def _etiquettes_fin(ax, etiquettes, vmax):
    """Valeur de la dernière semaine au bout de chaque courbe, écartées pour ne pas se chevaucher."""
    if not etiquettes:
        return
    ecart = vmax * 0.055
    tri = sorted(etiquettes, key=lambda e: e[1])
    ys = []
    for _, val, _ in tri:
        ys.append(max(val, ys[-1] + ecart) if ys else val)
    depasse = ys[-1] - (vmax - ecart / 2)
    if depasse > 0:
        ys = [y - depasse for y in ys]
    for (xi, val, couleur), y in zip(tri, ys):
        ax.annotate(f"{val * 100:.0f} %", (xi, val), xytext=(xi + 0.12, y), textcoords="data", va="center",
                    fontsize=8, color=TEXTE, fontweight="bold",
                    arrowprops=dict(arrowstyle="-", color=couleur, lw=0.8) if abs(y - val) > 1e-9 else None)
    ax.set_xlim(-0.25, len(ax.get_xticks()) - 0.45)


def courbes(ev, statut: str, vue: str, selection: list | None = None):
    """Axe horizontal : semaines · axe vertical : % du statut · une courbe par section (ou niveau).

    Vue « sections » : un petit graphique par niveau (sections du niveau), même échelle.
    Vue « niveaux » : un seul graphique, une courbe par niveau + l'ensemble en pointillés.
    """
    p = tableau_pivot(ev, statut, vue, "pct")
    if p.empty or len(p.columns) == 0:
        return None
    total = p.loc["TOTAL"]
    p = p.drop(index="TOTAL")
    if selection:
        p = p.loc[[g for g in p.index if g in selection]]
    if p.empty:
        return None
    x = list(p.columns)
    sens, val = seuil(statut)
    vmax = max(_vmax(pd.concat([p, total.to_frame().T])), min(1.0, val + 0.1))

    if vue == "niveaux":
        fig, ax = plt.subplots(figsize=(8.8, 4.2))
        et = []
        for k, (g, r) in enumerate(p.iterrows()):
            _tracer(ax, x, r.values, SERIES[k % len(SERIES)], g, etiquettes=et)
        _tracer(ax, x, total.values, "#8b8f96", "Ensemble", epais=1.6, style="--")
        _axe_pct(ax, vmax)
        _ligne_seuil(ax, sens, val)
        _etiquettes_fin(ax, et, vmax)
        _axe_x(ax, x)
        ax.legend(ncol=min(6, len(p) + 1), loc="lower left", bbox_to_anchor=(0, 1.0))
        ax.set_title(f"% d'élèves {NOM[statut]} par semaine et par niveau", pad=30)
        return fig

    niveaux = list(dict.fromkeys(g.split(" · ")[0] for g in p.index))
    ncol = 2 if len(niveaux) > 1 else 1
    nrow = int(np.ceil(len(niveaux) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(11, 3.4 * nrow + 0.8), squeeze=False, sharey=True)
    for ax, niv in zip(axes.flat, niveaux):
        lignes = p[[g.split(" · ")[0] == niv for g in p.index]]
        et = []
        for k, (g, r) in enumerate(lignes.iterrows()):
            _tracer(ax, x, r.values, SERIES[k % len(SERIES)], g.split(" · ", 1)[1], etiquettes=et)
        ax.plot(x, total.values, "--", color="#b8bcc2", lw=1.2, zorder=0)
        _axe_pct(ax, vmax)
        _ligne_seuil(ax, sens, val)
        _etiquettes_fin(ax, et, vmax)
        ax.set_title(niv, fontsize=10, pad=6)
        _axe_x(ax, x)
        ax.legend(loc="upper left", bbox_to_anchor=(0, -0.13 if len(x) <= 5 else -0.3), fontsize=7.5, ncol=2,
                  handlelength=1.6)
    for ax in list(axes.flat)[len(niveaux):]:
        ax.set_visible(False)
    fig.suptitle(f"% d'élèves {NOM[statut]} par semaine et par section  (pointillés gris : ensemble)",
                 x=0.01, ha="left", fontsize=11, fontweight="bold", color=TEXTE)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    return fig


def heatmap(ev, statut: str, vue: str):
    """Sections (ou niveaux) en lignes × semaines en colonnes, couleur = % du statut."""
    p = tableau_pivot(ev, statut, vue, "pct")
    n = tableau_pivot(ev, statut, vue, "n")
    if p.empty or len(p.columns) == 0:
        return None
    cmap = LinearSegmentedColormap.from_list("r", RAMPES[statut])
    fig, ax = plt.subplots(figsize=(max(6.5, 1.25 * len(p.columns) + 4), 0.42 * len(p) + 1.6))
    im = ax.imshow(np.ma.masked_invalid(p.values.astype(float)), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    ax.set_facecolor("#f4f5f6")
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]
            if pd.notna(v):
                ax.text(j, i, f"{v * 100:.0f} %\n({int(n.values[i, j])})", ha="center", va="center", fontsize=7.5,
                        color="white" if v > 0.55 else TEXTE, fontweight="bold" if p.index[i] == "TOTAL" else None)
    ax.set_xticks(range(p.shape[1]), p.columns)
    ax.set_yticks(range(p.shape[0]), p.index)
    ax.xaxis.tick_top()
    ax.set_xticks(np.arange(-0.5, p.shape[1]), minor=True)
    ax.set_yticks(np.arange(-0.5, p.shape[0]), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.axhline(p.shape[0] - 1.5, color=TEXTE2, lw=1.2)
    ax.tick_params(which="both", length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02, format=mticker.PercentFormatter(1.0))
    cb.outline.set_visible(False)
    ax.set_title(f"Heatmap : % d'élèves {NOM[statut]} ({'section' if vue == 'sections' else 'niveau'} × semaine)",
                 pad=28)
    return fig


def repartition_semaines(ev):
    """Barres empilées : répartition des trois statuts chaque semaine (ensemble des élèves)."""
    t = ev.comptes[ev.comptes["niveau"] == "Tous niveaux"].set_index("lundi").reindex(ev.semaines)
    if t.empty:
        return None
    x = [ev.libelles[s] for s in ev.semaines]
    fig, ax = plt.subplots(figsize=(8.8, 3.9))
    bas = np.zeros(len(t))
    for s in (cfg.ENGAGE, cfg.SURVEILLER, cfg.RISQUE):
        v = t[f"pct_{s}"].fillna(0).values
        ax.bar(x, v, bottom=bas, color=cfg.COULEUR_STATUT[s], width=0.6, edgecolor="white", linewidth=1.5, label=s)
        for i, (b, h) in enumerate(zip(bas, v)):
            if h >= 0.06:
                ax.text(i, b + h / 2, f"{h * 100:.0f} %", ha="center", va="center", fontsize=8,
                        color=TEXTE if s == cfg.SURVEILLER else "white")
        bas += v
    for i, e in enumerate(t["evalues"]):
        ax.text(i, 1.02, f"n={int(e)}", ha="center", fontsize=7.5, color=TEXTE2)
    _axe_pct(ax, 1.08)
    ax.set_yticks([0, .2, .4, .6, .8, 1])
    ax.legend(ncol=3, loc="lower left", bbox_to_anchor=(0, 1.06))
    ax.set_title("Répartition des statuts par semaine (ensemble des élèves)", pad=34)
    return fig


def trois_statuts(ev):
    """Les trois statuts en courbes pour l'ensemble des élèves."""
    t = ev.comptes[ev.comptes["niveau"] == "Tous niveaux"].set_index("lundi").reindex(ev.semaines)
    if t.empty:
        return None
    x = [ev.libelles[s] for s in ev.semaines]
    fig, ax = plt.subplots(figsize=(8.8, 3.8))
    et = []
    for s in cfg.STATUTS:
        _tracer(ax, x, t[f"pct_{s}"].values, cfg.COULEUR_STATUT[s], s, etiquettes=et)
    _axe_pct(ax, 1.0)
    _ligne_seuil(ax, "max", cfg.OBJECTIF_RISQUE_MAX)
    _ligne_seuil(ax, "min", cfg.OBJECTIF_ENGAGE_MIN)
    _etiquettes_fin(ax, et, 1.0)
    _axe_x(ax, x)
    ax.legend(ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.set_title("Évolution des trois statuts (ensemble des élèves)", pad=28)
    return fig


# --- Trois statuts par section (ou par niveau), avec les seuils 40 % et 30 % -----------------------

def liste_groupes(ev, vue: str) -> list[str]:
    return ordre_groupes(groupes(ev, vue), vue)


def paquets_groupes(ev, vue: str) -> list[tuple[str, list[str]]]:
    """Découpage pour l'affichage : un paquet par niveau (vue sections) ou un seul paquet (vue niveaux)."""
    g = liste_groupes(ev, vue)
    if vue == "niveaux":
        return [("Tous les niveaux", g)]
    out = {}
    for x in g:
        out.setdefault(x.split(" · ")[0], []).append(x)
    return list(out.items())


def trois_statuts_groupes(ev, vue: str, selection: list[str], titre: str = ""):
    """Un petit graphique par section : courbes À risque, À surveiller, Engagé + lignes d'objectif 40 % / 30 %.

    Le titre de chaque graphique indique, pour la dernière semaine, les objectifs atteints (✓) ou non (✗).
    """
    t = groupes(ev, vue).copy()
    if t.empty or not selection:
        return None
    t["groupe"] = libelle_groupe(t, vue)
    x = [ev.libelles[s] for s in ev.semaines]
    # Grille de 3 colonnes (2 pour 4 graphiques) : même taille de graphique quel que soit le nombre de sections
    ncol = 2 if len(selection) == 4 else 3
    nrow = int(np.ceil(len(selection) / ncol))
    larg = 6.0 if ncol == 2 else 3.9
    haut = 3.25 * nrow + 0.9
    fig, axes = plt.subplots(nrow, ncol, figsize=(larg * ncol + 0.6, haut), squeeze=False, sharey=True)
    for ax, g in zip(axes.flat, selection):
        d = t[t["groupe"] == g].set_index("lundi").reindex(ev.semaines)
        et = []
        for s in cfg.STATUTS[::-1]:
            _tracer(ax, x, d[f"pct_{s}"].values, cfg.COULEUR_STATUT[s], s, epais=1.8, etiquettes=et)
        _axe_pct(ax, 1.0)
        ax.yaxis.set_major_locator(mticker.MultipleLocator(0.2))
        _ligne_seuil(ax, "max", cfg.OBJECTIF_RISQUE_MAX, texte=False)
        _ligne_seuil(ax, "min", cfg.OBJECTIF_ENGAGE_MIN, texte=False)
        _etiquettes_fin(ax, et, 1.0)
        _axe_x(ax, x)
        dern = d.dropna(subset=["evalues"]).iloc[-1] if d["evalues"].notna().any() else None
        etat = ""
        if dern is not None:
            ok_r = dern[f"pct_{cfg.RISQUE}"] < cfg.OBJECTIF_RISQUE_MAX
            ok_s = dern[f"pct_{cfg.SURVEILLER}"] > cfg.OBJECTIF_ENGAGE_MIN
            ok_e = dern[f"pct_{cfg.ENGAGE}"] > cfg.OBJECTIF_ENGAGE_MIN
            r, e = f"{cfg.OBJECTIF_RISQUE_MAX * 100:g}", f"{cfg.OBJECTIF_ENGAGE_MIN * 100:g}"
            etat = (f"\nrisque<{r} {'✓' if ok_r else '✗'}   surv.>{e} {'✓' if ok_s else '✗'}   "
                    f"engagés>{e} {'✓' if ok_e else '✗'}   (n={int(dern['evalues'])})")
        ax.set_title(g.split(" · ", 1)[-1] + etat if vue == "sections" else g + etat, fontsize=9, pad=5,
                     linespacing=1.5)
    for ax in list(axes.flat)[len(selection):]:
        ax.set_visible(False)
    poignees = [plt.Line2D([], [], color=cfg.COULEUR_STATUT[s], lw=2, marker="o") for s in cfg.STATUTS[::-1]]
    poignees += [plt.Line2D([], [], color=SEUIL_COULEUR["max"], ls=(0, (5, 3)), lw=1.3),
                 plt.Line2D([], [], color=SEUIL_COULEUR["min"], ls=(0, (5, 3)), lw=1.3)]
    fig.legend(poignees, cfg.STATUTS[::-1] + [f"objectif à risque < {cfg.seuil_txt(cfg.OBJECTIF_RISQUE_MAX)}",
                          f"objectif surveiller / engagés > {cfg.seuil_txt(cfg.OBJECTIF_ENGAGE_MIN)}"],
               loc="upper left", bbox_to_anchor=(0.01, 1 - 0.32 / haut), ncol=5, fontsize=8, frameon=False)
    fig.suptitle(titre or "Les trois statuts par semaine", x=0.01, ha="left", fontsize=11, fontweight="bold",
                 color=TEXTE)
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.62 / haut))
    return fig
