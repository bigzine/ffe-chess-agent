"""Recherche de vidéos pédagogiques avec l'API YouTube Data v3.

Pour une ouverture :
1. `search.list` (quota : 100 appels par jour) trouve des candidats, en français d'abord, puis en
   anglais s'il n'y a pas assez de vidéos françaises pertinentes ;
2. `videos.list` (1 unité sur 10 000) donne durée, vues, statut et langue ;
3. les vidéos hors sujet ou de mauvaise qualité sont écartées, les autres classées.

Économie de quota : cache persistant, recherches sérialisées (deux élèves qui demandent la même
ouverture ne déclenchent qu'une recherche), et arrêt des appels jusqu'à minuit (heure du Pacifique)
quand le quota est épuisé ; on sert alors le cache, même périmé.
"""

import asyncio
import json
import logging
import math
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import httplib2
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import Settings
from app.schemas.video import Video, VideoLang, VideosResponse
from app.services.errors import (
    ExternalServiceError,
    YouTubeNotConfiguredError,
    YouTubeQuotaError,
    YouTubeTimeoutError,
    YouTubeUnavailableError,
)
from app.services.opening_names import OpeningQuery, parse_opening, words
from app.services.video_cache import VideoCache

logger = logging.getLogger(__name__)
# En DEBUG, ce logger écrit l'URL complète des requêtes, clé API comprise
logging.getLogger("googleapiclient.discovery").setLevel(logging.INFO)

_PACIFIC = ZoneInfo("America/Los_Angeles")
_REGION = "FR"
_CACHED_VIDEOS = 15
_QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded"}
_RATE_REASONS = {"rateLimitExceeded", "userRateLimitExceeded", "RATE_LIMIT_EXCEEDED"}
_CHESS_WORDS = ("chess", "echec")
_EXCLUDED = {"netflix", "trailer", "soundtrack", "shorts", "asmr", "teaser"}
_TEACHING = ("tutorial", "teach", "explain", "explanation", "learn", "guide", "beginner", "masterclass", "course", "lesson",
             "ideas", "plans", "apprendre", "apprenez", "cours", "expli", "comprendre", "debut", "lecon", "idees")
_FRENCH = {"echecs", "ouverture", "ouvertures", "defense", "partie", "apprendre", "les", "une", "pour", "avec", "dans"}


