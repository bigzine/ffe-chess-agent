"""Exceptions métier, traduites en réponses HTTP dans app.main."""


class InvalidFenError(ValueError):
    """La chaîne fournie n'est pas une position FEN valide."""


class ExternalServiceError(Exception):
    """Erreur générique d'un service externe (Lichess, Stockfish)."""

    status_code = 502

    def __init__(self, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


class LichessTimeoutError(ExternalServiceError):
    status_code = 504


class LichessRateLimitError(ExternalServiceError):
    status_code = 503


class LichessUnavailableError(ExternalServiceError):
    status_code = 502


class EngineUnavailableError(ExternalServiceError):
    status_code = 503


class VectorStoreUnavailableError(ExternalServiceError):
    status_code = 503


class YouTubeNotConfiguredError(ExternalServiceError):
    status_code = 503


class YouTubeQuotaError(ExternalServiceError):
    status_code = 503


class YouTubeTimeoutError(ExternalServiceError):
    status_code = 504


class YouTubeUnavailableError(ExternalServiceError):
    status_code = 502
