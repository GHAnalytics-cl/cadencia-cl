"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { DownloadIcon } from "@/components/Icons";
import { ProseText } from "@/components/ProseText";
import { formatGenre, formatLeague, formatNum, formatPct } from "@/lib/format";
import type {
  ArenaPrompt,
  CorpusModelMeta,
  EloMode,
  League,
  LiveLeaderboardModel,
  LiveLeaderboardResponse,
  ModelResponseItem,
} from "@/lib/types";

interface LeaderboardViewProps {
  initialData: LiveLeaderboardResponse;
  prompts: ArenaPrompt[];
  corpusModels: CorpusModelMeta[];
  respuestas: Record<string, Record<string, ModelResponseItem>>;
}

type SortKey =
  | "elo"
  | "nota_revisor"
  | "slopbench_cl"
  | "fast_detectgpt_p90_pct"
  | "burstiness_cv"
  | "flags_plantilla"
  | "z_dist_corpus_cl";

const LOWER_IS_BETTER = new Set<SortKey>([
  "slopbench_cl",
  "flags_plantilla",
  "z_dist_corpus_cl",
]);

function getEloForMode(
  model: LiveLeaderboardModel,
  mode: EloMode
): {
  elo: number | null;
  ci95: [number, number] | null;
  duels: number;
  wins: number;
  losses: number;
  ties: number;
} {
  if (mode === "jueces") {
    return {
      elo: model.elo_bt,
      ci95: model.elo_ci95,
      duels: model.duelos_n,
      wins: model.victorias,
      losses: model.derrotas,
      ties: model.empates,
    };
  }
  if (mode === "arena") {
    return {
      elo: model.elo_arena,
      ci95: model.elo_arena_ci95,
      duels: model.duelos_arena,
      wins: model.wins_arena,
      losses: model.losses_arena,
      ties: model.ties_arena,
    };
  }
  return {
    elo: model.elo_combinado,
    ci95: model.elo_combinado_ci95,
    duels: model.duelos_combinado,
    wins: model.wins_combinado,
    losses: model.losses_combinado,
    ties: model.ties_combinado,
  };
}

function genreCellBg(metric: "nota_revisor" | "slopbench_cl", val: number | null): string {
  if (val === null) return "bg-[#F7F9F8] text-[#6B7885]";
  if (metric === "nota_revisor") {
    if (val >= 95) return "bg-[#E2F1EA] text-[#0E563D] font-medium";
    if (val >= 88) return "bg-[#EFF7F3] text-[#14191F]";
    if (val >= 80) return "bg-[#FFFFFF] text-[#14191F]";
    return "bg-[#FDF4E7] text-[#A65D03] font-medium";
  }
  if (val <= 6.5) return "bg-[#E2F1EA] text-[#0E563D] font-medium";
  if (val <= 8.5) return "bg-[#EFF7F3] text-[#14191F]";
  if (val <= 11) return "bg-[#FFFFFF] text-[#14191F]";
  return "bg-[#FDF4E7] text-[#A65D03] font-medium";
}

