import fs from "node:fs";
import path from "node:path";
import bundledCorpus from "@/data/arena_corpus.json";
import bundledLeaderboard from "@/data/leaderboard.json";
import { countWords, formatGenre } from "./format";
import type {
  ArenaPrompt,
  BaseJudgeDuel,
  CategoryScore,
  CorpusModelMeta,
  CorpusSnapshot,
  GenreInfo,
  LeaderboardModel,
  LeaderboardSnapshot,
  League,
  ModelResponseItem,
} from "./types";

function readFreshJson<T>(relativePath: string, fallback: T): T {
  const candidates = [
    path.join(process.cwd(), relativePath),
    path.join(process.cwd(), "arena", relativePath),
  ];
  for (const candidate of candidates) {
    try {
      if (fs.existsSync(candidate)) {
        const raw = fs.readFileSync(candidate, "utf8");
        return JSON.parse(raw) as T;
      }
    } catch {
      // Fall back to statically bundled snapshot.
    }
  }
  return fallback;
}

function asLeague(value: unknown): League {
  return value === "frontier" ? "frontier" : "local";
}

function asNumberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asCi95(value: unknown): [number, number] | null {
  if (
    Array.isArray(value) &&
    value.length === 2 &&
    typeof value[0] === "number" &&
    typeof value[1] === "number" &&
    Number.isFinite(value[0]) &&
    Number.isFinite(value[1])
  ) {
    return [value[0], value[1]];
  }
  return null;
}

type RawRecord = Record<string, unknown>;

