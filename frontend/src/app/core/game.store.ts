import { Injectable, computed, signal } from '@angular/core';
import { Chess } from 'chess.js';

import { Side } from './models';
import { toFrench } from './notation';

export interface PlayedMove {
  uci: string;
  sanFr: string;
}

/**
 * Partie en cours : seule source de vérité. L'échiquier, les suggestions et le coach s'y réfèrent.
 *
 * On mémorise les coups (et non la FEN) : l'agent reçoit ainsi tout l'historique de la partie.
 */
@Injectable({ providedIn: 'root' })
export class GameStore {
  /** Tous les coups, y compris ceux annulés (pour pouvoir les rejouer). */
  private readonly line = signal<string[]>([]);
  private readonly cursor = signal(0);

  /** Camp de l'élève : oriente l'échiquier et informe le coach. */
  readonly playerColor = signal<Side>('white');

  private readonly replay = computed(() => {
    const chess = new Chess();
    const fens = [chess.fen()];
    const played: PlayedMove[] = [];
    for (const uci of this.line()) {
      const move = chess.move(fromUci(uci));
      played.push({ uci, sanFr: toFrench(move.san) });
      fens.push(chess.fen());
    }
    return { fens, played };
  });

  readonly ply = this.cursor.asReadonly();
  readonly history = computed(() => this.replay().played);
  /** Coups menant à la position affichée. */
  readonly moves = computed(() => this.line().slice(0, this.cursor()));
  /** FEN des positions traversées, de la position initiale à la position affichée. */
  readonly path = computed(() => this.replay().fens.slice(0, this.cursor() + 1));
  readonly fen = computed(() => this.replay().fens[this.cursor()]);
  readonly turn = computed<Side>(() => (this.fen().split(' ')[1] === 'w' ? 'white' : 'black'));
  readonly canUndo = computed(() => this.cursor() > 0);
  readonly canRedo = computed(() => this.cursor() < this.line().length);
  readonly result = computed<string | null>(() => {
    const chess = new Chess(this.fen());
    if (chess.isCheckmate()) return `Échec et mat : les ${this.turn() === 'white' ? 'Noirs' : 'Blancs'} gagnent.`;
    if (chess.isStalemate()) return 'Pat : partie nulle.';
    if (chess.isInsufficientMaterial()) return 'Matériel insuffisant : partie nulle.';
    return null;
  });

  /** Joue un coup UCI dans la position affichée. Renvoie false s'il est illégal. */
  play(uci: string): boolean {
    try {
      new Chess(this.fen()).move(fromUci(uci));
    } catch {
      return false;
    }
    const at = this.cursor();
    // Rejouer le coup suivant déjà connu ne supprime pas la suite
    if (this.line()[at] !== uci) this.line.set([...this.moves(), uci]);
    this.cursor.set(at + 1);
    return true;
  }

  goTo(ply: number): void {
    this.cursor.set(Math.max(0, Math.min(ply, this.line().length)));
  }

  undo(): void {
    this.goTo(this.cursor() - 1);
  }

  redo(): void {
    this.goTo(this.cursor() + 1);
  }

  load(moves: string[]): void {
    const isPrefix = moves.every((m, i) => m === this.line()[i]);
    if (!isPrefix) this.line.set([...moves]);
    this.cursor.set(moves.length);
  }

  reset(): void {
    this.line.set([]);
    this.cursor.set(0);
  }
}

function fromUci(uci: string) {
  return { from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] };
}
