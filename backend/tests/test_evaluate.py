"""Tests avec le vrai moteur Stockfish (exécutés dans le conteneur, ignorés sinon)."""

import pytest

from app.services.stockfish_engine import StockfishService
from tests.conftest import AFTER_E4_FEN, START_FEN, make_settings, requires_stockfish


@pytest.fixture
def single_thread(client):
    """Avec plusieurs threads, Stockfish n'est pas déterministe : le meilleur coup peut varier."""
    default = client.app.state.stockfish
    client.app.state.stockfish = StockfishService(make_settings(stockfish_threads=1))
    yield
    client.app.state.stockfish.close()
    client.app.state.stockfish = default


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


@requires_stockfish
def test_principal_variation_shows_the_blackburne_trap(client, single_thread):
    # 1.e4 e5 2.Nf3 Nc6 3.Bc4 Nd4 4.Nxe5? : la PV doit montrer 4...Qg5! (double attaque e5 / g2)
    fen = "r1bqkbnr/pppp1ppp/8/4N3/2BnP3/8/PPPP1PPP/RNBQK2R b KQkq - 0 4"
    body = client.get(_url(fen), params={"depth": 18, "lines": 2}).json()
    assert body["side_to_move"] == "black"
    assert body["best_move"]["san"] == "Qg5"
    assert body["best_move"]["line"].startswith("4...Qg5")
    assert body["score"]["value"] < 0  # point de vue des Blancs : avantage noir


@requires_stockfish
def test_line_in_french_with_material_balance(client, single_thread):
    fen = "r1bqkbnr/pppp1ppp/8/4N3/2BnP3/8/PPPP1PPP/RNBQK2R b KQkq - 0 4"
    best = client.get(_url(fen), params={"depth": 18, "lines": 1}).json()["best_move"]
    assert best["line_fr"].startswith("4...Dg5")
    assert best["material_after_line"] is not None
