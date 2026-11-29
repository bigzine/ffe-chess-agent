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
| Vectoriel     | Milvus                               |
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
# {"status":"ok","service":"ffe-chess-agent-api","version":"0.2.0","environment":"development"}
```

Documentation interactive de l'API : http://localhost:8000/docs

## Endpoints

| Méthode | Route | Rôle |
|---------|-------|------|
| GET | `/api/v1/healthcheck` | État de l'API |
| GET | `/api/v1/moves/{fen}` | Coups théoriques (Lichess Opening Explorer). Hors théorie → repli Stockfish (champ `engine`) |
| GET | `/api/v1/evaluate/{fen}` | Évaluation Stockfish : score en centipawns (point de vue des Blancs), meilleurs coups |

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

### Validation et gestion des erreurs

- Les FEN sont validées par **python-chess** (syntaxe et légalité de la position) → `422` sinon.
  Les coups renvoyés par Lichess sont recontrôlés (seuls les coups légaux sont conservés).
- Appels Lichess : timeout configurable → `504` ; Lichess injoignable → `502` ; quand le repli est actif,
  l'API renvoie l'évaluation Stockfish avec un champ `warning` au lieu d'échouer.
- **Limites de requêtes Lichess** : requêtes sérialisées avec un intervalle minimal, cache mémoire
  des positions (TTL 1 h), et pause d'une minute après un HTTP 429 (`503` + en-tête `Retry-After`).
- La base `lichess` (parties amateurs) exige désormais un jeton ; la base `masters` est publique.

### Architecture du code

```
app/
├── api/v1/          # Routes fines : validation des paramètres, appel des services
├── schemas/         # Modèles Pydantic des réponses
└── services/
    ├── fen.py              # Validation FEN (python-chess)
    ├── lichess.py          # Client Opening Explorer : cache, rate limit, timeouts
    ├── stockfish_engine.py # Moteur Stockfish (verrou, exécution en thread)
    └── errors.py           # Exceptions métier → codes HTTP
```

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
- [ ] Ingestion Wikichess dans Milvus + RAG
- [ ] Agent LangGraph + MongoDB (historique)
- [ ] Recherche de vidéos YouTube
- [ ] Étude de conception : serveur MCP vidéo → FEN (note, architecture, faisabilité)
