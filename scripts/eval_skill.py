"""Evalúa una versión de la Skill sobre un modelo oMLX: genera, revisa y (opcional) autocorrige.

Simula lo que haría cualquier agente que trae la Skill: escribe el borrador, corre
``revisar.py`` y, si no aprueba, reescribe con el informe del revisor a la vista.

Uso::

    uv run python scripts/eval_skill.py --skill skills/escritura-chilena-humana/SKILL.md \
        --modelo Qwen4-35B-A3B-oQ6e-mtp --etiqueta qwen4-v2 --rondas 2

    # Solo puntuar salidas ya generadas por otro agente (JSONL con id + output):
    uv run python scripts/eval_skill.py --puntuar datos/eval/skill/neon4-v2/salidas.jsonl --etiqueta neon4-v2
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import httpx

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from cadencia_cl.slopbench import analizar_texto, plegar  # noqa: E402

PROMPTS_DEFECTO = ["datos/eval/ood_prompts.jsonl", "datos/eval/chat_prompts.jsonl"]


def cargar_revisor(ruta: Path):
    spec = importlib.util.spec_from_file_location("revisar_eval", ruta)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def leer_prompts(rutas: list[str]) -> list[dict[str, Any]]:
    filas = []
    for r in rutas:
        filas += [json.loads(x) for x in (RAIZ / r).open(encoding="utf-8") if x.strip()]
    return filas


LARGO_SKILL = False


def genero_de(p: dict[str, Any]) -> str:
    cat = p.get("categoria", "")
    if cat == "formato":
        return "auto"
    validos = ("noticia", "columna", "editorial", "reportaje", "correo", "chat", "reescritura", "linkedin", "minuta", "comunicado")
    return cat if cat in validos else "auto"


def rango_skill(p: dict[str, Any]) -> tuple[int | None, int | None]:
    """Rango de largo como lo pasaría un agente siguiendo la Skill: «unas N» = ±10 %, «N a M» = [N, M].

    Se intersecta con las restricciones del prompt. Solo se usa para el informe de autocorrección;
    la puntuación sigue usando las restricciones originales para que las corridas sean comparables."""
    res = p.get("restricciones", {})
    lo, hi = res.get("min_palabras"), res.get("max_palabras")
    u = p.get("user", "")
    m = re.search(r"(?:entre\s+)?(\d+)\s*(?:a|y|-)\s*(\d+)\s+palabras", u)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
    else:
        m = re.search(r"(\d+)\s+palabras", u)
        if not m:
            return lo, hi
        n = int(m.group(1))
        a, b = round(n * 0.9), round(n * 1.1)
    return (max(a, lo or 0) or None), (min(b, hi) if hi else b)


def revisar_salida(rv, p: dict[str, Any], texto: str) -> dict[str, Any]:
    res = p.get("restricciones", {})
    es_json = bool(res.get("formato_json"))
    perm_md = bool(res.get("permitir_markdown", False))
    r = rv.revisar(texto, genero=genero_de(p), min_palabras=res.get("min_palabras"), max_palabras=res.get("max_palabras"),
                   pauta=p["user"], permitir_markdown=perm_md, formato="json" if es_json else None)
    hechos = res.get("hechos_obligatorios") or []
    t = plegar(texto)
    cobertura = sum(1 for h in hechos if plegar(str(h)) in t) / len(hechos) if hechos else None
    slop = analizar_texto(texto, permitir_markdown=perm_md)["slop_index"] if not es_json else None
    return {"nota": r["nota"], "veredicto": r["veredicto"], "prob_humano": r["prob_humano"],
            "bloqueantes": [b["tipo"] for b in r["bloqueantes"]],
            "problemas": [x["tipo"] for x in r["problemas"]], "palabras": r["palabras"],
            "hechos": cobertura, "slop": slop, "fidelidad": sum(1 for x in r["problemas"] if x["tipo"].endswith("no_en_pauta"))}


def informe_texto(rv, p: dict[str, Any], texto: str) -> str:
    """Informe legible del revisor (lo que vería un agente al correr el script)."""
    import contextlib
    import io

    res = p.get("restricciones", {})
    lo, hi = rango_skill(p) if LARGO_SKILL else (res.get("min_palabras"), res.get("max_palabras"))
    r = rv.revisar(texto, genero=genero_de(p), min_palabras=lo, max_palabras=hi,
                   pauta=p["user"], permitir_markdown=bool(res.get("permitir_markdown", False)),
                   formato="json" if res.get("formato_json") else None)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rv._imprimir(r)
    return buf.getvalue(), r


async def llamar(client, url, key, modelo, msgs, max_tokens, temperature):
    payload = {"model": modelo, "messages": msgs, "max_tokens": max_tokens, "temperature": temperature, "top_p": 0.95,
               "chat_template_kwargs": {"enable_thinking": False}}
    for intento in range(3):
        try:
            r = await client.post(f"{url}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=payload)
            if r.status_code == 200:
                c = r.json()["choices"][0]["message"].get("content") or ""
                if c.strip():
                    return c.strip()
        except Exception as e:  # noqa: BLE001
            print("error", type(e).__name__, flush=True)
        await asyncio.sleep(2 * (intento + 1))
    return ""


async def generar(args, prompts, rv, skill_txt):
    sem = asyncio.Semaphore(args.concurrencia)
    salidas: dict[str, dict[str, Any]] = {}
    async with httpx.AsyncClient(timeout=900.0) as client:

        async def uno(p):
            sistema = p.get("system", "")
            if skill_txt:
                sistema = f"{skill_txt}\n\n---\n\n{sistema}"
            msgs = [{"role": "system", "content": sistema}, {"role": "user", "content": p["user"]}]
            async with sem:
                texto = await llamar(client, args.url, args.key, args.modelo, msgs, args.max_tokens, args.temperature)
                rondas = [texto]
                mejor, mejor_nota = texto, None
                for _ in range(args.rondas):
                    inf, r = informe_texto(rv, p, texto)
                    # Regla de la Skill v2: si una ronda baja la nota, se vuelve a la mejor versión.
                    if mejor_nota is not None and r["nota"] < mejor_nota:
                        texto = mejor
                        inf, r = informe_texto(rv, p, texto)
                    mejor, mejor_nota = texto, r["nota"]
                    if r["veredicto"] == "APROBADO" and not r["problemas"]:
                        break
                    if r["veredicto"] == "APROBADO" and args.solo_reprobados:
                        break
                    msgs2 = msgs + [
                        {"role": "assistant", "content": texto},
                        {"role": "user", "content": (
                            "Pasé tu borrador por el revisor determinista de la Skill (scripts/revisar.py). Este es su informe:\n\n"
                            f"{inf}\n"
                            "Corrige el borrador siguiendo el informe y la Skill. Mantén todos los hechos de la pauta, no inventes "
                            "datos y respeta el largo y el formato pedidos (corregir es reemplazar frases, no acortar). Entrega solo el texto final, sin comentarios.")},
                    ]
                    nuevo = await llamar(client, args.url, args.key, args.modelo, msgs2, args.max_tokens, args.temperature)
                    if not nuevo:
                        break
                    texto = nuevo
                    rondas.append(texto)
                if args.rondas and mejor_nota is not None and informe_texto(rv, p, texto)[1]["nota"] < mejor_nota:
                    texto = mejor
            salidas[p["id"]] = {"id": p["id"], "output": texto, "rondas": rondas}
            print(f"  {p['id']} ({len(rondas)} rondas)", flush=True)

        await asyncio.gather(*(uno(p) for p in prompts))
    return salidas


def resumir(filas: list[dict[str, Any]]) -> dict[str, Any]:
    def media(k, sub=None):
        vals = [f[k] for f in filas if f.get(k) is not None]
        return round(statistics.fmean(vals), 3) if vals else None

    prosa = [f for f in filas if f.get("slop") is not None]
    return {
        "n": len(filas),
        "nota_media": media("nota"),
        "aprobados_pct": round(100 * sum(f["veredicto"] == "APROBADO" for f in filas) / max(len(filas), 1), 1),
        "prob_humano": media("prob_humano"),
        "con_bloqueantes_pct": round(100 * sum(bool(f["bloqueantes"]) for f in filas) / max(len(filas), 1), 1),
        "hechos_cobertura": media("hechos"),
        "fidelidad_alertas": sum(f["fidelidad"] for f in filas),
        "slop_medio": round(statistics.fmean(f["slop"] for f in prosa), 2) if prosa else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default=None)
    ap.add_argument("--revisor", default="skills/escritura-chilena-humana/scripts/revisar.py")
    ap.add_argument("--modelo")
    ap.add_argument("--etiqueta", required=True)
    ap.add_argument("--prompts", nargs="*", default=PROMPTS_DEFECTO)
    ap.add_argument("--largo-skill", action="store_true",
                    help="en la autocorrección usar «unas N» = ±10 %% (como un agente que sigue la Skill) en vez del rango "
                         "de restricciones del prompt. Con Gemma-26B aumentó la invención en noticias (ver docs/skill-v2-resultados.md)")
    ap.add_argument("--rondas", type=int, default=0, help="rondas de autocorrección con el informe del revisor")
    ap.add_argument("--solo-reprobados", action="store_true", default=True)
    ap.add_argument("--puntuar", default=None, help="JSONL ya generado (id, output) para solo puntuar")
    ap.add_argument("--max-tokens", type=int, default=2400)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--concurrencia", type=int, default=8)
    ap.add_argument("--url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--key", default="0204")
    args = ap.parse_args()
    global LARGO_SKILL
    LARGO_SKILL = args.largo_skill

    rv = cargar_revisor(RAIZ / args.revisor)
    prompts = leer_prompts(args.prompts)
    por_id = {p["id"]: p for p in prompts}
    dir_salida = RAIZ / "datos/eval/skill" / args.etiqueta
    dir_salida.mkdir(parents=True, exist_ok=True)

    if args.puntuar:
        salidas = {}
        for x in open(args.puntuar, encoding="utf-8"):
            if x.strip():
                d = json.loads(x)
                salidas[d["id"]] = {"id": d["id"], "output": d.get("output") or d.get("texto") or "", "rondas": d.get("rondas") if isinstance(d.get("rondas"), list) else []}
    else:
        skill_txt = (RAIZ / args.skill).read_text(encoding="utf-8") if args.skill else None
        t0 = time.time()
        salidas = asyncio.run(generar(args, prompts, rv, skill_txt))
        print(f"generación lista en {time.time() - t0:.0f}s")
        with (dir_salida / "salidas.jsonl").open("w", encoding="utf-8") as f:
            for pid in sorted(salidas):
                f.write(json.dumps(salidas[pid], ensure_ascii=False) + "\n")

    filas, filas_r0 = [], []
    for pid, s in sorted(salidas.items()):
        if pid not in por_id:
            continue
        p = por_id[pid]
        fila = {"id": pid, "categoria": p.get("categoria"), **revisar_salida(rv, p, s["output"])}
        filas.append(fila)
        if s.get("rondas"):
            filas_r0.append({"id": pid, "categoria": p.get("categoria"), **revisar_salida(rv, p, s["rondas"][0])})
    resumen = {"etiqueta": args.etiqueta, "skill": args.skill, "modelo": args.modelo, "rondas": args.rondas,
               "final": resumir(filas)}
    if filas_r0 and args.rondas:
        resumen["borrador"] = resumir(filas_r0)
    cats = sorted({f["categoria"] for f in filas})
    resumen["por_categoria"] = {c: resumir([f for f in filas if f["categoria"] == c]) for c in cats}
    (dir_salida / "resultado.json").write_text(json.dumps({"resumen": resumen, "filas": filas}, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
