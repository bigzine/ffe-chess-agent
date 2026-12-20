"""Recherche de vidéos : vrai client google-api-python-client, transport HTTP simulé."""

import json
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httplib2
import pytest
from googleapiclient.discovery import build
from pymongo.errors import ServerSelectionTimeoutError

from app.core.config import Settings
from app.services.errors import YouTubeNotConfiguredError, YouTubeQuotaError, YouTubeTimeoutError
from app.services.opening_names import parse_opening, with_english_name
from app.services.video_cache import VideoCache
from app.services.youtube import YouTubeService, _next_quota_reset, parse_duration

KEY = "cle-de-test"


def item(vid, title, channel=None, views=50_000, duration="PT12M30S", lang="fr", **over):
    data = {
        "id": vid,
        "snippet": {"title": title, "channelTitle": channel or f"Chaine {vid}", "description": "Cours d'échecs",
                    "publishedAt": "2024-01-01T00:00:00Z", "liveBroadcastContent": "none", "defaultAudioLanguage": lang,
                    "thumbnails": {"high": {"url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"}}},
        "contentDetails": {"duration": duration}, "statistics": {"viewCount": str(views), "likeCount": "10"},
        "status": {"embeddable": True, "privacyStatus": "public"},
    }
    for part, values in over.items():
        data[part] = {**data[part], **values}
    return data


class FakeHttp:
    """Transport httplib2 : `results` associe une langue de recherche à ses vidéos."""

    def __init__(self, results=None, status=200, error=None, exc=None):
        self.results, self.status, self.error, self.exc = results or {}, status, error, exc
        self.searches, self.catalog = [], {v["id"]: v for vs in (results or {}).values() for v in vs}

    def request(self, uri, method="GET", body=None, headers=None, **kwargs):
        url = urlparse(uri)
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path.endswith("/search"):
            self.searches.append(params)
        if self.exc:
            raise self.exc
        if self.status != 200:
            return httplib2.Response({"status": self.status}), json.dumps({"error": self.error}).encode()
        if url.path.endswith("/search"):
            items = [{"id": {"videoId": v["id"]}} for v in self.results.get(params["relevanceLanguage"], [])]
        else:
            items = [self.catalog[i] for i in params["id"].split(",")]
        return httplib2.Response({"status": 200}), json.dumps({"items": items}).encode()

    def close(self):
        pass


def service(http, cache=None, **settings):
    client = build("youtube", "v3", developerKey=KEY, http=http, static_discovery=True)
    return YouTubeService(Settings(youtube_api_key=KEY, **settings), cache, client=client)


THREE_FR = [item(f"fr{i}", f"La défense sicilienne expliquée {i}") for i in range(3)]


# ---------------------------------------------------------------------- Noms d'ouvertures


@pytest.mark.parametrize("name, family, variation", [
    ("Sicilian Defense: Najdorf Variation, English Attack", "Sicilian Defense", "Najdorf Variation"),
    ("Sicilian_Defense", "Sicilian Defense", None),
    ("défense sicilienne Najdorf", "Sicilian Defense", "Najdorf"),
    ("Gambit dame refusé", "Queen's Gambit Declined", None),
    ("Ruy Lopez: Berlin Defense", "Ruy Lopez", "Berlin Defense"),
    ("Caro-Kann", "Caro-Kann Defense", None),
    ("Système de Londres", "London System", None),
    ("Elephant Gambit", "Elephant Gambit", None),
])
def test_opening_names(name, family, variation):
    parsed = parse_opening(name)
    assert (parsed.family, parsed.variation) == (family, variation)


def test_queries_combine_name_and_keywords():
    q = parse_opening("French Defense: Exchange Variation")
    assert q.search_text("en") == "French Defense Exchange Variation chess opening tutorial explanation"
    assert q.search_text("fr") == "défense française échange échecs ouverture explication cours"