export function loadLeaderboardSnapshot(): LeaderboardSnapshot {
  const raw = readFreshJson<RawRecord>(
    "src/data/leaderboard.json",
    bundledLeaderboard as unknown as RawRecord
  );

  const rawGeneros = Array.isArray(raw.generos) ? (raw.generos as RawRecord[]) : [];
  const generos: GenreInfo[] = rawGeneros.map((g) => ({
    id: String(g.id ?? ""),
    etiqueta: String(g.etiqueta ?? formatGenre(String(g.id ?? ""))),
    n_prompts: typeof g.n_prompts === "number" ? g.n_prompts : 0,
  }));

  const rawModelos = Array.isArray(raw.modelos) ? (raw.modelos as RawRecord[]) : [];
  const modelos: LeaderboardModel[] = rawModelos.map((m) => {
    const rawCats =
      m.por_categoria && typeof m.por_categoria === "object"
        ? (m.por_categoria as Record<string, RawRecord>)
        : {};
    const por_categoria: Record<string, CategoryScore> = {};
    for (const [catId, cat] of Object.entries(rawCats)) {
      por_categoria[catId] = {
        categoria: catId,
        n: typeof cat.n === "number" ? cat.n : 0,
        nota_revisor: asNumberOrNull(cat.nota_revisor),
        aprobados_pct: asNumberOrNull(cat.aprobados_pct),
        bloqueantes_pct: asNumberOrNull(cat.bloqueantes_pct),
        slopbench_cl: asNumberOrNull(cat.slopbench_cl),
        ia_ismos_1k: asNumberOrNull(cat.ia_ismos_1k),
        burstiness_cv: asNumberOrNull(cat.burstiness_cv),
        hechos_cobertura: asNumberOrNull(cat.hechos_cobertura),
        fidelidad_alertas: asNumberOrNull(cat.fidelidad_alertas),
        flags_plantilla: asNumberOrNull(cat.flags_plantilla),
        duelos_n: typeof cat.duelos_n === "number" ? cat.duelos_n : 0,
        victorias: typeof cat.victorias === "number" ? cat.victorias : 0,
        derrotas: typeof cat.derrotas === "number" ? cat.derrotas : 0,
        empates: typeof cat.empates === "number" ? cat.empates : 0,
        tasa_victoria_pct: asNumberOrNull(cat.tasa_victoria_pct),
      };
    }

    return {
      id: String(m.id ?? ""),
      nombre: String(m.nombre ?? m.id ?? ""),
      familia: String(m.familia ?? m.nombre ?? ""),
      liga: asLeague(m.liga),
      skill_version: String(m.skill_version ?? ""),
      tamano: String(m.tamano ?? ""),
      puesto_global: asNumberOrNull(m.puesto_global),
      puesto_liga: asNumberOrNull(m.puesto_liga),
      elo_bt: asNumberOrNull(m.elo_bt),
      elo_ci95: asCi95(m.elo_ci95),
      duelos_n: typeof m.duelos_n === "number" ? m.duelos_n : 0,
      victorias: typeof m.victorias === "number" ? m.victorias : 0,
      derrotas: typeof m.derrotas === "number" ? m.derrotas : 0,
      empates: typeof m.empates === "number" ? m.empates : 0,
      tasa_victoria_pct: asNumberOrNull(m.tasa_victoria_pct),
      nota_revisor: asNumberOrNull(m.nota_revisor),
      aprobados_pct: asNumberOrNull(m.aprobados_pct),
      bloqueantes_pct: asNumberOrNull(m.bloqueantes_pct),
      prob_humano: asNumberOrNull(m.prob_humano),
      slopbench_cl: asNumberOrNull(m.slopbench_cl),
      ia_ismos_1k: asNumberOrNull(m.ia_ismos_1k),
      burstiness_cv: asNumberOrNull(m.burstiness_cv),
      mtld: asNumberOrNull(m.mtld),
      flags_plantilla: asNumberOrNull(m.flags_plantilla),
      tautologia_noticias: asNumberOrNull(m.tautologia_noticias),
      rep_4gramas_pct: asNumberOrNull(m.rep_4gramas_pct),
      atribucion_prensa_ratio: asNumberOrNull(m.atribucion_prensa_ratio),
      z_dist_corpus_cl: asNumberOrNull(m.z_dist_corpus_cl),
      hechos_cobertura: asNumberOrNull(m.hechos_cobertura),
      fidelidad_alertas: asNumberOrNull(m.fidelidad_alertas),
      fast_detectgpt_media: asNumberOrNull(m.fast_detectgpt_media),
      fast_detectgpt_mediana: asNumberOrNull(m.fast_detectgpt_mediana),
      fast_detectgpt_p90_pct: asNumberOrNull(m.fast_detectgpt_p90_pct),
      fast_detectgpt_n: asNumberOrNull(m.fast_detectgpt_n),
      por_categoria,
    };
  });

  const rawDuels = Array.isArray(raw.duelos_llm)
    ? (raw.duelos_llm as RawRecord[])
    : [];
  const duelos_llm: BaseJudgeDuel[] = rawDuels
    .map((d): BaseJudgeDuel | null => {
      const ganador = d.ganador;
      if (ganador !== "a" && ganador !== "b" && ganador !== "empate") {
        return null;
      }
      return {
        prompt_id: String(d.prompt_id ?? ""),
        categoria: d.categoria ? String(d.categoria) : undefined,
        modelo_a: String(d.modelo_a ?? ""),
        modelo_b: String(d.modelo_b ?? ""),
        ganador,
        juez: d.juez ? String(d.juez) : null,
      };
    })
    .filter((d): d is BaseJudgeDuel => d !== null);

  return {
    version: String(raw.version ?? "arena-leaderboard/1.0"),
    generado_en: String(raw.generado_en ?? new Date().toISOString()),
    revisor_version: String(raw.revisor_version ?? "revisar-cl/5.0.0"),
    n_prompts: typeof raw.n_prompts === "number" ? raw.n_prompts : 40,
    generos,
    modelos,
    duelos_llm,
    fast_detectgpt_ref:
      (raw.fast_detectgpt_ref as LeaderboardSnapshot["fast_detectgpt_ref"]) ??
      null,
    track_b_v2:
      (raw.track_b_v2 as LeaderboardSnapshot["track_b_v2"]) ?? null,
    correlacion_elo_vs_metricas:
      (raw.correlacion_elo_vs_metricas as LeaderboardSnapshot["correlacion_elo_vs_metricas"]) ??
      null,
  };
}

