"""Contratos de privacidad y trazabilidad de los ejemplos publicados."""

import gzip
import importlib
import json
from pathlib import Path

import pytest

from cadencia_cl.rutas import modelo_publicable, ruta_publicable

RAIZ = Path(__file__).resolve().parents[1]
EVAL = RAIZ / "datos/eval"
SKILL = EVAL / "skill"


@pytest.fixture
def script(monkeypatch):
    monkeypatch.syspath_prepend(str(RAIZ / "scripts"))
    return importlib.import_module


def leer(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))


def filas(ruta):
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l]


def test_guardia_detecta_variantes_y_omite_el_contenido(script, tmp_path, monkeypatch, capsys):
    guardia = script("verificar_privacidad")
    usuario = "persona_de_prueba"
    casos = [
        (usuario + r"\u0040example.org", "correo"),
        ("+56 (9) " + "0" * 4 + "-" + "0" * 4, "teléfono"),
        ("56" + "2" + "0" * 8, "teléfono"),
        ("9" + "0" * 8, "teléfono"),
        ("calle " + "Simulada 123", "dirección"),
        ("pasaje " + "los ejemplos 345", "dirección"),
        ("portal." + "example.com", "dominio"),
        ("/" + "Users/" + usuario, "ruta local"),
        ("C:\\" + "Users\\" + usuario, "ruta local"),
        ("t3-" + "a" * 8 + "-" + "f" * 16, "ruta local"),
    ]
    for texto, tipo in casos:
        assert tipo in guardia.detectar(texto, ejemplo=True)
    assert not guardia.detectar("correo@prueba.invalid, +XX X TEL-101 SIM-1001, calle Ejemplo DIR-101")
    with gzip.open(tmp_path / "caso.gz", "wt", encoding="utf-8") as archivo:
        archivo.write("primera línea\n" + casos[0][0])
    monkeypatch.setattr(guardia, "RAIZ", tmp_path)
    monkeypatch.setattr(guardia.subprocess, "check_output", lambda *a, **kw: b"caso.gz\0")
    assert guardia.main() == 1
    salida = capsys.readouterr().out
    assert "caso.gz:2 (correo)" in salida
    assert usuario not in salida


def test_fuentes_y_hechos_obligatorios(script):
    v5 = script("construir_bench_v5")
    v6 = script("construir_bench_v6")
    base = filas(SKILL / "torneo_24.jsonl")
    nuevos = filas(SKILL / "bench_v5_nuevos_16.jsonl")
    escenarios = filas(SKILL / "scenarios_v6_32.jsonl")
    assert nuevos == v5.NUEVOS_16
    assert escenarios == v6.ESCENARIOS_V6_32
    assert filas(SKILL / "bench_v5_40.jsonl") == base + nuevos
    assert filas(SKILL / "bench_v6_72.jsonl") == base + nuevos + escenarios

    rv = v5.cargar_revisor()
    pautas = filas(EVAL / "profesional_prompts.jsonl") + filas(EVAL / "ood_prompts.jsonl") + nuevos + escenarios
    hechos = [h for p in pautas for h in p["restricciones"].get("hechos_obligatorios", [])]
    assert sum("@" in h for h in hechos) == 6
    assert sum("TEL-" in h for h in hechos) == 4
    assert sum("DIR-" in h for h in hechos) == 8
    for p in pautas:
        for h in p["restricciones"].get("hechos_obligatorios", []):
            if "@" in h or "TEL-" in h or "DIR-" in h:
                assert h in p["user"]
                assert not rv.revisar_cobertura_pauta(h, h)["faltantes"]
                assert rv.revisar_cobertura_pauta("dato omitido", h)["faltantes"]


def test_corpus_arena_reproduce_pautas_y_respuestas():
    arena = leer(RAIZ / "arena/src/data/arena_corpus.json")
    pautas = {p["id"]: p for p in filas(SKILL / "bench_v5_40.jsonl")}
    for p in arena["prompts"]:
        assert p["user"] == pautas[p["id"]]["user"]
    for modelo in arena["modelos"]:
        mid = modelo["id"]
        salidas = {s["id"]: s for s in filas(SKILL / mid / "salidas.jsonl")}
        for pid in pautas:
            assert arena["respuestas"][pid][mid]["texto"] == salidas[pid]["output"]


def test_rutas_de_informes_y_generadores(script, tmp_path):
    assert modelo_publicable("catalogo/modelo", RAIZ) == "catalogo/modelo"
    assert modelo_publicable(str(tmp_path / "modelo"), RAIZ) == "externo/modelo"
    assert ruta_publicable(tmp_path / "externo.json", RAIZ) == "externo/externo.json"
    for ruta in SKILL.glob("*/bench_v[56]*.json"):
        informe = leer(ruta)
        for campo in ("salidas", "prompts"):
            ref = informe[campo]
            assert ref.startswith("datos/eval/") and (RAIZ / ref).is_file()
    _, fuente = script("consolidar_leaderboard_v5")._cargar_fast_detectgpt(None)
    assert fuente.startswith("docs/") and (RAIZ / fuente).is_file()
    for archivo in ("docs/leaderboard-v5.json", "arena/src/data/leaderboard.json"):
        assert leer(RAIZ / archivo)["fast_detectgpt_ref"]["fuente"] == fuente
    for version in ("bench_v5", "bench_v6"):
        informe = script(version).evaluar_lote(
            SKILL / "bench5-gemma4-v5/salidas.jsonl", SKILL / "bench_v5_nuevos_16.jsonl"
        )
        assert informe["salidas"] == "datos/eval/skill/bench5-gemma4-v5/salidas.jsonl"
        assert informe["prompts"] == "datos/eval/skill/bench_v5_nuevos_16.jsonl"


def test_paquetes_ciegos_conservan_las_referencias():
    pautas = {}
    for archivo in (EVAL / "profesional_prompts.jsonl", EVAL / "ood_prompts.jsonl", SKILL / "bench_v6_72.jsonl"):
        for p in filas(archivo):
            if any(marca in p["user"] for marca in ("DIR-", "TEL-", "BOL-", "@")):
                pautas[p["id"]] = p["user"]
    vistos = set()
    for paquete in (SKILL / "juicio").glob("*_paquete.jsonl"):
        casos = [r for r in filas(paquete) if r["id"] in pautas]
        if not casos:
            continue
        clave = leer(paquete.with_name(paquete.name.replace("_paquete.jsonl", "_clave.json")))
        textos = {}
        for lado in ("x", "y"):
            ruta = RAIZ / clave[lado]
            assert ruta.resolve().is_relative_to(RAIZ)
            textos[lado] = {r["id"]: r.get("output") or r.get("texto") for r in filas(ruta)}
        for caso in casos:
            pid = caso["id"]
            vistos.add(pid)
            assert caso["encargo_user"] == pautas[pid]
            for lado in ("A", "B"):
                assert caso[lado] == textos[clave["clave"][pid][lado]][pid]
    assert vistos == set(pautas)
