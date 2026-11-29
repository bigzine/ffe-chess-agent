import httpx

from tests.conftest import AFTER_E4_FEN, MASTERS_AFTER_E4, LichessMock

URL = "/api/v1/moves/" + AFTER_E4_FEN.replace(" ", "_")


def test_theory_moves_from_lichess(client, use_lichess, fake_stockfish):
    use_lichess(LichessMock(payload=MASTERS_AFTER_E4))

    r = client.get(URL)
    assert r.status_code == 200
    body = r.json()
    assert body["is_theory"] is True
    assert body["source"] == "lichess"
    assert body["side_to_move"] == "black"
    assert body["opening"] == {"eco": "B00", "name": "King's Pawn"}
    assert [m["san"] for m in body["moves"]] == ["c5", "e5"]  # e2e4 illégal filtré
    assert body["moves"][0]["games"] == 120
    assert body["moves"][0]["white_pct"] == 41.7
    assert body["top_games"][0]["url"] == "https://lichess.org/bjSF8DMw"
    assert "engine" not in body
    assert fake_stockfish.calls == 0


def test_fen_with_encoded_spaces(client, use_lichess, fake_stockfish):
    use_lichess(LichessMock(payload=MASTERS_AFTER_E4))
    r = client.get("/api/v1/moves/" + AFTER_E4_FEN.replace(" ", "%20"))
    assert r.status_code == 200
    assert r.json()["fen"] == AFTER_E4_FEN


def test_out_of_theory_falls_back_to_stockfish(client, use_lichess, fake_stockfish):
    use_lichess(LichessMock(payload={"white": 0, "draws": 0, "black": 0, "moves": [], "topGames": []}))

    body = client.get(URL).json()
    assert body["is_theory"] is False
    assert body["source"] == "stockfish"
    assert body["moves"] == []
    assert body["engine"]["score"]["value"] == 42
    assert fake_stockfish.calls == 1


def test_lichess_timeout_falls_back_with_warning(client, use_lichess, fake_stockfish):
    use_lichess(LichessMock(exc=httpx.ReadTimeout("timeout")))

    body = client.get(URL).json()
    assert body["source"] == "stockfish"
    assert "temps" in body["warning"]


def test_lichess_timeout_without_fallback_returns_504(client, use_lichess, fake_stockfish):
    use_lichess(LichessMock(exc=httpx.ReadTimeout("timeout")))
    r = client.get(URL, params={"fallback": False})
    assert r.status_code == 504


def test_rate_limit_sets_cooldown_and_retry_after(client, use_lichess, fake_stockfish):
    mock = use_lichess(LichessMock(status=429))

    r = client.get(URL, params={"fallback": False})
    assert r.status_code == 503
    assert r.headers["Retry-After"] == "60"

    # Pendant la pause, aucune nouvelle requête n'est envoyée à Lichess
    r = client.get(URL, params={"fallback": False})
    assert r.status_code == 503
    assert mock.calls == 1


def test_responses_are_cached(client, use_lichess, fake_stockfish):
    mock = use_lichess(LichessMock(payload=MASTERS_AFTER_E4))
    client.get(URL)
    client.get(URL)
    assert mock.calls == 1


def test_lichess_db_without_token_is_explained(client, use_lichess, fake_stockfish):
    use_lichess(LichessMock(status=401))
    r = client.get(URL, params={"database": "lichess", "fallback": False})
    assert r.status_code == 502
    assert "LICHESS_API_TOKEN" in r.json()["detail"]


def test_invalid_fen_returns_422(client, fake_stockfish):
    r = client.get("/api/v1/moves/pas-une-fen")
    assert r.status_code == 422
    assert "FEN invalide" in r.json()["detail"]
