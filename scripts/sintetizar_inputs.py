#!/usr/bin/env python3
"""Sintetiza SOLO el lado del input (borradores rígidos, briefs y anclas) y construye datos/sft/.

Regla de Cadencia-CL / Cadence-9B:
- Cero targets sintéticos: el mensaje `assistant` es siempre prosa humana chilena pre-IA
  (o extracto literal determinista en las anclas de formato).
- Soporta backend `mlx-batch` (alto rendimiento en Apple Silicon con `mlx_lm.batch_generate`)
  y backend `omlx` (API OpenAI compatible en `http://127.0.0.1:8000/v1`).
- Valida cada ejemplo final contra el validador exacto `secuencia_respuesta` de `sft_mlx`
  (<= max_seq_length, alineación exacta con `enable_thinking=False`, cero Unicode invisible).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import random
import time
from typing import Any

import httpx
import mlx.core as mx
from mlx_lm import batch_generate, load
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tokenizer_utils import load as load_tokenizer
from mlx_lm.tuner.datasets import ChatDataset

from cadencia_cl.prompts_sintesis import (
    PARAMETROS_OMLX,
    construir_ejemplo_desde_brief,
    construir_ejemplo_reescritura,
    contar_palabras,
    generar_ancla_formato,
    parsear_brief,
    prompt_borrador_rigido,
    prompt_extraer_brief,
    validar_ancla,
    verificar_preservacion,
)
from cadencia_cl.scrubber import normalizar_unicode
from cadencia_cl.sft_mlx import secuencia_respuesta, sin_razonamiento
from cadencia_cl.slopbench import detectar_unicode_invisible


def leer_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def asignar_tareas_por_largo(
    filas: list[dict[str, Any]],
    *,
    semilla: int = 42,
    umbral_palabras_reescritura: int = 560,
    frac_anclas: float = 0.09,
    frac_reescritura_objetivo: float = 0.48,
) -> list[str]:
    """Asigna tareas respetando presupuesto de 2048 tokens.

    - ~9% anclas de formato (deterministas, sin LLM).
    - Artículos <= `umbral_palabras_reescritura` se asignan prioritariamente a `reescritura`
      para que (borrador + original) quepa holgadamente en <= 2048 tokens.
    - Artículos más largos van a `desde_brief` (brief corto + texto completo <= 2048 tokens).
    """
    n = len(filas)
    rng = random.Random(semilla)
    indices = list(range(n))
    rng.shuffle(indices)

    tareas = [""] * n
    n_anclas = max(1, int(round(n * frac_anclas))) if n >= 10 else 0
    for idx in indices[:n_anclas]:
        tareas[idx] = "anclas_formato"

    restantes = indices[n_anclas:]
    cortos = [i for i in restantes if contar_palabras(filas[i]["texto"]) <= umbral_palabras_reescritura]
    largos = [i for i in restantes if contar_palabras(filas[i]["texto"]) > umbral_palabras_reescritura]

    n_reesc = min(len(cortos), int(round(n * frac_reescritura_objetivo)))
    for idx in cortos[:n_reesc]:
        tareas[idx] = "reescritura"
    for idx in cortos[n_reesc:] + largos:
        tareas[idx] = "desde_brief"
    return tareas


def cargar_cache(cache_path: Path) -> dict[str, dict[str, Any]]:
    cache: dict[str, dict[str, Any]] = {}
    if not cache_path.exists():
        return cache
    with cache_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                cache[str(obj["id"])] = obj
            except (json.JSONDecodeError, KeyError):
                continue
    return cache


def generar_lote_mlx(
    model: Any,
    tok: Any,
    mensajes_lote: list[list[dict[str, str]]],
    *,
    max_tokens: int,
    temperature: float,
    top_p: float,
    batch_size: int,
) -> list[str]:
    prompts_ids = [
        tok.apply_chat_template(
            msgs,
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        for msgs in mensajes_lote
    ]
    sampler = make_sampler(temp=temperature, top_p=top_p)
    res = batch_generate(
        model,
        tok,
        prompts_ids,
        max_tokens=max_tokens,
        sampler=sampler,
        completion_batch_size=batch_size,
        prefill_batch_size=min(16, batch_size),
        verbose=False,
    )
    textos = list(res.texts)
    mx.clear_cache()
    return textos


async def _generar_lote_omlx(
    mensajes_lote: list[list[dict[str, str]]],
    *,
    base_url: str,
    api_key: str,
    modelo: str,
    max_tokens: int,
    temperature: float,
    top_p: float,
    json_mode: bool,
    concurrencia: int,
) -> list[str]:
    sem = asyncio.Semaphore(concurrencia)
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    async with httpx.AsyncClient(timeout=90.0) as client:
        async def _uno(msgs: list[dict[str, str]]) -> str:
            payload: dict[str, Any] = {
                "model": modelo,
                "messages": msgs,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            async with sem:
                for intento in range(3):
                    try:
                        r = await client.post(f"{base_url.rstrip('/')}/chat/completions", headers=headers, json=payload)
                        if r.status_code == 200:
                            return str(r.json()["choices"][0]["message"].get("content") or "")
                    except Exception:
                        pass
                    await asyncio.sleep(1.5 * (intento + 1))
                return ""

        return list(await asyncio.gather(*(_uno(m) for m in mensajes_lote)))


def sintetizar_particion(
    nombre: str,
    filas: list[dict[str, Any]],
    *,
    salida_jsonl: Path,
    cache_path: Path,
    validador_ds: ChatDataset,
    max_seq_length: int,
    backend: str,
    mlx_model: Any,
    mlx_tok: Any,
    omlx_url: str,
    omlx_key: str,
    omlx_model: str,
    batch_size: int,
    semilla: int,
    umbral_preservacion: float,
) -> dict[str, Any]:
    t0 = time.time()
    cache = cargar_cache(cache_path)
    tareas = asignar_tareas_por_largo(filas, semilla=semilla)

    # Preparar trabajos pendientes por tipo (reescritura vs desde_brief)
    pend_reesc: list[tuple[int, dict[str, Any], list[dict[str, str]]]] = []
    pend_brief: list[tuple[int, dict[str, Any], list[dict[str, str]]]] = []

    for i, (fila, tarea) in enumerate(zip(filas, tareas, strict=True)):
        fid = str(fila["id"])
        if fid in cache:
            continue
        rng_i = random.Random(semilla * 1_000_003 + i)
        if tarea == "reescritura":
            pend_reesc.append((i, fila, prompt_borrador_rigido(fila["texto"], rng=rng_i)))
        elif tarea == "desde_brief":
            pend_brief.append((i, fila, prompt_extraer_brief(fila["texto"], genero=fila.get("genero"))))

    print(
        f"[{nombre}] total={len(filas)} | en_cache={len(cache)} "
        f"| pend_reesc={len(pend_reesc)} | pend_brief={len(pend_brief)}",
        flush=True,
    )

    cache_path.parent.mkdir(parents=True, exist_ok=True)

    def _correr_cola(
        cola: list[tuple[int, dict[str, Any], list[dict[str, str]]]],
        tipo: str,
        max_tokens: int,
        temperature: float,
        top_p: float,
        json_mode: bool,
    ) -> None:
        if not cola:
            return
        # Ordenar por largo del texto original para minimizar padding y ajustar max_tokens por lote
        cola_ord = sorted(cola, key=lambda x: contar_palabras(x[1]["texto"]))
        t_q = time.time()
        done = 0
        for start in range(0, len(cola_ord), batch_size):
            lote = cola_ord[start : start + batch_size]
            msgs = [item[2] for item in lote]
            lote_max_tokens = max_tokens
            if tipo == "reescritura":
                max_w = max(contar_palabras(item[1]["texto"]) for item in lote)
                lote_max_tokens = min(max_tokens, max(280, int(max_w * 1.95) + 120))
            if backend == "mlx-batch":
                textos = generar_lote_mlx(
                    mlx_model,
                    mlx_tok,
                    msgs,
                    max_tokens=lote_max_tokens,
                    temperature=temperature,
                    top_p=top_p,
                    batch_size=batch_size,
                )
            else:
                textos = asyncio.run(
                    _generar_lote_omlx(
                        msgs,
                        base_url=omlx_url,
                        api_key=omlx_key,
                        modelo=omlx_model,
                        max_tokens=lote_max_tokens,
                        temperature=temperature,
                        top_p=top_p,
                        json_mode=json_mode,
                        concurrencia=min(4, batch_size),
                    )
                )
            with cache_path.open("a", encoding="utf-8") as fh:
                for (_, fila, _), salida in zip(lote, textos, strict=True):
                    rec = {"id": str(fila["id"]), "tarea": tipo, "raw": salida}
                    cache[rec["id"]] = rec
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            done += len(lote)
            if done % max(batch_size * 2, 128) == 0 or done == len(cola_ord):
                el = time.time() - t_q
                rate = done / max(el, 1e-6)
                eta = (len(cola_ord) - done) / max(rate, 1e-6)
                print(
                    f"  [{nombre}:{tipo}] {done}/{len(cola_ord)} ({100*done/len(cola_ord):.1f}%) "
                    f"| {rate:.2f} docs/s | ETA {eta/60:.1f} min",
                    flush=True,
                )

    _correr_cola(
        pend_reesc,
        tipo="reescritura",
        max_tokens=960,
        temperature=0.75,
        top_p=0.95,
        json_mode=False,
    )
    _correr_cola(
        pend_brief,
        tipo="desde_brief",
        max_tokens=480,
        temperature=0.2,
        top_p=0.9,
        json_mode=True,
    )

    # Ensamblar y validar filas finales SFT (100% targets humanos)
    aceptados: list[dict[str, Any]] = []
    rechazos: dict[str, int] = {}
    conteo_tareas: dict[str, int] = {"reescritura": 0, "desde_brief": 0, "anclas_formato": 0}
    largos_tokens: list[int] = []

    for i, (fila, tarea) in enumerate(zip(filas, tareas, strict=True)):
        fid = str(fila["id"])
        texto_humano = normalizar_unicode(fila["texto"]).strip()
        rng_i = random.Random(semilla * 1_000_003 + i + 777)
        meta = {
            "id": fid,
            "fuente": fila.get("fuente", ""),
            "genero": fila.get("genero", ""),
            "fecha": fila.get("fecha", ""),
            "periodo": fila.get("periodo", ""),
        }

        ejemplo: dict[str, Any] | None = None
        if tarea == "anclas_formato":
            try:
                ejemplo = generar_ancla_formato(texto_humano, rng=rng_i, meta=meta)
                if not validar_ancla(ejemplo):
                    rechazos["ancla_invalida"] = rechazos.get("ancla_invalida", 0) + 1
                    continue
            except ValueError:
                rechazos["ancla_corta"] = rechazos.get("ancla_corta", 0) + 1
                continue

        elif tarea == "reescritura":
            item = cache.get(fid)
            borrador = normalizar_unicode((item or {}).get("raw", "")).strip()
            if len(borrador.split()) < max(70, int(0.42 * contar_palabras(texto_humano))):
                rechazos["borrador_corto"] = rechazos.get("borrador_corto", 0) + 1
                continue
            ver = verificar_preservacion(texto_humano, borrador, umbral=umbral_preservacion)
            if ver["proporcion"] < umbral_preservacion or len(ver["cifras_nuevas"]) > 2:
                rechazos["borrador_hechos"] = rechazos.get("borrador_hechos", 0) + 1
                continue
            ejemplo = construir_ejemplo_reescritura(
                texto_humano,
                borrador,
                rng=rng_i,
                genero=fila.get("genero"),
                meta={**meta, "preservacion": ver["proporcion"]},
            )
            ejemplo["borrador"] = borrador

        elif tarea == "desde_brief":
            item = cache.get(fid)
            raw = normalizar_unicode((item or {}).get("raw", "")).strip()
            try:
                brief = parsear_brief(raw)
            except Exception:
                rechazos["brief_json_invalido"] = rechazos.get("brief_json_invalido", 0) + 1
                continue
            if len(brief.get("hechos_clave") or []) < 2:
                rechazos["brief_sin_hechos"] = rechazos.get("brief_sin_hechos", 0) + 1
                continue
            ejemplo = construir_ejemplo_desde_brief(texto_humano, brief, rng=rng_i, meta=meta)

        if ejemplo is None:
            continue

        # Aserción dura de cero Unicode invisible en todo el ejemplo
        if any(detectar_unicode_invisible(m["content"])["total"] > 0 for m in ejemplo["messages"]):
            rechazos["unicode_invisible"] = rechazos.get("unicode_invisible", 0) + 1
            continue

        ejemplo["id"] = fid
        try:
            ids, _ = secuencia_respuesta(validador_ds, ejemplo, max_seq_length)
        except ValueError as err:
            clave = "excede_tokens" if "excede" in str(err) else "secuencia_invalida"
            rechazos[clave] = rechazos.get(clave, 0) + 1
            continue

        largos_tokens.append(len(ids))
        conteo_tareas[ejemplo["tarea"]] = conteo_tareas.get(ejemplo["tarea"], 0) + 1
        aceptados.append(ejemplo)

    salida_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with salida_jsonl.open("w", encoding="utf-8") as fh:
        for ej in aceptados:
            fh.write(json.dumps(ej, ensure_ascii=False) + "\n")

    largos_tokens.sort()
    resumen = {
        "particion": nombre,
        "entrada": len(filas),
        "aceptados": len(aceptados),
        "tasa_aceptacion": round(len(aceptados) / max(len(filas), 1), 4),
        "tareas": conteo_tareas,
        "rechazos": rechazos,
        "tokens_p50": largos_tokens[len(largos_tokens) // 2] if largos_tokens else 0,
        "tokens_p95": largos_tokens[int(len(largos_tokens) * 0.95)] if largos_tokens else 0,
        "tokens_max": largos_tokens[-1] if largos_tokens else 0,
        "segundos": round(time.time() - t0, 1),
    }
    print(f"[{nombre}] LISTO: {json.dumps(resumen, ensure_ascii=False)}", flush=True)
    return resumen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limpio", type=Path, default=Path("datos/limpio"))
    parser.add_argument("--salida-sft", type=Path, default=Path("datos/sft"))
    parser.add_argument("--salida-test", type=Path, default=Path("datos/eval/test_sft.jsonl"))
    parser.add_argument("--modelo-tokenizer", type=Path, default=Path("modelos/qwen3.5-9b"))
    parser.add_argument("--backend", choices=("mlx-batch", "omlx"), default="mlx-batch")
    parser.add_argument("--modelo-mlx", type=Path, default=Path("modelos/qwen3.5-9b-4bit"))
    parser.add_argument("--omlx-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--omlx-key", default="0204")
    parser.add_argument("--omlx-model", default="Qwen4-35B-A3B-oQ6e-mtp")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--umbral-preservacion", type=float, default=0.70)
    parser.add_argument("--limite-train", type=int, default=0, help="0 = todos los registros")
    parser.add_argument("--limite-valid", type=int, default=0)
    parser.add_argument("--limite-test", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--particiones", nargs="+", default=["valid", "test", "train"], choices=("valid", "test", "train"))
    args = parser.parse_args()

    mlx_model, mlx_tok = (None, None)
    tok_val = sin_razonamiento(load_tokenizer(args.modelo_tokenizer))
    if args.backend == "mlx-batch":
        print(f"Cargando modelo MLX para síntesis en lote: {args.modelo_mlx}", flush=True)
        mlx_model, mlx_tok = load(str(args.modelo_mlx))

    validador_ds = ChatDataset([], tok_val, mask_prompt=True)

    splits = [
        ("valid", args.limpio / "valid.jsonl", args.salida_sft / "valid.jsonl", args.limite_valid),
        ("test", args.limpio / "test.jsonl", args.salida_test, args.limite_test),
        ("train", args.limpio / "train.jsonl", args.salida_sft / "train.jsonl", args.limite_train),
    ]

    resumenes = {}
    for idx, (nombre, in_path, out_path, lim) in enumerate(splits):
        if nombre not in args.particiones:
            continue
        filas = leer_jsonl(in_path)
        if lim > 0:
            filas = filas[:lim]
        resumenes[nombre] = sintetizar_particion(
            nombre,
            filas,
            salida_jsonl=out_path,
            cache_path=args.salida_sft / f"cache_{nombre}.jsonl",
            validador_ds=validador_ds,
            max_seq_length=args.max_seq_length,
            backend=args.backend,
            mlx_model=mlx_model,
            mlx_tok=mlx_tok,
            omlx_url=args.omlx_url,
            omlx_key=args.omlx_key,
            omlx_model=args.omlx_model,
            batch_size=args.batch_size,
            semilla=args.seed + idx * 101,
            umbral_preservacion=args.umbral_preservacion,
        )

    resumen_path = args.salida_sft / "resumen_sintesis.json"
    resumen_path.write_text(json.dumps(resumenes, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResumen guardado en {resumen_path}", flush=True)


if __name__ == "__main__":
    main()
