/** Positions de départ proposées quand l'échiquier est vide (détaillées dans docs/demonstration.md). */
export interface Example {
  label: string;
  side: 'white' | 'black';
  /** Coups en UCI depuis la position initiale. */
  moves: string[];
}

export const EXAMPLES: Example[] = [
  { label: 'Partie italienne', side: 'white', moves: split('e2e4 e7e5 g1f3 b8c6 f1c4') },
  { label: 'Sicilienne Najdorf', side: 'black', moves: split('e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6') },
  { label: 'Gambit dame', side: 'black', moves: split('d2d4 d7d5 c2c4') },
  { label: 'Piège de Blackburne', side: 'white', moves: split('e2e4 e7e5 g1f3 b8c6 f1c4 c6d4') },
  { label: 'Mat de Légal', side: 'white', moves: split('e2e4 e7e5 g1f3 d7d6 f1c4 c8g4 b1c3 g7g6') },
];

function split(moves: string): string[] {
  return moves.split(' ');
}
