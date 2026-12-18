"""Règles du suivi (méthode manuelle de l'équipe Support), couleurs et colonnes reconnues."""

from fractions import Fraction

# --- Statuts (lus dans la colonne « Statut » du fichier élèves) -------------------------
ENGAGE = "Engagé"
SURVEILLER = "À surveiller"
RISQUE = "À risque"
NON_EVALUE = "Non évalué"
STATUTS = [ENGAGE, SURVEILLER, RISQUE]

# Si la colonne « Statut » est absente, le statut est déduit du score /100 :
SEUIL_RISQUE = 30   # score < 30 -> À risque
SEUIL_ENGAGE = 60   # 30..60 -> À surveiller ; > 60 -> Engagé

# --- Seuils de suivi des sections (lignes tracées sur les courbes) -----------------------
# >>> Pour changer un seuil, modifiez seulement ces deux lignes (0.40 = 40 %, 0.30 = 30 %).
#     Courbes, légendes, ✓ / ✗, tableaux Excel et rapport PDF suivent automatiquement.
OBJECTIF_RISQUE_MAX = 0.40   # % à risque doit rester SOUS ce seuil
OBJECTIF_ENGAGE_MIN = 0.30   # % engagés (et % à surveiller) doit être AU-DESSUS de ce seuil


def seuil_txt(valeur: float) -> str:
    """0.4 -> « 40 % » (pour les légendes et titres)."""
    return f"{valeur * 100:g} %"

# --- Règles de présence aux lives (présences / séances passées) ---------------------------
SEUIL_POSITIF = Fraction(2, 3)          # >= 2/3 -> positif (À risque et À surveiller)
SEUIL_RISQUE_NEGATIF = Fraction(1, 3)   # À risque : < 1/3 -> négatif ; entre 1/3 et 2/3 -> intermédiaire

# --- Replays et récence (liste d'appels) ---------------------------------------------------
# Un élève « rattrape en replay » si ses vues replay couvrent au moins cette part des séances manquées
SEUIL_REPLAY = 0.5           # 0.5 = au moins 1 replay pour 2 séances manquées
# Un élève est « inactif » s'il n'a suivi aucun live (ou n'a eu aucune activité) depuis plus de :
JOURS_INACTIF = 14

# Rattrapage en replay
REPLAY_OK = "Rattrape en replay"
REPLAY_PEU = "Peu de replays"
REPLAY_AUCUN = "Aucun replay"
REPLAY_SANS_ABSENCE = "Aucune séance manquée"
REPLAY_INCONNU = "Replay inconnu"

# Priorités de la liste d'appels
P1 = "P1 · Urgent"
P2 = "P2 · Prioritaire"
P3 = "P3 · À suivre"
PRIORITES = [P1, P2, P3]
COULEURS_PRIORITE = {P1: "#93203f", P2: "#d6403b", P3: "#dda01c"}
FONDS_PRIORITE = {P1: "#f2c9c6", P2: "#fbe0de", P3: "#fdf1d6"}
DEFINITIONS_PRIORITE = {
    P1: "À risque négatif, ne rattrape pas en replay, et inactif (0 présence, ou dernière séance / dernière "
        "activité il y a plus de {j} jours).",
    P2: "À risque négatif sans rattrapage en replay ; ou à risque intermédiaire / à surveiller négatif, "
        "sans rattrapage en replay et inactif.",
    P3: "Les autres élèves à risque ou à surveiller négatifs (y compris ceux qui rattrapent en replay) "
        "et les élèves dont les données live manquent.",
}

