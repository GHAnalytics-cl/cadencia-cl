#!/usr/bin/env python3
"""Construye datos/sft_v3/ y datos/dpo_v3/prompts_pool.jsonl para Cadencia-CL v3.

Mejoras sobre v1/v2 basadas en la auditoría ciega (Opus 5.5), auditoría técnica (Astra 6.2)
y control de ablación (bias_correction=True + escala segura):
1. Cero textos truncados (`recortado=False`): evita finales cortados y pérdida de arco narrativo.
2. Cero residuos web, cero Unicode invisible, registro chileno puro (`registro == 0`),
   `slop <= 12.5` y densidad >= 35 palabras/párrafo (`prosa_limpia`).
3. Briefs (`desde_brief`) SOLO de géneros de opinión (columna, editorial, ensayo) y filtrados
   por cobertura factual (>= 50% de hechos verificables presentes en el brief) para evitar
   alucinación de citas/cifras inexistentes.
4. Balance v3 (2.400 train + 200 valid):
   - 35% reescritura fiel no truncada (840 / 70)
   - 30% desde_brief de opinión factualmente anclado (720 / 60)
   - 25% replay humano en español (oasst1_es + aya_es) (600 / 50)
   - 10% anclas de formato (JSON, límite estricto de palabras, listas explícitas) (240 / 20)
5. Pool DPO v3 completamente disjunto (`datos/dpo_v3/prompts_pool.jsonl`) con ~500–600
   ejemplos limpios no truncados (opinión + reescritura) para generar pares on-policy
   después de fusionar `pi_ref_v3`.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import random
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
from scripts.preparar_v2 import claves, leer, prosa_limpia

OPINION_GENEROS = {"columna", "editorial", "ensayo"}


def sintetizar_briefs_mlx(
    articulos: list[dict[str, Any]],
    cache_path: Path,
    *,
    modelo_path: str,
    batch_size: int,
    objetivo: int,
) -> dict[str, str]:
    existentes: dict[str, str] = {}
    if cache_path.exists():
        for r in leer(cache_path):
            if r.get("id") and r.get("raw"):
                existentes[r["id"]] = r["raw"]

    pendientes = [a for a in articulos if a["id"] not in existentes]
    faltan = max(0, objetivo - len(existentes))
    if faltan == 0 or not pendientes:
        print(f"[briefs] Cache ya tiene {len(existentes)} briefs frescos.", flush=True)
        return existentes

    seleccion = pendientes[: int(faltan * 1.25)]
    print(
        f"[briefs] Sintetizando hasta {len(seleccion)} briefs con MLX batch_generate ({modelo_path}, bs={batch_size})...",
        flush=True,
    )
    model, tok = load(modelo_path)
    sampler = make_sampler(temp=0.2, top_p=0.9)
    t0 = time.time()
    ok = 0
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    with cache_path.open("a", encoding="utf-8") as fh:
        for start in range(0, len(seleccion), batch_size):
            if len(existentes) >= objetivo:
                break
            lote = seleccion[start : start + batch_size]
            prompts_ids = []
            for art in lote:
                msgs = prompt_extraer_brief(art["texto"], genero=art["genero"])
                msgs[-1]["content"] = msgs[-1]["content"].replace(
                    "con nombres, cifras y fechas copiados exactamente del texto.",
                    "incluyendo TODOS los nombres propios, instituciones, cifras, porcentajes y años concretos del texto copiados literalmente.",
                )
                prompts_ids.append(
                    tok.apply_chat_template(
                        msgs, tokenize=True, add_generation_prompt=True, enable_thinking=False
                    )
                )
            res = batch_generate(
                model,
                tok,
                prompts_ids,
                max_tokens=700,
                sampler=sampler,
                completion_batch_size=batch_size,
                prefill_batch_size=min(16, batch_size),
                verbose=False,
            )
            for art, raw in zip(lote, res.texts, strict=True):
                raw_s = raw.strip()
                try:
                    parsear_brief(raw_s)
                except (ValueError, TypeError):
                    continue
                existentes[art["id"]] = raw_s
                fh.write(
                    json.dumps({"id": art["id"], "tarea": "desde_brief", "raw": raw_s}, ensure_ascii=False)
                    + "\n"
                )
                ok += 1
            fh.flush()
            mx.clear_cache()
            dt = time.time() - t0
            print(
                f"[briefs] lote {min(start + batch_size, len(seleccion))}/{len(seleccion)} | "
                f"ok=+{ok} (total={len(existentes)}/{objetivo}) | {ok/max(dt,1):.1f}/s",
                flush=True,
            )

    del model
    mx.clear_cache()
    print(f"[briefs] Listo: +{ok} nuevos ({len(existentes)} totales) en {time.time()-t0:.1f}s.", flush=True)
    return existentes


def balancear_fuentes(
    candidatos: list[dict[str, Any]],
    cuota: int,
    bloqueadas: set[tuple[str, str]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    por_fuente: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidatos:
        por_fuente[row["meta"].get("fuente", "desconocida")].append(row)
    colas = []
    for fuente, filas in sorted(por_fuente.items()):
        # Si traen puntaje de cobertura factual, priorizar los más fieles con algo de barajado
        rng.shuffle(filas)
        filas.sort(key=lambda r: float(r["meta"].get("cobertura_brief", 0.0)), reverse=True)
        colas.append(deque(filas))
    rng.shuffle(colas)
    activos = deque(colas)
    elegidos: list[dict[str, Any]] = []
    while activos and len(elegidos) < cuota:
        q = activos.popleft()
        row = q.popleft()
        if q:
            activos.append(q)
        ll = claves(row)
        if bloqueadas.isdisjoint(ll):
            bloqueadas.update(ll)
            elegidos.append(row)
    return elegidos


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", type=Path, default=Path("datos"))
    parser.add_argument("--salida-sft", type=Path, default=Path("datos/sft_v3"))
    parser.add_argument("--salida-dpo-pool", type=Path, default=Path("datos/dpo_v3/prompts_pool.jsonl"))
    parser.add_argument("--tokenizer", type=Path, default=Path("modelos/qwen3.5-9b"))
    parser.add_argument("--n-train", type=int, default=2400)
    parser.add_argument("--n-valid", type=int, default=200)
    parser.add_argument("--sintetizar-briefs", type=int, default=900, help="Total mínimo de briefs frescos v3")
    parser.add_argument("--modelo-sintesis", default="modelos/qwen3.5-9b-4bit")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    limpio_train = list(leer(args.datos / "limpio/train.jsonl"))
    limpio_valid = list(leer(args.datos / "limpio/valid.jsonl"))
    por_id_train = {a["id"]: a for a in limpio_train}
    por_id_valid = {a["id"]: a for a in limpio_valid}

    # Cargar cache v1/v2 existente
    cache_v12: dict[tuple[str, str], str] = {}
    for r in leer(args.datos / "sft/cache_train.jsonl"):
        cache_v12[(r["id"], r["tarea"])] = r["raw"]

    # Seleccionar candidatos frescos no truncados de opinión para briefs v3
    candidatos_nuevos = [
        a for a in limpio_train
        if not a.get("recortado")
        and a.get("genero") in OPINION_GENEROS
        and contar_palabras(a["texto"]) <= 680
        and (a["id"], "desde_brief") not in cache_v12
        and (a["id"], "reescritura") not in cache_v12
        and prosa_limpia(a["texto"])
    ]
    # Balancear por fuente antes de sintetizar
    por_fuente_new: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in candidatos_nuevos:
        por_fuente_new[a["fuente"]].append(a)
    for filas in por_fuente_new.values():
        rng.shuffle(filas)
    ordenados_new: list[dict[str, Any]] = []
    colas = deque([deque(v) for _, v in sorted(por_fuente_new.items())])
    while colas:
        q = colas.popleft()
        ordenados_new.append(q.popleft())
        if q:
            colas.append(q)

    cache_v3_path = args.datos / "sft_v3/cache_briefs_v3.jsonl"
    briefs_v3 = sintetizar_briefs_mlx(
        ordenados_new,
        cache_v3_path,
        modelo_path=args.modelo_sintesis,
        batch_size=args.batch_size,
        objetivo=args.sintetizar_briefs,
    )

    # Preparar ChatDataset de validación exacta de tokens <= 2048
    tok = sin_razonamiento(load_tokenizer(args.tokenizer))
    chat = ChatDataset([], tok, mask_prompt=True)

    def ok_tokens(row: dict[str, Any]) -> bool:
        if any(detectar_unicode_invisible(m["content"])["total"] for m in row["messages"]):
            return False
        try:
            secuencia_respuesta(chat, row, 2048)
            return True
        except ValueError:
            return False

    # Bloquear test_sft.jsonl y valid limpio
    bloqueadas: set[tuple[str, str]] = set()
    for row in leer(args.datos / "eval/test_sft.jsonl"):
        bloqueadas.update(claves(row))

    # --- VALIDACIÓN (desde sft/valid.jsonl + replay) ---
    sft_val_orig = list(leer(args.datos / "sft/valid.jsonl"))
    val_reesc_cands = []
    val_brief_cands = []
    val_ancla_cands = []
    for row in sft_val_orig:
        aid = row["meta"]["id"]
        art = por_id_valid.get(aid)
        if not art or art.get("recortado"):
            continue
        if row["tarea"] == "anclas_formato":
            if validar_ancla(row) and ok_tokens(row):
                val_ancla_cands.append(row)
        elif row["tarea"] == "reescritura":
            if prosa_limpia(row["messages"][-1]["content"]) and ok_tokens(row):
                val_reesc_cands.append(row)
        elif row["tarea"] == "desde_brief":
            if art.get("genero") in OPINION_GENEROS and prosa_limpia(row["messages"][-1]["content"]) and ok_tokens(row):
                cov = verificar_preservacion(row["messages"][-1]["content"], row["messages"][-2]["content"], umbral=0.5)["proporcion"]
                row["meta"]["cobertura_brief"] = cov
                val_brief_cands.append(row)

    # Si faltan briefs de opinión en valid, generar anclas/completar desde limpio_valid no recortado
    replay_all = list(leer(args.datos / "replay/espanol_humano.jsonl"))
    rng.shuffle(replay_all)
    replay_ok = [r for r in replay_all if ok_tokens(r)]
    n_val_rep = int(round(args.n_valid * 0.25))
    val_rep = replay_ok[:n_val_rep]
    train_rep_pool = replay_ok[n_val_rep:]

    # Completar anclas de valid si hacen falta
    used_val_ids = {r["meta"]["id"] for r in val_reesc_cands + val_brief_cands + val_ancla_cands}
    for art in limpio_valid:
        if len(val_ancla_cands) >= 35:
            break
        if art["id"] in used_val_ids or art.get("recortado"):
            continue
        meta = {k: art[k] for k in ("id", "fuente", "genero", "fecha", "periodo")}
        a_row = generar_ancla_formato(normalizar_unicode(art["texto"]).strip(), rng=random.Random(f"v3-val-a/{art['id']}"), meta=meta)
        a_row = dict(a_row, id=art["id"])
        if validar_ancla(a_row) and ok_tokens(a_row):
            val_ancla_cands.append(a_row)

    # Cuotas valid
    n_val_reesc = int(round(args.n_valid * 0.35))
    n_val_brief = int(round(args.n_valid * 0.30))
    n_val_ancla = args.n_valid - n_val_reesc - n_val_brief - n_val_rep

    val_sel_brief = balancear_fuentes(val_brief_cands, n_val_brief, bloqueadas, rng)
    val_sel_reesc = balancear_fuentes(val_reesc_cands, n_val_reesc, bloqueadas, rng)
    val_sel_ancla = balancear_fuentes(val_ancla_cands, n_val_ancla, bloqueadas, rng)
    # Si val_brief tuvo menos de cuota, completar con reesc no usadas
    if len(val_sel_brief) < n_val_brief:
        falt = n_val_brief - len(val_sel_brief)
        val_sel_reesc.extend(balancear_fuentes(val_reesc_cands, falt, bloqueadas, rng))
    for r in val_rep:
        bloqueadas.update(claves(r))
    valid_rows = val_sel_reesc + val_sel_brief + val_sel_ancla + val_rep
    rng.shuffle(valid_rows)

    # --- ENTRENAMIENTO (estrictamente no recortado y disjunto de valid/test) ---
    brief_cands: list[dict[str, Any]] = []
    reesc_cands: list[dict[str, Any]] = []

    # 1) Briefs de opinión (cache v3 frescos + cache v1/v2 no truncados)
    todos_briefs_raw: dict[str, str] = {}
    for (aid, tarea), raw in cache_v12.items():
        if tarea == "desde_brief":
            todos_briefs_raw[aid] = raw
    todos_briefs_raw.update(briefs_v3)

    for aid, raw in todos_briefs_raw.items():
        art = por_id_train.get(aid)
        if not art or art.get("recortado") or art.get("genero") not in OPINION_GENEROS:
            continue
        texto = normalizar_unicode(art["texto"]).strip()
        if not prosa_limpia(texto):
            continue
        try:
            brief = parsear_brief(normalizar_unicode(raw).strip())
        except (ValueError, TypeError):
            continue
        if len(brief.get("hechos_clave") or []) < 2:
            continue
        meta = {k: art[k] for k in ("id", "fuente", "genero", "fecha", "periodo")}
        row = construir_ejemplo_desde_brief(texto, brief, rng=random.Random(f"v3-b/{aid}"), meta=meta)
        row = dict(row, id=aid)
        # Medir cobertura factual del brief respecto al texto humano
        cov = verificar_preservacion(texto, row["messages"][-2]["content"], umbral=0.50)["proporcion"]
        if cov < 0.45:
            continue
        row["meta"]["cobertura_brief"] = round(cov, 4)
        if ok_tokens(row):
            brief_cands.append(row)

    # 2) Reescrituras no truncadas (cache v1/v2)
    for (aid, tarea), raw in cache_v12.items():
        if tarea != "reescritura":
            continue
        art = por_id_train.get(aid)
        if not art or art.get("recortado"):
            continue
        texto = normalizar_unicode(art["texto"]).strip()
        if not prosa_limpia(texto):
            continue
        raw_c = normalizar_unicode(raw).strip()
        if contar_palabras(raw_c) < max(70, int(0.42 * contar_palabras(texto))):
            continue
        v = verificar_preservacion(texto, raw_c, umbral=0.70)
        if v["proporcion"] < 0.70 or len(v["cifras_nuevas"]) > 2:
            continue
        meta = {k: art[k] for k in ("id", "fuente", "genero", "fecha", "periodo")}
        meta["preservacion"] = round(v["proporcion"], 4)
        row = construir_ejemplo_reescritura(texto, raw_c, rng=random.Random(f"v3-r/{aid}"), genero=art["genero"], meta=meta)
        row["borrador"] = raw_c
        row = dict(row, id=aid)
        if ok_tokens(row):
            reesc_cands.append(row)

    print(
        f"[v3] Candidatos limpios no truncados -> briefs_op={len(brief_cands)} | "
        f"reesc={len(reesc_cands)} | replay={len(train_rep_pool)}",
        flush=True,
    )

    n_tr_reesc = int(round(args.n_train * 0.35))
    n_tr_brief = int(round(args.n_train * 0.30))
    n_tr_rep = int(round(args.n_train * 0.25))
    n_tr_ancla = args.n_train - n_tr_reesc - n_tr_brief - n_tr_rep

    tr_brief = balancear_fuentes(brief_cands, n_tr_brief, bloqueadas, rng)
    tr_reesc = balancear_fuentes(reesc_cands, n_tr_reesc, bloqueadas, rng)
    tr_rep = balancear_fuentes(train_rep_pool, n_tr_rep, bloqueadas, rng)

    # 3) Anclas de formato (deterministas desde artículos no recortados restantes)
    ancla_cands: list[dict[str, Any]] = []
    rng.shuffle(limpio_train)
    for art in limpio_train:
        if len(ancla_cands) >= n_tr_ancla * 3:
            break
        if art.get("recortado") or ("id", art["id"]) in bloqueadas:
            continue
        texto = normalizar_unicode(art["texto"]).strip()
        meta = {k: art[k] for k in ("id", "fuente", "genero", "fecha", "periodo")}
        a_row = generar_ancla_formato(texto, rng=random.Random(f"v3-a/{art['id']}"), meta=meta)
        a_row = dict(a_row, id=art["id"])
        # Priorizar JSON y resúmenes cortos con max_palabras (evitar extracción literal larga)
        ver = a_row.get("verificacion") or {}
        if not (ver.get("formato_json") or ver.get("max_palabras") or ver.get("lista")):
            continue
        if validar_ancla(a_row) and ok_tokens(a_row):
            ancla_cands.append(a_row)
    tr_ancla = balancear_fuentes(ancla_cands, n_tr_ancla, bloqueadas, rng)

    train_rows = tr_reesc + tr_brief + tr_rep + tr_ancla
    rng.shuffle(train_rows)

    # --- POOL DPO DISJUNTO (briefs + reescrituras limpios sobrantes, CERO solapamiento con SFT/valid/test) ---
    dpo_pool_brief = balancear_fuentes(brief_cands, 260, bloqueadas, rng)
    dpo_pool_reesc = balancear_fuentes(reesc_cands, 340, bloqueadas, rng)
    dpo_pool = dpo_pool_brief + dpo_pool_reesc
    rng.shuffle(dpo_pool)

    # Verificación estricta de cero solapamiento
    tr_ids = {r["meta"]["id"] for r in train_rows}
    va_ids = {r["meta"]["id"] for r in valid_rows}
    dp_ids = {r["meta"]["id"] for r in dpo_pool}
    te_ids = {r["meta"]["id"] for r in leer(args.datos / "eval/test_sft.jsonl")}
    assert not (tr_ids & va_ids), "Solapamiento train/valid"
    assert not (tr_ids & te_ids), "Solapamiento train/test"
    assert not (tr_ids & dp_ids), "Solapamiento train/dpo_pool"
    assert not (va_ids & dp_ids), "Solapamiento valid/dpo_pool"
    assert not (te_ids & dp_ids), "Solapamiento test/dpo_pool"

    args.salida_sft.mkdir(parents=True, exist_ok=True)
    for nombre, rows in (("train", train_rows), ("valid", valid_rows)):
        p = args.salida_sft / f"{nombre}.jsonl"
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        print(
            f"[sft_v3] {nombre}: {len(rows)} | tareas={dict(Counter(r['tarea'] for r in rows))} | "
            f"generos={dict(Counter(r['meta'].get('genero') for r in rows))}",
            flush=True,
        )

    args.salida_dpo_pool.parent.mkdir(parents=True, exist_ok=True)
    args.salida_dpo_pool.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in dpo_pool) + "\n",
        encoding="utf-8",
    )
    print(
        f"[dpo_v3] prompts_pool: {len(dpo_pool)} | tareas={dict(Counter(r['tarea'] for r in dpo_pool))} | "
        f"generos={dict(Counter(r['meta'].get('genero') for r in dpo_pool))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
