import { Component, computed, inject } from '@angular/core';

import { GameStore } from '../core/game.store';

/** Coups joués et navigation dans la partie. */
@Component({
  selector: 'app-move-list',
  template: `
    <div class="controls">
      <button type="button" class="icon" (click)="game.goTo(0)" [disabled]="!game.canUndo()" aria-label="Début de la partie" title="Début">
        <svg viewBox="0 0 24 24"><path d="M6 5v14M18 5l-9 7 9 7z" /></svg>
      </button>
      <button type="button" class="icon" (click)="game.undo()" [disabled]="!game.canUndo()" aria-label="Coup précédent" title="Coup précédent (←)">
        <svg viewBox="0 0 24 24"><path d="M16 5l-9 7 9 7z" /></svg>
      </button>
      <button type="button" class="icon" (click)="game.redo()" [disabled]="!game.canRedo()" aria-label="Coup suivant" title="Coup suivant (→)">
        <svg viewBox="0 0 24 24"><path d="M8 5l9 7-9 7z" /></svg>
      </button>
      <button type="button" class="text" (click)="game.reset()" [disabled]="!game.history().length">Nouvelle partie</button>
    </div>
    @if (rows().length) {
      <ol class="moves" aria-label="Coups joués">
        @for (row of rows(); track row.number) {
          <li>
            <span class="number">{{ row.number }}.</span>
            @for (move of row.moves; track move.ply) {
              <button type="button" class="move" [class.current]="move.ply === game.ply()"
                      [attr.aria-current]="move.ply === game.ply() ? 'step' : null" (click)="game.goTo(move.ply)">{{ move.san }}</button>
            }
          </li>
        }
      </ol>
    } @else {
      <p class="hint">Joue un coup sur l'échiquier, ou choisis un coup conseillé.</p>
    }
  `,
  styles: `
    :host { display: block; }
    .controls { display: flex; gap: 6px; align-items: center; }
    .icon { width: 40px; height: 40px; display: grid; place-items: center; border: 1px solid var(--line); border-radius: 8px; background: var(--card); }
    .icon svg { width: 20px; fill: var(--ink); stroke: var(--ink); stroke-width: 2; stroke-linejoin: round; }
    .text { margin-left: auto; height: 40px; padding: 0 14px; border: 1px solid var(--line); border-radius: 8px; background: var(--card); font-weight: 600; }
    button:hover:not(:disabled) { border-color: var(--brass); }
    button:disabled { opacity: .4; cursor: default; }
    .moves { list-style: none; margin: 10px 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 2px 10px; max-height: 92px; overflow-y: auto; }
    .moves li { display: flex; align-items: center; }
    .number { color: var(--soft); font-size: 14px; margin-right: 3px; }
    .move { border: 0; background: none; padding: 4px 6px; border-radius: 5px; font-weight: 600; }
    .move:hover { background: var(--paper-2); }
    .move.current { background: var(--ink); color: var(--paper); }
    .hint { margin: 12px 0 0; color: var(--soft); }
  `,
})
export class MoveList {
  protected readonly game = inject(GameStore);
  protected readonly rows = computed(() => {
    const rows: { number: number; moves: { ply: number; san: string }[] }[] = [];
    this.game.history().forEach((move, i) => {
      if (i % 2 === 0) rows.push({ number: i / 2 + 1, moves: [] });
      rows.at(-1)!.moves.push({ ply: i + 1, san: move.sanFr });
    });
    return rows;
  });
}
