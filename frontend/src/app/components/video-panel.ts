import { DecimalPipe } from '@angular/common';
import { Component, computed, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { catchError, combineLatest, debounceTime, map, of, startWith, switchMap } from 'rxjs';

import { CoachApi } from '../core/coach-api';
import { Loadable, VideosResponse } from '../core/models';
import { PositionStore } from '../core/position.store';
import { VideoPlayer } from '../core/video-player';

export const VIDEOS_DEBOUNCE = 800;

/**
 * Vidéos sur l'ouverture en cours. YouTube limite l'API à 100 recherches par jour : on ne cherche que
 * si l'onglet est affiché et que l'ouverture ne change plus.
 */
@Component({
  selector: 'app-video-panel',
  imports: [DecimalPipe],
  template: `
    @let state = videos();
    @if (!position.opening()) {
      <p class="empty">Joue quelques coups : les vidéos s'affichent dès que l'ouverture est reconnue.</p>
    } @else {
      @switch (state.status) {
        @case ('loading') { <p class="empty" role="status">Recherche de vidéos sur « {{ position.opening()!.name }} »…</p> }
        @case ('error') {
          <div class="notice" role="alert"><p>{{ state.message }}</p><button type="button" (click)="retry()">Réessayer</button></div>
        }
        @case ('ready') {
          @if (state.data.message) { <p class="empty">{{ state.data.message }}</p> }
          <ul>
            @for (video of state.data.videos; track video.id) {
              <li>
                <button type="button" (click)="player.current.set(video)">
                  <span class="thumb">
                    @if (video.thumbnail_url) { <img [src]="video.thumbnail_url" alt="" loading="lazy" width="148" height="83" /> }
                    <span class="duration">{{ video.duration }}</span>
                  </span>
                  <span class="text">
                    <b>{{ video.title }}</b>
                    <small>{{ video.channel }} · {{ video.view_count | number: '1.0-0':'fr' }} vues{{ video.language === 'en' ? ' · en anglais' : '' }}</small>
                  </span>
                </button>
              </li>
            }
          </ul>
          <a [href]="state.data.youtube_search_url" target="_blank" rel="noopener noreferrer">Chercher plus de vidéos sur YouTube</a>
        }
      }
    }
  `,
  styles: `
    :host { display: block; flex: 1; min-height: 0; overflow-y: auto; padding: 16px 4px 16px 0; }
    .empty { color: var(--soft); margin: 0 0 12px; }
    ul { list-style: none; margin: 0 0 12px; padding: 0; display: grid; gap: 4px; }
    li button { display: grid; grid-template-columns: 148px 1fr; gap: 14px; width: 100%; text-align: left; border: 0; background: none; padding: 6px; border-radius: 8px; }
    li button:hover { background: var(--paper-2); }
    .thumb { position: relative; height: 83px; background: var(--ink); border-radius: 6px; overflow: hidden; }
    img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .duration { position: absolute; right: 4px; bottom: 4px; background: rgb(19 32 28 / 88%); color: #fff; font-size: 13px; padding: 1px 5px; border-radius: 3px; }
    b { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.35; font-weight: 600; }
    small { display: block; color: var(--soft); font-size: 14px; margin-top: 4px; }
    a { color: var(--brass-ink); }
    @media (max-width: 480px) { li button { grid-template-columns: 112px 1fr; } .thumb { height: 63px; } }
  `,
})
export class VideoPanel {
  readonly active = input(false);
  protected readonly position = inject(PositionStore);
  protected readonly player = inject(VideoPlayer);
  private readonly api = inject(CoachApi);
  private readonly attempt = signal(0);
  protected readonly videos = signal<Loadable<VideosResponse>>({ status: 'loading' });

  private readonly wanted = computed(() => (this.active() ? this.position.opening()?.name ?? null : null));

  constructor() {
    combineLatest([toObservable(this.wanted), toObservable(this.attempt)])
      .pipe(
        debounceTime(VIDEOS_DEBOUNCE),
        switchMap(([name]) => name === null ? of(null) : this.api.videos(name).pipe(
          map((data): Loadable<VideosResponse> => ({ status: 'ready', data })),
          catchError((e: Error) => of<Loadable<VideosResponse>>({ status: 'error', message: e.message })),
          startWith<Loadable<VideosResponse>>({ status: 'loading' }),
        )),
        takeUntilDestroyed(),
      )
      .subscribe((state) => { if (state) this.videos.set(state); });
  }

  protected retry(): void {
    this.videos.set({ status: 'loading' });
    this.attempt.update((n) => n + 1);
  }
}
