import { useCallback, useState, type ReactNode } from 'react';
import { CheckCircle2, AlertCircle } from 'lucide-react';

import { ToastContext, type ToastKind } from './toastContext';

interface ToastItem { id: number; kind: ToastKind; text: string }

/** Small confirmations ("Note saved") and errors, shown bottom-right for 3.5 s. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const show = useCallback((text: string, kind: ToastKind = 'success') => {
    const id = Date.now() + Math.random();
    setItems((prev) => [...prev, { id, kind, text }]);
    setTimeout(() => setItems((prev) => prev.filter((t) => t.id !== id)), 3500);
  }, []);

  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-20 z-[60] flex flex-col items-center gap-2 px-4 md:bottom-6 md:items-end md:pr-6" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className="pointer-events-auto flex max-w-sm items-center gap-2 rounded-lg border border-line bg-surface px-4 py-3 text-sm text-ink shadow-pop">
            {t.kind === 'success' ? <CheckCircle2 size={16} className="text-success" /> : <AlertCircle size={16} className="text-danger" />}
            {t.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

