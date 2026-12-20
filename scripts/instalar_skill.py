"""Instalador multi-agente de la Skill `escritura-chilena-humana` y configuración MCP.

Copia la carpeta completa (`SKILL.md` + `scripts/revisar.py`) a los directorios de skills
locales detectados o solicitados (Agentes/Antigravity, Claude Code, Codex, Cursor) e imprime
la configuración lista para registrar el servidor MCP ``cadencia-mcp``.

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
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ORIGEN_SKILL = RAIZ / "skills" / "escritura-chilena-humana"

DESTINOS_CONOCIDOS = {
    "agents": Path.home() / ".agents" / "skills",
    "claude": Path.home() / ".claude" / "skills",
    "codex": Path.home() / ".codex" / "skills",
    "cursor": Path.home() / ".cursor" / "skills",
}


def instalar_en(destino_base: Path) -> Path:
    destino_base.mkdir(parents=True, exist_ok=True)
    objetivo = destino_base / "escritura-chilena-humana"
    if objetivo.is_symlink() or objetivo.is_file():
        objetivo.unlink()
    elif objetivo.exists():
        shutil.rmtree(objetivo)
    shutil.copytree(ORIGEN_SKILL, objetivo)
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
    ap = argparse.ArgumentParser(description="Instala escritura-chilena-humana en tus agentes locales.")
    ap.add_argument("--todos", action="store_true", help="Instala en todos los agentes cuyo directorio padre exista.")
    ap.add_argument("--agente", action="append", choices=sorted(DESTINOS_CONOCIDOS), help="Agente específico.")
    ap.add_argument("--destino", type=Path, help="Directorio de skills personalizado.")
    ap.add_argument("--imprimir-mcp", action="store_true", help="Imprime el bloque JSON para registrar cadencia-mcp.")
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
        print(f"Instalada Skill v5 en: {res}")

    if args.imprimir_mcp:
        print(json.dumps(config_mcp(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
