import { NextRequest, NextResponse } from "next/server";
import { loadCorpusSnapshot } from "@/lib/corpus-loader";
import { sealMatchPayload } from "@/lib/match-token";
import { selectNextArenaPair } from "@/lib/matchmaker";
import { listArenaVotes } from "@/lib/storage";
import type { MatchCandidate } from "@/lib/types";

export const dynamic = "force-dynamic";

export interface SealedArenaMatch {
  kind: "arena";
  prompt_id: string;
  categoria: string;
  modelo_a: string;
  modelo_b: string;
}

export async function GET(request: NextRequest) {
  try {
    const searchParams = request.nextUrl.searchParams;
    const sessionId = searchParams.get("session_id");
    const categoria = searchParams.get("categoria");
    const excludePromptId = searchParams.get("exclude_prompt_id");

    const corpus = loadCorpusSnapshot();
    const votes = await listArenaVotes();

    const selected = selectNextArenaPair(corpus, votes, {
      sessionId,
      categoria,
      excludePromptId,
    });

    if (!selected) {
      return NextResponse.json(
        {
          error:
            "No hay pares de respuestas disponibles para la selección actual.",
        },
        { status: 404 }
      );
    }

    const respA = corpus.respuestas[selected.prompt.id]?.[selected.modeloA];
    const respB = corpus.respuestas[selected.prompt.id]?.[selected.modeloB];

    if (!respA || !respB) {
      return NextResponse.json(
        { error: "No se pudieron cargar los textos del duelo seleccionado." },
        { status: 500 }
      );
    }

    const match_token = sealMatchPayload<SealedArenaMatch>({
      kind: "arena",
      prompt_id: selected.prompt.id,
      categoria: selected.prompt.categoria,
      modelo_a: selected.modeloA,
      modelo_b: selected.modeloB,
    });

    const payload: MatchCandidate = {
      match_token,
      prompt: selected.prompt,
      lado_a: {
        texto: respA.texto,
        palabras: respA.metricas.palabras,
      },
      lado_b: {
        texto: respB.texto,
        palabras: respB.metricas.palabras,
      },
      generos: corpus.generos,
      total_pares_disponibles: selected.totalPairs,
      votos_totales_arena: votes.length,
    };

    return NextResponse.json(payload, {
      headers: { "Cache-Control": "no-store" },
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Error inesperado al armar duelo.";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
