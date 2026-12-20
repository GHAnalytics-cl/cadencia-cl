"""Servidor MCP local para Cadencia-CL (`cadencia-mcp`), 100% Python estándar (cero dependencias).

Expone las herramientas de revisión editorial en español chileno por stdio (JSON-RPC 2.0 / MCP)
para Claude Code, Codex, Antigravity, Cursor y T3 Code:

- ``revisar_texto``: nota 0–100, bloqueantes, clichés, fidelidad contra pauta y firma estilométrica.
- ``verificar_pauta``: auditoría focalizada de cifras, citas, entidades, omisiones e invenciones.
- ``comparar_borradores``: delta entre borrador anterior y actual + alerta de Goodhart.
- ``guia_por_genero``: reglas editoriales puntuales de SKILL.md para el género pedido.
- ``exportar_informe_html``: genera un informe visual interactivo autónomo (Studio HTML).

Uso::

    python3 -m cadencia_cl.mcp_server
    # o tras instalar el paquete:
    cadencia-mcp
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from cadencia_cl.revisar_cli import _cargar_revisor
from cadencia_cl.studio_html import generar_html_informe

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "cadencia-cl", "version": "5.0.0"}

GENEROS = [
    "auto", "noticia", "columna", "editorial", "reportaje", "correo",
    "reescritura", "chat", "linkedin", "minuta", "comunicado",
]


def _ruta_skill() -> Path:
    candidatos = [
        Path(__file__).resolve().parents[2] / "skills/escritura-chilena-humana/SKILL.md",
        Path(__file__).resolve().parent / "_SKILL.md",
    ]
    for c in candidatos:
        if c.is_file():
            return c
    raise FileNotFoundError("No se encontró skills/escritura-chilena-humana/SKILL.md")


def _extraer_guia_genero(skill_txt: str, genero: str) -> str:
    g = genero.lower().strip()
    base_prioridad = re.search(r"## 1\. Orden de prioridad.*?(?=\n## 2\.)", skill_txt, re.S)
    header = base_prioridad.group(0).strip() if base_prioridad else ""
    patron_item = re.compile(rf"^- \*\*[^*\n]*{re.escape(g)}[^*\n]*\*\*.*?(?=\n- \*\*|\n## |\Z)", re.I | re.M | re.S)
    hallados = [m.group(0).strip() for m in patron_item.finditer(skill_txt)]
    if not hallados:
        return skill_txt
    return (header + "\n\n" if header else "") + "\n\n".join(hallados)


TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "revisar_texto",
        "description": (
            "Revisa deterministamente un borrador en español de Chile (0–100): detecta bloqueantes, "
            "clichés de LLM, registro no chileno, fidelidad y omisiones contra la pauta y firma estadística."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string", "description": "Texto del borrador a revisar."},
                "genero": {"type": "string", "enum": GENEROS, "default": "auto"},
                "palabras": {"type": "integer", "description": "Largo objetivo (±10%)."},
                "min_palabras": {"type": "integer"},
                "max_palabras": {"type": "integer"},
                "pauta": {"type": "string", "description": "Encargo o pauta original para verificar fidelidad y omisiones."},
                "formato": {"type": "string", "enum": ["prosa", "json"], "default": "prosa"},
                "permitir_markdown": {"type": "boolean", "default": False},
                "umbral": {"type": "integer"},
            },
            "required": ["texto"],
        },
    },
    {
        "name": "verificar_pauta",
        "description": (
            "Audita estrictamente fidelidad y cobertura contra la pauta: cifras (dígitos y palabras), "
            "citas textuales, entidades inventadas, hechos obligatorios omitidos e invenciones sin cifras."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string"},
                "pauta": {"type": "string"},
                "genero": {"type": "string", "enum": GENEROS, "default": "noticia"},
            },
            "required": ["texto", "pauta"],
        },
    },
    {
        "name": "comparar_borradores",
        "description": (
            "Compara un borrador anterior y uno nuevo para verificar si la corrección mejoró la nota, "
            "cerró bloqueantes y evitó regresiones (regla anti-empeoramiento de la Skill)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "anterior": {"type": "string"},
                "nuevo": {"type": "string"},
                "genero": {"type": "string", "enum": GENEROS, "default": "auto"},
                "min_palabras": {"type": "integer"},
                "max_palabras": {"type": "integer"},
                "pauta": {"type": "string"},
                "permitir_markdown": {"type": "boolean", "default": False},
            },
            "required": ["anterior", "nuevo"],
        },
    },
    {
        "name": "guia_por_genero",
        "description": "Devuelve las reglas editoriales concretas de escritura-chilena-humana para un género específico.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "genero": {"type": "string", "enum": [g for g in GENEROS if g != "auto"]},
            },
            "required": ["genero"],
        },
    },
    {
        "name": "exportar_informe_html",
        "description": (
            "Genera un informe visual HTML autónomo (mapa de calor, curva de ritmo, tabla vs. prensa chilena) "
            "y lo guarda en la ruta indicada."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string"},
                "salida_html": {"type": "string", "description": "Ruta absoluta donde escribir el archivo .html."},
                "genero": {"type": "string", "enum": GENEROS, "default": "auto"},
                "pauta": {"type": "string"},
                "min_palabras": {"type": "integer"},
                "max_palabras": {"type": "integer"},
                "permitir_markdown": {"type": "boolean", "default": False},
                "texto_anterior": {"type": "string", "description": "Borrador previo opcional para mostrar diff."},
            },
            "required": ["texto", "salida_html"],
        },
    },
]


def ejecutar_herramienta(nombre: str, args: dict[str, Any], rv=None) -> dict[str, Any]:
    rv = rv or _cargar_revisor()
    if nombre == "revisar_texto":
        min_p = args.get("min_palabras")
        max_p = args.get("max_palabras")
        if args.get("palabras"):
            min_p = min_p or int(args["palabras"] * 0.9)
            max_p = max_p or int(math.ceil(args["palabras"] * 1.1))
        fmt = "json" if args.get("formato") == "json" else None
        return rv.revisar(
            args["texto"],
            genero=args.get("genero", "auto"),
            min_palabras=min_p,
            max_palabras=max_p,
            pauta=args.get("pauta"),
            permitir_markdown=bool(args.get("permitir_markdown", False)),
            formato=fmt,
            umbral=args.get("umbral"),
        )
    if nombre == "verificar_pauta":
        r = rv.revisar(args["texto"], genero=args.get("genero", "noticia"), pauta=args["pauta"])
        fid = [
            p for p in r["problemas"]
            if p["tipo"] in ("cifra_no_en_pauta", "cita_no_en_pauta", "entidad_no_en_pauta",
                             "sigla_no_en_pauta", "distorsion_hecho",
                             "invencion_sin_cifras", "hecho_omitido", "repeticion_datos")
        ]
        return {
            "veredicto_fidelidad": "OK" if not fid else "REVISAR",
            "alertas": fid,
            "cobertura_pauta": r.get("cobertura_pauta"),
            "nota_global": r["nota"],
        }
    if nombre == "comparar_borradores":
        kw = dict(
            genero=args.get("genero", "auto"),
            min_palabras=args.get("min_palabras"),
            max_palabras=args.get("max_palabras"),
            pauta=args.get("pauta"),
            permitir_markdown=bool(args.get("permitir_markdown", False)),
        )
        r0 = rv.revisar(args["anterior"], **kw)
        r1 = rv.revisar(args["nuevo"], **kw)
        t0 = {p["tipo"] for p in r0["problemas"]} | {b["tipo"] for b in r0["bloqueantes"]}
        t1 = {p["tipo"] for p in r1["problemas"]} | {b["tipo"] for b in r1["bloqueantes"]}
        delta = r1["nota"] - r0["nota"]
        return {
            "nota_anterior": r0["nota"],
            "nota_nueva": r1["nota"],
            "delta": delta,
            "recomendacion": "USAR_NUEVO" if (delta >= 0 and len(r1["bloqueantes"]) <= len(r0["bloqueantes"])) else "VOLVER_AL_ANTERIOR",
            "resueltos": sorted(t0 - t1),
            "nuevos_problemas": sorted(t1 - t0),
            "bloqueantes_anterior": [b["tipo"] for b in r0["bloqueantes"]],
            "bloqueantes_nuevo": [b["tipo"] for b in r1["bloqueantes"]],
        }
    if nombre == "guia_por_genero":
        txt = _ruta_skill().read_text(encoding="utf-8")
        return {"genero": args["genero"], "guia": _extraer_guia_genero(txt, args["genero"])}
    if nombre == "exportar_informe_html":
        kw = dict(
            genero=args.get("genero", "auto"),
            min_palabras=args.get("min_palabras"),
            max_palabras=args.get("max_palabras"),
            pauta=args.get("pauta"),
            permitir_markdown=bool(args.get("permitir_markdown", False)),
        )
        r = rv.revisar(args["texto"], **kw)
        r_prev = rv.revisar(args["texto_anterior"], **kw) if args.get("texto_anterior") else None
        doc = generar_html_informe(
            args["texto"], r, rv,
            texto_anterior=args.get("texto_anterior"),
            resultado_anterior=r_prev,
        )
        destino = Path(args["salida_html"]).expanduser()
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(doc, encoding="utf-8")
        return {"ruta": str(destino), "nota": r["nota"], "veredicto": r["veredicto"]}
    raise ValueError(f"Herramienta desconocida: {nombre}")


def manejar_mensaje(msg: dict[str, Any], rv=None) -> dict[str, Any] | None:
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized" or (mid is None and str(method).startswith("notifications/")):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS_SCHEMA}}
    if method == "tools/call":
        try:
            res = ejecutar_herramienta(params["name"], params.get("arguments") or {}, rv=rv)
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as e:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True},
            }
    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "resources": [
                    {
                        "uri": "cadencia://skill/escritura-chilena-humana",
                        "name": "SKILL.md — Escritura chilena humana",
                        "mimeType": "text/markdown",
                    }
                ]
            },
        }
    if method == "resources/read":
        uri = params.get("uri")
        if uri == "cadencia://skill/escritura-chilena-humana":
            txt = _ruta_skill().read_text(encoding="utf-8")
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": txt}]},
            }
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Recurso no encontrado: {uri}"}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Método no soportado: {method}"}}


def main() -> int:
    rv = _cargar_revisor()
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    while True:
        linea = stdin.readline()
        if not linea:
            break
        if linea.lower().startswith(b"content-length:"):
            n = int(linea.split(b":", 1)[1].strip())
            while stdin.readline() not in (b"\r\n", b"\n", b""):
                pass
            cuerpo = stdin.read(n).decode("utf-8")
            framed = True
        else:
            texto = linea.decode("utf-8").strip()
            if not texto:
                continue
            cuerpo = texto
            framed = False
        try:
            msg = json.loads(cuerpo)
        except json.JSONDecodeError:
            continue
        resp = manejar_mensaje(msg, rv=rv)
        if resp is None:
            continue
        payload = json.dumps(resp, ensure_ascii=False).encode("utf-8")
        if framed:
            stdout.write(f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii") + payload)
        else:
            stdout.write(payload + b"\n")
        stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
