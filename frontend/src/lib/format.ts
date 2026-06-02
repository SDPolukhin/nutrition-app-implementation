// Display helpers shared across feature components.

// Round to a fixed number of decimal places. Returns a number so the
// caller can decide on its own string formatting / localisation.
export function round(value: number, decimals: number): number {
  const factor = 10 ** decimals;
  return Math.round(value * factor) / factor;
}

export const round1 = (value: number): number => round(value, 1);
export const round2 = (value: number): number => round(value, 2);

// Local YYYY-MM-DD (not UTC) — matches the date type the backend accepts
// on inventory acquisition, meal logs, and analytics range filters.
export function todayString(): string {
  return formatLocalDate(new Date());
}

export function formatLocalDate(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${day}`;
}

export function shiftDays(iso: string, days: number): string {
  const d = new Date(iso + 'T00:00:00');
  d.setDate(d.getDate() + days);
  return formatLocalDate(d);
}

export function startOfYearString(): string {
  const d = new Date();
  return `${d.getFullYear()}-01-01`;
}