def test_plural_variations_word_is_ignored():
    assert parse_opening("Sicilian Defense: Modern Variations").variation_keys == (("modern",), ("moderne",))


def test_hyphenated_variation_matches_either_name():
    q = parse_opening("Italian Game: Blackburne-Kostić Gambit")
    assert q.matches_variation(["blackburne", "shilling", "trap"])
    assert not q.matches_variation(["evans", "gambit"])


def test_parse_duration():
    assert parse_duration("PT1H2M3S") == 3723
    assert parse_duration("PT45S") == 45
    assert parse_duration("P0D") == 0 == parse_duration("")


# ---------------------------------------------------------------------- Filtres et classement


async def test_returns_links_and_metadata():
    http = FakeHttp({"fr": THREE_FR})
    result = await service(http).search("Sicilian Defense", limit=2)
    assert result.count == 2 and not result.cached and result.message is None
    v = result.videos[0]
    assert v.url == f"https://www.youtube.com/watch?v={v.id}"
    assert v.embed_url == f"https://www.youtube-nocookie.com/embed/{v.id}"
    assert (v.duration, v.view_count, v.like_count) == ("12:30", 50_000, 10)
    [search] = http.searches  # assez de vidéos françaises : pas de 2e recherche
    assert search["safeSearch"] == "strict" and search["videoEmbeddable"] == "true"


@pytest.mark.parametrize("bad", [
    item("x", "Défense française : cours"),
    item("x", "Sicilienne en 40 secondes", duration="PT40S"),
    item("x", "Sicilienne marathon", duration="PT4H"),
    item("x", "Sicilienne", views=12),
    item("x", "Sicilienne en direct", snippet={"liveBroadcastContent": "live"}),
    item("x", "Sicilienne", status={"embeddable": False}),
    item("x", "Sicilienne", contentDetails={"regionRestriction": {"blocked": ["FR"]}}),
    item("x", "Sicilienne", contentDetails={"contentRating": {"ytRating": "ytAgeRestricted"}}),
    item("x", "Recette sicilienne", snippet={"description": "Cuisine"}),
])
async def test_bad_videos_are_filtered(bad):
    result = await service(FakeHttp({"fr": [bad]})).search("Sicilian Defense")
    assert result.videos == []


async def test_netflix_series_is_filtered():
    series = item("x", "The Queen's Gambit | Official Trailer | Netflix", snippet={"description": "chess drama"})
    assert (await service(FakeHttp({"en": [series]})).search("Queen's Gambit", lang="en")).videos == []


async def test_english_search_completes_missing_french_videos():
    http = FakeHttp({"fr": THREE_FR[:1], "en": [item("en1", "Sicilian Defense explained", lang="en")]})
    result = await service(http).search("Sicilian Defense")
    assert [v.id for v in result.videos] == ["fr0", "en1"]
    assert [s["relevanceLanguage"] for s in http.searches] == ["fr", "en"]


async def test_variation_videos_come_first_and_missing_variation_is_reported():
    najdorf = item("naj", "Sicilienne Najdorf", views=2000)
    result = await service(FakeHttp({"fr": [*THREE_FR, najdorf]})).search("Sicilian Defense: Najdorf Variation")
    assert result.videos[0].id == "naj" and not result.videos[1].matches_variation

    result = await service(FakeHttp({"fr": THREE_FR})).search("Sicilian Defense: Najdorf Variation")
    assert result.count == 3 and "variante" in result.message


async def test_at_most_two_videos_per_channel():
    same = [item(f"s{i}", f"Sicilienne {i}", channel="Unique") for i in range(5)]
    assert (await service(FakeHttp({"fr": same})).search("Sicilian Defense")).count == 2


async def test_no_video_found():
    result = await service(FakeHttp()).search("Sicilian Defense")
    assert result.videos == [] and "Aucune vidéo" in result.message
    assert result.youtube_search_url.startswith("https://www.youtube.com/results?search_query=")


