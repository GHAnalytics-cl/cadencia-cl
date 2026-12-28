"""Pruebas de cobertura, largo, fidelidad y separación de capas del benchmark v7."""
import importlib.util
import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bench_v7", RAIZ / "scripts/bench_v7.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def _jsonl(path, filas):
    path.write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
    return path


def _caso(pid="a"):
    return {
        "id": pid, "categoria": "reportaje_datos", "dominio": "territorial",
        "user": "Escribe un cuerpo de 5 a 6 palabras. La tabla registra 105 siembras.",
        "restricciones": {"min_palabras": 3, "max_palabras": 9, "hechos_obligatorios": ["105 siembras"]},
        "comprension": [{"pregunta": "¿Qué falta?", "respuesta": "RESERVADO_JUEZ"}],
    }


def _salida(pid="a"):
    return {
        "id": pid, "output": "La tabla registra 105 siembras.",
        "titulo": "105 siembras", "bajada": "La tabla registra 105 siembras.",
        "grafico": "105 siembras", "resumen": "La tabla registra 105 siembras.",
    }


@pytest.mark.parametrize("lado", ["prompts", "salidas"])
def test_rechaza_duplicados_en_ambos_insumos(tmp_path, lado):
    p = _jsonl(tmp_path / "p", [_caso()] * (2 if lado == "prompts" else 1))
    s = _jsonl(tmp_path / "s", [_salida()] * (2 if lado == "salidas" else 1))
    with pytest.raises(ValueError, match="id duplicado: a"):
        bench.evaluar_lote(s, p)


def test_sin_interseccion_silenciosa(tmp_path):
    p = _jsonl(tmp_path / "p", [_caso(), _caso("omitida")])
    s = _jsonl(tmp_path / "s", [_salida(), _salida("sobra")])
    with pytest.raises(ValueError, match="omitida.*sobra"):
        bench.evaluar_lote(s, p)


@pytest.mark.parametrize("entrada", ["", '{"id":" "}', "[]", "{", '{"id":"a","id":"b"}'])
def test_lineas_defectuosas(tmp_path, entrada):
    p = tmp_path / "p"
    p.write_text(entrada, encoding="utf-8")
    with pytest.raises(ValueError, match="sin registros|id inválido|JSON inválido"):
        bench._indexar(p)


def test_rangos_historicos_y_formato():
    datos = bench._indexar(RAIZ / "datos/eval/skill/bench_v6_72.jsonl")
    assert len(datos) == 72
    assert sum(bench.rango_literal(p) is not None for p in datos.values()) == 51
    assert bench.rango_literal(datos["v6-reportaje-02"]) == (420, 550)
    assert bench.rango_literal(datos["v5-formato-01"]) is None
    assert bench.rango_literal(datos["v5-formato-02"]) is None
    assert bench.rango_literal(datos["ood-columna-01"]) is None


@pytest.mark.parametrize("rango", ["1.200 a 1.600", "1200 – 1600", "1.200—1.600", "1200 y 1600"])
def test_rango_cuerpo_ignora_otro_rango(rango):
    p = {**_caso(), "user": f"Resumen de 15 a 20 palabras. Cuerpo de {rango} palabras."}
    p["restricciones"]["formato_json"] = True  # El escritor entregó JSON, output ya es el cuerpo.
    assert bench.rango_literal(p) == (1200, 1600)


def test_cobertura_con_limites_decimales_y_miles():
    faltan = bench.hechos_faltantes(
        ["105", "105 centros", "1.105", "105,7", "Maule"],
        "La base informa 1.105 centros y 105,7 hectáreas.",
        {"bajada": "En el Maule."},
    )
    assert faltan == ["105", "105 centros"]


def test_largo_inclusivo_y_sin_mezclar_capas(tmp_path):
    p = _jsonl(tmp_path / "p", [_caso("breve"), _caso("justo"), _caso("largo")])
    s = _jsonl(tmp_path / "s", [
        {**_salida("largo"), "output": "La tabla registra 105 siembras en enero."},
        _salida("justo"),
        {**_salida("breve"), "output": "La tabla registra siembras."},
    ])
    r = bench.evaluar_lote(s, p)
    assert [x["palabras"] for x in r["filas"]] == [4, 5, 7]
    assert [x["cumple_largo_literal"] for x in r["filas"]] == [False, True, False]
    assert r["resumen"]["discrepancias_largo"] == 3
    assert r["por_genero"]["reportaje_datos"]["cumplen_largo_literal"] == 1
    assert r["por_dominio"]["territorial"]["n"] == 3
    assert "RESERVADO_JUEZ" not in json.dumps(r)


def test_fidelidad_capas_y_estilo_independientes(tmp_path):
    hecho = {"id": "conteo", "fuente": "Tabla 1", "capas": ["titulo"],
             "exigir": ["105 siembras"], "evitar": ["105 centros"]}
    p = _jsonl(tmp_path / "p", [{**_caso(i), "evidencia": {"hechos": [hecho]}} for i in ("a", "b")])
    s = _jsonl(tmp_path / "s", [_salida(), {**_salida("b"), "titulo": "105 centros"}])
    r = bench.evaluar_lote(s, p)
    a, b = r["filas"]
    assert a["nota_estilo"] == b["nota_estilo"]
    assert not a["alertas_fidelidad"]
    assert b["estado_fidelidad"] == "pendiente" and b["alertas_fidelidad"]
    assert r["resumen"]["alertas_fidelidad"] == len(b["alertas_fidelidad"])


