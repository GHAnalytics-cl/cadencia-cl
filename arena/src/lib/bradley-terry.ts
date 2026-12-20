import type { WinnerChoice } from "./types";

export interface BradleyTerryDuel {
  modelA: string;
  modelB: string;
  winner: WinnerChoice;
}

export interface BradleyTerryEntry {
  modelId: string;
  elo: number | null;
  ci95: [number, number] | null;
  duels: number;
  wins: number;
  losses: number;
  ties: number;
}

export interface BradleyTerryOptions {
  modelIds?: string[];
  prior?: number;
  maxIter?: number;
  tol?: number;
  bootstrapSamples?: number;
  seed?: number;
}

/** Deterministic PRNG (Mulberry32) for reproducible bootstrap intervals. */
function createRng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}

function percentile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 1500;
  if (sorted.length === 1) return sorted[0];
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  if (lo === hi) return sorted[lo];
  const weight = idx - lo;
  return sorted[lo] * (1 - weight) + sorted[hi] * weight;
}

/**
 * Iterative Minorization-Maximization (MM) solver for Bradley-Terry ratings.
 * Uses a mild symmetric anchor prior against strength = 1.0 to guarantee
 * finite convergence even with disconnected graphs or 100% win rates.
 * Ratings are centered so the mean Elo across active models equals 1500.
 */
export function solveBradleyTerryPoint(
  activeIds: string[],
  duels: BradleyTerryDuel[],
  prior = 0.25,
  maxIter = 500,
  tol = 1e-9
): Map<string, number> {
  const k = activeIds.length;
  const result = new Map<string, number>();
  if (k === 0) return result;
  if (k === 1) {
    result.set(activeIds[0], 1500);
    return result;
  }

  const idxOf = new Map<string, number>();
  activeIds.forEach((id, i) => idxOf.set(id, i));

  // Sparse symmetric match counts and wins per player.
  const totalWins = new Float64Array(k);
  const pairCounts: Array<Map<number, number>> = Array.from(
    { length: k },
    () => new Map<number, number>()
  );

  for (const duel of duels) {
    const i = idxOf.get(duel.modelA);
    const j = idxOf.get(duel.modelB);
    if (i === undefined || j === undefined || i === j) continue;

    if (duel.winner === "a") {
      totalWins[i] += 1;
    } else if (duel.winner === "b") {
      totalWins[j] += 1;
    } else {
      totalWins[i] += 0.5;
      totalWins[j] += 0.5;
    }

    pairCounts[i].set(j, (pairCounts[i].get(j) ?? 0) + 1);
    pairCounts[j].set(i, (pairCounts[j].get(i) ?? 0) + 1);
  }

  const theta = new Float64Array(k);
  theta.fill(1.0);
  const nextTheta = new Float64Array(k);

  for (let iter = 0; iter < maxIter; iter++) {
    for (let i = 0; i < k; i++) {
      const w = totalWins[i] + prior;
      let denom = (2 * prior) / (theta[i] + 1.0);
      for (const [j, nij] of pairCounts[i].entries()) {
        denom += nij / (theta[i] + theta[j]);
      }
      nextTheta[i] = denom > 0 ? w / denom : 1.0;
    }

    // Center geometric mean of theta to 1.0 so mean(log10(theta)) === 0.
    let logSum = 0;
    for (let i = 0; i < k; i++) {
      logSum += Math.log(Math.max(nextTheta[i], 1e-12));
    }
    const geoScale = Math.exp(logSum / k);

    let maxDelta = 0;
    for (let i = 0; i < k; i++) {
      const normalized = Math.max(nextTheta[i] / geoScale, 1e-12);
      const delta = Math.abs(Math.log(normalized) - Math.log(theta[i]));
      if (delta > maxDelta) maxDelta = delta;
      theta[i] = normalized;
    }

    if (maxDelta < tol) break;
  }

  for (let i = 0; i < k; i++) {
    const elo = 1500 + 400 * Math.log10(theta[i]);
    result.set(activeIds[i], elo);
  }

  return result;
}

