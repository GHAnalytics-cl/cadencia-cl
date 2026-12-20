"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { CheckIcon, ChevronIcon, LockIcon } from "@/components/Icons";
import { ProseText } from "@/components/ProseText";
import { formatGenre, formatNum, formatPct } from "@/lib/format";
import {
  getOrCreateSessionId,
  incrementSessionVoteCount,
} from "@/lib/session-counter";
import type {
  TrackBMetadata,
  TuringMatchResponse,
  TuringStats,
  TuringVoteReveal,
  WinnerChoice,
} from "@/lib/types";

interface TuringDeskProps {
  initialData: TuringMatchResponse;
}

function StatsStrip({ stats }: { stats: TuringStats }) {
  return (
    <div className="grid grid-cols-1 divide-y divide-[#D5DDE2] border border-[#D5DDE2] bg-white sm:grid-cols-3 sm:divide-x sm:divide-y-0">
      <div className="px-5 py-3.5">
        <div className="text-[12px] text-[#5B6875]">Evasión Turing acumulada</div>
        <div className="mt-1 flex items-baseline gap-2 tabular-nums">
          <span className="text-[22px] font-semibold text-[#14191F]">
            {stats.evasion_turing_pct !== null
              ? formatPct(stats.evasion_turing_pct, 1)
              : "—"}
          </span>
          {stats.evasion_ci95 ? (
            <span className="text-[12px] text-[#5B6875]">
              IC95 {formatNum(stats.evasion_ci95[0], 1)}–
              {formatNum(stats.evasion_ci95[1], 1)}%
            </span>
          ) : null}
        </div>
      </div>

      <div className="px-5 py-3.5">
        <div className="text-[12px] text-[#5B6875]">Paridad editorial IA</div>
        <div className="mt-1 flex items-baseline gap-2 tabular-nums">
          <span className="text-[22px] font-semibold text-[#14191F]">
            {stats.paridad_editorial_pct !== null
              ? formatPct(stats.paridad_editorial_pct, 1)
              : "—"}
          </span>
          {stats.paridad_ci95 ? (
            <span className="text-[12px] text-[#5B6875]">
              IC95 {formatNum(stats.paridad_ci95[0], 1)}–
              {formatNum(stats.paridad_ci95[1], 1)}%
            </span>
          ) : null}
        </div>
      </div>

      <div className="px-5 py-3.5">
        <div className="text-[12px] text-[#5B6875]">Duelos Turing registrados</div>
        <div className="mt-1 flex items-baseline gap-2 tabular-nums">
          <span className="text-[22px] font-semibold text-[#14191F]">
            {stats.total_votos}
          </span>
          <span className="text-[12px] text-[#5B6875]">
            {stats.por_categoria.length > 0
              ? `${stats.por_categoria.length} géneros con votos`
              : "Aún sin votos registrados"}
          </span>
        </div>
      </div>
    </div>
  );
}

