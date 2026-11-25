/** % change curr vs prev (undefined-safe). */
export function pctChange(curr: number, prev: number): number {
  if (!prev) return curr ? 100 : 0;
  return ((curr - prev) / prev) * 100;
}

/** week-over-week from a daily series (last 7 vs the 7 before). */
export function weekOverWeek(daily: number[]): { curr: number; prev: number; delta: number } {
  const curr = daily.slice(-7).reduce((a, b) => a + b, 0);
  const prev = daily.slice(-14, -7).reduce((a, b) => a + b, 0);
  return { curr, prev, delta: pctChange(curr, prev) };
}

export const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
