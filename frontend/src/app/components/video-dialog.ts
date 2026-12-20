import { Component, ElementRef, computed, effect, inject, viewChild } from '@angular/core';
import { DomSanitizer } from '@angular/platform-browser';

import { VideoPlayer } from '../core/video-player';

/** Lecteur YouTube intégré (domaine sans cookies), dans une fenêtre modale native. */
@Component({
  selector: 'app-video-dialog',
  template: `
    <dialog #dialog (close)="player.current.set(null)" (click)="onBackdrop($event)" aria-labelledby="video-title">
      @if (player.current(); as video) {
        <div class="frame">
          @if (embed(); as src) {
            <iframe [src]="src" [title]="video.title" allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
                    allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>
          }
        </div>
        <footer>
          <div>
            <h2 id="video-title">{{ video.title }}</h2>
            <a [href]="video.url" target="_blank" rel="noopener noreferrer">Ouvrir sur YouTube</a>
          </div>
          <button type="button" (click)="dialog.close()">Fermer</button>
        </footer>
      }
    </dialog>
  `,
  styles: `
    dialog { width: min(960px, calc(100vw - 32px)); padding: 0; border: 0; border-radius: 12px; overflow: hidden; background: var(--card); color: var(--ink); }
    dialog::backdrop { background: rgb(19 32 28 / 70%); }
    .frame { aspect-ratio: 16 / 9; background: #000; }
    iframe { width: 100%; height: 100%; border: 0; display: block; }
    footer { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 14px 18px; }
    h2 { font-size: 17px; margin: 0 0 4px; }
    a { color: var(--brass-ink); }
    button { height: 40px; padding: 0 16px; border: 1px solid var(--line); border-radius: 8px; background: var(--card); font-weight: 600; }
  `,
})
export class VideoDialog {
  protected readonly player = inject(VideoPlayer);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  /** L'adresse est reconstruite depuis l'identifiant, vérifié, avant d'être déclarée sûre. */
  protected readonly embed = computed(() => {
    const id = this.player.current()?.id ?? '';
    return /^[\w-]{11}$/.test(id)
      ? this.sanitizer.bypassSecurityTrustResourceUrl(`https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&hl=fr`)
      : null;
  });

  constructor() {
    effect(() => {
      const element = this.dialog().nativeElement;
      if (this.player.current() && !element.open) element.showModal();
    });
  }

  protected onBackdrop(event: MouseEvent): void {
    const element = this.dialog().nativeElement;
    if (event.target === element) element.close();
  }
}
