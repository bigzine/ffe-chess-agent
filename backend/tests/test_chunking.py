import json
from pathlib import Path

import chess

from app.services.chunking import chunk_article, chunk_text, split_sentences

DATASET = Path(__file__).resolve().parent.parent / "datasets" / "wikichess" / "openings.json"

ARTICLE = {
    "id": "wikichess_897",
    "family": "Partie espagnole",
    "family_en": "Ruy Lopez (Spanish Game)",
    "wikichess_opening": "Ruy Lopez",
    "eco": "C60",
    "line_pgn": "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6",
    "fen": "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4",
    "url": "https://ficgs.com/wikichess_897.html",
    "text": "The main move. Black doesn't fear the loss of the e5 pawn : 3.Bxc6 dxc6! 4.Nxe5?! "
    "because of ..Qd4! with equality. White usually retreats the bishop.",
}


def test_chess_moves_do_not_split_sentences():
    sentences = split_sentences(ARTICLE["text"])
    assert sentences[0] == "The main move."
    assert "3.Bxc6 dxc6! 4.Nxe5?!" in sentences[1]


def test_chunks_respect_max_size_and_overlap():
    text = " ".join(f"Sentence number {i} talks about the centre and the bishops." for i in range(30))
    chunks = chunk_text(text, max_chars=200, overlap_sentences=1)
    assert len(chunks) > 3
    assert all(len(c) <= 200 for c in chunks)
    # la dernière phrase d'un chunk est reprise au début du suivant
    last_sentence = split_sentences(chunks[0])[-1]
    assert chunks[1].startswith(last_sentence)


def test_very_long_sentence_is_split_on_words():
    chunks = chunk_text("word " * 400, max_chars=100)
    assert all(len(c) <= 100 for c in chunks)


def test_chunk_article_adds_context_header_and_metadata():
    [chunk] = chunk_article(ARTICLE)
    assert chunk.id == "wikichess_897#0"
    assert chunk.embedding_text.startswith("Ouverture : Partie espagnole (Ruy Lopez (Spanish Game)) — Ruy Lopez — ECO C60")
    assert "Coups : 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6" in chunk.embedding_text
    assert chunk.text == ARTICLE["text"]
    assert chunk.metadata["fen"] == ARTICLE["fen"]


def test_dataset_is_consistent():
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    articles = data["articles"]
    assert len(articles) >= 10
    assert len({a["id"] for a in articles}) == len(articles)
    for a in articles:
        # la FEN enregistrée correspond bien à la ligne de coups
        board = chess.Board()
        for san in a["line_san"].split():
            board.push_san(san)
        assert board.fen() == a["fen"]
        assert len(a["text"]) >= 60
