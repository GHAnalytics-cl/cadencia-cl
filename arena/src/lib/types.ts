export type League = "frontier" | "local";

export type WinnerChoice = "a" | "b" | "empate";

export type EloMode = "combinado" | "jueces" | "arena";

export interface GenreInfo {
  id: string;
  etiqueta: string;
  n_prompts: number;
}

export interface PromptRestrictions {
  min_palabras?: number | null;
  max_palabras?: number | null;
  formato_json?: boolean;
  permitir_markdown?: boolean;
}

export interface ArenaPrompt {
  id: string;
  categoria: string;
  etiqueta_categoria: string;
  system: string;
  user: string;
  restricciones: PromptRestrictions;
}

export interface ResponseMetrics {
  nota_revisor: number | null;
  veredicto: string | null;
  prob_humano: number | null;
  slopbench_cl: number | null;
  ia_ismos_1k: number | null;
  burstiness_cv: number | null;
  mtld: number | null;
  hechos_cobertura: number | null;
  fidelidad_alertas: number | null;
  bloqueantes: string[];
  plantilla_flags: string[];
  palabras: number;
}

export interface ModelResponseItem {
  prompt_id: string;
  modelo_id: string;
  texto: string;
  metricas: ResponseMetrics;
}

export interface CategoryScore {
  categoria: string;
  n: number;
  nota_revisor: number | null;
  aprobados_pct: number | null;
  bloqueantes_pct: number | null;
  slopbench_cl: number | null;
  ia_ismos_1k: number | null;
  burstiness_cv: number | null;
  hechos_cobertura: number | null;
  fidelidad_alertas: number | null;
  flags_plantilla: number | null;
  duelos_n: number;
  victorias: number;
  derrotas: number;
  empates: number;
  tasa_victoria_pct: number | null;
}

export interface LeaderboardModel {
  id: string;
  nombre: string;
  familia: string;
  liga: League;
  skill_version: string;
  tamano: string;
  puesto_global: number | null;
  puesto_liga: number | null;
  elo_bt: number | null;
  elo_ci95: [number, number] | null;
  duelos_n: number;
  victorias: number;
  derrotas: number;
  empates: number;
  tasa_victoria_pct: number | null;
  nota_revisor: number | null;
  aprobados_pct: number | null;
  bloqueantes_pct: number | null;
  prob_humano: number | null;
  slopbench_cl: number | null;
  ia_ismos_1k: number | null;
  burstiness_cv: number | null;
  mtld: number | null;
  flags_plantilla: number | null;
  tautologia_noticias: number | null;
  rep_4gramas_pct: number | null;
  atribucion_prensa_ratio: number | null;
  z_dist_corpus_cl: number | null;
  hechos_cobertura: number | null;
  fidelidad_alertas: number | null;
  fast_detectgpt_media: number | null;
  fast_detectgpt_mediana: number | null;
  fast_detectgpt_p90_pct: number | null;
  fast_detectgpt_n: number | null;
  por_categoria: Record<string, CategoryScore>;
}

export interface BaseJudgeDuel {
  prompt_id: string;
  categoria?: string;
  modelo_a: string;
  modelo_b: string;
  ganador: WinnerChoice;
  juez?: string | null;
}

export interface FastDetectGptRef {
  scorer: string;
  umbral_p90_humano: number;
  humano_test?: {
    n: number;
    media: number;
    mediana: number;
    pasa_p90_humano_pct: number;
  };
}

export interface EloCorrelationMetric {
  direccion_esperada?: string;
  n_modelos: number;
  pearson?: {
    coeficiente: number | null;
    p_valor: number | null;
    n: number;
  };
  spearman?: {
    coeficiente: number | null;
    p_valor: number | null;
    n: number;
  };
}

export interface TrackBResultadosModo {
  n_veredictos: number;
  paridad_y_pct: number;
  paridad_ic95?: [number, number] | null;
  evasion_turing_pct: number;
  evasion_ic95?: [number, number] | null;
  acuerdo_interjuez_ganador_pct?: number | null;
  acuerdo_interjuez_turing_pct?: number | null;
}

export interface TrackBFastDetectSource {
  n: number;
  media: number;
  mediana: number;
  pasa_p90_humano_pct: number;
}

export interface TrackBMetadata {
  disponible: boolean;
  titulo?: string;
  generos?: string[];
  n_items: number;
  medios_distintos?: number | null;
  nota_revisor_humano_raw?: number | null;
  nota_revisor_humano_limpio?: number | null;
  edit_ratio_medio?: number | null;
  edicion_llm_aceptadas?: number | null;
  resultados_turing?: {
    n_articulos?: number;
    n_veredictos_totales?: number;
    con_pauta?: TrackBResultadosModo | null;
    modo_lector_sin_pauta?: TrackBResultadosModo | null;
  } | null;
  fast_detectgpt?: {
    scorer?: string;
    umbral_p90_humano?: number;
    fuentes?: Record<string, TrackBFastDetectSource>;
  } | null;
  referencia_v1?: {
    nombre: string;
    n: number;
    turing?: {
      evasion_y_pct: number;
      paridad_y_gana_o_empata_pct: number;
    };
  } | null;
  nota_higiene?: string;
}