# --- Couleurs du « Tableau par section » (écran ET PDF : mêmes couleurs) ------------------
# Pour changer une couleur, remplacez le code hexadécimal (#RRGGBB). Chaque groupe de colonnes
# a une couleur d'en-tête ; les cellules prennent une teinte claire de cette couleur, d'autant
# plus foncée que la valeur est grande dans la colonne.
COULEURS_TABLEAU = {
    "entete": "#1F3A5F",          # en-tête des colonnes Niveau / Section / Élèves évalués
    "engages": "#1E8E3E",         # Engagés
    "surveiller": "#C98500",      # À surveiller, Surv. +, Surv. −
    "risque": "#C5221F",          # À risque, Risque +, interm., −
    "replay": "#2A78D6",          # Rattrapent en replay
    "p1": "#93203F", "p2": "#D6403B", "p3": "#C98500",
    "objectif_ok": "#DCF2E1",     # % à risque sous l'objectif (fond)
    "objectif_ko": "#F9DADA",     # % à risque au-dessus de l'objectif (fond)
    "total": "#E8EEF6",           # fond de la ligne TOTAL
    "ligne_paire": "#F7F8FA",     # fond une ligne sur deux
}

# --- Catégories de suivi ---------------------------------------------------------------
R_POS = "À risque positif"
R_INT = "À risque intermédiaire"
R_NEG = "À risque négatif"
R_MANQ = "À risque – live manquant"
S_POS = "À surveiller positif"
S_NEG = "À surveiller négatif"
S_MANQ = "À surveiller – live manquant"
CAT_ENGAGE = ENGAGE
CAT_NON_EVALUE = NON_EVALUE

CATEGORIES_RISQUE = [R_POS, R_INT, R_NEG, R_MANQ]
CATEGORIES_SURVEILLER = [S_POS, S_NEG, S_MANQ]
CATEGORIES = [CAT_ENGAGE, S_POS, S_NEG, R_POS, R_INT, R_NEG]          # ordre de gravité (heatmaps)
CATEGORIES_TOUTES = CATEGORIES + [S_MANQ, R_MANQ, CAT_NON_EVALUE]

# Palette validée (daltonisme et contraste) : une famille de teintes par statut
COULEURS = {
    ENGAGE: "#1e8e3e",
    SURVEILLER: "#dda01c", S_POS: "#dda01c", S_NEG: "#b85c00",
    RISQUE: "#d6403b", R_POS: "#ea7d99", R_INT: "#d6403b", R_NEG: "#93203f",
    R_MANQ: "#cfcec8", S_MANQ: "#cfcec8", NON_EVALUE: "#a8a7a1",
}
COULEUR_STATUT = {ENGAGE: "#1e8e3e", SURVEILLER: "#dda01c", RISQUE: "#d6403b"}

# --- Découpage de la colonne « Section » quand elle contient aussi le niveau --------------
NIVEAUX_CONNUS = ["1ère année", "2ème", "3ème", "4ème", "BAC"]
SECTION_PAR_DEFAUT = "Tronc commun"

# --- Colonnes attendues (noms reconnus sans accents ni casse) ------------------------------
_ID = ["student id", "id eleve", "identifiant", "id", "matricule", "code eleve"]
_NOM = ["eleve", "nom", "nom eleve", "nom complet", "student", "name"]