export function loadCorpusSnapshot(): CorpusSnapshot {
  const raw = readFreshJson<RawRecord>(
    "src/data/arena_corpus.json",
    bundledCorpus as unknown as RawRecord
  );

  const rawGeneros = Array.isArray(raw.generos) ? (raw.generos as RawRecord[]) : [];
  const generos: GenreInfo[] = rawGeneros.map((g) => ({
    id: String(g.id ?? ""),
    etiqueta: String(g.etiqueta ?? formatGenre(String(g.id ?? ""))),
    n_prompts: typeof g.n_prompts === "number" ? g.n_prompts : 0,
  }));

  const rawModelos = Array.isArray(raw.modelos) ? (raw.modelos as RawRecord[]) : [];
  const modelos: Record<string, CorpusModelMeta> = {};
  const modeloLista: CorpusModelMeta[] = [];

  for (const m of rawModelos) {
    const meta: CorpusModelMeta = {
      id: String(m.id ?? ""),
      nombre: String(m.nombre ?? m.id ?? ""),
      familia: String(m.familia ?? m.nombre ?? ""),
      liga: asLeague(m.liga),
      skill_version: String(m.skill_version ?? ""),
      tamano: String(m.tamano ?? ""),
    };
    modelos[meta.id] = meta;
    modeloLista.push(meta);
  }

  const rawPrompts = Array.isArray(raw.prompts) ? (raw.prompts as RawRecord[]) : [];
  const prompts: ArenaPrompt[] = rawPrompts.map((p) => {
    const categoria = String(p.categoria ?? "");
    const restr =
      p.restricciones && typeof p.restricciones === "object"
        ? (p.restricciones as RawRecord)
        : {};
    return {
      id: String(p.id ?? ""),
      categoria,
      etiqueta_categoria: String(
        p.etiqueta_categoria ?? formatGenre(categoria)
      ),
      system: String(p.system ?? ""),
      user: String(p.user ?? ""),
      restricciones: {
        min_palabras: asNumberOrNull(restr.min_palabras),
        max_palabras: asNumberOrNull(restr.max_palabras),
        formato_json: Boolean(restr.formato_json),
        permitir_markdown: Boolean(restr.permitir_markdown),
      },
    };
  });

  const rawRespuestas =
    raw.respuestas && typeof raw.respuestas === "object"
      ? (raw.respuestas as Record<string, Record<string, RawRecord>>)
      : {};
  const respuestas: Record<string, Record<string, ModelResponseItem>> = {};

  for (const [promptId, byModel] of Object.entries(rawRespuestas)) {
    respuestas[promptId] = {};
    for (const [modelId, item] of Object.entries(byModel)) {
      const texto = String(item.texto ?? "");
      respuestas[promptId][modelId] = {
        prompt_id: promptId,
        modelo_id: modelId,
        texto,
        metricas: {
          nota_revisor: asNumberOrNull(item.nota_revisor),
          veredicto: item.veredicto ? String(item.veredicto) : null,
          prob_humano: asNumberOrNull(item.prob_humano),
          slopbench_cl: asNumberOrNull(item.slopbench_cl),
          ia_ismos_1k: asNumberOrNull(item.ia_ismos_1k),
          burstiness_cv: asNumberOrNull(item.burstiness_cv),
          mtld: asNumberOrNull(item.mtld),
          hechos_cobertura: asNumberOrNull(item.hechos_cobertura),
          fidelidad_alertas: asNumberOrNull(item.fidelidad_alertas),
          bloqueantes: Array.isArray(item.bloqueantes)
            ? item.bloqueantes.map(String)
            : [],
          plantilla_flags: Array.isArray(item.plantilla_flags)
            ? item.plantilla_flags.map(String)
            : [],
          palabras:
            typeof item.palabras === "number" ? item.palabras : countWords(texto),
        },
      };
    }
  }

  return {
    version: String(raw.version ?? "arena-corpus/1.0"),
    generado_en: String(raw.generado_en ?? new Date().toISOString()),
    revisor_version: String(raw.revisor_version ?? "revisar-cl/5.0.0"),
    n_prompts: typeof raw.n_prompts === "number" ? raw.n_prompts : prompts.length,
    generos,
    modelos,
    modeloLista,
    prompts,
    respuestas,
  };
}
