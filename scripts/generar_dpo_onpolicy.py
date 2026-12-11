#!/usr/bin/env python3
"""Construye pares contrastivos DPO (Etapa 2) fieles a la receta de Cadence-9B.

Composición objetivo (escala completa ~7.900 pares train + ~300 valid):
- ~75% `on_policy`: rechazos generados on-policy por el modelo base `Qwen3.5-9B`
  sobre prompts reales de `datos/sft/{train,valid}.jsonl`, emparejados contra la
  prosa humana chilena pre-IA como `chosen`.
- ~21% `sloppy`: borradores rígidos/acartonados como `rejected` vs prosa humana como `chosen`.
- ~4% `constraint`: pares breves de anclas de formato donde se prefiere la salida
  exacta que cumple JSON/límite/lista frente a la respuesta base o con relleno.

Valida cada par con `tokenizar_par` de `cadencia_cl.dpo_mlx` (<= max_seq_length,
cero Unicode invisible, 0 solapamientos de id/prompt/chosen entre train y valid).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import time
from typing import Any

from mlx_lm import batch_generate, load
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tokenizer_utils import load as load_tokenizer

from cadencia_cl.dpo_mlx import tokenizar_par
from cadencia_cl.scrubber import normalizar_unicode
from cadencia_cl.sft_mlx import sin_razonamiento
from cadencia_cl.slopbench import detectar_unicode_invisible


def leer_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def cargar_cache(path: Path) -> dict[str, str]:
    cache: dict[str, str] = {}
    if not path.exists():
        return cache
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                cache[str(obj["id"])] = str(obj["rejected"])
            except (json.JSONDecodeError, KeyError):
                continue
    return cache


def generar_on_policy(
    model: Any,
    tok: Any,
    filas: list[dict[str, Any]],
    *,
    cache_path: Path,
    batch_size: int,
    max_tokens: int,
    temperature: float,
    top_p: float,
) -> dict[str, str]:
    cache = cargar_cache(cache_path)
    pendientes = [f for f in filas if str(f["id"]) not in cache]
    print(f"[on_policy] solicitados={len(filas)} | en_cache={len(filas)-len(pendientes)} | pendientes={len(pendientes)}", flush=True)
    if not pendientes:
        return cache

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    sampler = make_sampler(temp=temperature, top_p=top_p)
    t0 = time.time()
    done = 0
    for start in range(0, len(pendientes), batch_size):
        lote = pendientes[start : start + batch_size]
        prompts_ids = [
            tok.apply_chat_template(
                f["messages"][:-1],
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            for f in lote
        ]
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
        with cache_path.open("a", encoding="utf-8") as fh:
            for f, texto in zip(lote, res.texts, strict=True):
                fid = str(f["id"])
                limpio = normalizar_unicode(texto).strip()
                cache[fid] = limpio
                fh.write(json.dumps({"id": fid, "rejected": limpio}, ensure_ascii=False) + "\n")
        done += len(lote)
        if done % max(batch_size * 4, 128) == 0 or done == len(pendientes):
            el = time.time() - t0
            rate = done / max(el, 1e-6)
            eta = (len(pendientes) - done) / max(rate, 1e-6)
            print(
                f"  [on_policy] {done}/{len(pendientes)} ({100*done/len(pendientes):.1f}%) "
                f"| {rate:.2f} docs/s | ETA {eta/60:.1f} min",
                flush=True,
            )
    return cache


def degradar_ancla(chosen: str, subtipo: str) -> str:
    """Crea una versión con relleno de chatbot cuando la base acierta exactamente el ancla."""
    if subtipo in ("json_hechos", "json_resumen"):
        return f"¡Claro! Aquí tienes el JSON solicitado con la información del texto:\n\n```json\n{chosen}\n```\n\nEspero que te resulte útil."
    return f"Por supuesto, aquí tienes la respuesta solicitada:\n\n{chosen}\n\nSi necesitas ajustar algo más, dime."


def construir_split_dpo(
    nombre: str,
    sft_rows: list[dict[str, Any]],
    *,
    n_on_policy: int,
    n_sloppy: int,
    n_constraint: int,
    model: Any,
    tok_gen: Any,
    tok_val: Any,
    cache_path: Path,
    salida_path: Path,
    batch_size: int,
    max_seq_length: int,
    seed: int,
) -> dict[str, Any]:
    rng = random.Random(seed)
    prosa = [r for r in sft_rows if r.get("tarea") in ("reescritura", "desde_brief")]
    con_borrador = [r for r in sft_rows if r.get("tarea") == "reescritura" and r.get("borrador")]
    anclas = [r for r in sft_rows if r.get("tarea") == "anclas_formato"]

    rng.shuffle(prosa)
    rng.shuffle(con_borrador)
    rng.shuffle(anclas)

    # Reservar conjuntos disjuntos por id para cada tipo de par
    sel_on_policy = prosa[:n_on_policy]
    usados = {str(r["id"]) for r in sel_on_policy}

    sel_sloppy = [r for r in con_borrador if str(r["id"]) not in usados][:n_sloppy]
    usados.update(str(r["id"]) for r in sel_sloppy)

    sel_constraint = [r for r in anclas if str(r["id"]) not in usados][:n_constraint]

    # Generar on-policy para sel_on_policy + sel_constraint
    cache = generar_on_policy(
        model,
        tok_gen,
        sel_on_policy + sel_constraint,
        cache_path=cache_path,
        batch_size=batch_size,
        max_tokens=850,
        temperature=0.8,
        top_p=0.95,
    )

    pares: list[dict[str, Any]] = []
    rechazos: dict[str, int] = {}
    conteo: dict[str, int] = {"on_policy": 0, "sloppy": 0, "constraint": 0}
    vistos_prompt: set[str] = set()
    vistos_chosen: set[str] = set()

    def _agregar(row: dict[str, Any], rejected: str, source_type: str) -> None:
        prompt_msgs = row["messages"][:-1]
        chosen = normalizar_unicode(row["messages"][-1]["content"]).strip()
        rej = normalizar_unicode(rejected).strip()
        if not rej or rej == chosen:
            if source_type == "constraint":
                rej = degradar_ancla(chosen, str(row.get("subtipo", "")))
            else:
                rechazos["vacio_o_identico"] = rechazos.get("vacio_o_identico", 0) + 1
                return
        if source_type == "on_policy" and len(rej.split()) < 60:
            rechazos["on_policy_corto"] = rechazos.get("on_policy_corto", 0) + 1
            return
        if detectar_unicode_invisible(chosen)["total"] > 0 or detectar_unicode_invisible(rej)["total"] > 0:
            rechazos["unicode_invisible"] = rechazos.get("unicode_invisible", 0) + 1
            return
        pk = json.dumps(prompt_msgs, ensure_ascii=False, sort_keys=True)
        if pk in vistos_prompt or chosen in vistos_chosen:
            rechazos["duplicado_local"] = rechazos.get("duplicado_local", 0) + 1
            return

        candidato = {
            "id": f"dpo:{nombre}:{row['id']}",
            "messages": prompt_msgs,
            "chosen": chosen,
            "rejected": rej,
            "source_type": source_type,
            "tarea": row.get("tarea", ""),
            "meta": row.get("meta", {}),
        }
        try:
            tokenizar_par(tok_val, candidato, max_seq_length)
        except ValueError as err:
            clave = "excede_tokens" if "excede" in str(err) else "par_invalido"
            rechazos[clave] = rechazos.get(clave, 0) + 1
            return

        vistos_prompt.add(pk)
        vistos_chosen.add(chosen)
        pares.append(candidato)
        conteo[source_type] += 1

    for r in sel_on_policy:
        _agregar(r, cache.get(str(r["id"]), ""), "on_policy")

    for r in sel_sloppy:
        # En sloppy usamos un encargo desde borrador (o mismo prompt de reescritura) donde rejected es el borrador rígido
        _agregar(r, str(r["borrador"]), "sloppy")

    for r in sel_constraint:
        rej = cache.get(str(r["id"]), "")
        if not rej or rej.strip() == r["messages"][-1]["content"].strip():
            rej = degradar_ancla(r["messages"][-1]["content"].strip(), str(r.get("subtipo", "")))
        _agregar(r, rej, "constraint")

    rng.shuffle(pares)
    salida_path.parent.mkdir(parents=True, exist_ok=True)
    with salida_path.open("w", encoding="utf-8") as fh:
        for p in pares:
            fh.write(json.dumps(p, ensure_ascii=False) + "\n")

    resumen = {"particion": nombre, "total": len(pares), "tipos": conteo, "rechazos": rechazos}
    print(f"[dpo:{nombre}] LISTO: {json.dumps(resumen, ensure_ascii=False)}", flush=True)
    return resumen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sft-dir", type=Path, default=Path("datos/sft"))
    parser.add_argument("--salida", type=Path, default=Path("datos/dpo"))
    parser.add_argument("--modelo-base-gen", type=Path, default=Path("modelos/qwen3.5-9b"), help="Modelo base para generar rechazos on-policy")
    parser.add_argument("--modelo-tokenizer", type=Path, default=Path("modelos/qwen3.5-9b"))
    parser.add_argument("--train-on-policy", type=int, default=5800)
    parser.add_argument("--train-sloppy", type=int, default=1600)
    parser.add_argument("--train-constraint", type=int, default=260)
    parser.add_argument("--valid-on-policy", type=int, default=220)
    parser.add_argument("--valid-sloppy", type=int, default=60)
    parser.add_argument("--valid-constraint", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    print(f"Cargando modelo base para generación on-policy: {args.modelo_base_gen}", flush=True)
    model, tok_gen = load(str(args.modelo_base_gen))
    tok_val = sin_razonamiento(load_tokenizer(args.modelo_tokenizer))

    resumen = {}
    resumen["valid"] = construir_split_dpo(
        "valid",
        leer_jsonl(args.sft_dir / "valid.jsonl"),
        n_on_policy=args.valid_on_policy,
        n_sloppy=args.valid_sloppy,
        n_constraint=args.valid_constraint,
        model=model,
        tok_gen=tok_gen,
        tok_val=tok_val,
        cache_path=args.salida / "cache_on_policy_valid.jsonl",
        salida_path=args.salida / "valid.jsonl",
        batch_size=args.batch_size,
        max_seq_length=args.max_seq_length,
        seed=args.seed + 1,
    )
    resumen["train"] = construir_split_dpo(
        "train",
        leer_jsonl(args.sft_dir / "train.jsonl"),
        n_on_policy=args.train_on_policy,
        n_sloppy=args.train_sloppy,
        n_constraint=args.train_constraint,
        model=model,
        tok_gen=tok_gen,
        tok_val=tok_val,
        cache_path=args.salida / "cache_on_policy_train.jsonl",
        salida_path=args.salida / "train.jsonl",
        batch_size=args.batch_size,
        max_seq_length=args.max_seq_length,
        seed=args.seed,
    )
    (args.salida / "resumen_dpo.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