export function LeaderboardView({
  initialData,
  prompts,
  corpusModels,
  respuestas,
}: LeaderboardViewProps) {
  const [leagueFilter, setLeagueFilter] = useState<"todos" | League>("todos");
  const [eloMode, setEloMode] = useState<EloMode>("combinado");
  const [sortKey, setSortKey] = useState<SortKey>("elo");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [matrixMetric, setMatrixMetric] = useState<
    "nota_revisor" | "slopbench_cl"
  >("nota_revisor");

  const [selectedPromptId, setSelectedPromptId] = useState<string>(
    prompts[0]?.id ?? ""
  );
  const [compareModelA, setCompareModelA] = useState<string>(
    corpusModels[0]?.id ?? ""
  );
  const [compareModelB, setCompareModelB] = useState<string>(
    corpusModels[1]?.id ?? corpusModels[0]?.id ?? ""
  );

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((prev) => (prev === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir(LOWER_IS_BETTER.has(key) ? "asc" : "desc");
    }
  };

  const filteredAndSorted = useMemo(() => {
    const base =
      leagueFilter === "todos"
        ? initialData.modelos
        : initialData.modelos.filter((m) => m.liga === leagueFilter);

    return [...base].sort((a, b) => {
      const valOf = (m: LiveLeaderboardModel): number | null => {
        if (sortKey === "elo") return getEloForMode(m, eloMode).elo;
        return m[sortKey];
      };
      const va = valOf(a);
      const vb = valOf(b);

      if (va === null && vb === null) {
        return (b.nota_revisor ?? 0) - (a.nota_revisor ?? 0);
      }
      if (va === null) return 1;
      if (vb === null) return -1;
      if (va === vb) {
        return (b.nota_revisor ?? 0) - (a.nota_revisor ?? 0);
      }
      return sortDir === "desc" ? vb - va : va - vb;
    });
  }, [eloMode, initialData.modelos, leagueFilter, sortDir, sortKey]);

  const orderedGenres = useMemo(() => {
    const preferredOrder = [
      "columna",
      "noticia",
      "editorial",
      "reportaje",
      "reescritura",
      "correo",
      "chat",
      "minuta",
      "comunicado",
      "linkedin",
      "formato",
    ];
    const byId = new Map(initialData.generos.map((g) => [g.id, g]));
    const ordered = preferredOrder
      .map((id) => byId.get(id))
      .filter((g): g is NonNullable<typeof g> => Boolean(g));
    for (const g of initialData.generos) {
      if (!preferredOrder.includes(g.id)) ordered.push(g);
    }
    return ordered;
  }, [initialData.generos]);

  const selectedPrompt = useMemo(
    () => prompts.find((p) => p.id === selectedPromptId) ?? prompts[0] ?? null,
    [prompts, selectedPromptId]
  );

  const sampleA = selectedPrompt
    ? respuestas[selectedPrompt.id]?.[compareModelA] ?? null
    : null;
  const sampleB = selectedPrompt
    ? respuestas[selectedPrompt.id]?.[compareModelB] ?? null
    : null;

  const modelNameById = useMemo(
    () => new Map(corpusModels.map((m) => [m.id, m.nombre])),
    [corpusModels]
  );

  const renderSortButton = (label: string, key: SortKey, sublabel?: string) => {
    const active = sortKey === key;
    const arrow = active ? (sortDir === "desc" ? "↓" : "↑") : "";
    return (
      <button
        type="button"
        onClick={() => handleSort(key)}
        className={`group inline-flex flex-col items-end text-right font-medium transition-colors ${
          active ? "text-[#0E4D92]" : "text-[#4F5D6B] hover:text-[#14191F]"
        }`}
      >
        <span className="inline-flex items-center gap-1 whitespace-nowrap">
          <span>{label}</span>
          {arrow ? (
            <span className="text-[11px]" aria-hidden="true">
              {arrow}
            </span>
          ) : null}
        </span>
        {sublabel ? (
          <span className="text-[11px] font-normal text-[#6B7885]">
            {sublabel}
          </span>
        ) : null}
      </button>
    );
  };

  return (
    <div className="space-y-8">
      {/* Header and controls */}
      <div className="space-y-4 border-b border-[#D5DDE2] pb-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="font-editorial text-[28px] font-medium leading-[1.15] tracking-[-0.02em] text-[#14191F] sm:text-[32px]">
              Leaderboard Bench v5
            </h1>
            <p className="mt-1 text-[14px] text-[#4F5D6B] tabular-nums">
              {initialData.n_prompts} encargos en {orderedGenres.length} géneros
              chilenos. {initialData.duelos_jueces_total} duelos de jueces LLM y{" "}
              {initialData.votos_arena}{" "}
              {initialData.votos_arena === 1
                ? "voto humano"
                : "votos humanos"}{" "}
              en Arena.
            </p>
          </div>

          <a
            href="/api/export"
            className="inline-flex h-9 shrink-0 self-start items-center gap-1.5 border border-[#D5DDE2] bg-white px-3.5 text-[13px] font-medium text-[#14191F] transition-colors hover:border-[#0E4D92] hover:text-[#0E4D92] sm:self-auto"
          >
            <DownloadIcon className="h-3.5 w-3.5" />
            Exportar JSONL
          </a>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2.5">
          {/* League filter */}
          <div
            role="group"
            aria-label="Filtrar por liga"
            className="inline-flex flex-wrap border border-[#D5DDE2] bg-white text-[13px]"
          >
            {(
              [
                { value: "todos", label: "Todos" },
                { value: "frontier", label: "Frontier" },
                { value: "local", label: "Local Apple Silicon" },
              ] as const
            ).map((opt) => {
              const active = leagueFilter === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setLeagueFilter(opt.value)}
                  className={`px-3 py-1.5 font-medium transition-colors ${
                    active
                      ? "bg-[#14191F] text-white"
                      : "text-[#4F5D6B] hover:text-[#14191F]"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Elo source toggle */}
          <div
            role="group"
            aria-label="Origen del Elo"
            className="inline-flex flex-wrap border border-[#D5DDE2] bg-white text-[13px]"
          >
            {(
              [
                { value: "jueces", label: "Elo Jueces LLM" },
                { value: "arena", label: "Elo Arena Humana" },
                { value: "combinado", label: "Combinado" },
              ] as const
            ).map((opt) => {
              const active = eloMode === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setEloMode(opt.value)}
                  className={`px-3 py-1.5 font-medium transition-colors ${
                    active
                      ? "bg-[#0E4D92] text-white"
                      : "text-[#4F5D6B] hover:text-[#14191F]"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Main leaderboard table */}
      <section aria-label="Tabla principal de modelos" className="space-y-2.5">
        {eloMode === "arena" && initialData.votos_arena === 0 ? (
          <div className="border border-[#D5DDE2] bg-[#F7F9F8] px-4 py-3 text-[13px] text-[#4F5D6B]">
            Todavía no hay votos humanos registrados en la Arena. Emite duelos
            en la pestaña Arena ciega para calcular el Elo Bradley-Terry humano
            en vivo.
          </div>
        ) : null}

        <div className="overflow-x-auto border border-[#D5DDE2] bg-white">
          <table className="w-full min-w-[900px] border-collapse text-left text-[14px]">
            <thead>
              <tr className="border-b border-[#D5DDE2] bg-[#F7F9F8] text-[12px] text-[#4F5D6B]">
                <th className="w-10 px-4 py-3 font-medium">#</th>
                <th className="min-w-[210px] px-4 py-3 font-medium">Modelo</th>
                <th className="whitespace-nowrap px-4 py-3 font-medium">Liga</th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton("Elo ciego", "elo", "IC 95%")}
                </th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton("Revisor v5", "nota_revisor", "sobre 100")}
                </th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton("SlopBench-CL", "slopbench_cl", "menor mejor")}
                </th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton(
                    "Fast-DetectGPT P90",
                    "fast_detectgpt_p90_pct",
                    "pasa humano CL"
                  )}
                </th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton("Burstiness", "burstiness_cv", "CV oraciones")}
                </th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton("Plantillas", "flags_plantilla", "menor mejor")}
                </th>
                <th className="px-4 py-3 text-right">
                  {renderSortButton(
                    "Distancia Z",
                    "z_dist_corpus_cl",
                    "menor mejor"
                  )}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5ECEF]">
              {filteredAndSorted.map((model, index) => {
                const eloInfo = getEloForMode(model, eloMode);
                return (
                  <tr
                    key={model.id}
                    className="transition-colors hover:bg-[#F7F9F8]"
                  >
                    <td className="px-4 py-3.5 text-[13px] text-[#6B7885] tabular-nums">
                      {index + 1}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="font-semibold text-[#14191F]">
                        {model.nombre}
                      </div>
                      <div className="mt-0.5 text-[12px] text-[#5B6875] tabular-nums">
                        {(() => {
                          const skillLabel = model.skill_version
                            .toLowerCase()
                            .includes("sin skill")
                            ? "Sin Skill (Base)"
                            : `Skill ${model.skill_version}`;
                          return model.tamano === "API"
                            ? skillLabel
                            : `${model.tamano}, ${skillLabel}`;
                        })()}
                        {eloInfo.duels > 0
                          ? `, ${eloInfo.wins}-${eloInfo.losses}${eloInfo.ties > 0 ? `-${eloInfo.ties}` : ""} (${eloInfo.duels} ${eloInfo.duels === 1 ? "duelo" : "duelos"})`
                          : ", sin duelos A/B en este modo"}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-[13px]">
                      <span
                        className={`inline-block border px-2 py-0.5 text-[12px] ${
                          model.liga === "frontier"
                            ? "border-[#C5D8EC] bg-[#EBF2FA] text-[#0E4D92]"
                            : "border-[#C7E0D5] bg-[#EAF5F0] text-[#116A4B]"
                        }`}
                      >
                        {formatLeague(model.liga)}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      <div className="font-semibold text-[#14191F]">
                        {eloInfo.elo !== null ? formatNum(eloInfo.elo, 1) : "—"}
                      </div>
                      {eloInfo.ci95 ? (
                        <div className="text-[11px] text-[#6B7885]">
                          {formatNum(eloInfo.ci95[0], 0)}–
                          {formatNum(eloInfo.ci95[1], 0)}
                          {eloInfo.duels > 0 && eloInfo.duels < 5
                            ? " (pocos duelos)"
                            : ""}
                        </div>
                      ) : eloInfo.duels > 0 && eloInfo.duels < 5 ? (
                        <div className="text-[11px] text-[#6B7885]">
                          n={eloInfo.duels} (preliminar)
                        </div>
                      ) : null}
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      <div
                        className={`font-medium ${
                          model.nota_revisor !== null &&
                          model.nota_revisor >= 90
                            ? "text-[#116A4B]"
                            : "text-[#14191F]"
                        }`}
                      >
                        {formatNum(model.nota_revisor, 1)}
                      </div>
                      <div className="text-[11px] text-[#6B7885]">
                        {formatPct(model.aprobados_pct, 0)} aprob.
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      <span
                        className={
                          model.slopbench_cl !== null &&
                          model.slopbench_cl <= 7
                            ? "font-medium text-[#116A4B]"
                            : "text-[#14191F]"
                        }
                      >
                        {formatNum(model.slopbench_cl, 2)}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      <div>{formatPct(model.fast_detectgpt_p90_pct, 1)}</div>
                      {model.fast_detectgpt_media !== null ? (
                        <div className="text-[11px] text-[#6B7885]">
                          media {formatNum(model.fast_detectgpt_media, 2)}
                        </div>
                      ) : null}
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      {formatNum(model.burstiness_cv, 3)}
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      <span
                        className={
                          model.flags_plantilla === 0
                            ? "font-medium text-[#116A4B]"
                            : model.flags_plantilla !== null &&
                                model.flags_plantilla > 5
                              ? "font-medium text-[#A65D03]"
                              : "text-[#14191F]"
                        }
                      >
                        {model.flags_plantilla ?? "—"}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">
                      {formatNum(model.z_dist_corpus_cl, 3)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Empirical validation strip: Elo correlations + Track B-v2 summary */}
        {initialData.correlacion_elo_vs_metricas || initialData.track_b_v2 ? (
          <div className="grid grid-cols-1 divide-y divide-[#D5DDE2] border border-[#D5DDE2] bg-white lg:grid-cols-2 lg:divide-x lg:divide-y-0">
            {initialData.correlacion_elo_vs_metricas ? (
              <div className="min-w-0 px-5 py-4">
                <div className="text-[13px] font-semibold text-[#14191F]">
                  Correlación Bradley-Terry Elo vs métricas automáticas
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2 text-[13px] tabular-nums sm:grid-cols-3">
                  {(
                    [
                      { key: "nota_revisor", label: "Revisor v5" },
                      {
                        key: "fast_detectgpt_p90_pct",
                        label: "Fast-DetectGPT P90",
                      },
                      { key: "slopbench_cl", label: "SlopBench-CL" },
                    ] as const
                  ).map(({ key, label }) => {
                    const m = initialData.correlacion_elo_vs_metricas?.[key];
                    const rho = m?.spearman?.coeficiente ?? null;
                    const pVal = m?.spearman?.p_valor ?? null;
                    const rVal = m?.pearson?.coeficiente ?? null;
                    return (
                      <div
                        key={key}
                        className="border border-[#E5ECEF] bg-[#F7F9F8] px-3 py-2"
                      >
                        <div className="text-[12px] text-[#5B6875]">{label}</div>
                        <div className="mt-0.5 font-semibold text-[#14191F]">
                          ρ = {formatNum(rho, 2)}
                          <span className="ml-1.5 text-[12px] font-normal text-[#5B6875]">
                            (r = {formatNum(rVal, 2)})
                          </span>
                        </div>
                        <div className="text-[11px] text-[#6B7885]">
                          {pVal !== null ? `p = ${formatNum(pVal, 3)}` : "—"}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {initialData.track_b_v2 ? (
              <div className="min-w-0 px-5 py-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="text-[13px] font-semibold text-[#14191F]">
                    Track B-v2: Test de Turing Justo (pre-2022)
                  </div>
                  <Link
                    href="/turing"
                    className="text-[12px] font-medium text-[#0E4D92] hover:underline"
                  >
                    Abrir Test de Turing
                  </Link>
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2 text-[13px] tabular-nums sm:grid-cols-3">
                  <div className="border border-[#E5ECEF] bg-[#F7F9F8] px-3 py-2">
                    <div className="text-[12px] text-[#5B6875]">
                      Paridad editorial
                    </div>
                    <div className="mt-0.5 font-semibold text-[#116A4B]">
                      {initialData.track_b_v2.resultados_turing?.con_pauta
                        ? formatPct(
                            initialData.track_b_v2.resultados_turing.con_pauta
                              .paridad_y_pct,
                            1
                          )
                        : "—"}
                    </div>
                    <div className="text-[11px] text-[#6B7885]">
                      {initialData.track_b_v2.resultados_turing
                        ?.n_veredictos_totales ?? 0}{" "}
                      veredictos (con/sin pauta)
                    </div>
                  </div>

                  <div className="border border-[#E5ECEF] bg-[#F7F9F8] px-3 py-2">
                    <div className="text-[12px] text-[#5B6875]">
                      Fast-DetectGPT P90
                    </div>
                    <div className="mt-0.5 font-semibold text-[#14191F]">
                      {initialData.track_b_v2.fast_detectgpt?.fuentes
                        ?.t2_opus55_v5
                        ? formatPct(
                            initialData.track_b_v2.fast_detectgpt.fuentes
                              .t2_opus55_v5.pasa_p90_humano_pct,
                            1
                          )
                        : "—"}{" "}
                      <span className="text-[12px] font-normal text-[#5B6875]">
                        vs{" "}
                        {initialData.track_b_v2.fast_detectgpt?.fuentes
                          ?.t2_humano_limpio
                          ? formatPct(
                              initialData.track_b_v2.fast_detectgpt.fuentes
                                .t2_humano_limpio.pasa_p90_humano_pct,
                              1
                            )
                          : "—"}
                      </span>
                    </div>
                    <div className="text-[11px] text-[#6B7885]">
                      Opus v5 vs humano limpio
                    </div>
                  </div>

                  <div className="border border-[#E5ECEF] bg-[#F7F9F8] px-3 py-2">
                    <div className="text-[12px] text-[#5B6875]">
                      Higiene pre-2022
                    </div>
                    <div className="mt-0.5 font-semibold text-[#14191F]">
                      {initialData.track_b_v2.edit_ratio_medio !== null &&
                      initialData.track_b_v2.edit_ratio_medio !== undefined
                        ? formatPct(
                            initialData.track_b_v2.edit_ratio_medio * 100,
                            2
                          )
                        : "—"}
                    </div>
                    <div className="text-[11px] text-[#6B7885]">
                      {initialData.track_b_v2.n_items} artículos,{" "}
                      {initialData.track_b_v2.medios_distintos ?? "—"} medios
                    </div>
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>

      {/* 11 Chilean Genres Matrix */}
      <section aria-label="Matriz por 11 géneros chilenos" className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="font-editorial text-[22px] font-medium text-[#14191F]">
              Rendimiento por los 11 géneros chilenos
            </h2>
            <p className="text-[13px] text-[#4F5D6B]">
              Desglose por género sobre los 40 encargos de Bench v5.
            </p>
          </div>

          <div
            role="group"
            aria-label="Métrica de la matriz"
            className="inline-flex self-start border border-[#D5DDE2] bg-white text-[13px]"
          >
            <button
              type="button"
              aria-pressed={matrixMetric === "nota_revisor"}
              onClick={() => setMatrixMetric("nota_revisor")}
              className={`px-3 py-1.5 font-medium ${
                matrixMetric === "nota_revisor"
                  ? "bg-[#0E4D92] text-white"
                  : "text-[#4F5D6B] hover:text-[#14191F]"
              }`}
            >
              Revisor v5
            </button>
            <button
              type="button"
              aria-pressed={matrixMetric === "slopbench_cl"}
              onClick={() => setMatrixMetric("slopbench_cl")}
              className={`px-3 py-1.5 font-medium ${
                matrixMetric === "slopbench_cl"
                  ? "bg-[#0E4D92] text-white"
                  : "text-[#4F5D6B] hover:text-[#14191F]"
              }`}
            >
              SlopBench-CL
            </button>
          </div>
        </div>

        <div className="overflow-x-auto border border-[#D5DDE2] bg-white">
          <table className="w-full min-w-[960px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-[#D5DDE2] bg-[#F7F9F8] text-[#4F5D6B]">
                <th className="sticky left-0 z-10 border-r border-[#D5DDE2] bg-[#F7F9F8] px-4 py-3 text-left font-medium">
                  Modelo
                </th>
                {orderedGenres.map((genre) => (
                  <th
                    key={genre.id}
                    className="px-2.5 py-3 text-center font-medium"
                  >
                    <div>{formatGenre(genre.id)}</div>
                    <div className="text-[11px] font-normal text-[#6B7885] tabular-nums">
                      n={genre.n_prompts}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5ECEF]">
              {filteredAndSorted.map((model) => (
                <tr key={model.id}>
                  <td className="sticky left-0 z-10 border-r border-[#D5DDE2] bg-white px-4 py-3 font-medium text-[#14191F] whitespace-nowrap">
                    {model.nombre}
                  </td>
                  {orderedGenres.map((genre) => {
                    const cat = model.por_categoria[genre.id];
                    const val =
                      matrixMetric === "nota_revisor"
                        ? (cat?.nota_revisor ?? null)
                        : (cat?.slopbench_cl ?? null);
                    return (
                      <td
                        key={genre.id}
                        className={`border-l border-[#E5ECEF]/70 px-2.5 py-3 text-center tabular-nums ${genreCellBg(
                          matrixMetric,
                          val
                        )}`}
                      >
                        {formatNum(val, 1)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Side-by-side real sample comparator */}
      <section aria-label="Comparador de muestras reales" className="space-y-4">
        <div>
          <h2 className="font-editorial text-[22px] font-medium text-[#14191F]">
            Comparador de muestras reales
          </h2>
          <p className="text-[13px] text-[#4F5D6B]">
            Elige cualquier encargo de Bench v5 y dos modelos para leer sus
            textos lado a lado con sus métricas reales.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 border border-[#D5DDE2] bg-white p-4 md:grid-cols-3">
          <div className="space-y-1">
            <label
              htmlFor="cmp-prompt"
              className="block text-[12px] font-medium text-[#4F5D6B]"
            >
              Encargo ({prompts.length} disponibles)
            </label>
            <select
              id="cmp-prompt"
              value={selectedPromptId}
              onChange={(e) => setSelectedPromptId(e.target.value)}
              className="h-9 w-full border border-[#D5DDE2] bg-[#F7F9F8] px-2.5 text-[13px] text-[#14191F] focus:border-[#0E4D92] focus:bg-white focus:outline-none"
            >
              {prompts.map((p) => (
                <option key={p.id} value={p.id}>
                  [{formatGenre(p.categoria)}] {p.id}:{" "}
                  {p.user.slice(0, 62)}
                  {p.user.length > 62 ? "…" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label
              htmlFor="cmp-model-a"
              className="block text-[12px] font-medium text-[#4F5D6B]"
            >
              Columna izquierda
            </label>
            <select
              id="cmp-model-a"
              value={compareModelA}
              onChange={(e) => setCompareModelA(e.target.value)}
              className="h-9 w-full border border-[#D5DDE2] bg-[#F7F9F8] px-2.5 text-[13px] text-[#14191F] focus:border-[#0E4D92] focus:bg-white focus:outline-none"
            >
              {corpusModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.nombre}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label
              htmlFor="cmp-model-b"
              className="block text-[12px] font-medium text-[#4F5D6B]"
            >
              Columna derecha
            </label>
            <select
              id="cmp-model-b"
              value={compareModelB}
              onChange={(e) => setCompareModelB(e.target.value)}
              className="h-9 w-full border border-[#D5DDE2] bg-[#F7F9F8] px-2.5 text-[13px] text-[#14191F] focus:border-[#0E4D92] focus:bg-white focus:outline-none"
            >
              {corpusModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.nombre}
                </option>
              ))}
            </select>
          </div>
        </div>

        {selectedPrompt ? (
          <div className="border border-[#D5DDE2] bg-white">
            <div className="border-b border-[#D5DDE2] border-l-[3px] border-l-[#0E4D92] bg-[#F7F9F8] px-5 py-3.5 text-[14px] leading-[1.6] text-[#14191F]">
              <span className="mr-2 bg-[#EBF2FA] px-2 py-0.5 text-[12px] font-medium text-[#0E4D92]">
                {selectedPrompt.etiqueta_categoria}
              </span>
              {selectedPrompt.user}
            </div>

            <div className="grid grid-cols-1 divide-y divide-[#D5DDE2] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
              {[
                { modelId: compareModelA, sample: sampleA },
                { modelId: compareModelB, sample: sampleB },
              ].map((col, idx) => (
                <article key={`${col.modelId}-${idx}`} className="min-w-0">
                  <header className="border-b border-[#D5DDE2] bg-white px-5 py-3.5 sm:px-7">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-[15px] font-semibold text-[#14191F]">
                        {modelNameById.get(col.modelId) ?? col.modelId}
                      </h3>
                      <span className="text-[12px] text-[#5B6875] tabular-nums">
                        {col.sample?.metricas.palabras ?? 0} palabras
                      </span>
                    </div>
                    {col.sample ? (
                      <div className="mt-2.5 grid grid-cols-4 gap-2 border-t border-[#E5ECEF] pt-2.5 text-[12px] tabular-nums">
                        <div>
                          <div className="text-[#6B7885]">Revisor v5</div>
                          <div className="font-medium text-[#14191F]">
                            {formatNum(col.sample.metricas.nota_revisor, 1)}
                          </div>
                        </div>
                        <div>
                          <div className="text-[#6B7885]">SlopBench</div>
                          <div className="font-medium text-[#14191F]">
                            {formatNum(col.sample.metricas.slopbench_cl, 1)}
                          </div>
                        </div>
                        <div>
                          <div className="text-[#6B7885]">IA-ismos/1k</div>
                          <div className="font-medium text-[#14191F]">
                            {formatNum(col.sample.metricas.ia_ismos_1k, 2)}
                          </div>
                        </div>
                        <div>
                          <div className="text-[#6B7885]">Burstiness</div>
                          <div className="font-medium text-[#14191F]">
                            {formatNum(col.sample.metricas.burstiness_cv, 3)}
                          </div>
                        </div>
                      </div>
                    ) : null}
                  </header>

                  <div className="px-5 py-6 sm:px-7">
                    {col.sample ? (
                      <ProseText
                        text={col.sample.texto}
                        isJsonFormat={Boolean(
                          selectedPrompt.restricciones.formato_json
                        )}
                      />
                    ) : (
                      <p className="text-[14px] text-[#5B6875]">
                        Sin respuesta registrada para este modelo.
                      </p>
                    )}
                  </div>
                </article>
              ))}
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}
