"""Instalador multi-agente de la Skill `escritura-chilena-humana` (v8) y configuración MCP.

Copia los archivos publicados (`SKILL.md` núcleo + `references/<escenario>.md` + cuatro scripts editoriales)
a los directorios de skills locales detectados o solicitados (Agentes/Antigravity, Claude Code,
Codex, Cursor), verifica que la copia quedó íntegra e imprime la configuración lista para
registrar el servidor MCP ``cadencia-mcp``.

Uso::

    python3 scripts/instalar_skill.py --todos
    python3 scripts/instalar_skill.py --destino ~/.agents/skills
    python3 scripts/instalar_skill.py --imprimir-mcp
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ORIGEN_SKILL = RAIZ / "skills" / "escritura-chilena-humana"
VERSION_SKILL = "v8.2"

# Módulos por escenario que el núcleo SKILL.md v8 enruta (ver tabla "Router de escenarios").
REFERENCIAS_V8 = (
    "noticia.md",
    "reportaje.md",
    "reportaje_datos.md",
    "opinion.md",
    "linkedin.md",
    "x.md",
    "paper.md",
    "ejecutivo.md",
    "conversacion.md",
    "guion.md",
    "guion_real.md",
)

DESTINOS_CONOCIDOS = {
    "agents": Path.home() / ".agents" / "skills",
    "claude": Path.home() / ".claude" / "skills",
    "codex": Path.home() / ".codex" / "skills",
    "cursor": Path.home() / ".cursor" / "skills",
}


def archivos_requeridos() -> list[Path]:
    """Rutas relativas que toda instalación v8 debe contener."""
    return [
        Path("SKILL.md"),
        Path("scripts") / "revisar.py",
        Path("scripts") / "cotejo.py",
        Path("scripts/cotas.py"),
        Path("scripts/contraste_tasas.py"),
    ] + [Path("references") / r for r in REFERENCIAS_V8]


def verificar_skill(carpeta: Path) -> list[str]:
    """Devuelve la lista de archivos requeridos ausentes o vacíos en `carpeta` (vacía = OK)."""
    faltan = []
    for rel in archivos_requeridos():
        ruta = carpeta / rel
        if not ruta.is_file() or ruta.stat().st_size == 0:
            faltan.append(str(rel))
    return faltan


def instalar_en(destino_base: Path) -> Path:
    faltan_origen = verificar_skill(ORIGEN_SKILL)
    if faltan_origen:
        raise FileNotFoundError(
            f"La Skill de origen está incompleta: faltan {faltan_origen}"
        )
    destino_base.mkdir(parents=True, exist_ok=True)
    objetivo = destino_base / "escritura-chilena-humana"
    if objetivo.resolve() == ORIGEN_SKILL.resolve() and not objetivo.is_symlink():
        raise ValueError("El destino coincide con la fuente de la skill")
    # Preparar una copia comprobada antes de tocar la versión en uso.
    with tempfile.TemporaryDirectory(dir=destino_base, prefix=".cadencia-") as tmp:
        nueva = Path(tmp) / "nueva"
        for rel in archivos_requeridos():
            (nueva / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ORIGEN_SKILL / rel, nueva / rel)
        faltan = verificar_skill(nueva)
        if faltan:
            raise RuntimeError(f"Copia incompleta en {nueva}: faltan {faltan}")
        anterior = Path(tmp) / "anterior"
        if objetivo.exists() or objetivo.is_symlink():
            objetivo.rename(anterior)
        try:
            nueva.rename(objetivo)
        except OSError:
            if anterior.exists() or anterior.is_symlink():
                anterior.rename(objetivo)
            raise
    return objetivo


def config_mcp() -> dict:
    return {
        "mcpServers": {
            "cadencia-cl": {
                "command": sys.executable,
                "args": ["-m", "cadencia_cl.mcp_server"],
                "env": {"PYTHONPATH": str(RAIZ / "src")},
            }
        }
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Instala escritura-chilena-humana v8 en tus agentes locales."
    )
    ap.add_argument(
        "--todos",
        action="store_true",
        help="Instala en todos los agentes cuyo directorio padre exista.",
    )
    ap.add_argument(
        "--agente",
        action="append",
        choices=sorted(DESTINOS_CONOCIDOS),
        help="Agente específico.",
    )
    ap.add_argument("--destino", type=Path, help="Directorio de skills personalizado.")
    ap.add_argument(
        "--imprimir-mcp",
        action="store_true",
        help="Imprime el bloque JSON para registrar cadencia-mcp.",
    )
    args = ap.parse_args(argv)

    objetivos: list[Path] = []
    if args.destino:
        objetivos.append(args.destino.expanduser())
    if args.agente:
        objetivos.extend(DESTINOS_CONOCIDOS[a] for a in args.agente)
    if args.todos or (not objetivos and not args.imprimir_mcp):
        for nombre, ruta in DESTINOS_CONOCIDOS.items():
            if ruta.parent.exists() or nombre == "agents":
                objetivos.append(ruta)

    for dest in dict.fromkeys(objetivos):
        res = instalar_en(dest)
        n_refs = len(list((res / "references").glob("*.md")))
        print(
            f"Instalada Skill {VERSION_SKILL} en: {res} (SKILL.md + {n_refs} módulos en references/ + 4 scripts editoriales)"
        )

    if args.imprimir_mcp:
        print(json.dumps(config_mcp(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
