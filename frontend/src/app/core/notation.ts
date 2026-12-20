const FRENCH: Record<string, string> = { K: 'R', Q: 'D', R: 'T', B: 'F', N: 'C' };

/** « Nf3 » → « Cf3 », « e8=Q » → « e8=D ». Les roques ne changent pas. */
export function toFrench(san: string): string {
  return san.replace(/[KQRBN]/g, (piece) => FRENCH[piece]);
}

/** Numéro du coup joué au demi-coup `ply` (0 = premier coup blanc) : « 3.Cf3 » ou « 3...d6 ». */
export function numbered(ply: number, sanFr: string): string {
  return `${Math.floor(ply / 2) + 1}${ply % 2 === 0 ? '.' : '...'}${sanFr}`;
}
