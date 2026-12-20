import { Component, DestroyRef, ElementRef, afterNextRender, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { NgxChessBoardComponent, NgxChessBoardModule, PieceIconInput } from 'ngx-chess-board';

import { GameStore } from '../core/game.store';

/** ngx-chess-board code la promotion par un chiffre (« e7e8 » + 1 = dame). */
const PROMOTIONS = ['', 'q', 'r', 'b', 'n'];

export function toUci(libraryMove: string): string {
  return libraryMove.slice(0, 4) + (PROMOTIONS[+libraryMove[4]] ?? '');
}

export function toLibraryMove(uci: string): string {
  return uci[4] ? uci.slice(0, 4) + PROMOTIONS.indexOf(uci[4]) : uci;
}

const ICONS = Object.fromEntries(
  (['white', 'black'] as const).flatMap((color) =>
    Object.entries({ King: 'k', Queen: 'q', Rook: 'r', Bishop: 'b', Knight: 'n', Pawn: 'p' }).map(([name, letter]) => [
      `${color}${name}Url`, `pieces/Chess_${letter}${color === 'white' ? 'l' : 'd'}t45.svg`,
    ]),
  ),
) as unknown as PieceIconInput;

/**
 * Échiquier ngx-chess-board, synchronisé dans les deux sens avec GameStore.
 *
 * - Coup joué à la souris : validé par GameStore (chess.js) ; refusé, l'échiquier est remis en place.
 * - Partie modifiée ailleurs (suggestion, retour arrière…) : l'échiquier rejoue les coups. On n'utilise
 *   pas setFEN(), qui perd la prise en passant et le surlignage du dernier coup.
 */
@Component({
  selector: 'app-board',
  imports: [NgxChessBoardModule],
  template: `
    <ngx-chess-board
      [size]="size()"
      [pieceIcons]="icons"
      [dragDisabled]="!!game.result()"
      [lightTileColor]="'#EFE8D8'"
      [darkTileColor]="'#7E9C86'"
      [sourcePointColor]="'#E3C88E'"
      [destinationPointColor]="'#D3AC5C'"
      (moveChange)="onMove()"
    />
  `,
  styles: `
    :host { display: block; width: 100%; }
    ngx-chess-board { display: block !important; border-radius: 6px; overflow: hidden; box-shadow: 0 10px 30px rgb(19 32 28 / 18%); width: fit-content; }
  `,
})
export class Board {
  protected readonly game = inject(GameStore);
  protected readonly icons = ICONS;
  protected readonly size = signal(400);
  private readonly board = viewChild.required(NgxChessBoardComponent);

  /** Coups et orientation actuellement affichés par la librairie. */
  private shown: string[] = [];
  private flipped = false;
  private syncing = false;

  constructor() {
    const host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
    const destroyRef = inject(DestroyRef);
    afterNextRender(() => {
      const observer = new ResizeObserver(([entry]) => {
        // Multiple de 8 : des cases de taille entière
        this.size.set(Math.max(160, Math.floor(entry.contentRect.width / 8) * 8));
      });
      observer.observe(host);
      destroyRef.onDestroy(() => observer.disconnect());
    });
    effect(() => {
      const moves = this.game.moves();
      const flipped = this.game.playerColor() === 'black';
      this.board();
      untracked(() => this.sync(moves, flipped));
    });
  }

  protected onMove(): void {
    if (this.syncing) return;
    const uci = toUci(this.board().getMoveHistory().at(-1)!.move);
    this.shown = [...this.shown, uci];
    if (!this.game.play(uci)) this.redraw(this.game.moves(), this.flipped);
  }

  private sync(moves: string[], flipped: boolean): void {
    const sameStart = this.shown.every((m, i) => m === moves[i]);
    // Choix de promotion en attente : la librairie a déjà déplacé le pion, il faut tout replacer
    const promoting = this.board().modal?.opened;
    if (promoting || flipped !== this.flipped || !sameStart || moves.length > this.shown.length + 1) {
      this.redraw(moves, flipped);
    } else if (moves.length === this.shown.length + 1) {
      this.playOnBoard(moves.slice(-1)); // un seul coup de plus : la pièce glisse
      this.shown = moves;
    }
  }

  private redraw(moves: string[], flipped: boolean): void {
    const board = this.board();
    const modal = board.modal;
    if (modal?.opened) {
      modal.opened = false;
      modal.modal.nativeElement.style.display = 'none';
    }
    board.reset();
    this.playOnBoard(moves);
    if (flipped) board.reverse();
    this.shown = moves;
    this.flipped = flipped;
  }

  private playOnBoard(moves: string[]): void {
    this.syncing = true;
    try {
      for (const uci of moves) this.board().move(toLibraryMove(uci));
    } finally {
      this.syncing = false;
    }
  }
}
