import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import type { ArenaVoteRecord, TuringVoteRecord } from "./types";

export type StorageBackend = "supabase" | "local-jsonl";

interface SupabaseConfig {
  url: string;
  serviceKey: string;
}

function getSupabaseConfig(): SupabaseConfig | null {
  const url =
    process.env.SUPABASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() ||
    "";
  const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY?.trim() || "";
  if (!url || !serviceKey) return null;
  return {
    url: url.replace(/\/+$/, ""),
    serviceKey,
  };
}

export function getStorageBackend(): StorageBackend {
  return getSupabaseConfig() ? "supabase" : "local-jsonl";
}

function getLocalDataDir(): string {
  if (process.env.CADENCIA_DATA_DIR?.trim()) {
    return path.resolve(process.env.CADENCIA_DATA_DIR.trim());
  }
  return path.join(process.cwd(), ".data");
}

function readJsonlFile<T>(filePath: string): T[] {
  if (!fs.existsSync(filePath)) return [];
  const raw = fs.readFileSync(filePath, "utf8");
  const rows: T[] = [];
  for (const line of raw.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      rows.push(JSON.parse(trimmed) as T);
    } catch {
      // Ignore malformed trailing lines safely.
    }
  }
  return rows;
}

function appendJsonlFile(filePath: string, row: unknown): void {
  const dir = path.dirname(filePath);
  fs.mkdirSync(dir, { recursive: true });
  fs.appendFileSync(filePath, `${JSON.stringify(row)}\n`, "utf8");
}

async function supabaseFetch<T>(
  cfg: SupabaseConfig,
  endpoint: string,
  init?: RequestInit
): Promise<T> {
  const res = await fetch(`${cfg.url}/rest/v1/${endpoint}`, {
    ...init,
    headers: {
      apikey: cfg.serviceKey,
      Authorization: `Bearer ${cfg.serviceKey}`,
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`Supabase REST error ${res.status}: ${body.slice(0, 300)}`);
  }

  return (await res.json()) as T;
}

export async function listArenaVotes(): Promise<ArenaVoteRecord[]> {
  const cfg = getSupabaseConfig();
  if (cfg) {
    return supabaseFetch<ArenaVoteRecord[]>(
      cfg,
      "arena_votes?select=id,created_at,session_id,prompt_id,categoria,modelo_a,modelo_b,ganador,mas_humano,comentario&order=created_at.asc&limit=50000"
    );
  }
  const filePath = path.join(getLocalDataDir(), "votes.jsonl");
  return readJsonlFile<ArenaVoteRecord>(filePath);
}

export async function saveArenaVote(
  input: Omit<ArenaVoteRecord, "id" | "created_at">
): Promise<{ record: ArenaVoteRecord; backend: StorageBackend }> {
  const cfg = getSupabaseConfig();
  if (cfg) {
    const inserted = await supabaseFetch<ArenaVoteRecord[]>(cfg, "arena_votes", {
      method: "POST",
      headers: { Prefer: "return=representation" },
      body: JSON.stringify(input),
    });
    const record = inserted[0];
    if (!record) {
      throw new Error("Supabase no devolvió el voto insertado.");
    }
    return { record, backend: "supabase" };
  }

  const record: ArenaVoteRecord = {
    id: crypto.randomUUID(),
    created_at: new Date().toISOString(),
    ...input,
  };
  const filePath = path.join(getLocalDataDir(), "votes.jsonl");
  appendJsonlFile(filePath, record);
  return { record, backend: "local-jsonl" };
}

export async function listTuringVotes(): Promise<TuringVoteRecord[]> {
  const cfg = getSupabaseConfig();
  if (cfg) {
    return supabaseFetch<TuringVoteRecord[]>(
      cfg,
      "turing_votes?select=id,created_at,session_id,prompt_id,categoria,modelo_a,modelo_b,humano_side,fuente_humana,anio_humano,modelo_ia,ganador,cual_es_humano,comentario&order=created_at.asc&limit=50000"
    );
  }
  const filePath = path.join(getLocalDataDir(), "turing_votes.jsonl");
  return readJsonlFile<TuringVoteRecord>(filePath);
}

export async function saveTuringVote(
  input: Omit<TuringVoteRecord, "id" | "created_at">
): Promise<{ record: TuringVoteRecord; backend: StorageBackend }> {
  const cfg = getSupabaseConfig();
  if (cfg) {
    const inserted = await supabaseFetch<TuringVoteRecord[]>(
      cfg,
      "turing_votes",
      {
        method: "POST",
        headers: { Prefer: "return=representation" },
        body: JSON.stringify(input),
      }
    );
    const record = inserted[0];
    if (!record) {
      throw new Error("Supabase no devolvió el voto Turing insertado.");
    }
    return { record, backend: "supabase" };
  }

  const record: TuringVoteRecord = {
    id: crypto.randomUUID(),
    created_at: new Date().toISOString(),
    ...input,
  };
  const filePath = path.join(getLocalDataDir(), "turing_votes.jsonl");
  appendJsonlFile(filePath, record);
  return { record, backend: "local-jsonl" };
}

export interface ExportVoteRow {
  id: string;
  created_at: string;
  session_id: string;
  prompt_id: string;
  categoria: string;
  modelo_a: string;
  modelo_b: string;
  ganador: "a" | "b" | "empate";
  mas_humano: "a" | "b" | "empate" | null;
  modo: "arena" | "turing";
  cual_es_humano: "a" | "b" | "empate" | null;
  humano_side: "a" | "b" | null;
  fuente_humana?: string | null;
  anio_humano?: number | null;
  modelo_ia?: string | null;
  comentario: string | null;
}

/**
 * Formats votes as JSONL 100% compatible with scripts/correlacion_arena.py.
 */
export function buildExportRows(
  arenaVotes: ArenaVoteRecord[],
  turingVotes: TuringVoteRecord[]
): ExportVoteRow[] {
  const rows: ExportVoteRow[] = [];

  for (const v of arenaVotes) {
    rows.push({
      id: v.id,
      created_at: v.created_at,
      session_id: v.session_id,
      prompt_id: v.prompt_id,
      categoria: v.categoria,
      modelo_a: v.modelo_a,
      modelo_b: v.modelo_b,
      ganador: v.ganador,
      mas_humano: v.mas_humano ?? null,
      modo: "arena",
      cual_es_humano: null,
      humano_side: null,
      comentario: v.comentario ?? null,
    });
  }

  for (const v of turingVotes) {
    rows.push({
      id: v.id,
      created_at: v.created_at,
      session_id: v.session_id,
      prompt_id: v.prompt_id,
      categoria: v.categoria,
      modelo_a: v.modelo_a,
      modelo_b: v.modelo_b,
      ganador: v.ganador,
      mas_humano: v.cual_es_humano,
      modo: "turing",
      cual_es_humano: v.cual_es_humano,
      humano_side: v.humano_side,
      fuente_humana: v.fuente_humana ?? null,
      anio_humano: v.anio_humano ?? null,
      modelo_ia: v.modelo_ia,
      comentario: v.comentario ?? null,
    });
  }

  rows.sort((a, b) => a.created_at.localeCompare(b.created_at));
  return rows;
}

export function formatExportJsonl(
  arenaVotes: ArenaVoteRecord[],
  turingVotes: TuringVoteRecord[]
): string {
  const rows = buildExportRows(arenaVotes, turingVotes);
  if (rows.length === 0) return "";
  return `${rows.map((r) => JSON.stringify(r)).join("\n")}\n`;
}
