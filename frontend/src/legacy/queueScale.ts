export type DistributionScale = { min: number; positiveMin: number; max: number; zeroBucket: boolean };

/** Fixed to the discovery pool, never recomputed from the filtered subset. */
export function distributionScale(values: (number | null)[], zeroBucket: boolean, fixedMax?: number): DistributionScale {
  const positive = values.filter((value): value is number => value !== null && value > 0);
  const positiveMin = Math.min(1, ...positive);
  const min = zeroBucket ? 0 : positive.length ? Math.min(...positive) : 1;
  const start = zeroBucket ? positiveMin : min;
  const maximum = fixedMax ?? Math.max(1, ...positive);
  return { min, positiveMin: start, max: maximum > start ? maximum : zeroBucket ? start * 10 : start + 1, zeroBucket };
}

export function positivePosition(value: number, scale: DistributionScale) {
  return Math.max(0, Math.min(1, Math.log(Math.max(value, scale.positiveMin) / scale.positiveMin) / Math.log(scale.max / scale.positiveMin)));
}

export function positiveValue(position: number, scale: DistributionScale) {
  return scale.positiveMin * Math.pow(scale.max / scale.positiveMin, Math.max(0, Math.min(1, position)));
}

export function distributionCounts(values: (number | null)[], scale: DistributionScale, bins = 12) {
  const counts = Array<number>(bins).fill(0);
  let zero = 0, unknown = 0;
  for (const value of values) {
    if (value === null) unknown++;
    else if (value === 0) zero++;
    else counts[Math.min(bins - 1, Math.floor(positivePosition(value, scale) * bins))]++;
  }
  return { counts, zero, unknown };
}
