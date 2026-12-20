import { NextRequest, NextResponse } from "next/server";
import { loadLeaderboardSnapshot } from "@/lib/corpus-loader";
import { countWords } from "@/lib/format";
import { sealMatchPayload } from "@/lib/match-token";
import { listTuringVotes } from "@/lib/storage";
import {
  computeTuringStats,
  DEFAULT_LOCAL_TURING_REL_PATH,
  loadPrivateTuringCorpus,
  selectNextTuringItem,
} from "@/lib/turing-loader";
import type { ResponseMetrics, TuringMatchResponse } from "@/lib/types";

export const dynamic = "force-dynamic";

export interface SealedTuringMatch {
  kind: "turing";
  prompt_id: string;
  categoria: string;
  humano_side: "a" | "b";
  fuente_humana: string;
  anio_humano: number | null;
  modelo_ia: string;
  modelo_ia_nombre: string;
  metricas_humano: Partial<ResponseMetrics>;
  metricas_ia: Partial<ResponseMetrics>;
}

export async function GET(request: NextRequest) {
  try {
    const searchParams = request.nextUrl.searchParams;
    const sessionId = searchParams.get("session_id");
    const excludePromptId = searchParams.get("exclude_prompt_id");

    const [{ source, items }, votes] = await Promise.all([
      loadPrivateTuringCorpus(),
      listTuringVotes(),
    ]);

    const stats = computeTuringStats(votes);
    const snapshot = loadLeaderboardSnapshot();

    if (!source || items.length === 0) {
      const response: TuringMatchResponse = {
        available: false,
        track_b_v2: snapshot.track_b_v2 ?? null,
        setup_hint: {
          env_var: "CADENCIA_TURING_DIR",
          default_local_path: DEFAULT_LOCAL_TURING_REL_PATH,
          supabase_table: "turing_items",
          track_b_v2: snapshot.track_b_v2 ?? null,
        },
        stats,
      };
      return NextResponse.json(response, {
        headers: { "Cache-Control": "no-store" },
      });
    }

    const picked = selectNextTuringItem(items, votes, {
      sessionId,
      excludePromptId,
    });

    if (!picked) {
      return NextResponse.json(
        { error: "No hay ítems activos disponibles para el Test de Turing." },
        { status: 404 }
      );
    }

    const { item, humanoSide } = picked;
    const textoA = humanoSide === "a" ? item.texto_humano : item.texto_ia;
    const textoB = humanoSide === "b" ? item.texto_humano : item.texto_ia;

    const match_token = sealMatchPayload<SealedTuringMatch>({
      kind: "turing",
      prompt_id: item.id,
      categoria: item.categoria,
      humano_side: humanoSide,
      fuente_humana: item.fuente_original,
      anio_humano: item.anio_original,
      modelo_ia: item.modelo_ia,
      modelo_ia_nombre: item.modelo_ia_nombre,
      metricas_humano: item.metricas_humano,
      metricas_ia: item.metricas_ia,
    });

    const response: TuringMatchResponse = {
      available: true,
      source,
      total_items: items.length,
      track_b_v2: snapshot.track_b_v2 ?? null,
      match: {
        match_token,
        prompt_id: item.id,
        categoria: item.categoria,
        pauta_system: item.pauta_system,
        pauta_user: item.pauta_user,
        lado_a: {
          texto: textoA,
          palabras: countWords(textoA),
        },
        lado_b: {
          texto: textoB,
          palabras: countWords(textoB),
        },
      },
      stats,
    };

    return NextResponse.json(response, {
      headers: { "Cache-Control": "no-store" },
    });
  } catch (err) {
    const message =
      err instanceof Error
        ? err.message
        : "Error inesperado al cargar duelo Turing.";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
