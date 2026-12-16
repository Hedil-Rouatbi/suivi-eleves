"""Graphiques statistiques (Matplotlib) : les mêmes figures s'affichent dans l'application et dans le PDF.

Chaque fonction reçoit le résultat de l'analyse et renvoie une figure, ou None si les données manquent.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from core import config as cfg  # noqa: E402

TEXTE, TEXTE2, GRILLE = "#1f2328", "#5b6573", "#e9ebee"
BLEUS = LinearSegmentedColormap.from_list("bleus", ["#eef4fc", "#9ec5f4", "#2a78d6", "#0d366b"])
ROUGES = LinearSegmentedColormap.from_list("rouges", ["#fdf0ef", "#f1a29b", "#d6403b", "#7a1a22"])

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": TEXTE, "axes.labelcolor": TEXTE2,
    "xtick.color": TEXTE2, "ytick.color": TEXTE2, "axes.edgecolor": "#c9cdd2", "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.titlepad": 12, "figure.dpi": 110, "savefig.dpi": 200,
    "legend.frameon": False, "legend.fontsize": 8.5,
})


def _lib(ps: pd.DataFrame) -> pd.Series:
    return ps["niveau"].astype(str) + " · " + ps["section"].astype(str)


def _pct(x, dec=0):
    return f"{x * 100:.{dec}f} %".replace(".", ",")


def _grille_x(ax):
    ax.grid(axis="x", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)


# --- 1. Répartition globale ---------------------------------------------------------------

def donut_statuts(res):
    d = res.detail
    cats = cfg.STATUTS + [cfg.NON_EVALUE]
    n = [int((d["statut"] == c).sum()) for c in cats]
    cats, n = zip(*[(c, k) for c, k in zip(cats, n) if k > 0])
    return _donut(cats, n, [cfg.COULEURS[c] for c in cats], "Répartition des statuts", "élèves")


def _donut(labels, valeurs, couleurs, titre, unite):
    total = sum(valeurs)
    if total == 0:
        return None
    fig, ax = plt.subplots(figsize=(4.4, 2.8))
    ax.pie(valeurs, colors=couleurs, startangle=90, counterclock=False,
           wedgeprops=dict(width=0.36, edgecolor="white", linewidth=2))
    ax.text(0, 0.08, f"{total}", ha="center", va="center", fontsize=18, fontweight="bold")
    ax.text(0, -0.2, unite, ha="center", va="center", fontsize=9, color=TEXTE2)
    ax.legend([Patch(color=c) for c in couleurs],
              [f"{l}  {v} ({_pct(v / total, 1)})" for l, v in zip(labels, valeurs)],
              loc="center left", bbox_to_anchor=(1.0, 0.5), handlelength=1, handleheight=1)
    ax.set_title(titre)
    ax.set_aspect("equal")
    return fig


def donut_risque(res):
    return _donut_cats(res, cfg.CATEGORIES_RISQUE, "Élèves à risque : présence aux lives", "à risque")


def donut_surveiller(res):
    return _donut_cats(res, cfg.CATEGORIES_SURVEILLER, "Élèves à surveiller : présence aux lives", "à surveiller")


def _donut_cats(res, cats, titre, unite):
    d = res.detail
    n = [int((d["categorie"] == c).sum()) for c in cats]
    paires = [(c, k) for c, k in zip(cats, n) if k > 0]
    if not paires:
        return None
    cats, n = zip(*paires)
    return _donut(cats, n, [cfg.COULEURS[c] for c in cats], titre, unite)


# --- 2. Barres par section ----------------------------------------------------------------

def statuts_par_section(res):
    ps = res.par_section[res.par_section["evalues"] > 0]
    if ps.empty:
        return None
    lib = _lib(ps)
    fig, ax = plt.subplots(figsize=(8.6, 0.36 * len(ps) + 1.4))
    gauche = np.zeros(len(ps))
    for s in cfg.STATUTS:
        v = (ps[f"n_{s}"] / ps["evalues"]).values
        ax.barh(lib, v, left=gauche, color=cfg.COULEURS[s], height=0.68, edgecolor="white", linewidth=1.5, label=s)
        for y, (g, w, k) in enumerate(zip(gauche, v, ps[f"n_{s}"])):
            if w >= 0.08:
                ax.text(g + w / 2, y, f"{w * 100:.0f} %", ha="center", va="center", fontsize=7.5,
                        color="white" if s != cfg.SURVEILLER else TEXTE)
        gauche += v
    for y, t in enumerate(ps["evalues"]):
        ax.text(1.01, y, f"n={t}", va="center", fontsize=7.5, color=TEXTE2)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.08)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.legend(ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.set_title("Répartition des statuts par section", pad=24)
    ax.tick_params(axis="y", length=0)
    return fig


def _barres_categories(res, cats, statut, titre):
    ps = res.par_section[res.par_section[f"n_{statut}"] > 0].copy()
    if ps.empty:
        return None
    ps = ps.sort_values(f"n_{statut}", ascending=True)
    cats = [c for c in cats if ps[c].sum() > 0]
    lib = _lib(ps)
    fig, ax = plt.subplots(figsize=(8.6, 0.36 * len(ps) + 1.4))
    gauche = np.zeros(len(ps))
    for c in cats:
        v = ps[c].values
        ax.barh(lib, v, left=gauche, color=cfg.COULEURS[c], height=0.68, edgecolor="white", linewidth=1.5, label=c)
        for y, (g, w) in enumerate(zip(gauche, v)):
            if w >= 2:
                ax.text(g + w / 2, y, str(int(w)), ha="center", va="center", fontsize=7.5,
                        color=TEXTE if c in (cfg.S_POS, cfg.R_POS, cfg.R_MANQ, cfg.S_MANQ) else "white")
        gauche += v
    for y, t in enumerate(gauche):
        ax.text(t + 0.3, y, str(int(t)), va="center", fontsize=8, fontweight="bold")
    ax.set_xlim(0, gauche.max() * 1.1 + 1)
    _grille_x(ax)
    ax.legend(ncol=len(cats), loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.set_title(titre, pad=24)
    ax.set_xlabel("Nombre d'élèves")
    ax.tick_params(axis="y", length=0)
    return fig


def risque_par_section(res):
    return _barres_categories(res, cfg.CATEGORIES_RISQUE, cfg.RISQUE, "Élèves à risque par section")


def surveiller_par_section(res):
    return _barres_categories(res, cfg.CATEGORIES_SURVEILLER, cfg.SURVEILLER, "Élèves à surveiller par section")


# --- 3. Distributions de la présence ---------------------------------------------------------

def _kde(x, grille):
    from scipy.stats import gaussian_kde
    if len(x) < 5 or np.std(x) == 0:
        return None
    return gaussian_kde(x, bw_method=0.25)(grille)


def _histogramme(res, statut, titre):
    x = res.detail.loc[res.detail["statut"] == statut, "taux_presence"].dropna().values
    if len(x) == 0:
        return None
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    zones = ([(0, 1 / 3, cfg.R_NEG), (1 / 3, 2 / 3, cfg.R_INT), (2 / 3, 1.0001, cfg.R_POS)] if statut == cfg.RISQUE
             else [(0, 2 / 3, cfg.S_NEG), (2 / 3, 1.0001, cfg.S_POS)])
    for a, b, c in zones:
        ax.axvspan(a, min(b, 1), color=cfg.COULEURS[c], alpha=0.10, lw=0)
        n = int((res.detail["categorie"] == c).sum())   # même décompte que les tableaux
        ax.text((a + min(b, 1)) / 2, 1.02, f"{c.replace(statut + ' ', '')}\n{n} élèves", transform=ax.get_xaxis_transform(),
                ha="center", va="bottom", fontsize=8, color=TEXTE2)
    bins = np.linspace(0, 1, 21)
    ax.hist(x, bins=bins, color=cfg.COULEUR_STATUT[statut], alpha=0.85, edgecolor="white", linewidth=1.2)
    for s in ([1 / 3, 2 / 3] if statut == cfg.RISQUE else [2 / 3]):
        ax.axvline(s, color=TEXTE, ls="--", lw=1)
    grille = np.linspace(0, 1, 200)
    dens = _kde(x, grille)
    if dens is not None:
        ax2 = ax.twinx()
        ax2.plot(grille, dens, color=TEXTE, lw=1.6)
        ax2.set_yticks([])
        ax2.spines["right"].set_visible(False)
        ax2.set_ylim(0, dens.max() * 1.15)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Taux de présence aux lives (présences / séances passées)")
    ax.set_ylabel("Nombre d'élèves")
    ax.grid(axis="y", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_title(titre + f" (n={len(x)}, médiane {_pct(np.median(x))})", pad=34)
    return fig


def histo_risque(res):
    return _histogramme(res, cfg.RISQUE, "Distribution de la présence — à risque")


def histo_surveiller(res):
    return _histogramme(res, cfg.SURVEILLER, "Distribution de la présence — à surveiller")


def courbes_cumulees(res):
    """Courbe cumulée : part des élèves dont la présence est inférieure ou égale à x, par statut."""
    d = res.detail
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    trace = False
    for s in cfg.STATUTS:
        x = np.sort(d.loc[d["statut"] == s, "taux_presence"].dropna().values)
        if len(x) == 0:
            continue
        y = np.arange(1, len(x) + 1) / len(x)
        ax.step(np.r_[0, x, 1], np.r_[0, y, 1], where="post", color=cfg.COULEUR_STATUT[s], lw=2,
                label=f"{s} (n={len(x)}, médiane {_pct(np.median(x))})")
        trace = True
    if not trace:
        plt.close(fig)
        return None
    for s in (1 / 3, 2 / 3):
        ax.axvline(s, color=TEXTE2, ls="--", lw=0.9)
    ax.text(1 / 3, 1.01, "1/3", transform=ax.get_xaxis_transform(), ha="center", fontsize=8, color=TEXTE2)
    ax.text(2 / 3, 1.01, "2/3", transform=ax.get_xaxis_transform(), ha="center", fontsize=8, color=TEXTE2)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    for a in (ax.xaxis, ax.yaxis):
        a.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.grid(color=GRILLE, lw=0.8)
    ax.set_xlabel("Taux de présence aux lives")
    ax.set_ylabel("Part cumulée des élèves")
    ax.legend(loc="lower right")
    ax.set_title("Courbes cumulées de la présence par statut", pad=18)
    return fig


def boites_presence(res):
    d = res.detail
    data, labels, couleurs = [], [], []
    for s in cfg.STATUTS:
        x = d.loc[d["statut"] == s, "taux_presence"].dropna().values
        if len(x):
            data.append(x)
            labels.append(f"{s}\n(n={len(x)})")
            couleurs.append(cfg.COULEUR_STATUT[s])
    if not data:
        return None
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    bp = ax.boxplot(data, orientation="horizontal", widths=0.5, patch_artist=True, showfliers=False,
                    medianprops=dict(color=TEXTE, lw=1.6), whiskerprops=dict(color=TEXTE2),
                    capprops=dict(color=TEXTE2))
    for b, c in zip(bp["boxes"], couleurs):
        b.set(facecolor=c, alpha=0.35, edgecolor=c)
    rng = np.random.default_rng(0)
    for i, (x, c) in enumerate(zip(data, couleurs), start=1):
        ax.scatter(x, i + rng.uniform(-0.17, 0.17, len(x)), s=9, color=c, alpha=0.65, edgecolors="white",
                   linewidths=0.3)
        ax.text(1.02, i, f"moy. {_pct(np.mean(x))}", va="center", fontsize=8, color=TEXTE2,
                transform=ax.get_yaxis_transform())
    ax.set_yticks(range(1, len(labels) + 1), labels)
    for s in (1 / 3, 2 / 3):
        ax.axvline(s, color=TEXTE2, ls="--", lw=0.9)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    _grille_x(ax)
    ax.set_xlabel("Taux de présence aux lives")
    ax.set_title("Dispersion de la présence par statut")
    ax.tick_params(axis="y", length=0)
    return fig


def score_presence(res):
    d = res.detail[res.detail["score"].notna() & res.detail["taux_presence"].notna()
                   & res.detail["statut"].isin(cfg.STATUTS)]
    if len(d) < 3:
        return None
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    for s in cfg.STATUTS:
        t = d[d["statut"] == s]
        ax.scatter(t["taux_presence"], t["score"], s=16, color=cfg.COULEUR_STATUT[s], alpha=0.7,
                   edgecolors="white", linewidths=0.4, label=f"{s} (n={len(t)})")
    x, y = d["taux_presence"].values, d["score"].values
    if np.std(x) > 0:
        a, b = np.polyfit(x, y, 1)
        r = np.corrcoef(x, y)[0, 1]
        xs = np.linspace(0, 1, 50)
        ax.plot(xs, a * xs + b, color=TEXTE, lw=1.4, ls="-")
        ax.text(0.99, 0.97, f"corrélation r = {r:.2f}".replace(".", ","), transform=ax.transAxes, ha="right",
                va="top", fontsize=9, fontweight="bold")
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.grid(color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("Taux de présence aux lives")
    ax.set_ylabel("Score d'engagement /100")
    ax.legend(loc="upper left")
    ax.set_title("Score plateforme et présence aux lives")
    return fig


# --- 4. Heatmaps -------------------------------------------------------------------------------

def _heatmap(mat: pd.DataFrame, annot: pd.DataFrame, titre, cmap, vmax=1.0, largeur=8.6, rot=30):
    fig, ax = plt.subplots(figsize=(largeur, 0.42 * len(mat) + 1.9))
    m = np.ma.masked_invalid(mat.values.astype(float))
    im = ax.imshow(m, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
    ax.set_facecolor("#f4f5f6")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat.values[i, j]
            if pd.notna(v):
                ax.text(j, i, annot.values[i, j], ha="center", va="center", fontsize=7.5,
                        color="white" if v / vmax > 0.55 else TEXTE)
    ax.set_xticks(range(mat.shape[1]), mat.columns, rotation=rot, ha="right" if rot else "center")
    ax.set_yticks(range(mat.shape[0]), mat.index)
    ax.set_xticks(np.arange(-0.5, mat.shape[1]), minor=True)
    ax.set_yticks(np.arange(-0.5, mat.shape[0]), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="both", length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02, format=matplotlib.ticker.PercentFormatter(1.0))
    cb.outline.set_visible(False)
    ax.set_title(titre)
    return fig


def heatmap_categories(res):
    """Pour chaque section : part de chaque catégorie de suivi (élèves évalués)."""
    ps = res.par_section[res.par_section["evalues"] > 0].copy()
    if ps.empty:
        return None
    cats = [c for c in cfg.CATEGORIES + [cfg.S_MANQ, cfg.R_MANQ] if ps[c].sum() > 0]
    mat = pd.DataFrame({c: ps[c].values / ps["evalues"].values for c in cats}, index=_lib(ps))
    annot = pd.DataFrame({c: [f"{n}\n{_pct(p)}" for n, p in zip(ps[c], mat[c])] for c in cats}, index=mat.index)
    mat.columns = [c.replace("À surveiller – ", "Surveiller\n").replace("À risque – ", "Risque\n")
                   .replace("À surveiller ", "Surveiller\n").replace("À risque ", "Risque\n") for c in cats]
    annot.columns = mat.columns
    return _heatmap(mat, annot, "Heatmap des catégories de suivi par section (part des élèves)",
                    BLEUS, vmax=max(0.6, float(np.nanmax(mat.values))), rot=0)


def _matrice_niveau_section(ps, valeurs):
    t = ps.assign(v=valeurs)
    mat = t.pivot(index="niveau", columns="section", values="v")
    niv = sorted(mat.index, key=lambda n: (cfg.NIVEAUX_CONNUS.index(n) if n in cfg.NIVEAUX_CONNUS else 99, n))
    return mat.loc[niv]


def heatmap_risque(res):
    ps = res.par_section[res.par_section["evalues"] > 0]
    if ps.empty:
        return None
    mat = _matrice_niveau_section(ps, (ps["n_" + cfg.RISQUE] / ps["evalues"]).values)
    n = _matrice_niveau_section(ps, [f"{_pct(p)}\n{k}/{t}" for p, k, t in
                                     zip(ps["n_" + cfg.RISQUE] / ps["evalues"], ps["n_" + cfg.RISQUE], ps["evalues"])])
    return _heatmap(mat, n.reindex_like(mat), "Heatmap : part d'élèves à risque (niveau × section)", ROUGES, vmax=1.0)


def heatmap_presence(res):
    ps = res.par_section[res.par_section["taux_presence_moyen"].notna()]
    if ps.empty:
        return None
    mat = _matrice_niveau_section(ps, ps["taux_presence_moyen"].values)
    annot = mat.map(lambda v: _pct(v) if pd.notna(v) else "")
    return _heatmap(mat, annot, "Heatmap : présence moyenne aux lives (niveau × section)", BLEUS, vmax=1.0)


# --- 5. Courbes par niveau ---------------------------------------------------------------------

def courbes_par_niveau(res):
    d = res.detail[res.detail["niveau"].notna()]
    niveaux = sorted(d["niveau"].unique(), key=lambda n: (cfg.NIVEAUX_CONNUS.index(n) if n in cfg.NIVEAUX_CONNUS else 99, n))
    if len(niveaux) < 2:
        return None
    series = {
        "Positifs parmi les à risque": (cfg.RISQUE, cfg.R_POS, cfg.COULEURS[cfg.R_POS], "-"),
        "Négatifs parmi les à risque": (cfg.RISQUE, cfg.R_NEG, cfg.COULEURS[cfg.R_NEG], "-"),
        "Positifs parmi les à surveiller": (cfg.SURVEILLER, cfg.S_POS, cfg.COULEURS[cfg.S_POS], "--"),
        "Négatifs parmi les à surveiller": (cfg.SURVEILLER, cfg.S_NEG, cfg.COULEURS[cfg.S_NEG], "--"),
    }
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    for nom, (statut, cat, couleur, style) in series.items():
        ys = []
        for n in niveaux:
            g = d[(d["niveau"] == n) & (d["statut"] == statut)]
            ys.append((g["categorie"] == cat).sum() / len(g) if len(g) else np.nan)
        ax.plot(niveaux, ys, style, marker="o", ms=6, lw=2, color=couleur, label=nom,
                markeredgecolor="white", markeredgewidth=1)
        dernier = [y for y in ys if pd.notna(y)]
        if dernier:
            ax.annotate(_pct(dernier[-1]), (len(niveaux) - 1, dernier[-1]), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=8, color=TEXTE2)
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.grid(axis="y", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(ncol=2, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.set_title("Évolution par niveau : part de positifs et de négatifs", pad=36)
    return fig


# --- Catalogue : ordre d'affichage dans l'application et dans le rapport --------------------

CATALOGUE = [
    ("Vue d'ensemble", [donut_statuts, statuts_par_section, heatmap_risque]),
    ("À risque", [donut_risque, risque_par_section, histo_risque]),
    ("À surveiller", [donut_surveiller, surveiller_par_section, histo_surveiller]),
    ("Heatmaps", [heatmap_categories, heatmap_presence]),
    ("Statistiques", [courbes_cumulees, boites_presence, courbes_par_niveau, score_presence]),
]