class YouTubeService:
    def __init__(self, settings: Settings, cache: VideoCache | None = None, client=None):
        self._settings = settings
        self._cache = cache or VideoCache()
        self._client = client
        # httplib2 n'est pas thread-safe : une requête à la fois
        self._lock = asyncio.Lock()
        self._blocked_until: datetime | None = None

    @property
    def configured(self) -> bool:
        return self._client is not None or bool(self._settings.youtube_api_key)

    async def search(self, opening: str, limit: int | None = None, lang: VideoLang = "fr") -> VideosResponse:
        """Vidéos pertinentes pour une ouverture. Lève ValueError si le nom est vide."""
        limit = limit or self._settings.youtube_default_limit
        query = parse_opening(opening)
        key = f"v2|{lang}|{query.cache_key}"

        entry = await self._cache.get(key)
        if entry and self._is_fresh(entry):
            return self._response(query, entry["queries"], entry["videos"], limit, lang, cached=True)

        async with self._lock:
            entry = await self._cache.get(key)  # remplie par une autre requête pendant l'attente ?
            if entry and self._is_fresh(entry):
                return self._response(query, entry["queries"], entry["videos"], limit, lang, cached=True)
            try:
                queries, videos = await self._find(query, lang)
            except ExternalServiceError:
                if entry and entry["videos"]:
                    logger.warning("YouTube indisponible : cache périmé utilisé pour « %s »", query.cache_key)
                    return self._response(query, entry["queries"], entry["videos"], limit, lang, cached=True)
                raise
            payload = [v.model_dump() for v in videos]
            await self._cache.set(key, queries, payload)
        return self._response(query, queries, payload, limit, lang, cached=False)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    # ------------------------------------------------------------------ Recherche

    async def _find(self, query: OpeningQuery, lang: VideoLang) -> tuple[list[str], list[Video]]:
        queries: list[str] = []
        found: dict[str, Video] = {}
        for search_lang in (["fr", "en"] if lang == "fr" else ["en"]):
            text = query.search_text(search_lang)
            queries.append(text)
            try:
                for video in await self._search_once(query, text, search_lang, lang):
                    found.setdefault(video.id, video)
            except ExternalServiceError:
                if not found:
                    raise
                logger.warning("Recherche complémentaire en anglais impossible, résultats français conservés")
            good = [v for v in found.values() if v.matches_variation]
            if len(good) >= self._settings.youtube_min_results:
                break
        ranked = sorted(found.values(), key=lambda v: v.score, reverse=True)
        return queries, _diversify(ranked)[:_CACHED_VIDEOS]

    async def _search_once(self, query: OpeningQuery, text: str, search_lang: str, lang: str) -> list[Video]:
        found = await self._execute(lambda yt: yt.search().list(
            part="snippet", q=text, type="video", maxResults=25, order="relevance",
            videoEmbeddable="true", safeSearch="strict", relevanceLanguage=search_lang, regionCode=_REGION,
            fields="items(id/videoId)",
        ))
        ids = [i["id"]["videoId"] for i in found.get("items", []) if i.get("id", {}).get("videoId")]
        if not ids:
            return []
        details = await self._execute(lambda yt: yt.videos().list(
            part="snippet,contentDetails,statistics,status", id=",".join(ids), maxResults=len(ids),
        ))
        videos = (self._to_video(item, query, lang) for item in details.get("items", []))
        return [v for v in videos if v is not None]

    async def _execute(self, make_request) -> dict:
        if not self.configured:
            raise YouTubeNotConfiguredError("YouTube non configuré : renseignez YOUTUBE_API_KEY dans .env.")
        now = datetime.now(UTC)
        if self._blocked_until and now < self._blocked_until:
            raise YouTubeQuotaError("Quota YouTube épuisé, réessayez plus tard.",
                                    retry_after=int((self._blocked_until - now).total_seconds()) + 1)

        def call() -> dict:
            if self._client is None:
                http = httplib2.Http(timeout=self._settings.youtube_timeout_seconds)
                self._client = build("youtube", "v3", developerKey=self._settings.youtube_api_key,
                                     http=http, cache_discovery=False)
            return make_request(self._client).execute()

        # `from None` et messages réécrits : l'exception d'origine contient l'URL, donc la clé API
        try:
            return await asyncio.to_thread(call)
        except HttpError as exc:
            raise self._translate(exc) from None
        except TimeoutError:
            raise YouTubeTimeoutError("YouTube n'a pas répondu à temps.") from None
        except (OSError, httplib2.HttpLib2Error) as exc:
            raise YouTubeUnavailableError(f"YouTube injoignable ({type(exc).__name__}).") from None

    def _translate(self, exc: HttpError) -> ExternalServiceError:
        status = int(exc.resp.status)
        try:
            error = json.loads(exc.content).get("error", {})
        except (ValueError, AttributeError):
            error = {}
        reasons = {e.get("reason") for e in [*error.get("errors", []), *error.get("details", [])]}
        logger.warning("YouTube HTTP %s : %s", status, sorted(r for r in reasons if r))

        if reasons & _QUOTA_REASONS or (status == 429 and "per day" in str(error.get("message", "")).lower()):
            self._blocked_until = _next_quota_reset()
        elif status == 429 or reasons & _RATE_REASONS:
            self._blocked_until = datetime.now(UTC) + timedelta(seconds=60)
        elif status in (400, 401, 403):
            return YouTubeNotConfiguredError(
                "Accès YouTube refusé : vérifiez YOUTUBE_API_KEY, ses restrictions et l'activation de "
                "« YouTube Data API v3 » dans Google Cloud."
            )
        else:
            return YouTubeUnavailableError(f"YouTube a répondu HTTP {status}.")
        wait = int((self._blocked_until - datetime.now(UTC)).total_seconds()) + 1
        return YouTubeQuotaError("Quota YouTube épuisé, réessayez plus tard.", retry_after=wait)

    # ------------------------------------------------------------------ Filtrage et classement

    def _to_video(self, item: dict, query: OpeningQuery, lang: str) -> Video | None:
        """Vidéo notée, ou None si elle est hors sujet ou de qualité insuffisante."""
        snippet, content = item.get("snippet", {}), item.get("contentDetails", {})
        status, stats = item.get("status", {}), item.get("statistics", {})
        title = snippet.get("title", "")
        title_words = words(title)

        if (not status.get("embeddable", True) or status.get("privacyStatus", "public") != "public"
                or snippet.get("liveBroadcastContent", "none") != "none"
                or content.get("contentRating", {}).get("ytRating") == "ytAgeRestricted"
                or _blocked_in_region(content.get("regionRestriction", {}))):
            return None
        seconds = parse_duration(content.get("duration", ""))
        views = int(stats.get("viewCount", 0))
        if not (self._settings.youtube_min_duration_seconds <= seconds <= self._settings.youtube_max_duration_seconds):
            return None
        if views < self._settings.youtube_min_views or _EXCLUDED & set(title_words):
            return None
        # Le titre doit parler de l'ouverture, et la vidéo d'échecs (pas de la série « The Queen's Gambit »)
        context = words(" ".join([title, snippet.get("channelTitle", ""), snippet.get("description", ""),
                                  *snippet.get("tags", [])]))
        if not query.matches_family(title_words) or not any(w.startswith(_CHESS_WORDS) for w in context):
            return None

        matches_variation = query.matches_variation(title_words)
        language = _language(snippet, title_words)
        score = (
            0.4 * (1.0 if matches_variation else 0.3)
            + 0.2 * (language == lang)
            + 0.2 * any(w.startswith(_TEACHING) for w in title_words)
            + 0.2 * min(math.log10(max(views, 1)) / 6, 1.0)
        )
        thumbs = snippet.get("thumbnails", {})
        thumb = next((thumbs[s]["url"] for s in ("high", "medium", "default") if s in thumbs), None)
        return Video(
            id=item["id"], title=title, channel=snippet.get("channelTitle", ""),
            url=f"https://www.youtube.com/watch?v={item['id']}",
            embed_url=f"https://www.youtube-nocookie.com/embed/{item['id']}",
            thumbnail_url=thumb, published_at=snippet.get("publishedAt"),
            duration_seconds=seconds, duration=_format_duration(seconds), view_count=views,
            like_count=int(stats["likeCount"]) if "likeCount" in stats else None,
            language=language, matches_variation=matches_variation, score=round(score, 3),
        )

    def _is_fresh(self, entry: dict) -> bool:
        # Une recherche vide est retentée plus tôt
        days = self._settings.youtube_cache_ttl_days if entry["videos"] else 1
        return datetime.now(UTC) - entry["fetched_at"] < timedelta(days=days)

    @staticmethod
    def _response(query: OpeningQuery, queries, videos, limit, lang, cached) -> VideosResponse:
        message = None
        if not videos:
            message = "Aucune vidéo pertinente trouvée pour cette ouverture."
        elif not any(v["matches_variation"] for v in videos):
            message = "Aucune vidéo sur cette variante précise : voici des vidéos sur l'ouverture en général."
        return VideosResponse(
            opening=query.family, variation=query.variation, queries=queries,
            count=len(videos[:limit]), videos=videos[:limit], cached=cached, message=message,
            youtube_search_url=f"https://www.youtube.com/results?search_query={quote_plus(query.search_text(lang))}",
        )


