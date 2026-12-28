"""Casos sintéticos para el cotejo independiente y su CLI sin dependencias."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/escritura-chilena-humana/scripts/cotejo.py"
spec = importlib.util.spec_from_file_location("cotejo", SCRIPT)
cotejo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cotejo)

TEXTO = "Hubo 38 viajes."
PAUTA = "El registro contó 38 viajes en julio."
CAPAS = {"titulo": "38 viajes", "grafico": "Viajes en julio"}


def dictamen():
    modelo = cotejo.preparar(TEXTO, PAUTA, CAPAS)["modelo_dictamen"]
    for lectura in modelo["lecturas"]:
        lectura.update(veredicto="respaldada", citas=["38 viajes en julio"],
                       razon="Conserva la unidad y el periodo del registro.")
    return modelo


def validar(respuesta):
    return cotejo.validar(TEXTO, PAUTA, CAPAS, respuesta)


def test_unidades_por_capa_con_posiciones_exactas():
    cuerpo = ('  La Dra. C. Díaz viajó a EE. UU. en marzo.  «Pagó $1.200,50.»\r\n'
              '\r\nEl IPC subió 3.5 puntos. ¿Cuándo?\n\tSegún el art. 2 de la ley  \n')
    capas = {"titulo": "En EE.UU. subió el IPC", "bajada": "Fue a EE. UU. Volvió ayer.",
             "grafico": "N.º de viajes\nEnero", "resumen": "Se reunió con RR. HH. hoy."}
    encargo = cotejo.preparar(cuerpo, PAUTA, capas)
    assert encargo["estado"] == "pendiente_de_lectura"
    assert encargo["fuente"] == PAUTA
    piezas = {p["capa"]: p["texto"] for p in encargo["piezas"]}
    assert piezas == {"cuerpo": cuerpo, **capas}
    assert [(u["id"], u["texto"]) for u in encargo["unidades"]] == [
        ("cuerpo:1", "La Dra. C. Díaz viajó a EE. UU. en marzo."),
        ("cuerpo:2", "«Pagó $1.200,50.»"), ("cuerpo:3", "El IPC subió 3.5 puntos."),
        ("cuerpo:4", "¿Cuándo?"), ("cuerpo:5", "Según el art. 2 de la ley"),
        ("titulo:1", capas["titulo"]), ("bajada:1", "Fue a EE. UU."), ("bajada:2", "Volvió ayer."),
        ("grafico:1", "N.º de viajes"), ("grafico:2", "Enero"), ("resumen:1", capas["resumen"]),
    ]
    for u in encargo["unidades"]:
        assert piezas[u["capa"]][u["inicio"]:u["fin"]] == u["texto"]
    modelo = encargo["modelo_dictamen"]
    assert modelo["huella"] == encargo["huella"]
    assert [l["id"] for l in modelo["lecturas"]] == [u["id"] for u in encargo["unidades"]]
    with pytest.raises(ValueError):
        cotejo.validar(cuerpo, PAUTA, capas, modelo)


def test_abreviaciones_y_unidades_repetidas():
    hora = "Salió a las 8 a. m. de la oficina y volvió a las 6 p. m."
    demora = "En oct. de 2018 tardaba 20 min. en llegar."
    encargo = cotejo.preparar(f"{hora} {demora} {demora}", PAUTA)
    assert [u["texto"] for u in encargo["unidades"]] == [hora, demora, demora]
    assert [u["id"] for u in encargo["unidades"]] == ["cuerpo:1", "cuerpo:2", "cuerpo:3"]


@pytest.mark.parametrize("texto,pauta,capas", [
    (" ", PAUTA, None), (True, PAUTA, None), (TEXTO, [], None), (TEXTO, "\n", None),
    (TEXTO, PAUTA, []), (TEXTO, PAUTA, {"cuerpo": TEXTO}), (TEXTO, PAUTA, {"autor": "X"}),
    (TEXTO, PAUTA, {"titulo": 38}), (TEXTO, PAUTA, {"resumen": " "}),
])
def test_insumos_invalidos(texto, pauta, capas):
    with pytest.raises(ValueError):
        cotejo.preparar(texto, pauta, capas)


def test_huella_vincula_piezas_y_fuente_sin_depender_del_orden():
    d = dictamen()
    d["lecturas"].reverse()
    informe = cotejo.validar(TEXTO, PAUTA, dict(reversed(CAPAS.items())), d)
    assert informe["estado"] == "sin_objeciones"
    assert informe["pendientes"] == []
    assert informe["conteo"]["respaldada"] == 3
    assert "editor" in informe["alcance"]
    for insumos in [(TEXTO + "\n", PAUTA, CAPAS), (TEXTO, PAUTA + " ", CAPAS),
                    (TEXTO, PAUTA, {**CAPAS, "titulo": "38 pasajeros"}), (TEXTO, PAUTA, None)]:
        with pytest.raises(ValueError, match="huella"):
            cotejo.validar(*insumos, d)


@pytest.mark.parametrize("cambio", [
    {"veredicto": "problema", "razon": "Confunde la unidad.", "correccion": "Usa viajes en vez de pasajeros."},
    {"veredicto": "sin_respaldo", "razon": "Falta el número de pasajeros.", "citas": []},
])
def test_un_titulo_observado_o_sin_respaldo_deja_pendiente_el_conjunto(cambio):
    capas = {**CAPAS, "titulo": "38 pasajeros"}
    d = dictamen()
    d["huella"] = cotejo.preparar(TEXTO, PAUTA, capas)["huella"]
    d["lecturas"][1].update(cambio)
    informe = cotejo.validar(TEXTO, PAUTA, capas, d)
    assert informe["estado"] == "requiere_revision"
    assert informe["conteo"][cambio["veredicto"]] == 1
    pendiente, = informe["pendientes"]
    assert pendiente["capa"] == "titulo" and pendiente["texto"] == "38 pasajeros"
    assert pendiente.items() >= d["lecturas"][1].items()


def test_claves_y_cobertura_estrictas():
    d = dictamen()
    filas = d["lecturas"]
    for mal in (None, [], {}, {**d, "aprobado": True}, {"lecturas": filas}, {**d, "huella": 1}):
        with pytest.raises(ValueError):
            validar(mal)
    for mal in ([], {}, True, filas[:-1], filas + [filas[0]], [filas[0], filas[0], filas[2]],
                [*filas, {**filas[0], "id": "titulo:2"}], [None], [{"id": "titulo:1"}]):
        with pytest.raises(ValueError):
            validar({**d, "lecturas": mal})


@pytest.mark.parametrize("cambio", [
    {"id": []}, {"veredicto": 1}, {"veredicto": "aprobada"}, {"razon": " "}, {"razon": 1}, {"razon": "-"},
    {"citas": "38"}, {"citas": []}, {"citas": [1]}, {"citas": [" "]}, {"citas": ["38 Viajes"]},
    {"citas": ["38 viajes", TEXTO]}, {"veredicto": "sin_respaldo", "citas": ["cita inventada"]},
    {"correccion": None}, {"correccion": "Modificar la cifra."}, {"veredicto": "problema"},
    {"veredicto": "problema", "correccion": "\t"}, {"veredicto": "problema", "correccion": TEXTO},
    {"veredicto": "problema", "correccion": "..."},
    {"veredicto": "problema", "correccion": "Quita la cifra.", "citas": []}, {"otra": "clave"},
])
def test_lectura_invalida(cambio):
    d = dictamen()
    d["lecturas"][0].update(cambio)
    with pytest.raises(ValueError):
        validar(d)


def test_cli_aislada_preparar_y_validar(tmp_path):
    cuerpo, fuente, capas, respuesta = [tmp_path / f for f in ("texto", "pauta", "capas.json", "dictamen.json")]
    cuerpo.write_bytes((TEXTO + "\r\n").encode())
    fuente.write_text(PAUTA, encoding="utf-8")
    capas.write_text(json.dumps(CAPAS), encoding="utf-8")

    def ejecutar(codigo, *extra):
        cmd = [sys.executable, "-I", "-S", SCRIPT, cuerpo, "--pauta", fuente, "--capas", capas, *extra]
        proceso = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
        assert proceso.returncode == codigo, proceso.stderr
        return json.loads(proceso.stdout)

    encargo = ejecutar(0)
    assert encargo == cotejo.preparar(TEXTO + "\r\n", PAUTA, CAPAS)
    assert ejecutar(2, "--dictamen")["estado"] == "error"
    d = dictamen()
    d["huella"] = encargo["huella"]
    respuesta.write_text(json.dumps(d), encoding="utf-8")
    assert ejecutar(0, "--dictamen", respuesta)["estado"] == "sin_objeciones"
    d["lecturas"][0].update(veredicto="sin_respaldo", citas=[], razon="Falta el desglose.")
    respuesta.write_text(json.dumps(d), encoding="utf-8")
    assert ejecutar(1, "--dictamen", respuesta)["estado"] == "requiere_revision"
    for invalido in ("{", "null", '{"huella":"a","huella":"b"}'):
        respuesta.write_text(invalido, encoding="utf-8")
        assert ejecutar(2, "--dictamen", respuesta)["estado"] == "error"
    capas.write_text("null", encoding="utf-8")
    assert ejecutar(2)["estado"] == "error"
