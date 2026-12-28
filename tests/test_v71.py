"""El rango de un resumen nunca modifica el conteo ni el estilo del cuerpo."""
import json
import pytest
from cadencia_cl import mcp_server as mcp, revisar_cli

rv = revisar_cli._cargar_revisor()
CUERPO = "El instituto revisó las fichas que llegaron durante el mes."
RESUMEN = "El registro solo incluye fichas recibidas."
GENERO = "reportaje_datos"


@pytest.mark.parametrize("minimo,maximo,ok", [
    (None, None, None), (6, 6, True), (7, None, False), (None, 5, False), (5, 7, True)
])
def test_largo_resumen(minimo, maximo, ok):
    base = rv.revisar(CUERPO, genero=GENERO)
    r = rv.revisar(CUERPO, genero=GENERO, capas={"resumen": RESUMEN},
                   min_resumen=minimo, max_resumen=maximo)
    assert r["palabras_capas"] == {"resumen": 6}
    assert r["cumple_largo_resumen"] is ok
    for k in ("palabras", "nota", "cumple_largo", "estilo_aprobado", "estado_fidelidad"):
        assert r[k] == base[k]
    assert (r["veredicto"] == "CORREGIR") == (ok is False)


@pytest.mark.parametrize("minimo,maximo", [(5, 4), (-1, 7), (0, None), (None, False), ("6", None)])
def test_resumen_invalido(minimo, maximo):
    with pytest.raises(ValueError):
        rv.revisar(CUERPO, genero=GENERO, min_resumen=minimo, max_resumen=maximo)


def test_capa_exigida_y_limites_explicitos():
    with pytest.raises(ValueError):
        rv.revisar(CUERPO, genero="reportaje", max_resumen=20)
    r = rv.revisar(CUERPO, genero=GENERO, max_resumen=20)
    assert r["veredicto"] == "CORREGIR"
    assert r["bloqueantes"][0]["tipo"] == "largo_resumen"
    assert r["estado_fidelidad"] == "sin_verificar"


def test_cli_mcp_y_studio(tmp_path, capsys):
    t, c, html = (tmp_path / n for n in ("texto", "capas", "informe.html"))
    t.write_text(CUERPO)
    c.write_text(json.dumps({"resumen": RESUMEN}))
    args = [str(t), "--capas", str(c), "--genero", GENERO, "--max-resumen", "5",
            "--html", str(html), "--json"]
    assert revisar_cli.main(args) == 1
    r = json.loads(capsys.readouterr().out)
    assert "Resumen 6" in html.read_text() and "Resumen fuera de rango" in html.read_text()
    kw = dict(genero=GENERO, capas={"resumen": RESUMEN}, max_resumen=5)
    assert mcp.ejecutar_herramienta("revisar_texto", dict(kw, texto=CUERPO)) == r
    comp = mcp.ejecutar_herramienta("comparar_borradores", dict(kw, anterior=CUERPO, nuevo=CUERPO,
                                       capas_anteriores={"resumen": "El instituto revisó fichas."}))
    assert comp["recomendacion"] == "REVISAR"
    assert comp["palabras_capas_nuevas"]["resumen"] == 6
    assert comp["palabras_capas_anteriores"]["resumen"] == 4


def test_studio_sin_resumen_exigido(tmp_path):
    ruta = tmp_path / "reporte.html"
    r = mcp.ejecutar_herramienta("exportar_informe_html", {
        "texto": CUERPO, "genero": GENERO, "max_resumen": 45, "salida_html": str(ruta)})
    assert r["cumple_largo_resumen"] is False and r["veredicto"] == "CORREGIR"
    assert "Palabras por pieza · Resumen fuera de rango" in ruta.read_text()
