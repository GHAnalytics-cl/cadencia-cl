#!/usr/bin/env python3
"""Genera pares DPO v3.1 on-policy + anti-bucle minimal-pair desde pi_ref_v3.

Incorpora todos los hallazgos P0/P1 de las auditorías de Astra 6.2 y Opus 5.5:
1. Cero `rejected` truncados: `max_tokens=1150` y exigencia de cierre con puntuación en
   ambos lados (`chosen` y `rejected`), descartando salidas cortadas por tope de tokens.
2. Cero premio a inventar datos: filtra `chosen` que introduzcan cifras ausentes del prompt.
3. Cero firmas biográficas ni residuos web en `chosen`.
4. Control estricto de *length bias*: exige razón de largos `0.72 <= len(rej)/len(cho) <= 1.32`
   y balancea `chosen_mas_corto` vs `rejected_mas_corto` cerca de 50/50.
5. Pares mínimos `anti_bucle`: `chosen` = salida limpia de `pi_ref_v3`, `rejected` = ESA MISMA
   salida con una repetición realista insertada en una posición interior aleatoria (conservando
   el cierre original), aislando 100% la señal anti-repetición sin mezclar estilo ni truncado.
6. Metadatos consistentes: `slop_rejected` y `delta_slop` recalculados siempre sobre los
   textos finales escritos a disco.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import re
import time
from typing import Any

import mlx.core as mx
from mlx_lm import batch_generate, load
from mlx_lm.sample_utils import make_logits_processors, make_sampler

from cadencia_cl.dpo_mlx import tokenizar_par
from cadencia_cl.prompts_sintesis import verificar_preservacion
from cadencia_cl.sft_mlx import sin_razonamiento
from cadencia_cl.slopbench import analizar_texto, detectar_unicode_invisible, dividir_parrafos

END_PUNC = re.compile(r'[.!?»"”’)\]]\s*$')
FIRMA_WEB = re.compile(
    r"(?im)(?:^\*?[A-ZÁÉÍÓÚÑ][^.\n]{3,70}\s+es\s+(?:abogad|economist|profesor|académic|"
    r"periodist|investigador|director|consultor|bioquímic|ingenier|sociólog|médic|"
    r"escritor|columnist|psicólog|arquitect|cientista|decano|exministr)|"
    r"fotografía de portada|ver el r[áa]nking|puedes inscribirte aquí|"
    r"sigue leyendo|lee también|^\s*carta de\s)",
)


def leer_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def tiene_bucle(texto: str) -> bool:
    toks = re.findall(r"[a-záéíóúñü0-9]+", texto.lower())
    if len(toks) < 36:
        return False
    seen: dict[tuple[str, ...], int] = {}
    for i in range(len(toks) - 5):
        ng = tuple(toks[i : i + 6])
        seen[ng] = seen.get(ng, 0) + 1
        if seen[ng] >= 3:
            return True
    return False


def fabricar_par_minimo_bucle(texto_limpio: str, rng: random.Random) -> str | None:
    """Inserta una repetición realista en una posición interior conservando el cierre original."""
    parrafos = dividir_parrafos(texto_limpio)
    if len(parrafos) < 4:
        return None
    # Elegir un párrafo interior (ni primero ni último)
    idx = rng.randrange(1, len(parrafos) - 1)
    oraciones = [s.strip() for s in re.split(r"(?<=[.!?])\s+", parrafos[idx].strip()) if len(s.split()) >= 8]
    if not oraciones:
        return None
    s_rep = rng.choice(oraciones)
    # Insertar 2 repeticiones en puntos interiores distintos (manteniendo el cierre intacto)
    nuevo = list(parrafos)
    if rng.random() < 0.5:
        nuevo[idx] = f"{parrafos[idx]} {s_rep} {s_rep}"
    else:
        pos2 = min(idx + 1, len(parrafos) - 1)
        nuevo[idx] = f"{parrafos[idx]} {s_rep}"
        nuevo[pos2] = f"{s_rep} {parrafos[pos2]}"
    out = "\n\n".join(nuevo)
    return out if tiene_bucle(out) else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", default="modelos/pi_ref_v3", help="Modelo pi_ref_v3 BF16")
    parser.add_argument("--pool", type=Path, default=Path("datos/dpo_v3/prompts_pool.jsonl"))
    parser.add_argument("--salida", type=Path, default=Path("datos/dpo_v3"))
    parser.add_argument("--limite-pool", type=int, default=600)
    parser.add_argument("--n-train", type=int, default=280)
    parser.add_argument("--n-valid", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--max-tokens", type=int, default=1150)
    parser.add_argument("--temperature", type=float, default=0.92)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    t0 = time.time()
    rng = random.Random(args.seed)
    pool = leer_jsonl(args.pool)
    rng.shuffle(pool)
    pool = pool[: args.limite_pool]
    args.salida.mkdir(parents=True, exist_ok=True)

    # Reutilizar caché limpio (solo salidas que cerraron con puntuación) y regenerar faltantes/truncadas
    cache_path = args.salida / "onpolicy_cache_v31.jsonl"
    cached: dict[str, str] = {}
    for cp in (args.salida / "onpolicy_cache.jsonl", cache_path):
        if cp.exists():
            for r in leer_jsonl(cp):
                out = (r.get("output") or "").strip()
                if out and END_PUNC.search(out):
                    cached[r["id"]] = out

    # Pre-filtrar pool para no gastar GPU en artículos chosen con firma o cifras inventadas
    pool_elegible = []
    for r in pool:
        ch = r["messages"][-1]["content"].strip()
        if not END_PUNC.search(ch) or FIRMA_WEB.search(ch):
            continue
        prompt_txt = r["messages"][-2]["content"]
        if len(verificar_preservacion(prompt_txt, ch)["cifras_nuevas"]) > 0:
            continue
        pool_elegible.append(r)

    pendientes = [r for r in pool_elegible if r["meta"]["id"] not in cached]
    print(
        f"[dpo_v3.1] Pool elegible (sin firmas/cifras inventadas/truncado): {len(pool_elegible)} | "
        f"caché limpio: {len(pool_elegible) - len(pendientes)} | pendientes: {len(pendientes)}",
        flush=True,
    )

    if pendientes:
        print(f"[dpo_v3.1] Cargando {args.modelo} (max_tokens={args.max_tokens})...", flush=True)
        model, tok = load(args.modelo)
        sin_razonamiento(tok)
        sampler = make_sampler(temp=args.temperature, top_p=1.0, min_p=0.05)
        lp = make_logits_processors(repetition_penalty=1.0)
        with cache_path.open("a", encoding="utf-8") as cfh:
            for start in range(0, len(pendientes), args.batch_size):
                sub = pendientes[start : start + args.batch_size]
                pids = [
                    tok.apply_chat_template(r["messages"][:-1], tokenize=True, add_generation_prompt=True)
                    for r in sub
                ]
                res = batch_generate(
                    model,
                    tok,
                    pids,
                    max_tokens=args.max_tokens,
                    sampler=sampler,
                    logits_processors=lp,
                    completion_batch_size=args.batch_size,
                    prefill_batch_size=min(16, args.batch_size),
                    verbose=False,
                )
                for r, out in zip(sub, res.texts, strict=True):
                    cached[r["meta"]["id"]] = out.strip()
                    cfh.write(json.dumps({"id": r["meta"]["id"], "output": out.strip()}, ensure_ascii=False) + "\n")
                cfh.flush()
                mx.clear_cache()
                dt = time.time() - t0
                hechos = min(start + args.batch_size, len(pendientes))
                print(f"[dpo_v3.1] on-policy {hechos}/{len(pendientes)} ({hechos/max(dt,1):.2f}/s)", flush=True)
        del model
        mx.clear_cache()
    else:
        from mlx_lm.tokenizer_utils import load as load_tok
        tok = sin_razonamiento(load_tok(args.modelo))

    # Construir pares contrastivos limpios y sin atajos
    onpolicy_c_short: list[dict[str, Any]] = []
    onpolicy_r_short: list[dict[str, Any]] = []
    min_pairs_bucle: list[dict[str, Any]] = []

    for row in pool_elegible:
        aid = row["meta"]["id"]
        rej = cached.get(aid, "").strip()
        chosen = row["messages"][-1]["content"].strip()
        if not rej or rej == chosen or not END_PUNC.search(rej):
            continue
        if detectar_unicode_invisible(rej)["total"] > 0 or detectar_unicode_invisible(chosen)["total"] > 0:
            continue

        # Verificar que rejected no haya pegado en el tope de tokens
        rej_ids = tok.encode(rej)
        if len(rej_ids) >= args.max_tokens - 10:
            continue

        lc = len(chosen.split())
        lr = len(rej.split())
        ratio = lr / max(lc, 1)

        an_c = analizar_texto(chosen)
        an_r = analizar_texto(rej)
        bucle_real = tiene_bucle(rej)
        tiene_md = "**" in rej or re.search(r"(?m)^#{1,3}\s", rej) is not None
        delta_slop = round(an_r["slop_index"] - an_c["slop_index"], 2)
        delta_lex = round(an_r["componentes"]["lexico"] - an_c["componentes"]["lexico"], 2)

        # 1) Par on-policy: humano vs salida pi_ref (exigiendo señal estilística real y ratio de largo controlado)
        if 0.72 <= ratio <= 1.32 and (bucle_real or tiene_md or delta_slop >= 2.5 or delta_lex >= 2.0):
            pair = {
                "id": f"v31-{aid}",
                "messages": row["messages"][:-1],
                "chosen": chosen,
                "rejected": rej,
                "source_type": "on_policy",
                "meta": {
                    **row["meta"],
                    "tarea": row.get("tarea"),
                    "subtipo": "on_policy",
                    "slop_chosen": an_c["slop_index"],
                    "slop_rejected": an_r["slop_index"],
                    "delta_slop": delta_slop,
                    "ratio_len": round(ratio, 3),
                    "bucle_real": bucle_real,
                },
            }
            try:
                tokenizar_par(tok, pair, 2048)
                if lc <= lr:
                    onpolicy_c_short.append(pair)
                else:
                    onpolicy_r_short.append(pair)
                continue
            except ValueError:
                pass

        # 2) Par mínimo anti-bucle: chosen = salida limpia de pi_ref, rejected = esa misma salida con repetición interior
        if not bucle_real and not tiene_md and an_r["slop_index"] <= 16.0:
            neg_b = fabricar_par_minimo_bucle(rej, rng)
            if neg_b and neg_b != rej:
                an_b = analizar_texto(neg_b)
                mp = {
                    "id": f"v31b-{aid}",
                    "messages": row["messages"][:-1],
                    "chosen": rej,
                    "rejected": neg_b,
                    "source_type": "sloppy",
                    "meta": {
                        **row["meta"],
                        "tarea": row.get("tarea"),
                        "subtipo": "anti_bucle_minimo",
                        "slop_chosen": an_r["slop_index"],
                        "slop_rejected": an_b["slop_index"],
                        "delta_slop": round(an_b["slop_index"] - an_r["slop_index"], 2),
                        "ratio_len": round(len(neg_b.split()) / max(len(rej.split()), 1), 3),
                        "bucle_real": False,
                    },
                }
                try:
                    tokenizar_par(tok, mp, 2048)
                    min_pairs_bucle.append(mp)
                except ValueError:
                    pass

    # Ordenar por mayor señal estilística
    onpolicy_c_short.sort(key=lambda r: (r["meta"]["bucle_real"], r["meta"]["delta_slop"]), reverse=True)
    onpolicy_r_short.sort(key=lambda r: (r["meta"]["bucle_real"], r["meta"]["delta_slop"]), reverse=True)
    rng.shuffle(min_pairs_bucle)

    print(
        f"[dpo_v3.1] Elegibles -> on_policy(chosen<=rej)={len(onpolicy_c_short)} | "
        f"on_policy(rej<chosen)={len(onpolicy_r_short)} | anti_bucle_minimo={len(min_pairs_bucle)}",
        flush=True,
    )

    total_objetivo = args.n_train + args.n_valid
    n_bucle = min(len(min_pairs_bucle), max(24, int(total_objetivo * 0.14)))
    n_on_target = total_objetivo - n_bucle

    # Balancear chosen más corto vs rejected más corto (máx 54% / 46% para eliminar length bias!)
    max_lado = int(math.ceil(n_on_target * 0.54)) if "math" in globals() else int(n_on_target * 0.54 + 1)
    n_r = min(len(onpolicy_r_short), max_lado)
    n_c = min(len(onpolicy_c_short), max(min(n_r + 12, max_lado), n_on_target - n_r))
    # Ajustar si un lado tiene menos
    sel_on = onpolicy_c_short[:n_c] + onpolicy_r_short[:n_r]
    sel_bucle = min_pairs_bucle[:n_bucle]

    seleccion_raw = sel_on + sel_bucle
    # Deduplicar por id, prompt y chosen
    usados_p, usados_c = set(), set()
    seleccion: list[dict[str, Any]] = []
    for p in seleccion_raw:
        pk = json.dumps(p["messages"], ensure_ascii=False, sort_keys=True)
        if pk in usados_p or p["chosen"] in usados_c:
            continue
        usados_p.add(pk)
        usados_c.add(p["chosen"])
        seleccion.append(p)

    rng.shuffle(seleccion)
    n_val = min(args.n_valid, max(24, len(seleccion) // 9))
    valid = seleccion[:n_val]
    train = seleccion[n_val : n_val + args.n_train]

    for nombre, rows in (("train", train), ("valid", valid)):
        p = args.salida / f"{nombre}.jsonl"
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        c_shorter = sum(1 for r in rows if len(r["chosen"].split()) < len(r["rejected"].split()))
        on_only = [r for r in rows if r["source_type"] == "on_policy"]
        c_shorter_on = sum(1 for r in on_only if len(r["chosen"].split()) < len(r["rejected"].split()))
        print(
            f"[dpo_v3.1] {nombre}: {len(rows)} | tipos={dict(Counter(r['meta']['subtipo'] for r in rows))} | "
            f"chosen_shorter={c_shorter}/{len(rows)} ({100*c_shorter/max(len(rows),1):.1f}%) | "
            f"on_policy_chosen_shorter={c_shorter_on}/{len(on_only)} ({100*c_shorter_on/max(len(on_only),1):.1f}%)",
            flush=True,
        )
    print(f"[dpo_v3.1] Listo en {time.time()-t0:.1f}s.", flush=True)


if __name__ == "__main__":
    main()
