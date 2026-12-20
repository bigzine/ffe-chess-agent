import { provideZoneChangeDetection } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { Chess } from 'chess.js';
import { NgxChessBoardComponent } from 'ngx-chess-board';

import { GameStore } from '../core/game.store';
import { Board, toLibraryMove, toUci } from './board';

const PIECES: Record<string, string> = { king: 'k', queen: 'q', rook: 'r', bishop: 'b', knight: 'n', pawn: 'p' };

describe('Board', () => {
  let fixture: ComponentFixture<Board>;
  let game: GameStore;
  let library: NgxChessBoardComponent;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideZoneChangeDetection()] });
    fixture = TestBed.createComponent(Board);
    game = TestBed.inject(GameStore);
    fixture.detectChanges();
    library = fixture.debugElement.query(By.directive(NgxChessBoardComponent)).componentInstance;
  });

  /** Pièces réellement affichées, case par case (l'échiquier retourné inverse lignes et colonnes). */
  const shown = () => {
    const { pieces, reverted } = library.engineFacade.board;
    expect(reverted).toBe(game.playerColor() === 'black');
    return pieces.map((piece) => {
      const row = reverted ? 7 - piece.point.row : piece.point.row;
      const col = reverted ? 7 - piece.point.col : piece.point.col;
      const letter = PIECES[piece.constant.name.toLowerCase()];
      return 'abcdefgh'[col] + (8 - row) + (piece.color === 0 ? letter.toUpperCase() : letter);
    }).sort();
  };
  const expected = () => new Chess(game.fen()).board().flat().filter((p) => p !== null)
    .map((p) => p.square + (p.color === 'w' ? p.type.toUpperCase() : p.type)).sort();
  const expectSynced = () => {
    fixture.detectChanges();
    expect(shown()).toEqual(expected());
  };

  it('convertit les promotions entre la librairie et UCI', () => {
    expect(toUci('e7e8' + 1)).toBe('e7e8q');
    expect(toUci('e7e8' + 4)).toBe('e7e8n');
    expect(toUci('e2e4')).toBe('e2e4');
    for (const piece of 'qrbn') expect(toUci(toLibraryMove('a2a1' + piece))).toBe('a2a1' + piece);
  });

  it("transmet à la partie un coup joué sur l'échiquier", () => {
    library.move('e2e4');
    expect(game.moves()).toEqual(['e2e4']);
    expectSynced();
    library.move('c7c5');
    expect(game.moves()).toEqual(['e2e4', 'c7c5']);
    expectSynced();
  });

  it("affiche les coups joués ailleurs, l'annulation et la nouvelle partie", () => {
    game.play('g1f3');
    expectSynced();
    game.load(['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'f8c5', 'e1g1']);
    expectSynced();
    game.undo();
    expectSynced();
    game.redo();
    expectSynced();
    game.reset();
    expectSynced();
  });

  it('garde la position en retournant l’échiquier', () => {
    game.load(['e2e4', 'c7c5']);
    expectSynced();
    game.playerColor.set('black');
    expectSynced();
    library.move('g1f3');
    expect(game.moves()).toEqual(['e2e4', 'c7c5', 'g1f3']);
    expectSynced();
    game.undo();
    expectSynced();
  });

  it('gère la prise en passant et la promotion', () => {
    game.load(['e2e4', 'a7a6', 'e4e5', 'd7d5']);
    expectSynced();
    library.move('e5d6');
    expect(game.moves().at(-1)).toBe('e5d6');
    expectSynced();
    library.move('a6a5');
    library.move('d6c7');
    library.move('a5a4');
    library.move('c7b8' + 4);
    expect(game.moves().at(-1)).toBe('c7b8n');
    expectSynced();
  });

  it('replace les pièces si la partie change pendant le choix de promotion', () => {
    game.load(['h2h4', 'g7g5', 'h4g5', 'h7h5', 'g5h6', 'a7a6', 'h6h7', 'a6a5']);
    expectSynced();
    library.modal.opened = true;
    library.engineFacade.board.pieces.find((p) => p.point.row === 1 && p.point.col === 7)!.point.row = 0;
    game.play('h7g8q');
    expectSynced();
    expect(library.modal.opened).toBe(false);
  });

  it.each(['white', 'black'] as const)('reste identique à chess.js sur des parties aléatoires (%s)', (side) => {
    let seed = side === 'white' ? 7 : 11;
    const random = (n: number) => (seed = (seed * 48271) % 2147483647) % n;
    game.playerColor.set(side);
    for (let i = 0; i < 3; i++) {
      game.reset();
      expectSynced();
      for (let ply = 0; ply < 60; ply++) {
        const moves = new Chess(game.fen()).moves({ verbose: true });
        if (!moves.length) break;
        const move = moves[random(moves.length)];
        const uci = move.from + move.to + (move.promotion ?? '');
        // Alternativement depuis l'échiquier et depuis les suggestions
        if (ply % 2) {
          library.move(toLibraryMove(uci));
          expect(game.moves().at(-1)).toBe(uci);
        } else {
          game.play(uci);
        }
        expectSynced();
      }
    }
  }, 60_000);
});