export function computeBradleyTerryElo(
  duels: BradleyTerryDuel[],
  options: BradleyTerryOptions = {}
): Map<string, BradleyTerryEntry> {
  const {
    modelIds = [],
    prior = 0.25,
    maxIter = 500,
    tol = 1e-9,
    bootstrapSamples = 400,
    seed = 2026,
  } = options;

  const allIds = new Set<string>(modelIds);
  const stats = new Map<
    string,
    { duels: number; wins: number; losses: number; ties: number }
  >();

  const ensureStat = (id: string) => {
    let s = stats.get(id);
    if (!s) {
      s = { duels: 0, wins: 0, losses: 0, ties: 0 };
      stats.set(id, s);
    }
    return s;
  };

  for (const id of allIds) {
    ensureStat(id);
  }

  const validDuels: BradleyTerryDuel[] = [];
  for (const duel of duels) {
    if (!duel.modelA || !duel.modelB || duel.modelA === duel.modelB) continue;
    allIds.add(duel.modelA);
    allIds.add(duel.modelB);
    validDuels.push(duel);

    const sa = ensureStat(duel.modelA);
    const sb = ensureStat(duel.modelB);
    sa.duels += 1;
    sb.duels += 1;

    if (duel.winner === "a") {
      sa.wins += 1;
      sb.losses += 1;
    } else if (duel.winner === "b") {
      sb.wins += 1;
      sa.losses += 1;
    } else {
      sa.ties += 1;
      sb.ties += 1;
    }
  }

  const activeIds = Array.from(allIds)
    .filter((id) => (stats.get(id)?.duels ?? 0) > 0)
    .sort();

  const entries = new Map<string, BradleyTerryEntry>();

  if (validDuels.length === 0 || activeIds.length < 2) {
    for (const id of allIds) {
      const s = ensureStat(id);
      entries.set(id, {
        modelId: id,
        elo: null,
        ci95: null,
        ...s,
      });
    }
    return entries;
  }

  const pointElo = solveBradleyTerryPoint(
    activeIds,
    validDuels,
    prior,
    maxIter,
    tol
  );

  // Deterministic bootstrap for 95% confidence intervals.
  const samplesByModel = new Map<string, number[]>();
  for (const id of activeIds) {
    samplesByModel.set(id, []);
  }

  if (bootstrapSamples > 0 && validDuels.length >= 2) {
    const rng = createRng(seed);
    const n = validDuels.length;
    const resample: BradleyTerryDuel[] = new Array(n);

    for (let b = 0; b < bootstrapSamples; b++) {
      for (let t = 0; t < n; t++) {
        resample[t] = validDuels[Math.floor(rng() * n)];
      }
      const boot = solveBradleyTerryPoint(
        activeIds,
        resample,
        prior,
        200,
        1e-7
      );
      for (const id of activeIds) {
        const val = boot.get(id);
        if (val !== undefined) {
          samplesByModel.get(id)!.push(val);
        }
      }
    }
  }

  for (const id of allIds) {
    const s = ensureStat(id);
    const eloVal = pointElo.get(id);
    if (eloVal === undefined) {
      entries.set(id, {
        modelId: id,
        elo: null,
        ci95: null,
        ...s,
      });
      continue;
    }

    const bootVals = samplesByModel.get(id) ?? [];
    let ci95: [number, number] | null = null;
    if (bootVals.length >= 20) {
      bootVals.sort((a, b) => a - b);
      ci95 = [
        round1(percentile(bootVals, 0.025)),
        round1(percentile(bootVals, 0.975)),
      ];
    }

    entries.set(id, {
      modelId: id,
      elo: round1(eloVal),
      ci95,
      ...s,
    });
  }

  return entries;
}

/** Wilson score 95% confidence interval for proportions (returned as 0..100 percentages). */
export function wilsonCI95(
  successes: number,
  total: number
): [number, number] | null {
  if (total <= 0) return null;
  const z = 1.959963984540054;
  const p = successes / total;
  const z2 = z * z;
  const denom = 1 + z2 / total;
  const center = (p + z2 / (2 * total)) / denom;
  const margin =
    (z * Math.sqrt((p * (1 - p) + z2 / (4 * total)) / total)) / denom;
  return [
    round1(Math.max(0, (center - margin) * 100)),
    round1(Math.min(100, (center + margin) * 100)),
  ];
}
