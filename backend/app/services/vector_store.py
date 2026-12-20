"""Accès à Milvus : création de la collection, insertion des chunks, recherche vectorielle."""

import logging

from pymilvus import DataType, MilvusClient
from pymilvus.exceptions import MilvusException

from app.core.config import Settings
from app.services.errors import VectorStoreUnavailableError

logger = logging.getLogger(__name__)

# Champs renvoyés avec chaque résultat
OUTPUT_FIELDS = ["text", "family", "family_en", "opening", "variation", "eco", "line_pgn", "fen", "url", "source",
                 "article_id", "chunk_index"]

# Tailles maximales des champs VARCHAR
_VARCHAR = {"id": 64, "article_id": 64, "text": 4096, "family": 128, "family_en": 128, "opening": 256, "variation": 128,
            "eco": 8, "line_pgn": 512, "fen": 128, "url": 256, "source": 32}


class MilvusVectorStore:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._client: MilvusClient | None = None
        self.collection = settings.milvus_collection

    @property
    def client(self) -> MilvusClient:
        if self._client is None:
            try:
                self._client = MilvusClient(
                    uri=self._settings.milvus_uri,
                    token=self._settings.milvus_token or "",
                    timeout=self._settings.milvus_timeout_seconds,
                )
            except MilvusException as exc:
                raise VectorStoreUnavailableError(f"Milvus injoignable ({self._settings.milvus_uri}).") from exc
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    # ------------------------------------------------------------------ Ingestion

    def recreate_collection(self, dim: int) -> None:
        if self.client.has_collection(self.collection):
            self.client.drop_collection(self.collection)
        self.ensure_collection(dim)

    def ensure_collection(self, dim: int) -> None:
        if self.client.has_collection(self.collection):
            return
        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=_VARCHAR["id"])
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dim)
        schema.add_field("chunk_index", DataType.INT64)
        for name, length in _VARCHAR.items():
            if name != "id":
                schema.add_field(name, DataType.VARCHAR, max_length=length)

        index_params = self.client.prepare_index_params()
        # Vecteurs normalisés -> similarité cosinus ; HNSW = bon compromis rapidité / rappel
        index_params.add_index(field_name="vector", index_type="HNSW", metric_type="COSINE",
                               params={"M": 16, "efConstruction": 200})
        self.client.create_collection(self.collection, schema=schema, index_params=index_params)
        logger.info("Collection %s créée (dim=%d)", self.collection, dim)

    def upsert(self, rows: list[dict]) -> int:
        result = self.client.upsert(self.collection, rows)
        self.client.flush(self.collection)
        return int(result.get("upsert_count", len(rows)))

    def contains(self, ids: list[str]) -> bool:
        """Vrai si tous ces passages sont indexés (faux après une ingestion interrompue)."""
        if not self.client.has_collection(self.collection):
            return False
        self.client.load_collection(self.collection)
        return len(self.client.get(self.collection, ids=ids, output_fields=["id"])) == len(ids)

    def count(self) -> int:
        stats = self.client.get_collection_stats(self.collection)
        return int(stats.get("row_count", 0))

    # ------------------------------------------------------------------ Recherche

    def search(self, vector: list[float], top_k: int, filter_expr: str = "") -> list[dict]:
        try:
            if not self.client.has_collection(self.collection):
                raise VectorStoreUnavailableError(
                    f"La collection '{self.collection}' n'existe pas : lancez le script d'ingestion "
                    "(python -m scripts.ingest_wikichess)."
                )
            self.client.load_collection(self.collection)
            results = self.client.search(
                self.collection,
                data=[vector],
                limit=top_k,
                filter=filter_expr,
                output_fields=OUTPUT_FIELDS,
                search_params={"metric_type": "COSINE", "params": {"ef": max(64, top_k * 4)}},
            )
        except MilvusException as exc:
            raise VectorStoreUnavailableError(f"Erreur Milvus : {exc.message}") from exc
        return [{"id": hit["id"], "score": float(hit["distance"]), **hit["entity"]} for hit in results[0]]
