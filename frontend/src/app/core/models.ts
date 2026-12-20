/** Types des réponses de l'API (voir backend/app/schemas). */

export type Side = 'white' | 'black';

export interface Opening {
  eco: string;
  name: string;
}

export interface TheoryMove {
  uci: string;
  san: string;
  games: number;
  white_pct: number;
  draw_pct: number;
  black_pct: number;
  opening?: Opening;
}

export interface ReferenceGame {
  id: string;
  url: string;
  white: string;
  black: string;
  year?: number;
  winner?: Side;
}

export interface Score {
  type: 'cp' | 'mate';
  value: number;
  label: string;
}

export interface EngineMove {
  uci: string;
  san: string;
  score: Score;
  line_fr: string;
}

export interface Evaluation {
  depth: number;
  score?: Score | null;
  top_moves: EngineMove[];
  game_over?: string | null;
}

export interface MovesResponse {
  fen: string;
  is_theory: boolean;
  source: 'lichess' | 'stockfish';
  opening?: Opening;
  total_games: number;
  moves: TheoryMove[];
  top_games: ReferenceGame[];
  engine?: Evaluation;
  warning?: string;
}

export interface Video {
  id: string;
  title: string;
  channel: string;
  url: string;
  thumbnail_url?: string | null;
  duration: string;
  view_count: number;
  language?: string | null;
}

export interface VideosResponse {
  opening: string;
  variation?: string | null;
  videos: Video[];
  youtube_search_url: string;
  message?: string | null;
}

export interface ChatRequest {
  session_id?: string;
  /** Coups joués en UCI ; `fen` est envoyée seulement depuis la position initiale. */
  moves?: string[];
  fen?: string;
  message?: string;
  player_color: Side;
}

export interface Source {
  title: string;
  eco: string;
  url: string;
}

export interface ChatResponse {
  session_id: string;
  reply?: string;
  sources: Source[];
  videos: Video[];
  warnings: string[];
}

/** État d'une donnée chargée depuis l'API. */
export type Loadable<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'ready'; data: T }
  | { status: 'error'; message: string };
