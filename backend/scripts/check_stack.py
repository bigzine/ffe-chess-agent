"""Vérifie de bout en bout que tous les services communiquent, comme le ferait le navigateur.

Les requêtes partent du conteneur backend, passent par nginx (frontend), puis par l'API, qui
interroge Lichess, Stockfish, Milvus, YouTube, Claude et MongoDB.

    docker compose exec backend python -m scripts.check_stack
    docker compose exec backend python -m scripts.check_stack --sans-coach   # sans appel à Claude (payant, < 0,01 $)

Code de sortie 1 si une vérification échoue.
"""

import argparse
import sys
import time
from collections.abc import Callable

import httpx

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR_w_KQkq_-_0_1"
ITALIAN = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4"]


class Checks:
    def __init__(self, client: httpx.Client):
        self.client = client
        self.failures = 0

    def run(self, name: str, check: Callable[[], str]) -> None:
        start = time.perf_counter()
        try:
            detail, ok = check(), True
        except httpx.HTTPStatusError as exc:
            detail, ok = f"HTTP {exc.response.status_code} {exc.response.text[:200]}", False
        except (httpx.HTTPError, AssertionError, KeyError, ValueError) as exc:
            detail, ok = f"{type(exc).__name__} {exc}", False
        self.failures += not ok
        print(f"{'OK   ' if ok else 'ÉCHEC'} {name:<28} {time.perf_counter() - start:5.1f} s  {detail}", flush=True)

    def get(self, path: str, **params) -> dict:
        response = self.client.get(f"/api/v1{path}", params=params)
        response.raise_for_status()
        return response.json()

    # ------------------------------------------------------------------ Vérifications

    def interface(self) -> str:
        response = self.client.get("/")
        response.raise_for_status()
        assert "<app-root>" in response.text, "page Angular absente"
        return "page servie par nginx"

    def api(self) -> str:
        return f"version {self.get('/healthcheck')['version']}"

    def lichess(self) -> str:
        data = self.get(f"/moves/{START}")
        assert data["source"] == "lichess", data.get("warning", "réponse sans théorie")
        return f"{len(data['moves'])} coups théoriques"

    def stockfish(self) -> str:
        data = self.get(f"/evaluate/{START}", depth=12)
        return f"meilleur coup {data['top_moves'][0]['san']} ({data['score']['label']})"

    def milvus(self) -> str:
        results = self.get("/vector-search", q="défense sicilienne", top_k=3)["results"]
        assert results, "aucun passage trouvé"
        return f"{results[0]['opening']} (score {results[0]['score']:.2f})"

    def youtube(self) -> str:
        videos = self.get("/videos/Italian Game", limit=3)["videos"]
        assert videos, "aucune vidéo"
        return videos[0]["title"][:60]

    def coach(self) -> str:
        response = self.client.post("/api/v1/agent/chat", json={"moves": ITALIAN, "player_color": "white"})
        response.raise_for_status()
        data = response.json()
        assert data.get("reply"), " ; ".join(data["warnings"]) or "pas de réponse du coach"
        assert not data["warnings"], " ; ".join(data["warnings"])
        self.session_id = data["session_id"]
        return f"{len(data['reply'])} caractères, {len(data['sources'])} sources, {len(data['videos'])} vidéos"

    def mongodb(self) -> str:
        session = self.get(f"/agent/sessions/{self.session_id}")
        assert session["turns"] == 1, "échange non enregistré"
        return f"session {self.session_id[:8]}… relue"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://frontend:8080", help="Adresse de l'interface")
    parser.add_argument("--sans-coach", action="store_true", help="N'appelle pas Claude ni l'historique MongoDB")
    args = parser.parse_args()

    with httpx.Client(base_url=args.url, timeout=120) as client:
        checks = Checks(client)
        checks.run("Interface (nginx)", checks.interface)
        checks.run("API (FastAPI)", checks.api)
        checks.run("Théorie (Lichess)", checks.lichess)
        checks.run("Moteur (Stockfish)", checks.stockfish)
        checks.run("Recherche (Milvus)", checks.milvus)
        checks.run("Vidéos (YouTube)", checks.youtube)
        if not args.sans_coach:
            checks.run("Coach (LangGraph + Claude)", checks.coach)
            if hasattr(checks, "session_id"):
                checks.run("Historique (MongoDB)", checks.mongodb)

    print("\nTous les services répondent." if not checks.failures else f"\n{checks.failures} vérification(s) en échec.")
    return 1 if checks.failures else 0


if __name__ == "__main__":
    sys.exit(main())
