"""Historique des conversations de l'agent dans MongoDB.

Collections :
- `sessions` : une session d'entraînement (créée au premier message), métadonnées et compteurs ;
- `messages` : un document par tour (utilisateur ou agent), avec la position (FEN, coups joués),
  les sources utilisées, les outils appelés et la consommation de tokens ;
- `youtube_cache` : recherches de vidéos (gérée par app.services.video_cache).

Séparer les messages des sessions évite des documents qui grossissent sans limite et permet
d'analyser facilement les positions les plus travaillées par les jeunes joueurs.
"""

import logging
import uuid
from datetime import UTC, datetime

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.services.errors import ExternalServiceError

logger = logging.getLogger(__name__)


class ConversationStoreUnavailableError(ExternalServiceError):
    status_code = 503


class ConversationStore:
    def __init__(self, settings: Settings, client: AsyncMongoClient | None = None):
        self._client = client or AsyncMongoClient(
            settings.mongo_uri,
            serverSelectionTimeoutMS=settings.mongo_timeout_ms,
            tz_aware=True,
        )
        db = self._client[settings.mongo_db]
        self.sessions = db["sessions"]
        self.messages = db["messages"]
        self.youtube_cache = db["youtube_cache"]
        self._indexes_ready = False

    async def close(self) -> None:
        await self._client.close()

    async def _ensure_indexes(self) -> None:
        if not self._indexes_ready:
            await self.messages.create_index([("session_id", ASCENDING), ("created_at", ASCENDING)])
            await self.messages.create_index([("fen", ASCENDING)])
            self._indexes_ready = True

    async def get_or_create_session(self, session_id: str | None) -> str:
        try:
            await self._ensure_indexes()
            if session_id and await self.sessions.find_one({"_id": session_id}, {"_id": 1}):
                return session_id
            new_id = session_id or uuid.uuid4().hex
            now = datetime.now(UTC)
            await self.sessions.insert_one({"_id": new_id, "created_at": now, "updated_at": now, "turns": 0})
            return new_id
        except PyMongoError as exc:
            raise ConversationStoreUnavailableError(f"MongoDB indisponible : {exc}") from exc

    async def recent_turns(self, session_id: str, limit_turns: int) -> list[dict]:
        """Derniers échanges (utilisateur + agent), du plus ancien au plus récent."""
        try:
            cursor = self.messages.find(
                {"session_id": session_id}, {"_id": 0, "role": 1, "content": 1, "fen": 1}
            ).sort("created_at", DESCENDING).limit(limit_turns * 2)
            docs = await cursor.to_list()
        except PyMongoError as exc:
            raise ConversationStoreUnavailableError(f"MongoDB indisponible : {exc}") from exc
        return list(reversed(docs))

    async def save_turn(self, session_id: str, user_doc: dict, assistant_doc: dict) -> None:
        now = datetime.now(UTC)
        try:
            await self.messages.insert_many([
                {"session_id": session_id, "role": "user", "created_at": now, **user_doc},
                {"session_id": session_id, "role": "assistant", "created_at": now, **assistant_doc},
            ])
            await self.sessions.update_one(
                {"_id": session_id},
                {"$set": {"updated_at": now, "last_fen": user_doc.get("fen")}, "$inc": {"turns": 1}},
            )
        except PyMongoError:
            # La réponse a déjà été produite : on ne la perd pas pour un problème d'historique
            logger.exception("Impossible d'enregistrer le tour dans MongoDB")

    async def get_session(self, session_id: str) -> dict | None:
        try:
            session = await self.sessions.find_one({"_id": session_id})
            if session is None:
                return None
            messages = await self.messages.find({"session_id": session_id}, {"_id": 0}).sort(
                "created_at", ASCENDING
            ).to_list()
        except PyMongoError as exc:
            raise ConversationStoreUnavailableError(f"MongoDB indisponible : {exc}") from exc
        session["session_id"] = session.pop("_id")
        session["messages"] = messages
        return session
