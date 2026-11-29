"""Collecte d'articles Wikichess (https://ficgs.com/wikichess.html) sur les ouvertures populaires.

Usage (depuis le dossier backend/ ou dans le conteneur) :
    python -m scripts.scrape_wikichess                # écrit datasets/wikichess/openings.json
    python -m scripts.scrape_wikichess --delay 2      # pause entre deux requêtes (politesse)

Le scraper suit les liens de coups depuis la position initiale, vérifie chaque coup avec
python-chess et associe à chaque article la FEN exacte de la position. Les pages HTML sont
mises en cache localement (datasets/wikichess/.cache) pour ne pas re-solliciter le site.
"""

import argparse
import html
import json
import logging
import re
import time
from datetime import date
from pathlib import Path

import chess
import httpx

from scripts.openings_catalog import OPENINGS

BASE_URL = "https://ficgs.com"
ROOT_PAGE = "wikichess_0.html"
DATASET_DIR = Path(__file__).resolve().parent.parent / "datasets" / "wikichess"
CACHE_DIR = DATASET_DIR / ".cache"

logger = logging.getLogger("scrape_wikichess")

MOVE_LINK_RE = re.compile(r'href="?(wikichess_\d+\.html)"?[^>]*>\s*([^<]{1,12}?)\s*</a>')
ARTICLE_RE = re.compile(
    r"Position after :.*?last edited by\s+(?P<author>.+?)\s+\(\d+\)\s+\[(?P<date>[^\]]+)\]\s*"
    r"(?P<body>.*?)\s*(?:={5,}|Contributors :|\[ECO )",
    re.S,
)
ECO_RE = re.compile(r'\[ECO "([^"]+)"\]')
OPENING_RE = re.compile(r'\[Opening "([^"]+)"\]')
CONTRIBUTORS_RE = re.compile(r"Contributors :\s*(.*?)\s*\[ECO", re.S)


class WikichessScraper:
    def __init__(self, delay: float = 1.0):
        self.delay = delay
        self.client = httpx.Client(
            base_url=BASE_URL,
            timeout=15,
            headers={"User-Agent": "ffe-chess-agent-poc/0.3 (educational project)"},
            follow_redirects=True,
        )
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def fetch(self, page: str) -> str:
        cached = CACHE_DIR / page
        if cached.exists():
            return cached.read_text(encoding="utf-8")
        time.sleep(self.delay)
        response = self.client.get(f"/{page}")
        response.raise_for_status()
        raw = response.content
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        cached.write_text(text, encoding="utf-8")
        return text

    def follow_line(self, san_line: str) -> tuple[str, chess.Board] | None:
        """Suit la ligne coup par coup ; renvoie (page, échiquier) ou None si un coup manque."""
        board = chess.Board()
        page = ROOT_PAGE
        for san in san_line.split():
            move = board.parse_san(san)  # lève une erreur si la ligne du catalogue est fausse
            links = {_clean_move(label): href for href, label in MOVE_LINK_RE.findall(self.fetch(page))}
            href = links.get(san)
            if href is None:
                logger.warning("Coup %s introuvable sur %s (ligne : %s)", san, page, san_line)
                return None
            board.push(move)
            page = href
        return page, board

    def scrape_article(self, page: str) -> dict | None:
        text = _html_to_text(self.fetch(page))
        match = ARTICLE_RE.search(text)
        if not match:
            return None
        body = match.group("body").strip()
        if len(body) < 60:  # page sans véritable article
            return None
        eco = ECO_RE.search(text)
        name = OPENING_RE.search(text)
        contributors = CONTRIBUTORS_RE.search(text)
        return {
            "text": body,
            "eco": eco.group(1) if eco else None,
            "wikichess_opening": name.group(1) if name else None,
            "last_edited_by": match.group("author").strip(),
            "last_edited_on": match.group("date").strip(),
            "contributors": contributors.group(1).strip() if contributors else None,
        }

    def run(self) -> list[dict]:
        articles: list[dict] = []
        seen_pages: set[str] = set()
        for opening in OPENINGS:
            for line, variation_fr in opening["lines"]:
                result = self.follow_line(line)
                if result is None:
                    continue
                page, board = result
                if page in seen_pages:
                    continue
                seen_pages.add(page)
                article = self.scrape_article(page)
                if article is None:
                    logger.info("Pas d'article pour %s (%s)", line, page)
                    continue
                articles.append(
                    {
                        "id": page.removesuffix(".html"),
                        "family": opening["family"],
                        "family_en": opening["family_en"],
                        "variation_fr": variation_fr,
                        "line_san": line,
                        "line_pgn": _to_pgn(line),
                        "fen": board.fen(),
                        "url": f"{BASE_URL}/{page}",
                        **article,
                    }
                )
                logger.info("OK  %-45s %s (%d car.)", _to_pgn(line), article["eco"], len(article["text"]))
        return articles


def _clean_move(label: str) -> str:
    """'e4 !' -> 'e4', 'f5 ?' -> 'f5'."""
    return label.replace("!", "").replace("?", "").strip()


def _html_to_text(raw_html: str) -> str:
    raw_html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html.unescape(text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text)


def _to_pgn(san_line: str) -> str:
    parts = []
    for i, san in enumerate(san_line.split()):
        parts.append(f"{i // 2 + 1}.{san}" if i % 2 == 0 else san)
    return " ".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delay", type=float, default=1.0, help="Pause entre deux requêtes (s)")
    parser.add_argument("--output", type=Path, default=DATASET_DIR / "openings.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    articles = WikichessScraper(delay=args.delay).run()
    payload = {
        "source": "Wikichess (FICGS) — https://ficgs.com/wikichess.html",
        "collected_on": date.today().isoformat(),
        "count": len(articles),
        "articles": articles,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("%d articles écrits dans %s", len(articles), args.output)


if __name__ == "__main__":
    main()
