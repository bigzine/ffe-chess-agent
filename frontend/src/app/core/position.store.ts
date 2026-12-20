import { Injectable, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { Observable, catchError, combineLatest, debounce, map, of, startWith, switchMap, timer } from 'rxjs';

import { CoachApi } from './coach-api';
import { GameStore } from './game.store';
import { Loadable, MovesResponse, Opening } from './models';

/** On attend la fin d'un enchaînement rapide de coups avant d'interroger l'API. */
export const MOVES_DEBOUNCE = 250;

/** Coups conseillés pour la position affichée ; se recharge à chaque changement de position. */
@Injectable({ providedIn: 'root' })
export class PositionStore {
  private readonly api = inject(CoachApi);
  private readonly game = inject(GameStore);
  private readonly attempt = signal(0);
  private readonly openings = signal<ReadonlyMap<string, Opening>>(new Map());

  private readonly state = signal<{ fen: string; value: Loadable<MovesResponse> } | null>(null);

  /** « loading » dès que la position change : jamais les conseils d'une autre position. */
  readonly advice = computed<Loadable<MovesResponse>>(() => {
    if (this.game.result()) return { status: 'idle' };
    const state = this.state();
    return state?.fen === this.game.fen() ? state.value : { status: 'loading' };
  });

  /** Lichess ne nomme pas toutes les positions : on garde alors le dernier nom rencontré. */
  readonly opening = computed<Opening | null>(() => {
    const names = this.openings();
    const fen = this.game.path().findLast((f) => names.has(f));
    return fen ? names.get(fen)! : null;
  });

  constructor() {
    combineLatest([toObservable(this.game.fen), toObservable(this.attempt)])
      .pipe(
        debounce(([fen]) => (this.api.hasMoves(fen) ? of(0) : timer(MOVES_DEBOUNCE))),
        switchMap(([fen]) => this.load(fen).pipe(map((value) => ({ fen, value })))),
        takeUntilDestroyed(),
      )
      .subscribe((state) => {
        this.state.set(state);
        if (state.value.status === 'ready' && state.value.data.opening) {
          this.openings.update((m) => new Map(m).set(state.fen, (state.value as { data: MovesResponse }).data.opening!));
        }
      });
  }

  retry(): void {
    this.state.set(null);
    this.attempt.update((n) => n + 1);
  }

  private load(fen: string): Observable<Loadable<MovesResponse>> {
    if (this.game.result()) return of({ status: 'idle' });
    return this.api.moves(fen).pipe(
      map((data): Loadable<MovesResponse> => ({ status: 'ready', data })),
      catchError((e: Error) => of<Loadable<MovesResponse>>({ status: 'error', message: e.message })),
      startWith<Loadable<MovesResponse>>({ status: 'loading' }),
    );
  }
}
