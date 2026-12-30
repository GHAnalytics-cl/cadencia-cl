"""Dos proporciones simples observadas y su diferencia, sin estimar incertidumbre ni causalidad.

Acepta un archivo JSON o la entrada estándar. Cada uno de los campos objetivo y
referencia debe tener nombre, positivos y total. No sirve para datos ponderados,
tiempo de exposición, regresiones ni proporciones ajustadas.
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, localcontext
from pathlib import Path

MAXIMO = 10**12


def _grupo(datos, clave):
    d = datos.get(clave)
    if not isinstance(d, dict):
        raise TypeError(f"Se requiere el grupo {clave}")
    p, n, t = d.get("positivos"), d.get("total"), d.get("nombre")
    if type(p) is not int or type(n) is not int or not 0 <= p <= n or not 0 < n <= MAXIMO:
        raise ValueError(f"Recuento o denominador inválido en {clave}")
    if (
        not isinstance(t, str)
        or not t.strip()
        or len(t) > 160
        or any(unicodedata.category(c).startswith("C") for c in t)
    ):
        raise ValueError(f"Falta una etiqueta válida para {clave}")
    return " ".join(unicodedata.normalize("NFC", t).split()), p, n


def _numero(num, den):
    # El mayor producto de dos denominadores tiene 25 cifras. La precisión de
    # trabajo excede ampliamente la necesaria para decidir el redondeo a décimas.
    with localcontext() as ctx:
        ctx.prec = 60
        v = (Decimal(num * 100) / Decimal(den)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if not v:
        v = abs(v)
    return format(v, ".1f").replace(".", ",")


def calcular(datos):
    """La resta usa los productos cruzados exactos y luego se redondea una vez."""
    if not isinstance(datos, dict):
        raise TypeError("Se requiere una ficha de dos grupos")
    x, a, b = _grupo(datos, "objetivo")
    y, c, d = _grupo(datos, "referencia")
    if x.casefold() == y.casefold():
        raise ValueError("Los dos grupos deben poder distinguirse por su nombre")
    num = a * d - c * b
    return {
        "objetivo": {"nombre": x, "positivos": a, "total": b, "porcentaje": _numero(a, b)},
        "referencia": {"nombre": y, "positivos": c, "total": d, "porcentaje": _numero(c, d)},
        "brecha_pp": _numero(num, b * d),
        "direccion": "igual" if num == 0 else "mayor" if num > 0 else "menor",
    }


def ficha(datos):
    """Aporta cifras al redactor. No añade interpretaciones a los datos recibidos."""
    res = calcular(datos)
    a, b = res["objetivo"], res["referencia"]
    v = res["brecha_pp"]
    delta = f"+{v}" if not v.startswith("-") and v != "0,0" else v
    if v == "0,0" and res["direccion"] != "igual":
        delta += " (redondeo, la diferencia exacta no es cero)"
    return "\n".join(
        (
            f"Grupo objetivo «{a['nombre']}», {a['positivos']} de {a['total']} ({a['porcentaje']} %).",
            f"Referencia «{b['nombre']}», {b['positivos']} de {b['total']} ({b['porcentaje']} %).",
            f"Diferencia de «{a['nombre']}» menos «{b['nombre']}», {delta} puntos porcentuales.",
        )
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archivo", nargs="?", type=Path)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    try:
        t = (
            sys.stdin.read()
            if a.archivo is None or str(a.archivo) == "-"
            else a.archivo.read_text(encoding="utf-8")
        )
        datos = json.loads(t)
        print(json.dumps(calcular(datos), ensure_ascii=False) if a.json else ficha(datos))
    except (OSError, TypeError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
