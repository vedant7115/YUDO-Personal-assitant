// Date helpers. "YYYY-MM-DD" strings are parsed as local dates so they don't shift a day.
function toDate(value: string): Date {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T00:00:00`) : new Date(value);
}

export function formatDate(value: string, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }) {
  const d = toDate(value);
  return isNaN(d.getTime()) ? value : d.toLocaleDateString(undefined, opts);
}

export function isPast(value: string) {
  const d = toDate(value);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return d < today;
}
