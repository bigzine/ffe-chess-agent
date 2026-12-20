from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.schemas.video import VideoLang, VideosResponse

router = APIRouter(tags=["videos"])


@router.get("/videos/{opening}", response_model=VideosResponse)
async def videos(
    request: Request,
    opening: str = Path(..., min_length=2, max_length=150,
                        description="Ouverture en anglais ou en français, ex. « Sicilian Defense: Najdorf Variation »"),
    limit: int | None = Query(None, ge=1, le=15, description="Nombre de vidéos renvoyées"),
    lang: VideoLang = Query("fr", description="Langue préférée ; en « fr », complété par des vidéos en anglais si besoin"),
) -> VideosResponse:
    """Vidéos YouTube pédagogiques pour une ouverture, filtrées et classées, avec lien et lecteur intégrable."""
    try:
        return await request.app.state.youtube.search(opening, limit=limit, lang=lang)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
