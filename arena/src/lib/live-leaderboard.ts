import {
  computeBradleyTerryElo,
  type BradleyTerryDuel,
} from "./bradley-terry";
import { loadLeaderboardSnapshot } from "./corpus-loader";
import {
  getStorageBackend,
  listArenaVotes,
  listTuringVotes,
} from "./storage";
import type { LiveLeaderboardModel, LiveLeaderboardResponse } from "./types";

export async function buildLiveLeaderboard(): Promise<LiveLeaderboardResponse> {
  const snapshot = loadLeaderboardSnapshot();
  const [arenaVotes, turingVotes] = await Promise.all([
    listArenaVotes(),
    listTuringVotes(),
  ]);

  const modelIds = snapshot.modelos.map((m) => m.id);

  const arenaDuels: BradleyTerryDuel[] = arenaVotes.map((v) => ({
    modelA: v.modelo_a,
    modelB: v.modelo_b,
    winner: v.ganador,
  }));

  const judgeDuels: BradleyTerryDuel[] = snapshot.duelos_llm.map((d) => ({
    modelA: d.modelo_a,
    modelB: d.modelo_b,
    winner: d.ganador,
  }));

  const arenaRatings = computeBradleyTerryElo(arenaDuels, {
    modelIds,
    prior: 0.25,
    bootstrapSamples: arenaDuels.length >= 2 ? 300 : 0,
    seed: 2026,
  });

  const combinedRatings =
    arenaDuels.length > 0
      ? computeBradleyTerryElo([...judgeDuels, ...arenaDuels], {
          modelIds,
          prior: 0.25,
          bootstrapSamples: 300,
          seed: 2026,
        })
      : null;

  const modelos: LiveLeaderboardModel[] = snapshot.modelos.map((m) => {
    const arena = arenaRatings.get(m.id);
    const comb = combinedRatings?.get(m.id);

    return {
      ...m,
      elo_arena: arena?.elo ?? null,
      elo_arena_ci95: arena?.ci95 ?? null,
      duelos_arena: arena?.duels ?? 0,
      wins_arena: arena?.wins ?? 0,
      losses_arena: arena?.losses ?? 0,
      ties_arena: arena?.ties ?? 0,
      elo_combinado: comb ? comb.elo : m.elo_bt,
      elo_combinado_ci95: comb ? comb.ci95 : m.elo_ci95,
      duelos_combinado: comb ? comb.duels : m.duelos_n,
      wins_combinado: comb ? comb.wins : m.victorias,
      losses_combinado: comb ? comb.losses : m.derrotas,
      ties_combinado: comb ? comb.ties : m.empates,
    };
  });

  return {
    version: snapshot.version,
    generado_en: snapshot.generado_en,
    revisor_version: snapshot.revisor_version,
    n_prompts: snapshot.n_prompts,
    generos: snapshot.generos,
    almacenamiento: getStorageBackend(),
    votos_arena: arenaVotes.length,
    votos_turing: turingVotes.length,
    duelos_jueces_total: snapshot.duelos_llm.length,
    fast_detectgpt_ref: snapshot.fast_detectgpt_ref ?? null,
    track_b_v2: snapshot.track_b_v2 ?? null,
    correlacion_elo_vs_metricas: snapshot.correlacion_elo_vs_metricas ?? null,
    modelos,
  };
}
