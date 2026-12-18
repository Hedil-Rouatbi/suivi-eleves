# Suivi des élèves

Application Streamlit qui automatise le suivi fait à la main par l'équipe Support et produit des
**rapports statistiques en graphiques** (courbes, heatmaps, distributions). Aucune donnée n'est intégrée :
on importe les exports du dashboard à chaque utilisation.

La **barre de navigation** en haut propose trois analyses :

| Analyse | Fichiers à importer | Résultat |
|---|---|---|
| **Live × engagement** | 1 fichier élèves + 1 fichier séances live | positifs / intermédiaires / négatifs selon la présence |
| **Évolution par semaine** | autant de fichiers d'engagement que de semaines | % d'engagés, à surveiller et à risque par section et par semaine |
| **Plateforme × Live** | chaque semaine : 1 fichier engagement + 1 fichier live | plateforme et présence live comparées, matrice, élèves par profil |

## Analyse 1 — Live × engagement (la méthode manuelle)

1. Lit le **Statut** de chaque élève dans le fichier élèves (À risque, À surveiller, Engagé).
2. Retrouve chaque élève dans le fichier des **séances live** (par Student ID, sinon par nom après validation).
3. Compare **Présences / Séances passées** :

| Statut | Positif | Intermédiaire | Négatif |
|---|---|---|---|
| À risque | ≥ 2/3 des séances | entre 1/3 et 2/3 | < 1/3 |
| À surveiller | ≥ 2/3 | — | < 2/3 |
| Engagé | figure dans les graphiques globaux, sans classification | | |

Exactement 2/3 compte comme positif ; exactement 1/3 compte comme intermédiaire.
Élève introuvable dans le fichier live ou 0 séance passée : « live manquant » (jamais compté comme absent).

4. Compte tout par niveau et section, et trace les graphiques.

### Liste d'appels (replays + récence + priorité)

- **Replays** : « Rattrape en replay » si les vues replay couvrent au moins 50 % des séances manquées.
- **Récence** : jours entre la date des données (date la plus récente des fichiers) et la colonne
  « Dernière séance » du fichier live ; « Dernière activité » du fichier élèves est aussi prise en compte.
  Inactif = 0 présence ou plus de 14 jours.
- **Priorités** (règles écrites, pas de score caché) :
  - **P1 · Urgent** : à risque négatif, ne rattrape pas en replay, inactif ;
  - **P2 · Prioritaire** : à risque négatif sans rattrapage ; ou à risque intermédiaire / à surveiller négatif,
    sans rattrapage et inactif ;
  - **P3 · À suivre** : les autres à risque et à surveiller négatifs, et les données live manquantes.
- Pour chaque élève : **Pourquoi** (ses chiffres) et **Action suggérée**.
- Exports : **PDF** (liste expliquée, prête à imprimer) et **Excel à remplir** (Contacté le, Résultat en liste
  déroulante, Commentaire ; téléphone inclus, usage interne).
- **Tableau par section** affiché avec explication de chaque colonne, couleurs (% à risque vs objectif, P1),
  et export **PDF**.

