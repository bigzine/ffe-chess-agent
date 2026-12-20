from typing import Literal

from pydantic import BaseModel, Field

VideoLang = Literal["fr", "en"]


class Video(BaseModel):
    id: str
    title: str
    channel: str
    url: str = Field(description="Lien de la vidéo sur YouTube")
    embed_url: str = Field(description="Adresse du lecteur intégré (iframe), pour regarder la vidéo dans l'interface")
    thumbnail_url: str | None = None
    published_at: str | None = None
    duration_seconds: int
    duration: str = Field(description="Durée lisible, ex. « 12:34 »")
    view_count: int = 0
    like_count: int | None = None
    language: str | None = None
    matches_variation: bool = Field(True, description="Faux si la vidéo traite l'ouverture mais pas la variante demandée")
    score: float = Field(description="Pertinence calculée (0 à 1)")


class VideosResponse(BaseModel):
    opening: str = Field(description="Ouverture reconnue")
    variation: str | None = None
    queries: list[str] = Field(description="Recherches envoyées à YouTube")
    count: int
    videos: list[Video]
    cached: bool = Field(False, description="Réponse servie par le cache : aucun quota YouTube consommé")
    youtube_search_url: str = Field(description="Recherche équivalente sur youtube.com, utile si la liste est vide")
    message: str | None = None
