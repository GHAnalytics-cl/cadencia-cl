"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { CheckIcon, ChevronIcon, ShuffleIcon } from "@/components/Icons";
import { ProseText } from "@/components/ProseText";
import { formatLeague, formatNum } from "@/lib/format";
import {
  getOrCreateSessionId,
  getSessionVoteCount,
  incrementSessionVoteCount,
} from "@/lib/session-counter";
import type {
  ArenaVoteReveal,
  MatchCandidate,
  ResponseMetrics,
  WinnerChoice,
} from "@/lib/types";

interface ArenaDeskProps {
  initialMatch: MatchCandidate;
}

function MetricCell({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: string;
  tone?: "neutral" | "good" | "warn";
}) {
  const valueClass =
    tone === "good"
      ? "text-[#116A4B]"
      : tone === "warn"
        ? "text-[#A65D03]"
        : "text-[#14191F]";
  return (
    <div className="min-w-0">
      <div className="text-[12px] text-[#5B6875]">{label}</div>
      <div className={`mt-0.5 text-[15px] font-medium tabular-nums ${valueClass}`}>
        {value}
      </div>
    </div>
  );
}

function RevealedHeader({
  sideLabel,
  isWinner,
  isTie,
  info,
}: {
  sideLabel: "A" | "B";
  isWinner: boolean;
  isTie: boolean;
  info: ArenaVoteReveal["lado_a"];
}) {
  const m: ResponseMetrics = info.metricas;
  const topBorder = isWinner
    ? "border-t-2 border-t-[#116A4B] bg-[#F3F9F6]"
    : isTie
      ? "border-t-2 border-t-[#A65D03] bg-[#FCF8F2]"
      : "border-t-2 border-t-[#D5DDE2] bg-[#F7F9F8]";

  return (
    <div className={`border-b border-[#D5DDE2] px-5 py-4 sm:px-7 ${topBorder}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex min-w-0 items-baseline gap-2.5">
          <span className="shrink-0 font-editorial text-[19px] font-medium text-[#4F5D6B]">
            Texto {sideLabel}
          </span>
          <h3 className="truncate text-[16px] font-semibold text-[#14191F]">
            {info.nombre}
          </h3>
        </div>
        <span className="shrink-0 text-[12px] text-[#5B6875] tabular-nums">
          {m.palabras} palabras
        </span>
      </div>

      <div className="mt-2 flex min-h-[24px] flex-wrap items-center gap-2 text-[12px]">
        <span className="border border-[#D5DDE2] bg-white px-2 py-0.5 text-[#4F5D6B]">
          {formatLeague(info.liga)}
          {info.tamano && info.tamano !== "API" ? ` (${info.tamano})` : ""}
        </span>
        {isWinner ? (
          <span className="inline-flex items-center gap-1 bg-[#116A4B] px-2 py-0.5 font-medium text-white">
            <CheckIcon className="h-3.5 w-3.5" />
            Tu elección
          </span>
        ) : isTie ? (
          <span className="bg-[#FDF4E7] px-2 py-0.5 font-medium text-[#A65D03] ring-1 ring-inset ring-[#E5C99E]">
            Empate
          </span>
        ) : (
          <span className="text-[#6B7885]">No elegido</span>
        )}
      </div>

      <div className="mt-3.5 grid grid-cols-2 gap-x-4 gap-y-2.5 border-t border-[#D5DDE2]/80 pt-3 sm:grid-cols-4">
        <MetricCell
          label="Revisor v5"
          value={m.nota_revisor !== null ? formatNum(m.nota_revisor, 1) : "—"}
          tone={
            m.nota_revisor !== null && m.nota_revisor >= 90
              ? "good"
              : m.nota_revisor !== null && m.nota_revisor < 75
                ? "warn"
                : "neutral"
          }
        />
        <MetricCell
          label="SlopBench-CL"
          value={formatNum(m.slopbench_cl, 1)}
          tone={
            m.slopbench_cl !== null && m.slopbench_cl <= 7
              ? "good"
              : m.slopbench_cl !== null && m.slopbench_cl >= 11
                ? "warn"
                : "neutral"
          }
        />
        <MetricCell
          label="IA-ismos/1k"
          value={formatNum(m.ia_ismos_1k, 2)}
          tone={
            m.ia_ismos_1k === 0
              ? "good"
              : m.ia_ismos_1k !== null && m.ia_ismos_1k > 0.5
                ? "warn"
                : "neutral"
          }
        />
        <MetricCell
          label="Burstiness"
          value={formatNum(m.burstiness_cv, 3)}
        />
      </div>

      {m.plantilla_flags.length > 0 || m.bloqueantes.length > 0 ? (
        <div className="mt-2.5 flex flex-wrap gap-1.5 text-[12px]">
          {m.plantilla_flags.map((flag) => (
            <span
              key={flag}
              className="bg-[#FDF4E7] px-2 py-0.5 text-[#A65D03] ring-1 ring-inset ring-[#E7CFA8]"
            >
              Plantilla: {flag}
            </span>
          ))}
          {m.bloqueantes.map((bloq) => (
            <span
              key={bloq}
              className="bg-[#FDF4E7] px-2 py-0.5 text-[#A65D03] ring-1 ring-inset ring-[#E7CFA8]"
            >
              Alerta: {bloq}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function ArenaDesk({ initialMatch }: ArenaDeskProps) {
  const [match, setMatch] = useState<MatchCandidate>(initialMatch);
  const [selectedGenre, setSelectedGenre] = useState<string>("todos");
  const [showSystemPrompt, setShowSystemPrompt] = useState<boolean>(false);
  const [masHumano, setMasHumano] = useState<WinnerChoice | null>(null);
  const [comentario, setComentario] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [loadingNext, setLoadingNext] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState<ArenaVoteReveal | null>(null);
  const [sessionCount, setSessionCount] = useState<number>(0);
  const sheetsRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    setSessionCount(getSessionVoteCount());
  }, []);

  const loadMatch = useCallback(
    async (genre: string, excludePromptId?: string) => {
      setLoadingNext(true);
      setError(null);
      try {
        const sessionId = getOrCreateSessionId();
        const params = new URLSearchParams();
        params.set("session_id", sessionId);
        if (genre && genre !== "todos") {
          params.set("categoria", genre);
        }
        if (excludePromptId) {
          params.set("exclude_prompt_id", excludePromptId);
        }
        const res = await fetch(`/api/match?${params.toString()}`, {
          cache: "no-store",
        });
        const data = (await res.json()) as MatchCandidate & { error?: string };
        if (!res.ok) {
          throw new Error(data.error || "No se pudo cargar el siguiente duelo.");
        }
        setMatch(data);
        setReveal(null);
        setMasHumano(null);
        setComentario("");
        setShowSystemPrompt(false);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Error al solicitar un nuevo duelo."
        );
      } finally {
        setLoadingNext(false);
      }
    },
    []
  );

  const submitVote = useCallback(
    async (choice: WinnerChoice) => {
      if (submitting || reveal || loadingNext) return;
      setSubmitting(true);
      setError(null);
      try {
        const sessionId = getOrCreateSessionId();
        const res = await fetch("/api/vote", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            match_token: match.match_token,
            ganador: choice,
            mas_humano: masHumano,
            comentario: comentario.trim() || null,
            session_id: sessionId,
          }),
        });
        const data = (await res.json()) as ArenaVoteReveal & { error?: string };
        if (!res.ok) {
          throw new Error(data.error || "No se pudo registrar el voto.");
        }
        setReveal(data);
        setMatch((prev) => ({
          ...prev,
          votos_totales_arena: data.votos_totales_arena,
        }));
        const nextCount = incrementSessionVoteCount();
        setSessionCount(nextCount);
        requestAnimationFrame(() => {
          sheetsRef.current?.scrollIntoView({
            behavior: "smooth",
            block: "start",
          });
        });
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "No se pudo guardar el veredicto."
        );
      } finally {
        setSubmitting(false);
      }
    },
    [comentario, loadingNext, masHumano, match.match_token, reveal, submitting]
  );

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        target?.isContentEditable ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey
      ) {
        return;
      }

      if (!reveal && !submitting && !loadingNext) {
        if (event.key === "1") {
          event.preventDefault();
          void submitVote("a");
        } else if (event.key === "2") {
          event.preventDefault();
          void submitVote("empate");
        } else if (event.key === "3") {
          event.preventDefault();
          void submitVote("b");
        }
      } else if (reveal && !loadingNext) {
        if (event.key === "Enter" || event.key.toLowerCase() === "n") {
          event.preventDefault();
          void loadMatch(selectedGenre, match.prompt.id);
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    loadMatch,
    loadingNext,
    match.prompt.id,
    reveal,
    selectedGenre,
    submitVote,
    submitting,
  ]);

  const handleGenreChange = (genre: string) => {
    setSelectedGenre(genre);
    void loadMatch(genre, match.prompt.id);
  };

  const wordBounds =
    match.prompt.restricciones.min_palabras &&
    match.prompt.restricciones.max_palabras
      ? `${match.prompt.restricciones.min_palabras} a ${match.prompt.restricciones.max_palabras} palabras`
      : match.prompt.restricciones.min_palabras
        ? `Desde ${match.prompt.restricciones.min_palabras} palabras`
        : null;

  return (
    <div className="space-y-5">
      {/* Top editorial control bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-editorial text-[28px] font-medium leading-[1.15] tracking-[-0.02em] text-[#14191F] sm:text-[32px]">
            Arena ciega de prosa chilena
          </h1>
          <p className="mt-1 text-[14px] text-[#4F5D6B]">
            Lee dos respuestas anónimas al mismo encargo y elige cuál está mejor
            escrita en español de Chile.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-[13px]">
          <label className="sr-only" htmlFor="arena-genre-filter">
            Filtrar por género
          </label>
          <select
            id="arena-genre-filter"
            value={selectedGenre}
            onChange={(e) => handleGenreChange(e.target.value)}
            disabled={loadingNext || submitting}
            className="h-9 border border-[#D5DDE2] bg-white px-3 text-[13px] text-[#14191F] focus:border-[#0E4D92] focus:outline-none"
          >
            <option value="todos">Todos los géneros (11)</option>
            {match.generos.map((g) => (
              <option key={g.id} value={g.id}>
                {g.etiqueta} ({g.n_prompts})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => void loadMatch(selectedGenre, match.prompt.id)}
            disabled={loadingNext || submitting}
            className="inline-flex h-9 items-center gap-1.5 border border-[#D5DDE2] bg-white px-3 text-[13px] font-medium text-[#14191F] transition-colors hover:border-[#0E4D92] hover:text-[#0E4D92] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0E4D92] disabled:opacity-50"
          >
            <ShuffleIcon className="h-3.5 w-3.5" />
            Cambiar duelo
          </button>

          <span className="text-[#4F5D6B] tabular-nums sm:border-l sm:border-[#D5DDE2] sm:pl-2.5">
            {match.votos_totales_arena}{" "}
            {match.votos_totales_arena === 1 ? "voto" : "votos"} en archivo
          </span>
        </div>
      </div>

      {/* Prompt assignment brief */}
      <section
        aria-label="Encargo editorial"
        className="border border-[#D5DDE2] border-l-[3px] border-l-[#0E4D92] bg-white px-5 py-4 sm:px-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-[#4F5D6B]">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="bg-[#EBF2FA] px-2 py-0.5 font-medium text-[#0E4D92]">
              {match.prompt.etiqueta_categoria}
            </span>
            {wordBounds ? <span className="tabular-nums">{wordBounds}</span> : null}
            {match.prompt.restricciones.formato_json ? (
              <span>Salida JSON estructurada</span>
            ) : null}
            <span className="text-[#6B7885] tabular-nums">{match.prompt.id}</span>
          </div>

          {match.prompt.system ? (
            <button
              type="button"
              onClick={() => setShowSystemPrompt((v) => !v)}
              aria-expanded={showSystemPrompt}
              className="inline-flex items-center gap-1 text-[13px] font-medium text-[#0E4D92] hover:underline"
            >
              <span>{showSystemPrompt ? "Ocultar pauta" : "Ver pauta del sistema"}</span>
              <ChevronIcon open={showSystemPrompt} className="h-3.5 w-3.5" />
            </button>
          ) : null}
        </div>

        <p className="mt-2.5 max-w-[88ch] text-[15px] leading-[1.6] text-[#14191F]">
          {match.prompt.user}
        </p>

        {showSystemPrompt && match.prompt.system ? (
          <div className="mt-3 border-t border-[#D5DDE2] pt-3 text-[13px] leading-[1.6] text-[#4F5D6B]">
            <span className="font-medium text-[#14191F]">Instrucción de rol: </span>
            {match.prompt.system}
          </div>
        ) : null}
      </section>

      {error ? (
        <div
          role="alert"
          className="border border-[#E5C99E] bg-[#FDF4E7] px-4 py-3 text-[14px] text-[#A65D03]"
        >
          {error}
        </div>
      ) : null}

      {/* Facing editorial proofreading desk */}
      <section
        ref={sheetsRef}
        aria-label="Textos en disputa"
        className={`scroll-mt-20 grid grid-cols-1 divide-y divide-[#D5DDE2] border border-[#D5DDE2] bg-white lg:grid-cols-2 lg:divide-x lg:divide-y-0 ${
          loadingNext ? "opacity-60 transition-opacity" : ""
        }`}
      >
        {/* Sheet A */}
        <article className="flex min-w-0 flex-col">
          {reveal ? (
            <RevealedHeader
              sideLabel="A"
              isWinner={reveal.ganador === "a"}
              isTie={reveal.ganador === "empate"}
              info={reveal.lado_a}
            />
          ) : (
            <header className="flex items-baseline justify-between border-b border-[#D5DDE2] bg-[#F7F9F8] px-5 py-3.5 sm:px-7">
              <h2 className="font-editorial text-[20px] font-medium text-[#14191F]">
                Texto A
              </h2>
              <span className="text-[13px] text-[#5B6875] tabular-nums">
                {match.lado_a.palabras} palabras
              </span>
            </header>
          )}
          <div className="flex-1 px-5 py-6 sm:px-7 sm:py-7">
            <ProseText
              text={match.lado_a.texto}
              isJsonFormat={Boolean(match.prompt.restricciones.formato_json)}
            />
          </div>
        </article>

        {/* Sheet B */}
        <article className="flex min-w-0 flex-col">
          {reveal ? (
            <RevealedHeader
              sideLabel="B"
              isWinner={reveal.ganador === "b"}
              isTie={reveal.ganador === "empate"}
              info={reveal.lado_b}
            />
          ) : (
            <header className="flex items-baseline justify-between border-b border-[#D5DDE2] bg-[#F7F9F8] px-5 py-3.5 sm:px-7">
              <h2 className="font-editorial text-[20px] font-medium text-[#14191F]">
                Texto B
              </h2>
              <span className="text-[13px] text-[#5B6875] tabular-nums">
                {match.lado_b.palabras} palabras
              </span>
            </header>
          )}
          <div className="flex-1 px-5 py-6 sm:px-7 sm:py-7">
            <ProseText
              text={match.lado_b.texto}
              isJsonFormat={Boolean(match.prompt.restricciones.formato_json)}
            />
          </div>
        </article>
      </section>

      {/* Verdict rail */}
      <section
        aria-label="Mesa de veredicto"
        className="border border-[#D5DDE2] bg-white px-5 py-5 sm:px-6"
      >
        {!reveal ? (
          <div className="space-y-4">
            {/* Optional quick questions placed softly above or beside verdict */}
            <div className="flex flex-col gap-3 border-b border-[#E5ECEF] pb-4 md:flex-row md:items-center md:justify-between">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="text-[13px] font-medium text-[#4F5D6B]">
                  ¿Cuál suena más humano? (opcional)
                </span>
                <div
                  role="group"
                  aria-label="¿Cuál suena más humano?"
                  className="inline-flex border border-[#D5DDE2] bg-[#F7F9F8]"
                >
                  {(
                    [
                      { value: "a", label: "A" },
                      { value: "b", label: "B" },
                      { value: "empate", label: "No se nota" },
                    ] as const
                  ).map((opt) => {
                    const active = masHumano === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        aria-pressed={active}
                        onClick={() =>
                          setMasHumano(active ? null : opt.value)
                        }
                        className={`px-3 py-1.5 text-[13px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#0E4D92] ${
                          active
                            ? "bg-[#0E4D92] text-white"
                            : "text-[#4F5D6B] hover:bg-white hover:text-[#14191F]"
                        }`}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex-1 md:max-w-[380px]">
                <label className="sr-only" htmlFor="arena-comment">
                  Comentario editorial breve (opcional)
                </label>
                <input
                  id="arena-comment"
                  type="text"
                  maxLength={600}
                  value={comentario}
                  onChange={(e) => setComentario(e.target.value)}
                  placeholder="Nota editorial breve (opcional, p. ej. tono, datos o cierre)"
                  className="h-9 w-full border border-[#D5DDE2] bg-[#F7F9F8] px-3 text-[13px] text-[#14191F] placeholder:text-[#6B7885] focus:border-[#0E4D92] focus:bg-white focus:outline-none"
                />
              </div>
            </div>

            {/* Primary verdict buttons */}
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="grid flex-1 grid-cols-1 gap-2.5 sm:grid-cols-3">
                <button
                  type="button"
                  disabled={submitting || loadingNext}
                  onClick={() => void submitVote("a")}
                  className="flex items-center justify-between border border-[#0E4D92] bg-[#0E4D92] px-4 py-3 text-[15px] font-medium text-white transition-colors hover:bg-[#0A3B72] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0E4D92] disabled:opacity-50"
                >
                  <span>Prefiero A</span>
                  <kbd className="border border-white/30 bg-white/10 px-1.5 py-0.5 text-[12px] font-normal tabular-nums">
                    1
                  </kbd>
                </button>

                <button
                  type="button"
                  disabled={submitting || loadingNext}
                  onClick={() => void submitVote("empate")}
                  className="flex items-center justify-between border border-[#B8C4CC] bg-white px-4 py-3 text-[15px] font-medium text-[#14191F] transition-colors hover:border-[#14191F] hover:bg-[#F7F9F8] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0E4D92] disabled:opacity-50"
                >
                  <span>Empate</span>
                  <kbd className="border border-[#D5DDE2] bg-[#F4F6F4] px-1.5 py-0.5 text-[12px] font-normal text-[#4F5D6B] tabular-nums">
                    2
                  </kbd>
                </button>

                <button
                  type="button"
                  disabled={submitting || loadingNext}
                  onClick={() => void submitVote("b")}
                  className="flex items-center justify-between border border-[#0E4D92] bg-[#0E4D92] px-4 py-3 text-[15px] font-medium text-white transition-colors hover:bg-[#0A3B72] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0E4D92] disabled:opacity-50"
                >
                  <span>Prefiero B</span>
                  <kbd className="border border-white/30 bg-white/10 px-1.5 py-0.5 text-[12px] font-normal tabular-nums">
                    3
                  </kbd>
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#6B7885]">
              <span>
                Atajos de teclado: 1 para A, 2 para empate, 3 para B.
              </span>
              <span className="tabular-nums sm:hidden">
                Sesión: {sessionCount} {sessionCount === 1 ? "voto" : "votos"}
              </span>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2 text-[15px] font-medium text-[#14191F]">
                <span className="inline-flex h-5 w-5 items-center justify-center bg-[#116A4B] text-white">
                  <CheckIcon className="h-3.5 w-3.5" />
                </span>
                <span>
                  Voto registrado:{" "}
                  {reveal.ganador === "a"
                    ? `preferiste ${reveal.lado_a.nombre}`
                    : reveal.ganador === "b"
                      ? `preferiste ${reveal.lado_b.nombre}`
                      : "empate editorial"}
                </span>
              </div>
              <p className="text-[13px] text-[#4F5D6B] tabular-nums">
                Llevas {sessionCount}{" "}
                {sessionCount === 1 ? "voto" : "votos"} en esta sesión y el
                archivo suma {reveal.votos_totales_arena}{" "}
                {reveal.votos_totales_arena === 1
                  ? "duelo humano"
                  : "duelos humanos"}
                .
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Link
                href="/leaderboard"
                className="inline-flex h-10 items-center border border-[#D5DDE2] bg-white px-4 text-[14px] font-medium text-[#14191F] transition-colors hover:border-[#0E4D92] hover:text-[#0E4D92]"
              >
                Ver Leaderboard
              </Link>
              <button
                type="button"
                disabled={loadingNext}
                onClick={() => void loadMatch(selectedGenre, match.prompt.id)}
                className="inline-flex h-10 items-center gap-2 border border-[#0E4D92] bg-[#0E4D92] px-5 text-[14px] font-medium text-white transition-colors hover:bg-[#0A3B72] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0E4D92] disabled:opacity-50"
              >
                <span>{loadingNext ? "Cargando..." : "Siguiente duelo"}</span>
                <kbd className="border border-white/30 bg-white/10 px-1.5 py-0.5 text-[11px] font-normal">
                  Enter
                </kbd>
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
