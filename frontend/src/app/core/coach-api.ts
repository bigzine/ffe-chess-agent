import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, TimeoutError, catchError, shareReplay, tap, throwError, timeout } from 'rxjs';

import { ChatRequest, ChatResponse, MovesResponse, VideosResponse } from './models';

const API = '/api/v1';
const DATA_TIMEOUT = 20_000;
/** Le coach enchaîne plusieurs outils : 10 à 30 s sont normales. */
const CHAT_TIMEOUT = 120_000;

/** Erreur prête à afficher à l'élève. */
export class ApiError extends Error {}

/**
 * Accès à l'API du coach.
 *
 * Les coups (par position) et les vidéos (par ouverture) sont gardés en mémoire : revenir en arrière
 * sur l'échiquier ne déclenche aucune requête. Une requête abandonnée avant la réponse est annulée.
 */
@Injectable({ providedIn: 'root' })
export class CoachApi {
  private readonly http = inject(HttpClient);
  private readonly movesCache = new Map<string, Observable<MovesResponse>>();
  private readonly videosCache = new Map<string, Observable<VideosResponse>>();

  moves(fen: string): Observable<MovesResponse> {
    // Les espaces deviennent « _ », accepté par l'API ; les « / » font partie du chemin
    const url = `${API}/moves/${fen.replaceAll(' ', '_')}`;
    return this.cached(
      this.movesCache, fen,
      () => this.http.get<MovesResponse>(url, { params: { max_moves: 5, top_games: 3 } }),
      (r) => !r.warning, // Lichess en panne : on retentera au prochain passage
    );
  }

  hasMoves(fen: string): boolean {
    return this.movesCache.has(fen);
  }

  videos(opening: string): Observable<VideosResponse> {
    const url = `${API}/videos/${encodeURIComponent(opening)}`;
    return this.cached(this.videosCache, opening, () => this.http.get<VideosResponse>(url, { params: { limit: 6 } }));
  }

  chat(request: ChatRequest): Observable<ChatResponse> {
    return this.http.post<ChatResponse>(`${API}/agent/chat`, request)
      .pipe(timeout(CHAT_TIMEOUT), catchError((e) => throwError(() => toApiError(e))));
  }

  private cached<T>(
    cache: Map<string, Observable<T>>, key: string, request: () => Observable<T>, keep: (r: T) => boolean = () => true,
  ): Observable<T> {
    let result = cache.get(key);
    if (!result) {
      result = request().pipe(
        timeout(DATA_TIMEOUT),
        tap((r) => { if (!keep(r)) cache.delete(key); }),
        catchError((e) => {
          cache.delete(key);
          return throwError(() => toApiError(e));
        }),
        shareReplay({ bufferSize: 1, refCount: true }),
      );
      cache.set(key, result);
    }
    return result;
  }
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof TimeoutError) {
    return new ApiError("Le serveur met trop de temps à répondre. Réessaie dans un instant.");
  }
  if (error instanceof HttpErrorResponse) {
    // 502/504 sans corps JSON : le proxy ne joint pas l'API
    const detail = typeof error.error?.detail === 'string' ? error.error.detail : null;
    if (detail) return new ApiError(detail);
    if (error.status === 0 || error.status === 502 || error.status === 504) {
      return new ApiError("Impossible de joindre le serveur. Vérifie ta connexion et que l'API est démarrée.");
    }
    return new ApiError(`Le serveur a répondu par une erreur (${error.status}).`);
  }
  return new ApiError('Une erreur inattendue est survenue.');
}
