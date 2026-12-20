import { Injectable, computed, inject, signal } from '@angular/core';
import { Subscription } from 'rxjs';

import { CoachApi } from './coach-api';
import { GameStore } from './game.store';
import { Source, Video } from './models';
import { numbered } from './notation';

export interface ChatMessage {
  id: number;
  role: 'student' | 'coach' | 'error';
  text: string;
  /** Position commentée : coups et libellé (« après 2...d6 »). */
  moves: string[];
  positionLabel: string;
  sources: Source[];
  videos: Video[];
  warnings: string[];
}

interface Pending {
  question: string;
  moves: string[];
  label: string;
}

/**
 * Conversation avec le coach. Chaque question coûte un appel au LLM : elle part uniquement à la
 * demande de l'élève, une à la fois.
 */
@Injectable({ providedIn: 'root' })
export class ChatStore {
  private readonly api = inject(CoachApi);
  private readonly game = inject(GameStore);
  private nextId = 0;
  private sessionId?: string;
  private request?: Subscription;
  private lastAsked?: Pending;

  readonly messages = signal<ChatMessage[]>([]);
  readonly pending = signal(false);
  readonly isEmpty = computed(() => this.messages().length === 0);

  /** Sans question, le coach commente la position affichée. */
  ask(question = ''): void {
    if (this.pending()) return;
    const ply = this.game.ply();
    const last = this.game.history()[ply - 1];
    const asked: Pending = {
      question: question.trim(),
      moves: this.game.moves(),
      label: last ? `après ${numbered(ply - 1, last.sanFr)}` : 'position initiale',
    };
    this.add('student', asked.question || 'Explique-moi cette position.', asked);
    this.send(asked);
  }

  retry(): void {
    if (this.pending() || !this.lastAsked) return;
    this.messages.update((all) => all.filter((m) => m.role !== 'error'));
    this.send(this.lastAsked);
  }

  cancel(): void {
    if (!this.pending()) return;
    this.request?.unsubscribe();
    this.pending.set(false);
    this.add('error', 'Question annulée.', this.lastAsked!);
  }

  clear(): void {
    this.request?.unsubscribe();
    this.pending.set(false);
    this.messages.set([]);
    this.sessionId = undefined;
    this.lastAsked = undefined;
  }

  private send(asked: Pending): void {
    this.lastAsked = asked;
    this.pending.set(true);
    this.request = this.api.chat({
      session_id: this.sessionId,
      message: asked.question || undefined,
      player_color: this.game.playerColor(),
      ...(asked.moves.length ? { moves: asked.moves } : { fen: START_FEN }),
    }).subscribe({
      next: (r) => {
        this.sessionId = r.session_id;
        this.pending.set(false);
        if (r.reply) {
          this.add('coach', r.reply, asked, { sources: r.sources, videos: r.videos, warnings: r.warnings });
        } else {
          this.add('error', "Le coach n'a pas pu répondre.", asked, { warnings: r.warnings });
        }
      },
      error: (e: Error) => {
        this.pending.set(false);
        this.add('error', e.message, asked);
      },
    });
  }

  private add(role: ChatMessage['role'], text: string, asked: Pending, extra: Partial<ChatMessage> = {}): void {
    const message: ChatMessage = {
      id: this.nextId++, role, text, moves: asked.moves, positionLabel: asked.label,
      sources: [], videos: [], warnings: [], ...extra,
    };
    this.messages.update((all) => [...all, message]);
  }
}

const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
