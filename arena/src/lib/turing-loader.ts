import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { wilsonCI95 } from "./bradley-terry";
import { countWords } from "./format";
import type {
  ResponseMetrics,
  TuringCorpusItem,
  TuringStats,
  TuringVoteRecord,
} from "./types";

export const DEFAULT_LOCAL_TURING_REL_PATH =
  "../datos/calibracion/bench_v5_humano_v2";

const KNOWN_IA_LABELS: Record<string, string> = {
  opus55_v5: "Claude Opus 5.5 + Skill v5.0",
  "bench5-opus55-v5": "Claude Opus 5.5 + Skill v5.0",
  opus55_v4: "Claude Opus 5.5 + Skill v4.0",
  astra63_v5: "GPT 6.3 Astra + Skill v5.0",
  "bench5-astra63-v5": "GPT 6.3 Astra + Skill v5.0",
  neon4_v5: "Gemini 4 Neon + Skill v5.0",
  "bench5-neon4-v5": "Gemini 4 Neon + Skill v5.0",
  gemma4_v5: "Gemma-4-26B-A4B + Skill v5.0",
  "bench5-gemma4-v5": "Gemma-4-26B-A4B + Skill v5.0",
  qwen38_v5: "Qwen3.8-27B + Skill v5.0",
  inkling2_v5: "Inkling-2-Mini + Skill v5.0",
};

function labelForAiModel(id: string): string {
  if (KNOWN_IA_LABELS[id]) return KNOWN_IA_LABELS[id];
  return id.replace(/[_-]+/g, " ");
}

function readJsonlRecords(filePath: string): Array<Record<string, unknown>> {
  if (!fs.existsSync(filePath)) return [];
  const raw = fs.readFileSync(filePath, "utf8");
  const out: Array<Record<string, unknown>> = [];
  for (const line of raw.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      out.push(JSON.parse(trimmed) as Record<string, unknown>);
    } catch {
      // Skip invalid lines cleanly.
    }
  }
  return out;
}

function extractYear(fecha: string | null): number | null {
  if (!fecha) return null;
  const match = fecha.match(/(19|20)\d{2}/);
  return match ? Number.parseInt(match[0], 10) : null;
}

function resolveLocalTuringDir(): string | null {
  const configured = process.env.CADENCIA_TURING_DIR?.trim();
  if (configured) {
    const resolved = path.resolve(configured);
    return fs.existsSync(resolved) ? resolved : null;
  }

  // Local dev convenience: check ../datos/calibracion/bench_v5_humano_v2 when running inside arena/
  const candidates = [
    path.resolve(process.cwd(), DEFAULT_LOCAL_TURING_REL_PATH),
    path.resolve(process.cwd(), "datos/calibracion/bench_v5_humano_v2"),
  ];
  for (const dir of candidates) {
    if (fs.existsSync(dir)) return dir;
  }
  return null;
}

