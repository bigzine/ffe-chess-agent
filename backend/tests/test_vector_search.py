"""Tests du graphe LangGraph et de l'endpoint, avec un embedder et un Milvus simulés."""

import pytest

from app.agents.vector_search_graph import build_vector_search_graph
from app.core.config import Settings
from app.services.vector_store import MilvusVectorStore


def _hit(article_id, score, chunk=0, eco="B20", opening="Sicilian defense"):
    return {
        "id": f"{article_id}#{chunk}", "score": score, "article_id": article_id, "chunk_index": chunk,
        "text": f"texte {article_id} {chunk}", "family": "Défense sicilienne", "family_en": "Sicilian Defense",
        "opening": opening, "eco": eco, "line_pgn": "1.e4 c5",
        "fen": "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        "url": f"https://ficgs.com/{article_id}.html", "source": "wikichess",
    }


class FakeEmbedder:
    model_name = "fake-embedder"

    def __init__(self):
        self.queries = []

    def embed_query(self, text):
        self.queries.append(text)
        return [0.1, 0.2, 0.3]


class FakeStore:
    collection = "test_collection"

    def __init__(self, hits_by_filter):
        self.hits_by_filter = hits_by_filter
        self.calls = []

    def search(self, vector, top_k, filter_expr=""):
        self.calls.append((top_k, filter_expr))
        return self.hits_by_filter.get(filter_expr, [])[:top_k]

    def close(self):
        pass


async def _run(store, **state):
    graph = build_vector_search_graph(FakeEmbedder(), store)
    return await graph.ainvoke({"top_k": 3, "min_score": 0.4, **state})


async def test_graph_dedupes_by_article_and_applies_threshold():
    store = FakeStore({"": [_hit("a", 0.9, 0), _hit("a", 0.8, 1), _hit("b", 0.7), _hit("c", 0.2)]})
    final = await _run(store, query="sicilienne")
    assert [r["id"] for r in final["results"]] == ["a#0", "b#0"]  # a#1 doublon, c sous le seuil
    assert final["context"].startswith("[1] Sicilian defense (B20) — 1.e4 c5")
    assert store.calls == [(9, "")]  # top_k * 3 candidats


async def test_graph_builds_eco_and_fen_filters():
    fen = "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    expected = f'eco like "B2%" and fen == "{fen}"'
    store = FakeStore({expected: [_hit("a", 0.9)]})
    final = await _run(store, query="plan", eco="b2", fen=fen)
    assert store.calls[0][1] == expected
    assert final["filters_relaxed"] is False


async def test_graph_relaxes_filters_when_nothing_matches():
    store = FakeStore({"": [_hit("a", 0.9)]})
    final = await _run(store, query="sicilienne", eco="E")
    assert [c[1] for c in store.calls] == ['eco like "E%"', ""]
    assert final["filters_relaxed"] is True
    assert len(final["results"]) == 1


async def test_graph_rejects_invalid_eco():
    with pytest.raises(ValueError):
        await _run(FakeStore({}), query="x", eco='B" or 1==1')


# ------------------------------------------------------------------ Endpoint


@pytest.fixture
def fake_rag(client):
    store = FakeStore({"": [_hit("a", 0.9), _hit("b", 0.6)]})
    embedder = FakeEmbedder()
    client.app.state.embedder = embedder
    client.app.state.vector_store = store
    client.app.state.vector_search_graph = build_vector_search_graph(embedder, store)
    return store


def test_endpoint_returns_results(client, fake_rag):
    r = client.get("/api/v1/vector-search", params={"q": "défense sicilienne", "top_k": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "fake-embedder"
    assert body["collection"] == "test_collection"
    assert [x["chunk_id"] for x in body["results"]] == ["a#0", "b#0"]
    assert body["results"][0]["url"] == "https://ficgs.com/a.html"
    assert "[2]" in body["context"]


def test_endpoint_validates_fen_filter(client, fake_rag):
    r = client.get("/api/v1/vector-search", params={"q": "plan", "fen": "pas-une-fen"})
    assert r.status_code == 422


def test_endpoint_normalizes_fen_filter(client, fake_rag):
    fen = "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR_w_KQkq_-_0_2"
    body = client.get("/api/v1/vector-search", params={"q": "plan", "fen": fen}).json()
    assert body["filters"]["fen"] == fen.replace("_", " ")


def test_endpoint_requires_query(client, fake_rag):
    assert client.get("/api/v1/vector-search").status_code == 422


async def test_exact_fen_filter_ignores_score_threshold():
    fen = "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    store = FakeStore({f'fen == "{fen}"': [_hit("a", 0.1)]})
    final = await _run(store, query="plans", fen=fen)
    assert [r["id"] for r in final["results"]] == ["a#0"]
    assert final["filters_relaxed"] is False


@pytest.mark.parametrize(("exists", "stored", "expected"), [
    (False, [], False),
    (True, ["a#0"], False),  # ingestion interrompue : il faut réindexer
    (True, ["a#0", "a#1"], True),
])
def test_store_contains_detects_incomplete_collection(exists, stored, expected):
    class FakeClient:
        def has_collection(self, name):
            return exists

        def load_collection(self, name):
            pass

        def get(self, name, ids, output_fields):
            return [{"id": i} for i in ids if i in stored]

    store = MilvusVectorStore(Settings())
    store._client = FakeClient()
    assert store.contains(["a#0", "a#1"]) is expected
