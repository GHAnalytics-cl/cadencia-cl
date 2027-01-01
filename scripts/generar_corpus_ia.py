"""Genera textos IA sobre los mismos briefs que tienen un artículo humano chileno.

Sirve para calibrar el revisor determinista de la Skill (``revisar.py``): cada brief
de ``datos/sft/valid.jsonl`` (tarea ``desde_brief``) viene de un artículo real
publicado antes de 2022, así que el par (humano, IA) comparte tema, género y largo.

Uso::

    uv run python scripts/generar_corpus_ia.py --modelo Qwen4-35B-A3B-oQ6e-mtp \
        --n 120 --salida datos/calibracion/ia/qwen4-35b.jsonl [--skill-md SKILL.md]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import random
import time
from pathlib import Path
from typing import Any

import httpx

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from cadencia_cl.rutas import modelo_publicable  # noqa: E402


def cargar_briefs(ruta: Path, n: int, semilla: int) -> list[dict[str, Any]]:
    filas = [json.loads(linea) for linea in ruta.open(encoding="utf-8")]
    filas = [f for f in filas if f.get("tarea") == "desde_brief"]
    random.Random(semilla).shuffle(filas)
    return filas[:n]


async def generar(args: argparse.Namespace) -> None:
    etiqueta = modelo_publicable(args.etiqueta or args.modelo, RAIZ)
    briefs = cargar_briefs(Path(args.briefs), args.n, args.semilla)
    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    hechos: set[str] = set()
    if salida.exists():
        hechos = {json.loads(linea)["id"] for linea in salida.open(encoding="utf-8")}
    skill = Path(args.skill_md).read_text(encoding="utf-8") if args.skill_md else None
    pendientes = [b for b in briefs if b["id"] not in hechos]
    print(f"{etiqueta}: {len(pendientes)} pendientes de {len(briefs)}", flush=True)
    sem = asyncio.Semaphore(args.concurrencia)
    lock = asyncio.Lock()
    t0 = time.time()
    listos = 0

    async with httpx.AsyncClient(timeout=600.0) as client:

        async def uno(b: dict[str, Any]) -> None:
            nonlocal listos
            msgs = [m for m in b["messages"] if m["role"] != "assistant"]
            if skill:
                sistema = msgs[0]["content"] if msgs[0]["role"] == "system" else ""
                cuerpo = f"{skill}\n\n---\n\n{sistema}".strip()
                msgs = [{"role": "system", "content": cuerpo}] + [m for m in msgs if m["role"] != "system"]
            payload: dict[str, Any] = {
                "model": args.modelo,
                "messages": msgs,
                "max_tokens": args.max_tokens,
                "temperature": args.temperature,
                "top_p": 0.95,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            async with sem:
                texto = ""
                for intento in range(3):
                    try:
                        r = await client.post(
                            f"{args.url}/chat/completions",
                            headers={"Authorization": f"Bearer {args.key}"},
                            json=payload,
                        )
                        if r.status_code == 200:
                            msg = r.json()["choices"][0]["message"]
                            texto = str(msg.get("content") or "").strip()
                            if texto:
                                break
                    except Exception as e:  # noqa: BLE001
                        print("error", type(e).__name__, flush=True)
                    await asyncio.sleep(2 * (intento + 1))
            if not texto:
                return
            humano = next(m["content"] for m in b["messages"] if m["role"] == "assistant")
            async with lock:
                with salida.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({
                        "id": b["id"], "modelo": etiqueta, "skill": bool(skill),
                        "texto": texto, "humano": humano, "meta": b.get("meta", {}),
                    }, ensure_ascii=False) + "\n")
                listos += 1
                if listos % 10 == 0:
                    print(f"  {listos}/{len(pendientes)} ({time.time() - t0:.0f}s)", flush=True)

        await asyncio.gather(*(uno(b) for b in pendientes))
    print(f"{etiqueta}: listo en {time.time() - t0:.0f}s", flush=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--modelo", required=True)
    p.add_argument("--etiqueta", default=None)
    p.add_argument("--briefs", default="datos/sft/valid.jsonl")
    p.add_argument("--n", type=int, default=120)
    p.add_argument("--semilla", type=int, default=7)
    p.add_argument("--salida", required=True)
    p.add_argument("--skill-md", default=None)
    p.add_argument("--max-tokens", type=int, default=2400)
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--concurrencia", type=int, default=8)
    p.add_argument("--url", default="http://127.0.0.1:8000/v1")
    p.add_argument("--key", default="0204")
    asyncio.run(generar(p.parse_args()))


if __name__ == "__main__":
    main()