function loadFromLocalDir(dir: string): TuringCorpusItem[] {
  const promptsPath = path.join(dir, "prompts.jsonl");
  const humanCleanPath = path.join(dir, "humano_limpio.jsonl");
  const humanFallbackPath = path.join(dir, "humano.jsonl");
  const humanPath = fs.existsSync(humanCleanPath)
    ? humanCleanPath
    : humanFallbackPath;

  if (!fs.existsSync(promptsPath) || !fs.existsSync(humanPath)) {
    return [];
  }

  const promptRows = readJsonlRecords(promptsPath);
  const humanRows = readJsonlRecords(humanPath);

  const humanById = new Map<string, string>();
  for (const h of humanRows) {
    const id = String(h.id ?? "");
    const text = String(h.output ?? h.texto ?? "").trim();
    if (id && text) humanById.set(id, text);
  }

  // Discover AI output files inside the Turing dir (e.g. opus55_v5.jsonl, gemma4_v5.jsonl, or ia/*.jsonl).
  const candidateAiFiles: Array<{ modelId: string; filePath: string }> = [];
  const skipPrefixes = ["prompts", "humano", "manifiesto", "diff", "bench_"];

  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isFile() && entry.name.endsWith(".jsonl")) {
      const base = entry.name.replace(/\.jsonl$/, "");
      if (skipPrefixes.some((p) => base.startsWith(p))) continue;
      if (/_p\d+$/i.test(base)) continue;
      candidateAiFiles.push({
        modelId: base,
        filePath: path.join(dir, entry.name),
      });
    } else if (entry.isDirectory() && entry.name === "ia") {
      const subDir = path.join(dir, "ia");
      for (const sub of fs.readdirSync(subDir, { withFileTypes: true })) {
        if (sub.isFile() && sub.name.endsWith(".jsonl")) {
          const base = sub.name.replace(/\.jsonl$/, "");
          candidateAiFiles.push({
            modelId: base,
            filePath: path.join(subDir, sub.name),
          });
        }
      }
    }
  }

  // Prioritize v5 models first if multiple exist.
  candidateAiFiles.sort((a, b) => {
    const aV5 = a.modelId.includes("v5") ? 0 : 1;
    const bV5 = b.modelId.includes("v5") ? 0 : 1;
    if (aV5 !== bV5) return aV5 - bV5;
    return a.modelId.localeCompare(b.modelId);
  });

  const items: TuringCorpusItem[] = [];
  for (const aiFile of candidateAiFiles) {
    const aiRows = readJsonlRecords(aiFile.filePath);
    const aiById = new Map<string, string>();
    for (const row of aiRows) {
      const id = String(row.id ?? "");
      const text = String(row.output ?? row.texto ?? "").trim();
      if (id && text) aiById.set(id, text);
    }

    for (const p of promptRows) {
      const id = String(p.id ?? "");
      const textoHumano = humanById.get(id);
      const textoIa = aiById.get(id);
      if (!id || !textoHumano || !textoIa) continue;

      const fecha = p.fecha_original ? String(p.fecha_original) : null;
      const anio =
        typeof p.anio_original === "number"
          ? p.anio_original
          : extractYear(fecha);

      items.push({
        id,
        categoria: String(p.categoria ?? "noticia"),
        pauta_system: String(p.system ?? ""),
        pauta_user: String(p.user ?? ""),
        texto_humano: textoHumano,
        fuente_original: String(p.fuente_original ?? "prensa_cl"),
        fecha_original: fecha,
        anio_original: anio,
        texto_ia: textoIa,
        modelo_ia: aiFile.modelId,
        modelo_ia_nombre: labelForAiModel(aiFile.modelId),
        metricas_humano: {
          palabras: countWords(textoHumano),
        },
        metricas_ia: {
          palabras: countWords(textoIa),
        },
      });
    }
  }

  return items;
}

interface SupabaseTuringRow {
  id: string;
  categoria: string;
  pauta_system: string;
  pauta_user: string;
  texto_humano: string;
  fuente_original: string;
  fecha_original: string | null;
  anio_original: number | null;
  texto_ia: string;
  modelo_ia: string;
  metricas_humano?: Partial<ResponseMetrics> | null;
  metricas_ia?: Partial<ResponseMetrics> | null;
}

async function loadFromSupabase(): Promise<TuringCorpusItem[] | null> {
  const url =
    process.env.SUPABASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() ||
    "";
  const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY?.trim() || "";
  if (!url || !serviceKey) return null;

  try {
    const res = await fetch(
      `${url.replace(/\/+$/, "")}/rest/v1/turing_items?activo=eq.true&select=id,categoria,pauta_system,pauta_user,texto_humano,fuente_original,fecha_original,anio_original,texto_ia,modelo_ia,metricas_humano,metricas_ia&limit=1000`,
      {
        headers: {
          apikey: serviceKey,
          Authorization: `Bearer ${serviceKey}`,
        },
        cache: "no-store",
      }
    );
    if (!res.ok) return null;
    const rows = (await res.json()) as SupabaseTuringRow[];
    return rows.map((row) => ({
      id: row.id,
      categoria: row.categoria,
      pauta_system: row.pauta_system ?? "",
      pauta_user: row.pauta_user,
      texto_humano: row.texto_humano,
      fuente_original: row.fuente_original,
      fecha_original: row.fecha_original,
      anio_original: row.anio_original ?? extractYear(row.fecha_original),
      texto_ia: row.texto_ia,
      modelo_ia: row.modelo_ia,
      modelo_ia_nombre: labelForAiModel(row.modelo_ia),
      metricas_humano: {
        ...(row.metricas_humano ?? {}),
        palabras:
          row.metricas_humano?.palabras ?? countWords(row.texto_humano),
      },
      metricas_ia: {
        ...(row.metricas_ia ?? {}),
        palabras: row.metricas_ia?.palabras ?? countWords(row.texto_ia),
      },
    }));
  } catch {
    return null;
  }
}

