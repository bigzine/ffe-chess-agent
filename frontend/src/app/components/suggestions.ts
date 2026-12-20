import { DecimalPipe } from '@angular/common';
import { Component, computed, inject } from '@angular/core';

import { GameStore } from '../core/game.store';
import { Score } from '../core/models';
import { toFrench } from '../core/notation';
import { PositionStore } from '../core/position.store';

/** Coups conseillés : théorie des maîtres, ou Stockfish hors théorie. Un clic joue le coup. */
@Component({
  selector: 'app-suggestions',
  imports: [DecimalPipe],
  template: `
    @let advice = position.advice();
    <header>
      <h2>Coups conseillés</h2>
      @if (advice.status === 'ready') {
        <span class="origin">{{ advice.data.is_theory ? (advice.data.total_games | number: '1.0-0':'fr') + ' parties de maîtres' : 'Hors théorie · Stockfish' }}</span>
      }
    </header>

    @switch (advice.status) {
      @case ('loading') {
        <div class="skeletons" role="status" aria-label="Recherche des coups">
          <span></span><span></span><span></span>
        </div>
      }
      @case ('error') {
        <div class="notice" role="alert">
          <p>{{ advice.message }}</p>
          <button type="button" (click)="position.retry()">Réessayer</button>
        </div>
      }
      @case ('idle') {
        <p class="empty">{{ game.result() }}</p>
      }
      @case ('ready') {
        @if (advice.data.warning) { <p class="warning">{{ advice.data.warning }}</p> }
        @if (theory().length) {
          <ul>
            @for (move of theory(); track move.uci) {
              <li>
                <button type="button" (click)="game.play(move.uci)" [attr.aria-label]="'Jouer ' + move.san + ', ' + move.share + ' % des parties'">
                  <b>{{ move.san }}</b>
                  <span class="share">{{ move.share }} %</span>
                  <span class="bar" [title]="'Blancs ' + move.white + ' % · Nulles ' + move.draw + ' % · Noirs ' + move.black + ' %'">
                    <i class="white" [style.flex-grow]="move.white">{{ move.white >= 15 ? move.white + ' %' : '' }}</i>
                    <i class="draw" [style.flex-grow]="move.draw">{{ move.draw >= 15 ? move.draw + ' %' : '' }}</i>
                    <i class="black" [style.flex-grow]="move.black">{{ move.black >= 15 ? move.black + ' %' : '' }}</i>
                  </span>
                </button>
              </li>
            }
          </ul>
          <p class="legend">Résultats : <i class="white"></i> Blancs <i class="draw"></i> nulles <i class="black"></i> Noirs</p>
        } @else if (engine().length) {
          <ul>
            @for (move of engine(); track move.uci) {
              <li>
                <button type="button" class="engine" (click)="game.play(move.uci)">
                  <b>{{ move.san }}</b>
                  <span class="score">{{ move.score }}</span>
                  <span class="line">{{ move.line }}</span>
                </button>
              </li>
            }
          </ul>
          <p class="legend">Score en pions : + avantage blanc, − avantage noir.</p>
        } @else {
          <p class="empty">Aucun coup à proposer dans cette position.</p>
        }
      }
    }
  `,
  styles: `
    :host { display: block; min-height: 236px; }
    header { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 2px 12px; margin-bottom: 8px; }
    .origin, .legend { color: var(--soft); font-size: 14px; }
    ul { list-style: none; margin: 0; padding: 0; }
    li + li { border-top: 1px solid var(--line); }
    li button { width: 100%; min-height: 36px; display: grid; grid-template-columns: 72px 52px 1fr; align-items: center; gap: 8px; padding: 5px 8px; border: 0; background: none; text-align: left; border-radius: 6px; }
    li button:hover { background: var(--paper-2); }
    b { font-size: 17px; }
    .share, .score { font-variant-numeric: tabular-nums; color: var(--soft); }
    .score { color: var(--ink); font-weight: 600; }
    .line { color: var(--soft); font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .bar { display: flex; height: 20px; border-radius: 4px; overflow: hidden; border: 1px solid var(--ink); }
    .bar i { flex-basis: 0; display: grid; place-items: center; font: 600 12px/1 var(--body); overflow: hidden; }
    .white { background: #fcfaf5; color: var(--ink); }
    .draw { background: #b9c2bb; color: var(--ink); }
    .black { background: var(--ink); color: var(--paper); }
    .legend { margin: 8px 0 0; }
    .legend i { display: inline-block; width: 11px; height: 11px; border: 1px solid var(--ink); border-radius: 2px; margin: 0 2px 0 6px; }
    .empty { color: var(--soft); margin: 12px 0; }
    .warning { margin: 0 0 8px; font-size: 14px; color: var(--brass-ink); }
    .skeletons { display: grid; gap: 8px; }
    .skeletons span { height: 34px; border-radius: 6px; background: var(--paper-2); animation: pulse 1.2s ease-in-out infinite alternate; }
    @keyframes pulse { to { opacity: .45; } }
  `,
})
export class Suggestions {
  protected readonly game = inject(GameStore);
  protected readonly position = inject(PositionStore);

  protected readonly theory = computed(() => {
    const advice = this.position.advice();
    if (advice.status !== 'ready') return [];
    return advice.data.moves.map((m) => ({
      uci: m.uci,
      san: toFrench(m.san),
      share: formatShare(m.games / Math.max(advice.data.total_games, 1)),
      white: Math.round(m.white_pct),
      draw: Math.round(m.draw_pct),
      black: Math.round(m.black_pct),
    }));
  });

  protected readonly engine = computed(() => {
    const advice = this.position.advice();
    if (advice.status !== 'ready') return [];
    return (advice.data.engine?.top_moves ?? []).map((m) => ({
      uci: m.uci, san: toFrench(m.san), score: formatScore(m.score), line: m.line_fr,
    }));
  });
}

function formatShare(ratio: number): string {
  return ratio < 0.01 ? '< 1' : String(Math.round(100 * ratio));
}

function formatScore(score: Score): string {
  if (score.type === 'mate') return `Mat ${Math.abs(score.value)}`;
  const pawns = score.value / 100;
  return (pawns > 0 ? '+' : pawns < 0 ? '−' : '') + Math.abs(pawns).toFixed(2).replace('.', ',');
}
