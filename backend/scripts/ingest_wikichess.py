"""Chargement du jeu de données Wikichess dans Milvus.

Étapes : lecture du JSON -> découpage en chunks -> embeddings -> upsert dans Milvus.

Lancé automatiquement par le service `ingest` de docker-compose (option --if-needed).

Usage manuel (conteneurs lancés avec `docker compose up -d`) :
    docker compose exec backend python -m scripts.ingest_wikichess
    docker compose exec backend python -m scripts.ingest_wikichess --recreate   # repart de zéro
    docker compose exec backend python -m scripts.ingest_wikichess --dry-run    # chunking seul

Les identifiants de chunks sont déterministes ("wikichess_3#0") : relancer le script met à jour
les passages existants au lieu de créer des doublons.
"""

import argparse
import json
import logging
import time
from pathlib import Path

from app.core.config import get_settings
from app.services.chunking import chunk_article
from app.services.embeddings import EmbeddingService
from app.services.vector_store import MilvusVectorStore

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "datasets" / "wikichess" / "openings.json"

logger = logging.getLogger("ingest_wikichess")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--max-chars", type=int, default=600, help="Taille maximale d'un chunk")
    parser.add_argument("--overlap", type=int, default=1, help="Phrases de chevauchement entre chunks")
    parser.add_argument("--recreate", action="store_true", help="Supprime et recrée la collection")
    parser.add_argument("--if-needed", action="store_true", help="Ne fait rien si la collection est déjà complète")
    parser.add_argument("--dry-run", action="store_true", help="Affiche les chunks sans rien indexer")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    articles = json.loads(args.dataset.read_text(encoding="utf-8"))["articles"]
    chunks = [c for a in articles for c in chunk_article(a, args.max_chars, args.overlap)]
    sizes = [len(c.text) for c in chunks]
    logger.info("%d articles -> %d chunks (taille moy. %d car., max %d)",
                len(articles), len(chunks), sum(sizes) // len(sizes), max(sizes))

    if args.dry_run:
        for c in chunks:
            print(f"--- {c.id}\n{c.embedding_text}\n")
        return

    settings = get_settings()
    store = MilvusVectorStore(settings)
    if args.if_needed and not args.recreate and store.contains([c.id for c in chunks]):
        logger.info("Collection '%s' déjà complète : rien à faire.", store.collection)
        store.close()
        return

    embedder = EmbeddingService(settings)

    start = time.perf_counter()
    vectors = embedder.embed_documents([c.embedding_text for c in chunks])
    logger.info("Embeddings calculés avec %s en %.1fs (dim=%d)",
                embedder.model_name, time.perf_counter() - start, len(vectors[0]))

    if args.recreate:
        store.recreate_collection(dim=len(vectors[0]))
    else:
        store.ensure_collection(dim=len(vectors[0]))

    rows = [
        {"id": c.id, "vector": v, "article_id": c.article_id, "chunk_index": c.chunk_index,
         "text": c.text, **c.metadata}
        for c, v in zip(chunks, vectors, strict=True)
    ]
    count = store.upsert(rows)
    logger.info("%d chunks indexés dans la collection '%s' (%s)", count, store.collection, settings.milvus_uri)
    store.close()


if __name__ == "__main__":
    main()
