"""Cotejo aritmético y distribución de la skill sin depender del laboratorio."""

import importlib.util
import itertools
import json
import operator
import random
import subprocess
import sys
from pathlib import Path

import pytest

from cadencia_cl.revisar_cli import _cargar_script

c = _cargar_script("cotas")
tasas = _cargar_script("contraste_tasas")


def test_alcance():
    assert c.relacion("conteo", (">", 20), "al menos 21") == "equivalente"
    assert c.relacion("medida", (">", 20), "al menos 21") == "fuerte"
    assert c.relacion("conteo", (">", 20), "más de 19") == "debil"
    assert c.relacion("medida", (">", 20), "como máximo 20") == "disjunta"
    assert c.relacion("conteo", (">", 20), "como máximo 21") == "parcial"
    assert c.relacion("conteo", ("<", 1), "exactamente 0") == "equivalente"
    assert c.relacion("medida", ("<", 1), "exactamente 0") == "fuerte"


@pytest.mark.parametrize("modo", c.MODOS)
def test_oraculo_exhaustivo(modo):
    op = {
        ">": operator.gt,
        "<": operator.lt,
        ">=": operator.ge,
        "<=": operator.le,
        "=": operator.eq,
    }

    def posibles(h):
        simbolo, n = h
        return {
            i / 2
            for i in range(0, 15, 2 if modo == "conteo" else 1)
            if op[simbolo](i / 2, n)
        }

    hechos = [h for h in itertools.product(c.FORMAS, range(6)) if h != ("<", 0)]
    for h, p in itertools.product(hechos, repeat=2):
        s, t = posibles(h), posibles(p)
        assert posibles(c.normalizar(modo, *h)) == s
        if s == t:
            marca = "equivalente"
        elif not s & t:
            marca = "disjunta"
        elif s < t:
            marca = "debil"
        elif t < s:
            marca = "fuerte"
        else:
            marca = "parcial"
        assert c.relacion(modo, h, f"{c.FORMAS[p[0]]} {p[1]}") == marca


def test_no_adivinar():
    for s in (
        "20 o más",
        "20 personas",
        "20,5",
        "20.00",
        "-2",
        "20 %",
        "20 aproximadamente",
        "al menos20",
        "001",
        "1e3",
        "20 25",
        "",
    ):
        assert c.leer_cota(s) is None
    assert c.leer_cota("  Como MÁXIMO  42. ") == ("<=", 42)
    assert c.leer_cota(">=21") == (">=", 21)
    assert c.leer_cota("≤ 8") == ("<=", 8)
    for p in (
        ("fechas", ">", 10),
        ("medida", "<", 0),
        ("medida", "=", False),
        ("medida", "=", 4.5),
    ):
        with pytest.raises(ValueError):
            c.normalizar(*p)


def test_cambio_de_orden_de_magnitud():
    assert c.leer_cota(c.redactar("conteo", ">", 999999999)) == (">=", 1000000000)


def datos(a=1, b=3, x=2, y=5):
    return {
        "objetivo": {"nombre": "mayo", "positivos": a, "total": b},
        "referencia": {"nombre": "abril", "positivos": x, "total": y},
    }


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("total", 0),
        ("total", 10**13),
        ("positivos", 4),
        ("positivos", True),
        ("positivos", "1"),
        ("nombre", ""),
        ("nombre", "abril"),
        ("nombre", "a\nb"),
    ],
)
def test_rechazar_datos_invalidos(campo, valor):
    ficha = datos()
    ficha["objetivo"][campo] = valor
    with pytest.raises(ValueError):
        tasas.calcular(ficha)


def test_diferencia_exacta_antes_del_redondeo():
    def decimas(a, b):
        entero, resto = divmod(abs(a) * 1000, b)
        return (-1 if a < 0 else 1) * (entero + (2 * resto >= b))

    rng = random.Random(1679)
    casos = [(1, 16, 1, 8), (0, 9, 0, 9), (1, 10**12, 0, 100), (1, 2000, 1, 1000)]
    for _ in range(1000):
        n, m = (rng.randint(1, 10**12) for _ in range(2))
        casos.append((rng.randint(0, n), n, rng.randint(0, m), m))
    for a, n, b, m in casos:
        r = tasas.calcular(datos(a, n, b, m))
        assert int(r["brecha_pp"].replace(",", "")) == decimas(a * m - b * n, n * m)
        assert int(r["objetivo"]["porcentaje"].replace(",", "")) == decimas(a, n)
        assert int(r["referencia"]["porcentaje"].replace(",", "")) == decimas(b, m)
        assert r["brecha_pp"] != "-0,0"
    assert tasas.calcular(datos(*casos[2]))["direccion"] == "mayor"
    assert "redondeo" in tasas.ficha(datos(*casos[2]))


def test_instalacion_aislada(tmp_path, monkeypatch):
    archivo = Path(__file__).resolve().parents[1] / "scripts/instalar_skill.py"
    spec = importlib.util.spec_from_file_location("instalar", archivo)
    inst = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inst)
    destino = inst.instalar_en(tmp_path)
    assert set(
        p.relative_to(destino) for p in destino.rglob("*") if p.is_file()
    ) == set(inst.archivos_requeridos())
    herramientas = destino / "scripts"
    for archivo, args, esperado in [
        ("cotas.py", ["medida", "más de 20", "--propuesta", "al menos 21"], "fuerte"),
        ("contraste_tasas.py", ["-"], "-6,7 puntos porcentuales"),
    ]:
        res = subprocess.run(
            [sys.executable, "-I", "-S", str(herramientas / archivo), *args],
            input=json.dumps(datos()),
            capture_output=True,
            text=True,
            check=True,
        )
        assert esperado in res.stdout

    def fallo(*args):
        raise OSError("sin espacio")

    monkeypatch.setattr(inst.shutil, "copy2", fallo)
    with pytest.raises(OSError):
        inst.instalar_en(tmp_path)
    assert not inst.verificar_skill(destino)
