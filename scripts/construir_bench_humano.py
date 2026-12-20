#!/usr/bin/env python3
"""Construye la Pista B de Benchmark v5: Paridad Humana (IA vs periodista chileno pre-2022).

Selecciona 20 artículos chilenos reales, íntegros (`recortado=False`) y estrictamente
anteriores a noviembre de 2022 (`periodo == "pre_2022_11"`) del split retenido
`datos/limpio/test.jsonl` (nunca visto en calibración ni entrenamiento), estratificados en:
- 5 noticias
- 5 columnas de opinión
- 5 editoriales
- 5 reportajes / ensayos

Usa un modelo local oMLX (ej. `gemma-4-26B-A4B-it-oQ6e-mtp`) para extraer una pauta
periodística fiel (hechos, cifras, citas literales, tesis y rango de palabras) desde cada
artículo real. Luego cualquier agente + Skill escribe desde esa pauta y se enfrenta a ciegas
contra el periodista chileno original en `juicio_ciego_ab.py` (incluyendo detección Turing).

Los archivos con texto humano completo se guardan en `datos/calibracion/` (gitignored) para
no redistribuir artículos con copyright.

Uso::

    uv run python scripts/construir_bench_humano.py \
        --test datos/limpio/test.jsonl \
        --modelo gemma-4-26B-A4B-it-oQ6e-mtp
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx

RAIZ = Path(__file__).resolve().parents[1]
DIR_OUT = RAIZ / "datos/calibracion/bench_v5_humano"

SYSTEM_POR_GENERO = {
    "noticia": (
        "Eres periodista de un medio chileno. Redactas noticias sobrias con lo más importante al inicio, "
        "atribución seca y párrafos breves. Usas solo los hechos y citas de la pauta."
    ),
    "columna": (
        "Eres columnista de opinión en un medio chileno. Argumentas con voz propia, anclaje concreto en Chile "
        "y sin fórmulas de plantilla ni moralejas."
    ),
    "editorial": (
        "Redactas el editorial de un diario chileno. Expresas la posición del medio con claridad desde el inicio, "
        "sin anunciarla con muletillas, y cierras con una exigencia o consecuencia concreta."
    ),
    "reportaje": (
        "Eres periodista de reportajes y crónicas en un medio chileno. Escribes con rigor documental, "
        "voces concretas, ritmo variado y sin inventar hechos ni citas."
    ),
}

PROMPT_EXTRACTOR = """Eres editor de mesa en un diario chileno. Tu tarea es leer el siguiente artículo publicado antes de 2022 y redactar una PAUTA DE ENCARGO (solo el brief, NUNCA el artículo terminado) para que otro redactor pueda escribir una pieza equivalente sobre el mismo tema.

Reglas estrictas:
1. Incluye TODOS los nombres propios, lugares, fechas, cifras exactas y cargos relevantes del artículo.
2. Si el artículo tiene citas textuales entre comillas, incluye 1 a 3 citas textuales literales importantes indicando quién las dijo.
3. Si es columna o editorial, indica claramente el tema, el ángulo/tesis central y los argumentos o ejemplos concretos que usa el autor (sin copiar párrafos enteros).
4. Si es noticia o reportaje, entrega los hechos clave ordenados como lista/párrafo de datos, sin redactar la nota final.
5. Indica el largo aproximado en palabras (el del texto original ±10 %) y pide prosa corrida sin subtítulos ni listas.
6. Entrega SOLO el texto del encargo en español de Chile, sin preámbulos ni notas.

Género: {genero}
Largo original: {palabras} palabras
Título de referencia: {titulo}

