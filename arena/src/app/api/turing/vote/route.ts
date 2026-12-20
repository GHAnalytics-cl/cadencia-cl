import { NextRequest, NextResponse } from "next/server";
import type { SealedTuringMatch } from "@/app/api/turing/match/route";
import { formatMediaSource } from "@/lib/format";
import { unsealMatchPayload } from "@/lib/match-token";
import { listTuringVotes, saveTuringVote } from "@/lib/storage";
import { computeTuringStats } from "@/lib/turing-loader";
import type { TuringVoteReveal, WinnerChoice } from "@/lib/types";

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
    const cualEsHumano = body.cual_es_humano;
    const comentarioRaw =
      typeof body.comentario === "string" ? body.comentario.trim() : "";
    const sessionIdRaw =
      typeof body.session_id === "string" ? body.session_id.trim() : "";

    if (!isWinnerChoice(ganador)) {
      return NextResponse.json(
        { error: "Responde cuál texto está mejor escrito ('a', 'b' o 'empate')." },
        { status: 400 }
      );
    }

    if (!isWinnerChoice(cualEsHumano)) {
      return NextResponse.json(
        {
          error:
            "Responde cuál escribió una persona real ('a', 'b' o 'empate').",
        },
        { status: 400 }
      );
    }

    const sealed = unsealMatchPayload<SealedTuringMatch>(matchToken);
    if (!sealed || sealed.kind !== "turing") {
      return NextResponse.json(
        { error: "El token del duelo Turing no es válido. Carga un nuevo duelo." },
        { status: 400 }
      );
    }

    const humanoId = "humano_pre2022";
    const modeloA = sealed.humano_side === "a" ? humanoId : sealed.modelo_ia;
    const modeloB = sealed.humano_side === "b" ? humanoId : sealed.modelo_ia;

    const { record, backend } = await saveTuringVote({
      session_id: (sessionIdRaw || "anon").slice(0, 128),
      prompt_id: sealed.prompt_id,
      categoria: sealed.categoria,
      modelo_a: modeloA,
      modelo_b: modeloB,
      humano_side: sealed.humano_side,
      fuente_humana: sealed.fuente_humana,
      anio_humano: sealed.anio_humano,
      modelo_ia: sealed.modelo_ia,
      ganador,
      cual_es_humano: cualEsHumano,
      comentario: comentarioRaw ? comentarioRaw.slice(0, 600) : null,
    });

    const allVotes = await listTuringVotes();
    const stats = computeTuringStats(allVotes);

    const mediaName = formatMediaSource(sealed.fuente_humana);
    const yearSuffix = sealed.anio_humano ? ` (${sealed.anio_humano})` : " (pre-2022)";
    const humanSideInfo = {
      es_humano: true,
      etiqueta: "Persona real (pre-2022)",
      detalle: `${mediaName}${yearSuffix}`,
      metricas: sealed.metricas_humano,
    };
    const aiSideInfo = {
      es_humano: false,
      etiqueta: sealed.modelo_ia_nombre,
      detalle: "Modelo IA con Skill editorial",
      metricas: sealed.metricas_ia,
    };

    const acerto_humano = cualEsHumano === sealed.humano_side;
    const ia_evadio_turing = !acerto_humano;
    const ia_logro_paridad = ganador !== sealed.humano_side;

    const reveal: TuringVoteReveal = {
      vote_id: record.id,
      ganador,
      cual_es_humano: cualEsHumano,
      humano_side: sealed.humano_side,
      acerto_humano,
      ia_evadio_turing,
      ia_logro_paridad,
      lado_a: sealed.humano_side === "a" ? humanSideInfo : aiSideInfo,
      lado_b: sealed.humano_side === "b" ? humanSideInfo : aiSideInfo,
      stats,
      almacenamiento: backend,
    };

    return NextResponse.json(reveal, {
      status: 201,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "No se pudo guardar el voto Turing.";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
