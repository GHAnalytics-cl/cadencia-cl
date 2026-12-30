"""Alcance literal de una cota simple sobre una cantidad no negativa sin redondeo."""

from __future__ import annotations

import argparse
import math
import re
import unicodedata

FORMAS = {
    ">=": "al menos",
    "<=": "como máximo",
    ">": "más de",
    "<": "menos de",
    "=": "exactamente",
}
ALIAS = {
    **{s: k for k, s in FORMAS.items()},
    **{s: s for s in FORMAS},
    "≥": ">=",
    "≤": "<=",
    "no menos de": ">=",
    "por lo menos": ">=",
    "como mínimo": ">=",
    "un mínimo de": ">=",
    "no más de": "<=",
    "a lo sumo": "<=",
    "un máximo de": "<=",
    "superior a": ">",
    "inferior a": "<",
    "": "=",
}
MODOS = ("conteo", "medida")


def normalizar(modo, op, n):
    if modo not in MODOS or op not in FORMAS or type(n) is not int or n < 0:
        raise ValueError(
            "Se requiere tipo de magnitud, relación y un entero no negativo"
        )
    if op == "<" and not n:
        raise ValueError("Una cantidad no negativa no puede ser menor que cero")
    if modo == "conteo":
        if op == "<":
            return "<=", n - 1
        if op == ">":
            return ">=", n + 1
    return op, n


def redactar(modo, op, n):
    op, n = normalizar(modo, op, n)
    return f"{FORMAS[op]} {n}"


def leer_cota(texto):
    s = " ".join(unicodedata.normalize("NFC", texto.casefold()).split())
    m = re.fullmatch(r"(?:(.*?)(?: |(?<=[<>=≥≤])))?(0|[1-9][0-9]*)\.?", s)
    if m and len(m[2]) <= 100 and (m[1] or "") in ALIAS:
        return ALIAS[m[1] or ""], int(m[2])
    return None


def intervalo(modo, op, n):
    """Cada extremo se ordena como (valor, ajuste) con -1 a la izquierda y +1 a la derecha."""
    op, n = normalizar(modo, op, n)
    if op == "=":
        return (n, 0), (n, 0)
    if op in (">", ">="):
        return (n, int(op == ">")), (math.inf, 0)
    return (0, 0), (n, -int(op == "<"))


def relacion(modo, hecho, salida):
    a, b = intervalo(modo, *hecho)
    p = leer_cota(salida)
    if p is None or p == ("<", 0):
        return "ilegible"
    c, d = intervalo(modo, *p)
    if (a, b) == (c, d):
        return "equivalente"
    if c > b or d < a:
        return "disjunta"
    if c <= a and d >= b:
        return "debil"
    if c >= a and d <= b:
        return "fuerte"
    return "parcial"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("modo", choices=MODOS)
    ap.add_argument("expresion", help="Por ejemplo, 'más de 20'")
    ap.add_argument("--propuesta")
    a = ap.parse_args()
    p = leer_cota(a.expresion)
    if not p:
        ap.error("Cota simple desconocida. No se admiten aproximaciones ni unidades.")
    try:
        print(redactar(a.modo, *p))
        if a.propuesta is not None:
            print(relacion(a.modo, p, a.propuesta))
    except ValueError as err:
        ap.error(str(err))


if __name__ == "__main__":
    main()