CHAMPS_ENGAGEMENT = {
    "id": {"libelle": "Identifiant élève", "requis": False, "alias": _ID},
    "nom": {"libelle": "Élève", "requis": True, "alias": _NOM},
    "section": {"libelle": "Section (ou classe)", "requis": True, "alias": ["section", "classe", "filiere"]},
    "niveau": {"libelle": "Niveau (si colonne séparée)", "requis": False, "alias": ["niveau", "level"]},
    "statut": {"libelle": "Statut", "requis": False, "alias": ["statut", "status", "statut engagement"]},
    "score": {"libelle": "Score /100", "requis": False, "alias": ["score", "score engagement"]},
    "temps_plateforme": {"libelle": "Temps plateforme (min/semaine)", "requis": False,
                         "alias": ["temps moyen min semaine", "temps plateforme", "temps moyen", "temps passe"]},
    "temps_maiprof": {"libelle": "Temps MAiProf", "requis": False, "alias": ["maiprof moyen semaine", "maiprof"]},
    "connexions": {"libelle": "Connexions (moyenne/semaine)", "requis": False,
                   "alias": ["connexions moyennes semaine", "connexions", "nombre de connexions"]},
    "derniere_activite": {"libelle": "Dernière activité", "requis": False,
                          "alias": ["derniere activite", "derniere connexion"]},
    "telephone": {"libelle": "Téléphone (liste d'appels)", "requis": False,
                  "alias": ["telephone", "tel", "phone", "portable", "numero"]},
}
# Fichiers d'engagement hebdomadaires (évolution par semaine)
CHAMPS_HEBDO = {
    "id": {"libelle": "Identifiant élève", "requis": False, "alias": _ID},
    "nom": {"libelle": "Élève", "requis": False, "alias": _NOM},
    "section": {"libelle": "Section (ou classe)", "requis": True, "alias": ["section", "classe", "filiere"]},
    "niveau": {"libelle": "Niveau (si colonne séparée)", "requis": False, "alias": ["niveau", "level"]},
    "statut": {"libelle": "Statut", "requis": False, "alias": ["statut", "status", "statut engagement"]},
    "score": {"libelle": "Score /100", "requis": False, "alias": ["score", "score engagement"]},
    "date": {"libelle": "Date d'activité (pour dater le fichier)", "requis": False,
             "alias": ["derniere activite", "date", "date export", "derniere connexion"]},
}

CHAMPS_LIVES = {
    "id": {"libelle": "Identifiant élève", "requis": False, "alias": _ID},
    "nom": {"libelle": "Élève", "requis": True, "alias": _NOM},
    "section": {"libelle": "Section (ou classe)", "requis": False, "alias": ["section", "classe", "filiere"]},
    "niveau": {"libelle": "Niveau (si colonne séparée)", "requis": False, "alias": ["niveau", "level"]},
    "lives_proposes": {"libelle": "Séances passées", "requis": True,
                       "alias": ["seances passees", "seances prevues", "lives proposes", "seances"]},
    "presences": {"libelle": "Présences", "requis": True, "alias": ["presences", "presence", "seances suivies"]},
    "absences": {"libelle": "Absences", "requis": False, "alias": ["absences", "absence", "seances manquees"]},
    "replays": {"libelle": "Vues replay", "requis": False, "alias": ["vues replay", "replays", "replay", "vues"]},
    "derniere_seance": {"libelle": "Dernière séance", "requis": False,
                        "alias": ["derniere seance", "derniere presence", "dernier live"]},
}


# =====================================================================================
# Analyse 3 — Plateforme × Live (un fichier engagement + un fichier live par semaine)
# =====================================================================================
# Niveau de présence live de la semaine (présences / séances passées), mêmes seuils que la méthode :
LIVE_FORT = "Fort"            # >= 2/3 des lives suivis
LIVE_MOYEN = "Moyen"          # entre 1/3 et 2/3
LIVE_FAIBLE = "Faible"        # au moins 1 live suivi, mais < 1/3
LIVE_ZERO = "Aucun live suivi"      # au moins 1 séance, 0 présence
LIVE_AUCUN = "Pas de live"    # 0 séance passée cette semaine : ni présent ni absent
LIVE_INCONNU = "Live introuvable"   # élève absent du fichier live ou valeurs vides
NIVEAUX_LIVE = [LIVE_FORT, LIVE_MOYEN, LIVE_FAIBLE, LIVE_ZERO, LIVE_AUCUN]
NIVEAUX_LIVE_TOUS = NIVEAUX_LIVE + [LIVE_INCONNU]
# Élèves qui avaient au moins 1 séance cette semaine (ils entrent dans les taux de présence)
NIVEAUX_AVEC_LIVE = [LIVE_FORT, LIVE_MOYEN, LIVE_FAIBLE, LIVE_ZERO]
SEUILS_LIVE_TXT = {LIVE_FORT: ">= 2/3 des lives", LIVE_MOYEN: "1/3 à 2/3", LIVE_FAIBLE: "au moins 1 live, < 1/3",
                   LIVE_ZERO: "0 live suivi sur ses séances",
                   LIVE_AUCUN: "0 séance cette semaine", LIVE_INCONNU: "pas dans le fichier live"}
