/**
 * Pure helpers for bucketing per-day intake data into chart points.
 *
 * Resolution rules (chosen so each preset on the analytics date picker
 * lands on a sensible granularity without the user picking one):
 *  - up to 14 days  → one bar per day
 *  - up to 92 days  → one bar per ISO week (Mon-Sun)
 *  - longer         → one bar per calendar month
 */
import type { DailyIntake } from '../../nutrition/api';

export type BucketResolution = 'daily' | 'weekly' | 'monthly';

export interface IntakeBucket {
  // Stable key for React + recharts; also the X-axis label source.
  key: string;
  label: string;
  protein: number;
  calories: number;
  // Number of days actually represented by this bucket — used to scale
  // the daily goal into a per-bucket target line. Partial buckets at
  // the edges of the range get a smaller scaling factor.
  bucket_days: number;
}

function parseISODate(s: string): Date {
  // s is "YYYY-MM-DD"; treat as local midnight to avoid tz off-by-ones
  // when the user is east of UTC and selects a date range.
  const [y, m, d] = s.split('-').map(Number);
  return new Date(y, m - 1, d);
}

function formatISODate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function dayCount(start: string, end: string): number {
  const s = parseISODate(start).getTime();
  const e = parseISODate(end).getTime();
  return Math.round((e - s) / 86_400_000) + 1;
}

export function pickResolution(start: string, end: string): BucketResolution {
  const n = dayCount(start, end);
  if (n <= 14) return 'daily';
  if (n <= 92) return 'weekly';
  return 'monthly';
}

/**
 * Format a Date in the user's locale. Pulled out so daily/weekly/monthly
 * formatters can be swapped without rebuilding the rest of the chart.
 */
function dayLabel(d: Date, locale: string): string {
  return d.toLocaleDateString(locale, { month: 'short', day: 'numeric' });
}

function monthLabel(d: Date, locale: string): string {
  return d.toLocaleDateString(locale, { month: 'short', year: '2-digit' });
}

function startOfISOWeek(d: Date): Date {
  // ISO week starts on Monday. JS getDay(): Sun=0, Mon=1, ... Sat=6.
  const day = d.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  const out = new Date(d);
  out.setDate(d.getDate() + diff);
  out.setHours(0, 0, 0, 0);
  return out;
}

function startOfMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), 1);
}

/**
 * Aggregate per-day intake into buckets at the given resolution. Days
 * outside the requested range are ignored; partial buckets keep their
 * actual day count in ``bucket_days`` so the target line scales right.
 */
export function bucketIntake(
  days: DailyIntake[],
  resolution: BucketResolution,
  locale: string,
): IntakeBucket[] {
  if (days.length === 0) return [];

  const sorted = [...days].sort((a, b) => a.date.localeCompare(b.date));

  if (resolution === 'daily') {
    return sorted.map((d) => {
      const parsed = parseISODate(d.date);
      return {
        key: d.date,
        label: dayLabel(parsed, locale),
        protein: d.total_protein,
        calories: d.total_calories,
        bucket_days: 1,
      };
    });
  }

  const grouped = new Map<string, IntakeBucket>();
  for (const d of sorted) {
    const parsed = parseISODate(d.date);
    const bucketStart =
      resolution === 'weekly' ? startOfISOWeek(parsed) : startOfMonth(parsed);
    const key = formatISODate(bucketStart);
    const existing = grouped.get(key);
    if (existing) {
      existing.protein += d.total_protein;
      existing.calories += d.total_calories;
      existing.bucket_days += 1;
    } else {
      grouped.set(key, {
        key,
        label:
          resolution === 'weekly'
            ? dayLabel(bucketStart, locale)
            : monthLabel(bucketStart, locale),
        protein: d.total_protein,
        calories: d.total_calories,
        bucket_days: 1,
      });
    }
  }
  return Array.from(grouped.values()).sort((a, b) =>
    a.key.localeCompare(b.key),
  );
}