Artículo:
{texto}
"""


def _limpiar_humano(t: str) -> str:
    t = re.sub(r"^\(…\)\s*,?\s*", "", t.strip())
    t = re.sub(r"\b\d+ min(?:utos)? de lectura\b", "", t)
    parrafos, vistos = [], set()
    for par in re.split(r"\n\s*\n", t):
        clave = re.sub(r"\W+", " ", par.lower()).strip()
        if not clave or clave in vistos:
            continue
        vistos.add(clave)
        parrafos.append(par.strip())
    while parrafos and parrafos[-1][-1:] not in ".!?…»\"”)":
        parrafos.pop()
    return "\n\n".join(parrafos)


def seleccionar_articulos(ruta_test: Path, por_genero: int = 5, semilla: int = 2026) -> list[dict[str, Any]]:
    rng = random.Random(semilla)
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    with ruta_test.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("periodo") != "pre_2022_11":
                continue
            if r.get("recortado"):
                continue
            txt = _limpiar_humano(r.get("texto", ""))
            w = len(txt.split())
            gen = r.get("genero", "noticia")
            if gen == "ensayo":
                gen = "reportaje"
            if gen not in ("noticia", "columna", "editorial", "reportaje"):
                continue
            # Rango saludable de palabras para comparación editorial justa
            lo, hi = (220, 520) if gen == "noticia" else (320, 720)
            if not (lo <= w <= hi):
                continue
            # Evitar textos con demasiadas mayúsculas o encabezados rotos
            if len(re.split(r"\n\s*\n", txt)) < 3:
                continue
            r2 = dict(r)
            r2["texto"] = txt
            r2["palabras"] = w
            r2["genero_bench"] = gen
            buckets[gen].append(r2)

    elegidos = []
    for gen in ("noticia", "columna", "editorial", "reportaje"):
        cand = buckets[gen]
        rng.shuffle(cand)
        # Maximizar diversidad de fuentes dentro de cada género
        por_fuente: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in cand:
            por_fuente[c["fuente"]].append(c)
        fuentes = list(por_fuente.keys())
        rng.shuffle(fuentes)
        pick = []
        idx = 0
        while len(pick) < por_genero and any(por_fuente.values()):
            fn = fuentes[idx % len(fuentes)]
            idx += 1
            if por_fuente[fn]:
                pick.append(por_fuente[fn].pop())
        for i, item in enumerate(pick, 1):
            item["bench_id"] = f"hum-{gen}-{i:02d}"
            elegidos.append(item)
    return elegidos


async def extraer_briefs(
    elegidos: list[dict[str, Any]],
    *,
    modelo: str,
    url: str,
    key: str,
    concurrencia: int = 4,
) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(concurrencia)
    async with httpx.AsyncClient(timeout=300.0) as client:
        async def _uno(item: dict[str, Any]) -> dict[str, Any]:
            gen = item["genero_bench"]
            prompt = PROMPT_EXTRACTOR.format(
                genero=gen,
                palabras=item["palabras"],
                titulo=item.get("titulo", ""),
                texto=item["texto"],
            )
            payload = {
                "model": modelo,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 900,
                "temperature": 0.25,
                "top_p": 0.9,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            brief = ""
            async with sem:
                for intento in range(3):
                    try:
                        r = await client.post(
                            f"{url.rstrip('/')}/chat/completions",
                            headers={"Authorization": f"Bearer {key}"},
                            json=payload,
                        )
                        if r.status_code == 200:
                            brief = str(r.json()["choices"][0]["message"].get("content") or "").strip()
                            if len(brief.split()) >= 40:
                                break
                    except Exception:
                        pass
                    await asyncio.sleep(2 * (intento + 1))
            w = item["palabras"]
            lo = max(140, int(round(w * 0.85)))
            hi = int(round(w * 1.15))
            return {
                "id": item["bench_id"],
                "categoria": gen,
                "fuente_original": item["fuente"],
                "fecha_original": item["fecha"],
                "id_original": item["id"],
                "palabras_humano": w,
                "system": SYSTEM_POR_GENERO[gen],
                "user": brief,
                "restricciones": {
                    "min_palabras": lo,
                    "max_palabras": hi,
                    "formato_json": False,
                    "permitir_markdown": False,
                },
                "humano": item["texto"],
            }

        return list(await asyncio.gather(*(_uno(x) for x in elegidos)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", type=Path, default=RAIZ / "datos/limpio/test.jsonl")
    ap.add_argument("--por-genero", type=int, default=5)
    ap.add_argument("--semilla", type=int, default=2026)
    ap.add_argument("--modelo", default="gemma-4-26B-A4B-it-oQ6e-mtp")
    ap.add_argument("--url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--key", default="0204")
    ap.add_argument("--concurrencia", type=int, default=4)
    ap.add_argument("--salida-dir", type=Path, default=DIR_OUT)
    args = ap.parse_args()

    elegidos = seleccionar_articulos(args.test, por_genero=args.por_genero, semilla=args.semilla)
    print(f"Seleccionados {len(elegidos)} artículos pre-2022 íntegros de {len({x['fuente'] for x in elegidos})} medios:")
    for x in elegidos:
        print(f"  {x['bench_id']:18s} | {x['fuente']:16s} | {x['fecha']} | {x['palabras']:3d} pal.")

    filas = asyncio.run(
        extraer_briefs(elegidos, modelo=args.modelo, url=args.url, key=args.key, concurrencia=args.concurrencia)
    )
    args.salida_dir.mkdir(parents=True, exist_ok=True)
    p_prompts = args.salida_dir / "prompts.jsonl"
    p_humano = args.salida_dir / "humano.jsonl"
    p_meta = args.salida_dir / "manifiesto.json"

    with p_prompts.open("w", encoding="utf-8") as fp, p_humano.open("w", encoding="utf-8") as fh:
        for r in filas:
            hum = r.pop("humano")
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.write(json.dumps({"id": r["id"], "output": hum, "fuente": r["fuente_original"], "fecha": r["fecha_original"]}, ensure_ascii=False) + "\n")

    p_meta.write_text(
        json.dumps(
            {
                "n": len(filas),
                "fuentes": sorted({r["fuente_original"] for r in filas}),
                "items": [
                    {
                        "id": r["id"],
                        "categoria": r["categoria"],
                        "fuente": r["fuente_original"],
                        "fecha": r["fecha_original"],
                        "palabras_humano": r["palabras_humano"],
                    }
                    for r in filas
                ],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"Escritos {p_prompts} y {p_humano}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
