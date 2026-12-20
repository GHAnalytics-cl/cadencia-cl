-- ============================================================================
-- Arena Cadencia-CL — Migración inicial (Supabase / PostgreSQL 15+)
-- ============================================================================
-- Todas las escrituras y lecturas sensibles pasan por Route Handlers del
-- servidor con SUPABASE_SERVICE_ROLE_KEY. Las tablas quedan cerradas a acceso
-- anónimo directo mediante RLS para proteger el corpus privado pre-2022
-- (turing_items) y evitar inyección directa de votos desde el navegador.

create extension if not exists pgcrypto;

-- ----------------------------------------------------------------------------
-- 1. Votos de la Arena Ciega A/B (modelos IA sobre bench_v5_40)
-- ----------------------------------------------------------------------------
create table if not exists public.arena_votes (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  session_id text not null check (char_length(session_id) between 1 and 128),
  prompt_id text not null check (char_length(prompt_id) between 1 and 128),
  categoria text not null check (char_length(categoria) between 1 and 64),
  modelo_a text not null check (char_length(modelo_a) between 1 and 128),
  modelo_b text not null check (char_length(modelo_b) between 1 and 128),
  ganador text not null check (ganador in ('a', 'b', 'empate')),
  mas_humano text check (mas_humano is null or mas_humano in ('a', 'b', 'empate')),
  comentario text check (comentario is null or char_length(comentario) <= 600),
  constraint arena_votes_distinct_models check (modelo_a <> modelo_b)
);

create index if not exists idx_arena_votes_created_at
  on public.arena_votes (created_at desc);

create index if not exists idx_arena_votes_prompt_models
  on public.arena_votes (prompt_id, modelo_a, modelo_b);

create index if not exists idx_arena_votes_session
  on public.arena_votes (session_id, created_at desc);

-- ----------------------------------------------------------------------------
-- 2. Votos del Test de Turing Justo (Track B-v2: humano pre-2022 vs IA)
-- ----------------------------------------------------------------------------
create table if not exists public.turing_votes (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  session_id text not null check (char_length(session_id) between 1 and 128),
  prompt_id text not null check (char_length(prompt_id) between 1 and 128),
  categoria text not null check (char_length(categoria) between 1 and 64),
  modelo_a text not null check (char_length(modelo_a) between 1 and 128),
  modelo_b text not null check (char_length(modelo_b) between 1 and 128),
  humano_side text not null check (humano_side in ('a', 'b')),
  fuente_humana text check (fuente_humana is null or char_length(fuente_humana) <= 128),
  anio_humano integer check (anio_humano is null or (anio_humano >= 1990 and anio_humano <= 2023)),
  modelo_ia text not null check (char_length(modelo_ia) between 1 and 128),
  ganador text not null check (ganador in ('a', 'b', 'empate')),
  cual_es_humano text not null check (cual_es_humano in ('a', 'b', 'empate')),
  comentario text check (comentario is null or char_length(comentario) <= 600)
);

create index if not exists idx_turing_votes_created_at
  on public.turing_votes (created_at desc);

create index if not exists idx_turing_votes_categoria
  on public.turing_votes (categoria, created_at desc);

create index if not exists idx_turing_votes_session
  on public.turing_votes (session_id, created_at desc);

-- ----------------------------------------------------------------------------
-- 3. Ítems privados de estudio Track B-v2 (opcional para despliegue privado)
--    NUNCA exponer a roles anon ni authenticated: contiene prensa pre-2022.
-- ----------------------------------------------------------------------------
create table if not exists public.turing_items (
  id text primary key check (char_length(id) between 1 and 128),
  categoria text not null check (char_length(categoria) between 1 and 64),
  pauta_system text not null default '',
  pauta_user text not null,
  texto_humano text not null,
  fuente_original text not null check (char_length(fuente_original) between 1 and 128),
  fecha_original text,
  anio_original integer check (anio_original is null or (anio_original >= 1990 and anio_original <= 2023)),
  texto_ia text not null,
  modelo_ia text not null check (char_length(modelo_ia) between 1 and 128),
  metricas_humano jsonb not null default '{}'::jsonb,
  metricas_ia jsonb not null default '{}'::jsonb,
  activo boolean not null default true,
  created_at timestamptz not null default now()
);

create index if not exists idx_turing_items_activo_categoria
  on public.turing_items (categoria)
  where activo = true;

-- ----------------------------------------------------------------------------
-- Row Level Security (defensa en profundidad)
-- ----------------------------------------------------------------------------
alter table public.arena_votes enable row level security;
alter table public.turing_votes enable row level security;
alter table public.turing_items enable row level security;

revoke all on public.arena_votes from anon, authenticated;
revoke all on public.turing_votes from anon, authenticated;
revoke all on public.turing_items from anon, authenticated;

-- Sin políticas permisivas para anon/authenticated: solo service_role
-- (usado exclusivamente en Route Handlers de Next.js) accede a estas tablas.
comment on table public.arena_votes is
  'Votos ciegos A/B de Arena Cadencia-CL (bench_v5_40). Acceso vía service_role.';
comment on table public.turing_votes is
  'Votos del Test de Turing Justo (Track B-v2). Acceso vía service_role.';
comment on table public.turing_items is
  'Corpus privado pre-2022 para estudio Turing. Acceso restringido exclusivamente a service_role.';
