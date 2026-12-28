"""Contrato del conjunto de desarrollo de reportajes de datos, sin abrir la reserva."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest


RUTA = Path(__file__).resolve().parents[1] / "datos/eval/skill/bench_v7_desarrollo_12.jsonl"
PAUTAS = [json.loads(linea) for linea in RUTA.read_text(encoding="utf-8").splitlines()]
CAPAS = {"titulo", "bajada", "cuerpo", "grafico", "resumen"}


def test_desarrollo_composicion():
    assert [p["id"] for p in PAUTAS] == [f"v7-dev-{i:02d}" for i in range(1, 13)]
    assert Counter(p["dominio"] for p in PAUTAS) == {"legislativo": 4, "territorial": 4, "otros": 4}
    assert len({p["user"].split("?")[0] for p in PAUTAS}) == 12


@pytest.mark.parametrize("pauta", PAUTAS, ids=lambda p: p["id"])
def test_desarrollo_encargo_y_clave_de_lectura(pauta):
    assert pauta["categoria"] == "reportaje_datos"
    assert "ficticios" in pauta["system"]
    user = pauta["user"]
    assert "JSON" in user and CAPAS <= set(user.split())
    r = pauta["restricciones"]
    minimo, maximo = r["min_palabras"], r["max_palabras"]
    assert 160 <= minimo < maximo <= 300
    assert f"cuerpo de {minimo} a {maximo} palabras" in user

    clave = pauta["comprension"]
    assert len({x["pregunta"] for x in clave}) == len(clave) >= 3
    for x in clave:
        assert x["pregunta"].startswith("¿") and x["pregunta"].endswith("?")
        assert x["respuesta"].strip() and x["respuesta"] not in user


@pytest.mark.parametrize("pauta", PAUTAS, ids=lambda p: p["id"])
def test_desarrollo_evidencia_trazable(pauta):
    user = pauta["user"]
    fuentes = dict(re.findall(r"Fuente [12] \(ficticia\), ([^.]+)\. ([^\n]+)", user))
    hechos = pauta["evidencia"]["hechos"]
    assert len(fuentes) == 2 and fuentes.keys() == {h["fuente"] for h in hechos}
    assert len({h["id"] for h in hechos}) == len(hechos)
    exigencias = []
    for h in hechos:
        assert h["capas"] and set(h["capas"]) <= CAPAS
        assert h.get("exigir") or h.get("evitar")
        for frase in h.get("exigir", []):
            assert frase in fuentes[h["fuente"]]
            for capa in h["capas"]:
                assert f"En {capa} incluye literalmente «{frase}»." in user
                if capa == "cuerpo":
                    exigencias.append(frase)
        for error in h.get("evitar", []):
            assert error.strip() and error.casefold() not in user.casefold()
    assert len(exigencias) >= 2
    assert set(exigencias) == set(pauta["restricciones"]["hechos_obligatorios"])
