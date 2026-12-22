"""Servidor MCP local para Cadencia-CL (`cadencia-mcp`), 100% Python estándar (cero dependencias).

Expone las herramientas de revisión editorial en español chileno por stdio (JSON-RPC 2.0 / MCP)
para Claude Code, Codex, Antigravity, Cursor y T3 Code:

- ``revisar_texto``: nota 0–100, bloqueantes, clichés, fidelidad contra pauta y firma estilométrica.
- ``verificar_pauta``: auditoría focalizada de cifras, citas, entidades, omisiones e invenciones.
- ``comparar_borradores``: delta entre borrador anterior y actual + alerta de Goodhart.
- ``guia_por_genero``: núcleo de SKILL.md + el módulo ``references/<escenario>.md`` del género pedido.
- ``listar_escenarios``: router de escenarios v6 (género → módulo de referencia).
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
SERVER_INFO = {"name": "cadencia-cl", "version": "6.0.0"}

GENEROS = [
    "auto", "noticia", "columna", "editorial", "reportaje", "correo",
    "reescritura", "chat", "linkedin", "minuta", "comunicado", "x", "paper",
]

# Router v6: cada escenario vive en `references/<archivo>.md` junto a SKILL.md.
ESCENARIOS: list[dict[str, Any]] = [
    {"escenario": "noticia", "archivo": "noticia.md", "generos": ["noticia"],
     "descripcion": "Nota informativa, cable, breve regional y nota en JSON."},
    {"escenario": "reportaje", "archivo": "reportaje.md", "generos": ["reportaje"],
     "descripcion": "Reportaje, crónica y perfil narrativo (400–1.200 palabras)."},
    {"escenario": "opinion", "archivo": "opinion.md", "generos": ["columna", "editorial"],
     "descripcion": "Columna firmada y editorial institucional en tercera persona."},
    {"escenario": "linkedin", "archivo": "linkedin.md", "generos": ["linkedin"],
     "descripcion": "Post profesional o de industria en LinkedIn."},
    {"escenario": "x", "archivo": "x.md", "generos": ["x"],
     "descripcion": "Post único, hilo o respuesta en X (≤280 caracteres por post)."},
    {"escenario": "paper", "archivo": "paper.md", "generos": ["paper"],
     "descripcion": "Paper académico, working paper, policy brief e informe técnico."},
    {"escenario": "ejecutivo", "archivo": "ejecutivo.md", "generos": ["correo", "minuta", "comunicado"],
     "descripcion": "Correo, minuta (viñetas o prosa corrida) y comunicado a clientes."},
    {"escenario": "conversacion", "archivo": "conversacion.md", "generos": ["chat", "reescritura"],
     "descripcion": "Chat (WhatsApp, Slack, foros) y reescritura de borradores."},
]
GENERO_A_REFERENCIA: dict[str, str] = {g: e["archivo"] for e in ESCENARIOS for g in e["generos"]}
URI_REFERENCIAS = "cadencia://skill/escritura-chilena-humana/references/"

TIPOS_FIDELIDAD = (
    "cifra_no_en_pauta", "cita_no_en_pauta", "entidad_no_en_pauta", "sigla_no_en_pauta",
    "distorsion_hecho", "invencion_sin_cifras", "hecho_omitido", "repeticion_datos", "cita_inventada",
)


def _kw_extra(args: dict[str, Any]) -> dict[str, Any]:
    """Parámetros opcionales v6 que solo se pasan al revisor si vienen en la llamada."""
    return {"max_chars_post": args["max_chars_post"]} if args.get("max_chars_post") else {}


def _ruta_skill() -> Path:
    candidatos = [
        Path(__file__).resolve().parents[2] / "skills/escritura-chilena-humana/SKILL.md",
        Path(__file__).resolve().parent / "_SKILL.md",
    ]
    for c in candidatos:
        if c.is_file():
            return c
    raise FileNotFoundError("No se encontró skills/escritura-chilena-humana/SKILL.md")


def _dir_referencias() -> Path | None:
    candidatos = [
        _ruta_skill().parent / "references",
        Path(__file__).resolve().parents[2] / "skills/escritura-chilena-humana/references",
        Path(__file__).resolve().parent / "_references",
    ]
    for c in candidatos:
        if c.is_dir():
            return c
    return None


def _referencia_disponible(archivo: str) -> bool:
    base = _dir_referencias()
    return bool(base and (base / archivo).is_file())


def _ruta_referencia(genero: str) -> Path | None:
    archivo = GENERO_A_REFERENCIA.get(genero.lower().strip())
    base = _dir_referencias()
    if not archivo or base is None:
        return None
    ruta = base / archivo
    return ruta if ruta.is_file() else None


def guia_genero(genero: str) -> dict[str, Any]:
    """Núcleo de SKILL.md + módulo `references/<escenario>.md` del género (v6)."""
    g = genero.lower().strip()
    nucleo = _ruta_skill().read_text(encoding="utf-8")
    ref = _ruta_referencia(g)
    if ref is None:
        return {"genero": g, "escenario": None, "archivo": None, "guia": _extraer_guia_genero(nucleo, g)}
    modulo = ref.read_text(encoding="utf-8")
    escenario = next(e["escenario"] for e in ESCENARIOS if ref.name == e["archivo"])
    guia = (
        f"{nucleo.rstrip()}\n\n---\n\n<!-- references/{ref.name} -->\n\n{modulo.strip()}\n"
    )
    return {"genero": g, "escenario": escenario, "archivo": f"references/{ref.name}", "guia": guia}


def _extraer_guia_genero(skill_txt: str, genero: str) -> str:
    g = genero.lower().strip()
    base_prioridad = re.search(r"## \d+\. Orden de prioridad.*?(?=\n## )", skill_txt, re.S)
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
                "max_chars_post": {
                    "type": "integer",
                    "description": "Límite de caracteres por post en X (por defecto 280 con genero='x').",
                },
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
                "max_chars_post": {"type": "integer"},
            },
            "required": ["anterior", "nuevo"],
        },
    },
    {
        "name": "guia_por_genero",
        "description": (
            "Devuelve el núcleo de escritura-chilena-humana (SKILL.md v6) más el módulo "
            "references/<escenario>.md que corresponde al género pedido."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "genero": {"type": "string", "enum": [g for g in GENEROS if g != "auto"]},
            },
            "required": ["genero"],
        },
    },
    {
        "name": "listar_escenarios",
        "description": (
            "Lista el router de escenarios v6: qué géneros (`--genero`) cubre cada módulo "
            "references/<escenario>.md y si el archivo está disponible."
        ),
        "inputSchema": {"type": "object", "properties": {}},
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
                "max_chars_post": {"type": "integer"},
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
            **_kw_extra(args),
        )
    if nombre == "verificar_pauta":
        r = rv.revisar(args["texto"], genero=args.get("genero", "noticia"), pauta=args["pauta"])
        fid = [p for p in r["problemas"] if p["tipo"] in TIPOS_FIDELIDAD]
        fid += [b for b in r["bloqueantes"] if b["tipo"] in TIPOS_FIDELIDAD]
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
            **_kw_extra(args),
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
        return guia_genero(args["genero"])
    if nombre == "listar_escenarios":
        return {
            "version_skill": SERVER_INFO["version"],
            "escenarios": [
                {**e, "disponible": _referencia_disponible(e["archivo"])} for e in ESCENARIOS
            ],
        }
    if nombre == "exportar_informe_html":
        kw = dict(
            genero=args.get("genero", "auto"),
            min_palabras=args.get("min_palabras"),
            max_palabras=args.get("max_palabras"),
            pauta=args.get("pauta"),
            permitir_markdown=bool(args.get("permitir_markdown", False)),
            **_kw_extra(args),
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
                ] + [
                    {
                        "uri": f"{URI_REFERENCIAS}{e['archivo']}",
                        "name": f"references/{e['archivo']} — {e['descripcion']}",
                        "mimeType": "text/markdown",
                    }
                    for e in ESCENARIOS
                    if _referencia_disponible(e["archivo"])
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
        if isinstance(uri, str) and uri.startswith(URI_REFERENCIAS):
            archivo = uri[len(URI_REFERENCIAS):]
            base = _dir_referencias()
            if base and archivo in {e["archivo"] for e in ESCENARIOS} and (base / archivo).is_file():
                txt = (base / archivo).read_text(encoding="utf-8")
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