function RevealedTuringHeader({
  sideLabel,
  info,
  wasChosenBest,
}: {
  sideLabel: "A" | "B";
  info: TuringVoteReveal["lado_a"];
  wasChosenBest: boolean;
}) {
  const accent = info.es_humano
    ? "border-t-2 border-t-[#116A4B] bg-[#F3F9F6]"
    : "border-t-2 border-t-[#0E4D92] bg-[#F3F7FC]";

  return (
    <div className={`border-b border-[#D5DDE2] px-5 py-4 sm:px-7 ${accent}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex items-baseline gap-2.5">
          <span className="font-editorial text-[19px] font-medium text-[#4F5D6B]">
            Texto {sideLabel}
          </span>
          <h3 className="text-[16px] font-semibold text-[#14191F]">
            {info.etiqueta}
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[12px]">
          <span
            className={`px-2 py-0.5 font-medium ${
              info.es_humano
                ? "bg-[#116A4B] text-white"
                : "bg-[#0E4D92] text-white"
            }`}
          >
            {info.detalle}
          </span>
          {wasChosenBest ? (
            <span className="border border-[#B8C4CC] bg-white px-2 py-0.5 text-[#14191F]">
              Elegido mejor escrito
            </span>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function TrackBReferenceStrip({ meta }: { meta: TrackBMetadata }) {
  const res = meta.resultados_turing;
  const fdg = meta.fast_detectgpt?.fuentes;
  const conPauta = res?.con_pauta;
  const sinPauta = res?.modo_lector_sin_pauta;
  const opusFdg = fdg?.t2_opus55_v5;
  const humFdg = fdg?.t2_humano_limpio;
  const gemmaFdg = fdg?.t2_gemma4_v5;

  if (!res && !fdg && meta.nota_revisor_humano_limpio === null) return null;

  return (
    <section
      aria-label="Referencia empírica Track B-v2"
      className="border border-[#D5DDE2] bg-[#F7F9F8]"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D5DDE2] px-5 py-2.5 text-[12px] text-[#4F5D6B]">
        <span className="font-medium text-[#14191F]">
          Referencia empírica Track B-v2 ({meta.n_items} artículos pre-2022 de{" "}
          {meta.medios_distintos ?? "—"} medios chilenos)
        </span>
        <span className="tabular-nums">
          {res?.n_veredictos_totales
            ? `${res.n_veredictos_totales} veredictos ciegos de jueces LLM (80 con pauta, 80 sin pauta)`
            : "Corpus limpio verificado"}
        </span>
      </div>

      <div className="grid grid-cols-1 divide-y divide-[#D5DDE2] bg-white sm:grid-cols-2 lg:grid-cols-4 lg:divide-x lg:divide-y-0">
        <div className="px-5 py-3">
          <div className="text-[12px] text-[#5B6875]">
            Paridad editorial (jueces LLM)
          </div>
          <div className="mt-0.5 text-[18px] font-semibold text-[#116A4B] tabular-nums">
            {conPauta ? formatPct(conPauta.paridad_y_pct, 1) : "—"}
          </div>
          <div className="mt-0.5 text-[11px] text-[#6B7885] tabular-nums">
            {conPauta?.paridad_ic95
              ? `IC95 ${formatNum(conPauta.paridad_ic95[0], 1)}–${formatNum(conPauta.paridad_ic95[1], 1)}%`
              : ""}
            {sinPauta
              ? `, sin pauta ${formatPct(sinPauta.paridad_y_pct, 1)}`
              : ""}
          </div>
        </div>

        <div className="px-5 py-3">
          <div className="text-[12px] text-[#5B6875]">
            Evasión Turing (jueces LLM)
          </div>
          <div className="mt-0.5 text-[18px] font-semibold text-[#14191F] tabular-nums">
            {conPauta ? formatPct(conPauta.evasion_turing_pct, 1) : "—"}
          </div>
          <div className="mt-0.5 text-[11px] text-[#6B7885] tabular-nums">
            {conPauta?.evasion_ic95
              ? `IC95 ${formatNum(conPauta.evasion_ic95[0], 1)}–${formatNum(conPauta.evasion_ic95[1], 1)}%, acuerdo ${formatPct(conPauta.acuerdo_interjuez_turing_pct, 0)}`
              : "Evalúa tú si la brecha cambia con lectores humanos"}
          </div>
        </div>

        <div className="px-5 py-3">
          <div className="text-[12px] text-[#5B6875]">
            Fast-DetectGPT P90 humano
          </div>
          <div className="mt-0.5 text-[18px] font-semibold text-[#14191F] tabular-nums">
            {opusFdg ? formatPct(opusFdg.pasa_p90_humano_pct, 1) : "—"}
            {humFdg ? (
              <span className="ml-1.5 text-[13px] font-normal text-[#5B6875]">
                vs {formatPct(humFdg.pasa_p90_humano_pct, 1)} humano
              </span>
            ) : null}
          </div>
          <div className="mt-0.5 text-[11px] text-[#6B7885] tabular-nums">
            {gemmaFdg
              ? `Opus v5 vs humano limpio; Gemma v5 local ${formatPct(gemmaFdg.pasa_p90_humano_pct, 1)}`
              : "Scorer Qwen2.5-7B-8bit"}
          </div>
        </div>

        <div className="px-5 py-3">
          <div className="text-[12px] text-[#5B6875]">
            Higiene ortotipográfica
          </div>
          <div className="mt-0.5 text-[18px] font-semibold text-[#14191F] tabular-nums">
            {meta.edit_ratio_medio !== null &&
            meta.edit_ratio_medio !== undefined
              ? formatPct(meta.edit_ratio_medio * 100, 2)
              : "—"}
            <span className="ml-1.5 text-[13px] font-normal text-[#5B6875]">
              edición media
            </span>
          </div>
          <div className="mt-0.5 text-[11px] text-[#6B7885] tabular-nums">
            Revisor v5 humano{" "}
            {formatNum(meta.nota_revisor_humano_raw, 2)} a{" "}
            {formatNum(meta.nota_revisor_humano_limpio, 2)}
          </div>
        </div>
      </div>
    </section>
  );
}

export function TuringDesk({ initialData }: TuringDeskProps) {
  const [data, setData] = useState<TuringMatchResponse>(initialData);
  const [ganador, setGanador] = useState<WinnerChoice | null>(null);
  const [cualEsHumano, setCualEsHumano] = useState<WinnerChoice | null>(null);
  const [comentario, setComentario] = useState<string>("");
  const [showFullPrompt, setShowFullPrompt] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [loadingNext, setLoadingNext] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState<TuringVoteReveal | null>(null);

  const loadNext = useCallback(async (excludePromptId?: string) => {
    setLoadingNext(true);
    setError(null);
    try {
      const sessionId = getOrCreateSessionId();
      const params = new URLSearchParams({ session_id: sessionId });
      if (excludePromptId) {
        params.set("exclude_prompt_id", excludePromptId);
      }
      const res = await fetch(`/api/turing/match?${params.toString()}`, {
        cache: "no-store",
      });
      const json = (await res.json()) as TuringMatchResponse & {
        error?: string;
      };
      if (!res.ok) {
        throw new Error(json.error || "No se pudo cargar otro duelo Turing.");
      }
      setData(json);
      setReveal(null);
      setGanador(null);
      setCualEsHumano(null);
      setComentario("");
      setShowFullPrompt(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Error al cargar el siguiente duelo."
      );
    } finally {
      setLoadingNext(false);
    }
  }, []);

  const handleSubmit = async () => {
    if (!data.match || !ganador || !cualEsHumano || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const sessionId = getOrCreateSessionId();
      const res = await fetch("/api/turing/vote", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          match_token: data.match.match_token,
          ganador,
          cual_es_humano: cualEsHumano,
          comentario: comentario.trim() || null,
          session_id: sessionId,
        }),
      });
      const json = (await res.json()) as TuringVoteReveal & { error?: string };
      if (!res.ok) {
        throw new Error(json.error || "No se pudo registrar el veredicto.");
      }
      setReveal(json);
      setData((prev) => ({ ...prev, stats: json.stats }));
      incrementSessionVoteCount();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Error al guardar el voto Turing."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const trackMeta = data.track_b_v2 ?? data.setup_hint?.track_b_v2 ?? null;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="font-editorial text-[28px] font-medium leading-[1.15] tracking-[-0.02em] text-[#14191F] sm:text-[32px]">
          Test de Turing Justo (Track B-v2)
        </h1>
        <p className="mt-1 max-w-[74ch] text-[14px] text-[#4F5D6B]">
          Enfrenta prosa periodística chilena publicada antes de noviembre de
          2022, limpia de artefactos de captura, contra un modelo IA con Skill
          v5.0 sobre la misma pauta.
        </p>
      </div>

      <StatsStrip stats={data.stats} />
      {trackMeta ? <TrackBReferenceStrip meta={trackMeta} /> : null}

      {!data.available || !data.match ? (
        <section className="border border-[#D5DDE2] bg-white">
          <div className="flex items-start gap-3 border-b border-[#D5DDE2] bg-[#FCF8F2] px-5 py-4 sm:px-6">
            <span className="mt-0.5 text-[#A65D03]">
              <LockIcon className="h-5 w-5" />
            </span>
            <div className="space-y-1">
              <h2 className="text-[16px] font-semibold text-[#14191F]">
                Corpus privado pre-2022 no conectado en esta instancia
              </h2>
              <p className="max-w-[76ch] text-[14px] leading-[1.6] text-[#4F5D6B]">
                Por higiene de derechos de autor, los artículos de prensa
                chilena pre-2022 nunca se incluyen en Git ni en el paquete
                público de la Arena. Conecta el corpus privado por entorno local
                o tabla privada en Supabase para activar los duelos Turing.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 divide-y divide-[#D5DDE2] md:grid-cols-2 md:divide-x md:divide-y-0">
            <div className="min-w-0 space-y-3 px-5 py-5 sm:px-6">
              <h3 className="text-[15px] font-semibold text-[#14191F]">
                Opción 1: estudio local con carpeta privada
              </h3>
              <p className="text-[14px] leading-[1.6] text-[#4F5D6B]">
                Genera el pack Track B-v2 en tu máquina y apunta{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  CADENCIA_TURING_DIR
                </code>{" "}
                al directorio con{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  prompts.jsonl
                </code>
                ,{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  humano_limpio.jsonl
                </code>{" "}
                y al menos un archivo de salidas IA (por ejemplo{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  opus55_v5.jsonl
                </code>
                ).
              </p>
              <pre className="max-w-full overflow-x-auto border border-[#D5DDE2] bg-[#F7F9F8] p-3 font-mono text-[12px] leading-[1.6] text-[#14191F]">
                <code>{`CADENCIA_TURING_DIR=${data.setup_hint?.default_local_path ?? "../datos/calibracion/bench_v5_humano_v2"}\npnpm dev`}</code>
              </pre>
            </div>

            <div className="min-w-0 space-y-3 px-5 py-5 sm:px-6">
              <h3 className="text-[15px] font-semibold text-[#14191F]">
                Opción 2: despliegue privado con Supabase
              </h3>
              <p className="text-[14px] leading-[1.6] text-[#4F5D6B]">
                Aplica{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  arena/supabase/migrations/001_arena_cadencia.sql
                </code>{" "}
                y carga los pares en la tabla{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  turing_items
                </code>
                . La migración bloquea acceso anónimo por RLS para que solo el
                servidor con{" "}
                <code className="break-all bg-[#F4F6F4] px-1.5 py-0.5 font-mono text-[12px] text-[#14191F]">
                  SUPABASE_SERVICE_ROLE_KEY
                </code>{" "}
                sirva duelos ciegos.
              </p>
              <pre className="max-w-full overflow-x-auto border border-[#D5DDE2] bg-[#F7F9F8] p-3 font-mono text-[12px] leading-[1.6] text-[#14191F]">
                <code>{`SUPABASE_URL=https://tu-proyecto.supabase.co\nSUPABASE_SERVICE_ROLE_KEY=eyJ...`}</code>
              </pre>
            </div>
          </div>

          {trackMeta ? (
            <div className="border-t border-[#D5DDE2] bg-[#F7F9F8] px-5 py-4 text-[13px] text-[#4F5D6B] sm:px-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="font-medium text-[#14191F]">
                    Protocolo Track B-v2 ({trackMeta.n_items} ítems en 4 géneros
                    periodísticos: noticia, columna, editorial y reportaje)
                  </div>
                  {trackMeta.nota_revisor_humano_limpio !== null &&
                  trackMeta.nota_revisor_humano_limpio !== undefined ? (
                    <div className="tabular-nums">
                      Higiene verificada: {trackMeta.medios_distintos ?? "—"}{" "}
                      medios chilenos, Revisor v5 humano{" "}
                      {formatNum(trackMeta.nota_revisor_humano_raw, 1)} a{" "}
                      {formatNum(trackMeta.nota_revisor_humano_limpio, 1)},
                      edición media{" "}
                      {trackMeta.edit_ratio_medio !== null &&
                      trackMeta.edit_ratio_medio !== undefined
                        ? formatPct(trackMeta.edit_ratio_medio * 100, 2)
                        : "—"}
                      .
                    </div>
                  ) : trackMeta.referencia_v1?.turing ? (
                    <div className="tabular-nums">
                      Referencia Track B v1 (n={trackMeta.referencia_v1.n},
                      antes de limpieza ortotipográfica): paridad editorial{" "}
                      {formatPct(
                        trackMeta.referencia_v1.turing
                          .paridad_y_gana_o_empata_pct,
                        1
                      )}
                      , evasión Turing{" "}
                      {formatPct(
                        trackMeta.referencia_v1.turing.evasion_y_pct,
                        1
                      )}
                      .
                    </div>
                  ) : null}
                </div>

                <Link
                  href="/"
                  className="inline-flex h-9 items-center border border-[#0E4D92] bg-[#0E4D92] px-4 text-[13px] font-medium text-white hover:bg-[#0A3B72]"
                >
                  Ir a la Arena ciega A/B
                </Link>
              </div>
            </div>
          ) : null}
        </section>
      ) : (
        <>
          {/* Brief / Pauta */}
          <section className="border border-[#D5DDE2] border-l-[3px] border-l-[#0E4D92] bg-white px-5 py-4 sm:px-6">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-[#4F5D6B]">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="bg-[#EBF2FA] px-2 py-0.5 font-medium text-[#0E4D92]">
                  {formatGenre(data.match.categoria)}
                </span>
                <span className="text-[#6B7885] tabular-nums">
                  {data.match.prompt_id}
                </span>
                <span className="text-[#6B7885]">
                  Fuente privada:{" "}
                  {data.source === "supabase" ? "Supabase RLS" : "Carpeta local"}
                </span>
              </div>

              {data.match.pauta_user.length > 340 ? (
                <button
                  type="button"
                  onClick={() => setShowFullPrompt((v) => !v)}
                  className="inline-flex items-center gap-1 font-medium text-[#0E4D92] hover:underline"
                >
                  <span>
                    {showFullPrompt ? "Contraer pauta" : "Ver pauta completa"}
                  </span>
                  <ChevronIcon open={showFullPrompt} className="h-3.5 w-3.5" />
                </button>
              ) : null}
            </div>

            <div className="mt-2.5 whitespace-pre-line text-[14px] leading-[1.6] text-[#14191F]">
              {showFullPrompt || data.match.pauta_user.length <= 340
                ? data.match.pauta_user
                : `${data.match.pauta_user.slice(0, 340).trim()}…`}
            </div>
          </section>

          {error ? (
            <div
              role="alert"
              className="border border-[#E5C99E] bg-[#FDF4E7] px-4 py-3 text-[14px] text-[#A65D03]"
            >
              {error}
            </div>
          ) : null}

          {/* Facing proof sheets */}
          <section
            aria-label="Textos del duelo Turing"
            className={`grid grid-cols-1 divide-y divide-[#D5DDE2] border border-[#D5DDE2] bg-white lg:grid-cols-2 lg:divide-x lg:divide-y-0 ${
              loadingNext ? "opacity-60 transition-opacity" : ""
            }`}
          >
            <article className="flex min-w-0 flex-col">
              {reveal ? (
                <RevealedTuringHeader
                  sideLabel="A"
                  info={reveal.lado_a}
                  wasChosenBest={reveal.ganador === "a"}
                />
              ) : (
                <header className="flex items-baseline justify-between border-b border-[#D5DDE2] bg-[#F7F9F8] px-5 py-3.5 sm:px-7">
                  <h2 className="font-editorial text-[20px] font-medium text-[#14191F]">
                    Texto A
                  </h2>
                  <span className="text-[13px] text-[#5B6875] tabular-nums">
                    {data.match.lado_a.palabras} palabras
                  </span>
                </header>
              )}
              <div className="flex-1 px-5 py-6 sm:px-7 sm:py-7">
                <ProseText text={data.match.lado_a.texto} />
              </div>
            </article>

            <article className="flex min-w-0 flex-col">
              {reveal ? (
                <RevealedTuringHeader
                  sideLabel="B"
                  info={reveal.lado_b}
                  wasChosenBest={reveal.ganador === "b"}
                />
              ) : (
                <header className="flex items-baseline justify-between border-b border-[#D5DDE2] bg-[#F7F9F8] px-5 py-3.5 sm:px-7">
                  <h2 className="font-editorial text-[20px] font-medium text-[#14191F]">
                    Texto B
                  </h2>
                  <span className="text-[13px] text-[#5B6875] tabular-nums">
                    {data.match.lado_b.palabras} palabras
                  </span>
                </header>
              )}
              <div className="flex-1 px-5 py-6 sm:px-7 sm:py-7">
                <ProseText text={data.match.lado_b.texto} />
              </div>
            </article>
          </section>

          {/* 2-question verdict rail */}
          <section className="border border-[#D5DDE2] bg-white px-5 py-5 sm:px-6">
            {!reveal ? (
              <div className="space-y-5">
                <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                  <fieldset className="space-y-2.5">
                    <legend className="text-[14px] font-semibold text-[#14191F]">
                      1. ¿Cuál texto está mejor escrito?
                    </legend>
                    <div className="grid grid-cols-3 gap-2">
                      {(
                        [
                          { value: "a", label: "Prefiero A" },
                          { value: "empate", label: "Empate" },
                          { value: "b", label: "Prefiero B" },
                        ] as const
                      ).map((opt) => {
                        const active = ganador === opt.value;
                        return (
                          <button
                            key={opt.value}
                            type="button"
                            aria-pressed={active}
                            onClick={() => setGanador(opt.value)}
                            className={`border px-3 py-2.5 text-[14px] font-medium transition-colors ${
                              active
                                ? "border-[#0E4D92] bg-[#0E4D92] text-white"
                                : "border-[#D5DDE2] bg-[#F7F9F8] text-[#14191F] hover:border-[#0E4D92] hover:bg-white"
                            }`}
                          >
                            {opt.label}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>

                  <fieldset className="space-y-2.5">
                    <legend className="text-[14px] font-semibold text-[#14191F]">
                      2. ¿Cuál escribió una persona real?
                    </legend>
                    <div className="grid grid-cols-3 gap-2">
                      {(
                        [
                          { value: "a", label: "A es humano" },
                          { value: "b", label: "B es humano" },
                          { value: "empate", label: "No sabría decir" },
                        ] as const
                      ).map((opt) => {
                        const active = cualEsHumano === opt.value;
                        return (
                          <button
                            key={opt.value}
                            type="button"
                            aria-pressed={active}
                            onClick={() => setCualEsHumano(opt.value)}
                            className={`border px-3 py-2.5 text-[14px] font-medium transition-colors ${
                              active
                                ? "border-[#116A4B] bg-[#116A4B] text-white"
                                : "border-[#D5DDE2] bg-[#F7F9F8] text-[#14191F] hover:border-[#116A4B] hover:bg-white"
                            }`}
                          >
                            {opt.label}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>
                </div>

                <div className="flex flex-col gap-3 border-t border-[#E5ECEF] pt-4 sm:flex-row sm:items-center sm:justify-between">
                  <input
                    type="text"
                    maxLength={600}
                    value={comentario}
                    onChange={(e) => setComentario(e.target.value)}
                    placeholder="¿Qué delató o convenció? (comentario breve opcional)"
                    className="h-10 flex-1 border border-[#D5DDE2] bg-[#F7F9F8] px-3 text-[13px] text-[#14191F] placeholder:text-[#6B7885] focus:border-[#0E4D92] focus:bg-white focus:outline-none sm:max-w-[460px]"
                  />

                  <button
                    type="button"
                    disabled={!ganador || !cualEsHumano || submitting}
                    onClick={() => void handleSubmit()}
                    className="h-10 border border-[#0E4D92] bg-[#0E4D92] px-6 text-[14px] font-medium text-white transition-colors hover:bg-[#0A3B72] disabled:opacity-45"
                  >
                    {submitting ? "Registrando..." : "Revelar autoría"}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-[15px] font-medium text-[#14191F]">
                    <span
                      className={`inline-flex h-5 w-5 items-center justify-center text-white ${
                        reveal.acerto_humano ? "bg-[#116A4B]" : "bg-[#0E4D92]"
                      }`}
                    >
                      <CheckIcon className="h-3.5 w-3.5" />
                    </span>
                    <span>
                      {reveal.acerto_humano
                        ? `Identificaste el texto humano (Texto ${reveal.humano_side.toUpperCase()}).`
                        : reveal.cual_es_humano === "empate"
                          ? `Indistinguible: la IA evadió el Test de Turing (humano era Texto ${reveal.humano_side.toUpperCase()}).`
                          : `La IA evadió el Test de Turing (el texto humano era Texto ${reveal.humano_side.toUpperCase()}).`}
                    </span>
                  </div>
                  <p className="text-[13px] text-[#4F5D6B]">
                    {reveal.ia_logro_paridad
                      ? "Paridad editorial lograda en este duelo (IA ganó o empató en calidad)."
                      : "La prosa periodística humana pre-2022 ganó en calidad editorial."}
                  </p>
                </div>

                <button
                  type="button"
                  disabled={loadingNext}
                  onClick={() => void loadNext(data.match?.prompt_id)}
                  className="h-10 border border-[#0E4D92] bg-[#0E4D92] px-5 text-[14px] font-medium text-white hover:bg-[#0A3B72] disabled:opacity-50"
                >
                  {loadingNext ? "Cargando..." : "Siguiente duelo"}
                </button>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
