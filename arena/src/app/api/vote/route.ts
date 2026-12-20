import { NextRequest, NextResponse } from "next/server";
import type { SealedArenaMatch } from "@/app/api/match/route";
import { loadCorpusSnapshot } from "@/lib/corpus-loader";
import { unsealMatchPayload } from "@/lib/match-token";
import { listArenaVotes, saveArenaVote } from "@/lib/storage";
import type { ArenaVoteReveal, WinnerChoice } from "@/lib/types";

export const dynamic = "force-dynamic";

function isWinnerChoice(value: unknown): value is WinnerChoice {
  return value === "a" || value === "b" || value === "empate";
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as Record<string, unknown>;
    const matchToken =
      typeof body.match_token === "string" ? body.match_token : "";
    const ganador = body.ganador;
    const masHumanoRaw = body.mas_humano;
    const comentarioRaw =
      typeof body.comentario === "string" ? body.comentario.trim() : "";
    const sessionIdRaw =
      typeof body.session_id === "string" ? body.session_id.trim() : "";

    if (!isWinnerChoice(ganador)) {
      return NextResponse.json(
        { error: "El veredicto debe ser 'a', 'b' o 'empate'." },
        { status: 400 }
      );
    }

    let mas_humano: WinnerChoice | null = null;
    if (masHumanoRaw !== null && masHumanoRaw !== undefined && masHumanoRaw !== "") {
      if (!isWinnerChoice(masHumanoRaw)) {
        return NextResponse.json(
          { error: "El campo mas_humano debe ser 'a', 'b', 'empate' o null." },
          { status: 400 }
        );
      }
      mas_humano = masHumanoRaw;
    }

    const sealed = unsealMatchPayload<SealedArenaMatch>(matchToken);
    if (!sealed || sealed.kind !== "arena") {
      return NextResponse.json(
        { error: "El token del duelo no es válido o venció. Carga un nuevo duelo." },
        { status: 400 }
      );
    }

    const corpus = loadCorpusSnapshot();
    const respA = corpus.respuestas[sealed.prompt_id]?.[sealed.modelo_a];
    const respB = corpus.respuestas[sealed.prompt_id]?.[sealed.modelo_b];
    const metaA = corpus.modelos[sealed.modelo_a];
    const metaB = corpus.modelos[sealed.modelo_b];

    if (!respA || !respB || !metaA || !metaB) {
      return NextResponse.json(
        { error: "No se encontraron las respuestas del duelo en el corpus." },
        { status: 404 }
      );
    }

    const session_id = (sessionIdRaw || "anon").slice(0, 128);
    const comentario = comentarioRaw ? comentarioRaw.slice(0, 600) : null;

    const { record, backend } = await saveArenaVote({
      session_id,
      prompt_id: sealed.prompt_id,
      categoria: sealed.categoria,
      modelo_a: sealed.modelo_a,
      modelo_b: sealed.modelo_b,
      ganador,
      mas_humano,
      comentario,
    });

    const allVotes = await listArenaVotes();

    const reveal: ArenaVoteReveal = {
      vote_id: record.id,
      ganador,
      mas_humano,
      lado_a: {
        modelo_id: metaA.id,
        nombre: metaA.nombre,
        liga: metaA.liga,
        skill_version: metaA.skill_version,
        tamano: metaA.tamano,
        metricas: respA.metricas,
      },
      lado_b: {
        modelo_id: metaB.id,
        nombre: metaB.nombre,
        liga: metaB.liga,
        skill_version: metaB.skill_version,
        tamano: metaB.tamano,
        metricas: respB.metricas,
      },
      votos_totales_arena: allVotes.length,
      almacenamiento: backend,
    };

    return NextResponse.json(reveal, {
      status: 201,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "No se pudo guardar el voto.";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