# ---------------------------------------------------------------------- Cache, quota, erreurs


async def test_cache_avoids_second_search_even_under_another_spelling():
    http = FakeHttp({"fr": THREE_FR})
    yt = service(http)
    await yt.search("Sicilian Defense")
    assert (await yt.search("défense sicilienne")).cached
    assert len(http.searches) == 1


async def test_quota_error_blocks_calls_until_reset_and_serves_stale_cache():
    cache = VideoCache()
    await service(FakeHttp({"fr": THREE_FR}), cache).search("Sicilian Defense")
    for entry in cache._memory.values():
        entry["fetched_at"] = datetime.now(UTC) - timedelta(days=10)  # périmée mais < 30 jours

    http = FakeHttp(status=403, error={"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]})
    yt = service(http, cache)
    stale = await yt.search("Sicilian Defense")
    assert stale.count == 3 and stale.cached
    with pytest.raises(YouTubeQuotaError) as err:
        await yt.search("French Defense")
    assert 0 < err.value.retry_after <= 25 * 3600
    assert len(http.searches) == 1  # plus aucun appel une fois le quota épuisé


def test_quota_resets_at_midnight_pacific():
    reset = _next_quota_reset()
    assert reset > datetime.now(UTC)
    assert reset.hour in (7, 8) and reset.minute == 0


@pytest.mark.parametrize("http, expected", [
    (FakeHttp(exc=TimeoutError()), YouTubeTimeoutError),
    (FakeHttp(status=400, error={"code": 400, "message": "API key not valid", "errors": [{"reason": "badRequest"}]}),
     YouTubeNotConfiguredError),
])
async def test_errors_are_translated_without_leaking_the_key(http, expected, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(expected) as err:
        await service(http).search("Sicilian Defense")
    assert KEY not in str(err.value) and KEY not in caplog.text


async def test_mongo_failure_does_not_break_search():
    class Down:
        async def find_one(self, *_, **__):
            raise ServerSelectionTimeoutError("down")

        create_index = replace_one = find_one

    result = await service(FakeHttp({"fr": THREE_FR}), VideoCache(Down())).search("Sicilian Defense")
    assert result.count == 3


# ---------------------------------------------------------------------- Endpoint


def test_endpoint(client):
    client.app.state.youtube = service(FakeHttp({"fr": THREE_FR}))
    r = client.get("/api/v1/videos/Sicilian%20Defense", params={"limit": 1})
    assert r.status_code == 200
    assert r.json()["count"] == 1 and r.json()["videos"][0]["url"].startswith("https://www.youtube.com/watch?v=")
    assert client.get("/api/v1/videos/%3A%3A%3A").status_code == 422


def test_endpoint_without_key_and_quota(client):
    client.app.state.youtube = YouTubeService(Settings(youtube_api_key=None))
    r = client.get("/api/v1/videos/Sicilian%20Defense")
    assert r.status_code == 503 and "YOUTUBE_API_KEY" in r.json()["detail"]

    error = {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}
    client.app.state.youtube = service(FakeHttp(status=403, error=error))
    r = client.get("/api/v1/videos/Sicilian%20Defense")
    assert r.status_code == 503 and int(r.headers["Retry-After"]) > 0


@pytest.mark.parametrize(("question", "expected"), [
    ("gambit dame refusé idées", "Queen's Gambit : gambit dame refusé idées"),
    ("plans dans la sicilienne", "Sicilian Defense : plans dans la sicilienne"),
    # Nom anglais déjà présent (requêtes du coach), aucune ouverture, ou mots trop courants : inchangé
    ("Sicilian Defense (B27) quels coups ?", "Sicilian Defense (B27) quels coups ?"),
    ("comment contrôler le centre ?", "comment contrôler le centre ?"),
    ("que fait le roi avec son pion ?", "que fait le roi avec son pion ?"),
])
def test_search_query_gets_the_english_name(question, expected):
    assert with_english_name(question) == expected
