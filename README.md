# FFE Chess Agent — POC

Agent IA d'accompagnement à l'apprentissage des ouvertures aux échecs, développé pour la
Fédération Française des Échecs (FFE) en vue des championnats d'Europe jeunes.

## Objectif

L'agent guide le joueur sur un échiquier interactif en s'appuyant sur :

- l'identification de la position courante via sa notation **FEN** ;
- le moteur **Stockfish** pour évaluer les positions hors théorie ;
- les **APIs Lichess** (explorateur d'ouvertures, parties de référence) ;
- une base vectorielle **Milvus** alimentée par Wikichess (RAG) ;
- des **vidéos YouTube** explicatives liées à la position.

## Stack

| Couche        | Technologie                          |
|---------------|--------------------------------------|
| Frontend      | Angular + ngx-chessboard             |
| Backend / API | FastAPI (Python 3.12)                |
| Orchestration | LangGraph                            |
| Vectoriel     | Milvus 2.6 + Qwen3-Embedding-0.6B    |
| Documents     | MongoDB                              |
| Déploiement   | Docker Compose                       |

## Structure

```
ffe-chess-agent/
├── backend/            # API FastAPI + agent LangGraph
│   ├── app/
│   │   ├── api/v1/     # Routes versionnées
│   │   ├── core/       # Configuration (variables d'environnement)
│   │   └── main.py     # Point d'entrée FastAPI
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/           # Application Angular (à venir)
├── docs/               # Note d'étude MCP, schémas d'architecture, faisabilité
├── docker-compose.yml
└── .env.example
```

## Démarrage rapide

Prérequis : Git, Docker Desktop (Docker Compose v2).

```bash
cp .env.example .env
docker compose up --build
```

Vérification :

```bash
curl http://localhost:8000/api/v1/healthcheck
# {"status":"ok","service":"ffe-chess-agent-api","version":"0.3.0","environment":"development"}
```

Indexation de la base de connaissances (à faire une fois, les données persistent dans un volume Docker) :

```bash
docker compose exec backend python -m scripts.ingest_wikichess --recreate
```

> Au premier lancement, le modèle d'embedding (~1,2 Go) est téléchargé dans le volume `hf_cache`.
> Docker Desktop doit disposer d'au moins 6 Go de RAM (Milvus + modèle en bfloat16).

Documentation interactive de l'API : http://localhost:8000/docs

## Endpoints

| Méthode | Route | Rôle |
|---------|-------|------|
| GET | `/api/v1/healthcheck` | État de l'API |
| GET | `/api/v1/moves/{fen}` | Coups théoriques (Lichess Opening Explorer). Hors théorie → repli Stockfish (champ `engine`) |
| GET | `/api/v1/evaluate/{fen}` | Évaluation Stockfish : score en centipawns (point de vue des Blancs), meilleurs coups |
| GET | `/api/v1/vector-search?q=…` | Recherche sémantique (RAG) dans les articles Wikichess indexés dans Milvus |

La FEN se passe dans l'URL ; ses espaces peuvent être encodés (`%20`) ou remplacés par `_` :

```bash
# Coups théoriques après 1.e4
curl "http://localhost:8000/api/v1/moves/rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR_b_KQkq_-_0_1"

# Évaluation Stockfish (profondeur 18, 3 lignes)
curl "http://localhost:8000/api/v1/evaluate/rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR_b_KQkq_-_0_1?depth=18&lines=3"
```

Paramètres de `/moves` : `database` (`masters` par défaut, `lichess` nécessite `LICHESS_API_TOKEN`),
`max_moves`, `top_games`, `fallback` (repli Stockfish, `true` par défaut).
Paramètres de `/evaluate` : `depth` (plafonné à `STOCKFISH_MAX_DEPTH`, 25), `lines` (1 à 5).

### Recherche vectorielle (RAG)

```bash
curl -G "http://localhost:8000/api/v1/vector-search" --data-urlencode "q=variante du Dragon" --data-urlencode "top_k=3"
```

Paramètres : `q` (question, en français ou en anglais), `top_k`, `eco` (filtre par préfixe ECO, ex. `B` ou `C6`),
`fen` (filtre sur une position exacte), `min_score` (seuil cosinus, défaut 0,30).
La réponse contient les passages (texte, ouverture, variante, ECO, ligne de coups, FEN, lien Wikichess)
et un champ `context` numéroté, prêt à être injecté dans le prompt du LLM de l'agent.

**Pipeline de données**

1. `scripts/scrape_wikichess.py` : Wikichess est un arbre de positions ; le scraper suit les coups
   de 15 familles d'ouvertures (Italienne, Espagnole, Sicilienne, Française, Caro-Kann, Gambit dame,
   Indienne du roi…), vérifie chaque coup avec python-chess et associe à chaque article la **FEN exacte**.
   Résultat versionné : `backend/datasets/wikichess/openings.json` (42 articles).
