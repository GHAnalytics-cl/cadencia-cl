"""Evalúa una versión de la Skill sobre un modelo oMLX: genera, revisa y (opcional) autocorrige.

Simula lo que haría cualquier agente que trae la Skill: escribe el borrador, corre
``revisar.py`` y, si no aprueba, reescribe con el informe del revisor a la vista.
Soporta modo ``monolitico`` (un único archivo ``--skill``) y modo ``segmentado``
(``SKILL.md`` + ``references/<escenario>.md``), registrando ``prompt_skill_chars`` por
caso para medir el ahorro real de contexto.

En ``reportaje_datos`` las rondas conservan el JSON original del modelo. La fila
final guarda el cuerpo en ``output`` y las otras cuatro capas al mismo nivel.
El rango de palabras y SlopBench se aplican al cuerpo. Las respuestas de
comprensión del juez quedan fuera del encargo del escritor.

Uso::

    python scripts/eval_skill.py --modo-skill segmentado --skill-dir skills/escritura-chilena-humana \
        --modelo gemma-4-26B-A4B-it-oQ6e-mtp --etiqueta gemma4-v6 --prompts datos/eval/skill/bench_v6_72.jsonl --rondas 2

    python scripts/eval_skill.py --modo-skill monolitico --skill skills/escritura-chilena-humana/SKILL.md \
        --modelo Qwen4-35B-A3B-oQ6e-mtp --etiqueta qwen4-v5 --rondas 2

    # Solo puntuar salidas ya generadas por otro agente (JSONL con id + output):
    python scripts/eval_skill.py --puntuar datos/eval/skill/neon4-v6/salidas.jsonl \
        --prompts datos/eval/skill/bench_v6_72.jsonl --etiqueta neon4-v6
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import inspect
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))
from bench_v7 import CAPAS, hechos_faltantes, rango_literal, rango_resumen  # noqa: E402
from cadencia_cl.rutas import modelo_publicable, ruta_publicable  # noqa: E402
from cadencia_cl.slopbench import analizar_texto, plegar  # noqa: E402

PROMPTS_DEFECTO = ["datos/eval/ood_prompts.jsonl", "datos/eval/chat_prompts.jsonl"]
SKILL_DIR_DEFECTO = "skills/escritura-chilena-humana"
API_BASE_DEFECTO = "http://127.0.0.1:8000/v1"

GENEROS_VALIDOS = (
    "noticia",
    "columna",
    "editorial",
    "reportaje",
    "reportaje_datos",
    "correo",
    "chat",
    "reescritura",
    "linkedin",
    "minuta",
    "comunicado",
    "x",
    "paper",
    "guion",
)

MAPA_REFERENCIA = {
    "x": "x.md",
    "paper": "paper.md",
    "guion": "guion.md",
    "linkedin": "linkedin.md",
    "reportaje": "reportaje.md",
    "reportaje_datos": "reportaje_datos.md",
    "columna": "opinion.md",
    "editorial": "opinion.md",
    "noticia": "noticia.md",
    "correo": "ejecutivo.md",
    "minuta": "ejecutivo.md",
    "comunicado": "ejecutivo.md",
    "chat": "conversacion.md",
    "reescritura": "conversacion.md",
}

_TIPOS_FIDELIDAD = {
    "hecho_omitido",
    "invencion_sin_cifras",
    "distorsion_hecho",
    "cita_inventada",
    "doi_inventado",
}


CONTRATO_DATOS = (
    "Entrega solo un objeto JSON válido, sin cercos ni comentarios, con exactamente cinco claves "
    "de texto no vacío: titulo, bajada, cuerpo, grafico y resumen. El largo en palabras se aplica "
    "solo al cuerpo. Usa grafico para el pie textual. En resumen usa una sola cadena con saltos "
    "de línea escapados para separar los puntos."
)


def _sin_duplicados(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("Clave JSON repetida")
    return objeto


def separar_salida(p: dict[str, Any], texto: str) -> dict[str, str]:
    """Desdobla las capas sin convertir JSON defectuoso en prosa válida."""
    if genero_de(p) != "reportaje_datos":
        return {"output": texto}
    try:
        obj = json.loads(texto, object_pairs_hook=_sin_duplicados)
    except (TypeError, ValueError):
        obj = None
    if (not isinstance(obj, dict) or set(obj) != {"cuerpo", *CAPAS}
            or any(not isinstance(v, str) or not v.strip() for v in obj.values())):
        return {"output": "", **dict.fromkeys(CAPAS, ""), "error_formato": "json_capas_invalido"}
    return {"output": obj["cuerpo"], **{k: obj[k] for k in CAPAS}}


def _texto_fila(p, fila):
    """Reconstruye la entrada para --puntuar y para la ronda final."""
    texto = fila.get("output") or fila.get("texto") or ""
    if genero_de(p) == "reportaje_datos" and any(k in fila for k in CAPAS):
        return json.dumps({"cuerpo": texto, **{k: fila.get(k) for k in CAPAS}}, ensure_ascii=False)
    return texto


def cargar_revisor(ruta: Path):
    spec = importlib.util.spec_from_file_location("revisar_eval", ruta)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _resolver_ruta(ruta: str | Path) -> Path:
    p = Path(ruta)
    return p if p.is_absolute() else (RAIZ / p)


def leer_prompts(rutas: list[str]) -> list[dict[str, Any]]:
    filas = []
    for r in rutas:
        ruta = _resolver_ruta(r)
        filas += [json.loads(x) for x in ruta.open(encoding="utf-8") if x.strip()]
    return filas


LARGO_SKILL = False


def genero_de(p: dict[str, Any]) -> str:
    cat = p.get("categoria", "")
    if cat == "formato":
        return "auto"
    return cat if cat in GENEROS_VALIDOS else "auto"


def referencia_de(p: dict[str, Any]) -> str | None:
    if genero_de(p) == "guion" and not p.get("ficcion") and p.get("subtipo") != "sin_caso":
        return "guion_real.md"
    return MAPA_REFERENCIA.get(genero_de(p))


def cargar_skill_para_prompt(
    modo_skill: str,
    skill_path: str | None,
    skill_dir: str | Path,
    p: dict[str, Any],
) -> tuple[str | None, str | None]:
    """Devuelve ``(texto_skill, ruta_referencia_relativa)`` para un prompt concreto."""
    if modo_skill == "monolitico":
        if not skill_path:
            return None, None
        txt = _resolver_ruta(skill_path).read_text(encoding="utf-8").strip()
        return txt, None

    # modo_skill == "segmentado"
    base_dir = _resolver_ruta(skill_dir)
    nucleo_path = _resolver_ruta(skill_path) if skill_path else (base_dir / "SKILL.md")
    if not nucleo_path.is_file():
        raise FileNotFoundError(f"No existe el núcleo de Skill: {nucleo_path}")
    nucleo = nucleo_path.read_text(encoding="utf-8").strip()
    ref_nombre = referencia_de(p)
    if ref_nombre:
        ref_path = base_dir / "references" / ref_nombre
        if ref_path.is_file():
            ref_txt = ref_path.read_text(encoding="utf-8").strip()
            return f"{nucleo}\n\n---\n\n{ref_txt}", f"references/{ref_nombre}"
    return nucleo, None


def resolver_api_key(api_base: str, api_key_arg: str | None = None) -> str:
    """Resuelve la API key sin imprimirla nunca.

    Orden de prioridad:
    1. Argumento explícito ``--api-key`` / ``--key``.
    2. Variable de entorno ``OMLX_API_KEY``.
    3. Lectura automática de ``~/.omlx/settings.json`` solo si ``api_base`` apunta
       al servidor local oMLX (``127.0.0.1:8000`` o ``localhost:8000``).
    """
    if api_key_arg:
        return api_key_arg
    env_key = os.getenv("OMLX_API_KEY")
    if env_key:
        return env_key
    parsed = urlsplit(api_base.strip())
    if parsed.hostname in ("127.0.0.1", "localhost") and parsed.port == 8000:
        settings = Path.home() / ".omlx" / "settings.json"
        if settings.is_file():
            try:
                data = json.loads(settings.read_text(encoding="utf-8"))
                key = data.get("auth", {}).get("api_key")
                if isinstance(key, str) and key.strip():
                    return key.strip()
            except (OSError, ValueError, AttributeError):
                return ""
    return ""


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


def _llamar_revisar(
    rv: Any,
    texto: str,
    p: dict[str, Any],
    *,
    min_palabras: int | None,
    max_palabras: int | None,
) -> dict[str, Any]:
    res = p.get("restricciones", {})
    es_json = bool(res.get("formato_json")) and genero_de(p) != "reportaje_datos"
    perm_md = bool(res.get("permitir_markdown", p.get("permitir_markdown", False)))
    gen = genero_de(p)
    kwargs: dict[str, Any] = {
        "genero": gen,
        "min_palabras": min_palabras,
        "max_palabras": max_palabras,
        "pauta": p["user"],
        "permitir_markdown": perm_md,
        "formato": "json" if es_json else None,
    }
    if gen == "guion":
        kwargs["segundos"] = res.get("segundos")
        if p.get("ficcion"):  # no hay hechos que contrastar
            kwargs["pauta"] = None
    max_chars = res.get("max_chars_por_post", p.get("max_chars_por_post"))
    params = inspect.signature(rv.revisar).parameters
    if gen == "reportaje_datos":
        salida = separar_salida(p, texto)
        if "error_formato" in salida:
            return {
                "nota": 0, "veredicto": "CORREGIR", "prob_humano": 0, "palabras": 0,
                "bloqueantes": [{"tipo": salida["error_formato"]}], "problemas": [],
                "error_formato": salida["error_formato"], "estado_fidelidad": "sin_verificar",
            }
        texto = salida["output"]
        kwargs["capas"] = {k: salida[k] for k in CAPAS}
        kwargs["evidencia"] = p.get("evidencia")
        limites = rango_resumen(p)
        if limites and "min_resumen" in params:
            kwargs["min_resumen"], kwargs["max_resumen"] = limites
        kwargs["min_palabras"], kwargs["max_palabras"] = rango_literal(p) or (min_palabras, max_palabras)
    if max_chars is not None:
        if "max_chars_post" in params:
            kwargs["max_chars_post"] = int(max_chars)
        elif "max_chars_por_post" in params:
            kwargs["max_chars_por_post"] = int(max_chars)
    return rv.revisar(texto, **kwargs)


def _contar_alertas_fidelidad(r: dict[str, Any]) -> int:
    if "alertas_fidelidad" in r:
        return len(r["alertas_fidelidad"])
    todos = list(r.get("problemas") or []) + list(r.get("bloqueantes") or [])
    return sum(
        1
        for x in todos
        if x.get("tipo", "").endswith("no_en_pauta") or x.get("tipo") in _TIPOS_FIDELIDAD
    )


def revisar_salida(rv, p: dict[str, Any], texto: str) -> dict[str, Any]:
    res = p.get("restricciones", {})
    es_json = bool(res.get("formato_json")) and genero_de(p) != "reportaje_datos"
    perm_md = bool(res.get("permitir_markdown", p.get("permitir_markdown", False)))
    r = _llamar_revisar(
        rv,
        texto,
        p,
        min_palabras=res.get("min_palabras"),
        max_palabras=res.get("max_palabras"),
    )
    salida = separar_salida(p, texto)
    texto = salida["output"]
    hechos = res.get("hechos_obligatorios") or []
    cobertura = None
    if hechos and genero_de(p) == "reportaje_datos":
        faltan = hechos_faltantes(hechos, texto, {k: salida[k] for k in CAPAS})
        cobertura = 1 - len(faltan) / len(hechos)
    elif hechos:
        t = plegar(texto)
        cobertura = sum(1 for h in hechos if plegar(str(h)) in t) / len(hechos)
    slop = analizar_texto(texto, permitir_markdown=perm_md)["slop_index"] if texto and not es_json else None
    return {
        "nota": r["nota"],
        "veredicto": r["veredicto"],
        "prob_humano": r["prob_humano"],
        "bloqueantes": [b["tipo"] for b in r["bloqueantes"]],
        "problemas": [x["tipo"] for x in r["problemas"]],
        "palabras": r["palabras"],
        "hechos": cobertura,
        "slop": slop,
        "fidelidad": _contar_alertas_fidelidad(r),
        "estado_fidelidad": r.get("estado_fidelidad"),
        "cumple_largo": r.get("cumple_largo"),
        "cumple_largo_resumen": r.get("cumple_largo_resumen"),
        "palabras_capas": r.get("palabras_capas"),
        **({"guion": {k: v for k, v in r["guion"].items() if k != "voz"}} if r.get("guion") else {}),
    }


def informe_texto(rv, p: dict[str, Any], texto: str) -> tuple[str, dict[str, Any]]:
    """Informe legible del revisor (lo que vería un agente al correr el script)."""
    import contextlib
    import io

    res = p.get("restricciones", {})
    lo, hi = rango_skill(p) if LARGO_SKILL else (res.get("min_palabras"), res.get("max_palabras"))
    r = _llamar_revisar(rv, texto, p, min_palabras=lo, max_palabras=hi)
    if r.get("error_formato"):
        return "Formato inválido. " + CONTRATO_DATOS, r
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rv._imprimir(r)
    return buf.getvalue(), r


def _prioridad(r):
    """Una mejora de estilo no compensa un aumento de alertas de fidelidad."""
    return (
        not r.get("error_formato") and r.get("palabras", 1) > 0,
        -_contar_alertas_fidelidad(r),
        -len(r["bloqueantes"]),
        r.get("cumple_largo") is not False,
        r["nota"],
    )


async def llamar(client, api_base, key, modelo, msgs, max_tokens, temperature):
    payload = {
        "model": modelo,
        "messages": msgs,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.95,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    endpoint = f"{api_base.rstrip('/')}/chat/completions"
    for intento in range(3):
        try:
            r = await client.post(endpoint, headers=headers, json=payload)
            if r.status_code == 200:
                c = r.json()["choices"][0]["message"].get("content") or ""
                if c.strip():
                    return c.strip()
        except Exception as e:  # noqa: BLE001
            print("error", type(e).__name__, flush=True)
        await asyncio.sleep(2 * (intento + 1))
    return ""


async def generar(args, prompts, rv, api_key: str):
    sem = asyncio.Semaphore(args.concurrencia)
    salidas: dict[str, dict[str, Any]] = {}
    async with httpx.AsyncClient(timeout=900.0) as client:

        async def uno(p):
            skill_txt, ref_usada = cargar_skill_para_prompt(
                args.modo_skill,
                args.skill,
                args.skill_dir,
                p,
            )
            prompt_skill_chars = len(skill_txt) if skill_txt else 0
            sistema = p.get("system", "")
            if skill_txt:
                sistema = f"{skill_txt}\n\n---\n\n{sistema}"
            if genero_de(p) == "reportaje_datos":
                sistema += "\n\n" + CONTRATO_DATOS
            msgs = [{"role": "system", "content": sistema}, {"role": "user", "content": p["user"]}]
            async with sem:
                texto = await llamar(
                    client, args.api_base, api_key, args.modelo, msgs, args.max_tokens, args.temperature
                )
                rondas = [texto]
                if args.rondas:
                    inf, r = informe_texto(rv, p, texto)
                for _ in range(args.rondas):
                    if (r["veredicto"] == "APROBADO" and not _contar_alertas_fidelidad(r)
                            and (not r["problemas"] or args.solo_reprobados)):
                        break
                    msgs2 = msgs + [
                        {"role": "assistant", "content": texto},
                        {
                            "role": "user",
                            "content": (
                                "Pasé tu borrador por el revisor determinista de la Skill (scripts/revisar.py). "
                                "Este es su informe:\n\n"
                                f"{inf}\n"
                                "Corrige el borrador siguiendo el informe y la Skill. Mantén todos los hechos de la pauta, "
                                "no inventes datos y respeta el largo y el formato pedidos (corregir es reemplazar frases, "
                                "no acortar). Entrega solo el texto final, sin comentarios."
                            ),
                        },
                    ]
                    nuevo = await llamar(
                        client, args.api_base, api_key, args.modelo, msgs2, args.max_tokens, args.temperature
                    )
                    if not nuevo:
                        break
                    rondas.append(nuevo)
                    inf_nuevo, r_nuevo = informe_texto(rv, p, nuevo)
                    if _prioridad(r_nuevo) >= _prioridad(r):
                        texto, inf, r = nuevo, inf_nuevo, r_nuevo
            salidas[p["id"]] = {
                "id": p["id"],
                **separar_salida(p, texto),
                "rondas": rondas,
                "prompt_skill_chars": prompt_skill_chars,
                "skill_referencia": ref_usada,
            }
            print(
                f"  {p['id']} ({len(rondas)} rondas, skill={prompt_skill_chars} chars)",
                flush=True,
            )

        await asyncio.gather(*(uno(p) for p in prompts))
    return salidas


def resumir(filas: list[dict[str, Any]]) -> dict[str, Any]:
    def media(k):
        vals = [f[k] for f in filas if f.get(k) is not None]
        return round(statistics.fmean(vals), 3) if vals else None

    prosa = [f for f in filas if f.get("slop") is not None]
    out = {
        "n": len(filas),
        "nota_media": media("nota"),
        "aprobados_pct": round(100 * sum(f["veredicto"] == "APROBADO" for f in filas) / max(len(filas), 1), 1),
        "prob_humano": media("prob_humano"),
        "con_bloqueantes_pct": round(100 * sum(bool(f["bloqueantes"]) for f in filas) / max(len(filas), 1), 1),
        "hechos_cobertura": media("hechos"),
        "fidelidad_alertas": sum(f["fidelidad"] for f in filas),
        "slop_medio": round(statistics.fmean(f["slop"] for f in prosa), 2) if prosa else None,
    }
    chars = [f["prompt_skill_chars"] for f in filas if f.get("prompt_skill_chars") is not None]
    if chars:
        out["prompt_skill_chars_medio"] = round(statistics.fmean(chars), 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default=None, help="Archivo único de Skill (monolítico) o núcleo alternativo")
    ap.add_argument(
        "--modo-skill",
        choices=("monolitico", "segmentado"),
        default="monolitico",
        help="monolitico: carga solo --skill; segmentado: carga SKILL.md + references/<escenario>.md",
    )
    ap.add_argument(
        "--skill-dir",
        default=SKILL_DIR_DEFECTO,
        help="Carpeta raíz de la Skill para --modo-skill segmentado (por defecto skills/escritura-chilena-humana)",
    )
    ap.add_argument("--revisor", default="skills/escritura-chilena-humana/scripts/revisar.py")
    ap.add_argument("--modelo")
    ap.add_argument("--etiqueta", required=True)
    ap.add_argument("--prompts", nargs="*", default=PROMPTS_DEFECTO)
    ap.add_argument(
        "--largo-skill",
        action="store_true",
        help="en la autocorrección usar «unas N» = ±10 %% (como un agente que sigue la Skill) en vez del rango "
        "de restricciones del prompt. Con Gemma-26B aumentó la invención en noticias (ver docs/skill-v2-resultados.md)",
    )
    ap.add_argument("--rondas", type=int, default=0, help="rondas de autocorrección con el informe del revisor")
    ap.add_argument("--solo-reprobados", action="store_true", default=True)
    ap.add_argument("--puntuar", default=None, help="JSONL ya generado (id, output) para solo puntuar")
    ap.add_argument("--max-tokens", type=int, default=2400)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--concurrencia", type=int, default=8)
    ap.add_argument(
        "--api-base",
        "--url",
        dest="api_base",
        default=os.getenv("OMLX_BASE_URL") or API_BASE_DEFECTO,
        help="Base URL OpenAI-compatible (ej. http://127.0.0.1:8000/v1)",
    )
    ap.add_argument(
        "--api-key",
        "--key",
        dest="api_key",
        default=None,
        help="API key explícita (si se omite, lee OMLX_API_KEY o ~/.omlx/settings.json en 127.0.0.1:8000)",
    )
    args = ap.parse_args()
    global LARGO_SKILL
    LARGO_SKILL = args.largo_skill

    rv = cargar_revisor(_resolver_ruta(args.revisor))
    prompts = leer_prompts(args.prompts)
    por_id = {p["id"]: p for p in prompts}
    datos = any(genero_de(p) == "reportaje_datos" for p in prompts)
    if datos and len(por_id) != len(prompts):
        ap.error("ID duplicado en las pautas")
    dir_salida = RAIZ / "datos/eval/skill" / args.etiqueta
    dir_salida.mkdir(parents=True, exist_ok=True)

    if args.puntuar:
        salidas = {}
        for x in open(_resolver_ruta(args.puntuar), encoding="utf-8"):
            if x.strip():
                d = json.loads(x)
                if datos and d["id"] in salidas:
                    ap.error(f"ID duplicado en salidas: {d['id']}")
                salidas[d["id"]] = {
                    "id": d["id"],
                    **{k: d[k] for k in ("output", "texto", *CAPAS) if k in d},
                    "rondas": d.get("rondas") if isinstance(d.get("rondas"), list) else [],
                    "prompt_skill_chars": d.get("prompt_skill_chars"),
                    "skill_referencia": d.get("skill_referencia"),
                }
    else:
        api_key = resolver_api_key(args.api_base, args.api_key)
        t0 = time.time()
        salidas = asyncio.run(generar(args, prompts, rv, api_key))
        print(f"generación lista en {time.time() - t0:.0f}s")
        with (dir_salida / "salidas.jsonl").open("w", encoding="utf-8") as f:
            for pid in sorted(salidas):
                f.write(json.dumps(salidas[pid], ensure_ascii=False) + "\n")

    if datos and salidas.keys() != por_id.keys():
        ap.error("Se requiere exactamente una salida por pauta")
    filas, filas_r0 = [], []
    for pid, s in sorted(salidas.items()):
        if pid not in por_id:
            continue
        p = por_id[pid]
        fila = {
            "id": pid,
            "categoria": p.get("categoria"),
            "subtipo": p.get("subtipo"),
            **revisar_salida(rv, p, _texto_fila(p, s)),
        }
        if s.get("prompt_skill_chars") is not None:
            fila["prompt_skill_chars"] = s["prompt_skill_chars"]
        if s.get("skill_referencia") is not None:
            fila["skill_referencia"] = s["skill_referencia"]
        filas.append(fila)
        if s.get("rondas"):
            filas_r0.append({"id": pid, "categoria": p.get("categoria"), **revisar_salida(rv, p, s["rondas"][0])})

    skill = args.skill if args.modo_skill == "monolitico" else args.skill_dir
    resumen: dict[str, Any] = {
        "etiqueta": args.etiqueta,
        "modo_skill": args.modo_skill,
        "skill": ruta_publicable(_resolver_ruta(skill), RAIZ) if skill else None,
        "modelo": modelo_publicable(args.modelo, RAIZ),
        "rondas": args.rondas,
        "final": resumir(filas),
    }
    if filas_r0 and args.rondas:
        resumen["borrador"] = resumir(filas_r0)
    cats = sorted({f["categoria"] for f in filas})
    resumen["por_categoria"] = {c: resumir([f for f in filas if f["categoria"] == c]) for c in cats}
    (dir_salida / "resultado.json").write_text(
        json.dumps({"resumen": resumen, "filas": filas}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(json.dumps(resumen, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
