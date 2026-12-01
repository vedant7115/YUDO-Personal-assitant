import { supabase } from './supabase';

// Backend base URL. Set VITE_API_URL in production (e.g. https://api.yudo.app/api).
export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

// A production build without VITE_API_URL would silently call localhost. Say so loudly.
if (import.meta.env.PROD && !import.meta.env.VITE_API_URL) {
  console.error('VITE_API_URL is not set: API calls will go to localhost and fail. Set it in Vercel and redeploy.');
}

/** Thrown when the backend answers 402: a plan limit was reached. */
export class LimitError extends Error {
  code: string;
  plan: string;
  constructor(detail: { code: string; message: string; plan: string }) {
    super(detail.message);
    this.code = detail.code;
    this.plan = detail.plan;
  }
}

/** Turn a FastAPI error body ({"detail": ...}) into an Error with a readable message. */
async function toError(res: Response): Promise<Error> {
  try {
    const body = await res.json();
    if (res.status === 402 && body?.detail?.message) return new LimitError(body.detail);
    if (typeof body?.detail === 'string') return new Error(body.detail);
  } catch {
    /* not JSON */
  }
  return new Error(`Request failed (${res.status})`);
}

/** A readable message from anything thrown (Error, string, or something else). */
export function errorMessage(e: unknown): string {
  if (e instanceof Error) return e.message;
  return typeof e === 'string' ? e : 'Something went wrong. Please try again.';
}

/** Authenticated request to the YUDO backend; throws Error with a readable message. */
async function request<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const { data: { session } } = await supabase.auth.getSession();
  if (!session?.access_token) throw new Error('You are signed out. Please log in again.');

  const headers: Record<string, string> = { Authorization: `Bearer ${session.access_token}` };
  if (init.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json';

  const res = await fetch(`${API_BASE_URL}${path}`, { ...init, headers: { ...headers, ...(init.headers as Record<string, string> | undefined) } });
  if (!res.ok) throw await toError(res);
  return res.json();
}

const json = (body: unknown) => JSON.stringify(body);

// ── Types ───────────────────────────────────────────────────────────────────
export interface Note { id: string; content: string; date: string }
export interface DocumentItem {
  id: string; name: string; description: string; size: string; size_bytes: number;
  status: 'pending' | 'processed' | 'failed'; error_message?: string | null; date: string; has_file: boolean;
}
export interface TimelineEvent { id: string; event_title: string; description: string; event_date: string }
export type GoalStatus = 'pending' | 'in-progress' | 'completed';
export interface Goal { id: string; goal_title: string; description: string; status: GoalStatus; deadline: string | null; created_at: string }
export interface JournalEntry { id: string; entry_text: string; mood: string; date: string }
export interface DashboardStats {
  documents: number; notes: number; memories: number;
  goals: { total: number; pending: number; in_progress: number; completed: number };
  latest_journal: { entry_text: string; date: string; mood: string } | null;
  recent_timeline: { event_title: string; event_date: string }[];
  upcoming: UpcomingItem[];
}
export interface ChatSource { id: string; document_id: string | null; source_type: string; label: string }
export interface ChatMessage { id?: string; role: 'user' | 'assistant'; content: string; sources?: ChatSource[] }
export interface UpcomingItem { title: string; date: string; kind: 'event' | 'goal' }
export interface MeterStats {
  streak: number; total_done: number; average_per_day: number;
  best_weekday: string | null; most_skipped_task: string | null; days_elapsed: number;
}
export interface MeterView {
  month: string; days_in_month: number; today: string; tasks: string[];
  days: Record<string, number[]>; stats: MeterStats;
}

export interface PlanInfo {
  id: 'free' | 'plus' | 'pro'; name: string; price_inr: number; chats_per_day: number;
  max_documents: number; max_storage_mb: number; meter_tasks: number; model_name: string;
}
export interface PlanSummary {
  plan: PlanInfo; plan_until: string | null;
  usage: { chats_today: number; documents: number; storage_bytes: number };
  next_plan: PlanInfo | null;
}

