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
| Frontend      | Angular 21 + ngx-chess-board         |
| Backend / API | FastAPI (Python 3.12)                |
| Orchestration | LangGraph + Claude Sonnet 5.5        |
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
├── frontend/           # Application Angular, servie par nginx
├── docs/               # Installation, démonstration, étude MCP
├── docker-compose.yml
└── .env.example
```

## Démarrage rapide

Prérequis : Git et Docker Desktop (Compose v2), avec au moins 6 Go de mémoire pour Docker.

```bash
git clone https://github.com/bigzine/ffe-chess-agent.git
cd ffe-chess-agent
cp .env.example .env
```

Renseigner `ANTHROPIC_API_KEY` (coach) et `YOUTUBE_API_KEY` (vidéos) dans `.env`, puis :

```bash
docker compose up -d --build --wait
```

Le premier démarrage prend 5 à 15 min : construction des images, téléchargement du modèle d'embedding (~1,2 Go) et
indexation automatique de Wikichess. L'application est ensuite sur **http://localhost:4200** et la documentation de
l'API sur http://localhost:8000/docs.

Vérifier que tous les services communiquent :

```bash
docker compose exec backend python -m scripts.check_stack
```

Sans clé Anthropic, l'application donne quand même la théorie, le moteur et les vidéos, mais pas de texte du coach ; sans
clé YouTube, pas de vidéos.

- [Installation et exploitation](docs/installation.md) : clés, ports, volumes, arrêt, dépannage
- [Démonstration client](docs/demonstration.md) : scénario, positions et plan de secours

## Interface Angular

- **Échiquier** (ngx-chess-board) : glisser ou cliquer, retourner en choisissant son camp, naviguer dans la partie
  (boutons, flèches ← →, clic sur un coup).
- **Coups conseillés** : coups de maîtres avec leur fréquence et leurs résultats ; hors théorie, coups et scores
  Stockfish. Un clic joue le coup.
- **Coach** : explication de la position ou réponse à une question, avec sources Wikichess et vidéos.
- **Vidéos** : vidéos sur l'ouverture en cours, lues dans la page ou ouvertes sur YouTube.

```
frontend/src/app/
├── core/
│   ├── coach-api.ts       # HttpClient : appels, cache, délais maximaux, messages d'erreur
│   ├── game.store.ts      # Partie en cours (chess.js) : seule source de vérité
│   ├── position.store.ts  # Coups conseillés pour la position affichée
│   └── chat.store.ts      # Conversation avec le coach
└── components/            # Échiquier, coups joués, coups conseillés, coach, vidéos, lecteur
```

**Synchronisation** : l'échiquier, les conseils et le coach lisent tous `GameStore`. La position change → les conseils
précédents disparaissent aussitôt et leur requête est annulée. Une réponse du coach reste rattachée à la position de la
question (« après 3.Fc4 ») ; un clic y ramène l'échiquier. Un test compare l'échiquier à chess.js sur des parties aléatoires.

**Appels évités** : attente de 250 ms après le dernier coup, cache par position et par ouverture, vidéos cherchées
seulement quand l'onglet est ouvert (quota YouTube), coach appelé uniquement à la demande, une question à la fois.

**Chargement et pannes** : états de chargement, délai maximal (20 s, 120 s pour le coach), annulation, message en français
et bouton pour réessayer.

**Version de ngx-chess-board** : la 3.0.0 publiée sur npm ne contient que des sources non compilées. Le projet utilise donc la
2.2.3, prévue pour Angular 13 mais compatible à la compilation avec Angular 21 (d'où `legacy-peer-deps` dans `.npmrc`).

Développement avec rechargement automatique (l'API doit tourner ; arrêter d'abord le conteneur `frontend`) :

```bash
docker compose stop frontend
cd frontend && npm ci && npm start
```

## Endpoints

| Méthode | Route | Rôle |
|---------|-------|------|
| GET | `/api/v1/healthcheck` | État de l'API |
| GET | `/api/v1/moves/{fen}` | Coups théoriques (Lichess Opening Explorer). Hors théorie → repli Stockfish (champ `engine`) |
| GET | `/api/v1/evaluate/{fen}` | Évaluation Stockfish : score en centipawns (point de vue des Blancs), meilleurs coups et variantes |
| GET | `/api/v1/vector-search?q=…` | Recherche sémantique (RAG) dans les articles Wikichess indexés dans Milvus |
| GET | `/api/v1/videos/{opening}` | Vidéos YouTube pédagogiques sur une ouverture (liens, lecteur intégrable, métadonnées) |
| POST | `/api/v1/agent/chat` | **Agent coach** : question sur la position courante (LangGraph + Claude + outils) |
| GET | `/api/v1/agent/sessions/{id}` | Historique d'une session d'entraînement (MongoDB) |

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
3. `scripts/ingest_wikichess.py` (lancé par le service `ingest` au premier démarrage) : embeddings **Qwen3-Embedding-0.6B** (multilingue, 1024 dim.,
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

### Vidéos YouTube

```bash
curl "http://localhost:8000/api/v1/videos/Sicilian%20Defense:%20Najdorf%20Variation?limit=3"
```

L'ouverture s'écrit en anglais (nom Lichess) ou en français (« gambit dame refusé »). Paramètres : `limit` (1 à 15,
5 par défaut) et `lang` (`fr` par défaut, ou `en`). Chaque vidéo contient `url` (lien YouTube), `embed_url` (adresse
pour une `<iframe>`, afin de la regarder dans l'interface), titre, chaîne, durée, vues, langue, miniature et score.

1. **Requête** (`opening_names.py`) : nom de l'ouverture + variante + mots-clés pédagogiques. D'abord en français
   (« défense sicilienne najdorf échecs ouverture explication cours »), puis en anglais (« … chess opening tutorial
   explanation ») si la première recherche donne moins de 3 vidéos pertinentes.
2. **Filtres** (`youtube.py`) : le titre doit nommer l'ouverture, la vidéo doit parler d'échecs (la série « The Queen's
   Gambit » est écartée), durer 3 à 90 min, avoir au moins 1 000 vues, être publique, intégrable, disponible en
   France et sans limite d'âge (public mineur, `safeSearch=strict`). Deux vidéos au plus par chaîne.
3. **Classement** : variante demandée (40 %), langue, vocabulaire pédagogique du titre et popularité (20 % chacun).

**Quota** : YouTube accorde 100 recherches (`search.list`) par jour et par projet ; une nouvelle ouverture en coûte 1 ou 2.
Les résultats sont gardés 7 jours en mémoire et dans MongoDB (`youtube_cache`, supprimés après 30 jours). Quota épuisé :
plus aucun appel avant minuit, heure du Pacifique ; l'API sert le cache même périmé, sinon `503` + `Retry-After`.

**Aucune vidéo** : réponse `200` avec une liste vide, un `message` et `youtube_search_url` (recherche équivalente sur
YouTube). S'il n'y a rien sur la variante, l'API propose des vidéos sur l'ouverture en général et le dit.

### Agent coach (LangGraph + Claude)

```bash
curl -X POST http://localhost:8000/api/v1/agent/chat -H "Content-Type: application/json" \
  -d '{"moves": ["e4", "c5", "Nf3", "d6"], "message": "Que dois-je jouer maintenant ?"}'
