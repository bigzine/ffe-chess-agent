# Installation et exploitation

## 1. Prérequis

| Outil | Version | Vérifier |
|-------|---------|----------|
| Git | toutes | `git --version` |
| Docker Desktop, démarré | Compose v2 | `docker compose version` |

- **Mémoire** : au moins 6 Go attribués à Docker (*Settings → Resources*).
- **Disque** : environ 12 Go libres (images, modèle d'embedding de 1,2 Go, données).
- **Ports libres** : 4200, 8000, 19530 et 27017 (modifiables, voir plus bas).
- **Clés** (facultatives, mais nécessaires à la démonstration complète) :
  - `ANTHROPIC_API_KEY` : [console Anthropic](https://console.anthropic.com). Sans elle, pas de réponse du coach.
  - `YOUTUBE_API_KEY` : [Google Cloud](https://console.cloud.google.com), activer « YouTube Data API v3 », puis créer une
    clé restreinte à cette API. Sans elle, pas de vidéos.

## 2. Installer et démarrer

```bash
git clone https://github.com/bigzine/ffe-chess-agent.git
cd ffe-chess-agent
cp .env.example .env
```

Renseigner les deux clés dans `.env` (fichier ignoré par Git), puis :

```bash
docker compose up -d --build --wait
```

La commande rend la main quand tout est prêt. Le premier démarrage construit les images, télécharge le modèle
d'embedding et indexe Wikichess : 5 à 15 min selon la connexion. Les suivants prennent environ 35 s.

Pour suivre l'indexation dans un autre terminal : `docker compose logs -f ingest`.

| Adresse | Contenu |
|---------|---------|
| http://localhost:4200 | Application |
| http://localhost:8000/docs | Documentation interactive de l'API |

## 3. Vérifier

```bash
docker compose ps -a
```

`backend`, `frontend`, `milvus`, `etcd`, `minio` et `mongodb` doivent être `healthy`. `ingest` est `Exited (0)` : c'est
normal, il s'arrête une fois Wikichess indexé.

```bash
docker compose exec backend python -m scripts.check_stack
```

Ce script traverse toute la chaîne comme le navigateur (nginx → API → Lichess, Stockfish, Milvus, YouTube, Claude,
MongoDB) et affiche une ligne par service. Ajouter `--sans-coach` pour éviter l'appel payant à Claude (moins de 0,01 $).

## 4. Services et ordre de démarrage

```
etcd ─┐
      ├→ milvus → ingest (indexe puis s'arrête) ─┐
minio ┘                                          ├→ backend → frontend
mongodb ─────────────────────────────────────────┘
```

Chaque service attend que le précédent soit *healthy*. Les ports ne sont ouverts que sur la machine locale
(`127.0.0.1`), car MongoDB et Milvus n'ont pas de mot de passe dans ce POC.

## 5. Données persistantes

| Volume | Contenu | Si on le supprime |
|--------|---------|-------------------|
| `milvus_data`, `etcd_data`, `minio_data` | Index vectoriel Wikichess | Réindexé au démarrage suivant (supprimer les trois ensemble) |
| `mongo_data` | Conversations, cache des vidéos | **Perdu** |
| `hf_cache` | Modèle d'embedding | Retéléchargé (1,2 Go) |

Docker préfixe les noms par celui du projet, par exemple `ffe-chess-agent_mongo_data` :

```bash
docker volume ls --filter label=com.docker.compose.project=ffe-chess-agent
docker volume inspect ffe-chess-agent_mongo_data
```

| Commande | Conteneurs | Données |
|----------|-----------|---------|
| `docker compose stop` | arrêtés | gardées |
| `docker compose down` | supprimés | gardées |
| `docker compose down -v` | supprimés | **effacées** |

Vérifier soi-même la persistance : poser une question au coach, recréer les conteneurs, puis compter les messages avant
et après.

```bash
docker compose exec mongodb mongosh --quiet ffe_chess_agent --eval "db.messages.countDocuments()"
```
```bash
docker compose down && docker compose up -d --wait
```

## 6. Problèmes fréquents

| Symptôme | Solution |
|----------|----------|
| `port is already allocated` | Changer `FRONTEND_PORT`, `API_PORT`, `MILVUS_PORT` ou `MONGO_PORT` dans `.env`, puis relancer |
| `service "ingest" didn't complete successfully` | `docker compose logs ingest` ; souvent une coupure réseau pendant le téléchargement : relancer `docker compose up -d --wait` |
| `milvus` ou `backend` redémarre en boucle, `Exited (137)` | Mémoire insuffisante : attribuer plus de RAM à Docker ou fermer d'autres conteneurs |
| Le coach ne répond pas, les vidéos sont absentes | Vérifier les clés dans `.env`, puis `docker compose up -d --wait` |
| « Hors théorie » dès le premier coup | Lichess est injoignable : vérifier la connexion Internet |

Réindexer Wikichess après avoir modifié le jeu de données : reconstruire l'image, puis

```bash
docker compose run --rm ingest python -m scripts.ingest_wikichess --recreate
```
