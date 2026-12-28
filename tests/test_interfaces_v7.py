"""Contrato de v7 en MCP, cadencia-revisar y Studio."""

import json

import pytest

from cadencia_cl import mcp_server as mcp, revisar_cli, studio_html


TEXTO = "En julio, la cooperativa registró 38 viajes entre las dos comunas."
EVIDENCIA = {"hechos": [{
    "id": "viajes", "fuente": "Registro de julio", "capas": ["cuerpo", "titulo"],
    "exigir": ["38 viajes"], "evitar": ["38 pasajeros"],
}]}
BUENO = {"titulo": "La cooperativa hizo 38 viajes"}
MALO = {"titulo": "La cooperativa trasladó a 38 pasajeros"}


def _args(capas):
    return {"texto": TEXTO, "evidencia": EVIDENCIA, "genero": "reportaje_datos", "capas": capas}


def test_contrato_mcp_v7():
    for t in mcp.TOOLS_SCHEMA:
        if t["name"] in {"revisar_texto", "verificar_pauta", "comparar_borradores", "exportar_informe_html"}:
            props = t["inputSchema"]["properties"]
            assert "reportaje_datos" in props["genero"]["enum"]
            assert set(props["capas"]["properties"]) == {"titulo", "bajada", "grafico", "resumen"}
            assert "hechos" in props["evidencia"]["required"]
    uri = mcp.URI_REFERENCIAS + "reportaje_datos.md"
    msg = mcp.manejar_mensaje({"method": "resources/read", "id": 8, "params": {"uri": uri}})
    assert msg["result"]["contents"][0]["text"].strip()


def test_mcp_fidelidad_por_capa_y_error_en_json_rpc():
    r = mcp.ejecutar_herramienta("verificar_pauta", _args(BUENO))
    assert r["estado_fidelidad"] == "sin_alertas" and not r["alertas"]
    r = mcp.ejecutar_herramienta("verificar_pauta", _args(MALO))
    assert r["veredicto_fidelidad"] == "REVISAR"
    assert r["estado_fidelidad"] == "pendiente"
    assert any(a["capa"] == "titulo" for a in r["alertas"])
    for args in ({"texto": TEXTO}, _args({"titulo": 123}), {**_args(BUENO), "evidencia": {"hechos": [{}]}}):
        msg = mcp.manejar_mensaje({
            "method": "tools/call", "id": 9, "params": {"name": "verificar_pauta", "arguments": args},
        })
        assert msg["result"]["isError"]


def test_mcp_compara_mismo_cuerpo_con_titulos_distintos():
    args = {"anterior": TEXTO, "nuevo": TEXTO, "genero": "reportaje_datos", "evidencia": EVIDENCIA}
    r = mcp.ejecutar_herramienta("comparar_borradores", {**args, "capas_anteriores": BUENO, "capas": MALO})
    assert r["fidelidad_anterior"] == "sin_alertas" and r["fidelidad_nueva"] == "pendiente"
    assert r["recomendacion"] == "REVISAR" and r["alertas_nuevas"]
    s = mcp.ejecutar_herramienta("comparar_borradores", {**args, "capas_anteriores": MALO, "capas": BUENO})
    assert s["alertas_anteriores"] == r["alertas_nuevas"]
    assert s["recomendacion"] == "USAR_NUEVO"


def test_mcp_no_revierte_correccion_por_baja_de_nota():
    anterior = {"nota": 97, "estado_fidelidad": "pendiente"}
    nuevo = {
        "nota": 89, "estado_fidelidad": "sin_alertas", "estilo_aprobado": True,
        "cumple_largo": True, "bloqueantes": [],
    }
    assert mcp._recomendacion(anterior, nuevo) == "USAR_NUEVO"
    assert mcp._recomendacion(anterior, {**nuevo, "cumple_largo": False}) == "REVISAR"
    assert mcp._recomendacion(anterior, {**nuevo, "bloqueantes": ["error"]}) == "REVISAR"


def test_cli_html_mismo_diagnostico_que_json(tmp_path, capsys):
    cuerpo, ev, capas, html = [tmp_path / f for f in ("cuerpo.txt", "ev.json", "capas.json", "informe.html")]
    cuerpo.write_text(TEXTO, encoding="utf-8")
    ev.write_text(json.dumps(EVIDENCIA), encoding="utf-8")
    capas.write_text(json.dumps(MALO), encoding="utf-8")
    args = [str(cuerpo), "--genero", "reportaje_datos", "--evidencia", str(ev), "--capas", str(capas), "--json"]
    assert revisar_cli.main(args) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["veredicto"] == "CORREGIR" and r["estado_fidelidad"] == "pendiente"
    assert revisar_cli.main([*args, f"--html={html}"]) == 1
    assert json.loads(capsys.readouterr().out) == r
    visible = html.read_text(encoding="utf-8").split("<details>")[0]
    assert "Pendiente de revisión" in visible and "titulo" in visible


