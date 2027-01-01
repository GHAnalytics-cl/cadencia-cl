#!/usr/bin/env python3
"""Exporta los datos públicos para la aplicación web **Arena Cadencia-CL**.

Genera dos artefactos limpios en `arena/src/data/`:
1. `arena/src/data/leaderboard.json`: resumen del Leaderboard Bench v5 + matriz de los
   11 géneros chilenos + duelos individuales de jueces LLM (para combinar Elo LLM y
   Elo humano en vivo) + metadatos agregados de Track B-v2 ("Turing Justo").
2. `arena/src/data/arena_corpus.json`: los 40 prompts de `bench_v5_40.jsonl` + todas
   las respuestas de modelos completos (`bench5-*/salidas.jsonl`) con sus métricas
   `revisar-cl/5.0.0` y `SlopBench-CL` precalculadas por ítem para revelación instantánea.

Higiene de copyright obligatoria:
- NUNCA exporta texto humano scrapeado de `datos/calibracion/`.
- Ejecuta `validar_higiene_copyright()` antes de escribir y aborta con error si detecta
  IDs `hum-*` o `t2-*`, modelos `humano*` o rutas de `datos/calibracion/`.

Uso::

    PYTHONPATH=src python3 scripts/exportar_arena_datos.py
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

from cadencia_cl.rutas import ruta_publicable  # noqa: E402

RUTA_PROMPTS = RAIZ / "datos/eval/skill/bench_v5_40.jsonl"
DIR_SKILL = RAIZ / "datos/eval/skill"
DIR_JUICIO = DIR_SKILL / "juicio"
RUTA_TRACK_B_V2 = RAIZ / "docs/track-b-v2-higiene.json"
RUTA_PARIDAD_V1 = DIR_JUICIO / "paridad_opus_v5_resultado.json"
RUTA_LEADERBOARD_DOCS = RAIZ / "docs/leaderboard-v5.json"
DIR_ARENA_DATA = RAIZ / "arena/src/data"

ETIQUETAS_GENERO: dict[str, str] = {
    "chat": "Chat y foro",
    "columna": "Columna de opinión",
    "comunicado": "Comunicado",
    "correo": "Correo laboral",
    "editorial": "Editorial",
    "formato": "Formato JSON",
    "linkedin": "LinkedIn",
    "minuta": "Minuta ejecutiva",
    "noticia": "Noticia",
    "reescritura": "Reescritura",
    "reportaje": "Reportaje",
}

_RX_ID_PROHIBIDO = re.compile(r"^(?:hum|t2)[-_]", re.IGNORECASE)
_RX_MODELO_PROHIBIDO = re.compile(r"(?:^|[-_/:])(?:humano|hum|calibracion)(?:$|[-_/:])", re.IGNORECASE)


def _cargar_modulo(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def validar_higiene_copyright(
    corpus: dict[str, Any],
    *,
    prompts_permitidos: set[str] | None = None,
) -> None:
    """Falla con ValueError si el corpus público contiene rastros de textos humanos con copyright."""
    for p in corpus.get("prompts", []):
        pid = str(p.get("id") or "")
        if _RX_ID_PROHIBIDO.search(pid):
            raise ValueError(f"Violación de higiene de copyright: prompt prohibido '{pid}' en arena_corpus.json")
        if prompts_permitidos is not None and pid not in prompts_permitidos:
            raise ValueError(f"Violación de higiene de copyright: prompt fuera de bench_v5_40 '{pid}'")

    for m in corpus.get("modelos", []):
        mid = str(m.get("id") or "")
        if _RX_MODELO_PROHIBIDO.search(mid):
            raise ValueError(f"Violación de higiene de copyright: modelo prohibido '{mid}' en arena_corpus.json")

    for pid, por_modelo in (corpus.get("respuestas") or {}).items():
        if _RX_ID_PROHIBIDO.search(str(pid)):
            raise ValueError(f"Violación de higiene de copyright: respuesta para prompt prohibido '{pid}'")
        if prompts_permitidos is not None and str(pid) not in prompts_permitidos:
            raise ValueError(f"Violación de higiene de copyright: respuesta para prompt fuera de bench_v5_40 '{pid}'")
        if isinstance(por_modelo, dict):
            for mid in por_modelo.keys():
                if _RX_MODELO_PROHIBIDO.search(str(mid)):
                    raise ValueError(f"Violación de higiene de copyright: modelo prohibido '{mid}' en respuestas['{pid}']")

    serializado = json.dumps(corpus, ensure_ascii=False)
    if "datos/calibracion/" in serializado or "bench_v5_humano" in serializado:
        raise ValueError("Violación de higiene de copyright: referencia a 'datos/calibracion/' detectada en arena_corpus.json")


def _resumen_track_b_v2(
    ruta_higiene: Path = RUTA_TRACK_B_V2,
    ruta_paridad_v1: Path = RUTA_PARIDAD_V1,
) -> dict[str, Any]:
    """Construye metadatos estrictamente agregados de Track B-v2 (CERO texto de artículos)."""
    meta: dict[str, Any] = {
        "disponible": False,
        "titulo": "Track B-v2 · Test de Turing Justo (Pre-2022)",
        "generos": ["noticia", "columna", "editorial", "reportaje"],
        "n_items": 40,
        "medios_distintos": None,
        "nota_revisor_humano_raw": None,
        "nota_revisor_humano_limpio": None,
        "edit_ratio_medio": None,
        "referencia_v1": None,
        "nota_higiene": (
            "Los artículos humanos pre-2022 nunca se versionan en Git ni en arena/src/data/. "
            "En modo Turing se leen únicamente desde CADENCIA_TURING_DIR (local) o la tabla "
            "privada turing_items en Supabase."
        ),
    }

    if ruta_higiene.is_file():
        try:
            h = json.loads(ruta_higiene.read_text(encoding="utf-8"))
            res = h.get("resumen") if isinstance(h.get("resumen"), dict) else h
            meta["disponible"] = True
            meta["n_items"] = int(res.get("n_items") or res.get("n") or len(h.get("items") or []) or 40)
            meta["medios_distintos"] = res.get("medios_distintos") or res.get("n_medios")
            meta["nota_revisor_humano_raw"] = res.get("nota_revisor_raw_media") or res.get("nota_media_raw")
            meta["nota_revisor_humano_limpio"] = res.get("nota_revisor_limpio_media") or res.get("nota_media_limpio")
            meta["edit_ratio_medio"] = res.get("edit_ratio_medio")
        except Exception:
            pass

    if ruta_paridad_v1.is_file():
        try:
            pv1 = json.loads(ruta_paridad_v1.read_text(encoding="utf-8"))
            meta["referencia_v1"] = {
                "nombre": pv1.get("nombre"),
                "n": pv1.get("n"),
                "victorias": pv1.get("victorias"),
                "turing": pv1.get("turing"),
            }
        except Exception:
            pass

    return meta


def construir_artefactos_arena(
    *,
    dir_skill: Path = DIR_SKILL,
    dir_juicio: Path = DIR_JUICIO,
    prompts_path: Path = RUTA_PROMPTS,
    rutas_juicio: list[Path] | None = None,
    ruta_fast_detectgpt: Path | None = None,
    ruta_track_b_v2: Path = RUTA_TRACK_B_V2,
    ruta_paridad_v1: Path = RUTA_PARIDAD_V1,
    n_bootstrap: int = 1000,
    semilla: int = 2026,
    incluir_rc: bool = False,
    recalcular: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Genera `(leaderboard_docs, leaderboard_arena, arena_corpus)` en memoria."""
    cl_mod = _cargar_modulo("consolidar_leaderboard_v5_mod", RAIZ / "scripts/consolidar_leaderboard_v5.py")
    bench_mod = _cargar_modulo("bench_v5_export_mod", RAIZ / "scripts/bench_v5.py")

    lb_docs = cl_mod.consolidar_leaderboard(
        dir_skill=dir_skill,
        dir_juicio=dir_juicio,
        prompts_path=prompts_path,
        rutas_juicio=rutas_juicio,
        ruta_fast_detectgpt=ruta_fast_detectgpt,
        n_bootstrap=n_bootstrap,
        semilla=semilla,
        incluir_rc=incluir_rc,
        recalcular=recalcular,
    )

    prompts_raw = cl_mod.leer_jsonl(prompts_path)
    prompts_permitidos = {p["id"] for p in prompts_raw}
    conteo_gen = Counter(p["categoria"] for p in prompts_raw)
    generos_meta = [
        {
            "id": g,
            "etiqueta": ETIQUETAS_GENERO.get(g, g.capitalize()),
            "n_prompts": conteo_gen[g],
        }
        for g in sorted(conteo_gen.keys())
    ]

    modelos_descubiertos = cl_mod.descubrir_modelos_bench5(dir_skill, prompts_path, incluir_rc=incluir_rc)
    meta_por_id = {m["id"]: m for m in modelos_descubiertos}

    # Precalcular/cargar evaluación por ítem para cada modelo del leaderboard
    respuestas: dict[str, dict[str, dict[str, Any]]] = {p["id"]: {} for p in prompts_raw}
    for row in lb_docs["modelos"]:
        mid = row["id"]
        m_meta = meta_por_id[mid]
        salidas_map = {
            str(s["id"]): str(s.get("output") or s.get("texto") or "")
            for s in cl_mod.leer_jsonl(Path(m_meta["salidas_path"]))
        }
        ev = cl_mod._obtener_eval_bench5(m_meta, prompts_path, bench_mod, recalcular=recalcular)
        filas_map = {str(f["id"]): f for f in ev.get("filas", [])}

        for p in prompts_raw:
            pid = p["id"]
            f = filas_map.get(pid, {})
            txt = salidas_map.get(pid, "")
            respuestas[pid][mid] = {
                "texto": txt,
                "palabras": int(f.get("palabras") or len(txt.split())),
                "nota_revisor": round(float(f["nota"]), 2) if f.get("nota") is not None else None,
                "veredicto": f.get("veredicto"),
                "prob_humano": round(float(f["prob_humano"]), 3) if f.get("prob_humano") is not None else None,
                "slopbench_cl": round(float(f["slop"]), 2) if f.get("slop") is not None else None,
                "ia_ismos_1k": round(float(f["ia_1k"]), 2) if f.get("ia_1k") is not None else None,
                "burstiness_cv": round(float(f["burstiness"]), 3) if f.get("burstiness") is not None else None,
                "mtld": round(float(f["mtld"]), 1) if f.get("mtld") is not None else None,
                "hechos_cobertura": round(float(f["hechos"]), 3) if f.get("hechos") is not None else None,
                "fidelidad_alertas": int(f.get("fidelidad_alertas") or 0),
                "bloqueantes": list(f.get("bloqueantes") or []),
                "plantilla_flags": list(f.get("plantilla_flags") or []),
            }

    generado_en = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    prompts_export = [
        {
            "id": p["id"],
            "categoria": p["categoria"],
            "etiqueta_categoria": ETIQUETAS_GENERO.get(p["categoria"], p["categoria"].capitalize()),
            "system": p.get("system", ""),
            "user": p.get("user", ""),
            "restricciones": {
                k: v
                for k, v in (p.get("restricciones") or {}).items()
                if k in ("min_palabras", "max_palabras", "formato_json", "permitir_markdown", "claves_json")
            },
        }
        for p in prompts_raw
    ]

    modelos_compactos = [
        {
            "id": r["id"],
            "nombre": r["nombre"],
            "familia": r["familia"],
            "liga": r["liga"],
            "skill_version": r["skill_version"],
            "tamano": r["tamano"],
        }
        for r in lb_docs["modelos"]
    ]

    arena_corpus: dict[str, Any] = {
        "version": "arena-corpus/1.0",
        "generado_en": generado_en,
        "revisor_version": lb_docs["revisor_version"],
        "n_prompts": len(prompts_export),
        "n_modelos": len(modelos_compactos),
        "generos": generos_meta,
        "modelos": modelos_compactos,
        "prompts": prompts_export,
        "respuestas": respuestas,
    }

    # Guard obligatorio anti-copyright antes de retornar o escribir
    validar_higiene_copyright(arena_corpus, prompts_permitidos=prompts_permitidos)

    duelos_compactos = [
        {
            "prompt_id": d["prompt_id"],
            "categoria": d["categoria"],
            "modelo_a": d["modelo_a"],
            "modelo_b": d["modelo_b"],
            "ganador": d["ganador"],
            "juez": d["juez"],
        }
        for d in lb_docs.get("duelos_llm", [])
    ]

    leaderboard_arena: dict[str, Any] = {
        "version": "arena-leaderboard/1.0",
        "generado_en": generado_en,
        "revisor_version": lb_docs["revisor_version"],
        "n_prompts": lb_docs["n_prompts"],
        "generos": generos_meta,
        "n_modelos": lb_docs["n_modelos"],
        "n_modelos_con_elo": lb_docs["n_modelos_con_elo"],
        "total_duelos_ciegos": lb_docs["total_duelos_ciegos"],
        "bradley_terry_params": lb_docs["bradley_terry_params"],
        "fast_detectgpt_ref": lb_docs["fast_detectgpt_ref"],
        "track_b_v2": cl_mod.cargar_resumen_track_b_v2(
            ruta_higiene=ruta_track_b_v2,
            ruta_paridad_v1=ruta_paridad_v1,
        ),
        "correlacion_elo_vs_metricas": lb_docs.get("correlacion_elo_vs_metricas"),
        "modelos": lb_docs["modelos"],
        "matriz_duelos": lb_docs["matriz_duelos"],
        "duelos_llm": duelos_compactos,
    }

    return lb_docs, leaderboard_arena, arena_corpus


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Exporta datos públicos para Arena Cadencia-CL.")
    ap.add_argument("--dir-skill", type=Path, default=DIR_SKILL)
    ap.add_argument("--dir-juicio", type=Path, default=DIR_JUICIO)
    ap.add_argument("--prompts", type=Path, default=RUTA_PROMPTS)
    ap.add_argument("--fast-detectgpt", type=Path, default=None)
    ap.add_argument("--salida-arena-dir", type=Path, default=DIR_ARENA_DATA)
    ap.add_argument("--salida-docs", type=Path, default=RUTA_LEADERBOARD_DOCS)
    ap.add_argument("--sin-docs", action="store_true", help="No sobrescribir docs/leaderboard-v5.json")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--semilla", type=int, default=2026)
    ap.add_argument("--incluir-rc", action="store_true")
    ap.add_argument("--recalcular", action="store_true")
    args = ap.parse_args(argv)

    lb_docs, lb_arena, corpus = construir_artefactos_arena(
        dir_skill=args.dir_skill,
        dir_juicio=args.dir_juicio,
        prompts_path=args.prompts,
        ruta_fast_detectgpt=args.fast_detectgpt,
        n_bootstrap=args.bootstrap,
        semilla=args.semilla,
        incluir_rc=args.incluir_rc,
        recalcular=args.recalcular,
    )

    args.salida_arena_dir.mkdir(parents=True, exist_ok=True)
    ruta_lb_arena = args.salida_arena_dir / "leaderboard.json"
    ruta_corpus = args.salida_arena_dir / "arena_corpus.json"
    ruta_lb_arena.write_text(json.dumps(lb_arena, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ruta_corpus.write_text(json.dumps(corpus, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not args.sin_docs and args.salida_docs:
        args.salida_docs.parent.mkdir(parents=True, exist_ok=True)
        args.salida_docs.write_text(json.dumps(lb_docs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"Exportado Arena Cadencia-CL ({corpus['n_modelos']} modelos × {corpus['n_prompts']} prompts, "
        f"{lb_arena['total_duelos_ciegos']} duelos LLM, higiene copyright OK):"
    )
    print(f"  - {ruta_publicable(ruta_lb_arena, RAIZ)} ({ruta_lb_arena.stat().st_size:,} bytes)")
    print(f"  - {ruta_publicable(ruta_corpus, RAIZ)} ({ruta_corpus.stat().st_size:,} bytes)")
    if not args.sin_docs and args.salida_docs:
        print(f"  - {ruta_publicable(args.salida_docs, RAIZ)} ({args.salida_docs.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
