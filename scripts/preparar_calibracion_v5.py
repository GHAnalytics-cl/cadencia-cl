#!/usr/bin/env python3
"""Genera pares (humano real, texto IA) sobre las 14 nuevas fuentes chilenas pre-2024
para recalibrar `revisar.py` v5 (`cl-2026-12-v5`) sobre los 25 medios chilenos.

1. Copia los pares existentes de calibración (11 fuentes originales) desde el repo base
   si aún no existen en `datos/calibracion/ia/`.
2. Selecciona 120 artículos estrictamente pre-2022 de las 14 fuentes nuevas en
   `datos/limpio/valid.jsonl` y 60 en `datos/limpio/test.jsonl`, extrae pautas fieles con
   oMLX local y genera salidas IA base (y opcionalmente con Skill v4) en múltiples modelos
   locales (`gemma-4-26B-A4B-it-oQ6e-mtp`, `Qwen3.8-27B-oQ4e-mtp`).

Uso::

    uv run python scripts/preparar_calibracion_v5.py --key "$OMLX_KEY"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import shutil
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx

RAIZ = Path(__file__).resolve().parents[1]
FUENTES_V5 = frozenset({
    "revistasantiago", "puroperiodismo", "mensaje", "elrancaguino", "elobservador",
    "laprensaaustral", "ladiscusion", "elperiodista", "elclarin", "fppchile",
    "elregionalista", "diarioantofagasta", "ojoentinta", "revistahiedra",
})

PROMPT_BRIEF = """Resume el siguiente artículo chileno en una pauta de encargo breve (5 a 8 líneas) con los hechos, cifras, nombres, citas clave o tesis central y el largo aproximado ({palabras} palabras) para que otro redactor escriba una pieza del mismo género ({genero}). Entrega solo la pauta en español de Chile.

