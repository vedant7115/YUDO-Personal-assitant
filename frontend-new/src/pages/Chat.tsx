import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ArrowUp, FileText, StickyNote, Trash2 } from 'lucide-react';
import { chatWithAgent, clearChatHistory, getChatHistory, LimitError, type ChatMessage, errorMessage } from '../lib/api';
import { UpgradeCard } from '../components/UpgradeCard';
import { RichText } from '../components/RichText';
import { useToast } from '../components/ui/toastContext';
import logo from '../assets/yudo-icon-main.webp';

// `limit` marks a reply that is really "you hit your plan's limit": shown as an upgrade card.
type Message = ChatMessage & { error?: boolean; limit?: boolean };

const SUGGESTIONS = [
  'What documents have I uploaded?',
  'Who owes me money?',
  'What is due in the next 7 days?',
  'I did my tasks today. How is my month going?',
];

export function Chat() {
  const toast = useToast();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [ready, setReady] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  // Load saved history once, so the conversation survives a refresh.
  useEffect(() => {
    getChatHistory().then(setMessages).catch(() => {}).finally(() => setReady(true));
  }, []);

  // Braces matter: an effect must return nothing (or a clean-up function), and
  // newer browsers return a Promise from scrollIntoView, which crashed the page.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const send = async (text: string) => {
    const query = text.trim();
    if (!query || loading) return;
    setMessages((prev) => [...prev, { role: 'user', content: query }]);
    setInput('');
    setLoading(true);
    try {
      const res = await chatWithAgent(query);
      setMessages((prev) => [...prev, { role: 'assistant', content: res.answer, sources: res.sources }]);
    } catch (e) {
      const limit = e instanceof LimitError;
      setMessages((prev) => [...prev, { role: 'assistant', content: errorMessage(e) || 'Something went wrong. Please try again.', error: !limit, limit }]);
    } finally {
      setLoading(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(input);
  };

  const clear = async () => {
    try {
      await clearChatHistory();
      setMessages([]);
      toast('Chat cleared');
    } catch (e) {
      toast(errorMessage(e), 'error');
    }
  };

  return (
    <div className="flex h-[calc(100dvh-9rem)] flex-col md:h-[calc(100dvh-4.5rem)]">
      {messages.length > 0 && (
        <div className="mx-auto mb-2 flex w-full max-w-3xl justify-end">
          <button onClick={clear} className="flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-muted hover:bg-surface-2 hover:text-ink">
            <Trash2 size={12} /> Clear chat
          </button>
        </div>
      )}

      <div className="flex-1 overflow-y-auto">
        {ready && messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center px-2 text-center">
            <img src={logo} alt="" className="mb-4 h-14 w-14 rounded-2xl object-cover" />
            <h1 className="text-2xl font-semibold tracking-tight">Ask YUDO</h1>
            <p className="mt-1 max-w-md text-sm text-muted">
              Ask about anything you've saved, or tell YUDO to save a note, goal, deadline or today's tasks.
            </p>
            <div className="mt-6 grid w-full max-w-xl gap-2 sm:grid-cols-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} onClick={() => send(s)} className="rounded-lg border border-line bg-surface px-4 py-3 text-left text-sm text-ink transition-colors hover:border-accent/40 hover:bg-surface-2">
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-6 py-2">
            {messages.map((m, i) => (
              <div key={m.id || i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start gap-3'}`}>
                {m.role === 'assistant' && <img src={logo} alt="" className="mt-1 h-7 w-7 shrink-0 rounded-lg object-cover" />}
                <div className="min-w-0 max-w-[85%]">
                  {m.limit ? <UpgradeCard message={m.content} /> : (
                  <div
                    className={`rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      m.role === 'user'
                        ? 'whitespace-pre-wrap rounded-br-md bg-accent text-accent-ink'
                        : m.error
                          ? 'rounded-bl-md border border-danger/30 bg-danger/5 text-danger'
                          : 'rounded-bl-md border border-line bg-surface text-ink'
                    }`}
                  >
                    {m.role === 'assistant' && !m.error ? <RichText text={m.content} /> : m.content}
                  </div>
                  )}
                  {m.sources && m.sources.length > 0 && (
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <span className="text-xs text-muted">From your memory:</span>
                      {m.sources.map((s) => (
                        <span key={s.id} className="inline-flex items-center gap-1 rounded-md bg-surface-2 px-2 py-0.5 text-xs text-muted">
                          {s.source_type === 'document' ? <FileText size={12} /> : <StickyNote size={12} />}
                          {s.label}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex gap-3">
                <img src={logo} alt="" className="h-7 w-7 rounded-lg object-cover" />
                <div className="flex items-center gap-1 rounded-2xl rounded-bl-md border border-line bg-surface px-4 py-3">
                  {[0, 150, 300].map((d) => (
                    <span key={d} className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted" style={{ animationDelay: `${d}ms` }} />
                  ))}
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>
        )}
      </div>

      <form onSubmit={onSubmit} className="mx-auto mt-3 w-full max-w-3xl">
        <div className="flex items-end gap-2 rounded-2xl border border-line bg-surface p-2 shadow-card focus-within:border-accent">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            rows={1}
            placeholder="Ask about your documents, notes, goals…"
            className="max-h-40 flex-1 resize-none bg-transparent px-2 py-2 text-sm text-ink placeholder:text-muted/70 focus:outline-none"
          />
          <button type="submit" disabled={!input.trim() || loading} aria-label="Send" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-ink transition-opacity disabled:opacity-40">
            <ArrowUp size={18} />
          </button>
        </div>
        <p className="mt-2 text-center text-xs text-muted">YUDO answers from your saved data and can still make mistakes. Check important details.</p>
      </form>
    </div>
  );
}