def test_mcp_exporta_comparacion(tmp_path):
    html = tmp_path / "studio.html"
    args = {**_args(BUENO), "salida_html": str(html), "texto_anterior": TEXTO, "capas_anteriores": MALO}
    r = mcp.ejecutar_herramienta("exportar_informe_html", args)
    assert r["estado_fidelidad"] == "sin_alertas"
    visible = html.read_text(encoding="utf-8").split("<details>")[0]
    assert "Sin alertas" in visible and "Alertas de fidelidad" in visible
    assert "→ 0" in visible


def test_html_escapa_alertas_y_expone_ausencia_de_pauta():
    rv = revisar_cli._cargar_revisor()
    r = rv.revisar(TEXTO, genero="reportaje_datos")
    assert "Sin verificar" in studio_html.generar_html_informe(TEXTO, r, rv)
    valor = "<img src=x>"
    r.update(estado_fidelidad="pendiente", alertas_fidelidad=[{
        k: valor for k in ("tipo", "capa", "linea", "fragmento", "consejo", "fuente")
    }])
    informe = studio_html.generar_html_informe(TEXTO, r, rv)
    assert valor not in informe
    assert "&lt;img src=x&gt;" in informe.split("<details>")[0]


def test_cli_rechaza_html_sin_ruta():
    with pytest.raises(SystemExit) as error:
        revisar_cli.main(["-", "--html"])
    assert error.value.code == 2


def test_mcp_no_confunde_miles_decimales_horas_o_signos():
    args = {
        "genero": "reportaje_datos", "texto": "Se revisó el informe.",
        "evidencia": {"hechos": [{"id": "n", "fuente": "tabla", "exigir": ["105"]}]},
    }
    for otro in ["1.105", "105,8", "105.000", "2:105", "105:30", "1105", "1056", "−105"]:
        r = mcp.ejecutar_herramienta("verificar_pauta", {**args, "texto": f"La cifra es {otro}."})
        assert "evidencia_omitida" in {a["tipo"] for a in r["alertas"]}, otro
    r = mcp.ejecutar_herramienta("verificar_pauta", {**args, "texto": "La cifra es 105."})
    assert r["estado_fidelidad"] == "sin_alertas"


def test_mcp_normaliza_frases_y_no_asume_capa_ausente():
    hecho = {"id": "fruta", "fuente": "Control", "exigir": ["85 peras en el camión"]}
    args = {
        "genero": "reportaje_datos", "texto": "Había 85 PERAS   en el camio\u0301n.",
        "evidencia": {"hechos": [hecho]},
    }
    r = mcp.ejecutar_herramienta("verificar_pauta", args)
    assert not r["alertas"]
    solo_evitar = {"id": "nota", "fuente": "Control", "capas": ["resumen"], "evitar": ["sin peras"]}
    r = mcp.ejecutar_herramienta("verificar_pauta", {**args, "evidencia": {"hechos": [solo_evitar]}})
    assert r["estado_fidelidad"] == "pendiente"
    assert any(a["capa"] == "resumen" and a["tipo"] == "evidencia_omitida" for a in r["alertas"])


def test_mcp_detecta_contratos_invalidos():
    hecho = EVIDENCIA["hechos"][0]
    for hechos in (
        [], [hecho, hecho], [{**hecho, "fuente": ""}], [{**hecho, "exijir": ["otra"]}],
        [{**hecho, "capas": ["titulo", "titulo"]}], [{**hecho, "capas": [[]]}],
        [{**hecho, "evitar": ["38 VIAJES"]}], [{**hecho, "evitar": [], "exigir": []}],
    ):
        with pytest.raises(ValueError):
            mcp.ejecutar_herramienta("revisar_texto", {**_args(BUENO), "evidencia": {"hechos": hechos}})


def test_preparar_cotejo_no_resuelve_ni_filtra_metadatos():
    args = {**_args(MALO), "pauta": "El conteo fue de 38 viajes.", "autor": "SECRETO"}
    r = mcp.ejecutar_herramienta("preparar_cotejo", args)
    assert r["estado"] == "pendiente_de_lectura"
    assert r["fuente"] == args["pauta"]
    assert {p["capa"]: p["texto"] for p in r["piezas"]} == {"cuerpo": TEXTO, **MALO}
    assert "SECRETO" not in str(r) and "evitar" not in str(r) and "nota" not in r
    for entrada in ({"texto": ""}, {"pauta": " "}, {"capas": {"cuerpo": "otra versión"}}):
        with pytest.raises(ValueError):
            mcp.ejecutar_herramienta("preparar_cotejo", {**args, **entrada})
