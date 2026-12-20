import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ChatStore } from './chat.store';
import { EXAMPLES } from './examples';
import { GameStore } from './game.store';
import { MOVES_DEBOUNCE, PositionStore } from './position.store';

const movesReply = (over = {}) => ({ is_theory: true, source: 'lichess', total_games: 10, moves: [], top_games: [], ...over });
const chatReply = (over = {}) => ({ session_id: 's1', reply: 'Bonjour', sources: [], videos: [], warnings: [], ...over });

let http: HttpTestingController;
let game: GameStore;

beforeEach(() => {
  vi.useFakeTimers();
  TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
  http = TestBed.inject(HttpTestingController);
  game = TestBed.inject(GameStore);
});
afterEach(() => vi.useRealTimers());

describe('GameStore', () => {
  it('refuse un coup illégal et garde la partie intacte', () => {
    expect(game.play('e2e5')).toBe(false);
    expect(game.moves()).toEqual([]);
  });

  it('coupe la suite seulement si un autre coup est joué', () => {
    game.load(['e2e4', 'e7e5', 'g1f3']);
    game.goTo(1);
    game.play('e7e5');
    expect(game.canRedo()).toBe(true);
    game.goTo(1);
    game.play('c7c5');
    expect(game.canRedo()).toBe(false);
    expect(game.history().map((m) => m.sanFr)).toEqual(['e4', 'c5']);
  });

  it.each(EXAMPLES)("charge l'exemple « $label »", ({ moves }) => {
    game.load(moves);
    expect(game.history()).toHaveLength(moves.length);
  });

  it('annonce le mat de Légal', () => {
    game.load(EXAMPLES.find((e) => e.label === 'Mat de Légal')!.moves);
    for (const uci of ['f3e5', 'g4d1', 'c4f7', 'e8e7', 'c3d5']) expect(game.play(uci)).toBe(true);
    expect(game.result()).toContain('Blancs gagnent');
  });

  it('annonce le mat', () => {
    game.load(['f2f3', 'e7e5', 'g2g4', 'd8h4']);
    expect(game.result()).toContain('Noirs gagnent');
  });
});

describe('PositionStore', () => {
  let position: PositionStore;
  const settle = () => { TestBed.tick(); vi.advanceTimersByTime(MOVES_DEBOUNCE); };
  const request = (): TestRequest => http.expectOne((r) => r.url.startsWith('/api/v1/moves/'));

  beforeEach(() => {
    position = TestBed.inject(PositionStore);
    settle();
    request().flush(movesReply());
  });

  it("n'envoie qu'une requête pour un enchaînement rapide de coups", () => {
    game.play('e2e4');
    TestBed.tick();
    vi.advanceTimersByTime(100);
    game.play('e7e5');
    settle();
    expect(request().request.url).toContain('4p3');
  });

  it('réutilise la réponse déjà reçue en revenant en arrière', () => {
    game.play('e2e4');
    settle();
    request().flush(movesReply({ opening: { eco: 'B00', name: "King's Pawn Game" } }));
    game.undo();
    settle();
    http.expectNone((r) => r.url.includes('/moves/'));
    expect(position.advice().status).toBe('ready');
    expect(position.opening()).toBeNull();
  });

  it("annule la requête et n'affiche jamais les conseils d'une autre position", () => {
    game.play('e2e4');
    settle();
    const late = request();
    game.play('e7e5');
    expect(position.advice().status).toBe('loading');
    settle();
    expect(late.cancelled).toBe(true);
  });

  it("garde le dernier nom d'ouverture connu", () => {
    game.play('e2e4');
    settle();
    request().flush(movesReply({ opening: { eco: 'B00', name: "King's Pawn Game" } }));
    game.play('h7h5');
    settle();
    request().flush(movesReply());
    expect(position.opening()?.eco).toBe('B00');
  });

  it("affiche l'erreur de l'API puis recharge à la demande", () => {
    game.play('e2e4');
    settle();
    request().flush({ detail: 'Stockfish est indisponible.' }, { status: 503, statusText: '' });
    expect(position.advice()).toEqual({ status: 'error', message: 'Stockfish est indisponible.' });
    position.retry();
    settle();
    request().flush(movesReply());
    expect(position.advice().status).toBe('ready');
  });
});

describe('ChatStore', () => {
  let chat: ChatStore;
  const request = () => http.expectOne('/api/v1/agent/chat');
  beforeEach(() => (chat = TestBed.inject(ChatStore)));

  it('envoie les coups joués, le camp et la session', () => {
    game.load(['e2e4', 'c7c5']);
    game.playerColor.set('black');
    chat.ask('Quel plan ?');
    const first = request();
    expect(first.request.body).toEqual({ session_id: undefined, message: 'Quel plan ?', player_color: 'black', moves: ['e2e4', 'c7c5'] });
    first.flush(chatReply());
    chat.ask();
    const second = request();
    expect(second.request.body.session_id).toBe('s1');
    expect(second.request.body.message).toBeUndefined();
  });

  it('ignore une deuxième question tant que le coach répond', () => {
    chat.ask('A');
    chat.ask('B');
    request();
    expect(chat.messages()).toHaveLength(1);
  });

  it('rattache la réponse à la position de la question, même si la partie a continué', () => {
    game.play('e2e4');
    chat.ask();
    game.play('e7e5');
    request().flush(chatReply());
    expect(chat.messages().at(-1)).toMatchObject({ role: 'coach', moves: ['e2e4'], positionLabel: 'après 1.e4' });
  });

  it('propose de reposer la question après une panne', () => {
    chat.ask('Quel plan ?');
    request().error(new ProgressEvent('error'));
    expect(chat.messages().at(-1)!.text).toContain('Impossible de joindre le serveur');
    chat.retry();
    const again = request();
    expect(again.request.body.message).toBe('Quel plan ?');
    again.flush(chatReply());
    expect(chat.messages().map((m) => m.role)).toEqual(['student', 'coach']);
  });

  it("annule l'appel en cours", () => {
    chat.ask();
    const pending = request();
    chat.cancel();
    expect(pending.cancelled).toBe(true);
    expect(chat.pending()).toBe(false);
  });
});
