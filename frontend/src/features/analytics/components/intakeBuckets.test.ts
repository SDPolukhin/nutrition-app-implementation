import { describe, expect, it } from 'vitest';

import { bucketIntake, pickResolution } from './intakeBuckets';
import type { DailyIntake } from '../../nutrition/api';

function makeDay(date: string, protein: number, calories: number): DailyIntake {
  return {
    date,
    total_protein: protein,
    total_carbs: 0,
    total_fat: 0,
    total_calories: calories,
    meal_count: 1,
  };
}

describe('pickResolution', () => {
  it('returns daily for one-week ranges', () => {
    expect(pickResolution('2026-04-01', '2026-04-07')).toBe('daily');
  });

  it('returns weekly for one-month ranges', () => {
    expect(pickResolution('2026-04-01', '2026-04-30')).toBe('weekly');
  });

  it('returns weekly for ninety-day ranges', () => {
    expect(pickResolution('2026-01-01', '2026-04-01')).toBe('weekly');
  });

  it('returns monthly for year-to-date ranges', () => {
    expect(pickResolution('2026-01-01', '2026-12-31')).toBe('monthly');
  });
});

describe('bucketIntake', () => {
  it('daily resolution: one bucket per day, in chronological order', () => {
    const days = [
      makeDay('2026-04-03', 60, 1800),
      makeDay('2026-04-01', 40, 1500),
      makeDay('2026-04-02', 50, 1700),
    ];
    const result = bucketIntake(days, 'daily', 'en-US');
    expect(result.map((b) => b.key)).toEqual([
      '2026-04-01',
      '2026-04-02',
      '2026-04-03',
    ]);
    expect(result.every((b) => b.bucket_days === 1)).toBe(true);
    expect(result[0].calories).toBe(1500);
  });

  it('weekly resolution: groups days into ISO weeks (Mon-Sun)', () => {
    // Apr 6 2026 is a Monday. The first bucket should cover Apr 6-12,
    // the second Apr 13-19. A stray Sunday Apr 5 falls into the prior week.
    const days = [
      makeDay('2026-04-05', 30, 1200), // Sun, week of Mar 30
      makeDay('2026-04-06', 40, 1400), // Mon, week of Apr 6
      makeDay('2026-04-12', 50, 1600), // Sun, week of Apr 6
      makeDay('2026-04-13', 60, 1800), // Mon, week of Apr 13
    ];
    const result = bucketIntake(days, 'weekly', 'en-US');
    expect(result).toHaveLength(3);
    // First bucket has only Apr 5; second bucket sums Apr 6 + Apr 12.
    expect(result[0].bucket_days).toBe(1);
    expect(result[1].bucket_days).toBe(2);
    expect(result[1].calories).toBe(1400 + 1600);
    expect(result[1].protein).toBe(40 + 50);
  });

  it('monthly resolution: groups days into calendar months', () => {
    const days = [
      makeDay('2026-01-15', 50, 1500),
      makeDay('2026-01-30', 60, 1600),
      makeDay('2026-02-02', 70, 1700),
    ];
    const result = bucketIntake(days, 'monthly', 'en-US');
    expect(result).toHaveLength(2);
    expect(result[0].key).toBe('2026-01-01');
    expect(result[0].bucket_days).toBe(2);
    expect(result[0].calories).toBe(3100);
    expect(result[1].key).toBe('2026-02-01');
    expect(result[1].bucket_days).toBe(1);
  });

  it('returns an empty array when given no days', () => {
    expect(bucketIntake([], 'daily', 'en-US')).toEqual([]);
    expect(bucketIntake([], 'weekly', 'en-US')).toEqual([]);
    expect(bucketIntake([], 'monthly', 'en-US')).toEqual([]);
  });
});
