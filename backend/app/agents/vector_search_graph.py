"""Graphe LangGraph de recherche vectorielle (RAG — étape « retrieval »).

    build_filter -> embed_query -> search -> postprocess --(résultats ?)--> format_response
                                      ^                        |
                                      +---- relax_filters <----+  (aucun résultat ET filtres actifs)

- build_filter : traduit les filtres (code ECO, FEN exacte) en expression Milvus ;
- embed_query  : ajoute le nom anglais de l'ouverture citée, puis vectorise la question ;
- search       : recherche des plus proches voisins dans Milvus ;
- postprocess  : seuil de score + un seul passage par article (diversité des sources) ;
- relax_filters: si les filtres ne donnent rien, on relance une fois sans filtre ;
- format_response : résultats structurés + bloc de contexte numéroté, prêt pour le prompt du LLM
  de l'agent (étape suivante).

Les appels bloquants (modèle, Milvus) sont exécutés dans des threads.
"""

import asyncio
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.embeddings import EmbeddingService
from app.services.opening_names import with_english_name
from app.services.vector_store import MilvusVectorStore

_ECO_RE = re.compile(r"^[A-E]\d{0,2}$")


class SearchState(TypedDict, total=False):
    # Entrées
    query: str
    top_k: int
    min_score: float
    eco: str | None
    fen: str | None
    # Calculés
    filter_expr: str
    filters_relaxed: bool
    query_vector: list[float]
    hits: list[dict]
    results: list[dict]
    context: str


def build_vector_search_graph(embedder: EmbeddingService, store: MilvusVectorStore):
    async def build_filter(state: SearchState) -> SearchState:
        clauses = []
        if state.get("eco"):
            eco = state["eco"].upper()
            if not _ECO_RE.match(eco):
                raise ValueError(f"Code ECO invalide : {state['eco']}")
            clauses.append(f'eco like "{eco}%"')
        if state.get("fen"):
            # FEN normalisée en amont par python-chess : pas de guillemets possibles
            clauses.append(f'fen == "{state["fen"]}"')
        return {"filter_expr": " and ".join(clauses), "filters_relaxed": False}

    async def embed_query(state: SearchState) -> SearchState:
        vector = await asyncio.to_thread(embedder.embed_query, with_english_name(state["query"]))
        return {"query_vector": vector}

    async def search(state: SearchState) -> SearchState:
        # On récupère plus de candidats que demandé pour pouvoir dédoublonner par article
        hits = await asyncio.to_thread(
            store.search, state["query_vector"], state["top_k"] * 3, state.get("filter_expr", "")
        )
        return {"hits": hits}

    async def postprocess(state: SearchState) -> SearchState:
        best_by_article: dict[str, dict] = {}
        # Filtre FEN actif : la position est exacte, le passage est pertinent quel que soit son score
        threshold = 0.0 if state.get("fen") and not state.get("filters_relaxed") else state["min_score"]
        for hit in state["hits"]:
            if hit["score"] < threshold:
                continue
            current = best_by_article.get(hit["article_id"])
            if current is None or hit["score"] > current["score"]:
                best_by_article[hit["article_id"]] = hit
        results = sorted(best_by_article.values(), key=lambda h: h["score"], reverse=True)
        return {"results": results[: state["top_k"]]}

    async def relax_filters(state: SearchState) -> SearchState:
        return {"filter_expr": "", "filters_relaxed": True}

    async def format_response(state: SearchState) -> SearchState:
        lines = []
        for i, r in enumerate(state["results"], start=1):
            title = r.get("variation") or r["opening"]
            lines.append(f"[{i}] {title} ({r['eco']}) — {r['line_pgn']}\n{r['text']}\nSource : {r['url']}")
        return {"context": "\n\n".join(lines)}

    def route_after_postprocess(state: SearchState) -> str:
        if not state["results"] and state.get("filter_expr") and not state.get("filters_relaxed"):
            return "relax_filters"
        return "format_response"

    graph = StateGraph(SearchState)
    graph.add_node("build_filter", build_filter)
    graph.add_node("embed_query", embed_query)
    graph.add_node("search", search)
    graph.add_node("postprocess", postprocess)
    graph.add_node("relax_filters", relax_filters)
    graph.add_node("format_response", format_response)

    graph.add_edge(START, "build_filter")
    graph.add_edge("build_filter", "embed_query")
    graph.add_edge("embed_query", "search")
    graph.add_edge("search", "postprocess")
    graph.add_conditional_edges("postprocess", route_after_postprocess, ["relax_filters", "format_response"])
    graph.add_edge("relax_filters", "search")
    graph.add_edge("format_response", END)
    return graph.compile()
