"""Regresiones editoriales de la ruta de investigación web."""
from pathlib import Path
import json

import pytest
from cadencia_cl.revisar_cli import _cargar_revisor


rv = _cargar_revisor()
BASE = Path(__file__).resolve().parents[1] / "datos/eval/skill"
TEXTO = "La oficina regional registró 46 viajes durante el invierno."


def revisar(texto=TEXTO, **kw):
    return rv.revisar(texto, genero="reportaje_datos", **kw)


def test_largo_del_cuerpo_independiente_del_estilo():
    sin = revisar()
    n = sin["palabras"]
    assert sin["cumple_largo"] is None and sin["estado_fidelidad"] == "sin_verificar"
    assert revisar(min_palabras=n, max_palabras=n, capas={"titulo": "Viajes en invierno"})["cumple_largo"]
    for restricciones in ({"max_palabras": n-1}, {"min_palabras": n+1}):
        r = revisar(**restricciones)
        assert r["nota"] == sin["nota"] and r["estilo_aprobado"]
        assert not r["cumple_largo"] and r["veredicto"] == "CORREGIR"
    with pytest.raises(ValueError):
        revisar(min_palabras=4, max_palabras=3)


@pytest.mark.parametrize("fuente,error", [
    ("El examen no detectó trazas en las muestras.", "El examen detectó trazas en las muestras."),
    ("La cifra subió en mayo.", "La cifra bajó en mayo."),
    ("El registro cuenta 40 hogares.", "El registro cuenta 40 personas."),
    ("La sala recibió 46 consultas y 29 reclamos.", "La sala recibió 29 consultas y 46 reclamos."),
])
def test_cambio_de_sentido_impide_aprobar_aunque_la_nota_sea_alta(fuente, error):
    assert revisar(fuente, pauta=fuente)["estado_fidelidad"] == "sin_alertas"
    r = revisar(error, pauta=fuente)
    assert r["estado_fidelidad"] == "pendiente" and r["veredicto"] == "CORREGIR"
    assert r["estilo_aprobado"] and r["alertas_fidelidad"][0]["fuente"] == fuente


def test_cifra_no_en_pauta_separa_estilo_y_fidelidad():
    r = revisar(pauta=TEXTO.replace("46", "92"))
    assert r["nota"] == revisar(pauta=TEXTO)["nota"]
    assert r["veredicto"] == "CORREGIR"
    assert rv.revisar(TEXTO, genero="reportaje", pauta=TEXTO.replace("46", "92"))["veredicto"] == "APROBADO"


def test_piloto_y_mutaciones_de_todas_las_reglas():
    piezas = {s["id"]: {"cuerpo": s["output"], **{k: s[k] for k in ("titulo", "bajada", "resumen", "grafico")}}
              for archivo in BASE.glob("piloto-v7-*/salidas.jsonl")
              for s in map(json.loads, archivo.read_text(encoding="utf-8").splitlines())}
    assert len(piezas) == 12
    for pauta in map(json.loads, (BASE / "bench_v7_desarrollo_12.jsonl").read_text(encoding="utf-8").splitlines()):
        textos = piezas[pauta["id"]]
        ev = pauta["evidencia"]
        assert rv._contrastar_evidencia(ev, textos) == []
        for h in ev["hechos"]:
            for capa in h["capas"]:
                for tipo in ("exigir", "evitar"):
                    for frase in h.get(tipo, []):
                        cambio = "Sin información." if tipo == "exigir" else textos[capa] + " " + frase
                        errores = rv._contrastar_evidencia(ev, {**textos, capa: cambio})
                        assert any(a["hecho"] == h["id"] and a["capa"] == capa and a["fragmento"] == frase
                                   and a["fuente"] == h["fuente"] for a in errores)


def test_correccion_del_resumen_no_confunde_el_total_con_el_resto():
    original = json.loads((BASE / "piloto-v7-neon4/salidas.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    corregido = json.loads((BASE / "lectura-v7/correccion.json").read_text(encoding="utf-8"))
    assert original["id"] == corregido["id"]
    # Regla editorial explícita posterior al piloto. No entra en la medición inicial.
    ev = {"hechos": [{"id": "subconjunto", "fuente": corregido["fuente"], "capas": ["resumen", "grafico"],
                      "exigir": ["resto"], "evitar": ["980 audios con viento"]}]}
    for pieza, estado in [(original, "pendiente"), (corregido, "sin_alertas")]:
        r = revisar(original["output"], evidencia=ev, capas={k: pieza[k] for k in ("grafico", "resumen")})
        assert r["estado_fidelidad"] == estado