Réglages (seuil replay, jours d'inactivité, date des données) : dans l'application, ou valeurs par défaut
`SEUIL_REPLAY` et `JOURS_INACTIF` dans `core/config.py`.

## Analyse 2 — Évolution par semaine

1. Importer plusieurs fichiers d'engagement (un par semaine, sans limite), en une seule fois.
2. **Date de chaque fichier** : lue dans le nom du fichier (`fiches-eleves_2026-10-13.xlsx`, `export 13-10-2026.xlsx`,
   `fiches-20261013.xlsx`…) ; sinon, date la plus récente de la colonne « Dernière activité ». Elle est affichée
   dans un tableau et **modifiable** avant de lancer l'analyse. Le fichier est rangé dans la semaine (lundi) de cette date.
3. Plusieurs fichiers dans la même semaine : seul le plus récent est pris en compte. Un élève présent deux fois
   dans un fichier n'est compté qu'une fois.
4. Pour chaque semaine et chaque section : % = élèves du statut / élèves évalués de la section
   (les « Pas encore évalué » sont exclus de la base).

Les graphiques et tableaux affichent la **date du fichier** (ex. 12/10/2026), pas le numéro de semaine.

Objectifs tracés en pointillés sur chaque courbe : **à risque < 40 %**, **à surveiller et engagés > 30 %**
(modifiables dans `core/config.py`).

Résultats :
- **Courbes** : % d'un statut, une courbe par section (un graphique par niveau) ou par niveau, avec la ligne d'objectif ;
- **3 statuts par section** : un graphique par section (et par niveau) avec À risque, À surveiller et Engagé
  semaine par semaine, les lignes 40 % et 30 %, et ✓ / ✗ selon l'atteinte des objectifs à la dernière date ;
- **Tableau** section × date « % (élèves / évalués) », **heatmap** section × date, évolution de l'ensemble.

Exports : rapport PDF (tous ces graphiques) et Excel (tableaux par section et par niveau, valeurs hors objectif en
rouge gras, effectifs, fichiers).

Essai : `exemples/hebdo_exemple_*.csv` (3 semaines fictives).

## Analyse 3 — Plateforme × Live

1. Importer les fichiers **engagement** d'un côté et les fichiers **live** de l'autre (un par semaine, autant de
   semaines que voulu). Les deux fichiers d'une même semaine (lundi → dimanche) sont associés par leur date :
   date dans le nom du fichier, sinon « Dernière activité » (engagement) ou « Dernière séance » (live). Modifiable.
2. Le fichier live est lu comme **celui de la semaine** (export filtré sur la semaine), pas comme un cumul.
3. Pour chaque élève et chaque semaine :
   - **Statut plateforme** : colonne « Statut » ;
   - **Présence live** : présences / séances passées → **Fort** (≥ 2/3), **Moyen** (1/3 à 2/3),
     **Faible** (au moins 1 live suivi, < 1/3), **Aucun live suivi** (au moins 1 séance, 0 présence) ;
     **Pas de live** si 0 séance (ni présent ni absent) ; **Live introuvable** si l'élève n'est pas dans le fichier live
     ou si la valeur est vide (une valeur vide n'est jamais un 0) ;
   - **Profil croisé**, **priorité** et **action** :

| Statut \ Live | Fort | Moyen | Faible | Aucun live suivi |
|---|---|---|---|---|
| Engagé | Engagé partout | Engagé, live irrégulier | Autonome, peu de live | Autonome, jamais en live |
| À surveiller | Live solide, plateforme moyenne (P3) | Moyen partout (P3) | Peu de live (P3) | S'éloigne des deux (P2) |
| À risque | Live oui, plateforme non (P3) | Fragile partout (P2) | Fragile, vient rarement (P2) | Décrochage double (P1 ; P2 s'il regarde des replays) |

Libellés, priorités et actions : `PROFILS_CROISES` dans `core/config.py`.

Résultats (filtres semaine, niveau, mesure plateforme, mesure live) :
- chiffres clés : score plateforme moyen, taux de présence live, % venus au moins une fois, décrochage double,
  corrélation score ↔ présence ;
- **Matrice** statut × présence live, et répartition live de chaque statut ;
- **Par section** et **Par niveau** : plateforme (bleu) et live (orange) sur la même échelle, semaine par semaine ;
- **Lien plateforme ↔ live** : présence live des engagés / à surveiller / à risque, nuage de points (un point par
  élève), corrélation par semaine ;
- **Tableau** section × semaine (plateforme | live | écart) ;
- **Élèves par profil** : liste filtrable (statut, profil, section, tendance) avec les lives de chaque semaine
  colorés, la tendance et l'action ; export PDF de la liste filtrée.

Exports : rapport PDF (graphiques + élèves P1/P2/P3) et Excel (élèves, matrices, tableaux, indicateurs, contrôles).
Mesures : plateforme = score moyen /100, % engagés ou % non à risque ; live = taux de présence ou % venus au moins
une fois.

Essai : `exemples/exemple_pl_engagement_*.csv` + `exemples/exemple_pl_live_*.csv` (3 semaines fictives).

## Installation (une fois)

Python 3.11 ou plus récent, puis dans le dossier du projet :

```bash
pip install -r requirements.txt
```

## Lancement

```bash
python -m streamlit run app.py
```

L'application s'ouvre sur http://localhost:8501. Importer le **fichier élèves** et le **fichier séances live**,
cliquer sur **Lancer l'analyse**.

## Résultats

- **Onglets** : Vue d'ensemble · À risque · À surveiller · Heatmaps · Statistiques · Tableau · Listes.
- **Rapport PDF** (bouton « Préparer le rapport PDF ») : tableau des effectifs puis un graphique par page —
  répartition des statuts, statuts par section, heatmap à risque (niveau × section), positifs / intermédiaires /
  négatifs par section, distributions de la présence avec courbe de densité, heatmap des catégories par section,
  heatmap de présence, courbes cumulées, boîtes à moustaches, évolution par niveau, nuage score × présence.
- **Excel** : Synthèse · À risque · À surveiller · Tous les élèves · Contrôles (listes de noms filtrables).

Les règles (2/3, 1/3) et les couleurs sont dans `core/config.py`.

## Structure

```
app.py                Barre de navigation (3 analyses), mot de passe facultatif
ui.py                 Import d'un fichier, correspondance des colonnes, cartes chiffres
pages_app/live_engagement.py   Analyse 1 : live × engagement
pages_app/evolution.py         Analyse 2 : évolution par semaine
pages_app/plateforme_live.py   Analyse 3 : plateforme × live
core/config.py        Règles, catégories, couleurs, colonnes reconnues
core/importation.py   Lecture Excel / CSV, détection des colonnes
core/nettoyage.py     Noms, niveaux, sections
core/fusion.py        Recherche des élèves d'un fichier à l'autre, doublons
core/suivi.py         La méthode de suivi (statut, présence, catégories, comptages)
core/graphiques.py    Graphiques (mêmes figures à l'écran et dans le PDF)
core/rapports.py      Rapport PDF et Excel (analyse 1)
core/actions.py       Replays, récence, priorités, liste d'appels, tableau par section
core/rapport_actions.py    PDF et Excel de la liste d'appels, PDF du tableau par section
core/hebdo.py         Dates des fichiers, semaines, comptages par section (analyse 2)
core/graphiques_hebdo.py   Courbes et heatmaps par semaine
core/rapport_hebdo.py      Rapport PDF et Excel (analyse 2)
core/plateforme_live.py    Association des fichiers par semaine, présence live, profils, indicateurs (analyse 3)
core/graphiques_pl.py      Matrice, courbes plateforme / live, nuage de points
core/rapport_pl.py         Rapport PDF, liste PDF et Excel (analyse 3)
tests/                python -m pytest -q
exemples/             Fichiers fictifs pour essayer
```

## Confidentialité

Les fichiers sont traités en mémoire, rien n'est enregistré. Le `.gitignore` empêche d'envoyer des fichiers
Excel/CSV réels sur GitHub. Le PDF et l'Excel contiennent des noms d'élèves : usage interne uniquement.
En ligne (Streamlit Community Cloud), protéger l'accès avec un mot de passe (`.streamlit/secrets.toml.example`).
