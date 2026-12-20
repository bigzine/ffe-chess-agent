"""Tests de l'agent coach : graphe LangGraph complet avec des services simulés (LLM, Lichess, Milvus, MongoDB)."""

from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.agents.coach_graph import build_coach_graph
from app.agents.prompts import SYSTEM_PROMPT
from app.core.config import Settings
from app.schemas.chess import EvaluationResponse, ExplorerResult, Opening, Score, TheoryMove
from app.schemas.video import Video, VideosResponse
from app.services.errors import YouTubeQuotaError

AFTER_E4 = ["e4"]
AFTER_E4_FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


# ---------------------------------------------------------------------- Doublures


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(name, tool_input, block_id="toolu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=tool_input, id=block_id)


def response(content, stop_reason="end_turn"):
    usage = SimpleNamespace(input_tokens=100, output_tokens=50, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return SimpleNamespace(content=content, stop_reason=stop_reason, usage=usage)


class FakeLLM:
    """Imite `AsyncAnthropic` : renvoie des réponses scriptées et enregistre les requêtes."""

    def __init__(self, *responses, error: Exception | None = None):
        self._responses = list(responses)
        self.error = error
        self.requests = []
        self.messages = self

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        if self.error:
            raise self.error
        return self._responses.pop(0)


class FakeLichess:
    def __init__(self, theory: ExplorerResult | None = None, error: Exception | None = None):
        self.theory, self.error, self.calls = theory, error, []

    async def explore(self, board, **kwargs):
        self.calls.append(board.fen())
        if self.error:
            raise self.error
        return self.theory or ExplorerResult(database="masters", total_games=0)


class FakeStockfish:
    def __init__(self):
        self.calls = []

    async def evaluate(self, board, depth=None, lines=3):
        self.calls.append(board.fen())
        return EvaluationResponse(fen=board.fen(), side_to_move="white" if board.turn else "black", depth=depth or 10,
                                  score=Score(type="cp", value=-150, pawns=-1.5, label="-1.50"))


class FakeRag:
    def __init__(self, results=None, relaxed_for_fen=False):
        self.results, self.calls, self.relaxed_for_fen = results or [], [], relaxed_for_fen

    async def ainvoke(self, state):
        self.calls.append(state)
        return {"results": self.results, "filters_relaxed": self.relaxed_for_fen and "fen" in state}


class FakeStore:
    def __init__(self, history=None):
        self.history, self.saved = history or [], []

    async def recent_turns(self, session_id, limit_turns):
        return self.history

    async def save_turn(self, session_id, user_doc, assistant_doc):
        self.saved.append((session_id, user_doc, assistant_doc))

    async def get_or_create_session(self, session_id):
        return session_id or "new-session"

    async def close(self):
        pass


SICILIAN = ExplorerResult(
    database="masters", total_games=1000, opening=Opening(eco="B00", name="King's Pawn Game"),
    moves=[TheoryMove(uci="c7c5", san="c5", games=460, white_wins=140, draws=200, black_wins=120,
                      white_pct=30.4, draw_pct=43.5, black_pct=26.1,
                      opening=Opening(eco="B20", name="Sicilian Defense"))],
)
PASSAGE = {"id": "wikichess_3#0", "article_id": "wikichess_3", "score": 0.61, "opening": "Sicilian defense",
           "variation": "Défense sicilienne", "eco": "B20", "line_pgn": "1.e4 c5",
           "text": "The Sicilian Defence is the most popular response to 1.e4.", "url": "https://ficgs.com/wikichess_3.html"}


def make_graph(llm, lichess=None, store=None, rag=None, stockfish=None, videos=None, **settings):
    deps = SimpleNamespace(lichess=lichess or FakeLichess(SICILIAN), stockfish=stockfish or FakeStockfish(),
                           rag=rag or FakeRag([PASSAGE]), store=store or FakeStore())
    graph = build_coach_graph(Settings(**settings), llm, deps.lichess, deps.stockfish, deps.rag, deps.store,
                              videos=videos)
    return graph, deps


def initial_state(question="Que jouer ?", moves=AFTER_E4):
    from app.services.position import board_from_moves
    return {"session_id": "s1", "board": board_from_moves(moves), "question": question, "warnings": []}


# ---------------------------------------------------------------------- Graphe


async def test_theory_position_answers_without_tools_and_saves_history():
    llm = FakeLLM(response([text_block("Les maîtres jouent surtout 1...c5, la Sicilienne [1].")]))
    graph, deps = make_graph(llm)

    final = await graph.ainvoke(initial_state())

    assert final["reply"].startswith("Les maîtres jouent")
    assert deps.stockfish.calls == []  # en théorie : pas de moteur
    request = llm.requests[0]
    assert request["model"] == "claude-sonnet-5-5"
    assert request["system"] == SYSTEM_PROMPT
    assert request["output_config"] == {"effort": "low"}
    assert all(t["strict"] for t in request["tools"])
    prompt = request["messages"][-1]["content"]
    assert "<position>" in prompt and AFTER_E4_FEN in prompt
    assert "Coups légaux (20)" in prompt
    assert "- c5 : 460 parties (46 %)" in prompt
    assert "[1] Défense sicilienne (B20, 1.e4 c5)" in prompt
    # RAG interrogé avec la FEN exacte de la position
    assert deps.rag.calls[0]["fen"] == AFTER_E4_FEN
    [(session, user_doc, assistant_doc)] = deps.store.saved
    assert user_doc["moves_uci"] == ["e2e4"]
    assert assistant_doc["sources"][0]["url"] == PASSAGE["url"]
    assert assistant_doc["usage"]["input_tokens"] == 100


async def test_out_of_theory_position_uses_stockfish():
    llm = FakeLLM(response([text_block("On sort des sentiers battus.")]))
    graph, deps = make_graph(llm, lichess=FakeLichess(ExplorerResult(database="masters", total_games=0)))

    final = await graph.ainvoke(initial_state(moves=["e4", "e5", "Ke2"]))

    assert len(deps.stockfish.calls) == 1
    assert final["engine"].score.value == -150
    prompt = llm.requests[0]["messages"][-1]["content"]
    assert "hors théorie" in prompt
    assert "<moteur>" in prompt and "-1.50" in prompt


async def test_tool_loop_analyze_move():
    llm = FakeLLM(
        response([text_block("Je vérifie."), tool_block("analyze_move", {"move": "c5"})], stop_reason="tool_use"),
        response([text_block("Après 1...c5, la position est équilibrée.")]),
    )
    graph, deps = make_graph(llm)

    final = await graph.ainvoke(initial_state("Et si je joue c5 ?"))

    assert final["reply"] == "Après 1...c5, la position est équilibrée."
    assert final["tool_calls"] == [{"name": "analyze_move", "input": {"move": "c5"}, "error": None}]
    # 2e requête : réponse de l'assistant (avec le tool_use) + tool_result dans un message utilisateur
    second = llm.requests[1]["messages"]
    assert second[-2]["role"] == "assistant"
    tool_result = second[-1]["content"][0]
    assert tool_result["type"] == "tool_result" and tool_result["tool_use_id"] == "toolu_1"
    assert '"move": "c5"' in tool_result["content"]
    assert '"fen_after": "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"' in tool_result["content"]


async def test_illegal_move_tool_call_returns_error_to_model():
    llm = FakeLLM(
        response([tool_block("analyze_move", {"move": "Qxf7"})], stop_reason="tool_use"),
        response([text_block("Ce coup n'est pas possible ici.")]),
    )
    graph, _ = make_graph(llm)

    final = await graph.ainvoke(initial_state())

    tool_result = llm.requests[1]["messages"][-1]["content"][0]
    assert tool_result["is_error"] is True
    assert "Coups légaux" in tool_result["content"]
    assert final["tool_calls"][0]["error"]


async def test_tool_rounds_are_capped():
    looping = [response([tool_block("search_opening_knowledge", {"query": "x"}, f"t{i}")], stop_reason="tool_use")
               for i in range(2)]
    llm = FakeLLM(*looping, response([text_block("Réponse finale.")]))
    graph, _ = make_graph(llm, agent_max_tool_rounds=2)

    final = await graph.ainvoke(initial_state())

    assert final["reply"] == "Réponse finale."
    assert [r["tool_choice"] for r in llm.requests] == [{"type": "auto"}, {"type": "auto"}, {"type": "none"}]


async def test_history_is_replayed_before_current_turn():
    store = FakeStore(history=[
        {"role": "user", "content": "Bonjour", "fen": "start"},
        {"role": "assistant", "content": "Salut, prêt à t'entraîner ?"},
    ])
    llm = FakeLLM(response([text_block("ok")]))
    graph, _ = make_graph(llm, store=store)

    await graph.ainvoke(initial_state())

    messages = llm.requests[0]["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert messages[1]["content"] == "Salut, prêt à t'entraîner ?"


async def test_refusal_gets_a_friendly_reply():
    llm = FakeLLM(response([], stop_reason="refusal"))
    graph, _ = make_graph(llm)
    final = await graph.ainvoke(initial_state())
    assert "entraînement" in final["reply"]


async def test_llm_errors_degrade_gracefully():
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.AuthenticationError("bad key", response=httpx.Response(401, request=request), body=None)
    graph, deps = make_graph(FakeLLM(error=error))

    final = await graph.ainvoke(initial_state())

    assert final["reply"] is None
    assert any("ANTHROPIC_API_KEY" in w for w in final["warnings"])
    assert final["theory"].moves  # le contexte reste disponible pour l'interface
    assert deps.store.saved == []


async def test_missing_llm_and_lichess_failure_are_reported():
    from app.services.errors import LichessTimeoutError
    graph, deps = make_graph(None, lichess=FakeLichess(error=LichessTimeoutError("Lichess n'a pas répondu à temps.")))

    final = await graph.ainvoke(initial_state())

    assert final["reply"] is None
    assert any("Lichess" in w for w in final["warnings"])
    assert len(deps.stockfish.calls) == 1  # théorie inconnue -> moteur


# ---------------------------------------------------------------------- Endpoint


@pytest.fixture
def fake_agent(client):
    llm = FakeLLM(response([text_block("Joue 1...c5 !")]))
    graph, deps = make_graph(llm)
    client.app.state.coach_graph = graph
    client.app.state.conversation_store = deps.store
    return llm, deps


def test_chat_endpoint(client, fake_agent):
    r = client.post("/api/v1/agent/chat", json={"moves": ["e2e4"], "message": "Que jouer ?"})
    assert r.status_code == 200
    body = r.json()
    assert body["session_id"] == "new-session"
    assert body["reply"] == "Joue 1...c5 !"
    assert body["position"] == {"fen": AFTER_E4_FEN, "side_to_move": "black", "pgn": "1. e4",
                                "opening": {"eco": "B00", "name": "King's Pawn Game"}, "is_theory": True}
    assert body["theory_moves"][0]["san"] == "c5"
    assert body["sources"][0]["title"] == "Défense sicilienne"


def test_chat_with_fen_only_and_default_question(client, fake_agent):
    llm, _ = fake_agent
    r = client.post("/api/v1/agent/chat", json={"fen": AFTER_E4_FEN})
    assert r.status_code == 200
    assert "Où en suis-je dans l'ouverture" in llm.requests[0]["messages"][-1]["content"]


def test_chat_rejects_inconsistent_fen_and_moves(client, fake_agent):
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    r = client.post("/api/v1/agent/chat", json={"moves": ["e4"], "fen": start})
    assert r.status_code == 422


def test_chat_requires_a_position(client, fake_agent):
    assert client.post("/api/v1/agent/chat", json={"message": "salut"}).status_code == 422


def test_chat_rejects_illegal_moves(client, fake_agent):
    r = client.post("/api/v1/agent/chat", json={"moves": ["e4", "e4"]})
    assert r.status_code == 422
    assert "n°2" in r.json()["detail"]


async def test_knowledge_search_is_guided_by_lichess_opening_name():
    llm = FakeLLM(response([text_block("ok")]))
    graph, deps = make_graph(llm)
    await graph.ainvoke(initial_state("Que jouer ?"))
    assert deps.rag.calls[0]["query"] == "King's Pawn Game (B00) Que jouer ?"


async def test_knowledge_falls_back_to_eco_family_when_no_article_for_position():
    llm = FakeLLM(response([text_block("ok")]))
    graph, deps = make_graph(llm, rag=FakeRag([PASSAGE], relaxed_for_fen=True))
    await graph.ainvoke(initial_state())
    assert [("fen" in c, c.get("eco")) for c in deps.rag.calls] == [(True, None), (False, "B")]


async def test_player_color_is_given_to_the_model():
    llm = FakeLLM(response([text_block("ok")]), response([text_block("ok")]))
    graph, _ = make_graph(llm)
    await graph.ainvoke({**initial_state(), "player_color": "white"})
    await graph.ainvoke(initial_state())
    assert "L'élève joue les Blancs (c'est à son adversaire de jouer)." in llm.requests[0]["messages"][-1]["content"]
    assert "on suppose qu'il joue les Noirs, le camp au trait" in llm.requests[1]["messages"][-1]["content"]


# ---------------------------------------------------------------------- Vidéos


class FakeVideos:
    def __init__(self, error: Exception | None = None):
        self.error, self.calls = error, []

    async def search(self, opening, limit=None, lang="fr"):
        self.calls.append(opening)
        if self.error:
            raise self.error
        video = Video(id=f"id{len(self.calls)}", title=f"Cours : {opening}", channel="Chaîne", url="https://www.youtube.com/watch?v=x",
                      embed_url="https://www.youtube-nocookie.com/embed/x", duration_seconds=600, duration="10:00", score=0.9)
        return VideosResponse(opening=opening, queries=[], count=1, videos=[video], youtube_search_url="")


async def test_videos_are_proposed_for_the_current_opening():
    videos = FakeVideos()
    llm = FakeLLM(response([text_block("ok")]))
    graph, deps = make_graph(llm, videos=videos)
    final = await graph.ainvoke(initial_state())
    assert videos.calls == ["King's Pawn Game"]
    assert final["videos"][0]["title"] == "Cours : King's Pawn Game"
    assert "<videos>\n- « Cours : King's Pawn Game » — Chaîne" in llm.requests[0]["messages"][-1]["content"]
    assert deps.store.saved[0][2]["videos"][0]["id"] == "id1"


async def test_videos_use_last_named_opening():
    class Lichess(FakeLichess):
        async def explore(self, board, **kwargs):
            return SICILIAN if len(board.move_stack) == 1 else ExplorerResult(database="masters", total_games=0)

    videos = FakeVideos()
    graph, _ = make_graph(FakeLLM(response([text_block("ok")])), lichess=Lichess(), videos=videos)
    await graph.ainvoke(initial_state(moves=["e4", "e5", "Ke2"]))
    assert videos.calls == ["King's Pawn Game"]


async def test_video_failure_only_adds_a_warning():
    videos = FakeVideos(error=YouTubeQuotaError("Quota YouTube épuisé, réessayez plus tard."))
    graph, _ = make_graph(FakeLLM(response([text_block("ok")])), videos=videos)
    final = await graph.ainvoke(initial_state())
    assert final["reply"] == "ok" and final["videos"] == []
    assert any("Quota YouTube" in w for w in final["warnings"])


async def test_video_tool_results_are_listed_first():
    llm = FakeLLM(
        response([tool_block("search_opening_videos", {"opening": "French Defense"})], stop_reason="tool_use"),
        response([text_block("Regarde celle-ci.")]),
    )
    graph, _ = make_graph(llm, videos=FakeVideos())
    final = await graph.ainvoke(initial_state("Une vidéo sur la Française ?"))
    assert [v["title"] for v in final["videos"]] == ["Cours : French Defense", "Cours : King's Pawn Game"]
