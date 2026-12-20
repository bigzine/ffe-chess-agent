import { Injectable, signal } from '@angular/core';

import { Video } from './models';

/** Vidéo ouverte dans le lecteur (une seule à la fois). */
@Injectable({ providedIn: 'root' })
export class VideoPlayer {
  readonly current = signal<Video | null>(null);
}
