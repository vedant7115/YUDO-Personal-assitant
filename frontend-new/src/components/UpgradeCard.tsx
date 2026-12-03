import { useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';
import { getPlan, type PlanInfo } from '../lib/api';

/**
 * Shown when the backend says a plan limit was reached (HTTP 402).
 * It explains the limit and what the next plan gives. There is no "Upgrade"
 * button yet because payments are not live: we never show a button that does nothing.
 */
export function UpgradeCard({ message }: { message: string }) {
  const [next, setNext] = useState<PlanInfo | null>(null);

  useEffect(() => {
    getPlan().then((p) => setNext(p.next_plan)).catch(() => {});
  }, []);

  return (
    <div className="rounded-2xl rounded-bl-md border border-accent/30 bg-accent/5 px-4 py-3 text-sm">
      <p className="flex items-center gap-2 font-medium text-ink">
        <Sparkles size={16} className="text-accent" /> {message}
      </p>
      {next && (
        <p className="mt-2 text-muted">
          {next.name} (₹{next.price_inr}/month) gives you {next.chats_per_day} chats a day,{' '}
          {next.max_documents.toLocaleString()} documents and {next.meter_tasks} daily tasks.
          Paid plans aren't open yet; they are coming soon.
        </p>
      )}
    </div>
  );
}