2. `app/services/chunking.py` : découpage par phrases (≤ 600 caractères, chevauchement d'une phrase,
   sans couper sur les numéros de coups) + **en-tête de contexte** vectorisé avec chaque passage
   (famille, nom français de la variante, ECO, coups) → 71 chunks.
3. `scripts/ingest_wikichess.py` : embeddings **Qwen3-Embedding-0.6B** (multilingue, 1024 dim.,
   normalisés) puis upsert dans Milvus (index HNSW, similarité cosinus). Identifiants déterministes :
   relancer le script ne crée pas de doublons.

**Graphe LangGraph** (`app/agents/vector_search_graph.py`) :
`build_filter → embed_query → search → postprocess → format_response`, avec une branche
conditionnelle `relax_filters` qui relance la recherche sans filtre si les filtres ne donnent rien.
Le post-traitement applique le seuil de score et ne garde qu'un passage par article.

**Qualité observée et limites**

- Noms d'ouvertures et de variantes en français : bon classement (Najdorf, Berlinoise, Evans, Dragon en
  tête, scores 0,38–0,70). Les noms français ajoutés aux en-têtes ont nettement amélioré le rappel,
  les articles étant en anglais.
- Requêtes hors sujet : scores ≤ 0,32, d'où le seuil de 0,30 ; la marge reste faible.
- Questions thématiques (« sacrifier un pion pour l'initiative ») : résultats moyens, les articles
  Wikichess étant courts. Pistes : plus de sources (Wikipédia FR), recherche hybride BM25 + vecteurs
  (supportée par Milvus 2.6), reranker (Qwen3-Reranker).
- Certaines positions n'ont pas d'article Wikichess (ex. Gambit dame accepté).
- Embeddings sur CPU en bfloat16 : ~0,7 s par requête, ~75 s pour indexer le corpus.

### Validation et gestion des erreurs

- Les FEN sont validées par **python-chess** (syntaxe et légalité de la position) → `422` sinon.
  Les coups renvoyés par Lichess sont recontrôlés (seuls les coups légaux sont conservés).
- Appels Lichess : timeout configurable → `504` ; Lichess injoignable → `502` ; quand le repli est actif,
  l'API renvoie l'évaluation Stockfish avec un champ `warning` au lieu d'échouer.
- **Limites de requêtes Lichess** : requêtes sérialisées avec un intervalle minimal, cache mémoire
  des positions (TTL 1 h), et pause d'une minute après un HTTP 429 (`503` + en-tête `Retry-After`).
- La base `lichess` (parties amateurs) exige désormais un jeton ; la base `masters` est publique.
- Milvus indisponible ou collection absente → `503` avec un message indiquant de lancer l'ingestion.

### Architecture du code

```
backend/
├── app/
│   ├── agents/             # Graphes LangGraph (recherche vectorielle)
│   ├── api/v1/             # Routes fines : validation des paramètres, appel des services
│   ├── schemas/            # Modèles Pydantic des réponses
│   └── services/
│       ├── fen.py              # Validation FEN (python-chess)
│       ├── lichess.py          # Client Opening Explorer : cache, rate limit, timeouts
│       ├── stockfish_engine.py # Moteur Stockfish (verrou, exécution en thread)
│       ├── chunking.py         # Découpage des articles + en-têtes de contexte
│       ├── embeddings.py       # Modèle sentence-transformers (chargé une fois)
│       ├── vector_store.py     # Milvus : schéma, index HNSW, upsert, recherche
│       └── errors.py           # Exceptions métier → codes HTTP
├── scripts/                # Scraping Wikichess et ingestion dans Milvus
└── datasets/wikichess/     # Jeu de données collecté (JSON versionné)
```

Services Docker : `backend`, `milvus` (+ `etcd`, `minio`). Dans le réseau Docker, l'API joint Milvus
par son nom de service (`MILVUS_URI=http://milvus:19530`) et attend qu'il soit *healthy* pour démarrer.

## Configuration

Toute la configuration passe par des variables d'environnement (voir [.env.example](.env.example)).
Les ports exposés sur l'hôte sont paramétrables (`API_PORT`, …) pour éviter les conflits
avec d'autres services locaux.

## Tests

```bash
docker compose run --rm backend pytest
```

## Feuille de route

- [x] Étape 1 — Environnement : structure, Git, Docker Compose, healthcheck FastAPI
- [ ] Échiquier interactif Angular (ngx-chessboard)
- [x] Étape 2 — Endpoints `/moves` (Lichess) et `/evaluate` (Stockfish)
- [x] Étape 3 — RAG : Wikichess → chunks → embeddings → Milvus, endpoint `/vector-search` (LangGraph)
- [ ] Agent LangGraph + MongoDB (historique)
- [ ] Recherche de vidéos YouTube
- [ ] Étude de conception : serveur MCP vidéo → FEN (note, architecture, faisabilité)
