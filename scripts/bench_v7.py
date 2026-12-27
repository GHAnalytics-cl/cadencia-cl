#!/usr/bin/env python3
"""Benchmark v7. JSONL con un registro por id y cobertura exacta entre lotes.

    python scripts/bench_v7.py --prompts pautas.jsonl --salidas salidas.jsonl --salida informe.json

El cuerpo va en output. Las capas titulo, bajada, grafico y resumen van en la
misma fila, fuera del recuento. Se mide estilo sin pauta ni rango y también
el veredicto del revisor con el encargo. Solo se computan intervalos literales
de palabras de prosa en la métrica de largo. No se infieren rangos de campos JSON.
Las respuestas de comprension quedan fuera del revisor y del informe.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from cadencia_cl.revisar_cli import _cargar_revisor  # noqa: E402
from cadencia_cl.slopbench import analizar_texto, plegar  # noqa: E402

CAPAS = ("titulo", "bajada", "grafico", "resumen")
_ENTERO = r"(\d{1,3}(?:\.\d{3})+|\d+)"
_RANGO = re.compile(rf"(?<![\w.,]){_ENTERO}\s*(?:a|y|[-–—])\s*{_ENTERO}\s+palabras\b", re.I)


def _sin_duplicados(pares):
    fila = {}
    for k, v in pares:
        if k in fila:
            raise ValueError(f"clave duplicada: {k}")
        fila[k] = v
    return fila


def _indexar(path: Path) -> dict[str, dict]:
    registros = {}
    with path.open(encoding="utf-8-sig") as archivo:
        for linea, contenido in enumerate(archivo, 1):
            if not contenido.strip():
                continue
            try:
                fila = json.loads(contenido, object_pairs_hook=_sin_duplicados)
            except ValueError as exc:
                raise ValueError(f"{path}:{linea} JSON inválido: {exc}") from exc
            pid = fila.get("id") if isinstance(fila, dict) else None
            if not isinstance(pid, str) or not pid.strip() or pid != pid.strip():
                raise ValueError(f"{path}:{linea} id inválido")
            if pid in registros:
                raise ValueError(f"{path}:{linea} id duplicado: {pid}")
            registros[pid] = fila
    if not registros:
        raise ValueError(f"{path} sin registros")
    return registros


_PREFIJO = r"\s+(?:(?:breve|final|de cierre|de prosa)\s+)?(?:(?:de|con)\s+)?(?:entre\s+)?"
_RESUMEN = re.compile(r"\bresumen" + _PREFIJO + _RANGO.pattern, re.I)
_CUERPO = re.compile(r"\b(?:cuerpo|prosa)" + _PREFIJO + _RANGO.pattern, re.I)


def _intervalo(rangos):
    if not rangos:
        return None
    if len(set(rangos)) != 1:
        raise ValueError("varios rangos de palabras sin identificar la pieza")
    lo, hi = (int(n.replace(".", "")) for n in rangos[0])
    if lo > hi:
        raise ValueError("rango de palabras invertido")
    return lo, hi


def rango_resumen(p: dict) -> tuple[int, int] | None:
    if p["categoria"] != "reportaje_datos":
        return None
    return _intervalo(_RESUMEN.findall(p["user"]))


def rango_literal(p: dict) -> tuple[int, int] | None:
    """Nunca tomar como límite del cuerpo un rango que solo rige el resumen."""
    if p["categoria"] == "formato" or (
        p["categoria"] != "reportaje_datos" and p.get("restricciones", {}).get("formato_json")
    ):
        return None
    texto = p["user"]
    if p["categoria"] == "reportaje_datos":
        texto = _RESUMEN.sub(" ", texto)
    rangos = _RANGO.findall(texto)
    if len(set(rangos)) > 1 and _CUERPO.search(texto):
        rangos = _CUERPO.findall(texto)
    return _intervalo(rangos)


def _capas(s: dict) -> dict[str, str]:
    capas = {}
    for campo in CAPAS:
        if campo not in s:
            continue
        valor = s[campo]
        if campo == "resumen" and isinstance(valor, list) and all(isinstance(x, str) for x in valor):
            valor = "\n".join(valor)
        if not isinstance(valor, str):
            raise ValueError(f"{campo} debe ser texto")
        if valor.strip():
            capas[campo] = valor
    return capas


def hechos_faltantes(hechos: list, texto: str, capas: dict[str, str]) -> list:
    """Cobertura literal, sin confundir 105 con 1105, 1.105 o 105,7."""
    contenido = plegar("\n".join([texto, *capas.values()]))
    faltan = []
    for hecho in hechos:
        valor = plegar(str(hecho))
        izq = r"(?<!\d[.,:])(?<![−+-])" if valor[:1].isdigit() else ""
        der = r"(?![.,:]\d)" if valor[-1:].isdigit() else ""
        if not re.search(izq + r"(?<!\w)" + re.escape(valor) + r"(?!\w)" + der, contenido):
            faltan.append(hecho)
    return faltan


def _evaluar(rv: Any, p: dict, s: dict) -> dict:
    texto = s.get("output", s.get("texto"))
    error = bool(s.get("error_formato"))
    if not isinstance(texto, str) or (not texto.strip() and not error):
        raise ValueError("falta output de texto no vacío")
    if not isinstance(p.get("user"), str) or not isinstance(p.get("categoria"), str):
        raise ValueError("se requieren user y categoria")
    if p.get("dominio") is not None and not isinstance(p["dominio"], str):
        raise ValueError("dominio debe ser texto")
    res = p.get("restricciones", {})
    if not isinstance(res, dict):
        raise ValueError("restricciones debe ser un objeto")
    literal = rango_literal(p)
    config = (res.get("min_palabras"), res.get("max_palabras"))
    if any(x is not None and (type(x) is not int or x < 0) for x in config):
        raise ValueError("min_palabras y max_palabras deben ser enteros no negativos")
    if None not in config and config[0] > config[1]:
        raise ValueError("rango configurado invertido")
    minimo, maximo = literal or config
    capas = _capas(s)
    genero = p["categoria"]
    es_json = genero != "reportaje_datos" and res.get("formato_json", genero == "formato")
    opciones = {
        "genero": "auto" if genero == "formato" else genero,
        "permitir_markdown": res.get("permitir_markdown", p.get("permitir_markdown", False)),
        "formato": "json" if es_json else None,
        "max_chars_post": res.get("max_chars_por_post", p.get("max_chars_por_post")),
    }
    limites_resumen = rango_resumen(p)
    estilo = rv.revisar(texto, **opciones)
    r = rv.revisar(
        texto, **opciones, min_palabras=minimo, max_palabras=maximo,
        pauta=p["user"], evidencia=p.get("evidencia"), capas=capas or None,
        min_resumen=limites_resumen[0] if limites_resumen else None,
        max_resumen=limites_resumen[1] if limites_resumen else None,
    )
    n = r["palabras"]
    slop = None if es_json or error else analizar_texto(texto, permitir_markdown=opciones["permitir_markdown"])
    hechos = res.get("hechos_obligatorios") or []
    if not isinstance(hechos, list):
        raise ValueError("hechos_obligatorios debe ser una lista")
    faltantes = hechos_faltantes(hechos, texto, capas)
    ausentes = [k for k in CAPAS if k not in capas] if genero == "reportaje_datos" else []
    cumple = (not error and not faltantes and not ausentes and r["veredicto"] == "APROBADO"
              and r["cumple_largo"] is not False
              and (genero != "reportaje_datos" or r["estado_fidelidad"] == "sin_alertas"))
    return {
        "id": p["id"], "categoria": genero, "dominio": p.get("dominio"),
        "nota_estilo": None if error else estilo["nota"],
        "slop": round(slop["slop_index"], 2) if slop else None,
        "nota": 0 if error else r["nota"], "veredicto": "CORREGIR" if error else r["veredicto"],
        "error_formato": error,
        "bloqueantes": [x["tipo"] for x in r["bloqueantes"]] + (["error_formato"] if error else []),
        "problemas": [x["tipo"] for x in r["problemas"]],
        "palabras": n, "rango_literal": list(literal) if literal else None,
        "rango_configurado": list(config),
        "discrepancia_largo": literal is not None and config != (None, None) and config != literal,
        "cumple_largo_literal": literal[0] <= n <= literal[1] if literal else None,
        "estado_fidelidad": "sin_verificar" if error else r["estado_fidelidad"],
        "alertas_fidelidad": r["alertas_fidelidad"],
        "hechos_faltantes_literales": faltantes,
        "cobertura_literal": round(1 - len(faltantes) / len(hechos), 3) if hechos else None,
        "capas_presentes": sorted(capas),
        "palabras_capas": r["palabras_capas"],
        "rango_resumen": list(limites_resumen) if limites_resumen else None,
        "cumple_largo_resumen": r["cumple_largo_resumen"],
        "capas_ausentes": ausentes, "cumple_contrato": cumple,
    }


def _resumen(filas: list[dict]) -> dict:
    con_rango = [f for f in filas if f["cumple_largo_literal"] is not None]
    slop = [f["slop"] for f in filas if f["slop"] is not None]
    estilo = [f["nota_estilo"] for f in filas if f["nota_estilo"] is not None]
    return {
        "n": len(filas),
        "cumplen_contrato": sum(f["cumple_contrato"] for f in filas),
        "errores_formato": sum(f["error_formato"] for f in filas),
        "nota_estilo_media": round(statistics.fmean(estilo), 3) if estilo else None,
        "slop_medio": round(statistics.fmean(slop), 3) if slop else None,
        "aprobados_revisor": sum(f["veredicto"] == "APROBADO" for f in filas),
        "con_rango_literal": len(con_rango),
        "con_rango_resumen": sum(f["rango_resumen"] is not None for f in filas),
        "cumplen_largo_resumen": sum(f["cumple_largo_resumen"] is True for f in filas),
        "cumplen_largo_literal": sum(f["cumple_largo_literal"] for f in con_rango),
        "discrepancias_largo": sum(f["discrepancia_largo"] for f in con_rango),
        "aprobados_fuera_de_rango": sum(
            f["veredicto"] == "APROBADO" and not f["cumple_largo_literal"] for f in con_rango
        ),
        "estados_fidelidad": dict(Counter(f["estado_fidelidad"] for f in filas)),
        "alertas_fidelidad": sum(len(f["alertas_fidelidad"]) for f in filas),
        "casos_con_hechos_faltantes_literales": sum(bool(f["hechos_faltantes_literales"]) for f in filas),
        "casos_con_capas_ausentes": sum(bool(f["capas_ausentes"]) for f in filas),
    }


def evaluar_lote(salidas_path: Path, prompts_path: Path) -> dict:
    prompts, salidas = _indexar(prompts_path), _indexar(salidas_path)
    if prompts.keys() != salidas.keys():
        faltan = sorted(prompts.keys() - salidas.keys())
        sobran = sorted(salidas.keys() - prompts.keys())
        raise ValueError(f"IDs no coinciden. Faltan salidas: {faltan}. Sobran salidas: {sobran}")
    rv = _cargar_revisor()
    filas = []
    for pid in sorted(prompts):
        try:
            filas.append(_evaluar(rv, prompts[pid], salidas[pid]))
        except ValueError as exc:
            raise ValueError(f"{pid}: {exc}") from exc
    generos = sorted({f["categoria"] for f in filas})
    dominios = sorted({f["dominio"] for f in filas if f["dominio"]})
    return {
        "version": "bench-v7/1.1", "revisor_version": rv.VERSION,
        "resumen": _resumen(filas),
        "por_genero": {g: _resumen([f for f in filas if f["categoria"] == g]) for g in generos},
        "por_dominio": {d: _resumen([f for f in filas if f["dominio"] == d]) for d in dominios},
        "filas": filas,
    }


def preparar_lecturas(salidas_path: Path, prompts_path: Path, destino: Path):
    """Separa las vistas de lectura sin pauta, autor, nota ni respuesta esperada."""
    vistas = {"portada": ("titulo", "bajada"), "breve": ("resumen",),
              "completa": ("titulo", "bajada", "output", "grafico", "resumen")}
    salidas, prompts = _indexar(salidas_path), _indexar(prompts_path)
    if salidas.keys() != prompts.keys():
        raise ValueError("Los IDs de las lecturas no coinciden")
    lotes = {k: [] for k in vistas}
    for pid in sorted(prompts):
        p, s = prompts[pid], salidas[pid]
        if p["categoria"] != "reportaje_datos" or not p.get("comprension"):
            raise ValueError(f"{pid}: se requiere reportaje_datos con preguntas de comprensión")
        piezas = {**_capas(s), "output": s.get("output", s.get("texto"))}
        if any(not piezas.get(k) for k in vistas["completa"]):
            raise ValueError(f"{pid}: faltan piezas de lectura")
        preguntas = [q["pregunta"] for q in p["comprension"]]
        for nombre, campos in vistas.items():
            fila = {"id": pid, "pieza": "\n".join(piezas[k] for k in campos), "preguntas": preguntas}
            lotes[nombre].append(json.dumps(fila, ensure_ascii=False))
    rutas = {k: destino / f"{k}.jsonl" for k in vistas}
    if any(r.resolve() in (salidas_path.resolve(), prompts_path.resolve()) for r in rutas.values()):
        raise ValueError("Las lecturas sobrescribirían los insumos")
    destino.mkdir(parents=True, exist_ok=True)
    for k, ruta in rutas.items():
        ruta.write_text("\n".join(lotes[k]) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prompts", type=Path, required=True)
    parser.add_argument("--salidas", type=Path, required=True)
    parser.add_argument("--salida", type=Path, help="Guarda el informe completo y muestra el resumen.")
    parser.add_argument("--lecturas", type=Path, help="Directorio para portada, breve y completa sin la clave.")
    args = parser.parse_args(argv)
    try:
        if args.salida and args.salida.resolve() in (args.prompts.resolve(), args.salidas.resolve()):
            raise ValueError("--salida no puede sobrescribir los insumos")
        informe = evaluar_lote(args.salidas, args.prompts)
        if args.lecturas:
            if args.salida and args.salida.resolve() in {
                    (args.lecturas / f"{k}.jsonl").resolve() for k in ("portada", "breve", "completa")}:
                raise ValueError("El informe sobrescribiría una lectura")
            preparar_lecturas(args.salidas, args.prompts, args.lecturas)
        if args.salida:
            args.salida.parent.mkdir(parents=True, exist_ok=True)
            args.salida.write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            informe = {k: v for k, v in informe.items() if k != "filas"}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
