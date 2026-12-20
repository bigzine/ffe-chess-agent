import { numbered, toFrench } from './notation';
import { parseRichText } from './rich-text';

describe('notation', () => {
  it('traduit les pièces, pas les cases', () => {
    expect(['Nf3', 'Bxb5+', 'O-O', 'e8=Q#', 'Rad1', 'Kf1'].map(toFrench)).toEqual(['Cf3', 'Fxb5+', 'O-O', 'e8=D#', 'Tad1', 'Rf1']);
    expect(numbered(4, 'Cf3')).toBe('3.Cf3');
    expect(numbered(5, 'd6')).toBe('3...d6');
  });
});

describe('parseRichText', () => {
  it('reconnaît titres, listes et emphases', () => {
    const blocks = parseRichText('## Plan\n\nJoue **d4** puis *roque*.\n- un\n- deux\n\n1. a\n2. b');
    expect(blocks.map((b) => b.type)).toEqual(['heading', 'paragraph', 'bullets', 'numbers']);
    expect(blocks[1].lines[0]).toEqual([
      { text: 'Joue ' }, { text: 'd4', style: 'bold' }, { text: ' puis ' }, { text: 'roque', style: 'italic' }, { text: '.' },
    ]);
    expect(blocks[2].lines).toHaveLength(2);
  });

  it('ne prend pas un coup numéroté pour une liste', () => {
    expect(parseRichText('3. d4 est le coup principal')[0].type).toBe('paragraph');
  });

  it('laisse le HTML sous forme de texte', () => {
    expect(parseRichText('<img src=x onerror=alert(1)>')[0].lines[0]).toEqual([{ text: '<img src=x onerror=alert(1)>' }]);
  });
});