# Couleurs (famille orange = live ; bleu = plateforme)
COULEUR_PLATEFORME = "#2A78D6"
COULEUR_LIVE = "#D95926"
COULEURS_LIVE = {LIVE_FORT: "#9C3A0B", LIVE_MOYEN: "#E07A3F", LIVE_FAIBLE: "#F6C7A6",
                 LIVE_ZERO: "#6E2A08", LIVE_AUCUN: "#CFCEC8", LIVE_INCONNU: "#A8A7A1"}

# Profil croisé (statut plateforme × présence live) : libellé, priorité, action suggérée.
# Pour changer un libellé ou une action, modifiez seulement ce tableau.
PROFILS_CROISES = {
    (ENGAGE, LIVE_FORT): ("Engagé partout", "", "Rien à faire : à féliciter"),
    (ENGAGE, LIVE_MOYEN): ("Engagé, live irrégulier", "", "Rappeler le planning des lives"),
    (ENGAGE, LIVE_FAIBLE): ("Autonome, peu de live", "", "Inviter aux lives (facultatif)"),
    (ENGAGE, LIVE_ZERO): ("Autonome, jamais en live", "", "Inviter aux lives"),
    (SURVEILLER, LIVE_FORT): ("Live solide, plateforme moyenne", "P3", "Encourager à faire les exercices"),
    (SURVEILLER, LIVE_MOYEN): ("Moyen partout", "P3", "Message d'encouragement"),
    (SURVEILLER, LIVE_FAIBLE): ("Peu de live", "P3", "Rappeler le planning des lives"),
    (SURVEILLER, LIVE_ZERO): ("S'éloigne des deux", "P2", "Message de relance (lives + plateforme)"),
    (RISQUE, LIVE_FORT): ("Live oui, plateforme non", "P3", "Le guider vers les exercices de la plateforme"),
    (RISQUE, LIVE_MOYEN): ("Fragile partout", "P2", "Message de relance (planning des lives)"),
    (RISQUE, LIVE_FAIBLE): ("Fragile, vient rarement", "P2", "Message de relance (planning des lives)"),
    (RISQUE, LIVE_ZERO): ("Décrochage double", "P1", "Appeler l'élève ou les parents cette semaine"),
}
# Décrochage double (à risque × aucun live suivi) mais l'élève regarde des replays : P1 -> P2
DOUBLE_AVEC_REPLAY = ("P2", "Regarde des replays : l'inviter à venir en direct")
PROFIL_SANS_LIVE = ("Pas de live cette semaine", "", "Vérifier le planning de la section")
PROFIL_LIVE_INCONNU = ("Live introuvable", "", "Vérifier l'élève dans le fichier live")
PRIORITES_CROISEES = ["P1", "P2", "P3"]
DEFINITIONS_CROISEES = {
    "P1": "À risque sur la plateforme ET aucun live suivi (0 présence sur ses séances), sans aucun replay "
          "(décrochage double).",
    "P2": "Décrochage double mais regarde des replays ; à risque avec live faible (au moins 1 live, < 1/3) "
          "ou moyen (1/3 à 2/3) ; à surveiller avec aucun live suivi.",
    "P3": "À risque mais présent aux lives (>= 2/3), ou à surveiller avec live faible, moyen ou fort.",
}
COULEURS_PRIO_CROISEE = {"P1": "#93203f", "P2": "#d6403b", "P3": "#b85c00"}
FONDS_PRIO_CROISEE = {"P1": "#f2c9c6", "P2": "#fbe0de", "P3": "#fdf1d6"}
# Tendance live entre la première et la dernière semaine (écart de taux de présence)
ECART_TENDANCE = 0.20   # 0.20 = 20 points
