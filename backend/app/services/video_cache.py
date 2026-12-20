"""Cache des recherches YouTube : mémoire + MongoDB (collection `youtube_cache`).

YouTube n'accorde que 100 recherches par jour : le cache doit survivre aux redémarrages de l'API.
Un index TTL supprime les entrées après 30 jours (durée maximale de conservation des données
autorisée par les règles de l'API YouTube). Si MongoDB est en panne, le cache mémoire prend le relais.
"""

import logging
from datetime import UTC, datetime, timedelta

from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

MAX_AGE = timedelta(days=30)


class VideoCache:
    def __init__(self, collection=None):
        self._collection = collection
        self._memory: dict[str, dict] = {}
        self._index_ready = False

    async def get(self, key: str) -> dict | None:
        """Entrée {queries, videos, fetched_at}, même ancienne : l'appelant juge de sa fraîcheur."""
        entry = self._memory.get(key)
        if entry is None and self._collection is not None:
            try:
                entry = await self._collection.find_one({"_id": key})
            except PyMongoError as exc:
                logger.warning("Cache vidéo MongoDB indisponible (lecture) : %s", type(exc).__name__)
            if entry:
                self._memory[key] = entry
        if entry and datetime.now(UTC) - entry["fetched_at"] > MAX_AGE:
            self._memory.pop(key, None)
            return None
        return entry

    async def set(self, key: str, queries: list[str], videos: list[dict]) -> None:
        entry = {"_id": key, "queries": queries, "videos": videos, "fetched_at": datetime.now(UTC)}
        self._memory[key] = entry
        if self._collection is None:
            return
        try:
            if not self._index_ready:
                await self._collection.create_index("fetched_at", expireAfterSeconds=int(MAX_AGE.total_seconds()))
                self._index_ready = True
            await self._collection.replace_one({"_id": key}, entry, upsert=True)
        except PyMongoError as exc:
            logger.warning("Cache vidéo MongoDB indisponible (écriture) : %s", type(exc).__name__)
