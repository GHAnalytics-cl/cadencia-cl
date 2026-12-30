"""Servidor MCP local para Cadencia-CL (`cadencia-mcp`), 100% Python estándar (cero dependencias).

Expone las herramientas de revisión editorial en español chileno por stdio (JSON-RPC 2.0 / MCP)
para Claude Code, Codex, Antigravity, Cursor y T3 Code:

- ``revisar_texto``: nota 0–100, bloqueantes, clichés, fidelidad contra pauta y firma estilométrica.
- ``verificar_pauta``: auditoría focalizada de cifras, citas, entidades, omisiones e invenciones.
- ``preparar_cotejo``: separa las piezas y su fuente para una segunda lectura independiente.
- ``validar_cotejo``: comprueba cobertura, huella y pasajes citados por el editor.
- ``comparar_borradores``: delta entre borrador anterior y actual + alerta de Goodhart.
- ``guia_por_genero``: núcleo de SKILL.md + el módulo ``references/<escenario>.md`` del género pedido.
- ``listar_escenarios``: router de escenarios v8 (género → módulo de referencia).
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

from cadencia_cl.revisar_cli import _cargar_revisor, _cargar_script
from cadencia_cl.studio_html import generar_html_informe

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "cadencia-cl", "version": "8.3.0"}

GENEROS = [
    "auto", "noticia", "columna", "editorial", "reportaje", "reportaje_datos", "correo",
    "reescritura", "chat", "linkedin", "minuta", "comunicado", "x", "paper", "guion",
]

# Router v8: cada escenario vive en `references/<archivo>.md` junto a SKILL.md.
ESCENARIOS: list[dict[str, Any]] = [
    {"escenario": "noticia", "archivo": "noticia.md", "generos": ["noticia"],
     "descripcion": "Nota informativa, cable, breve regional y nota en JSON."},
    {"escenario": "reportaje", "archivo": "reportaje.md", "generos": ["reportaje"],
     "descripcion": "Reportaje, crónica y perfil narrativo (400–1.200 palabras)."},
    {"escenario": "reportaje_datos", "archivo": "reportaje_datos.md", "generos": ["reportaje_datos"],
     "descripcion": "Investigación y periodismo de datos web con título, bajada, gráfico y resumen."},
    {"escenario": "opinion", "archivo": "opinion.md", "generos": ["columna", "editorial"],
     "descripcion": "Columna firmada y editorial institucional en tercera persona."},
    {"escenario": "linkedin", "archivo": "linkedin.md", "generos": ["linkedin"],
     "descripcion": "Post profesional o de industria en LinkedIn."},
    {"escenario": "x", "archivo": "x.md", "generos": ["x"],
     "descripcion": "Post único, hilo o respuesta en X (≤280 caracteres por post)."},
    {"escenario": "paper", "archivo": "paper.md", "generos": ["paper"],
     "descripcion": "Paper académico, working paper, policy brief e informe técnico."},
    {"escenario": "guion", "archivo": "guion.md", "generos": ["guion"],
     "descripcion": "Guion de video desde una idea, para Shorts, Reels, TikTok y YouTube."},
    {"escenario": "guion_real", "archivo": "guion_real.md", "generos": [],
     "descripcion": "Guion de video con hechos reales: genero='guion' y hechos_reales=true."},
    {"escenario": "ejecutivo", "archivo": "ejecutivo.md", "generos": ["correo", "minuta", "comunicado"],
     "descripcion": "Correo, minuta (viñetas o prosa corrida) y comunicado a clientes."},
    {"escenario": "conversacion", "archivo": "conversacion.md", "generos": ["chat", "reescritura"],
     "descripcion": "Chat (WhatsApp, Slack, foros) y reescritura de borradores."},
]
GENERO_A_REFERENCIA: dict[str, str] = {g: e["archivo"] for e in ESCENARIOS for g in e["generos"]}
URI_REFERENCIAS = "cadencia://skill/escritura-chilena-humana/references/"

CAPAS = ("titulo", "bajada", "grafico", "resumen")
_ESQUEMA_CAPAS = {
    "type": "object",
    "properties": {k: {"type": "string"} for k in CAPAS},
    "additionalProperties": False,
}
_FRASES = {"type": "array", "items": {"type": "string", "minLength": 1}}
_EVIDENCIA = {
    "type": "object",
    "description": "Hechos a contrastar con la fuente indicada. Cada hecho exige o descarta frases por capa.",
    "properties": {
        "hechos": {
            "type": "array", "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "fuente": {"type": "string", "minLength": 1},
                    "capas": {"type": "array", "minItems": 1, "items": {"type": "string", "enum": ["cuerpo", *CAPAS]},
                              "uniqueItems": True, "default": ["cuerpo"]},
                    "exigir": _FRASES,
                    "evitar": _FRASES,
                },
                "required": ["id", "fuente"],
                "additionalProperties": False,
                "anyOf": [{"required": [k], "properties": {k: {"minItems": 1}}} for k in ("exigir", "evitar")],
            },
        },
    },
    "required": ["hechos"],
    "additionalProperties": False,
}
_ENTRADAS_EDITORIALES = {
    "evidencia": _EVIDENCIA,
    "capas": {**_ESQUEMA_CAPAS, "description": "Textos complementarios al cuerpo del borrador."},
}
_ENTRADAS_GUION = {
    "segundos": {"type": "integer", "minimum": 1, "description": "Duración pedida del video (solo genero='guion')."},
    "ppm": {"type": "integer", "minimum": 1, "description": "Palabras habladas por minuto en guion (por defecto 150)."},
}
_CAPAS_ANTERIORES = {
    **_ESQUEMA_CAPAS,
    "description": "Capas de la versión anterior. Si se omiten se usan las mismas en ambos borradores.",
}


def _kw_extra(args: dict[str, Any]) -> dict[str, Any]:
    """La validación de los hechos y sus capas es común al revisor, CLI y MCP."""
    return {k: args[k] for k in ("max_chars_post", "evidencia", "capas", "min_resumen", "max_resumen", "segundos", "ppm") if k in args}


def _recomendacion(anterior: dict[str, Any], nuevo: dict[str, Any]) -> str:
    # Una baja de nota no justifica deshacer una corrección de hechos.
    if nuevo["estado_fidelidad"] == "pendiente" or nuevo["bloqueantes"] or nuevo["cumple_largo"] is False:
        return "REVISAR"
    if anterior["estado_fidelidad"] == "pendiente" and nuevo["estado_fidelidad"] == "sin_alertas":
        return "USAR_NUEVO" if nuevo["estilo_aprobado"] else "REVISAR"
    return "USAR_NUEVO" if nuevo["nota"] >= anterior["nota"] and nuevo["estilo_aprobado"] else "REVISAR"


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


def guia_genero(genero: str, hechos_reales: bool = False) -> dict[str, Any]:
    """Núcleo de SKILL.md + módulo `references/<escenario>.md` del género (v8)."""
    g = genero.lower().strip()
    nucleo = _ruta_skill().read_text(encoding="utf-8")
    ref = _ruta_referencia(g)
    if ref is not None and g == "guion" and hechos_reales:
        ref = ref.with_name("guion_real.md")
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
            "clichés de LLM, registro no chileno, fidelidad y omisiones contra la pauta y firma estadística. "
            "H aporta una señal local experimental, sin efecto en la nota o el veredicto."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string", "description": "Texto del borrador a revisar."},
                "genero": {"type": "string", "enum": GENEROS, "default": "auto"},
                "palabras": {"type": "integer", "description": "Largo objetivo (±10%)."},
                "min_palabras": {"type": "integer"},
                "max_palabras": {"type": "integer"},
                "min_resumen": {"type": "integer", "minimum": 1, "description": "Mínimo del resumen en reportaje_datos."},
                "max_resumen": {"type": "integer", "minimum": 1, "description": "Máximo del resumen en reportaje_datos."},
                **_ENTRADAS_EDITORIALES,
                **_ENTRADAS_GUION,
                "pauta": {"type": "string", "description": "Encargo o pauta original para verificar fidelidad y omisiones."},
                "formato": {"type": "string", "enum": ["prosa", "json"], "default": "prosa"},
                "permitir_markdown": {"type": "boolean", "default": False},
                "detector_h": {"type": "boolean", "default": True},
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
            "Requiere pauta o evidencia. Examina cifras (dígitos y palabras), "
            "citas textuales, entidades inventadas, hechos obligatorios omitidos e invenciones sin cifras."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string"},
                **_ENTRADAS_EDITORIALES,
                "pauta": {"type": "string"},
                "genero": {"type": "string", "enum": GENEROS, "default": "noticia"},
            },
            "required": ["texto"],
        },
    },
    {
        "name": "preparar_cotejo",
        "description": (
            "Prepara una segunda lectura de cada pieza frente a las fuentes sin nota, clave ni datos del autor. "
            "Devuelve material para el editor. No lo envía ni lo evalúa."
        ),
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "texto": {"type": "string", "minLength": 1},
                "pauta": {"type": "string", "minLength": 1, "description": "Solo los pasajes de las fuentes."},
                "capas": _ESQUEMA_CAPAS,
            },
            "required": ["texto", "pauta"],
        },
    },
    {
        "name": "validar_cotejo",
        "description": (
            "Valida huella, cobertura por oración y citas literales del dictamen de preparar_cotejo. "
            "Conserva objeciones y abstenciones. No juzga la veracidad ni modifica el texto."
        ),
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "texto": {"type": "string", "minLength": 1},
                "pauta": {"type": "string", "minLength": 1},
                "capas": _ESQUEMA_CAPAS,
                "dictamen": {"type": "object", "description": "modelo_dictamen completo del editor."},
            },
            "required": ["texto", "pauta", "dictamen"],
        },
    },
    {
        "name": "comparar_borradores",
        "description": (
            "Compara borradores y prioriza las correcciones de hechos sobre la nota. "
            "Devuelve USAR_NUEVO o REVISAR."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "anterior": {"type": "string"},
                "capas_anteriores": _CAPAS_ANTERIORES,
                "nuevo": {"type": "string"},
                "genero": {"type": "string", "enum": GENEROS, "default": "auto"},
                "min_palabras": {"type": "integer"},
                "max_palabras": {"type": "integer"},
                "min_resumen": {"type": "integer", "minimum": 1, "description": "Mínimo del resumen en reportaje_datos."},
                "max_resumen": {"type": "integer", "minimum": 1, "description": "Máximo del resumen en reportaje_datos."},
                **_ENTRADAS_EDITORIALES,
                **_ENTRADAS_GUION,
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
            "Devuelve el núcleo de escritura-chilena-humana (SKILL.md v8) más el módulo "
            "references/<escenario>.md que corresponde al género pedido."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "genero": {"type": "string", "enum": [g for g in GENEROS if g != "auto"]},
                "hechos_reales": {"type": "boolean", "default": False,
                                  "description": "Solo en guion: true si el encargo trae hechos reales, false si es una idea."},
            },
            "required": ["genero"],
        },
    },
    {
        "name": "listar_escenarios",
        "description": (
            "Lista el router de escenarios v8: qué géneros (`--genero`) cubre cada módulo "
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
                "detector_h": {"type": "boolean", "default": True},
                "salida_html": {"type": "string", "description": "Ruta absoluta donde escribir el archivo .html."},
                "genero": {"type": "string", "enum": GENEROS, "default": "auto"},
                **_ENTRADAS_EDITORIALES,
                **_ENTRADAS_GUION,
                "pauta": {"type": "string"},
                "min_palabras": {"type": "integer"},
                "max_palabras": {"type": "integer"},
                "min_resumen": {"type": "integer", "minimum": 1, "description": "Mínimo del resumen en reportaje_datos."},
                "max_resumen": {"type": "integer", "minimum": 1, "description": "Máximo del resumen en reportaje_datos."},
                "permitir_markdown": {"type": "boolean", "default": False},
                "capas_anteriores": _CAPAS_ANTERIORES,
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
            detector_h=args.get("detector_h", True),
            **_kw_extra(args),
        )
    if nombre in ("preparar_cotejo", "validar_cotejo"):
        cotejo = _cargar_script("cotejo")
        datos = (args.get("texto"), args.get("pauta"), args.get("capas"))
        if nombre == "preparar_cotejo":
            return cotejo.preparar(*datos)
        return cotejo.validar(*datos, args.get("dictamen"))
    if nombre == "verificar_pauta":
        if not (args.get("pauta") or args.get("evidencia")):
            raise ValueError("Se requiere pauta o evidencia.")
        r = rv.revisar(args["texto"], genero=args.get("genero", "noticia"), pauta=args.get("pauta"), **_kw_extra(args))
        return {
            "veredicto_fidelidad": "OK" if r["estado_fidelidad"] == "sin_alertas" else "REVISAR",
            "estado_fidelidad": r["estado_fidelidad"],
            "alertas": r["alertas_fidelidad"],
            "cobertura_pauta": r.get("cobertura_pauta"),
            "nota_global": r["nota"],
        }

    def revisar_version(clave: str, *, anterior: bool = False):
        extra = _kw_extra(args)
        if anterior and "capas_anteriores" in args:
            extra["capas"] = args["capas_anteriores"]
        return rv.revisar(
            args[clave],
            detector_h=nombre == "exportar_informe_html" and not anterior and args.get("detector_h", True),
            genero=args.get("genero", "auto"),
            min_palabras=args.get("min_palabras"),
            max_palabras=args.get("max_palabras"),
            pauta=args.get("pauta"),
            permitir_markdown=bool(args.get("permitir_markdown", False)),
            **extra,
        )

    if nombre == "comparar_borradores":
        r0 = revisar_version("anterior", anterior=True)
        r1 = revisar_version("nuevo")
        t0 = {p["tipo"] for p in r0["problemas"]} | {b["tipo"] for b in r0["bloqueantes"]}
        t1 = {p["tipo"] for p in r1["problemas"]} | {b["tipo"] for b in r1["bloqueantes"]}
        t0.update(a["tipo"] for a in r0["alertas_fidelidad"])
        t1.update(a["tipo"] for a in r1["alertas_fidelidad"])
        delta = r1["nota"] - r0["nota"]
        return {
            "nota_anterior": r0["nota"],
            "nota_nueva": r1["nota"],
            "delta": delta,
            "recomendacion": _recomendacion(r0, r1),
            "palabras_capas_anteriores": r0["palabras_capas"],
            "palabras_capas_nuevas": r1["palabras_capas"],
            "fidelidad_anterior": r0["estado_fidelidad"],
            "fidelidad_nueva": r1["estado_fidelidad"],
            "alertas_anteriores": r0["alertas_fidelidad"],
            "alertas_nuevas": r1["alertas_fidelidad"],
            "resueltos": sorted(t0 - t1),
            "nuevos_problemas": sorted(t1 - t0),
            "bloqueantes_anterior": [b["tipo"] for b in r0["bloqueantes"]],
            "bloqueantes_nuevo": [b["tipo"] for b in r1["bloqueantes"]],
        }
    if nombre == "guia_por_genero":
        return guia_genero(args["genero"], bool(args.get("hechos_reales")))
    if nombre == "listar_escenarios":
        return {
            "version_skill": SERVER_INFO["version"],
            "escenarios": [
                {**e, "disponible": _referencia_disponible(e["archivo"])} for e in ESCENARIOS
            ],
        }
    if nombre == "exportar_informe_html":
        r = revisar_version("texto")
        r_prev = revisar_version("texto_anterior", anterior=True) if args.get("texto_anterior") else None
        doc = generar_html_informe(
            args["texto"], r, rv,
            texto_anterior=args.get("texto_anterior"),
            resultado_anterior=r_prev,
        )
        destino = Path(args["salida_html"]).expanduser()
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(doc, encoding="utf-8")
        return {
            "ruta": str(destino), "nota": r["nota"], "veredicto": r["veredicto"],
            "estado_fidelidad": r["estado_fidelidad"], "cumple_largo": r["cumple_largo"],
            "palabras_capas": r["palabras_capas"], "cumple_largo_resumen": r["cumple_largo_resumen"],
        }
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
    sin_duplicados = _cargar_script("cotejo")._sin_duplicados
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
            cuerpo = stdin.read(n)
            framed = True
        else:
            texto = linea.strip()
            if not texto:
                continue
            cuerpo = texto
            framed = False
        try:
            msg = json.loads(cuerpo.decode("utf-8"), object_pairs_hook=sin_duplicados)
        except ValueError:
            resp = {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": "JSON inválido o con claves repetidas."}}
        else:
            if not isinstance(msg, dict):
                resp = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32600, "message": "Se esperaba un objeto JSON."}}
            else:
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
