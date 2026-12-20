import { Component, inject, signal } from '@angular/core';

import { Board } from './components/board';
import { ChatPanel } from './components/chat-panel';
import { MoveList } from './components/move-list';
import { Suggestions } from './components/suggestions';
import { VideoDialog } from './components/video-dialog';
import { VideoPanel } from './components/video-panel';
import { ChatStore } from './core/chat.store';
import { GameStore } from './core/game.store';
import { Side } from './core/models';
import { PositionStore } from './core/position.store';

@Component({
  selector: 'app-root',
  imports: [Board, ChatPanel, MoveList, Suggestions, VideoDialog, VideoPanel],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  host: { '(document:keydown)': 'onKey($event)' },
})
export class App {
  protected readonly game = inject(GameStore);
  protected readonly position = inject(PositionStore);
  protected readonly chat = inject(ChatStore);
  protected readonly tab = signal<'coach' | 'videos'>('coach');
  protected readonly sides: { value: Side; label: string }[] = [
    { value: 'white', label: 'Blancs' },
    { value: 'black', label: 'Noirs' },
  ];

  protected onKey(event: KeyboardEvent): void {
    const target = event.target as HTMLElement;
    if (event.ctrlKey || event.metaKey || event.altKey || target.closest?.('input, textarea, dialog')) return;
    if (event.key === 'ArrowLeft') this.game.undo();
    else if (event.key === 'ArrowRight') this.game.redo();
    else return;
    event.preventDefault();
  }
}