export async function loadPrivateTuringCorpus(): Promise<{
  source: "local-dir" | "supabase" | null;
  items: TuringCorpusItem[];
}> {
  const localDir = resolveLocalTuringDir();
  if (localDir) {
    const localItems = loadFromLocalDir(localDir);
    if (localItems.length > 0) {
      return { source: "local-dir", items: localItems };
    }
  }

  const supaItems = await loadFromSupabase();
  if (supaItems && supaItems.length > 0) {
    return { source: "supabase", items: supaItems };
  }

  return { source: null, items: [] };
}

export function selectNextTuringItem(
  items: TuringCorpusItem[],
  votes: TuringVoteRecord[],
  options: {
    sessionId?: string | null;
    excludePromptId?: string | null;
  } = {}
): { item: TuringCorpusItem; humanoSide: "a" | "b" } | null {
  if (items.length === 0) return null;

  const globalCounts = new Map<string, number>();
  const sessionSeen = new Set<string>();
  for (const v of votes) {
    const key = `${v.prompt_id}::${v.modelo_ia}`;
    globalCounts.set(key, (globalCounts.get(key) ?? 0) + 1);
    if (options.sessionId && v.session_id === options.sessionId) {
      sessionSeen.add(key);
    }
  }

  const scored = items.map((item) => {
    const key = `${item.id}::${item.modelo_ia}`;
    return {
      item,
      count: globalCounts.get(key) ?? 0,
      seen: sessionSeen.has(key),
      same: Boolean(options.excludePromptId && item.id === options.excludePromptId),
    };
  });

  const unseen = scored.filter((s) => !s.seen);
  const pool1 = unseen.length > 0 ? unseen : scored;
  const diff = pool1.filter((s) => !s.same);
  const pool2 = diff.length > 0 ? diff : pool1;
  pool2.sort((a, b) => a.count - b.count);

  const minCount = pool2[0].count;
  const bucket = pool2.filter((s) => s.count === minCount);
  const chosen = bucket[crypto.randomInt(bucket.length)].item;
  const humanoSide: "a" | "b" = crypto.randomInt(2) === 0 ? "a" : "b";

  return { item: chosen, humanoSide };
}

export function computeTuringStats(votes: TuringVoteRecord[]): TuringStats {
  const n = votes.length;
  if (n === 0) {
    return {
      total_votos: 0,
      evasion_turing_pct: null,
      evasion_ci95: null,
      paridad_editorial_pct: null,
      paridad_ci95: null,
      humano_identificado_pct: null,
      empate_identidad_pct: null,
      por_categoria: [],
    };
  }

  let evasion = 0;
  let paridad = 0;
  let identificado = 0;
  let empateId = 0;

  const byCat = new Map<
    string,
    { n: number; evasion: number; paridad: number }
  >();

  for (const v of votes) {
    const evaded = v.cual_es_humano !== v.humano_side;
    const parity = v.ganador !== v.humano_side;
    if (evaded) evasion += 1;
    else identificado += 1;
    if (v.cual_es_humano === "empate") empateId += 1;
    if (parity) paridad += 1;

    const cur = byCat.get(v.categoria) ?? { n: 0, evasion: 0, paridad: 0 };
    cur.n += 1;
    if (evaded) cur.evasion += 1;
    if (parity) cur.paridad += 1;
    byCat.set(v.categoria, cur);
  }

  const round1 = (x: number) => Math.round(x * 10) / 10;

  return {
    total_votos: n,
    evasion_turing_pct: round1((evasion / n) * 100),
    evasion_ci95: wilsonCI95(evasion, n),
    paridad_editorial_pct: round1((paridad / n) * 100),
    paridad_ci95: wilsonCI95(paridad, n),
    humano_identificado_pct: round1((identificado / n) * 100),
    empate_identidad_pct: round1((empateId / n) * 100),
    por_categoria: Array.from(byCat.entries())
      .map(([categoria, stat]) => ({
        categoria,
        n: stat.n,
        evasion_turing_pct: round1((stat.evasion / stat.n) * 100),
        paridad_editorial_pct: round1((stat.paridad / stat.n) * 100),
      }))
      .sort((a, b) => a.categoria.localeCompare(b.categoria)),
  };
}
