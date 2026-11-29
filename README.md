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
# {"status":"ok","service":"ffe-chess-agent-api","version":"0.1.0","environment":"development"}
```

Documentation interactive de l'API : http://localhost:8000/docs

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
- [ ] Intégration Stockfish et Lichess
- [ ] Ingestion Wikichess dans Milvus + RAG
- [ ] Agent LangGraph + MongoDB (historique)
- [ ] Recherche de vidéos YouTube
- [ ] Étude de conception : serveur MCP vidéo → FEN (note, architecture, faisabilité)
