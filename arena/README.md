# Arena Cadencia-CL

Aplicación web de evaluación ciega A/B, Test de Turing Justo (Track B-v2) y Leaderboard Público para **Bench v5** de prosa en español de Chile.

## Vistas

- **`/` — Arena ciega A/B**: compara dos respuestas anónimas sobre un encargo real de `bench_v5_40` (posiciones aleatorias y prioridad a pares menos votados), soporta atajos de teclado `1 / 2 / 3`, pregunta opcional de naturalidad humana y comentario editorial breve. Al votar revela ambos modelos y sus métricas reales (`Revisor v5`, `SlopBench-CL`, `IA-ismos/1k`, `Burstiness`).
- **`/turing` — Test de Turing Justo (Track B-v2)**: enfrenta prosa periodística chilena pre-2022 limpia contra modelos IA con Skill v5.0 sobre la misma pauta. Por higiene de derechos de autor, los textos humanos nunca se guardan en Git ni en `arena/src/data/`: se leen únicamente desde `CADENCIA_TURING_DIR` en local o desde la tabla privada `turing_items` en Supabase.
- **`/leaderboard` — Leaderboard Público Bench v5**: tabla ordenable con filtro por liga (`Todos`, `Frontier`, `Local Apple Silicon`), selector de Elo (`Elo Jueces LLM`, `Elo Arena Humana`, `Combinado` calculado en vivo con Bradley-Terry + IC 95% bootstrap), matriz de rendimiento por los 11 géneros chilenos y comparador lado a lado de muestras reales.

## Ejecución local

Requisitos: Node.js 22+ (probado en v24.14.1) y `pnpm`.

```bash
cd arena
pnpm install
pnpm dev
```

Abre `http://localhost:3000`.

Si no configuras Supabase, los votos se guardan automáticamente en `arena/.data/votes.jsonl` y `arena/.data/turing_votes.jsonl` (carpeta ignorada por Git).

Para habilitar el Test de Turing en local con tu carpeta privada Track B-v2:

```bash
CADENCIA_TURING_DIR=../datos/calibracion/bench_v5_humano_v2 pnpm dev
```

Si existe `../datos/calibracion/bench_v5_humano_v2` con `prompts.jsonl`, `humano_limpio.jsonl` y salidas IA (`.jsonl`), la app lo detecta automáticamente en desarrollo local.

## Despliegue en Vercel + Supabase

1. Crea un proyecto en Supabase y aplica la migración SQL:
   ```bash
   supabase db push
   # o ejecuta manualmente arena/supabase/migrations/001_arena_cadencia.sql en el SQL Editor
   ```
   La migración crea `arena_votes`, `turing_votes` y `turing_items` con RLS estricto: ningún rol `anon` ni `authenticated` puede leer `turing_items` ni inyectar votos directo desde el navegador. Toda lectura y escritura pasa por los Route Handlers del servidor con `SUPABASE_SERVICE_ROLE_KEY`.

2. En Vercel, importa el repositorio eligiendo **`arena`** como *Root Directory* y define las variables de entorno (ver `.env.example`):
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - Opcional: `CADENCIA_TOKEN_SECRET` (clave HMAC/AES para sellar tokens de duelos ciegos).

3. Si despliegas en público sin poblar `turing_items`, `/` y `/leaderboard` funcionan al 100 % y `/turing` muestra una guía de configuración explicando la política de copyright sin exponer textos humanos.

## Exportación compatible con `scripts/correlacion_arena.py`

Descarga todos los votos registrados en formato JSONL desde `/api/export` (o filtra con `?modo=arena` / `?modo=turing`):

```bash
curl -s http://localhost:3000/api/export > votos_arena.jsonl
python3 scripts/correlacion_arena.py --votos votos_arena.jsonl --salida docs/correlacion-arena.json
```

## Verificación y tests

```bash
cd arena
pnpm typecheck
pnpm lint
pnpm test
pnpm build
```
