#!/usr/bin/env python3
"""Construye un piloto v1 balanceado (~3.500 ejemplos SFT) reutilizando cache_train.jsonl.

Sintetiza solo los `desde_brief` faltantes (guardándolos en el mismo `cache_train.jsonl`
para que el run completo v2 reutilice el 100% del trabajo) y ensambla `datos/sft_v1/`
con proporciones reales (~49% reescritura, ~42% desde_brief, ~9% anclas_formato).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import shutil
import time
from typing import Any

import mlx.core as mx
from mlx_lm import batch_generate, load
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tokenizer_utils import load as load_tokenizer
from mlx_lm.tuner.datasets import ChatDataset

from cadencia_cl.prompts_sintesis import (
    construir_ejemplo_desde_brief,
    construir_ejemplo_reescritura,
    contar_palabras,
    generar_ancla_formato,
    parsear_brief,
    prompt_extraer_brief,
    validar_ancla,
    verificar_preservacion,
)
from cadencia_cl.scrubber import normalizar_unicode
from cadencia_cl.sft_mlx import secuencia_respuesta, sin_razonamiento
from cadencia_cl.slopbench import detectar_unicode_invisible


def reparar_y_cargar_cache(cache_path: Path) -> dict[str, dict[str, Any]]:
    cache: dict[str, dict[str, Any]] = {}
    if not cache_path.exists():
        return cache
    validas: list[str] = []
    reparadas = 0
    for line in cache_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            cache[str(obj["id"])] = obj
            validas.append(s)
        except (json.JSONDecodeError, KeyError):
            reparadas += 1
    if reparadas:
        cache_path.write_text("\n".join(validas) + "\n", encoding="utf-8")
        print(f"Reparadas {reparadas} líneas truncadas en {cache_path}", flush=True)
    return cache


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limpio-train", type=Path, default=Path("datos/limpio/train.jsonl"))
    parser.add_argument("--valid-sft", type=Path, default=Path("datos/sft/valid.jsonl"))
    parser.add_argument("--cache-train", type=Path, default=Path("datos/sft/cache_train.jsonl"))
    parser.add_argument("--salida", type=Path, default=Path("datos/sft_v1"))
    parser.add_argument("--modelo-mlx", type=Path, default=Path("modelos/qwen3.5-9b-4bit"))
    parser.add_argument("--modelo-tokenizer", type=Path, default=Path("modelos/qwen3.5-9b"))
    parser.add_argument("--n-reescritura", type=int, default=1750)
    parser.add_argument("--n-brief", type=int, default=1450)
    parser.add_argument("--n-anclas", type=int, default=350)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--umbral-preservacion", type=float, default=0.70)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    t0 = time.time()
    rng = random.Random(args.seed)
    filas = [json.loads(l) for l in args.limpio_train.read_text(encoding="utf-8").splitlines() if l.strip()]
    por_id = {str(f["id"]): f for f in filas}

    cache = reparar_y_cargar_cache(args.cache_train)
    cache_reesc_ids = [k for k, v in cache.items() if v.get("tarea") == "reescritura" and k in por_id]
    cache_brief_ids = [k for k, v in cache.items() if v.get("tarea") == "desde_brief" and k in por_id]
    print(f"Cache actual: {len(cache_reesc_ids)} reescritura, {len(cache_brief_ids)} desde_brief", flush=True)

    # 1) Seleccionar candidatos para reescritura (desde caché ya lista, con margen por rechazos)
    rng.shuffle(cache_reesc_ids)
    usados: set[str] = set()
    cand_reesc_ids = cache_reesc_ids[: int(args.n_reescritura * 1.15)]
    usados.update(cand_reesc_ids)

    # 2) Seleccionar candidatos para anclas (disjuntos de reescritura)
    restantes = [str(f["id"]) for f in filas if str(f["id"]) not in usados]
    rng.shuffle(restantes)
    cand_ancla_ids = restantes[: int(args.n_anclas * 1.15)]
    usados.update(cand_ancla_ids)

    # 3) Seleccionar candidatos para desde_brief (priorizando los ya en caché + nuevos)
    objetivo_brief_cand = int(args.n_brief * 1.06)
    cand_brief_ids = [k for k in cache_brief_ids if k not in usados][:objetivo_brief_cand]
    usados.update(cand_brief_ids)
    faltan_brief = max(0, objetivo_brief_cand - len(cand_brief_ids))
    if faltan_brief > 0:
        libres = [str(f["id"]) for f in filas if str(f["id"]) not in usados]
        rng.shuffle(libres)
        nuevos_brief = libres[:faltan_brief]
        cand_brief_ids.extend(nuevos_brief)
        usados.update(nuevos_brief)

    # Sintetizar solo los briefs pendientes
    pend_brief = [por_id[fid] for fid in cand_brief_ids if fid not in cache]
    print(f"Briefs pendientes de sintetizar: {len(pend_brief)}", flush=True)

    if pend_brief:
        pend_brief.sort(key=lambda x: contar_palabras(x["texto"]))
        model, tok_gen = load(str(args.modelo_mlx))
        sampler = make_sampler(temp=0.2, top_p=0.9)
        t_q = time.time()
        done = 0
        args.cache_train.parent.mkdir(parents=True, exist_ok=True)
        for start in range(0, len(pend_brief), args.batch_size):
            lote = pend_brief[start : start + args.batch_size]
            prompts_ids = [
                tok_gen.apply_chat_template(
                    prompt_extraer_brief(f["texto"], genero=f.get("genero")),
                    tokenize=True,
                    add_generation_prompt=True,
                    enable_thinking=False,
                )
                for f in lote
            ]
            res = batch_generate(
                model,
                tok_gen,
                prompts_ids,
                max_tokens=480,
                sampler=sampler,
                completion_batch_size=args.batch_size,
                prefill_batch_size=min(16, args.batch_size),
                verbose=False,
            )
            with args.cache_train.open("a", encoding="utf-8") as fh:
                for f, raw in zip(lote, res.texts, strict=True):
                    rec = {"id": str(f["id"]), "tarea": "desde_brief", "raw": raw}
                    cache[rec["id"]] = rec
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            mx.clear_cache()
            done += len(lote)
            el = time.time() - t_q
            rate = done / max(el, 1e-6)
            eta = (len(pend_brief) - done) / max(rate, 1e-6)
            print(
                f"  [piloto:desde_brief] {done}/{len(pend_brief)} ({100*done/len(pend_brief):.1f}%) "
                f"| {rate:.2f} docs/s | ETA {eta/60:.1f} min",
                flush=True,
            )
        del model
        mx.clear_cache()

    # Ensamblar y validar filas finales contra secuencia_respuesta
    tok_val = sin_razonamiento(load_tokenizer(args.modelo_tokenizer))
    val_ds = ChatDataset([], tok_val, mask_prompt=True)

    aceptados: list[dict[str, Any]] = []
    conteo = {"reescritura": 0, "desde_brief": 0, "anclas_formato": 0}
    rechazos: dict[str, int] = {}

    def _validar_y_sumar(ej: dict[str, Any], fid: str, tarea: str, limite_tarea: int) -> None:
        if conteo[tarea] >= limite_tarea:
            return
        if any(detectar_unicode_invisible(m["content"])["total"] > 0 for m in ej["messages"]):
            rechazos["unicode_invisible"] = rechazos.get("unicode_invisible", 0) + 1
            return
        ej["id"] = fid
        try:
            secuencia_respuesta(val_ds, ej, args.max_seq_length)
        except ValueError as err:
            clave = "excede_tokens" if "excede" in str(err) else "secuencia_invalida"
            rechazos[clave] = rechazos.get(clave, 0) + 1
            return
        aceptados.append(ej)
        conteo[tarea] += 1

    # Reescrituras
    for i, fid in enumerate(cand_reesc_ids):
        if conteo["reescritura"] >= args.n_reescritura:
            break
        fila = por_id[fid]
        texto_h = normalizar_unicode(fila["texto"]).strip()
        borrador = normalizar_unicode(cache[fid].get("raw", "")).strip()
        if len(borrador.split()) < max(70, int(0.42 * contar_palabras(texto_h))):
            rechazos["borrador_corto"] = rechazos.get("borrador_corto", 0) + 1
            continue
        ver = verificar_preservacion(texto_h, borrador, umbral=args.umbral_preservacion)
        if ver["proporcion"] < args.umbral_preservacion or len(ver["cifras_nuevas"]) > 2:
            rechazos["borrador_hechos"] = rechazos.get("borrador_hechos", 0) + 1
            continue
        meta = {"id": fid, "fuente": fila.get("fuente", ""), "genero": fila.get("genero", ""), "fecha": fila.get("fecha", ""), "periodo": fila.get("periodo", ""), "preservacion": ver["proporcion"]}
        ej = construir_ejemplo_reescritura(texto_h, borrador, rng=random.Random(args.seed + i), genero=fila.get("genero"), meta=meta)
        ej["borrador"] = borrador
        _validar_y_sumar(ej, fid, "reescritura", args.n_reescritura)

    # Briefs
    for i, fid in enumerate(cand_brief_ids):
        if conteo["desde_brief"] >= args.n_brief:
            break
        fila = por_id[fid]
        texto_h = normalizar_unicode(fila["texto"]).strip()
        raw = normalizar_unicode((cache.get(fid) or {}).get("raw", "")).strip()
        try:
            brief = parsear_brief(raw)
        except Exception:
            rechazos["brief_json_invalido"] = rechazos.get("brief_json_invalido", 0) + 1
            continue
        if len(brief.get("hechos_clave") or []) < 2:
            rechazos["brief_sin_hechos"] = rechazos.get("brief_sin_hechos", 0) + 1
            continue
        meta = {"id": fid, "fuente": fila.get("fuente", ""), "genero": fila.get("genero", ""), "fecha": fila.get("fecha", ""), "periodo": fila.get("periodo", "")}
        ej = construir_ejemplo_desde_brief(texto_h, brief, rng=random.Random(args.seed + 50_000 + i), meta=meta)
        _validar_y_sumar(ej, fid, "desde_brief", args.n_brief)

    # Anclas
    for i, fid in enumerate(cand_ancla_ids):
        if conteo["anclas_formato"] >= args.n_anclas:
            break
        fila = por_id[fid]
        texto_h = normalizar_unicode(fila["texto"]).strip()
        meta = {"id": fid, "fuente": fila.get("fuente", ""), "genero": fila.get("genero", ""), "fecha": fila.get("fecha", ""), "periodo": fila.get("periodo", "")}
        try:
            ej = generar_ancla_formato(texto_h, rng=random.Random(args.seed + 100_000 + i), meta=meta)
            if not validar_ancla(ej):
                rechazos["ancla_invalida"] = rechazos.get("ancla_invalida", 0) + 1
                continue
        except ValueError:
            rechazos["ancla_corta"] = rechazos.get("ancla_corta", 0) + 1
            continue
        _validar_y_sumar(ej, fid, "anclas_formato", args.n_anclas)

    rng.shuffle(aceptados)
    args.salida.mkdir(parents=True, exist_ok=True)
    with (args.salida / "train.jsonl").open("w", encoding="utf-8") as fh:
        for ej in aceptados:
            fh.write(json.dumps(ej, ensure_ascii=False) + "\n")
    shutil.copy2(args.valid_sft, args.salida / "valid.jsonl")

    resumen = {
        "total_train": len(aceptados),
        "tareas": conteo,
        "rechazos": rechazos,
        "segundos": round(time.time() - t0, 1),
    }
    (args.salida / "resumen_piloto_v1.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[piloto_v1] LISTO: {json.dumps(resumen, ensure_ascii=False)}", flush=True)


if __name__ == "__main__":
    main()