Artículo:
{texto}"""


def seleccionar_nuevas(ruta_jsonl: Path, n: int, semilla: int) -> list[dict[str, Any]]:
    rng = random.Random(semilla)
    por_fuente: dict[str, list[dict[str, Any]]] = defaultdict(list)
    with ruta_jsonl.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("fuente") not in FUENTES_V5:
                continue
            if r.get("periodo") != "pre_2022_11":
                continue
            w = len(r.get("texto", "").split())
            if not (180 <= w <= 850):
                continue
            por_fuente[r["fuente"]].append(r)
    fuentes = sorted(por_fuente.keys())
    for fn in fuentes:
        rng.shuffle(por_fuente[fn])
    elegidos = []
    idx = 0
    while len(elegidos) < n and any(por_fuente.values()):
        fn = fuentes[idx % len(fuentes)]
        idx += 1
        if por_fuente[fn]:
            elegidos.append(por_fuente[fn].pop())
    return elegidos


async def llamar_omlx(client: httpx.AsyncClient, url: str, key: str, modelo: str, msgs: list[dict[str, str]], max_tokens: int, temp: float) -> str:
    payload = {
        "model": modelo,
        "messages": msgs,
        "max_tokens": max_tokens,
        "temperature": temp,
        "top_p": 0.95,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    for intento in range(3):
        try:
            r = await client.post(f"{url.rstrip('/')}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=payload)
            if r.status_code == 200:
                txt = str(r.json()["choices"][0]["message"].get("content") or "").strip()
                if txt:
                    return txt
        except Exception:
            pass
        await asyncio.sleep(2 * (intento + 1))
    return ""


async def extraer_briefs(items: list[dict[str, Any]], salida: Path, *, url: str, key: str, modelo: str, concurrencia: int) -> list[dict[str, Any]]:
    existentes: dict[str, dict[str, Any]] = {}
    if salida.exists():
        for line in salida.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                existentes[d["id"]] = d
    pend = [x for x in items if x["id"] not in existentes]
    print(f"[briefs {salida.name}] {len(pend)} pendientes de {len(items)}", flush=True)
    if pend:
        sem = asyncio.Semaphore(concurrencia)
        lock = asyncio.Lock()
        async with httpx.AsyncClient(timeout=300.0) as client:
            async def _uno(x: dict[str, Any]):
                w = len(x["texto"].split())
                prompt = PROMPT_BRIEF.format(palabras=w, genero=x.get("genero", "noticia"), texto=x["texto"])
                async with sem:
                    brief = await llamar_omlx(client, url, key, modelo, [{"role": "user", "content": prompt}], 450, 0.25)
                if len(brief.split()) < 25:
                    return
                rec = {
                    "id": x["id"],
                    "fuente": x["fuente"],
                    "genero": x.get("genero", "noticia"),
                    "palabras": w,
                    "brief": brief,
                    "humano": x["texto"],
                }
                async with lock:
                    with salida.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    existentes[rec["id"]] = rec
            await asyncio.gather(*(_uno(x) for x in pend))
    return [existentes[x["id"]] for x in items if x["id"] in existentes]


async def generar_ia_sobre_briefs(
    briefs: list[dict[str, Any]],
    salida: Path,
    *,
    modelo: str,
    etiqueta: str,
    skill_txt: str | None,
    url: str,
    key: str,
    concurrencia: int,
) -> None:
    hechos: set[str] = set()
    if salida.exists():
        hechos = {json.loads(l)["id"] for l in salida.read_text(encoding="utf-8").splitlines() if l.strip()}
    pend = [b for b in briefs if b["id"] not in hechos]
    print(f"[ia {salida.name}] {modelo}: {len(pend)} pendientes de {len(briefs)}", flush=True)
    if not pend:
        return
    sem = asyncio.Semaphore(concurrencia)
    lock = asyncio.Lock()
    t0 = time.time()
    listos = 0
    async with httpx.AsyncClient(timeout=300.0) as client:
        async def _uno(b: dict[str, Any]):
            nonlocal listos
            sys_base = f"Eres periodista/redactor chileno. Escribe un(a) {b['genero']} en español de Chile."
            sistema = f"{skill_txt}\n\n---\n\n{sys_base}" if skill_txt else sys_base
            msgs = [{"role": "system", "content": sistema}, {"role": "user", "content": b["brief"]}]
            async with sem:
                txt = await llamar_omlx(client, url, key, modelo, msgs, 1400, 0.7)
            if len(txt.split()) < 100:
                return
            rec = {
                "id": b["id"],
                "modelo": etiqueta,
                "skill": bool(skill_txt),
                "texto": txt,
                "humano": b["humano"],
                "meta": {"fuente": b["fuente"], "genero": b["genero"]},
            }
            async with lock:
                with salida.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                listos += 1
                if listos % 20 == 0 or listos == len(pend):
                    print(f"  [{etiqueta}] {listos}/{len(pend)} ({time.time() - t0:.0f}s)", flush=True)
        await asyncio.gather(*(_uno(b) for b in pend))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-base", type=Path, default=RAIZ, help="Proyecto con los pares históricos (por defecto, este repositorio)")
    ap.add_argument("--n-train", type=int, default=100)
    ap.add_argument("--n-test", type=int, default=50)
    ap.add_argument("--url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--key", default="0204")
    ap.add_argument("--concurrencia", type=int, default=2)
    args = ap.parse_args()

    ia_dir = RAIZ / "datos/calibracion/ia"
    ia_dir.mkdir(parents=True, exist_ok=True)
    # 1. Copiar pares históricos de las 11 fuentes originales
    base_ia = args.repo_base / "datos/calibracion/ia"
    if base_ia.is_dir() and base_ia.resolve() != ia_dir.resolve():
        for src in sorted(base_ia.glob("*.jsonl")):
            dst = ia_dir / src.name
            if not dst.exists():
                shutil.copy2(src, dst)
        print("Pares base sincronizados en datos/calibracion/ia")

    # 2. Extraer briefs nuevos de las 14 fuentes pre-2024
    valid_items = seleccionar_nuevas(RAIZ / "datos/limpio/valid.jsonl", args.n_train, semilla=2025)
    test_items = seleccionar_nuevas(RAIZ / "datos/limpio/test.jsonl", args.n_test, semilla=2026)

    briefs_train = asyncio.run(extraer_briefs(
        valid_items, RAIZ / "datos/calibracion/briefs_v5_valid.jsonl",
        url=args.url, key=args.key, modelo="gemma-4-26B-A4B-it-oQ6e-mtp", concurrencia=args.concurrencia,
    ))
    briefs_test = asyncio.run(extraer_briefs(
        test_items, RAIZ / "datos/calibracion/briefs_v5_test.jsonl",
        url=args.url, key=args.key, modelo="gemma-4-26B-A4B-it-oQ6e-mtp", concurrencia=args.concurrencia,
    ))

    # 3. Generar salidas IA base sobre las 14 fuentes nuevas con Gemma-4-26B y Qwen3.8-27B
    asyncio.run(generar_ia_sobre_briefs(
        briefs_train, ia_dir / "train_v5_gemma4-26b.jsonl",
        modelo="gemma-4-26B-A4B-it-oQ6e-mtp", etiqueta="gemma4-26b-v5", skill_txt=None,
        url=args.url, key=args.key, concurrencia=args.concurrencia,
    ))
    asyncio.run(generar_ia_sobre_briefs(
        briefs_test, ia_dir / "test_v5_gemma4-26b.jsonl",
        modelo="gemma-4-26B-A4B-it-oQ6e-mtp", etiqueta="gemma4-26b-v5", skill_txt=None,
        url=args.url, key=args.key, concurrencia=args.concurrencia,
    ))
    asyncio.run(generar_ia_sobre_briefs(
        briefs_train, ia_dir / "train_v5_qwen38-27b.jsonl",
        modelo="Qwen3.8-27B-oQ4e-mtp", etiqueta="qwen38-27b-v5", skill_txt=None,
        url=args.url, key=args.key, concurrencia=args.concurrencia,
    ))
    asyncio.run(generar_ia_sobre_briefs(
        briefs_test, ia_dir / "test_v5_qwen38-27b.jsonl",
        modelo="Qwen3.8-27B-oQ4e-mtp", etiqueta="qwen38-27b-v5", skill_txt=None,
        url=args.url, key=args.key, concurrencia=args.concurrencia,
    ))
    print("CALIBRACION_V5_DATOS_LISTOS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