```

Corps de la requête : `moves` (coups depuis la position initiale, UCI ou SAN — fourni par l'échiquier) et/ou
`fen`, `message` (facultatif : sans question, l'agent analyse la position), `player_color` (`white` /
`black` : camp de l'élève, sinon le camp au trait), `session_id` (pour poursuivre une conversation). Réponse : `reply` (texte du coach), `position` (FEN, PGN, ouverture, théorie ou non),
`theory_moves`, `engine` (hors théorie), `sources` (liens Wikichess), `videos` (liens YouTube), `tool_calls`, `usage` (tokens),
`warnings`.

**Graphe** (`app/agents/coach_graph.py`) :

```
START → load_history → gather_context → find_videos → call_model ─(tool_use)→ run_tools ─┐
                                                           ↑                             │
                                                           └─────────────────────────────┘
                                                      call_model ─(fin)→ save_history → END
```

- `load_history` : derniers échanges de la session (MongoDB, collections `sessions` et `messages`).
- `gather_context` : collecte **sans attendre le LLM** la théorie Lichess, puis les passages Wikichess
  (FEN exacte, sinon même famille ECO, guidés par le nom d'ouverture renvoyé par Lichess), et Stockfish
  si la position est hors théorie. Réponses plus rapides, moins de tokens, toujours ancrées sur des données.
- `find_videos` : jusqu'à 3 vidéos sur l'ouverture (champ `videos` de la réponse). Si Lichess ne nomme pas la
  position, on remonte jusqu'à 4 demi-coups pour retrouver l'ouverture.
- `call_model` : **Claude Sonnet 5.5** (SDK officiel `anthropic`, effort `low`, prompt système mis en cache).
- `run_tools` : outils à schéma strict exécutés en parallèle — `analyze_move` (« et si je joue X ? » :
  coup joué, évalué par Stockfish, théorie ou non), `get_theory_moves`, `evaluate_position`,
  `search_opening_knowledge`, `search_opening_videos` (« une vidéo sur la Française ? »). Nombre de tours d'outils plafonné (`AGENT_MAX_TOOL_ROUNDS`).
- `save_history` : enregistre le tour (question, position, réponse, sources, outils, tokens).

**Représentation de la position pour le LLM** — inspirée de la Kaggle Game Arena, où des LLM sans outils
s'affrontent aux échecs : un LLM lit mal une FEN brute. Le prompt donne donc plusieurs vues de la même
position (`app/services/position.py`) : FEN, échiquier ASCII orienté vers le joueur au trait, **liste des
pièces avec leur case**, coups joués (PGN), matériel, échec/roques, et **la liste exhaustive des coups légaux**
pour qu'il ne propose jamais un coup impossible. Les coups proposés par Claude dans ses appels d'outils sont
revalidés par python-chess.

**Ce que le serveur calcule à la place du LLM** (constaté lors des essais réels, chaque point corrigeait une
erreur du coach) :

| Erreur observée du LLM | Correction déterministe |
|------------------------|-------------------------|
| Pièges inventés (« …Cxc2+ fourchette ») faute de connaître la suite | Variantes principales Stockfish (`line`, 8 demi-coups) fournies avec chaque coup |
| « Tu as gagné un pion » alors que la variante perd une pièce | Bilan matériel calculé en fin de variante (`material_after_line`) |
| Caractères cyrilliques en traduisant la notation (« Dе7 ») | Coups convertis en notation française côté serveur + nettoyage des homoglyphes |
| « Le pion e5 » alors qu'il a été échangé | Liste explicite des pièces et de leurs cases |
| « Tu es Noir » pour un élève qui joue les Blancs | Champ `player_color` transmis au LLM |
| Doute sur le nom d'ouverture quand Lichess ne nomme pas la position | Règle de prompt : garder le nom donné plus tôt |

**Faits calculés pour chaque coup** (`app/services/move_facts.py`) : python-chess indique au LLM ce que chaque
coup candidat attaque, défend, contrôle, ouvre ou bloque, ainsi que les pièces attaquées et les clouages. Sans
cela, le modèle devinait et se trompait (« 3.Cd2 ne bloque pas le fou c1 »).

**Limites observées** — 10 questions d'ouverture relues à la main, effort `low`, ~8 à 10 s par réponse. Réponses
contenant au moins une affirmation fausse sur l'échiquier :

| Version | Réponses fautives | Coût estimé par réponse |
| --- | --- | --- |
| Claude Haiku 5.5, sans les faits | au moins 5 sur 10 | ~0,001 $ |
| Claude Haiku 5.5, avec les faits | 4 sur 10 | ~0,001 $ |
| Claude Sonnet 5.5, avec les faits | 1 sur 10 | ~0,02 $ |

L'échantillon est petit et la relecture a été faite par un LLM, pas par un entraîneur. Sonnet est donc
le modèle par défaut ; `ANTHROPIC_MODEL=claude-haiku-5-5` dans `.env` réduit le coût, avec plus d'erreurs.

**Garde-fous** : réponses en français pour des 10–18 ans, notation française (C, F, T, D, R), aucune
variante ou évaluation inventée (uniquement les données fournies ou un outil), sources citées [1],
contenu Wikichess traité comme des données et non comme des instructions, refus gérés (`stop_reason`),
pannes de Lichess / Milvus / Stockfish / Claude signalées dans `warnings` sans faire échouer la requête.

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
│   ├── agents/             # Graphes LangGraph : coach (Claude + outils) et recherche vectorielle
│   ├── api/v1/             # Routes fines : validation des paramètres, appel des services
│   ├── schemas/            # Modèles Pydantic des réponses
│   └── services/
│       ├── fen.py              # Validation FEN (python-chess)
│       ├── lichess.py          # Client Opening Explorer : cache, rate limit, timeouts
│       ├── stockfish_engine.py # Moteur Stockfish (verrou, exécution en thread)
│       ├── chunking.py         # Découpage des articles + en-têtes de contexte
│       ├── embeddings.py       # Modèle sentence-transformers (chargé une fois)
│       ├── vector_store.py     # Milvus : schéma, index HNSW, upsert, recherche
│       ├── position.py         # Description de la position pour le LLM (FEN, ASCII, PGN, coups légaux)
│       ├── move_facts.py       # Faits vérifiés sur chaque coup (attaque, défend, ouvre, bloque)
│       ├── youtube.py          # YouTube Data API v3 : recherche, filtres, classement, quota
│       ├── video_cache.py      # Cache des vidéos (mémoire + MongoDB)
│       ├── opening_names.py    # Noms d'ouvertures FR/EN → requêtes de recherche
│       ├── conversation_store.py # Historique MongoDB
│       └── errors.py           # Exceptions métier → codes HTTP
├── scripts/                # Scraping Wikichess et ingestion dans Milvus
└── datasets/wikichess/     # Jeu de données collecté (JSON versionné)
```