def parse_duration(value: str) -> int:
    """Durée ISO 8601 de YouTube (« PT1H2M3S ») en secondes."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value or "")
    if not m:
        return 0
    d, h, mn, s = (int(g or 0) for g in m.groups())
    return d * 86400 + h * 3600 + mn * 60 + s


def _format_duration(seconds: int) -> str:
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _blocked_in_region(restriction: dict) -> bool:
    return _REGION in restriction.get("blocked", []) or (
        "allowed" in restriction and _REGION not in restriction["allowed"])


def _language(snippet: dict, title_words: list[str]) -> str | None:
    declared = snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage")
    if declared:
        return declared.split("-")[0].lower()
    if "echecs" in title_words or len(_FRENCH & set(title_words)) >= 2:
        return "fr"
    return "en" if "chess" in title_words else None


def _diversify(videos: list[Video], per_channel: int = 2) -> list[Video]:
    """Au plus deux vidéos par chaîne."""
    seen: dict[str, int] = {}
    kept = []
    for v in videos:
        seen[v.channel] = seen.get(v.channel, 0) + 1
        if seen[v.channel] <= per_channel:
            kept.append(v)
    return kept


def _next_quota_reset() -> datetime:
    """Les quotas YouTube sont remis à zéro à minuit, heure du Pacifique."""
    tomorrow = datetime.now(_PACIFIC).date() + timedelta(days=1)
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=_PACIFIC).astimezone(UTC)
