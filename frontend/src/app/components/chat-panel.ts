import { Component, ElementRef, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { ChatMessage, ChatStore } from '../core/chat.store';
import { GameStore } from '../core/game.store';
import { VideoPlayer } from '../core/video-player';
import { RichText } from './rich-text';

const IDEAS = ['Quel est le plan des deux camps ?', 'Quels pièges dois-je connaître ?', 'Quelle erreur éviter ici ?'];

@Component({
  selector: 'app-chat-panel',
  imports: [FormsModule, RichText],
  template: `
    <div class="messages" #scroller aria-live="polite">
      @if (chat.isEmpty()) {
        <div class="welcome">
          <p>Place une position sur l'échiquier, puis demande-moi de te l'expliquer.</p>
          <div class="ideas">
            @for (idea of ideas; track idea) {
              <button type="button" (click)="chat.ask(idea)">{{ idea }}</button>
            }
          </div>
        </div>
      }
      @for (message of chat.messages(); track message.id) {
        <article [class]="message.role" [attr.data-id]="message.id" [attr.role]="message.role === 'error' ? 'alert' : null">
          @if (message.role !== 'error') {
            <div class="meta">
              <span>{{ message.role === 'coach' ? 'Coach' : 'Toi' }}</span>
              @if (isCurrent(message)) {
                <span class="label">{{ message.positionLabel }}</span>
              } @else {
                <button type="button" class="label link" (click)="game.load(message.moves)" title="Revenir à cette position">{{ message.positionLabel }} ↩</button>
              }
            </div>
          }
          @if (message.role === 'coach') { <app-rich-text [text]="message.text" /> } @else { <p>{{ message.text }}</p> }

          @for (warning of message.warnings; track warning) { <p class="warning">{{ warning }}</p> }

          @if (message.videos.length) {
            <div class="extra">
              <h3>Vidéos</h3>
              @for (video of message.videos; track video.id) {
                <button type="button" class="video" (click)="player.current.set(video)">
                  <span class="play" aria-hidden="true">▶</span>
                  <span>{{ video.title }} <small>{{ video.channel }} · {{ video.duration }}</small></span>
                </button>
              }
            </div>
          }
          @if (message.sources.length) {
            <div class="extra">
              <h3>Sources Wikichess</h3>
              @for (source of message.sources; track source.url) {
                <a [href]="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }} ({{ source.eco }})</a>
              }
            </div>
          }
          @if (message.role === 'error' && $last && !chat.pending()) {
            <button type="button" class="retry" (click)="chat.retry()">Reposer la question</button>
          }
        </article>
      }
      @if (chat.pending()) {
        <div class="thinking" role="status">
          <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
          Le coach étudie la position, compte 10 à 20 secondes.
          <button type="button" (click)="chat.cancel()">Annuler</button>
        </div>
      }
    </div>

    <form (ngSubmit)="submit()">
      <label class="sr-only" for="question">Ta question au coach</label>
      <input id="question" name="question" autocomplete="off" maxlength="2000" placeholder="Pose ta question sur la position"
             [ngModel]="question()" (ngModelChange)="question.set($event)" />
      <button type="submit" class="primary" [disabled]="chat.pending()">{{ question().trim() ? 'Envoyer' : 'Expliquer' }}</button>
    </form>
  `,
  styles: `
    :host { display: flex; flex-direction: column; min-height: 0; flex: 1; }
    .messages { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; padding: 16px 4px 16px 0; overscroll-behavior: contain; }
    .welcome { color: var(--soft); }
    .welcome p { margin: 0 0 12px; }
    .ideas { display: flex; flex-wrap: wrap; gap: 8px; }
    .ideas button { border: 1px solid var(--line); background: var(--card); border-radius: 18px; padding: 8px 14px; }
    .ideas button:hover { border-color: var(--brass); }
    article p { margin: 0; overflow-wrap: anywhere; }
    .student { align-self: flex-end; max-width: 85%; background: var(--ink); color: var(--paper); border-radius: 12px 12px 3px 12px; padding: 10px 14px; }
    .coach { border-left: 3px solid var(--brass); padding-left: 14px; }
    .meta { display: flex; gap: 8px; font-size: 14px; margin-bottom: 4px; color: var(--soft); }
    .meta > span:first-child { font-weight: 600; }
    .student .meta { color: #c3cec7; }
    .label.link { border: 0; background: none; padding: 0; font-size: 14px; color: inherit; text-decoration: underline; text-underline-offset: 3px; }
    .error { background: #fbeee6; border: 1px solid #e2b79b; border-radius: 8px; padding: 12px 14px; }
    .retry, .thinking button { border: 1px solid var(--line); background: var(--card); border-radius: 8px; padding: 6px 12px; font-weight: 600; }
    .retry { margin-top: 10px; }
    .warning { font-size: 14px; color: var(--brass-ink); margin-top: 8px; }
    .extra { margin-top: 14px; display: grid; gap: 4px; justify-items: start; font-size: 15px; }
    .extra h3 { font-size: 14px; margin: 0; color: var(--soft); font-weight: 600; }
    .extra a { color: var(--brass-ink); }
    .video { display: flex; gap: 10px; text-align: left; border: 0; background: none; padding: 5px 8px 5px 0; align-items: baseline; border-radius: 6px; }
    .video:hover { text-decoration: underline; text-underline-offset: 3px; }
    .video small { color: var(--soft); font-size: 14px; }
    .play { color: var(--brass-ink); font-size: 12px; }
    .thinking { display: flex; align-items: center; gap: 12px; color: var(--soft); flex-wrap: wrap; }
    .dots { display: inline-flex; gap: 4px; }
    .dots i { width: 7px; height: 7px; border-radius: 50%; background: var(--brass); animation: blink 1s infinite alternate; }
    .dots i:nth-child(2) { animation-delay: .25s; }
    .dots i:nth-child(3) { animation-delay: .5s; }
    @keyframes blink { to { opacity: .2; } }
    form { display: flex; gap: 8px; padding-top: 12px; border-top: 1px solid var(--line); }
    input { flex: 1; min-width: 0; height: 44px; border: 1px solid #a9b3ac; border-radius: 8px; padding: 0 12px; background: var(--card); }
    .primary { height: 44px; min-width: 104px; padding: 0 18px; border: 0; border-radius: 8px; background: var(--ink); color: var(--paper); font-weight: 600; }
    .primary:hover:not(:disabled) { background: #26403a; }
    .primary:disabled { opacity: .5; cursor: default; }
    @media (max-width: 1023px) { .messages { overflow: visible; } }
  `,
})
export class ChatPanel {
  protected readonly chat = inject(ChatStore);
  protected readonly game = inject(GameStore);
  protected readonly player = inject(VideoPlayer);
  protected readonly question = signal('');
  protected readonly ideas = IDEAS;
  private readonly scroller = viewChild.required<ElementRef<HTMLElement>>('scroller');

  constructor() {
    // Nouvelle réponse : on amène son début à l'écran ; question en cours : on descend en bas
    effect(() => {
      const last = this.chat.messages().at(-1);
      this.chat.pending();
      const box = untracked(this.scroller).nativeElement;
      setTimeout(() => {
        const article = last && box.querySelector<HTMLElement>(`[data-id="${last.id}"]`);
        if (article && box.scrollHeight > box.clientHeight) {
          box.scrollTo({ top: article.offsetTop - box.offsetTop - 12, behavior: 'smooth' });
        }
      });
    });
  }

  protected submit(): void {
    if (this.chat.pending()) return;
    this.chat.ask(this.question());
    this.question.set('');
  }

  protected isCurrent(message: ChatMessage): boolean {
    const moves = this.game.moves();
    return message.moves.length === moves.length && message.moves.every((m, i) => m === moves[i]);
  }
}