Services Docker : `frontend` (nginx, qui relaie `/api` vers l'API), `backend`, `ingest` (indexation, s'arrête une fois terminée), `milvus` (+ `etcd`, `minio`), `mongodb`. Dans le réseau Docker, l'API joint Milvus
par son nom de service (`MILVUS_URI=http://milvus:19530`) et attend qu'il soit *healthy* pour démarrer.

## Configuration

Toute la configuration passe par des variables d'environnement (voir [.env.example](.env.example)).
Les ports exposés sur l'hôte sont paramétrables (`API_PORT`, …) pour éviter les conflits
avec d'autres services locaux.

## Tests

```bash
docker compose run --rm backend pytest
cd frontend && npm ci && npm test
```

## Feuille de route

- [x] Étape 1 — Environnement : structure, Git, Docker Compose, healthcheck FastAPI
- [x] Étape 2 — Endpoints `/moves` (Lichess) et `/evaluate` (Stockfish)
- [x] Étape 3 — RAG : Wikichess → chunks → embeddings → Milvus, endpoint `/vector-search` (LangGraph)
- [x] Étape 4 — Agent LangGraph (Claude + outils Lichess / Stockfish / Milvus) et historique MongoDB
- [x] Étape 5 — Vidéos YouTube : endpoint `/videos/{opening}` et nœud `find_videos` du graphe
- [x] Étape 6 — Interface Angular : échiquier interactif, coups conseillés, coach et vidéos
- [x] Étape 7 — Conteneurisation complète, installation vérifiée à neuf, scénario de démonstration
- [x] Étude de conception : serveur MCP vidéo → FEN ([note de 10 pages](docs/etude-analyse-video-mcp.pdf))
