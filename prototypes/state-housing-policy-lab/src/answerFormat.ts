/** Turns the expert panel's plain-text answers into simple blocks for display:
 * sections (from "## " headings), paragraphs, bullet and numbered lists, and
 * tables. Pure and dependency-free; the interface renders the blocks as React
 * elements (never as HTML), so nothing in an answer can inject markup. */

export type Inline = { kind: 'text' | 'bold' | 'code' | 'link'; text: string; href?: string };
export type Block =
  | { kind: 'para'; label?: string; inlines: Inline[] }
  | { kind: 'list'; ordered: boolean; items: Inline[][] }
  | { kind: 'table'; head: string[]; rows: string[][] };
export interface Section { title: string; blocks: Block[] }

/** **bold**, `code`, and http(s) links; everything else is text. */
export function parseInline(s: string): Inline[] {
  const out: Inline[] = [];
  const re = /\*\*([^*]+)\*\*|`([^`]+)`|(https?:\/\/[^\s)<>\]]+)/g;
  let last = 0;
  for (let m = re.exec(s); m; m = re.exec(s)) {
    if (m.index > last) out.push({ kind: 'text', text: s.slice(last, m.index) });
    if (m[1] !== undefined) out.push({ kind: 'bold', text: m[1] });
    else if (m[2] !== undefined) out.push({ kind: 'code', text: m[2] });
    else {
      const url = m[3].replace(/[.,;:]+$/, '');
      out.push({ kind: 'link', text: url, href: url });
      if (url.length < m[3].length) out.push({ kind: 'text', text: m[3].slice(url.length) });
    }
    last = m.index + m[0].length;
  }
  if (last < s.length) out.push({ kind: 'text', text: s.slice(last) });
  // Join neighboring text pieces.
  return out.reduce<Inline[]>((acc, x) => {
    const prev = acc[acc.length - 1];
    if (prev && prev.kind === 'text' && x.kind === 'text') prev.text += x.text;
    else acc.push({ ...x });
    return acc;
  }, []);
}

/** A leading ALL-CAPS label ("MODEL ESTIMATE ...") or short "Key: value"
 * prefix becomes a bold label, which makes the model's long lines scannable. */
function splitLabel(line: string): { label?: string; rest: string } {
  const caps = line.match(/^([A-Z][A-Z0-9 \-/()]{3,40}?)(?=\s[A-Z][a-z]|\s\d|:)\s*:?\s*/);
  if (caps && caps[1].trim() === caps[1].trim().toUpperCase() && /[A-Z]{3}/.test(caps[1])) {
    return { label: caps[1].trim(), rest: line.slice(caps[0].length) };
  }
  const kv = line.match(/^([^:]{2,48}):\s+(.+)$/);
  if (kv && !/https?$/.test(kv[1]) && !kv[1].includes('. ')) return { label: kv[1], rest: kv[2] };
  return { rest: line };
}

const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

export function parseAnswer(text: string): Section[] {
  const lines = text.replace(/\r/g, '').split('\n');
  // The leader repeats the question on the first line; the chat already shows it.
  if (/^Question:/i.test(lines[0] ?? '')) lines.shift();
  const sections: Section[] = [{ title: '', blocks: [] }];
  const cur = () => sections[sections.length - 1];
  let list: Extract<Block, { kind: 'list' }> | null = null;
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    const line = raw.trim();
    const heading = line.match(/^#{1,4}\s+(.*)$/);
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    const numbered = line.match(/^\d+[.)]\s+(.*)$/);
    if (heading) {
      sections.push({ title: heading[1].replace(/\*\*/g, ''), blocks: [] });
      list = null;
    } else if (bullet || numbered) {
      const ordered = Boolean(numbered);
      if (!list || list.ordered !== ordered) {
        list = { kind: 'list', ordered, items: [] };
        cur().blocks.push(list);
      }
      list.items.push(parseInline((bullet ?? numbered)![1]));
    } else if (line.startsWith('|') && (lines[i + 1] ?? '').trim().match(/^\|?\s*:?-{2,}/)) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith('|')) rows.push(cells(lines[i++]));
      i--;
      cur().blocks.push({ kind: 'table', head, rows });
      list = null;
    } else if (!line) {
      list = null;
    } else {
      const { label, rest } = splitLabel(line);
      cur().blocks.push({ kind: 'para', label, inlines: parseInline(rest) });
      list = null;
    }
  }
  return sections.filter((s) => s.title || s.blocks.length);
}
