"""Integridad de la prueba externa y de su escrutinio."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("bench_v8", ROOT / "scripts/bench_v8.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_lecturas_y_vinculo_con_fuentes(bench):
    d = bench.BASE / "piloto-v8"
    casos = bench.leer(d / "pares.jsonl")
    dictamenes = bench.leer(d / "dictamenes.jsonl")
    assert len({c["pauta"] for c in casos.values()}) == len(casos) == 48
    assert len(dictamenes) == 96
    assert bench.lectores(casos, dictamenes)["pares"] == 48
    fila = next(iter(dictamenes.values()))
    fila["variante"] = "incorrecto" if fila["variante"] == "correcto" else "correcto"
    with pytest.raises(ValueError):
        bench.lectores(casos, dictamenes)


def test_desarrollo_sin_perder_precision(bench):
    datos = [c for origen in ("opus56", "neon4") for c in
             bench.leer(bench.BASE / f"transferencia_v7_{origen}.jsonl").values()]
    r = bench.evaluar(datos, bench._cargar_revisor())["resumen"]["total"]
    assert r["discriminados"] >= 24
    assert r["falsas_alarmas"] <= 2


def test_abstencion_no_cuenta_como_deteccion(bench):
    d = bench.BASE / "piloto-v8"
    pares = bench.leer(d / "pares.jsonl")
    lecturas = bench.leer(d / "dictamenes.jsonl")
    for fila in lecturas.values():
        for entrada in fila["dictamen"]["lecturas"]:
            entrada.update(veredicto="sin_respaldo", razon="No se puede resolver.", citas=[], correccion="")
    r = bench.lectores(pares, lecturas)
    assert r["detectados"] == r["discriminados"] == 0
    assert r["falsas_alarmas"] == 48
    assert r["abstenciones"] == {"correcto": 48, "incorrecto": 48}


def test_reportajes_requieren_las_mismas_pautas(bench, tmp_path):
    (tmp_path / "reportajes-v7.jsonl").write_text('{"id":"desconocido"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="incompletos"):
        bench.reportajes(bench._cargar_revisor(), tmp_path)
