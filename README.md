# CyberGuard

**Plateforme Big Data de détection des menaces de cybersécurité**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![PySpark](https://img.shields.io/badge/PySpark-4.x-E25A1C?logo=apachespark&logoColor=white)
![Scikit-learn](https://img.shields.io/badge/Scikit--learn-ML-F7931E?logo=scikitlearn&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-NoSQL-47A248?logo=mongodb&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-REST_API-000000?logo=flask&logoColor=white)
![React](https://img.shields.io/badge/React-Dashboard-61DAFB?logo=react&logoColor=black)

CyberGuard est un **prototype académique** qui exploite le dataset **IDS-5-FCV** pour construire une chaîne complète, reproductible et démontrable :

```
IDS-5-FCV  →  PySpark  →  Scikit-learn  →  MongoDB  →  Flask API  →  React
```

> **Périmètre.** Analyse *batch* d'un dataset public. CyberGuard n'est pas un système de surveillance réseau en production et ne déclenche aucune réponse automatique.

---

## Sommaire

1. [Fonctionnalités](#fonctionnalités)
2. [Architecture](#architecture)
3. [Dataset](#dataset)
4. [Structure du dépôt](#structure-du-dépôt)
5. [Prérequis](#prérequis)
6. [Installation et lancement](#installation-et-lancement)
7. [Modèle de données MongoDB](#modèle-de-données-mongodb)
8. [API REST](#api-rest)
9. [Workflow Git](#workflow-git)
10. [Limites et précautions](#limites-et-précautions)
11. [Équipe](#équipe)

---

## Fonctionnalités

| Page | Contenu |
|---|---|
| **Overview** | Volume analysé, alertes détectées, répartition normal/attaque, types d'attaques les plus fréquents |
| **Threats / Alerts** | Tableau des événements suspects : type d'attaque, classe prédite, score, date, filtres, pagination |
| **Analytics** | Distributions par classe et par type d'attaque, graphiques comparatifs |
| **Model Performance** | Accuracy, precision, recall, F1 par classe, macro-F1, matrice de confusion |
| **Methodology** | Dataset, pipeline, modèle, protocole de test, limites, date d'analyse |
| **API status** | État de Flask et de la connexion MongoDB |

---

## Architecture

```mermaid
flowchart LR
    A[IDS-5-FCV<br/>CSV] --> B[PySpark<br/>nettoyage]
    B --> C[(processed.parquet)]
    C --> D[Scikit-learn<br/>entraînement]
    D --> E[predictions.csv<br/>metrics.json]
    E --> F[(MongoDB<br/>cyberguard)]
    F --> G[Flask REST API]
    G --> H[React<br/>dashboard]
```

| Couche | Technologie | Rôle |
|---|---|---|
| Source | IDS-5-FCV | Vérification de la provenance, de la licence et du schéma |
| Traitement | Python, Pandas, PySpark | Profilage, nettoyage, export Parquet |
| Machine Learning | Scikit-learn | Entraînement, prédiction, évaluation |
| Base de données | MongoDB + PyMongo | Prédictions, alertes, métriques, agrégats du dashboard |
| Backend | Flask + Flask-CORS | Accès MongoDB, endpoints JSON, validation, gestion d'erreurs |
| Frontend | React + Plotly ou Recharts | Pages, filtres, graphiques, tableaux |

**Principes de conception**

- React ne se connecte **jamais** directement à MongoDB : seul Flask détient l'URI.
- MongoDB stocke les **résultats** utiles au dashboard, pas le dataset brut. Les gros volumes tabulaires restent en Parquet.
- React n'a pas à recalculer les métriques : il affiche celles produites par le modèle.

---

## Dataset

**IDS-5-FCV** n'est pas un dataset unique mais une **collection** de datasets IDS (KDD Cup 99, NSL-KDD, UNSW-NB15, CIC-IDS2017, CIC-CSE-IDS2018, CIC-DDoS2019, etc.) pré-traités et partitionnés en validation croisée stratifiée à 5 plis.

| | |
|---|---|
| **Collection** | *Collection of Intrusion Detection Systems (IDS) Datasets "Preprocessed"* |
| **Auteurs** | J.M. Martínez-Ramírez, C.J. Carmona (Universidad de Jaén) |
| **Publication** | 05/11/2025 : <https://hdl.handle.net/10953/6318> |
| **Sous-ensemble utilisé** | **CIC-IDS2017, pli 2** (`fold_2_train.csv`, `fold_2_test.csv`) |
| **Dataset d'origine** | <https://www.unb.ca/cic/datasets/ids-2017.html> |
| **Licence** | CC BY-NC-ND selon le dépôt institutionnel, sauf indication contraire. **Les données ne sont jamais versionnées dans Git.** |

### Constats sur les fichiers

- **Pas d'en-tête** : 77 variables numériques nommées `f00`–`f76`, plus la colonne `label` (dernière colonne).
- **Données brutes** : les valeurs vont d'environ −2,6·10⁸ à 2,1·10⁹ (non normalisées, malgré la description de la collection).
- **Valeurs invalides** : infinis, `?` et valeurs mal formées dans quelques colonnes.
- **Doublons massifs** : 504 332 lignes dupliquées dans le train.
- **Fuite train/test** : 178 918 lignes du test (60 %) ont une copie exacte dans le train.
- **Bruit d'étiquetage** : 161 vecteurs de variables apparaissent avec plusieurs labels différents (conservés tels quels).

### Traitement PySpark

`src/processing/prepare_data.py` applique, dans cet ordre :

1. Lecture des CSV sans en-tête, nommage des colonnes, nettoyage des labels.
2. Suppression des lignes contenant des valeurs invalides (infinis, `?`, mal formées).
3. Dédoublonnage du train et du test.
4. Retrait du test de toute ligne déjà présente dans le train.
5. Génération d'un `record_id` déterministe à partir des valeurs nettoyées de la ligne, puis de `is_attack`.
6. Export en Parquet.

L'ancienne version appliquait `F.lpad(..., 9, "0")` à `monotonically_increasing_id()`, ce qui tronquait les valeurs longues et répétait des identifiants. Le producteur actuel construit un ID préfixé par split à partir du SHA-256 du JSON canonique des champs nettoyés, avant la suppression des colonnes. Il vérifie l'unicité avant l'écriture. Les Parquet d'origine ne sont pas écrasés par ce changement.

| | Train | Test |
|---|---:|---:|
| Brut | 1 187 138 | 296 786 |
| Sans valeurs invalides | 1 185 789 | 296 461 |
| **Final** | **682 562** | **108 641** |

**Schéma de `processed.parquet`** : `record_id`, `split` (`train`/`test`), `f00`–`f76`, `label`, `is_attack` (**81 colonnes**, 791 203 lignes, selon le `select` de `prepare_data.py`).

**État vérifié des fichiers présents** : les Parquet d'origine contiennent 260 789 lignes train avec 5 106 IDs distincts (1 033 groupes répétés) et 55 911 lignes test avec 1 185 IDs distincts (264 groupes répétés). Les nouveaux Parquet de staging ont respectivement 260 789 et 55 911 IDs uniques; les 71 autres colonnes, l'ordre des lignes et les distributions de labels sont inchangés. Le nouvel entraînement produit 55 911 prédictions avec des `record_id` uniques; les labels et scores sont identiques aux anciens résultats, tout comme les métriques numériques et la matrice. Les fichiers d'origine restent intacts; voir `staging/rekeyed_parquet_20261202_1340/` et `backups/before_rekey_20261202_1308/`.

`src/detection/train.py` recopie `test["record_id"]` tel quel. Les prédictions de staging conservent donc la correspondance avec le Parquet test reclé. La génération complète depuis les CSV bruts n'a pas été relancée : ces sources ne sont pas présentes dans le workspace.

| Classe | Train | Test |
|---|---:|---:|
| BENIGN | 527 121 | 83 167 |
| DoS Hulk | 81 960 | 13 556 |
| DDoS | 60 648 | 9 875 |
| DoS GoldenEye | 4 870 | 828 |
| DoS slowloris | 2 593 | 400 |
| DoS Slowhttptest | 2 511 | 396 |
| PortScan | 1 098 | 142 |
| Bot | 724 | 110 |
| Web Attack - Brute Force | 698 | 116 |
| Web Attack - XSS | 305 | 44 |
| Infiltration | 16 | 3 |
| Web Attack - Sql Injection | 12 | 2 |
| Heartbleed | 6 | 2 |

> **Déséquilibre.** BENIGN domine, et plusieurs classes comptent moins de 5 exemples de test. L'accuracy seule est trompeuse : publier precision, recall et F1 **par classe**, ainsi que le macro-F1, avec les effectifs.

---

## Structure du dépôt

```
cyberguard/
├── backend/
│   ├── app.py
│   ├── config.py
│   ├── db.py
│   ├── routes/                 # health, summary, metrics, predictions, alerts
│   ├── scripts/import_results.py
│   └── requirements.txt
├── frontend/
│   ├── src/components/
│   ├── src/pages/
│   ├── src/services/api.js
│   └── package.json
├── src/
│   ├── processing/
│   │   ├── profile_data.py     # profilage du dataset
│   │   └── prepare_data.py     # pipeline PySpark -> Parquet
│   └── detection/train.py      # entraînement et évaluation
├── docs/                       # fiche dataset, dictionnaire, rapports
├── data/                       # local, ignoré par Git
├── models/  outputs/           # locaux, ignorés par Git
├── .env.example
├── .gitignore
└── README.md
```

---

## Prérequis

| Outil | Version testée |
|---|---|
| Python | 3.11.9 |
| Java (JDK complet) | Temurin 21 |
| PySpark | 4.3.0 |
| pandas | 2.3.3 (PySpark ne supporte pas encore pleinement pandas ≥ 3) |
| pyarrow | 26.0.1 |
| MongoDB | Community ou Atlas — *version à renseigner* |
| Node.js | *version à renseigner* |

> **Windows et Java.** PySpark 4 exige un **JDK complet** (module `jdk.incubator.vector`). Un JRE allégé, comme celui embarqué par Eclipse, provoque l'erreur `Module jdk.incubator.vector not found`. Définir `JAVA_HOME` vers le JDK.

---

## Installation et lancement

Les commandes ci-dessous sont pour **Windows (cmd)**.

### 1. Cloner et créer l'environnement Python

```bat
git clone https://github.com/ayayoussfiii/CyberGuard.git
cd CyberGuard
python -m venv .venv
.venv\Scripts\activate
pip install -r docs\requirements_data.txt
```

### 2. Configurer l'environnement

```bat
copy .env.example .env
copy frontend\.env.example frontend\.env
```

Le backend lit `MONGO_URI` et `MONGO_DB_NAME` dans le `.env` à la racine (les variables déjà définies dans le terminal restent prioritaires). Le frontend lit les variables Vite dans `frontend\.env`; `VITE_API_BASE_URL` doit inclure `/api`. **Ne jamais committer les fichiers `.env`.**

### 3. Préparer les données

Télécharger l'archive `CIC_IDS2017.zip` depuis la collection IDS-5-FCV (lien dans la section [Dataset](#dataset)), extraire `fold_2_train.csv` et `fold_2_test.csv` dans `data\CIC_IDS2017\`, puis :

```bat
python src\processing\profile_data.py > docs\profil_dataset.txt
python src\processing\prepare_data.py > docs\prepare_report.txt
```

Le fichier produit est `data\processed.parquet`.

> **Windows et Parquet.** L'écriture Spark native échoue sans `winutils.exe` (`HADOOP_HOME` non défini). Le script contourne le problème : Spark traite les données, puis pandas/pyarrow écrit le Parquet.

### 4. Entraînement du modèle (à intégrer)

`src/detection/train.py` entraîne un RandomForest à partir de `data/processed_train.parquet` et `data/processed_test.parquet`. Après préparation des Parquet et validation du pipeline, produire directement les fichiers attendus par l'import avec :

```bat
python src\detection\train.py --output-dir data\ml_results
```

Le script d'import attend `predictions.csv`, `metrics.json` et `confusion_matrix.csv` dans `data\ml_results`. Il vérifie leurs tailles et totaux avant toute écriture.

### 5. Import des résultats ML

Avec MongoDB démarré, la configuration `.env` vérifiée et aucun ancien import encore actif, exécuter une seule instance à la fois :

```bat
python backend\scripts\import_results.py
```

L'import est relançable sans duplication pour les mêmes fichiers. Il laisse les anciens documents en place, sélectionne l'import actif via `prediction_import_id` et utilise des index uniques partiels qui ignorent les documents historiques sans identifiant technique. Les alertes sont générées pour chaque ligne dont `predicted_label != "BENIGN"` et référencent son `prediction_id`. Aucune date, IP, adresse de destination, protocole ni gravité n'est inventé.

### 6. Lancer MongoDB, l'API puis le frontend

```bat
:: Terminal 1 : API Flask
pip install -r backend\requirements.txt
python backend\app.py

:: Terminal 2 : frontend React
cd frontend
npm install
npm run dev
```

`frontend\.env.example` utilise l'API réelle par défaut (`VITE_DEMO_MODE=false`). Le mode DEMO reste disponible uniquement en le demandant explicitement (`VITE_DEMO_MODE=true`). Les routes `/api/alerts` et `/api/predictions` ont une pagination serveur (`page`, `limit`). Analytics utilise `/api/analytics` et ne télécharge pas la collection complète. Les artefacts actuels ne contiennent pas de dates d'événement : les graphiques temporels et filtres de période restent indisponibles, ce que l'API et l'interface signalent.

---

## Modèle de données MongoDB

Base : `cyberguard`.

| Collection | Champs |
|---|---|
| `predictions` | `prediction_id`, `prediction_import_id`, `record_id`, `true_label`, `predicted_label`, `attack_type`, `score`, `attack_score`, `is_attack` |
| `metrics` | Deux documents : `document_type=model_metrics` (contenu de `metrics.json`) et `document_type=confusion_matrix` (classes et effectifs), associés par `prediction_import_id` |
| `alerts` | `alert_id`, `prediction_id`, `prediction_import_id`, `record_id`, classe prédite/réelle et scores ML |

`prediction_id` est déterministe par position de ligne dans l'artefact, tandis que `prediction_import_id` est l'empreinte SHA-256 du CSV. `record_id` est conservé sans contrainte d'unicité. Les index uniques sur `prediction_id` et `alert_id` sont partiels (`$type: "string"`) afin que les documents historiques sans ces champs restent valides. Une contrainte unique existante sur `record_id` n'est jamais supprimée automatiquement : l'import s'arrête et demande une résolution explicite.

Les CSV sont les sources de vérité. Les documents déjà présents mais sans `prediction_import_id` sont conservés et exclus des réponses API de l'import actif; aucun nettoyage automatique n'est exécuté.

---

## API REST

| Méthode | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Statut de Flask et de la connexion MongoDB |
| GET | `/api/summary` | Volumes, alertes, répartition normal/attaque selon `predicted_label` |
| GET | `/api/analytics` | Agrégations côté MongoDB; filtres `period` et `attack_type` |
| GET | `/api/metrics` | Métriques et matrice de confusion (`limit`) |
| GET | `/api/alerts` | Alertes avec filtres exacts et pagination |
| GET | `/api/predictions` | Prédictions avec filtres exacts et pagination |
| GET | `/api/distribution` | Agrégations par classe / type d'attaque |

`/api/analytics` accepte `period` (`24h`, `7d`, `30d`, `90d`, `all`) et `attack_type` (`all` par défaut). Quand les données contiennent des dates BSON UTC, les filtres temporels s'appliquent; sinon l'API renvoie les agrégats disponibles, `temporal_data_available=false` et un avertissement, sans fabriquer de séries temporelles. `probe=1` réserve un contrôle léger. `/api/metrics` accepte `limit` (100 par défaut, de 1 à 500). `/api/alerts` et `/api/predictions` acceptent `page` (1 par défaut), `limit` (100 par défaut, de 1 à 500) et des filtres par égalité exacte. Les listes sont triées par leur identifiant technique stable. Les paramètres invalides/inconnus renvoient HTTP 400; les erreurs MongoDB renvoient HTTP 500.

Tous les endpoints renvoient du JSON et gèrent l'indisponibilité de MongoDB.

---

## Workflow Git

- `main` : version stable. `develop` : intégration.
- Une branche par membre : `feature/aya-data-pipeline`, `feature/meriem-ml`, `feature/zineb-react-flask-mongodb`.
- Commits fréquents, puis **Pull Request vers `develop`**, relue par une autre membre avant fusion.
- Prévenir l'équipe avant toute modification d'un contrat de données ou d'un endpoint.

**Exclus de Git** : `.venv/`, `node_modules/`, `__pycache__/`, `.env`, `data/`, `*.parquet`, `*.csv`, `outputs/`, `models/`.

---

## Limites et précautions

- Prototype académique : un seul pli (le pli 2) de CIC-IDS2017 est exploité, les autres plis de l'archive téléchargée étant corrompus.
- Résultats valables pour ce dataset uniquement : pas de garantie de généralisation à du trafic réel.
- Le nettoyage change la distribution d'origine (le test passe de 20 % à environ 14 % du total après retrait des doublons et de la fuite).
- Les classes les plus rares (Heartbleed, Infiltration, SQL Injection) ont très peu d'exemples de test : leurs scores sont statistiquement instables.
- Fuite de données : ajuster toute transformation apprise (mise à l'échelle, sélection de variables) sur le **train uniquement**.
- CORS : configuré pour l'origine React en développement, à restreindre en déploiement.

---



## Références

- Martínez-Ramírez, J.M. et Carmona, C.J., *Collection of Intrusion Detection Systems (IDS) Datasets "Preprocessed"*, Universidad de Jaén, 2025. <https://hdl.handle.net/10953/6318>
- Canadian Institute for Cybersecurity, *CIC-IDS2017*. <https://www.unb.ca/cic/datasets/ids-2017.html>

## Licence du code

*À définir par l'équipe.* Les données restent soumises à la licence de leur source.