export interface LeaderboardSnapshot {
  version: string;
  generado_en: string;
  revisor_version: string;
  n_prompts: number;
  generos: GenreInfo[];
  modelos: LeaderboardModel[];
  duelos_llm: BaseJudgeDuel[];
  fast_detectgpt_ref?: FastDetectGptRef | null;
  track_b_v2?: TrackBMetadata | null;
  correlacion_elo_vs_metricas?: Record<string, EloCorrelationMetric> | null;
}

export interface CorpusModelMeta {
  id: string;
  nombre: string;
  familia: string;
  liga: League;
  skill_version: string;
  tamano: string;
}

export interface CorpusSnapshot {
  version: string;
  generado_en: string;
  revisor_version: string;
  n_prompts: number;
  generos: GenreInfo[];
  modelos: Record<string, CorpusModelMeta>;
  modeloLista: CorpusModelMeta[];
  prompts: ArenaPrompt[];
  respuestas: Record<string, Record<string, ModelResponseItem>>;
}

export interface ArenaVoteRecord {
  id: string;
  created_at: string;
  session_id: string;
  prompt_id: string;
  categoria: string;
  modelo_a: string;
  modelo_b: string;
  ganador: WinnerChoice;
  mas_humano: WinnerChoice | null;
  comentario: string | null;
}

export interface TuringVoteRecord {
  id: string;
  created_at: string;
  session_id: string;
  prompt_id: string;
  categoria: string;
  modelo_a: string;
  modelo_b: string;
  humano_side: "a" | "b";
  fuente_humana: string | null;
  anio_humano: number | null;
  modelo_ia: string;
  ganador: WinnerChoice;
  cual_es_humano: WinnerChoice;
  comentario: string | null;
}

export interface MatchCandidate {
  match_token: string;
  prompt: ArenaPrompt;
  lado_a: {
    texto: string;
    palabras: number;
  };
  lado_b: {
    texto: string;
    palabras: number;
  };
  generos: GenreInfo[];
  total_pares_disponibles: number;
  votos_totales_arena: number;
}

export interface ArenaVoteReveal {
  vote_id: string;
  ganador: WinnerChoice;
  mas_humano: WinnerChoice | null;
  lado_a: {
    modelo_id: string;
    nombre: string;
    liga: League;
    skill_version: string;
    tamano: string;
    metricas: ResponseMetrics;
  };
  lado_b: {
    modelo_id: string;
    nombre: string;
    liga: League;
    skill_version: string;
    tamano: string;
    metricas: ResponseMetrics;
  };
  votos_totales_arena: number;
  almacenamiento: "supabase" | "local-jsonl";
}

export interface TuringCorpusItem {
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
  modelo_ia_nombre: string;
  metricas_humano: Partial<ResponseMetrics>;
  metricas_ia: Partial<ResponseMetrics>;
}

export interface TuringStats {
  total_votos: number;
  evasion_turing_pct: number | null;
  evasion_ci95: [number, number] | null;
  paridad_editorial_pct: number | null;
  paridad_ci95: [number, number] | null;
  humano_identificado_pct: number | null;
  empate_identidad_pct: number | null;
  por_categoria: Array<{
    categoria: string;
    n: number;
    evasion_turing_pct: number;
    paridad_editorial_pct: number;
  }>;
}

export interface TuringMatchResponse {
  available: boolean;
  source?: "local-dir" | "supabase";
  total_items?: number;
  track_b_v2?: TrackBMetadata | null;
  setup_hint?: {
    env_var: string;
    default_local_path: string;
    supabase_table: string;
    track_b_v2?: TrackBMetadata | null;
  };
  match?: {
    match_token: string;
    prompt_id: string;
    categoria: string;
    pauta_system: string;
    pauta_user: string;
    lado_a: {
      texto: string;
      palabras: number;
    };
    lado_b: {
      texto: string;
      palabras: number;
    };
  };
  stats: TuringStats;
}

export interface TuringVoteReveal {
  vote_id: string;
  ganador: WinnerChoice;
  cual_es_humano: WinnerChoice;
  humano_side: "a" | "b";
  acerto_humano: boolean;
  ia_evadio_turing: boolean;
  ia_logro_paridad: boolean;
  lado_a: {
    es_humano: boolean;
    etiqueta: string;
    detalle: string;
    metricas: Partial<ResponseMetrics>;
  };
  lado_b: {
    es_humano: boolean;
    etiqueta: string;
    detalle: string;
    metricas: Partial<ResponseMetrics>;
  };
  stats: TuringStats;
  almacenamiento: "supabase" | "local-jsonl";
}

export interface LiveLeaderboardModel extends LeaderboardModel {
  elo_arena: number | null;
  elo_arena_ci95: [number, number] | null;
  duelos_arena: number;
  wins_arena: number;
  losses_arena: number;
  ties_arena: number;
  elo_combinado: number | null;
  elo_combinado_ci95: [number, number] | null;
  duelos_combinado: number;
  wins_combinado: number;
  losses_combinado: number;
  ties_combinado: number;
}

export interface LiveLeaderboardResponse {
  version: string;
  generado_en: string;
  revisor_version: string;
  n_prompts: number;
  generos: GenreInfo[];
  almacenamiento: "supabase" | "local-jsonl";
  votos_arena: number;
  votos_turing: number;
  duelos_jueces_total: number;
  fast_detectgpt_ref?: FastDetectGptRef | null;
  track_b_v2?: TrackBMetadata | null;
  correlacion_elo_vs_metricas?: Record<string, EloCorrelationMetric> | null;
  modelos: LiveLeaderboardModel[];
}
