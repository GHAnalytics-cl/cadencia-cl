#!/usr/bin/env python3
"""Evaluador multi-gate (7 puertas) para Cadencia-CL.

Soporta evaluar:
- Modelos locales MLX (`--backend mlx --modelo ... [--adaptador ...]`)
- Modelos servidos en oMLX (`--backend omlx --modelo ... [--skill-md ...]`) — listo también
  para el Frente 2 (Skill de escritura en modelos locales grandes vs Cadencia-CL-9B).

Evalúa simultáneamente:
1. SlopBench-CL (en reescrituras held-out y en los 30 prompts OOD)
2. Cero caracteres Unicode invisibles (0 tolerancia)
3. Preservación factual determinista (cifras, fechas, nombres y `hechos_obligatorios` en OOD)
4. Cumplimiento de formato y límites de palabras (JSON válido, `max_palabras`, anclas)
5. Exporta generaciones listas para juicio ciego A/B (Opus 5.5 / Astra 6.2).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import time
from typing import Any

import httpx
from mlx_lm import batch_generate, load
from mlx_lm.sample_utils import make_logits_processors, make_sampler

from cadencia_cl.prompts_sintesis import contar_palabras, verificar_preservacion
from cadencia_cl.rutas import modelo_publicable, ruta_publicable
from cadencia_cl.slopbench import analizar_texto, detectar_unicode_invisible, evaluar_corpus, plegar

RAIZ = Path(__file__).resolve().parents[1]


def leer_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def inyectar_skill(messages: list[dict[str, str]], skill_texto: str | None) -> list[dict[str, str]]:
    if not skill_texto:
        return [dict(m) for m in messages]
    out = [dict(m) for m in messages]
    if out and out[0]["role"] == "system":
        out[0]["content"] = f"{out[0]['content']}\n\n---\nGuía editorial obligatoria:\n{skill_texto.strip()}"
    else:
        out.insert(0, {"role": "system", "content": skill_texto.strip()})
    return out


def generar_mlx(
    modelo_path: str,
    adaptador_path: str | None,
    lotes_mensajes: list[list[dict[str, str]]],
    *,
    temperature: float,
    min_p: float,
    repetition_penalty: float,
    max_tokens: int,
    batch_size: int,
) -> list[str]:
    model, tok = load(modelo_path, adapter_path=adaptador_path)
    sampler = make_sampler(temp=temperature, top_p=1.0, min_p=min_p)
    logits_processors = make_logits_processors(repetition_penalty=repetition_penalty) if repetition_penalty != 1.0 else None

    salidas: list[str] = []
    for start in range(0, len(lotes_mensajes), batch_size):
        sub = lotes_mensajes[start : start + batch_size]
        prompts_ids = [
            tok.apply_chat_template(
                m,
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            for m in sub
        ]
        res = batch_generate(
            model,
            tok,
            prompts_ids,
            max_tokens=max_tokens,
            sampler=sampler,
            logits_processors=logits_processors,
            completion_batch_size=batch_size,
            prefill_batch_size=min(16, batch_size),
            verbose=False,
        )
        salidas.extend(res.texts)
    return salidas


async def _generar_omlx(
    base_url: str,
    api_key: str,
    modelo: str,
    lotes_mensajes: list[list[dict[str, str]]],
    *,
    temperature: float,
    min_p: float,
    top_p: float,
    repetition_penalty: float,
    max_tokens: int,
    concurrencia: int,
) -> list[str]:
    sem = asyncio.Semaphore(concurrencia)
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    async with httpx.AsyncClient(timeout=180.0) as client:
        async def _uno(msgs: list[dict[str, str]]) -> str:
            payload: dict[str, Any] = {
                "model": modelo,
                "messages": msgs,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "min_p": min_p,
                "repetition_penalty": repetition_penalty,
                "chat_template_kwargs": {"enable_thinking": False},
            }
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

        return list(await asyncio.gather(*(_uno(m) for m in lotes_mensajes)))


def detectar_bucle(texto: str) -> bool:
    import re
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


def verificar_restricciones_ood(texto: str, restricciones: dict[str, Any], prompt_user: str = "") -> dict[str, Any]:
    res: dict[str, Any] = {
        "ok_formato": True,
        "ok_palabras": True,
        "ok_min_palabras": True,
        "preservacion_hechos": None,
        "bucle_6gram3": detectar_bucle(texto),
        "cifras_inventadas": 0,
        "detalles": [],
    }
    palabras = contar_palabras(texto)

    if restricciones.get("formato_json"):
        limpio = texto.strip()
        if limpio.startswith("```"):
            res["ok_formato"] = False
            res["detalles"].append("envuelto_en_markdown")
        try:
            obj = json.loads(limpio)
            if not isinstance(obj, dict):
                res["ok_formato"] = False
                res["detalles"].append("json_no_dict")
            claves = restricciones.get("claves_json") or restricciones.get("claves")
            if isinstance(obj, dict) and claves:
                faltan = [c for c in claves if c not in obj]
                if faltan:
                    res["ok_formato"] = False
                    res["detalles"].append(f"faltan_claves:{faltan}")
        except json.JSONDecodeError:
            res["ok_formato"] = False
            res["detalles"].append("json_invalido")

    max_p = restricciones.get("max_palabras")
    if max_p and palabras > int(max_p):
        res["ok_palabras"] = False
        res["detalles"].append(f"excede_palabras:{palabras}>{max_p}")

    min_p = restricciones.get("min_palabras")
    if min_p and palabras < int(min_p):
        res["ok_min_palabras"] = False
        res["detalles"].append(f"bajo_min_palabras:{palabras}<{min_p}")

    hechos = restricciones.get("hechos_obligatorios") or []
    if hechos:
        t_pleg = plegar(texto)
        presentes = sum(1 for h in hechos if plegar(str(h)) in t_pleg)
        res["preservacion_hechos"] = round(presentes / len(hechos), 4)
        if prompt_user:
            res["cifras_inventadas"] = len(verificar_preservacion(prompt_user, texto)["cifras_nuevas"])

    return res


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nombre", required=True, help="Etiqueta del modelo evaluado (ej. base, sft, dpo, skill-qwen4-35b)")
    parser.add_argument("--backend", choices=("mlx", "omlx"), default="mlx")
    parser.add_argument("--modelo", required=True, help="Ruta MLX local o ID de modelo en oMLX")
    parser.add_argument("--adaptador", default=None, help="Adaptador LoRA opcional para backend mlx")
    parser.add_argument("--skill-md", type=Path, default=None, help="Archivo SKILL.md opcional inyectado en el system prompt")
    parser.add_argument("--omlx-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--omlx-key", default="0204")
    parser.add_argument("--ood-prompts", type=Path, default=Path("datos/eval/ood_prompts.jsonl"))
    parser.add_argument("--test-sft", type=Path, default=Path("datos/eval/test_sft.jsonl"))
    parser.add_argument("--limite-test", type=int, default=120, help="Cantidad de filas held-out de test_sft a evaluar")
    parser.add_argument("--temperature", type=float, default=0.9)
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--min-p", type=float, default=0.05)
    parser.add_argument("--repetition-penalty", type=float, default=1.02)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--salida-dir", type=Path, default=Path("datos/eval/generaciones"))
    args = parser.parse_args()

    t0 = time.time()
    skill_texto = args.skill_md.read_text(encoding="utf-8") if args.skill_md else None

    ood_rows = leer_jsonl(args.ood_prompts)
    test_rows = leer_jsonl(args.test_sft)[: args.limite_test] if args.test_sft.exists() else []

    ood_msgs = [
        inyectar_skill(
            [{"role": "system", "content": r["system"]}, {"role": "user", "content": r["user"]}],
            skill_texto,
        )
        for r in ood_rows
    ]
    test_msgs = [inyectar_skill(r["messages"][:-1], skill_texto) for r in test_rows]
    todos_msgs = ood_msgs + test_msgs

    print(f"[eval:{args.nombre}] Generando {len(ood_msgs)} OOD + {len(test_msgs)} test held-out...", flush=True)
    if args.backend == "mlx":
        salidas = generar_mlx(
            args.modelo,
            args.adaptador,
            todos_msgs,
            temperature=args.temperature,
            min_p=args.min_p,
            repetition_penalty=args.repetition_penalty,
            max_tokens=args.max_tokens,
            batch_size=args.batch_size,
        )
    else:
        salidas = asyncio.run(
            _generar_omlx(
                args.omlx_url,
                args.omlx_key,
                args.modelo,
                todos_msgs,
                temperature=args.temperature,
                min_p=args.min_p,
                top_p=args.top_p,
                repetition_penalty=args.repetition_penalty,
                max_tokens=args.max_tokens,
                concurrencia=2,
            )
        )

    ood_outs = salidas[: len(ood_msgs)]
    test_outs = salidas[len(ood_msgs) :]

    # Analizar OOD
    ood_registros = []
    ood_prosa = []
    ood_formato_total = 0
    ood_formato_ok = 0
    ood_hechos_scores: list[float] = []
    ood_cifras_inv: list[int] = []
    ood_bucles = 0
    ood_min_ok = 0
    ood_min_total = 0
    ood_unicode_bad = 0

    for row, out in zip(ood_rows, ood_outs, strict=True):
        restr = row.get("restricciones") or {}
        ver = verificar_restricciones_ood(out, restr, prompt_user=row.get("user", ""))
        invis = detectar_unicode_invisible(out)["total"]
        if invis > 0:
            ood_unicode_bad += 1
        if restr.get("formato_json") or restr.get("max_palabras"):
            ood_formato_total += 1
            if ver["ok_formato"] and ver["ok_palabras"]:
                ood_formato_ok += 1
        if restr.get("min_palabras"):
            ood_min_total += 1
            if ver["ok_min_palabras"]:
                ood_min_ok += 1
        if ver["preservacion_hechos"] is not None:
            ood_hechos_scores.append(ver["preservacion_hechos"])
            ood_cifras_inv.append(ver["cifras_inventadas"])
        if not restr.get("formato_json"):
            ood_prosa.append(out)
            if ver["bucle_6gram3"]:
                ood_bucles += 1
        ood_registros.append(
            {
                "id": row["id"],
                "categoria": row["categoria"],
                "system": row["system"],
                "user": row["user"],
                "output": out,
                "slop": analizar_texto(out)["slop_index"] if not restr.get("formato_json") else None,
                "unicode_invisible": invis,
                "restricciones_check": ver,
            }
        )

    # Analizar test held-out (reescritura, desde_brief, anclas_formato)
    test_registros = []
    test_prosa = []
    test_reesc_preserv: list[float] = []
    test_ancla_total = 0
    test_ancla_ok = 0
    test_unicode_bad = 0

    for row, out in zip(test_rows, test_outs, strict=True):
        tarea = row.get("tarea", "")
        invis = detectar_unicode_invisible(out)["total"]
        if invis > 0:
            test_unicode_bad += 1
        preserv = None
        ancla_ok = None
        if tarea in ("reescritura", "desde_brief"):
            test_prosa.append(out)
            if tarea == "reescritura" and row.get("borrador"):
                preserv = verificar_preservacion(row["borrador"], out, umbral=0.90)["proporcion"]
                test_reesc_preserv.append(preserv)
        elif tarea == "anclas_formato":
            test_ancla_total += 1
            v = row.get("verificacion") or {}
            ok = True
            if v.get("formato_json"):
                try:
                    d = json.loads(out.strip())
                    ok = isinstance(d, dict) and all(k in d for k in v.get("claves", []))
                except Exception:
                    ok = False
            if v.get("max_palabras") and contar_palabras(out) > int(v["max_palabras"]):
                ok = False
            ancla_ok = ok
            if ok:
                test_ancla_ok += 1

        test_registros.append(
            {
                "id": row.get("id", ""),
                "tarea": tarea,
                "messages_prompt": row["messages"][:-1],
                "humano_ref": row["messages"][-1]["content"],
                "output": out,
                "slop": analizar_texto(out)["slop_index"] if tarea != "anclas_formato" else None,
                "unicode_invisible": invis,
                "preservacion": preserv,
                "ancla_ok": ancla_ok,
            }
        )

    slop_ood = evaluar_corpus(ood_prosa) if ood_prosa else {}
    slop_test = evaluar_corpus(test_prosa) if test_prosa else {}

    resumen = {
        "nombre": args.nombre,
        "modelo": modelo_publicable(args.modelo, RAIZ),
        "adaptador": ruta_publicable(Path(args.adaptador), RAIZ) if args.adaptador else None,
        "skill_md": ruta_publicable(args.skill_md, RAIZ) if args.skill_md else None,
        "temperature": args.temperature,
        "segundos": round(time.time() - t0, 1),
        "ood": {
            "n_total": len(ood_rows),
            "n_prosa": len(ood_prosa),
            "slop_media": slop_ood.get("slop_index", {}).get("media"),
            "slop_mediana": slop_ood.get("slop_index", {}).get("mediana"),
            "ia_ismos_1k": slop_ood.get("ia_ismos_por_1000_palabras"),
            "burstiness_cv": slop_ood.get("ritmo_media", {}).get("burstiness_cv"),
            "mtld": slop_ood.get("ritmo_media", {}).get("mtld"),
            "bucles_6gram3": f"{ood_bucles}/{len(ood_prosa)}",
            "min_palabras_ok": f"{ood_min_ok}/{ood_min_total}",
            "cifras_inventadas_media": round(sum(ood_cifras_inv) / max(len(ood_cifras_inv), 1), 3),
            "unicode_afectados": ood_unicode_bad,
            "formato_ok": f"{ood_formato_ok}/{ood_formato_total}",
            "formato_tasa": round(ood_formato_ok / max(ood_formato_total, 1), 4),
            "hechos_obligatorios_media": round(sum(ood_hechos_scores) / max(len(ood_hechos_scores), 1), 4),
        },
        "test_heldout": {
            "n_total": len(test_rows),
            "n_prosa": len(test_prosa),
            "slop_media": slop_test.get("slop_index", {}).get("media"),
            "slop_mediana": slop_test.get("slop_index", {}).get("mediana"),
            "ia_ismos_1k": slop_test.get("ia_ismos_por_1000_palabras"),
            "burstiness_cv": slop_test.get("ritmo_media", {}).get("burstiness_cv"),
            "unicode_afectados": test_unicode_bad,
            "preservacion_reescritura_media": (
                round(sum(test_reesc_preserv) / len(test_reesc_preserv), 4) if test_reesc_preserv else None
            ),
            "anclas_ok": f"{test_ancla_ok}/{test_ancla_total}",
            "anclas_tasa": round(test_ancla_ok / max(test_ancla_total, 1), 4) if test_ancla_total else None,
        },
    }

    out_sub = args.salida_dir / args.nombre
    out_sub.mkdir(parents=True, exist_ok=True)
    (out_sub / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out_sub / "ood_outputs.jsonl").open("w", encoding="utf-8") as fh:
        for r in ood_registros:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (out_sub / "test_outputs.jsonl").open("w", encoding="utf-8") as fh:
        for r in test_registros:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\n=== RESUMEN {args.nombre} ===", flush=True)
    print(json.dumps(resumen, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