def test_conserva_fallo_de_generacion_y_faltantes(tmp_path):
    p = _jsonl(tmp_path / "p", [_caso(), _caso("b")])
    s = _jsonl(tmp_path / "s", [
        {"id": "a", "output": "", "error_formato": "JSON inválido"},
        {"id": "b", "output": "La tabla registra 1105 siembras."},
    ])
    r = bench.evaluar_lote(s, p)
    a, b = r["filas"]
    assert a["veredicto"] == "CORREGIR" and a["nota_estilo"] is None
    assert b["hechos_faltantes_literales"] == ["105 siembras"]
    assert r["resumen"]["n"] == 2 and r["resumen"]["errores_formato"] == 1
    assert r["resumen"]["casos_con_capas_ausentes"] == 2


def test_cli_guarda_informe_reproducible(tmp_path, capsys):
    p = _jsonl(tmp_path / "p", [_caso()])
    s = _jsonl(tmp_path / "s", [_salida()])
    dest = tmp_path / "sub" / "informe.json"
    args = ["--prompts", str(p), "--salidas", str(s), "--salida", str(dest)]
    assert bench.main(args) == 0
    guardado = dest.read_bytes()
    informe = json.loads(guardado)
    assert informe["resumen"] == json.loads(capsys.readouterr().out)["resumen"]
    assert len(informe["filas"]) == 1
    assert bench.main(args) == 0 and guardado == dest.read_bytes()
    with pytest.raises(SystemExit):
        bench.main([*args[:-1], str(s)])


def test_aprobar_prosa_no_suple_una_capa_ni_un_hecho(tmp_path):
    casos = [_caso("sin-capa"), _caso("sin-hecho")]
    casos[1]["restricciones"]["hechos_obligatorios"].append("sector rural")
    p = _jsonl(tmp_path / "p", casos)
    s = _jsonl(tmp_path / "s", [{**_salida("sin-capa"), "titulo": ""}, _salida("sin-hecho")])
    r = bench.evaluar_lote(s, p)
    assert r["resumen"]["aprobados_revisor"] == 2
    assert r["resumen"]["cumplen_contrato"] == 0
    assert bench.hechos_faltantes(["105"], "−105 y 105:30.", {}) == ["105"]


def test_lectura_aislada_sin_clave_ni_autor(tmp_path):
    p = _jsonl(tmp_path / "p", [{**_caso(), "comprension": [{"pregunta": "¿Qué cuenta?", "respuesta": "CLAVE"}]}])
    s = _jsonl(tmp_path / "s", [{**_salida(), "modelo": "AUTOR", "resumen": "Versión corta."}])
    bench.preparar_lecturas(s, p, tmp_path)
    vistas = {k: json.loads((tmp_path / f"{k}.jsonl").read_text()) for k in ("portada", "breve", "completa")}
    assert vistas["breve"]["pieza"] == "Versión corta."
    assert vistas["portada"]["pieza"] == _salida()["titulo"] + "\n" + _salida()["bajada"]
    assert "Versión corta." in vistas["completa"]["pieza"]
    assert "CLAVE" not in str(vistas) and "AUTOR" not in str(vistas) and "Escribe" not in str(vistas)


@pytest.mark.parametrize("frase", ["resumen de 35 a 45 palabras", "resumen final de entre 35 y 45 palabras",
                                   "resumen breve entre 35–45 palabras"])
def test_rango_aislado_resumen(frase):
    p = dict(_caso(), user=f"Escribe un {frase}.")
    assert bench.rango_literal(p) is None
    assert bench.rango_resumen(p) == (35, 45)
    p["user"] += " Cuerpo de entre 500 y 600 palabras."
    assert bench.rango_literal(p) == (500, 600)


def test_benchmark_no_aprueba_resumen_largo(tmp_path):
    p = _jsonl(tmp_path / "p", [dict(_caso(), user="Cuerpo de 5 a 6 palabras y resumen de 1 a 3 palabras.")])
    s = _jsonl(tmp_path / "s", [_salida()])
    r = bench.evaluar_lote(s, p)
    assert r["resumen"]["cumplen_largo_literal"] == 1
    assert r["resumen"]["cumplen_largo_resumen"] == r["resumen"]["cumplen_contrato"] == 0
    assert r["filas"][0]["bloqueantes"] == ["largo_resumen"]


def test_banco_piloto_v71():
    from collections import Counter

    banco = bench._indexar(RAIZ / "datos/eval/skill/bench_v71_12.jsonl")
    assert set(banco) == {f"caso-{i:02}" for i in range(1, 13)}
    assert sorted(Counter(p["dominio"] for p in banco.values()).values()) == [4, 4, 4]
    for p in banco.values():
        assert bench.rango_literal(p) == (310, 400)
        assert bench.rango_resumen(p) == (35, 45)
        assert len(p["comprension"]) == 2
        for c in p["comprension"]:
            assert c["pregunta"] and c["respuesta"] and c["pregunta"] not in p["user"]
