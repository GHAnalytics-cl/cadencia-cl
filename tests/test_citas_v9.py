"""Mutaciones de referencias con pauta cerrada, sin red ni corpus privado."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from cadencia_cl.revisar_cli import _cargar_revisor

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "datos/eval/skill"


@pytest.fixture(scope="module")
def rv():
    return _cargar_revisor()


@pytest.fixture(scope="module")
def bench():
    spec = importlib.util.spec_from_file_location("bench_v6", RAIZ / "scripts/bench_v6.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _pautas():
    return {
        p["id"]: p
        for p in map(json.loads, (DATOS / "scenarios_v6_32.jsonl").read_text().splitlines())
        if p["categoria"] == "paper"
    }


@pytest.mark.parametrize("parentetica", [False, True], ids=["narrativa", "parentetica"])
def test_matriz_autores_por_anios_de_la_misma_pauta(rv, bench, parentetica):
    # Oráculo independiente del reconocedor. Las referencias vienen de la lista del encargo.
    pautas = _pautas()
    controles = cruces = 0
    for p in pautas.values():
        refs = p["restricciones"].get("citas_permitidas", [])
        if not refs:
            assert rv._revisar_citas_paper("Pérez (2020)", p["user"])[0]
            assert bench.auditar_paper("Pérez (2020)", p["user"])["n_citas_inventadas"] == 1
        for ref in refs:
            for otra in refs:
                cita = re.sub(r"\d{4}", re.search(r"\d{4}", otra)[0], ref)
                erronea = cita not in refs
                if parentetica:
                    autores, ano = cita[:-1].rsplit(" (", 1)
                    cita = f"(véase {autores.replace(' y ', ' & ')}, {ano}, p. 71)"
                controles += not erronea
                cruces += erronea
                problemas, bloqueantes = rv._revisar_citas_paper(cita, p["user"])
                auditoria = bench.auditar_paper(cita, p["user"], refs)
                assert len(problemas) == int(erronea), cita
                assert not bloqueantes  # Una sola cita no corroborada se revisa.
                assert auditoria["citas_detectadas"] == 1
                assert auditoria["n_citas_inventadas"] == int(erronea), cita
                assert bench.auditar_paper(cita, p["user"])["n_citas_inventadas"] == int(erronea)
    assert (len(pautas), controles, cruces) == (8, 16, 32)


@pytest.mark.parametrize(
    "pauta, texto",
    [
        ("García (2019) y Soto (2021)", "García (2021)"),
        ("García (2019) y Soto (2021)", "(Soto, 2019, p. 3)"),
        ("García (2019) y Soto (2019)", "(García & Soto, 2019)"),
        ("García y Soto (2019)", "Soto y García (2019)"),
        ("García y Soto (2019)", "García (2019)"),
        ("García et al. (2019)", "García (2019)"),
        ("García (2019)", "García et al. (2019)"),
        ("García (2019b)", "García (2019a)"),
        ("Cañete (2020)", "Canete (2020)"),
        ("Serie desde 2019 elaborada por García.", "(García, 2019)"),
        ("García (2019) comparó el año 2021.", "García (2021)"),
        ("García, Soto y Valle (2019)", "García, Cruz y Valle (2019)"),
        ("García Soto (2019)", "García y Soto (2019)"),
        ("López Peña (2019)", "Valdés Peña (2019)"),
        ("Banco Central de Chile (2019)", "(Banco Central de Chile, 2021)"),
        ("Rodríguez, P. y Díaz, M. (2020)", "Rodríguez y Leiva (2020)"),
    ],
)
def test_no_mezclar_atribuciones(rv, bench, pauta, texto):
    resultado = rv.revisar(texto, genero="paper", pauta=pauta)
    assert [p["subtipo"] for p in resultado["problemas"] if p["tipo"] == "cita_inventada"] == ["autor_ano"]
    assert bench.auditar_paper(texto, pauta)["n_citas_inventadas"] == 1


@pytest.mark.parametrize(
    "pauta, texto, n",
    [
        ("García y Soto (2019)", "(véase Garcia & Soto, 2019, pp. 14–15)", 1),
        ("García y Soto (2019)", "En Chile, García y Soto (2019) informan un alza.", 1),
        ("(García & Soto, 2019)", "García y Soto (2019, p. 27)", 1),
        ("Céspedes (2019a, 2019b)", "(Cespedes, 2019a, 2019b)", 2),
        ("(Pérez et al., 2018; Calderón, 2019)", "Perez et al. (2018) y Calderón (2019)", 2),
        ("Fuenzalida y Ruiz-Tagle (2017)", "(Fuenzalida & Ruiz-Tagle, 2017)", 1),
        ("García, Soto y Valle (2019)", "García et al. (2019)", 1),
        ("Referencias: Pérez, 2019; Cruz y Díaz, 2020.", "(Cruz y Díaz, 2020; Pérez, 2019)", 2),
        ("CEPAL (2021)", "(CEPAL, 2021)", 1),
        ("Banco Central de Chile (2020)", "(Banco Central de Chile, 2020)", 1),
        ("Banco Central (2019)", "El Banco Central (2019) comparó los datos.", 1),
        ("Rodríguez, P., y Díaz, J. (2021). Texto.", "Rodríguez y Díaz (2021)", 1),
        ("García Peñaloza (2019)", "(García Peñaloza, 2019)", 1),
        ("D'Angelo (2019)", "Según D’Angelo (2019)", 1),
        ("García (2019)", "Garci\u0301a (2019)", 1),
        ("De la Cruz (2019)", "(de la Cruz, 2019)", 1),
        ("Figueroa y Ruiz-Tagle (2020)", "Según Figueroa & Ruiz‑Tagle (2020)", 1),
        ("Valparaíso, 2019.", "Chile (2019) y Santiago (2019). (n = 2019) (Tabla, 2019).", 0),
        ("Datos de 2019.", "En la Región de Los Lagos (2019) se registraron alzas.", 0),
        ("Datos de 2019.", "Datos anuales (IPC 2019), (PIB, 2019) y (ARIMA 2019–2021).", 0),
    ],
)
def test_variantes_validas_y_no_citas(rv, bench, pauta, texto, n):
    assert rv._revisar_citas_paper(texto, pauta) == ([], [])
    auditoria = bench.auditar_paper(texto, pauta)
    assert auditoria["n_citas_inventadas"] == 0
    assert auditoria["citas_detectadas"] == n


def test_dos_grupos_con_mismo_primer_autor_y_ano_no_son_duplicados(rv, bench):
    pauta = "García y Soto (2020)"
    texto = "García y Vera (2020) y García y Ruiz (2020). Ver también (García & Vera, 2020)."
    problemas, bloqueantes = rv._revisar_citas_paper(texto, pauta)
    assert len(problemas) == 2
    assert [b["tipo"] for b in bloqueantes] == ["cita_inventada"]
    auditoria = bench.auditar_paper(texto, pauta)
    assert auditoria["citas_detectadas"] == auditoria["n_citas_inventadas"] == 2


def test_coincidencia_exacta_del_doi(rv, bench):
    pauta = "DOI 10.1234/AbcD. Artículo 10.4321/est(05)."
    texto = "https://doi.org/10.1234/abcd y (doi: 10.4321/est(05))."
    assert rv._revisar_citas_paper(texto, pauta) == ([], [])
    assert bench.auditar_paper(texto, pauta)["dois_inventados"] == []
    recortado = "DOI 10.1234/abc"
    assert rv._revisar_citas_paper(recortado, pauta)[1]
    assert bench.auditar_paper(recortado, pauta)["dois_inventados"] == ["10.1234/abc"]


def test_lista_explicita_de_citas(bench):
    pauta = "García (2019) aparece en la consigna solo como contraejemplo."
    assert bench.auditar_paper("García (2019)", pauta, [])["n_citas_inventadas"] == 1
    assert not bench.auditar_paper("Soto (2020)", pauta, ["Soto (2020)"])["citas_inventadas"]


def test_solo_paper_con_pauta_controla_citas(rv):
    for genero, pauta in [("columna", "García (2019)"), ("paper", None)]:
        r = rv.revisar("García (2020) afirma lo contrario.", genero=genero, pauta=pauta)
        assert not any(p["tipo"] == "cita_inventada" for p in r["problemas"])


def test_archivos_historicos_conservan_las_16_referencias(rv, bench):
    pautas = _pautas()
    for modelo in ("gemma4", "opus55"):
        for serie in ("bench6-{}-v5", "bench6-{}-v6", "bench61-{}-v61"):
            ruta = DATOS / (serie.format(modelo) + "-scen32/salidas.jsonl")
            _comprobar_serie(rv, bench, pautas, ruta)


def _comprobar_serie(rv, bench, pautas, ruta):
    textos = {x["id"]: x["output"] for x in map(json.loads, ruta.read_text().splitlines())}
    for caso, p in pautas.items():
        permitidas = p["restricciones"].get("citas_permitidas", [])
        r = bench.auditar_paper(textos[caso], p["user"], permitidas)
        assert r["citas_detectadas"] == len(permitidas), (ruta, caso)
        assert not r["citas_inventadas"] and not r["dois_inventados"]
        assert rv._revisar_citas_paper(textos[caso], p["user"]) == ([], [])


@pytest.mark.parametrize(
    "pauta,correcta,incorrecta",
    [
        (
            "Fundación del Cerro [FC] (2017). Fundación de la Costa [FL] (2018).",
            "La FC (2017) precisó la muestra.",
            "La FC (2018) precisó la muestra.",
        ),
        (
            "Dirección de Archivos y Museos [DAM] (2020).",
            "Las actas están disponibles (DAM, 2020).",
            "Las actas están disponibles (DA, 2020).",
        ),
        (
            "Banco de Datos (BDA) (2021a, 2021b).",
            "La base del Banco de Datos (2021a) coincide (BDA, 2021b).",
            "El BDA (2021c) discrepa.",
        ),
        ("De la Peña (2020). Peña (2019).", "(de la Peña, 2020)", "(Peña, 2020)"),
        ("Cruz del Mar y Díaz (2019)", "Cruz del Mar & Díaz (2019)", "Cruz Mar y Díaz (2019)"),
        (
            "Pino (2019).",
            "El informe de Pino (2019) usó registros.",
            "El informe de Pino (2020) usó registros.",
        ),
        ("Ramírez del Prado (2017).", "Ramírez del Prado (2017)", "Ramírez Prado (2017)"),
    ],
)
def test_siglas_vinculadas_particulas_y_nexos(rv, bench, pauta, correcta, incorrecta):
    assert rv._extraer_citas_autor_ano(correcta)
    assert not rv._revisar_citas_paper(correcta, pauta)[0]
    assert rv._revisar_citas_paper(incorrecta, pauta)[0]
    assert bench.auditar_paper(correcta, pauta)["n_citas_inventadas"] == 0
    assert bench.auditar_paper(incorrecta, pauta)["n_citas_inventadas"] == 1


@pytest.mark.parametrize("archivo,n", [("v9_citas", 36), ("v9_citas_control", 72)])
def test_regresion_sintetica_completa(rv, bench, archivo, n):
    pares = [json.loads(l) for l in (DATOS / (archivo + ".jsonl")).read_text().splitlines()]
    assert len(pares) == len({p["id"] for p in pares}) == n
    for p in pares:
        for lado in ("correcta", "incorrecta"):
            texto = p[lado]
            assert rv._extraer_citas_autor_ano(texto), p["id"]
            alertas, _ = rv._revisar_citas_paper(texto, p["pauta"])
            assert bool(alertas) == (lado == "incorrecta"), p["id"]
            a = bench.auditar_paper(texto, p["pauta"])
            assert bool(a["citas_inventadas"]) == bool(alertas), p["id"]


def test_preposicion_institucional_no_crea_coautoria(rv):
    pauta = "Fundación Lectura en Ruta [FLR] (2021). Soto (2021)."
    for texto in ("FLR (2021)", "Fundación Lectura en Ruta (2021)", "Pérez en Soto (2021)"):
        assert rv._extraer_citas_autor_ano(texto)
        assert rv._revisar_citas_paper(texto, pauta) == ([], [])
    assert rv._revisar_citas_paper("Fundación Lectura y Ruta (2021)", pauta)[0]