// ── Plan and usage ──────────────────────────────────────────────────────────
export const getPlan = () => request<PlanSummary>('/plan');

// ── Chat ────────────────────────────────────────────────────────────────────
export const chatWithAgent = (query: string) =>
  request<{ answer: string; sources: ChatSource[] }>('/agent/chat', { method: 'POST', body: json({ query }) });
export const getChatHistory = () => request<{ messages: ChatMessage[] }>('/agent/history').then((r) => r.messages || []);
export const clearChatHistory = () => request('/agent/history', { method: 'DELETE' });

// ── Daily Meter ─────────────────────────────────────────────────────────────
export const getMeter = (month?: string) => request<MeterView>(`/meter${month ? `?month=${month}` : ''}`);
export const setMeterTasks = (tasks: string[], month?: string) =>
  request<MeterView>('/meter/tasks', { method: 'PUT', body: json({ tasks, month }) });
export const setMeterCheckin = (task_index: number, done: boolean, day?: string) =>
  request<MeterView>('/meter/checkin', { method: 'PUT', body: json({ task_index, done, day }) });

// ── Notes ───────────────────────────────────────────────────────────────────
export const getNotes = () => request<Note[]>('/notes/list-notes');
export const addNote = (note: string) => request('/notes/add-note', { method: 'POST', body: json({ note }) });
export const updateNote = (id: string, note: string) => request(`/notes/${id}`, { method: 'PUT', body: json({ note }) });
export const deleteNote = (id: string) => request(`/notes/${id}`, { method: 'DELETE' });

// ── Documents ───────────────────────────────────────────────────────────────
export const getDocuments = () => request<DocumentItem[]>('/documents/list-documents');
export const deleteDocument = (id: string) => request(`/documents/${id}`, { method: 'DELETE' });
/** Files are private: ask the backend for a 5-minute signed link, then open it. */
export const getDocumentFileUrl = (id: string) =>
  request<{ url: string; expires_in: number }>(`/documents/${id}/file`).then((r) => r.url);
export function uploadDocument(file: File, context: string, type: string) {
  const form = new FormData();
  form.append('file', file);
  form.append('context', context);
  form.append('type', type);
  return request('/documents/upload-document', { method: 'POST', body: form });
}

// ── Timeline ────────────────────────────────────────────────────────────────
export const getTimeline = () => request<{ events: TimelineEvent[] }>('/timeline').then((r) => r.events || []);
export const addTimelineEvent = (event_title: string, description: string, event_date: string) =>
  request('/timeline', { method: 'POST', body: json({ event_title, description, event_date }) });
export const deleteTimelineEvent = (id: string) => request(`/timeline/${id}`, { method: 'DELETE' });

// ── Goals ───────────────────────────────────────────────────────────────────
export const getGoals = () => request<{ goals: Goal[] }>('/goals').then((r) => r.goals || []);
export const addGoal = (goal_title: string, description: string, deadline: string | null) =>
  request('/goals', { method: 'POST', body: json({ goal_title, description, deadline }) });
export const updateGoalStatus = (id: string, status: GoalStatus) =>
  request(`/goals/${id}`, { method: 'PUT', body: json({ status }) });
export const deleteGoal = (id: string) => request(`/goals/${id}`, { method: 'DELETE' });

// ── Journal ─────────────────────────────────────────────────────────────────
export const getJournal = () => request<{ entries: JournalEntry[] }>('/journal').then((r) => r.entries || []);
export const addJournalEntry = (entry_text: string, mood: string, entry_date?: string) =>
  request('/journal', { method: 'POST', body: json({ entry_text, mood, entry_date: entry_date || undefined }) });
export const deleteJournalEntry = (id: string) => request(`/journal/${id}`, { method: 'DELETE' });

// ── Dashboard ───────────────────────────────────────────────────────────────
export const getDashboardStats = () => request<DashboardStats>('/dashboard/stats');
