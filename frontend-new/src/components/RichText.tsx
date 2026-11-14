import type { ReactNode } from 'react';

/**
 * Tiny, safe renderer for the bits of Markdown the chat model actually uses:
 * **bold**, "- " / "1. " lists and blank-line paragraphs. It builds React
 * elements (never raw HTML), so nothing the model writes can inject markup.
 */

function inline(text: string): ReactNode[] {
  // Split on **bold** and keep the delimiters so we know which parts are bold.
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith('**') && part.endsWith('**') ? <strong key={i}>{part.slice(2, -2)}</strong> : part,
  );
}

const BULLET = /^\s*[-*•]\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;

export function RichText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;

  const flushList = () => {
    if (!list) return;
    const Tag = list.ordered ? 'ol' : 'ul';
    blocks.push(
      <Tag key={blocks.length} className={`my-1 space-y-1 pl-5 ${list.ordered ? 'list-decimal' : 'list-disc'}`}>
        {list.items.map((item, i) => <li key={i}>{inline(item)}</li>)}
      </Tag>,
    );
    list = null;
  };

  for (const line of text.split('\n')) {
    const ordered = NUMBERED.test(line);
    if (ordered || BULLET.test(line)) {
      if (!list || list.ordered !== ordered) {
        flushList();
        list = { ordered, items: [] };
      }
      list.items.push(line.replace(ordered ? NUMBERED : BULLET, ''));
    } else {
      flushList();
      if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line)}</p>);
    }
  }
  flushList();

  return <div className="space-y-2">{blocks}</div>;
}
