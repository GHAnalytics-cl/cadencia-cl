import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { sealMatchPayload, unsealMatchPayload } from "../match-token.ts";
import {
  formatExportJsonl,
  listArenaVotes,
  listTuringVotes,
  saveArenaVote,
  saveTuringVote,
} from "../storage.ts";

describe("Local JSONL storage & export compatibility", () => {
  let tmpDir = "";
  const prevDataDir = process.env.CADENCIA_DATA_DIR;
  const prevSupaUrl = process.env.SUPABASE_URL;
  const prevSupaKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  beforeEach(() => {
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "cadencia-arena-test-"));
    process.env.CADENCIA_DATA_DIR = tmpDir;
    delete process.env.SUPABASE_URL;
    delete process.env.SUPABASE_SERVICE_ROLE_KEY;
  });

  afterEach(() => {
    if (prevDataDir !== undefined) process.env.CADENCIA_DATA_DIR = prevDataDir;
    else delete process.env.CADENCIA_DATA_DIR;
    if (prevSupaUrl !== undefined) process.env.SUPABASE_URL = prevSupaUrl;
    if (prevSupaKey !== undefined)
      process.env.SUPABASE_SERVICE_ROLE_KEY = prevSupaKey;
    fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  it("persists arena and turing votes and exports JSONL matching scripts/correlacion_arena.py", async () => {
    const savedArena = await saveArenaVote({
      session_id: "ses-1",
      prompt_id: "ood-columna-01",
      categoria: "columna",
      modelo_a: "bench5-opus55-v5",
      modelo_b: "bench5-gemma4-v5",
      ganador: "a",
      mas_humano: "a",
      comentario: "Mejor cierre sin moraleja",
    });
    assert.equal(savedArena.backend, "local-jsonl");

    const savedTuring = await saveTuringVote({
      session_id: "ses-1",
      prompt_id: "t2-noticia-01",
      categoria: "noticia",
      modelo_a: "humano_pre2022",
      modelo_b: "opus55_v5",
      humano_side: "a",
      fuente_humana: "latercera",
      anio_humano: 2021,
      modelo_ia: "opus55_v5",
      ganador: "b",
      cual_es_humano: "empate",
      comentario: null,
    });
    assert.equal(savedTuring.backend, "local-jsonl");

    const arenaVotes = await listArenaVotes();
    const turingVotes = await listTuringVotes();
    assert.equal(arenaVotes.length, 1);
    assert.equal(turingVotes.length, 1);

    const jsonl = formatExportJsonl(arenaVotes, turingVotes);
    const lines = jsonl
      .trim()
      .split("\n")
      .map((l) => JSON.parse(l) as Record<string, unknown>);
    assert.equal(lines.length, 2);

    const arenaRow = lines.find((r) => r.modo === "arena")!;
    assert.equal(arenaRow.prompt_id, "ood-columna-01");
    assert.equal(arenaRow.modelo_a, "bench5-opus55-v5");
    assert.equal(arenaRow.modelo_b, "bench5-gemma4-v5");
    assert.equal(arenaRow.ganador, "a");
    assert.equal(arenaRow.mas_humano, "a");
    assert.equal(arenaRow.cual_es_humano, null);
    assert.equal(arenaRow.humano_side, null);

    const turingRow = lines.find((r) => r.modo === "turing")!;
    assert.equal(turingRow.prompt_id, "t2-noticia-01");
    assert.equal(turingRow.ganador, "b");
    assert.equal(turingRow.cual_es_humano, "empate");
    assert.equal(turingRow.humano_side, "a");
  });

  it("seals and unseals blind match tokens safely", () => {
    const token = sealMatchPayload({
      kind: "arena",
      prompt_id: "ood-columna-01",
      modelo_a: "bench5-opus55-v5",
      modelo_b: "bench5-gemma4-v5",
    });
    assert.ok(!token.includes("opus55"), "Token must not expose model name");
    const unsealed = unsealMatchPayload<{ modelo_a: string }>(token);
    assert.equal(unsealed?.modelo_a, "bench5-opus55-v5");
    assert.equal(unsealMatchPayload(`${token}tampered`), null);
  });
});
