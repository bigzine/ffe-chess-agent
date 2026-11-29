from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    score: float = Field(description="Similarité cosinus (0 à 1)")
    opening: str
    family: str = Field(description="Famille d'ouverture (en français)")
    family_en: str
    variation: str = Field("", description="Nom français de la variante")
    eco: str
    line_pgn: str = Field(description="Suite de coups menant à la position décrite")
    fen: str = Field(description="FEN de la position décrite par l'article")
    text: str
    url: str
    source: str
    chunk_id: str


class VectorSearchResponse(BaseModel):
    query: str
    model: str
    collection: str
    filters: dict[str, str] = Field(default_factory=dict)
    filters_relaxed: bool = Field(False, description="True si aucun résultat avec filtres : relancé sans")
    results: list[SearchResult]
    context: str = Field(description="Passages numérotés, prêts à être injectés dans le prompt d'un LLM")
