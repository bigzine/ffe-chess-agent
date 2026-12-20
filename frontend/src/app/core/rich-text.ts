/** Sous-ensemble de Markdown utilisé par le coach, converti en données (aucun HTML injecté). */

export interface Inline {
  text: string;
  style?: 'bold' | 'italic';
}

export interface Block {
  type: 'paragraph' | 'heading' | 'bullets' | 'numbers';
  lines: Inline[][];
}

export function parseRichText(source: string): Block[] {
  const blocks: Block[] = [];
  let previousBlank = true;
  for (const raw of source.split('\n')) {
    const line = raw.trim();
    if (!line || /^(-{3,}|\*{3,})$/.test(line)) {
      previousBlank = true;
      continue;
    }
    const bullet = /^[-*•]\s+(.*)$/.exec(line);
    // « 3. d4 » en début de ligne peut être un coup : une liste commence à 1 ou continue la précédente
    const number = /^(\d+)[.)]\s+(.*)$/.exec(line);
    const last = blocks.at(-1);
    const heading = /^#{1,6}\s+(.*)$/.exec(line);
    if (heading) {
      blocks.push({ type: 'heading', lines: [parseInline(heading[1])] });
    } else if (bullet) {
      append(blocks, last, 'bullets', bullet[1]);
    } else if (number && (number[1] === '1' || (last?.type === 'numbers' && +number[1] === last.lines.length + 1))) {
      append(blocks, last, 'numbers', number[2]);
    } else if (!previousBlank && last?.type === 'paragraph') {
      last.lines.push(parseInline(line));
    } else {
      blocks.push({ type: 'paragraph', lines: [parseInline(line)] });
    }
    previousBlank = false;
  }
  return blocks;
}

function append(blocks: Block[], last: Block | undefined, type: 'bullets' | 'numbers', text: string): void {
  if (last?.type === type) {
    last.lines.push(parseInline(text));
  } else {
    blocks.push({ type, lines: [parseInline(text)] });
  }
}

function parseInline(text: string): Inline[] {
  return text
    .split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/)
    .filter(Boolean)
    .map((part) => {
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
        return { text: part.slice(2, -2), style: 'bold' };
      }
      if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
        return { text: part.slice(1, -1), style: 'italic' };
      }
      return { text: part };
    });
}
