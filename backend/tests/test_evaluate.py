"""Tests avec le vrai moteur Stockfish (exécutés dans le conteneur, ignorés sinon)."""

from tests.conftest import AFTER_E4_FEN, START_FEN, requires_stockfish


def _url(fen: str) -> str:
    return "/api/v1/evaluate/" + fen.replace(" ", "_")


@requires_stockfish
def test_start_position_is_balanced(client):
    r = client.get(_url(START_FEN), params={"depth": 10, "lines": 3})
    assert r.status_code == 200
    body = r.json()
    assert body["side_to_move"] == "white"
    assert body["score"]["type"] == "cp"
    assert abs(body["score"]["value"]) < 100
    assert len(body["top_moves"]) == 3
    assert body["best_move"]["uci"] == body["top_moves"][0]["uci"]


@requires_stockfish
def test_score_is_from_white_point_of_view(client):
    # Noirs au trait mais sans Dame : gros avantage blanc, score positif
    fen = "rnb1kbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    body = client.get(_url(fen), params={"depth": 8}).json()
    assert body["score"]["value"] > 500
    assert all(m["score"]["value"] > 500 for m in body["top_moves"] if m["score"]["type"] == "cp")


@requires_stockfish
def test_mate_in_one_detected(client):
    # Mat du berger : Dxf7#
    fen = "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
    body = client.get(_url(fen), params={"depth": 8}).json()
    assert body["score"] == {"type": "mate", "value": 1, "label": "#1"}
    assert body["best_move"]["san"] == "Qxf7#"


@requires_stockfish
def test_finished_game_is_reported(client):
    fen = "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"
    body = client.get(_url(fen)).json()
    assert body["game_over"] == "checkmate"
    assert body["score"]["label"] == "1-0"
    assert "best_move" not in body


@requires_stockfish
def test_depth_is_capped(client):
    body = client.get(_url(AFTER_E4_FEN), params={"depth": 30, "lines": 1}).json()
    assert body["depth"] == 25


def test_invalid_fen_returns_422(client):
    assert client.get("/api/v1/evaluate/8/8/8/8/8/8/8/8_w_-_-_0_1").status_code == 422


def test_depth_out_of_range_returns_422(client):
    assert client.get(_url(START_FEN), params={"depth": 99}).status_code == 422
