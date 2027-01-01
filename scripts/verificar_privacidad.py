"""Detecta datos de contacto y rutas privadas sin imprimir el texto encontrado."""

from __future__ import annotations

import gzip
import re
import subprocess
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

CORREO = re.compile(r"(?<=[\w+%-])@([\w-]+(?:\.[\w-]+)*\.[a-z]{2,})\b", re.I)
RUTA = re.compile(
    r"/(?:Users|home|Volumes|private|var/folders|opt/homebrew)/|(?<![\w*.-])/tmp(?=/)"
    r"|\.t3(?=/)|/worktrees(?=/)|t3-[a-f0-9]{8}-[a-f0-9]{8,}", re.I
)
# El prefijo internacional admite teléfonos fijos y móviles. Sin prefijo,
# exigir agrupación o contexto fuera de los ejemplos para evitar cifras y fechas.
SEP = r"[\s().-]*"
INTERNACIONAL = re.compile(rf"(?<!\w)(?:\+|00)?56{SEP}[2-9](?:{SEP}\d){{8}}(?!\w)")
NACIONAL = re.compile(
    rf"(?<!\w)(?:[29][\s().-]+\d{{4}}|[2-9]\d[\s().-]+\d{{3}})[\s.-]+\d{{4}}\b"
    rf"|\b(?:tel[eé]fono|celular|fono|whatsapp|llamar al)\s*:?\s*[2-9](?:{SEP}\d){{8}}\b", re.I
)
CALLE = re.compile(
    r"\b(?i:calle|avenida|av\.|pasaje|pje\.|camino|plaza|alameda|oficina|depto)\s+"
    r"(?:(?:(?:[A-ZÁÉÍÓÚÑ][\w'’-]*|de|del|la|las|los|\d{1,2})\s+){0,5}"
    r"|(?:[a-záéíóúñ'’-]{3,}\s+){1,2}(?=\d{3,5}\b))"
    r"(?:[Nn][º°o.]?\s*|#)?\d{2,5}\b"
)
PORTAL = re.compile(r"\b[\w-]+\.(?:cl|com|org|net|io)\b", re.I)
NUEVE_DIGITOS = re.compile(r"(?<![\w.,])[2-9]\d{8}\b")


def detectar(texto: str, *, ejemplo: bool = False) -> set[str]:
    linea = unicodedata.normalize("NFKC", texto)
    if "\\u" in linea:
        linea = re.sub(r"\\u([a-fA-F0-9]{4})", lambda m: chr(int(m[1], 16)), linea)
    ruta = linea.replace("\\/", "/").replace("\\\\", "/").replace("\\", "/")
    hallazgos = set()
    if RUTA.search(ruta):
        hallazgos.add("ruta local")
    if "@" in linea and any(not m[1].lower().endswith(".invalid") for m in CORREO.finditer(linea)):
        hallazgos.add("correo")
    if (INTERNACIONAL.search(linea) or NACIONAL.search(linea)
            or (ejemplo and NUEVE_DIGITOS.search(linea))):
        hallazgos.add("teléfono")
    if CALLE.search(linea):
        hallazgos.add("dirección")
    if ejemplo and PORTAL.search(linea):
        hallazgos.add("dominio")
    return hallazgos


def revisar_archivo(ruta: Path, nombre: str) -> list[tuple[int, str]]:
    ejemplo = nombre.startswith(("datos/eval/", "arena/src/data/", "scripts/construir_bench"))
    abrir = gzip.open if ruta.suffix == ".gz" else open
    with abrir(ruta, "rt", encoding="utf-8") as archivo:
        return [(n, tipo) for n, linea in enumerate(archivo, 1)
                for tipo in sorted(detectar(linea, ejemplo=ejemplo))]


def main() -> int:
    nombres = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=RAIZ
    ).decode().split("\0")
    total = 0
    errores = 0
    for nombre in sorted(set(nombres)):
        ruta = RAIZ / nombre
        if not ruta.is_file() or ruta.is_symlink():
            continue
        total += 1
        for numero, tipo in revisar_archivo(ruta, nombre):
            print(f"{nombre}:{numero} ({tipo})")
            errores += 1
    print(f"{total} archivos revisados, {errores} alertas de privacidad.")
    return int(bool(errores))


if __name__ == "__main__":
    raise SystemExit(main())
